"""Search filters (v1.9): the lists of the application are narrowed by their reader — on the server for the pages
that list (calls, vessels, notifications), in the page for the long lists of a call (tasks, documents, requests,
milestones, journal) and for the registers (security space, tariff, port accounts, certificates, AIS board)."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta

import pytest
from django.core.files.base import ContentFile
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token

from apps.core import dates
from apps.core.models import Berth
from apps.registry.models import AlertLevel, CallStatus, Notification, PortCall, Vessel
from apps.registry.services import documents as doc_svc
from apps.registry.services import milestones as ms_svc
from apps.registry.services import requests as req_svc

from .conftest import act, make_call, master
from .test_web import login

pytestmark = pytest.mark.django_db


def references(response) -> set[str]:
    return {c.reference for c in response.context["calls"]}


def second_vessel(world, **fields):
    data = {"imo": "9074729", "name": "MV OCEAN TRADER", "flag": "Panama", "vessel_type": "Bulk carrier", "dwt": 52000,
            "call_sign": "3FOT9", "mmsi": "352001234", "owner_name": "Blue Meridian Shipping", **fields}
    return Vessel.objects.create(port=world.port, **data)


def call_of(world, vessel, **extra):
    """A call of the test world for another vessel than its usual one."""
    usual, world.vessel = world.vessel, vessel
    try:
        return make_call(world, **extra)
    finally:
        world.vessel = usual


# ================================================================================================ the calls
def test_call_list_filters_narrow_the_list_and_never_widen_it(client, world):
    tanker = make_call(world, voyage_number="V-118")
    bulk = call_of(world, second_vessel(world), eta=timezone.now() + timedelta(days=20))
    bulk.product = "Clinker"
    bulk.save(update_fields=["product"])
    login(client, world, "AGE")
    url = reverse("registry:call_list")

    assert references(client.get(url)) == {tanker.reference, bulk.reference}
    # the free text reads the vessel, her IMO number, the reference, the voyage and the product
    assert references(client.get(url, {"q": "ocean trader"})) == {bulk.reference}
    assert references(client.get(url, {"q": "9999993"})) == {tanker.reference}
    assert references(client.get(url, {"q": "V-118"})) == {tanker.reference}
    assert references(client.get(url, {"q": "clinker"})) == {bulk.reference}
    assert references(client.get(url, {"q": tanker.reference[-4:]})) >= {tanker.reference}
    # the closed choices
    assert references(client.get(url, {"status": CallStatus.DRAFT})) == {tanker.reference, bulk.reference}
    assert references(client.get(url, {"status": CallStatus.CLOSED})) == set()
    assert references(client.get(url, {"berth": "JETTY"})) == {tanker.reference, bulk.reference}
    assert references(client.get(url, {"berth": "SPM"})) == set()
    assert references(client.get(url, {"operation": "M1"})) == {tanker.reference, bulk.reference}
    assert references(client.get(url, {"operation": "M5"})) == set()
    assert references(client.get(url, {"cargo": "LIQUID"})) == {tanker.reference, bulk.reference}
    assert references(client.get(url, {"cargo": "CONTAINER"})) == set()
    # the dates of arrival
    limit = (timezone.localdate() + timedelta(days=14)).isoformat()
    assert references(client.get(url, {"eta_from": limit})) == {bulk.reference}
    assert references(client.get(url, {"eta_to": limit})) == {tanker.reference}
    # the filters add up
    assert references(client.get(url, {"q": "ocean", "eta_to": limit})) == set()
    # a value that is not a choice is ignored, never an error
    answer = client.get(url, {"status": "NOPE", "berth": "x", "agency": "abc", "eta_from": "31/31/2026", "cargo": "?"})
    assert answer.status_code == 200 and references(answer) == {tanker.reference, bulk.reference}
    page = client.get(url, {"q": "zzz"}).content.decode()
    assert "No call matches these filters." in page


def test_call_list_shows_the_steps_the_operations_and_the_alert_of_each_call(client, world):
    call = make_call(world)
    login(client, world, "AGE")
    url = reverse("registry:call_list")

    def line():
        return client.get(url, {"scope": "all"}).context["calls"][0]

    assert line().alert == "" and line().operation_codes == ["M1"] and line().gates[0] == "current"  # a draft: no alert yet
    PortCall.objects.filter(pk=call.pk).update(status=CallStatus.DECLARED)
    call.tasks.update(due_at=timezone.now() + timedelta(days=30), alert_level=AlertLevel.NONE)
    assert line().alert == AlertLevel.NONE and line().gates_passed == 1
    # the alert is the one of the moment, even before the scheduled check has written it on the task
    task = call.tasks.filter(criticality="B", status="PENDING", continuous=False).first()
    call.tasks.filter(pk=task.pk).update(due_at=timezone.now() - timedelta(minutes=5))
    assert line().alert == AlertLevel.ESCALATED
    PortCall.objects.filter(pk=call.pk).update(status=CallStatus.CLOSED)
    assert line().alert == "" and line().gates_passed == 8
    PortCall.objects.filter(pk=call.pk).update(status=CallStatus.CANCELLED)
    assert line().stopped


def test_call_list_late_blocking_filter_and_berth(client, world):
    late = make_call(world)
    on_time = make_call(world, eta=timezone.now() + timedelta(days=9))
    task = late.tasks.filter(criticality="B", status="PENDING").first()
    task.alert_level = AlertLevel.LATE
    task.save(update_fields=["alert_level"])
    # a task that is late without being blocking does not count
    other = on_time.tasks.filter(criticality="N", status="PENDING").first()
    other.alert_level = AlertLevel.LATE
    other.save(update_fields=["alert_level"])
    berth = Berth.objects.filter(port=world.port, kind="JETTY").first()
    on_time.requested_berth = berth
    on_time.save(update_fields=["requested_berth"])
    login(client, world, "AGE")
    url = reverse("registry:call_list")
    assert references(client.get(url, {"late": "1"})) == {late.reference}
    assert references(client.get(url, {"berth": str(berth.pk)})) == {on_time.reference}


def test_call_list_filters_stay_inside_what_the_reader_may_see(client, world):
    """A filter narrows the calls of the reader: it never brings back the call of another agency."""
    from apps.core.models import Organization, User

    mine = make_call(world)
    other_agency = Organization.objects.create(port=world.port, name="Other Agency", allowed_roles=["AGE"], email="other@org.test")
    stranger = User.objects.create_user(email="age2@test.local", password="pw-test-123456", full_name="Other agent",
                                        organization=other_agency, roles=["AGE"])
    client.force_login(stranger)
    url = reverse("registry:call_list")
    for query in ({}, {"q": mine.reference}, {"q": "TEST SPIRIT"}, {"scope": "all"}, {"status": mine.status}, {"agency": str(world.orgs.agency.pk)}):
        assert references(client.get(url, query)) == set(), query
    # an agency is not offered the list of the agencies: it reads its own calls only
    assert client.get(url).context["agencies"] == []
    login(client, world, "CAP")  # the harbour master reads the declared calls of every agency and may choose one
    assert {o.pk for o in client.get(url).context["agencies"]} == {world.orgs.agency.pk, other_agency.pk}


# ================================================================================================ the vessels
def test_vessel_list_filters(client, world):
    trader = second_vessel(world, vessel_kind="BULK", loa_m=190, beam_m=32, draft_m=12, displacement_t=62000, gt=31000)
    login(client, world, "CAP")
    url = reverse("registry:vessel_list")
    names = lambda query: {v.name for v in client.get(url, query).context["vessels"]}  # noqa: E731
    assert names({}) == {"MT TEST SPIRIT", "MV OCEAN TRADER"}
    assert names({"q": "ocean"}) == {"MV OCEAN TRADER"}
    assert names({"q": "352001234"}) == {"MV OCEAN TRADER"}      # MMSI
    assert names({"q": "3FOT9"}) == {"MV OCEAN TRADER"}          # call sign
    assert names({"q": "blue meridian"}) == {"MV OCEAN TRADER"}  # registered owner
    assert names({"flag": "liber"}) == {"MT TEST SPIRIT"}
    assert names({"kind": trader.vessel_kind}) == {"MV OCEAN TRADER"}
    assert names({"kind": "NOPE"}) == {"MT TEST SPIRIT", "MV OCEAN TRADER"}
    # the vessels whose particulars the berth grid would miss
    assert names({"state": "incomplete"}) == {"MT TEST SPIRIT"}
    # the vessels with a call under way
    assert names({"state": "calling"}) == set()
    call = make_call(world)
    call.status = CallStatus.ACCEPTED
    call.save(update_fields=["status"])
    assert names({"state": "calling"}) == {"MT TEST SPIRIT"}


@pytest.mark.django_db
def test_the_vessel_pages_lead_to_the_call_under_way_and_name_what_is_missing(client, world):
    call = make_call(world)
    call.status = CallStatus.ACCEPTED
    call.save(update_fields=["status"])
    link = reverse("registry:call_detail", args=[call.pk])
    detail = reverse("registry:vessel_detail", args=[world.vessel.pk])
    login(client, world, "CAP")
    for url in (reverse("registry:vessel_list"), detail):
        html = client.get(url).content.decode()
        assert link in html and "gross tonnage (GT)" in html
    assert 'id="modifier"' in client.get(detail).content.decode()
    # a surveyor reads the particulars and does not change them
    login(client, world, "INS")
    assert 'id="modifier"' not in client.get(detail).content.decode()


# ================================================================================================ the notifications
def test_notification_filters(client, world):
    user = world.users["AGE"]
    call = make_call(world)
    before = set(Notification.objects.filter(user=user).values_list("pk", flat=True))
    old = Notification.objects.create(user=user, call=call, dedupe_key="f:old", title_fr="Poste attribué", title_en="Berth assigned",
                                      url="/x/", blocking=False)
    Notification.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=10), read_at=timezone.now())
    hold = Notification.objects.create(user=user, call=call, dedupe_key="f:hold", title_fr="Point d'arrêt refusé",
                                       title_en="Hold point refused", url="/y/", blocking=True)
    login(client, world, "AGE")
    url = reverse("registry:notifications")
    keys = lambda query: {n.pk for n in client.get(url, query).context["notes"]} - before  # noqa: E731
    assert keys({}) == {old.pk, hold.pk}
    assert keys({"q": "hold point"}) == {hold.pk}
    assert keys({"q": call.reference}) >= {old.pk, hold.pk}
    assert keys({"state": "unread"}) == {hold.pk}
    assert keys({"state": "blocking"}) == {hold.pk}
    week = (timezone.localdate() - timedelta(days=5)).isoformat()
    assert keys({"date_to": week}) == {old.pk}
    assert keys({"date_from": week}) == {hold.pk}
    assert keys({"date_from": "not-a-date", "state": "nope"}) == {old.pk, hold.pk}


# ================================================================================================ inside a call
def rows_of(html: str, list_id: str) -> list[str]:
    """The opening tags of the lines a search bar narrows, inside the list it points at."""
    start = html.index(f'id="{list_id}"')
    return re.findall(r"<(?:tr|article)[^>]*\bdata-row\b[^>]*>", html[start:])


def bar_of(html: str, list_id: str) -> str:
    match = re.search(rf'<div class="listfilter inpage"[^>]*data-filter="#{list_id}".*?</div>\s*</div>', html, re.S)
    assert match, f"no search bar for #{list_id}"
    return match.group(0)


def test_tabs_of_a_call_carry_a_search_bar_and_what_it_reads(client, world):
    call = make_call(world)
    age = act(world, call, "AGE")
    doc_svc.upload_document(call, age, "Q88", ContentFile(b"%PDF-1.4 q88", name="q88.pdf"))
    doc_svc.upload_document(call, act(world, call, "TER"), "OTHER", ContentFile(b"%PDF-1.4 x", name="terminal-note.pdf"), title="Terminal note")
    req_svc.create_request(call, age, "BERTH", {"window_from": (timezone.now() + timedelta(days=8)).isoformat(), "arrival_draft": 10})
    login(client, world, "AGE")
    page = lambda tab: client.get(reverse("registry:call_detail", args=[call.pk]), {"tab": tab}).content.decode()  # noqa: E731

    # ---- tasks: every line says its roles, its state, whether it blocks and whether it is late
    html = page("taches")
    bar = bar_of(html, "task-list")
    assert "data-filter-text" in bar and 'data-filter-attr="role"' in bar and 'data-filter-attr="status"' in bar
    assert 'data-filter-flag="blocking"' in bar and 'data-filter-flag="late"' in bar and "data-filter-reset" in bar
    lines = rows_of(html, "task-list")
    assert len(lines) == call.tasks.count()
    assert all('data-role="' in line and 'data-status="' in line and "data-blocking=" in line and "data-late=" in line for line in lines)
    assert sum('data-blocking="1"' in line for line in lines) == call.tasks.filter(criticality="B").count()
    offered = set(re.findall(r'<option value="([A-Z]{3})">', bar))
    assert offered == {r for t in call.tasks.all() for r in (t.role, *t.co_roles) if r != "ANY"}
    late = call.tasks.filter(status="PENDING").first()
    late.alert_level = AlertLevel.LATE
    late.save(update_fields=["alert_level"])
    line = next(row for row in rows_of(page("taches"), "task-list") if f'id="t{late.pk}"' in row)
    assert 'data-late="1"' in line

    # ---- documents: state and issuing role
    html = page("documents")
    bar = bar_of(html, "document-list")
    lines = rows_of(html, "document-list")
    assert len(lines) == 2 and {re.search(r'data-role="(\w+)"', line).group(1) for line in lines} == {"AGE", "TER"}
    assert set(re.findall(r'<option value="([A-Z]{3})">', bar)) == {"AGE", "TER"}

    # ---- requests
    html = page("demandes")
    assert len(rows_of(html, "request-list")) == call.requests.count() >= 1
    assert all("data-status=" in line for line in rows_of(html, "request-list"))
    assert "data-filter-text" in bar_of(html, "request-list")

    # ---- journal: the role of the author, the refusals
    html = page("journal")
    lines = rows_of(html, "journal-list")
    assert len(lines) >= 3 and all("data-role=" in line and "data-refused=" in line for line in lines)
    assert 'data-filter-flag="refused"' in bar_of(html, "journal-list")


def test_milestones_tab_search_bar_and_no_bar_on_an_empty_list(client, world):
    call = make_call(world)
    login(client, world, "AGE")
    url = reverse("registry:call_detail", args=[call.pk])
    # nothing to search yet: no bar is drawn above an empty list
    assert 'data-filter="#milestone-list"' not in client.get(url, {"tab": "jalons"}).content.decode()
    assert 'data-filter="#document-list"' not in client.get(url, {"tab": "documents"}).content.decode()
    ms_svc.record_milestone(call, master(world, call), "ARRIVAL", timezone.now() - timedelta(hours=3))
    ms_svc.record_milestone(call, act(world, call, "AGE"), "NOR_TENDERED", timezone.now() - timedelta(hours=2))
    html = client.get(url, {"tab": "jalons"}).content.decode()
    lines = rows_of(html, "milestone-list")
    assert len(lines) == call.milestones.count() >= 2
    assert all("data-role=" in line and "data-status=" in line for line in lines)
    bar = bar_of(html, "milestone-list")
    emitters = {m.emitter_role for m in call.milestones.all()}
    assert set(re.findall(r'<option value="([A-Z]{3})">', bar)) == emitters


# ================================================================================================ the registers
def test_registers_carry_their_search_bar(client, world):
    from apps.finance.models import TariffItem

    TariffItem.objects.create(port=world.port, code="PD-01", section="PORT_DUES", label_fr="Droits de port", label_en="Port dues",
                              basis="GT", rate="0.12")
    TariffItem.objects.create(port=world.port, code="PL-01", section="PILOTAGE", label_fr="Pilotage", label_en="Pilotage",
                              basis="CALL", rate="450")
    login(client, world, "AGE")
    html = client.get(reverse("finance:tariff")).content.decode()
    bar = bar_of(html, "tariff-list")
    assert set(re.findall(r'<option value="([A-Z_]+)">', bar)) == {"PORT_DUES", "PILOTAGE"}  # only the sections the tariff holds
    assert {re.search(r'data-section="(\w+)"', line).group(1) for line in rows_of(html, "tariff-list")} == {"PORT_DUES", "PILOTAGE"}
    # the AIS board: the bar stands outside the block the page refreshes every minute
    login(client, world, "CAP")
    html = client.get(reverse("ais:board")).content.decode()
    assert html.index('data-filter="#ais-board"') < html.index('id="ais-board"')


# ================================================================================================ dates that do not exist
def test_parsers_answer_none_to_a_date_that_does_not_exist():
    assert dates.parse_date("2026-11-18") == date(2026, 11, 18)
    assert dates.parse_date(" 2026-11-18 ") == date(2026, 11, 18)
    assert dates.parse_date(date(2026, 1, 2)) == date(2026, 1, 2)
    assert dates.parse_date(datetime(2026, 1, 2, 10, 0)) == date(2026, 1, 2)
    for wrong in ("2026-02-31", "2026-13-01", "31/12/2026", "", "demain", None, 20261118):
        assert dates.parse_date(wrong) is None, wrong
    assert dates.parse_datetime("2026-11-18T10:30") == datetime(2026, 11, 18, 10, 30)
    assert dates.parse_datetime("2026-11-18T10:30:00+00:00").utcoffset() == timedelta(0)
    for wrong in ("2026-02-31T10:00", "2026-11-18T25:00", "2026-11-18T10:61", "x", "", None):
        assert dates.parse_datetime(wrong) is None, wrong


IMPOSSIBLE = [
    ("registry:call_list", {"eta_from": "2026-02-31", "eta_to": "2026-13-01"}),
    ("registry:notifications", {"date_from": "2026-02-31", "date_to": "2026-13-45"}),
    ("registry:statistics", {"from": "2026-02-31", "to": "2026-04-31"}),
    ("planning:movements", {"day": "2026-02-31"}),
    ("planning:watch", {"date_from": "2026-02-31", "date_to": "2026-06-31"}),
    ("safety:incident_list", {"date_from": "2026-02-31", "date_to": "2026-06-31"}),
    ("safety:activity_list", {"date_from": "2026-02-31", "date_to": "2026-06-31"}),
]


@pytest.mark.parametrize("name,query", IMPOSSIBLE, ids=[name for name, _query in IMPOSSIBLE])
def test_a_date_that_does_not_exist_in_an_address_is_ignored_not_a_server_error(client, world, name, query):
    make_call(world)
    login(client, world, "CAP")
    assert client.get(reverse(name), query).status_code == 200


def test_reports_ignore_a_date_that_does_not_exist(client, world):
    make_call(world)
    login(client, world, "CAP")
    assert client.get(reverse("reporting:report", args=["activite"]), {"from": "2026-02-31", "to": "2026-02-30"}).status_code == 200
    assert client.get(reverse("reporting:report", args=["situation"]), {"day": "2026-02-31"}).status_code == 200
    assert client.get(reverse("reporting:report", args=["mouvements"]), {"day": "2026-11-31"}).status_code == 200


def test_api_refuses_a_moment_that_does_not_exist_with_its_reason(client, world):
    """A machine that sends 30 February is told so (409, the reason in the body): the registry is not touched."""
    call = make_call(world)
    token = Token.objects.create(user=world.users["AGE"]).key
    answer = client.post(f"/api/v1/calls/{call.reference}/milestones/", data=json.dumps({"type": "NOR_TENDERED", "declared_at": "2026-02-30T10:00:00Z"}),
                         content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {token}")
    assert answer.status_code == 409, answer.content
    assert "declared_at" in json.dumps(answer.json())
    assert call.milestones.count() == 0


# ------------------------------------------------------------------------------------------------ views of a list
def test_the_views_of_the_safety_lists_are_marked_and_keep_the_filters(world, client):
    """Open / done / cancelled, to come / held: tabs, not plain buttons — the current one is marked, each says how many
    it holds, and choosing one keeps what was typed in the bar."""
    from apps.registry.services.context import port_actor
    from apps.safety import activities as act_svc
    from apps.safety import incidents as inc
    from apps.safety.models import ActivityType

    cap = port_actor(world.users["CAP"], strong_auth=True)
    act_svc.ensure_types(world.port)
    kind = ActivityType.objects.get(port=world.port, code="MT_HSE_COMMITTEE")
    meeting = act_svc.schedule(cap, type_id=kind.pk, title="Committee of the quarter", starts_at=timezone.now() + timedelta(days=5))
    first = inc.add_action(cap, activity=meeting, description="Renew the fenders of berth 2", due_date=date.today() + timedelta(days=9), owner_org_id=world.orgs.terminal.pk)
    inc.add_action(cap, activity=meeting, description="Renew the lifebuoys of the jetty", due_date=date.today() + timedelta(days=9), owner_org_id=world.orgs.terminal.pk)
    inc.finish_action(port_actor(world.users["TER"], strong_auth=True), first, note="Fenders renewed")
    login(client, world, "CAP")
    response = client.get("/securite/actions/")
    html = response.content.decode()
    assert response.context["status"] == "OPEN" and response.context["counts"] == {"OPEN": 1, "DONE": 1, "CANCELLED": 0}
    assert re.search(r'href="\?status=OPEN"\s+aria-current="true"', html) and "lifebuoys" in html and "fenders of berth 2" not in html
    # a search narrows the counts of every view, and the links of the views carry it
    response = client.get("/securite/actions/", {"q": "fenders", "status": "DONE"})
    html = response.content.decode()
    assert response.context["counts"] == {"OPEN": 0, "DONE": 1, "CANCELLED": 0} and "fenders of berth 2" in html
    assert 'href="?status=OPEN&amp;q=fenders"' in html and re.search(r'href="\?status=DONE&amp;q=fenders"\s+aria-current="true"', html)
    assert len(client.get("/securite/actions/", {"status": "ALL"}).context["actions"]) == 2
    # activities: to come by default; a search looks through everything unless a view was chosen
    act_svc.record_held(cap, meeting, held_at=timezone.now() - timedelta(hours=1), attendance=[{"name": "Chair", "present": True}],
                        minutes="Decisions: see the actions.")
    assert client.get("/securite/activites/").context["show"] == "planned"
    found = client.get("/securite/activites/", {"q": "Committee"})
    assert found.context["show"] == "all" and [a.title for a in found.context["activities"]] == ["Committee of the quarter"]
    assert 'name="show"' not in found.content.decode()  # the bar does not freeze a view nobody chose
    kept = client.get("/securite/activites/", {"q": "Committee", "show": "planned", "family": "MEETING"})
    assert kept.context["activities"] == [] and 'name="show" value="planned"' in kept.content.decode()
    assert 'href="?show=past&amp;q=Committee&amp;family=MEETING"' in kept.content.decode()
    # the hub lays its figures as tiles and names an activity that took place “held”, in French “tenue” (not “bloqué”)
    client.cookies.load({"django_language": "fr"})
    page = client.get(f"/securite/activites/{meeting.pk}/").content.decode()
    assert "Tenue" in page and "Bloqué" not in page


def test_a_date_of_another_year_shows_its_year(world):
    from apps.registry.templatetags.fluxaa import daytime

    this_year = timezone.now().replace(month=3, day=5, hour=19, minute=19)
    assert daytime(this_year) == timezone.localtime(this_year).strftime("%d/%m %H:%M")
    assert daytime(this_year.replace(year=this_year.year - 1)) == timezone.localtime(this_year.replace(year=this_year.year - 1)).strftime("%d/%m/%Y %H:%M")
    assert daytime(None) == ""
