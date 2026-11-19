"""Version 1.7 — the declaration of security (ISPS Code appendix 1) and the port's security level (EXG-R-13)."""
from __future__ import annotations

import json
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from apps.registry.models import Alert, JournalEntry, Notification, PortCall
from apps.registry.services import exports
from apps.registry.services import security_level as levels
from apps.registry.services.context import port_actor
from apps.registry.services.errors import NotVisible, PermissionRefused, RuleViolation, StrongAuthRequired
from apps.secure import dos
from apps.secure import services as n4
from apps.secure.models import SecureAccessLog, SecureItem

from .conftest import act, make_call, master
from .test_web import login

DBS = ["default", "secure"]


def when(hours):
    return (timezone.now() + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def form(call, **extra):
    data = {"dos_interface": "SHIP_FACILITY", "dos_ship_name": "MT TEST SPIRIT", "dos_imo": "9999993", "dos_flag": "Liberia",
            "dos_facility": "Jetty 1", "dos_place": "Freetown", "dos_reasons": ["LEVEL_HIGHER"], "dos_activities": ["CARGO_LIQUID", "BUNKERING"],
            "dos_valid_from": when(1), "dos_valid_until": when(60), "dos_ship_level": "2", "dos_facility_level": "1"}
    data.update(extra)
    return data


class Post(dict):
    """A form post with lists, as a QueryDict would give."""

    def getlist(self, key):
        value = self.get(key, [])
        return value if isinstance(value, list) else [value]


def complete(call, **extra):
    data = form(call, **extra)
    for key, _fr, _en in dos.MEASURES:
        data.setdefault(f"dos_measure_{key}", "FACILITY" if key in ("facility_access", "facility_monitoring", "restricted") else "SHIP")
    data.update({"dos_pfso_name": "Lt Kamara", "dos_pfso_phone": "VHF 12", "dos_sso_name": "Chief Officer Adams", "dos_sso_phone": "+232 76 000 000"})
    data.update(extra)
    return Post(data)


@pytest.mark.django_db(databases=DBS)
def test_the_declaration_runs_its_steps_and_each_side_signs_for_itself(world):
    call = make_call(world)
    reference, remarks = dos.open_request(call, act(world, call, "AGE"), Post(form(call)))
    item = SecureItem.objects.using("secure").get(reference=reference)
    assert item.kind == "DOS" and item.status == "SUBMITTED" and dos.state(item) == "OPEN"
    # the content is encrypted: nothing readable in the row
    assert "MT TEST SPIRIT" not in item.payload_enc and "Jetty 1" not in item.payload_enc
    # a signature needs the whole of appendix 1: every duty answered, the officers named
    with pytest.raises(RuleViolation):
        dos.sign_ship(call, act(world, call, "AGE"), reference, signatory="Capt. Test")
    dos.amend_ship(call, act(world, call, "AGE"), reference, complete(call))
    dos.acknowledge(world.users["SUR"], world.port, reference)
    dos.sign_ship(call, act(world, call, "AGE"), reference, signatory="Chief Officer Adams")
    item.refresh_from_db()
    assert item.signed_ship_at and item.status == "UNDER_REVIEW" and dos.state(item) == "TO_SIGN"
    # the facility's signature is a decision: a recent second factor
    with pytest.raises(StrongAuthRequired):
        dos.sign_facility(world.users["SUR"], world.port, reference, strong_auth=False)
    with pytest.raises(PermissionRefused):
        dos.sign_facility(world.users["CAP"], world.port, reference, strong_auth=True)
    dos.sign_facility(world.users["SUR"], world.port, reference, signatory="Lt Kamara", strong_auth=True)
    item.refresh_from_db()
    assert item.status == "APPROVED" and item.signed_facility_at
    # a change after both signatures voids them
    dos.amend_facility(world.users["SUR"], world.port, reference, complete(call, dos_annex="Escort on the quay at night"))
    item.refresh_from_db()
    assert item.signed_ship_at is None and item.signed_facility_at is None and item.status == "UNDER_REVIEW"
    assert "Escort on the quay" in n4.decrypt(item.payload_enc)["annex"]
    revisions = n4.decrypt(item.payload_enc)["revisions"]
    assert revisions[-1]["changed"] == ["annex"]
    # signed again, then closed
    dos.sign_ship(call, act(world, call, "AGE"), reference, signatory="Chief Officer Adams")
    dos.sign_facility(world.users["SUR"], world.port, reference, strong_auth=True)
    item.refresh_from_db()
    assert dos.state(item) in ("SIGNED", "IN_FORCE")
    dos.close(world.users["SUR"], world.port, reference)
    item.refresh_from_db()
    assert dos.state(item) == "CLOSED" and item.closed_at
    assert n4.verify_chain(world.port.code)["ok"]
    actions = set(SecureAccessLog.objects.using("secure").filter(item=item).values_list("action", flat=True))
    assert {"CREATE", "DOS_AMEND", "DOS_ACK", "DOS_SIGN", "DOS_CLOSE"} <= actions


@pytest.mark.django_db(databases=DBS)
def test_the_content_checks_of_the_code(world):
    call = make_call(world)
    ship = act(world, call, "AGE")
    for bad, why in [({"dos_valid_until": when(-5)}, "ends before it starts"), ({"dos_ship_level": "4"}, "level"),
                     ({"dos_activities": []}, "no activity"), ({"dos_reasons": []}, "no reason"),
                     ({"dos_ship_level": "1", "dos_facility_level": "1"}, "higher level reason without a higher level"),
                     ({"dos_continuous": "1", "dos_valid_until": when(24 * 100)}, "continuous beyond the port's ceiling"),
                     ({"dos_continuous": "1", "dos_ship_level": "2", "dos_facility_level": "1", "dos_valid_until": when(48)}, "continuous at two levels"),
                     ({"dos_facility": ""}, "no facility")]:
        with pytest.raises(RuleViolation):
            dos.open_request(call, ship, Post(form(call, **bad)))
    assert not SecureItem.objects.using("secure").exists()
    # the ceiling of a continuous declaration is the port's own parameter
    world.port.dos_continuous_max_days = 120
    world.port.save()
    call.port.refresh_from_db()
    dos.open_request(call, ship, Post(form(call, dos_continuous="1", dos_ship_level="2", dos_facility_level="2", dos_reasons=["HIGH_LEVEL"], dos_valid_until=when(24 * 100))))


@pytest.mark.django_db(databases=DBS)
def test_nobody_but_the_two_sides_and_the_authority_reads_it_and_the_call_keeps_no_trace(world):
    call = make_call(world)
    journal_before, notes_before, alerts_before = JournalEntry.objects.count(), Notification.objects.count(), Alert.objects.count()
    reference, _ = dos.open_request(call, act(world, call, "AGE"), Post(form(call)))
    assert (JournalEntry.objects.count(), Alert.objects.count()) == (journal_before, alerts_before)
    assert Notification.objects.count() == notes_before
    data, _files = exports.call_payload(call, act(world, call, "DIR"))
    assert reference not in json.dumps(data) and "Jetty 1" not in json.dumps(data)
    # the other parties of the call do not read it, nor do they see that the page exists
    for role in ("TER", "INS", "COM", "DIR", "PRE"):
        actor = act(world, call, role)
        with pytest.raises(NotVisible):
            dos.for_ship_side(call, actor)
        with pytest.raises(NotVisible):
            n4.read_item(world.users[role], world.port, reference)
    # the ship's side reads its own declaration of this call only
    assert [d["item"].reference for d in dos.for_ship_side(call, act(world, call, "AGE"))] == [reference]
    other = make_call(world)
    assert dos.for_ship_side(other, act(world, other, "AGE")) == []
    with pytest.raises(NotVisible):
        dos.amend_ship(other, act(world, other, "AGE"), reference, Post(form(other)))
    # the generic decision cannot approve it without both signatures
    with pytest.raises(RuleViolation):
        n4.decide(world.users["SUR"], world.port, reference, decision="APPROVED", modalities="ok", strong_auth=True)
    # the ship's side acting on its own declaration is not an e-mail to the authority; the others reading it would be
    quiet = SecureAccessLog.objects.using("secure").filter(role="AGE", action__in=["DOS_VIEW", "CREATE"])
    assert quiet.exists() and not quiet.filter(notified=True).exists()


@pytest.mark.django_db(databases=DBS)
def test_the_master_signs_through_his_link_and_the_prefill_comes_from_the_call_and_the_vessel(world):
    world.vessel.cso_name, world.vessel.cso_phone = "Capt. Hassan", "+30 210 000"
    world.vessel.save()
    call = make_call(world, operations=("M1", "M4"))
    pre = dos.prefill(call)
    assert pre["activities"] == ["BUNKERING", "CARGO_LIQUID"] and pre["cso_name"] == "Capt. Hassan"
    assert pre["ship_level"] == pre["facility_level"] == world.port.security_level == 1
    ship = master(world, call)
    reference, _ = dos.open_request(call, act(world, call, "AGE"), Post(form(call)))
    dos.amend_ship(call, act(world, call, "AGE"), reference, complete(call))
    dos.sign_ship(call, ship, reference, signatory="Capt. Test Master")
    item = SecureItem.objects.using("secure").get(reference=reference)
    assert "Capt. Test Master" in item.signed_ship_by
    # the master's link has no account: the access log names him, the chain holds
    assert SecureAccessLog.objects.using("secure").filter(action="DOS_SIGN", user_id=0).exists()
    assert n4.verify_chain(world.port.code)["ok"]


@pytest.mark.django_db(databases=DBS)
def test_hints_follow_the_call_and_the_port_level(world):
    call = make_call(world)
    assert any(h["code"] == "ISSC" for h in dos.hints(call))  # no ISSC on the vessel's page
    assert not any(h["code"] in ("HIGH_LEVEL", "SHIP_TO_SHIP") for h in dos.hints(call))
    sts = make_call(world, operations=("M3",), kind="STS_AREA")
    assert any(h["code"] == "SHIP_TO_SHIP" for h in dos.hints(sts))
    assert dos.prefill(sts)["activities"] == ["CARGO_LIQUID", "STS"]
    # what each operation stands for: a technical call (crew change, stores) is neither a ship-to-ship transfer nor
    # bunkering; double banking is its own activity
    technical = make_call(world, operations=("M8",))
    assert dos.prefill(technical)["activities"] == ["PERSONS", "STORES"]
    assert not any(h["code"] == "SHIP_TO_SHIP" for h in dos.hints(technical))
    banked = make_call(world, operations=("M1",), modules=("M9",))
    assert "DOUBLE_BANKING" in dos.prefill(banked)["activities"] and "BUNKERING" not in dos.prefill(banked)["activities"]
    assert any(h["code"] == "SHIP_TO_SHIP" for h in dos.hints(banked))
    # whether the other ship holds an approved plan is asked, never presumed: the reason A/5.2.5 is not pre-ticked
    assert "SHIP_TO_SHIP" not in dos.prefill(sts)["reasons"] and "SHIP_TO_SHIP" not in dos.prefill(banked)["reasons"]
    # a call double banked by its pairing, whatever its operations, covers double banking
    paired = make_call(world, operations=("M1",))
    assert "DOUBLE_BANKING" not in dos.prefill(paired)["activities"]
    PortCall.objects.filter(pk=paired.pk).update(link_kind="INNER")
    paired.refresh_from_db()
    assert "DOUBLE_BANKING" in dos.prefill(paired)["activities"]
    levels.set_level(port_actor(world.users["SUR"], strong_auth=True), 2, "Intelligence of a threat to oil jetties")
    call.port.refresh_from_db()
    assert any(h["code"] == "HIGH_LEVEL" for h in dos.hints(call))
    world.vessel.issc_valid_until = timezone.localdate() - timedelta(days=3)
    world.vessel.save()
    assert any("expired" in h["en"] for h in dos.hints(call))


@pytest.mark.django_db(databases=DBS)
def test_the_security_level_is_recorded_and_told_to_the_calls_in_progress(world):
    call = make_call(world)
    call.status = "AT_BERTH"
    call.save()
    with pytest.raises(PermissionRefused):
        levels.set_level(port_actor(world.users["AGE"], strong_auth=True), 2, "x")
    with pytest.raises(StrongAuthRequired):
        levels.set_level(port_actor(world.users["SUR"]), 2, "x")
    with pytest.raises(RuleViolation):
        levels.set_level(port_actor(world.users["SUR"], strong_auth=True), 2, "  ")
    with pytest.raises(RuleViolation):
        levels.set_level(port_actor(world.users["SUR"], strong_auth=True), 5, "x")
    change = levels.set_level(port_actor(world.users["SUR"], strong_auth=True), 3, "Attack on a vessel in a neighbouring port")
    assert (change.from_level, change.to_level) == (1, 3)
    world.port.refresh_from_db()
    assert world.port.security_level == 3
    assert Notification.objects.filter(user=world.users["AGE"], dedupe_key__startswith="seclevel:").exists()
    assert levels.set_level(port_actor(world.users["SUR"], strong_auth=True), 3, "same") is None
    assert JournalEntry.objects.filter(action="security.level_changed").count() == 1


@pytest.mark.django_db(databases=DBS)
def test_the_screens_and_the_api(world, client):
    call = make_call(world)
    login(client, world, "AGE")
    page = client.get(f"/escales/{call.pk}/surete/")
    assert page.status_code == 200 and "Declaration of security" in page.content.decode() and "Ask for the declaration" in page.content.decode()
    client.post(f"/escales/{call.pk}/surete/", {**form(call), "action": "open"})
    reference = SecureItem.objects.using("secure").get().reference
    assert reference in client.get(f"/escales/{call.pk}/surete/").content.decode()
    # a party without a part in the ship's side gets "not found"
    client.logout()
    login(client, world, "TER")
    assert client.get(f"/escales/{call.pk}/surete/").status_code == 404
    client.logout()
    login(client, world, "SUR")
    html = client.get(f"/surete/{reference}/").content.decode()
    assert "Declaration of security" in html and "Acknowledge the request" in html and "Change the security level" in client.get("/surete/").content.decode()
    assert client.post(f"/surete/{reference}/", {"action": "dos_ack"}).status_code == 302
    assert SecureItem.objects.using("secure").get().status == "UNDER_REVIEW"
    # API
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {Token.objects.get_or_create(user=world.users['AGE'])[0].key}")
    posted = api.post(f"/api/v1/calls/{call.reference}/security/dos/", {"action": "open", "interface": "SHIP_FACILITY", "ship_name": "MT TEST SPIRIT",
                      "facility": "Jetty 1", "reasons": ["NO_PFSP"], "activities": ["STORES"], "ship_level": 1, "facility_level": 1,
                      "valid_from": when(1), "valid_until": when(30)}, format="json")
    assert posted.status_code == 201, posted.content
    listing = api.get(f"/api/v1/calls/{call.reference}/security/dos/").json()
    assert len(listing["results"]) == 2 and listing["hints"]
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {Token.objects.get_or_create(user=world.users['TER'])[0].key}")
    assert api.get(f"/api/v1/calls/{call.reference}/security/dos/").status_code == 404


@pytest.mark.django_db(databases=["default", "secure"])
def test_the_security_level_is_set_from_the_page_with_its_planned_end(world, client):
    """The planned end typed in the page (port time) is kept with the change, shown, and recalled to the authority when
    it passes — the level itself is never lowered by the platform: a person decides."""
    from datetime import timedelta

    from django.utils import timezone

    from apps.core.models import SecurityLevelChange
    from apps.registry.models import Notification
    from apps.registry.services import scheduler

    from .test_web import login

    login(client, world, "SUR")
    until = (timezone.localtime(timezone.now() + timedelta(days=2))).strftime("%Y-%m-%dT%H:%M")
    response = client.post("/surete/niveau/", {"level": "2", "reason": "Threat to oil jetties", "until": until})
    assert response.status_code == 302
    change = SecurityLevelChange.objects.get(port=world.port, to_level=2)
    assert change.valid_until is not None and timezone.is_aware(change.valid_until)
    page = client.get("/surete/").content.decode()
    assert "Threat to oil jetties" in page and change.valid_until.strftime("%d/%m/%Y") in page
    # a planned end in the past is refused, not a server error
    past = (timezone.localtime(timezone.now() - timedelta(days=1))).strftime("%Y-%m-%dT%H:%M")
    assert client.post("/surete/niveau/", {"level": "3", "reason": "x", "until": past}).status_code == 302
    world.port.refresh_from_db()
    assert world.port.security_level == 2
    # once the planned end has passed, the authority is reminded once; the level stays as it is
    scheduler.tick(now=change.valid_until + timedelta(minutes=5))
    scheduler.tick(now=change.valid_until + timedelta(hours=2))
    reminders = Notification.objects.filter(dedupe_key=f"seclevel:end:{change.pk}")
    assert reminders.count() >= 1 and all(n.user.roles and set(n.user.roles) & {"SUR", "CAP", "APO"} for n in reminders)
    assert reminders.filter(user=world.users["SUR"]).count() == 1
    world.port.refresh_from_db()
    assert world.port.security_level == 2


@pytest.mark.django_db(databases=["default", "secure"])
def test_the_security_level_by_the_api_takes_a_planned_end(world):
    import pyotp

    from apps.core import mfa
    from apps.core.models import SecurityLevelChange

    user = world.users["SUR"]
    secret = mfa.new_secret()
    user.set_mfa_secret(secret)
    user.mfa_enabled = True
    user.save()
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {Token.objects.create(user=user).key}")
    bad = client.post("/api/v1/security-level/", {"level": 2, "reason": "Threat", "valid_until": "next week"}, format="json")
    assert bad.status_code in (400, 409)
    until = (timezone.now() + timedelta(days=1)).replace(tzinfo=None).isoformat(timespec="minutes")  # no offset: the port's time
    ok = client.post("/api/v1/security-level/", {"level": 2, "reason": "Threat", "valid_until": until}, format="json",
                     HTTP_X_MFA_CODE=pyotp.TOTP(secret).now())
    assert ok.status_code == 200 and ok.json() == {"level": 2, "changed": True}
    change = SecurityLevelChange.objects.get(port=world.port, to_level=2)
    assert timezone.is_aware(change.valid_until)
    assert client.get("/api/v1/security-level/").json()["history"][0]["until"]
