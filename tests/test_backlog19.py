"""What the specification still asked for and 1.9 delivers (FLX-CDC-002 §6.11): the complementary requests
(EXG-M-07), the laytime statement proposed and signed (EXG-M-05), the billing facts (EXG-M-11) and the complementary
indicators (EXG-M-16). The emergency movement (EXG-M-08) is tested with the planning, the mate's receipt lock
(EXG-M-09) with the terminal."""
from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone, translation

from apps.registry import catalog
from apps.registry.models import Authorization, Confidentiality, DocumentType, RequestStatus, RequestType
from apps.registry.services import forms, rights
from apps.registry.services import requests as req_svc
from apps.registry.services.errors import PermissionRefused, RuleViolation

from .conftest import act, make_call, master
from .test_web import login

pytestmark = pytest.mark.django_db

COMPLEMENTARY = {"ANCHORAGE_EXTENSION": "CAP", "ANCHORAGE_OPERATION": "CAP", "UNDERWATER_WORKS": "CAP", "ENGINE_TRIALS": "CAP",
                 "ACCESS": "SUR", "PROVISIONS": "ADM", "MEDICAL_ASSISTANCE": "ADM"}


def soon(hours=2.0):
    return (timezone.now() + timedelta(hours=hours)).isoformat()


ANSWERS = {
    "ANCHORAGE_EXTENSION": {"reason": "Berth occupied until the 24th", "duration_days": 5},
    "ANCHORAGE_OPERATION": {"operation": "STORES", "provider": "Atlantic Ship Chandlers", "requested_time": soon()},
    "UNDERWATER_WORKS": {"works": "Hull and propeller inspection", "contractor": "Subsea Freetown Ltd", "dive_plan": "Two divers, standby boat",
                         "window_from": soon(), "duration_h": 4, "isolation": True},
    "ENGINE_TRIALS": {"nature": "Main engine ahead and astern, dead slow", "requested_time": soon(), "duration_h": 1},
    "ACCESS": {"persons": "J. Kamara, technician, Radio Marine, passport P1234567", "purpose": "Radar repair", "date_from": soon(), "date_to": soon(30)},
    "PROVISIONS": {"supplier": "Atlantic Ship Chandlers", "goods": "Fresh provisions 600 kg, fresh water 40 t", "delivery_time": soon(), "means": "VEHICLE"},
    "MEDICAL_ASSISTANCE": {"nature": "Crushed hand, heavy bleeding stopped", "person": "Able seaman, 34", "urgency": "IMMEDIATE", "help": "EVACUATION",
                           "contact": "Chief officer, VHF 12"},
}


# ================================================================================================ EXG-M-07
def test_the_seven_complementary_requests_are_installed_ready_to_use(world):
    installed = {t.code: t for t in RequestType.objects.filter(port=world.port, code__in=COMPLEMENTARY)}
    assert set(installed) == set(COMPLEMENTARY)
    for code, decider in COMPLEMENTARY.items():
        rtype = installed[code]
        assert rtype.is_active and rtype.requester_roles == ["AGE"] and rtype.decision_roles == [decider], code
        assert not rtype.hold_point, "none of them guards a hold point"
        assert rtype.label_fr and rtype.label_en and rtype.validity_hours and rtype.form_schema
        assert f"AUTH_{code}" in forms.FORMS and forms.FORMS[f"AUTH_{code}"].roles == frozenset({decider})
    # the type of document « authorization act » names every authority that issues one
    issuers = set(DocumentType.objects.get(port=world.port, code="AUTHORIZATION").issuer_roles)
    assert {"CAP", "APO", "ADM", "SUR"} <= issuers
    assert {r["code"] for r in catalog.REQUEST_TYPES} >= set(COMPLEMENTARY)


@pytest.mark.parametrize("code", sorted(COMPLEMENTARY))
def test_a_complementary_request_is_filed_decided_and_gets_its_written_act(world, code):
    decider = COMPLEMENTARY[code]
    call = make_call(world)
    age = act(world, call, "AGE")
    # the act of an occasional request is offered on a call only once such a request is filed on it
    assert f"AUTH_{code}" not in {f.code for f in forms.available(call, act(world, call, decider))}
    with pytest.raises(PermissionRefused):
        req_svc.create_request(call, act(world, call, "TER"), code, ANSWERS[code])
    request = req_svc.create_request(call, age, code, ANSWERS[code])
    assert request.status == RequestStatus.SUBMITTED
    assert f"AUTH_{code}" in {f.code for f in forms.available(call, act(world, call, decider))}
    with pytest.raises(PermissionRefused):
        req_svc.decide_request(request, age, RequestStatus.APPROVED)  # the requesting role never decides
    req_svc.decide_request(request, act(world, call, decider), RequestStatus.APPROVED)
    request.refresh_from_db()
    assert request.status == RequestStatus.APPROVED
    authorization = Authorization.objects.get(call=call, type_code=code)
    assert authorization.is_valid(timezone.now()) and authorization.verification_code
    act_doc = call.documents.filter(type__code="AUTHORIZATION").order_by("-pk").first()
    assert act_doc is not None and act_doc.issuer_role == decider, "the decision is filed as a written act of the authority"


def test_a_list_of_names_is_read_by_the_agency_and_the_security_service_only(world):
    call = make_call(world)
    request = req_svc.create_request(call, act(world, call, "AGE"), "ACCESS", ANSWERS["ACCESS"])
    assert request.confidentiality == Confidentiality.N3
    readers = {role for role in ("AGE", "SUR", "CAP", "APO", "TER", "ADM", "SVC", "INS", "COM", "PRE", "DIR")
               if rights.request_visible(act(world, call, role), request)}
    assert readers == {"AGE", "SUR"}
    assert not rights.request_visible(master(world, call), request)
    req_svc.decide_request(request, act(world, call, "SUR"), RequestStatus.APPROVED)
    act_doc = call.documents.filter(type__code="AUTHORIZATION").order_by("-pk").first()
    assert act_doc.confidentiality == Confidentiality.N3 and act_doc.counterpart_role == "AGE"
    assert not rights.document_visible(act(world, call, "TER"), act_doc) and rights.document_visible(act(world, call, "AGE"), act_doc)


def test_a_required_confirmation_is_ticked_or_the_request_is_refused(world):
    """Divers go down once the sea chests and the propeller are isolated: the request says so, or it is not filed —
    left unticked on the screen or sent as « false » by a machine."""
    call = make_call(world)
    age = act(world, call, "AGE")
    for missing in ({}, {"isolation": False}, {"isolation": "false"}, {"isolation": ""}):
        with pytest.raises(RuleViolation):
            req_svc.create_request(call, age, "UNDERWATER_WORKS", {**{k: v for k, v in ANSWERS["UNDERWATER_WORKS"].items() if k != "isolation"}, **missing})
    assert not call.requests.filter(type__code="UNDERWATER_WORKS").exists()
    request = req_svc.create_request(call, age, "UNDERWATER_WORKS", {**ANSWERS["UNDERWATER_WORKS"], "isolation": "on"})
    assert request.data["isolation"] is True


def test_the_agency_finds_the_complementary_requests_on_the_page_of_a_call(world, client):
    call = make_call(world)
    login(client, world, "AGE")
    page = client.get(f"/escales/{call.pk}/", {"tab": "demandes"}).content.decode()
    for code in COMPLEMENTARY:
        assert f'value="{code}"' in page or f"type={code}" in page, code
    form = client.get(f"/escales/{call.pk}/", {"tab": "demandes", "type": "UNDERWATER_WORKS"}).content.decode()
    assert "Approved diving contractor" in form and "Sea chests, propeller and thrusters isolated and locked out" in form
    url = f"/escales/{call.pk}/action/request_create/"
    answer = client.post(url, {"type": "ENGINE_TRIALS", "nature": "Main engine trials", "requested_time": "2026-12-01T10:00", "duration_h": "1",
                               "standby_tug": "on"}, follow=True)
    assert answer.status_code == 200
    filed = call.requests.get(type__code="ENGINE_TRIALS")
    assert filed.data["standby_tug"] is True and filed.data["reinforced_mooring"] is False and filed.data["duration_h"] == 1.0
    # an unticked confirmation is refused on the screen too, with the name of the field
    works = {k: v for k, v in ANSWERS["UNDERWATER_WORKS"].items() if k != "isolation"}
    answer = client.post(url, {"type": "UNDERWATER_WORKS", **{k: str(v) for k, v in works.items()}, "window_from": "2026-12-01T10:00"}, follow=True)
    assert not call.requests.filter(type__code="UNDERWATER_WORKS").exists()
    assert "isolated and locked out" in answer.content.decode() and "is required" in answer.content.decode()
    # ticked, with the very value the page gives its tick box: the request is filed and the answer kept as a yes.
    # (The page posts "1"; the action only read "on" from 1.6 to 1.8 — a test that posted "on" did not see it.)
    import re

    box = re.search(r'<input type="checkbox" id="f_isolation" name="isolation" value="([^"]*)"', form)
    assert box is not None
    answer = client.post(url, {"type": "UNDERWATER_WORKS", **{k: str(v) for k, v in works.items()}, "window_from": "2026-12-01T10:00",
                               "isolation": box.group(1)}, follow=True)
    filed = call.requests.get(type__code="UNDERWATER_WORKS")
    assert filed.data["isolation"] is True and filed.data["terminal_agreement"] is False


# ================================================================================================ EXG-M-05
def test_a_laytime_statement_is_proposed_to_the_other_party_signed_and_never_arbitrated(world, client):
    from apps.registry.models import DocumentStatus, JournalEntry, Notification
    from apps.registry.services import documents as doc_svc

    from .test_finance import laytime_call

    call = laytime_call(world)
    url = f"/escales/{call.pk}/staries/"
    terms = {"allowed_hours": "36", "notice_hours": "6", "start_rule": "NOR_NOTICE", "demurrage_per_day": "18000", "currency": "USD",
             "counts": "1", "count_SHORE": "1"}
    login(client, world, "AGE")
    assert "Propose the statement to the other party" not in client.get(url).content.decode()  # nothing computed, nothing to propose
    client.post(url, {**terms, "do": "compute"})
    page = client.get(url).content.decode()
    assert "Propose this statement to the owner or charterer" in page
    assert not call.documents.filter(type__code="LAYTIME_STATEMENT").exists()  # computing proposes nothing

    answer = client.post(url, {**terms, "do": "propose"}, follow=True)
    first = call.documents.get(type__code="LAYTIME_STATEMENT")
    assert "Statement proposed to" in answer.content.decode()
    assert (first.issuer_role, first.counterpart_role, first.required_signers, first.confidentiality) == ("AGE", "COM", ["COM"], "N3")
    assert first.status == DocumentStatus.ISSUED and first.generated and first.file.read().startswith(b"%PDF")
    assert "demurrage" in first.title
    # read by the two parties, by nobody else on the call — the harbour master included
    readers = {role for role in ("AGE", "COM", "CAP", "APO", "TER", "ADM", "SVC", "SUR", "INS", "PRE", "DIR")
               if rights.document_visible(act(world, call, role), first)}
    assert readers == {"AGE", "COM"}
    assert Notification.objects.filter(user=world.users["COM"], dedupe_key=f"document:{first.pk}:sign").exists()
    entry = JournalEntry.objects.filter(call=call, action="document.issued").order_by("-seq").first()
    assert set(entry.visible_roles) == {"AGE", "COM"}

    # proposed again with other terms before any signature: the first one is replaced, never erased
    client.post(url, {**terms, "allowed_hours": "40", "do": "propose"})
    first.refresh_from_db()
    second = call.documents.filter(type__code="LAYTIME_STATEMENT").exclude(pk=first.pk).get()
    assert first.status == DocumentStatus.REPLACED and second.status == DocumentStatus.ISSUED and second.version == first.version + 1
    with pytest.raises(PermissionRefused):
        doc_svc.sign_document(second, act(world, call, "AGE"))  # a party does not sign its own proposal as the other one
    client.logout()

    # the other party reads it on its own simulator page, signs it under the documents, and may propose its own
    login(client, world, "COM")
    page = client.get(url).content.decode()
    assert second.title in page and "Open under the documents" in page
    doc_svc.sign_document(second, act(world, call, "COM"))
    second.refresh_from_db()
    assert second.status == DocumentStatus.SIGNED
    client.post(url, {**terms, "allowed_hours": "48", "demurrage_per_day": "15000", "do": "propose"})
    counter = call.documents.filter(type__code="LAYTIME_STATEMENT", issuer_role="COM").get()
    assert counter.required_signers == ["AGE"] and counter.counterpart_role == "AGE"
    second.refresh_from_db()
    assert second.status == DocumentStatus.SIGNED, "a statement signed by both stays: the platform decides nothing between two statements"
    client.logout()

    # nobody else reaches the simulator, and nothing is proposed while the laytime still runs or once the call is closed
    login(client, world, "CAP")
    assert client.get(url).status_code == 404
    client.logout()
    type(call).objects.filter(pk=call.pk).update(t1=None)
    login(client, world, "AGE")
    count = call.documents.filter(type__code="LAYTIME_STATEMENT").count()
    answer = client.post(url, {**terms, "do": "propose"}, follow=True)
    assert "once the transfer is ended" in answer.content.decode() and call.documents.filter(type__code="LAYTIME_STATEMENT").count() == count


# ================================================================================================ EXG-M-11
def departed_call(world):
    """A call that left the port twelve days ago, with a berthing done by a pilot and two tugs, a waste collection
    carried out and a tariff to compute its dues from."""
    from apps.planning.models import MarineResource, Movement
    from apps.registry.models import PortCall, ServiceRequest

    from .test_finance import tariff
    from .test_stats import past_calls

    tariff(world)
    first, _second = past_calls(world)   # ETA forty days ago
    eta = first.eta
    departed = timezone.now() - timedelta(days=12)
    PortCall.objects.filter(pk=first.pk).update(ata=eta, atb=eta + timedelta(hours=10), atd=departed, quantity=30000, quantity_unit="MT")
    first.refresh_from_db()
    pilot = MarineResource.objects.create(port=world.port, kind="PILOT", name="Pilot A. Koroma")
    tugs = [MarineResource.objects.create(port=world.port, kind="TUG", name=name) for name in ("Tug Lion", "Tug Sierra")]
    Movement.objects.create(port=world.port, call=first, kind="BERTHING", planned_at=eta + timedelta(hours=9), place_from="Roads", place_to="Jetty 1",
                            status="DONE", done_at=eta + timedelta(hours=10), resource_ids=[pilot.pk, *[t.pk for t in tugs]], ordered_label="Marine services")
    Movement.objects.create(port=world.port, call=first, kind="UNBERTHING", planned_at=departed, status="CANCELLED", cancel_reason="replanned",
                            ordered_label="Marine services")
    rtype = RequestType.objects.get(port=world.port, code="WASTE_COLLECTION")
    ServiceRequest.objects.create(call=first, type=rtype, requester_role="AGE", requester_org=world.orgs.agency, provider_org=world.orgs.waste,
                                  status=RequestStatus.EXECUTED, executed_at=eta + timedelta(hours=30), confidentiality=rtype.confidentiality,
                                  data={"waste_type": "ANNEX_I", "quantity_m3": 12})
    return first


def test_billing_facts_are_read_call_by_call_with_the_dues_of_the_tariff(world, client):
    from apps.registry.services.context import port_actor
    from apps.reporting import core as reports

    call = departed_call(world)
    params = reports.parse_params(world.port, {"from": (timezone.localdate() - timedelta(days=30)).isoformat(), "to": timezone.localdate().isoformat()})
    report = reports.build("RPT_BILLING", port_actor(world.users["CAP"]), params)
    assert report["title"] == "Billing facts of the calls" and str(timezone.localdate().year) in report["subtitle"]
    figures = {k["label"]: k["value"] for k in report["sections"][0]["kpis"]}
    assert figures["Calls departed"] == 1 and figures["Movements done"] == 1 and figures["Services carried out"] == 1
    assert figures["Gross tonnage, total"] == 29500 and figures["Declared cargo (t)"] == 30000
    facts_table = report["sections"][1]
    columns = [str(c["label"]) for c in facts_table["columns"]]
    row = dict(zip(columns, facts_table["rows"][0]))
    assert row["Call"] == call.reference and row["GT"] == 29500 and row["Length overall (m)"] == 183.0 and row["Agency"] == "Test Agency"
    assert row["Movements done"] == 1 and row["Tugs"] == 2 and row["Services carried out"] == 1 and row["Declared quantity"] == 30000.0
    days = row["Days in port"]
    assert days == 28 and row["Waiting (h)"] == 10.0
    # the dues: what the pro forma of the call gives, to the cent
    from apps.finance import services as finance

    assert row["Port dues, pro forma (USD)"] == float(finance.proforma(call)["total"]) > 0
    services_table = report["sections"][2]
    done = [" | ".join(str(c) for c in r) for r in services_table["rows"]]
    assert any("Berthing" in line and "Pilot A. Koroma, Tug Lion, Tug Sierra" in line and "Roads → Jetty 1" in line for line in done)
    assert any("Test Waste" in line for line in done) and not any("replanned" in line or "Unberthing" in line for line in done)
    # a call that left before the period is not listed
    older = reports.parse_params(world.port, {"from": (timezone.localdate() - timedelta(days=5)).isoformat(), "to": timezone.localdate().isoformat()})
    assert reports.build("RPT_BILLING", port_actor(world.users["CAP"]), older)["sections"][1]["rows"] == []

    # ---- who reads it: the port, the agency and its principal for their own calls; never the terminal
    for role, expected in (("CAP", 200), ("DIR", 200), ("AGE", 200), ("COM", 200), ("TER", 404), ("SVC", 404)):
        login(client, world, role)
        assert client.get("/rapports/facturation/").status_code == expected, role
        client.logout()
    login(client, world, "AGE")
    page = client.get("/rapports/facturation/").content.decode()
    assert call.reference in page and "Billing facts of the calls" in page
    assert client.get("/rapports/facturation/?format=xlsx").content[:2] == b"PK"
    assert client.get("/rapports/facturation/?format=pdf").content.startswith(b"%PDF")
    client.logout()
    from .test_finance import other_agency

    client.force_login(other_agency(world))
    assert call.reference not in client.get("/rapports/facturation/").content.decode()  # another agency: not its call


def test_billing_facts_through_the_api_follow_the_same_rights(world, client):
    from rest_framework.authtoken.models import Token

    from apps.core.models import User

    call = departed_call(world)

    def get(user, query=""):
        token, _created = Token.objects.get_or_create(user=user)
        return client.get(f"/api/v1/billing-facts/{query}", HTTP_AUTHORIZATION=f"Bearer {token.key}")

    answer = get(world.users["DIR"])
    assert answer.status_code == 200
    body = answer.json()
    assert body["port"] == "SLFNA" and body["count"] == 1 and body["currency"] == "USD"
    item = body["calls"][0]
    assert item["reference"] == call.reference and item["vessel"] == {"name": "MT TEST SPIRIT", "imo": "9999993", "flag": "Liberia", "gt": 29500, "loa_m": 183.0}
    assert item["departed_at"].endswith("Z") and item["days_in_port"] == 28 and item["declared_quantity"] == 30000.0
    assert item["movements"] == [{"kind": "BERTHING", "done_at": item["movements"][0]["done_at"], "from": "Roads", "to": "Jetty 1",
                                  "emergency": False, "resources": [{"kind": "PILOT", "name": "Pilot A. Koroma"}, {"kind": "TUG", "name": "Tug Lion"},
                                                                     {"kind": "TUG", "name": "Tug Sierra"}]}]
    assert item["services"][0]["type"] == "WASTE_COLLECTION" and item["services"][0]["provider"] == "Test Waste"
    assert item["services"][0]["label_fr"] and item["services"][0]["label_en"] and "label" not in item["services"][0]
    assert item["cargo_kind"] == "LIQUID" and "cargo" not in item  # codes, not words: the answer does not depend on a language
    dues = item["port_dues"]
    assert dues["currency"] == "USD" and dues["total"] == round(sum(line["amount"] for line in dues["lines"]), 2)
    port_dues = next(line for line in dues["lines"] if line["code"] == "PD-01")
    assert port_dues == {"code": "PD-01", "label_fr": "Port dues", "label_en": "Port dues", "section": "PORT_DUES", "basis": "GT", "quantity": 29500.0,
                         "rate": 0.12, "amount": 3540.0, "minimum_applied": False}
    assert {line["code"] for line in dues["lines"]} >= {"PD-01", "PD-03", "LT-01"} and "PD-04" not in {line["code"] for line in dues["lines"]}
    assert "call" not in item
    # the period, and a date that does not exist
    assert get(world.users["DIR"], "?from=2020-01-01&to=2020-01-31").json()["count"] == 0
    assert get(world.users["DIR"], "?from=2026-02-31").status_code == 200
    # the same rights as the report
    assert get(world.users["TER"]).status_code == 403
    assert get(world.users["AGE"]).json()["count"] == 1
    from .test_finance import other_agency

    assert get(other_agency(world)).json()["count"] == 0
    # an integration account reads them with the scope « billing » only
    robot = User.objects.create_user(email="billing@robot.test", password="pw-test-123456", full_name="Billing system", organization=world.orgs.authority,
                                     roles=["DIR"], is_integration=True, integration_scopes=["ais"])
    assert get(robot).status_code == 403
    robot.integration_scopes = ["billing"]
    robot.save(update_fields=["integration_scopes"])
    assert get(robot).json()["count"] == 1


# ================================================================================================ EXG-M-16
def test_complementary_indicators_port_stay_notices_slots_protests_and_disputes(world):
    from django.core.files.base import ContentFile

    from apps.registry.models import PortCall
    from apps.registry.services import disputes as dispute_svc
    from apps.registry.services import documents as doc_svc

    from .conftest import grant_authorization
    from .test_reporting import build, kpi, section, year_back
    from .test_stats import past_calls

    first, _second = past_calls(world)  # arrived at its ETA forty days ago, berthed 10 h later, gone 40 h after arriving
    eta = first.eta
    # while the call was open: a letter of protest of the terminal, a dispute opened by the agency
    PortCall.objects.filter(pk=first.pk).update(status="IN_OPERATION", atd=None)
    first.refresh_from_db()
    doc_svc.upload_document(first, act(world, first, "TER"), "PROTEST", ContentFile(b"%PDF-1.4 lop", name="lop.pdf"), title="Slow pumping rate")
    dispute_svc.open_dispute(first, act(world, first, "AGE"), target_kind="OTHER", target_id=None, subject="Time lost at the manifold",
                             statement="The shore was not ready at the agreed time.", counterpart_role="TER")
    # announced 80 h before she arrived; berthed inside the window the port had authorised
    PortCall.objects.filter(pk=first.pk).update(status="CLOSED", atd=eta + timedelta(hours=40), declared_at=eta - timedelta(hours=80))
    first.refresh_from_db()
    berth_task = first.tasks.filter(request_type_code="BERTH", request_side="decide").first()
    assert berth_task is not None
    grant_authorization(first, berth_task, valid_from=eta + timedelta(hours=8), valid_until=eta + timedelta(hours=14))

    durations = build(world, "CAP", "RPT_BENCH", **year_back())
    by_berth = section(durations, "By berth")
    columns = [c["label"] for c in by_berth["columns"]]
    assert "Port stay, arrival to departure (h)" in columns
    assert dict(zip(columns, by_berth["rows"][0]))["Port stay, arrival to departure (h)"] == 40.0
    assert kpi(durations, "Port stay — median of the port (h)") == 40.0
    slots = {row[0]: (row[1], row[2]) for row in section(durations, "Notices and slots")["rows"]}
    assert slots["Announcement before the arrival — median (h)"] == (80.0, 1)
    assert slots["Announced at least 72 h before the arrival (%)"] == (100.0, 1)
    assert slots["Arrival against the last estimate declared — median gap (h)"] == (0.0, 1)
    assert slots["Berthed inside the window of the berthing authorization (%)"] == (100.0, 1)
    # a berthing outside the window is counted as such
    PortCall.objects.filter(pk=first.pk).update(atb=eta + timedelta(hours=20))
    late = {row[0]: (row[1], row[2]) for row in section(build(world, "CAP", "RPT_BENCH", **year_back()), "Notices and slots")["rows"]}
    assert late["Berthed inside the window of the berthing authorization (%)"] == (0.0, 1)
    # a party reads the same indicators over its own calls
    assert section(build(world, "AGE", "RPT_BENCH", **year_back()), "Notices and slots — your calls")["rows"][0][2] == 1

    terminal = build(world, "TER", "RPT_TERMINAL", **year_back())
    assert kpi(terminal, "Letters of protest") == 1 and kpi(terminal, "Disputes") == 1
    table = section(terminal, "Calls at the berths")
    row = dict(zip([c["label"] for c in table["columns"]], table["rows"][0]))
    assert row["Protests"] == 1 and row["Disputes"] == 1


# ================================================================================================ two languages, each one clean
@pytest.mark.parametrize("language", ["fr", "en"])
def test_what_is_kept_in_two_languages_does_not_mix_them(world, language):
    """The journal, the alerts and the notifications keep a French and an English text. A label of a choice list is
    translated when it is read: written as it comes, it would put the language of whoever acts into both texts."""
    from apps.compliance import services as compliance
    from apps.planning import services as planning
    from apps.planning.models import MarineResource
    from apps.registry.models import Alert, JournalEntry, Notification
    from apps.registry.services.context import port_actor

    call = make_call(world)
    type(call).objects.filter(pk=call.pk).update(status="ACCEPTED", etd=timezone.now() + timedelta(days=3))
    call.refresh_from_db()
    cap = port_actor(world.users["CAP"]).with_strong_auth()
    with translation.override(language):
        compliance.record_certificate(act(world, call, "AGE"), call.vessel, kind="IOPP", number="X-1", issued_by="DNV",
                                      issued_on=timezone.localdate() - timedelta(days=400), expires_on=timezone.localdate() - timedelta(days=2))
        compliance.watch_certificates()
        compliance.record_inspection(cap, call, kind="PSC", authority="PSC", outcome="DEFICIENCY", deficiencies=1, findings="Gauge unreadable")
        movement = planning.plan_movement(port_actor(world.users["SVC"]), call, kind="BERTHING", planned_at=timezone.now() + timedelta(hours=5))
        pilot = MarineResource.objects.create(port=world.port, kind="PILOT", name="Pilot X")
        planning.update_movement(port_actor(world.users["SVC"]), movement, resource_ids=[pilot.pk], confirm=True)
    alert = Alert.objects.get(call=call, kind="CERT")
    assert alert.message_fr.startswith("Certificat international de prévention de la pollution par les hydrocarbures (IOPP) du navire : expiré")
    assert alert.message_en.startswith("International oil pollution prevention certificate of the vessel: expired")
    inspection = JournalEntry.objects.get(call=call, action="inspection.recorded")
    assert "Contrôle par l'État du port" in inspection.summary_fr and "Déficiences à lever" in inspection.summary_fr
    assert "Port state control" in inspection.summary_en and "Deficiencies to rectify" in inspection.summary_en
    assert "Port state control" not in inspection.summary_fr and "État du port" not in inspection.summary_en
    told = Notification.objects.filter(call=call, dedupe_key__startswith=f"movement:{movement.pk}:confirmed").first()
    assert told is not None and "Accostage" in told.title_fr and "Berthing" in told.title_en
    assert "Berthing" not in told.title_fr and "Accostage" not in told.title_en


def test_an_english_speaker_does_not_write_english_into_the_french_journal(world):
    """The older writings too (status of a call, decision of a request, creation of a call, master link): the French
    text names the states in French whoever acts."""
    from apps.registry.models import JournalEntry
    from apps.registry.services import calls as call_svc

    from .conftest import force_done

    with translation.override("en"):
        call = make_call(world)
        force_done(call, ["M0:02", "M0:03", "M0:05"])
        call_svc.declare_call(call, act(world, call, "AGE"))
        request = req_svc.create_request(call, act(world, call, "TER"), "VESSEL_ACCEPTANCE", {"product": "Gasoil", "inspection": "SIRE", "last_cargoes": "x",
                                                                                         "vetting_result": "ok"})
        req_svc.decide_request(request, act(world, call, "CAP"), RequestStatus.APPROVED, valid_until=timezone.now() + timedelta(days=30))
        master(world, call)
    created = JournalEntry.objects.get(call=call, action="call.created")
    assert "Vrac liquide" in created.summary_fr and "Liquid bulk" not in created.summary_fr
    statuses = " | ".join(e.summary_fr for e in JournalEntry.objects.filter(call=call, action="call.status"))
    assert "Brouillon" in statuses and "Draft" not in statuses and "Declared" not in statuses
    decided = JournalEntry.objects.get(call=call, action="request.decided")
    assert "Approuvée" in decided.summary_fr and "Approved" not in decided.summary_fr
    link = JournalEntry.objects.get(call=call, action="master_link.issued")
    assert link.summary_fr.startswith("Accès capitaine remis à Capt. Test Master (") and "issued" not in link.summary_fr


# ================================================================================================ the review of 1.9
def test_the_laytime_page_names_the_side_of_a_stop_and_proposes_nothing_on_a_closed_call(world, client):
    """Words, not the codes of the registry, on the page and on the paper the other party signs; figures written as
    the language writes them; and a closed call is no longer offered what it would refuse."""
    from .test_finance import laytime_call

    call = laytime_call(world)
    url = f"/escales/{call.pk}/staries/"
    terms = {"allowed_hours": "36.5", "notice_hours": "6", "start_rule": "NOR_NOTICE", "demurrage_per_day": "1250000", "currency": "XOF",
             "counts": "1", "count_SHORE": "1"}
    login(client, world, "AGE")
    client.post(url, {**terms, "do": "compute"})
    page = client.get(url).content.decode()
    assert "<td>the shore</td>" in page and "<td>SHORE</td>" not in page
    paper = client.get(url, {"paper": "1"}).content.decode()
    assert "the shore" in paper and ">SHORE<" not in paper and "at 1,250,000 per day" in paper  # not 1.25e+06
    client.cookies.load({"django_language": "fr"})
    page = client.get(url).content.decode()
    assert "<td>la terre</td>" in page and "à la terre" in page  # the column names the side, the list keeps its preposition
    client.post(url, {**terms, "do": "propose"})
    statement = call.documents.get(type__code="LAYTIME_STATEMENT")
    assert "8,5 h" in statement.title and "8.5" not in statement.title  # a French title for a French speaker
    client.cookies.load({"django_language": "en"})
    # closed: the page says so, the button is gone, and the door behind it is shut
    type(call).objects.filter(pk=call.pk).update(status="CLOSED")
    page = client.get(url).content.decode()
    assert "This call is closed: it receives no more documents." in page and 'value="propose"' not in page
    answer = client.post(url, {**terms, "do": "propose"}, follow=True)
    assert "The call is closed." in answer.content.decode() and call.documents.filter(type__code="LAYTIME_STATEMENT").count() == 1


def test_labels_built_once_follow_the_language_of_each_reader(world, client):
    """The access a party may be given was a list built when the application starts, with the words of the language of
    the installation for every reader. Each reader now gets them in the language of the page."""
    from apps.safety import activities as act_svc
    from apps.safety.models import ActivityType

    call = make_call(world)
    login(client, world, "AGE")
    english = client.get(f"/escales/{call.pk}/", {"tab": "parties"}).content.decode()
    assert "Full access" in english and "Accès complet" not in english
    client.cookies.load({"django_language": "fr"})
    french = client.get(f"/escales/{call.pk}/", {"tab": "parties"}).content.decode()
    assert "Accès complet" in french and "Full access" not in french and "Lecture seule" in french
    assert "Accès complet" in client.get("/escales/nouvelle/").content.decode()
    # the reference text of a kind of activity is read in the language of the page too
    act_svc.ensure_types(world.port)
    drill = ActivityType.objects.get(port=world.port, code="EX_PFSP_DRILL")
    with translation.override("en"):
        assert drill.reference_text == "ISPS Code B/18.5 — at least every three months"
    with translation.override("fr"):
        assert drill.reference_text == "ISPS Code B/18.5 — au moins tous les trois mois"
    neutral = ActivityType.objects.get(port=world.port, code="AU_PFSP")
    with translation.override("en"):
        assert neutral.reference_text == neutral.reference  # a code and its articles read the same


def test_the_bar_folds_its_menu_on_a_narrow_screen_for_a_signed_in_reader(world, client):
    """One button stands for the menu and the account line under 860 px (a checkbox and its label, no script): present
    for a signed-in reader, absent from the public pages, whose bar has nothing to fold."""
    assert 'id="menu-toggle"' not in client.get("/verifier/").content.decode()
    login(client, world, "CAP")
    html = client.get("/").content.decode()
    assert html.count('id="menu-toggle"') == 1 and 'class="menu-btn"' in html and "bell-mini" in html
    assert html.index('id="menu-toggle"') < html.index('class="mainnav"') < html.index('class="right"')  # the order the CSS relies on


def test_a_request_for_medical_assistance_is_read_by_the_agency_and_the_health_authority_only(world):
    """The health of a person is nobody else's business on the call: the request and its written act are read by the
    agency that asks and by the health authority that decides — not by the harbour master, the terminal or the ship's
    other correspondents (EXG-M-07, N3)."""
    call = make_call(world)
    request = req_svc.create_request(call, act(world, call, "AGE"), "MEDICAL_ASSISTANCE", ANSWERS["MEDICAL_ASSISTANCE"])
    assert request.confidentiality == Confidentiality.N3
    readers = {role for role in ("AGE", "ADM", "CAP", "APO", "TER", "SUR", "SVC", "INS", "COM", "PRE", "DIR")
               if rights.request_visible(act(world, call, role), request)}
    assert readers == {"AGE", "ADM"}
    req_svc.decide_request(request, act(world, call, "ADM"), RequestStatus.APPROVED_WITH_CONDITIONS, conditions="Ambulance at the gangway at 14:00")
    act_doc = call.documents.filter(type__code="AUTHORIZATION").order_by("-pk").first()
    assert act_doc.confidentiality == Confidentiality.N3 and act_doc.issuer_role == "ADM" and act_doc.counterpart_role == "AGE"
    assert not rights.document_visible(act(world, call, "CAP"), act_doc) and rights.document_visible(act(world, call, "AGE"), act_doc)
