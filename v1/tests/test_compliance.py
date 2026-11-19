"""Compliance of the vessels (v1.9): the register of certificates, the screening against the lists of the port and of
the terminals, the inspections on board — and the one rule the registry enforces: no departure clearance while a
detention stands."""
from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.compliance import services
from apps.compliance.models import Inspection, Screening, VesselCertificate
from apps.core.models import Organization, User
from apps.registry.models import Alert, Notification, PortCall, Transition
from apps.registry.services import calls as call_svc
from apps.registry.services import holdpoints
from apps.registry.services.context import port_actor
from apps.registry.services.errors import HoldPointRefused, PermissionRefused, RuleViolation
from apps.reporting import core as reports

from .conftest import act, force_done, make_call
from .test_web import login


def today(days=0):
    return timezone.localdate() + timedelta(days=days)


def declared(world, **extra):
    call = make_call(world, **extra)
    force_done(call, ["M0:02", "M0:03", "M0:05"])
    call_svc.declare_call(call, act(world, call, "AGE"))
    call.refresh_from_db()
    return call


# ------------------------------------------------------------------------------------------------ certificates
@pytest.mark.django_db
def test_the_register_of_certificates_says_what_expires_before_the_departure(world, client):
    call = declared(world, eta=timezone.now() + timedelta(days=3))  # leaves in five days
    vessel, age = world.vessel, port_actor(world.users["AGE"])
    with pytest.raises(PermissionRefused):
        services.record_certificate(port_actor(world.users["TER"]), vessel, kind="IOPP")
    with pytest.raises(RuleViolation):
        services.record_certificate(age, vessel, kind="OTHER")  # an unlisted certificate is named
    with pytest.raises(RuleViolation):
        services.record_certificate(age, vessel, kind="IOPP", issued_on=today(), expires_on=today(-1))
    iopp = services.record_certificate(age, vessel, kind="IOPP", number="L-123", issued_by="Liberia", expires_on=today(4))
    services.record_certificate(age, vessel, kind="ISSC", number="S-9", expires_on=today(400))
    services.record_certificate(age, vessel, kind="CLASS", expires_on=today(-2))
    states = {c.kind: services.certificate_state(c) for c in services.current_certificates(vessel)}
    assert states == {"IOPP": "SOON", "ISSC": "VALID", "CLASS": "EXPIRED"}
    findings = {f["certificate"].kind: f["state"] for f in services.call_certificate_findings(call)}
    assert findings == {"IOPP": "BEFORE_DEPARTURE", "CLASS": "EXPIRED"}  # the IOPP holds today, not at the departure
    # told once to the agency and the harbour master, and written on the call
    assert services.watch_certificates() == 2 and services.watch_certificates() == 0
    alerts = {a.message_en for a in Alert.objects.filter(call=call, kind="CERT")}
    assert any("before the planned departure" in m for m in alerts) and any("expired on" in m for m in alerts)
    assert Notification.objects.filter(user=world.users["CAP"], dedupe_key=f"cert:{iopp.pk}:{call.pk}").exists()
    # a renewal supersedes the certificate of the same line: the finding goes, the old one is kept
    services.record_certificate(age, vessel, kind="IOPP", number="L-456", expires_on=today(700))
    assert VesselCertificate.objects.filter(vessel=vessel, kind="IOPP").count() == 2
    assert [f["certificate"].kind for f in services.call_certificate_findings(call)] == ["CLASS"]
    # what a person validated from a document read by the assistant enters the register under its line
    n = services.register_from_validated(vessel, [{"name": "P&I blue card (CLC)", "number": "B-1", "expiry_date": today(90).isoformat()},
                                                  {"name": "Deratting exemption", "number": None, "expiry_date": None}], None, age)
    assert n == 2 and services.current_certificates(vessel).filter(kind="CLC", source="extraction").exists()
    assert services.current_certificates(vessel).get(kind="OTHER").label == "Deratting exemption"
    login(client, world, "AGE")
    html = client.get(f"/navires/{vessel.pk}/").content.decode()
    assert "Certificates of the vessel" in html and "L-456" in html and "L-123" not in html and "History in this port" in html and call.reference in html
    assert client.post(f"/navires/{vessel.pk}/certificats/", {"kind": "MLC", "number": "M-7", "expires_on": today(30).isoformat()}).status_code == 302
    assert "Certificate of class" in client.get(f"/escales/{call.pk}/").content.decode() and "expired on" in client.get(f"/escales/{call.pk}/").content.decode()
    assert "Certificates to renew" in client.get("/conformite/").content.decode()


# ------------------------------------------------------------------------------------------------ screening
@pytest.mark.django_db
def test_a_vessel_declared_is_screened_against_the_lists_and_a_person_concludes(world, client):
    cap, sur = port_actor(world.users["CAP"]), port_actor(world.users["SUR"])
    with pytest.raises(PermissionRefused):
        services.create_list(port_actor(world.users["AGE"]), name="My list", kind="SANCTIONS")
    sanctions = services.create_list(sur, name="UN sanctions — vessels", kind="SANCTIONS", source="UNSC 1718 Committee, 2026-10")
    rows = services.parse_import("imo;name;company;reason;reference\n9999993;MT TEST SPIRIT;;Listed vessel;UN-2026-014\n"
                                 ";MT GHOST;Shadow Shipping Ltd;Dark fleet;UN-2026-020\n9999993;MT TEST SPIRIT;;Listed vessel;UN-2026-014\n")
    assert len(rows) == 3 and services.add_entries(sur, sanctions, rows) == 2  # the duplicate is not added twice
    call = declared(world)
    screening = Screening.objects.get(call=call)
    assert screening.trigger == "declared" and [h["match"] for h in screening.hits] == ["IMO"] and screening.lists_checked == 1
    alert = Alert.objects.get(call=call, kind="SCREEN")
    assert "the platform refuses nothing" in alert.message_en and set(alert.recipient_roles) == {"CAP", "APO", "SUR", "AGE"}
    assert call.status == "DECLARED"  # nothing was refused
    for role in ("CAP", "SUR", "AGE"):
        assert Notification.objects.filter(user=world.users[role], dedupe_key=f"screening:{screening.pk}").exists()
    assert not Notification.objects.filter(user=world.users["TER"], dedupe_key__startswith="screening:").exists()
    # the same result is not announced again; a person concludes
    assert services.screen_call(call, trigger="list") == screening and Alert.objects.filter(call=call, kind="SCREEN").count() == 1
    with pytest.raises(PermissionRefused):
        services.review_screening(port_actor(world.users["AGE"]), screening, outcome="CLEARED", note="Not this vessel")
    with pytest.raises(RuleViolation):
        services.review_screening(cap, screening, outcome="CLEARED", note="no")
    services.review_screening(cap, screening, outcome="CONFIRMED", note="IMO number checked against the certificate of registry.")
    state = services.screening_state(call, port_actor(world.users["AGE"]))
    assert state["review"].outcome == "CONFIRMED" and not state["pending"] and len(state["hits"]) == 1
    assert Notification.objects.filter(user=world.users["TER"], dedupe_key=f"screening:{screening.pk}:confirmed").exists()
    # a name alone, a company: matched as such
    world.vessel.owner_name = "SHADOW SHIPPING LTD."
    world.vessel.save()
    hits, _checked = services.screen_vessel(world.vessel)
    assert sorted(h["match"] for h in hits) == ["COMPANY", "IMO"]
    services.add_entries(sur, sanctions, [{"vessel_name": "m/t test spirit", "reason": "Namesake reported"}])
    assert sorted(h["match"] for h in Screening.objects.filter(call=call).first().hits) == ["COMPANY", "IMO", "NAME"]
    login(client, world, "CAP")
    html = client.get(f"/escales/{call.pk}/").content.decode()
    assert "UN sanctions — vessels" in html and "same IMO number" in html and "Conclude on this screening" in html
    assert "Screenings with a match" in client.get("/conformite/").content.decode()
    page = client.get(f"/conformite/listes/{sanctions.pk}/?q=ghost").content.decode()
    assert "MT GHOST" in page and "Listed vessel" not in page and "Paste several entries" in page


@pytest.mark.django_db
def test_a_terminal_keeps_its_own_list_of_vessels_it_does_not_receive(world, client):
    ter = port_actor(world.users["TER"])
    with pytest.raises(RuleViolation):
        services.create_list(ter, name="Terminal sanctions", kind="SANCTIONS", own=True)  # a terminal keeps an exclusion list
    own = services.create_list(ter, name="Test Terminal — vessels not received", kind="EXCLUSION", own=True)
    assert own.owner_org == world.orgs.terminal and services.add_entries(ter, own, [{"imo": "9999993", "reason": "Unpaid damage to the jetty, 2025"}]) == 1
    call = declared(world)
    screening = Screening.objects.get(call=call)
    assert Notification.objects.filter(user=world.users["TER"], dedupe_key=f"screening:{screening.pk}:ter").exists()
    assert "AGE" not in Alert.objects.get(call=call, kind="SCREEN").recipient_roles
    # read by that terminal and the harbour master's office — not by the agency, nor by another terminal
    assert len(services.visible_hits(ter, screening)) == 1 and len(services.visible_hits(port_actor(world.users["CAP"]), screening)) == 1
    assert services.visible_hits(port_actor(world.users["AGE"]), screening) == []
    other_org = Organization.objects.create(port=world.port, name="Other Terminal", allowed_roles=["TER"], email="t2@org.test")
    other = User.objects.create_user(email="ter2@test.local", password="pw-test-123456", full_name="User TER2", organization=other_org, roles=["TER"])
    assert services.visible_hits(port_actor(other), screening) == [] and own not in services.visible_lists(port_actor(other))
    with pytest.raises(PermissionRefused):
        services.add_entries(port_actor(world.users["CAP"]), own, [{"imo": "9999981"}])  # its owner keeps it
    client.force_login(other)
    assert client.get(f"/conformite/listes/{own.pk}/").status_code == 404
    client.logout()
    login(client, world, "AGE")
    assert "Unpaid damage" not in client.get(f"/escales/{call.pk}/").content.decode()
    assert client.get(f"/conformite/listes/{own.pk}/").status_code == 404
    client.logout()
    login(client, world, "TER")
    assert "Unpaid damage" in client.get(f"/escales/{call.pk}/").content.decode()
    assert client.post(f"/conformite/listes/{own.pk}/", {"do": "delist", "entry": own.entries.get().pk}).status_code == 302
    assert services.screen_vessel(world.vessel)[0] == []


# ------------------------------------------------------------------------------------------------ inspections and detention
@pytest.mark.django_db
def test_a_detention_holds_the_departure_clearance_until_the_authority_lifts_it(world, client):
    call = declared(world)
    PortCall.objects.filter(pk=call.pk).update(status="OPS_COMPLETE", ata=timezone.now() - timedelta(hours=30), atb=timezone.now() - timedelta(hours=28))
    call.refresh_from_db()
    ter, adm, cap = act(world, call, "TER"), act(world, call, "ADM"), act(world, call, "CAP")
    safety = services.record_inspection(ter, call, kind="TERMINAL", authority="Test Terminal", outcome="DEFICIENCY", deficiencies="2",
                                        findings="Scupper plugs missing aft; fire wire not rigged.")
    assert safety.deficiencies == 2 and not safety.detained
    with pytest.raises(PermissionRefused):
        services.record_inspection(ter, call, kind="PSC", authority="Test Terminal")  # a terminal records its own inspection
    with pytest.raises(PermissionRefused):
        services.record_inspection(ter, call, kind="TERMINAL", authority="Test Terminal", outcome="DETENTION", findings="Unsafe mooring arrangement")
    with pytest.raises(PermissionRefused):
        services.record_inspection(act(world, call, "AGE"), call, kind="PSC", authority="Maritime administration")
    with pytest.raises(RuleViolation):
        services.record_inspection(adm, call, kind="PSC", authority="Maritime administration", outcome="DETENTION")  # no grounds stated
    assert services.detention_reason(call) is None
    psc = services.record_inspection(adm, call, kind="PSC", authority="Maritime administration", inspector="PSCO 12", outcome="DETENTION",
                                     deficiencies=5, findings="Lifeboat engine inoperative; oily water separator bypassed.")
    assert psc.detention_in_force and services.detention_in_force(call) == psc
    alert = Alert.objects.get(call=call, kind="DETENTION")
    assert alert.blocking and "no departure clearance" in alert.message_en and "NAV" in alert.recipient_roles
    for role in ("AGE", "TER", "CAP", "COM"):
        assert Notification.objects.filter(user=world.users[role], dedupe_key=f"detention:{psc.pk}").exists()
    # the registry refuses the departure clearance and the departure, and says why
    for transition in (Transition.DEPARTURE_CLEARANCE, Transition.DEPARTURE):
        _tasks, _entries, reasons = holdpoints.evaluate(call, transition)
        assert any("detained by Maritime administration" in en for _fr, en in reasons)
    with pytest.raises(HoldPointRefused) as refused:
        holdpoints.check(call, Transition.DEPARTURE_CLEARANCE)
    assert any("detained" in r for r in refused.value.reasons_en)
    assert not any("detained" in en for _fr, en in holdpoints.evaluate(call, Transition.START_TRANSFER)[2])  # nothing else is held
    login(client, world, "AGE")
    html = client.get(f"/escales/{call.pk}/").content.decode()
    assert "Vessel detained" in html and "Lifeboat engine inoperative" in html and "Lift the detention" not in html
    assert "Vessels detained" in client.get("/conformite/").content.decode()
    client.logout()
    # lifted by an authority, on stated grounds
    with pytest.raises(PermissionRefused):
        services.lift_detention(ter, psc, "Rectified, we saw it")
    with pytest.raises(RuleViolation):
        services.lift_detention(cap, psc, "ok")
    login(client, world, "ADM")
    response = client.post(f"/escales/{call.pk}/conformite/", {"do": "lift", "inspection": psc.pk, "note": "Deficiencies rectified; re-inspected 14:00."})
    assert response.status_code == 302
    psc.refresh_from_db()
    assert psc.detention_lifted_at is not None and psc.lifted_label.startswith("User ADM") and services.detention_reason(call) is None
    assert not any("detained" in en for _fr, en in holdpoints.evaluate(call, Transition.DEPARTURE_CLEARANCE)[2])
    assert Notification.objects.filter(user=world.users["AGE"], dedupe_key=f"detention:{psc.pk}:lifted").exists()
    assert Inspection.objects.filter(call=call).count() == 2
    # the vessel's file keeps it; the report of the port counts it
    html = client.get(f"/navires/{world.vessel.pk}/").content.decode() if client.get(f"/navires/{world.vessel.pk}/").status_code == 200 else ""
    assert "Inspections on board in this port" in html and "1 detention(s)" in html
    report = reports.build("RPT_COMPLY", port_actor(world.users["CAP"]), reports.parse_params(world.port, {}))
    table = next(s for s in report["sections"] if s["title"] == "Inspections on board")
    assert len(table["rows"]) == 2 and next(k["value"] for s in report["sections"] if s["kind"] == "kpis" for k in s["kpis"] if k["label"] == "Detentions in force") == 0
