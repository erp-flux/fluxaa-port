"""EF-17 — the assistant proposes, people decide; the N4 domain never reaches it."""
from __future__ import annotations

import json
import pathlib
import re
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.ai import client as ai_client
from apps.ai import services as ai
from apps.ai.models import AssistantRun, ExtractionReview
from apps.registry.models import Alert, JournalEntry
from apps.registry.services import calls as call_svc
from apps.registry.services import correspondence, reports
from apps.registry.services.documents import upload_document
from apps.registry.services.errors import PermissionRefused, RuleViolation

from .conftest import act, force_done, make_call, master

N4_MARKER = "ESCORT-ROUTE-SECRET-4471"


class FakeProvider:
    """Stands for the AI provider: records every request, answers after the schema it receives."""

    def __init__(self):
        self.requests = []
        self.messages = self

    def create(self, **kwargs):
        self.requests.append(kwargs)
        schema = kwargs["output_config"]["format"]["schema"]
        props = schema["properties"]
        if "fields" in props:
            keys = props["fields"]["required"]
            answer = {"fields": {k: {"value": None, "evidence": None} for k in keys}}
            answer["fields"].update({"imo": {"value": "9999993", "evidence": "IMO No. 9999993"},
                                     "dwt": {"value": "45 500", "evidence": "Summer DWT 45,500 t"},
                                     "flag": {"value": "Liberia", "evidence": "Flag: Liberia"},
                                     "quantity": {"value": "29 950,5", "evidence": "Quantity 29,950.5 MT"}})
        elif "certificates" in props:
            answer = {"vessel_imo": "9999993", "certificates": [
                {"name": "IOPP", "number": "L-123", "issued_by": "Liberia", "expiry_date": "2027-01-31", "evidence": "IOPP"},
                {"name": "P&I blue card", "number": None, "issued_by": None,
                 "expiry_date": timezone.now().date().isoformat(), "evidence": "valid until"}]}
        elif "total_amount" in props:
            answer = {"supplier": "Lome Towage SA", "invoice_number": "LT-2026-0457", "invoice_date": "2026-11-14", "currency": "USD",
                      "total_amount": "4180.50", "description": "Towage in and out", "evidence": "TOTAL DUE USD 4,180.50"}
        elif "allowed_hours" in props:
            answer = {"allowed_hours": "36", "quantity": None, "rate_per_day": None, "notice_hours": "6", "demurrage_per_day": "18500",
                      "despatch_per_day": None, "currency": "USD", "weather_time_counts": False,
                      "evidence": "Laytime allowed: 36 running hours SHINC"}
        elif "root_cause" in props:
            answer = {"root_cause": "The file does not establish the cause.", "lessons": "Inspect the hoses before each transfer."}
        elif "findings" in props:
            answer = {"findings": [{"severity": "high", "title": "NOR before arrival?", "detail": "Check the order.",
                                    "references": ["milestone NOR_TENDERED"]}]}
        else:
            answer = {"text": "Draft written from the registry."}
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(answer))])


@pytest.fixture
def provider(monkeypatch):
    fake = FakeProvider()
    monkeypatch.setattr(ai_client, "get_client", lambda: fake)
    return fake


@pytest.fixture
def ai_on(world, settings):
    settings.FLUXAA_AI_ENABLED = True
    settings.FLUXAA_AI_MODEL = "claude-sonnet-5-5"
    world.port.ai_assistance_enabled = True
    world.port.ai_agreement_reference = "DPA-PORT-2026-01"
    world.port.save()
    return world


def pdf(name: str) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, b"%PDF-1.4 demo content", content_type="application/pdf")


def declared(world):
    call = make_call(world)
    force_done(call, ["M0:02", "M0:03", "M0:05"])
    call_svc.declare_call(call, act(world, call, "AGE"))
    call.refresh_from_db()
    return call


@pytest.mark.django_db
def test_assistance_is_off_unless_the_platform_and_the_port_both_opt_in(world, provider, settings):
    call = declared(world)
    doc = upload_document(call, act(world, call, "AGE"), "Q88", pdf("q88.pdf"))
    settings.FLUXAA_AI_ENABLED = True
    with pytest.raises(RuleViolation):  # the port has not opted in
        ai.extract(doc, act(world, call, "AGE"))
    world.port.ai_assistance_enabled = True
    world.port.save()
    with pytest.raises(RuleViolation):  # opted in without the reference of its agreement
        ai.extract(doc, act(world, call, "AGE"))
    assert provider.requests == [] and not AssistantRun.objects.exists()


@pytest.mark.django_db
def test_extraction_stays_a_proposal_until_a_person_validates_it(client, ai_on, provider):
    world = ai_on
    call = declared(world)
    doc = upload_document(call, act(world, call, "AGE"), "Q88", pdf("q88.pdf"))
    review = ai.extract(doc, act(world, call, "AGE"))
    request = provider.requests[0]
    assert request["model"] == "claude-sonnet-5-5"
    assert request["messages"][0]["content"][0]["type"] == "document"
    assert request["output_config"]["format"]["type"] == "json_schema"
    world.vessel.refresh_from_db()
    assert review.status == "PROPOSED" and world.vessel.dwt == 45000  # nothing written yet
    run = review.run
    assert run.input_inventory == [f"document:{doc.pk}"] and len(run.input_digest) == 64

    client.force_login(world.users["AGE"])
    page = client.get(f"/escales/{call.pk}/assistant/verification/{review.pk}/").content.decode()
    assert 'class="prefilled"' in page and "prefill-tag" in page  # visually distinguished (EF-17)
    response = client.post(f"/escales/{call.pk}/assistant/verification/{review.pk}/",
                           {"decision": "validate", "keep": ["dwt", "flag"], "value_dwt": "45 500", "value_flag": "Liberia"})
    assert response.status_code == 302
    world.vessel.refresh_from_db()
    review.refresh_from_db()
    assert world.vessel.dwt == 45500 and review.status == "APPLIED" and review.validated_by == world.users["AGE"]
    entry = JournalEntry.objects.get(call=call, action="vessel.updated")
    assert entry.payload["assistant_run"] == run.pk and entry.actor_user == world.users["AGE"]
    with pytest.raises(RuleViolation):
        ai.validate_extraction(review, act(world, call, "AGE"), {"dwt": "1"})


@pytest.mark.django_db
def test_terminal_cannot_update_the_vessel_record_and_master_has_no_assistant(ai_on, provider):
    world = ai_on
    call = declared(world)
    doc = upload_document(call, act(world, call, "AGE"), "Q88", pdf("q88.pdf"))
    review = ai.extract(doc, act(world, call, "AGE"))
    with pytest.raises(PermissionRefused):
        ai.validate_extraction(review, act(world, call, "TER"), {"dwt": "1"})
    with pytest.raises(PermissionRefused):
        ai.review_call(call, master(world, call))


@pytest.mark.django_db
def test_certificates_feed_a_rule_check_and_findings_become_alerts_only_by_a_person(ai_on, provider):
    world = ai_on
    call = declared(world)
    nav = master(world, call)
    doc = upload_document(call, nav, "CERTIFICATES", pdf("certs.pdf"))
    review = ai.extract(doc, act(world, call, "AGE"))
    ai.validate_extraction(review, act(world, call, "AGE"), review.proposed["certificates"])
    findings = ai.deterministic_findings(call, act(world, call, "AGE"))
    assert [f["title"] for f in findings] == ["Certificate expiring before departure: P&I blue card"]
    run = ai.review_call(call, act(world, call, "AGE"))
    assert not Alert.objects.filter(call=call, kind="ASSISTANT").exists()  # a finding is not an alert
    alert = ai.raise_finding(run, 0, act(world, call, "AGE"))
    assert alert.kind == "ASSISTANT" and "raised by AGE" in alert.message_en
    with pytest.raises(PermissionRefused):  # only the person who ran the review
        ai.raise_finding(run, 0, act(world, call, "CAP"))


@pytest.mark.django_db(databases=["default", "secure"])
def test_no_n4_object_ever_reaches_the_assistant(ai_on, provider):
    from apps.secure import services as n4

    world = ai_on
    call = declared(world)
    n4.deposit(call, act(world, call, "AGE"), kind="ESCORT", payload={"escort": N4_MARKER, "details": N4_MARKER})
    thread = correspondence.create_thread(call, act(world, call, "TER"), subject="Rate", participant_roles=["NAV", "AGE"],
                                          body="Reduce to 600 m3/h at 15:50.")
    doc = upload_document(call, act(world, call, "AGE"), "Q88", pdf("q88.pdf"))
    for role in ("AGE", "CAP"):  # CAP can read the security space; the assistant still never does
        ai.review_call(call, act(world, call, role))
    ai.extract(doc, act(world, call, "AGE"))
    ai.summarize_thread(thread, act(world, call, "AGE"))
    call.status = "DEPARTED"
    ai.draft_remarks(call, act(world, call, "AGE"))
    sent = json.dumps(provider.requests, default=str)
    assert len(provider.requests) == 5
    assert N4_MARKER not in sent and "ESCORT" not in sent
    # structural guarantee: the assistance code never imports the security domain
    import_secure = re.compile(r"^\s*(from\s+apps\.secure|import\s+apps\.secure|from\s+apps\s+import\s+.*\bsecure\b)", re.M)
    for source in pathlib.Path(ai.__file__).parent.rglob("*.py"):
        assert not import_secure.search(source.read_text()), source.name


@pytest.mark.django_db
def test_payload_is_scoped_to_the_reader_and_carries_no_person(ai_on, provider):
    world = ai_on
    call = declared(world)
    upload_document(call, act(world, call, "COM"), "CP_RECAP", pdf("recap.pdf"), counterpart_role="AGE")
    ai.review_call(call, act(world, call, "TER"))
    sent = json.dumps(provider.requests[-1]["messages"], default=str)
    assert "CP_RECAP" not in sent  # bilateral COM/AGE document, invisible to the terminal
    for user in world.users.values():
        assert user.full_name not in sent and user.email not in sent
    ai.review_call(call, act(world, call, "AGE"))
    assert "CP_RECAP" in json.dumps(provider.requests[-1]["messages"], default=str)


def test_the_assistant_code_has_no_path_into_decisions():
    forbidden = ["decide_request", "sign_task", "countersign_task", "sign_document", "close_call", "archive_call",
                 "countersign_milestone", "record_milestone", "issue_statement_of_facts", "add_value", "execute_request"]
    for source in pathlib.Path(ai.__file__).parent.glob("*.py"):
        text = source.read_text()
        for name in forbidden:
            assert name not in text, f"{source.name} references {name}"


@pytest.mark.django_db
def test_statement_states_remarks_drafted_with_the_assistant(world):
    call = declared(world)
    call.status = "DEPARTED"
    call.save(update_fields=["status"])
    doc = reports.issue_statement_of_facts(call, act(world, call, "AGE"), remarks="Waiting 6 h at anchorage.",
                                           remarks_assisted=True)
    html = doc.file.open("rb").read().decode()
    assert "Waiting 6 h at anchorage." in html and "Drafted with the AI assistant" in html


@pytest.mark.django_db
def test_provider_failure_is_traced_and_never_breaks_the_registry(ai_on, monkeypatch):
    world = ai_on
    call = declared(world)

    class Down:
        messages = None

        def __init__(self):
            self.messages = self

        def create(self, **kwargs):
            raise TimeoutError("provider down")

    monkeypatch.setattr(ai_client, "get_client", lambda: Down())
    with pytest.raises(ai_client.AssistantUnavailable):
        ai.review_call(call, act(world, call, "AGE"))
    run = AssistantRun.objects.get(call=call)
    assert run.status == "ERROR" and "TimeoutError" in run.error
    assert ExtractionReview.objects.count() == 0
    call.refresh_from_db()
    assert call.status == "DECLARED"


@pytest.mark.django_db(databases=["default", "secure"])
def test_call_pages_show_the_assistant_only_when_enabled(client, world, provider, settings):
    call = declared(world)
    upload_document(call, act(world, call, "AGE"), "Q88", pdf("q88.pdf"))
    correspondence.create_thread(call, act(world, call, "AGE"), subject="Docs", participant_roles=["TER"], body="Q88 sent.")
    client.force_login(world.users["AGE"])
    page = client.get(f"/escales/{call.pk}/?tab=documents").content.decode()
    assert "/assistant/" not in page  # off by default
    settings.FLUXAA_AI_ENABLED = True
    world.port.ai_assistance_enabled = True
    world.port.ai_agreement_reference = "DPA-PORT-2026-01"
    world.port.save()
    for tab in ("apercu", "documents", "echanges", "mesures"):
        response = client.get(f"/escales/{call.pk}/?tab={tab}")
        assert response.status_code == 200, tab
    assert "/assistant/extraction/" in client.get(f"/escales/{call.pk}/?tab=documents").content.decode()
    response = client.post(f"/escales/{call.pk}/assistant/revue/")
    assert response.status_code == 302
    overview = client.get(f"/escales/{call.pk}/?tab=apercu").content.decode()
    assert "NOR before arrival?" in overview and "/alerte/0/" in overview
    thread = call.threads.get()
    client.post(f"/escales/{call.pk}/assistant/echange/{thread.pk}/")
    assert "Draft written from the registry." in client.get(f"/escales/{call.pk}/?tab=echanges").content.decode()


# ============================================================================ port level: brief and questions
@pytest.mark.django_db(databases=["default", "secure"])
def test_port_brief_and_question_draw_on_the_registry_the_reader_may_see(ai_on, provider):
    from apps.registry.services import rights
    from apps.secure import services as n4

    world = ai_on
    call = declared(world)
    n4.deposit(call, act(world, call, "AGE"), kind="ESCORT", payload={"escort": N4_MARKER, "details": N4_MARKER})
    port = world.port
    from apps.registry.services.context import port_actor

    dir_actor = port_actor(world.users["DIR"])
    visible = rights.call_queryset_for_user(world.users["DIR"])
    run = ai.port_brief(port, dir_actor, visible_calls=visible)
    assert run.feature == "BRIEF" and run.call is None and run.port == port and run.status == "OK"
    assert run.output["text"] == "Draft written from the registry."
    sent = provider.requests[-1]["messages"][0]["content"][0]["text"]
    digest = json.loads(sent)
    assert digest["calls"][0]["reference"] == call.reference and "indicators_90_days" in digest and "ais" in digest
    assert digest["calls"][0]["pending_decisions"][0]["type"] == "GREEN_LIGHT"
    sent = json.dumps(provider.requests[-1], default=str)
    assert N4_MARKER not in sent and "ESCORT" not in sent
    for user in world.users.values():
        assert user.full_name not in sent and user.email not in sent
    assert f"call:{call.pk}" in run.input_inventory and "ais:board" in run.input_inventory
    # a question goes with the same digest; an empty or oversized question is refused before any request
    question = ai.ask_port(port, dir_actor, "Which calls wait for a decision?", visible_calls=visible)
    assert question.feature == "QUESTION" and "Question: Which calls" in json.dumps(provider.requests[-1], default=str)
    with pytest.raises(RuleViolation):
        ai.ask_port(port, dir_actor, "   ", visible_calls=visible)
    with pytest.raises(RuleViolation):
        ai.ask_port(port, dir_actor, "x" * (ai.QUESTION_MAX_CHARS + 1), visible_calls=visible)
    assert len(provider.requests) == 2
    # the port-level features are for the management of the port, not for the parties of a call
    with pytest.raises(PermissionRefused):
        ai.port_brief(port, port_actor(world.users["TER"]), visible_calls=rights.call_queryset_for_user(world.users["TER"]))
    assert JournalEntry.objects.filter(action="assistant").count() == 0  # audit trail, not the call journal
    assert AssistantRun.objects.filter(call__isnull=True).count() == 2


@pytest.mark.django_db(databases=["default", "secure"])
def test_port_assistant_page(client, world, provider, settings):
    declared(world)
    client.force_login(world.users["DIR"])
    assert client.get("/assistant/").status_code == 404  # off by default, and absent from the menu
    assert 'href="/assistant/"' not in client.get("/").content.decode()
    settings.FLUXAA_AI_ENABLED = True
    world.port.ai_assistance_enabled = True
    world.port.ai_agreement_reference = "DPA-PORT-2026-01"
    world.port.save()
    assert 'href="/assistant/"' in client.get("/").content.decode()
    page = client.get("/assistant/")
    assert page.status_code == 200 and "Draft written" not in page.content.decode()
    assert client.post("/assistant/", {"action": "brief"}).status_code == 302
    assert client.post("/assistant/", {"action": "ask", "question": "What is alongside?"}).status_code == 302
    html = client.get("/assistant/").content.decode()
    assert html.count("Draft written from the registry.") == 2 and "ais:board" in html
    # another person does not see these results: they are personal
    client.logout()
    client.force_login(world.users["CAP"])
    from apps.core import mfa

    cap = world.users["CAP"]
    cap.set_mfa_secret(mfa.new_secret())
    cap.mfa_enabled = True
    cap.save()
    session = client.session
    session.update(mfa.stamp(cap))
    session.save()
    assert "Draft written" not in client.get("/assistant/").content.decode()
    client.logout()
    client.force_login(world.users["TER"])  # since 1.9 the assistant serves every role, each within what it reads
    html = client.get("/assistant/").content.decode()
    assert "Brief of my calls" in html and "Brief of the port" not in html and "Translate a text" in html


# ============================================================================ v1.9 — every role, drafts, translation, allowance
@pytest.mark.django_db(databases=["default", "secure"])
def test_every_role_asks_within_what_it_may_read(ai_on, provider):
    from apps.core.models import Organization, User
    from apps.registry.models import Vessel
    from apps.registry.services import rights
    from apps.registry.services.context import port_actor
    from apps.secure import services as n4

    world = ai_on
    call = declared(world)
    n4.deposit(call, act(world, call, "AGE"), kind="ESCORT", payload={"escort": N4_MARKER, "details": N4_MARKER})
    # a call of another agency, on which the terminal and the provider hold no role
    other_org = Organization.objects.create(port=world.port, name="Other Agency", allowed_roles=["AGE"], email="o@org.test")
    other = User.objects.create_user(email="age2@test.local", password="pw-test-123456", full_name="User AGE2", organization=other_org, roles=["AGE"])
    ship = Vessel.objects.create(port=world.port, imo="9999981", name="MT NOT YOURS", flag="Malta")
    foreign = call_svc.create_call(other, vessel=ship, eta=call.eta, requested_berth_kind="JETTY", operations=["M1"], modules=[], parties=[],
                                   product="Secret grade", quantity=12345)
    ter = port_actor(world.users["TER"])
    run = ai.ask_port(world.port, ter, "What do we still have to do?", visible_calls=rights.call_queryset_for_user(world.users["TER"]))
    assert run.feature == "QUESTION" and run.requested_role == "TER"
    request = provider.requests[-1]
    digest = json.loads(request["messages"][0]["content"][0]["text"])
    assert [c["reference"] for c in digest["your_calls"]] == [call.reference] and "calls" not in digest  # not the port's picture
    assert digest["your_calls"][0]["your_roles_on_this_call"] == ["TER"]
    listed = {t["code"] for t in digest["your_calls"][0]["your_open_tasks"]}
    own = {t.code for t in call.tasks.filter(status="PENDING") if "TER" in t.all_roles}
    assert listed and listed <= own  # its own tasks only
    sent = json.dumps(request, default=str)
    assert foreign.reference not in sent and "MT NOT YOURS" not in sent and "Secret grade" not in sent
    assert N4_MARKER not in sent and "party of a port community" in request["system"]
    for user in world.users.values():
        assert user.full_name not in sent and user.email not in sent
    # a provider reads its calls without the cargo
    pre = port_actor(world.users["PRE"])
    ai.my_brief(world.port, pre, visible_calls=rights.call_queryset_for_user(world.users["PRE"]))
    digest = json.loads(provider.requests[-1]["messages"][0]["content"][0]["text"])
    assert digest["your_calls"][0]["product"] is None and digest["your_calls"][0]["declared_quantity"] is None
    assert AssistantRun.objects.filter(feature="MYCALLS", requested_role="PRE").count() == 1
    # the picture of the port stays with those who run it
    with pytest.raises(PermissionRefused):
        ai.port_brief(world.port, ter, visible_calls=rights.call_queryset_for_user(world.users["TER"]))


@pytest.mark.django_db
def test_translation_sends_the_text_and_nothing_of_the_registry(client, ai_on, provider):
    from apps.registry.services.context import port_actor

    world = ai_on
    declared(world)
    actor = port_actor(world.users["AGE"])
    run = ai.translate(world.port, actor, "Le navire est amarré à 14 h 05.", "en")
    request = provider.requests[-1]
    assert run.feature == "TRANSL" and request["messages"][0]["content"] == [{"type": "text", "text": "Le navire est amarré à 14 h 05."}]
    assert "into English" in request["system"] and run.input_inventory[1] == "into:en" and run.input_inventory[0].startswith("text:")
    assert "amarré" not in json.dumps(run.input_inventory)  # the trace keeps a fingerprint, not the text
    for bad in (("", "en"), ("x" * (ai.TRANSLATION_MAX_CHARS + 1), "en"), ("Bonjour", "de")):
        with pytest.raises(RuleViolation):
            ai.translate(world.port, actor, *bad)
    assert len(provider.requests) == 1
    client.force_login(world.users["AGE"])
    assert client.post("/assistant/", {"action": "translate", "text": "Bonjour capitaine", "target": "en"}).status_code == 302
    html = client.get("/assistant/").content.decode()
    assert "Draft written from the registry." in html and "Bonjour capitaine" in html and 'lang="en"' in html


@pytest.mark.django_db
def test_the_monthly_allowance_of_the_port_stops_the_assistant(ai_on, provider):
    from apps.registry.services import rights
    from apps.registry.services.context import port_actor

    world = ai_on
    world.port.ai_monthly_cap = 2
    world.port.save()
    actor = port_actor(world.users["AGE"])
    visible = rights.call_queryset_for_user(world.users["AGE"])
    ai.translate(world.port, actor, "Bonjour", "en")
    ai.ask_port(world.port, actor, "What is expected?", visible_calls=visible)
    assert ai.usage(world.port) == {"used": 2, "cap": 2, "left": 0, "reached": True}
    with pytest.raises(RuleViolation) as refused:
        ai.translate(world.port, actor, "Encore", "en")
    assert "allowance" in refused.value.message and len(provider.requests) == 2  # nothing left the platform
    world.port.ai_monthly_cap = 0  # no limit
    world.port.save()
    ai.translate(world.port, actor, "Encore", "en")
    assert ai.usage(world.port)["left"] is None and len(provider.requests) == 3


@pytest.mark.django_db
def test_drafts_of_an_incident_review_and_of_minutes_stay_proposals(client, ai_on, provider):
    from apps.registry.services.context import port_actor
    from apps.safety import activities as act_svc
    from apps.safety import incidents as inc
    from apps.safety.models import ActivityType

    from .test_web import login

    world = ai_on
    _kind, incident = inc.report(port_actor(world.users["TER"]), category="EQUIPMENT", severity="LESS_SERIOUS", title="Hose leak at the manifold",
                                 description="Drip seen at the flange during the transfer.", occurred_at=timezone.now() - timedelta(hours=5))
    with pytest.raises(PermissionRefused):  # the one who closes asks for the draft
        ai.draft_incident_review(incident, port_actor(world.users["TER"]))
    login(client, world, "CAP")
    assert client.post(f"/securite/incidents/{incident.pk}/", {"do": "assistant_draft"}).status_code == 302
    sent = json.loads(provider.requests[-1]["messages"][0]["content"][0]["text"])
    assert sent["title"] == "Hose leak at the manifold" and sent["file"][0]["by_role"] == "TER"
    assert "User TER" not in json.dumps(provider.requests[-1], default=str)  # roles, never a person
    html = client.get(f"/securite/incidents/{incident.pk}/").content.decode()
    assert "Inspect the hoses before each transfer." in html and "Draft written by the assistant" in html
    incident.refresh_from_db()
    assert incident.lessons == "" and incident.status != "CLOSED"  # a proposal: nothing recorded
    assert AssistantRun.objects.filter(feature="DRAFT").count() == 1
    # minutes of a meeting, for its organiser; a confidential activity never reaches the assistant
    cap = port_actor(world.users["CAP"])
    act_svc.ensure_types(world.port)
    kinds = {t.confidential: t for t in ActivityType.objects.filter(port=world.port) if act_svc.can_organise(cap, t)}
    meeting = act_svc.schedule(cap, type_id=kinds[False].pk, title="Port safety committee", starts_at=timezone.now() + timedelta(minutes=10))
    assert client.post(f"/securite/activites/{meeting.pk}/", {"do": "assistant_minutes"}).status_code == 302
    assert "Draft written from the registry." in client.get(f"/securite/activites/{meeting.pk}/").content.decode()
    meeting.refresh_from_db()
    assert meeting.minutes == ""
    if True in kinds:
        secret = act_svc.schedule(cap, type_id=kinds[True].pk, title="Security drill", starts_at=timezone.now() + timedelta(minutes=10))
        with pytest.raises(RuleViolation):
            ai.draft_minutes(secret, cap)


@pytest.mark.django_db
def test_the_commentary_of_a_report_is_not_part_of_the_report(client, ai_on, provider):
    from apps.reporting.models import ReportRun

    from .test_web import login

    world = ai_on
    declared(world)
    login(client, world, "DIR")
    assert "Commentary by the assistant" in client.get("/rapports/activite/").content.decode()
    assert client.post("/rapports/activite/", {"action": "comment"}).status_code == 302
    sent = json.loads(provider.requests[-1]["messages"][0]["content"][0]["text"])
    assert sent["title"] == "Port activity" and sent["sections"][0]["figures"][0]["label"] == "Calls"
    assert "links" not in json.dumps(sent)
    html = client.get("/rapports/activite/").content.decode()
    assert "Draft written from the registry." in html and "It is not part of the report" in html
    client.post("/rapports/activite/", {"action": "archive"})
    assert "Draft written" not in json.dumps(ReportRun.objects.get().payload)
    # another selection: the commentary written for the first one is not shown
    assert "Draft written from the registry." not in client.get("/rapports/activite/?cargo=LIQUID").content.decode()
