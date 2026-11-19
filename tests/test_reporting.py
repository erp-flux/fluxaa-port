"""The report centre (v1.9): reports read on screen, printed, taken as PDF or workbook, kept and sent on a schedule —
each within the rights of its reader."""
from __future__ import annotations

import io
import zoneinfo
from datetime import datetime, timedelta

import pytest
from django.core import mail
from django.db import connection, transaction
from django.utils import timezone, translation

from apps.core.guards import ImmutableRecordError
from apps.core.models import Organization, User
from apps.registry.models import AuditEntry, CallParty, Notification, PortCall, ReportAccess
from apps.registry.services import calls as call_svc
from apps.registry.services import measurements as meas_svc
from apps.registry.services import stats
from apps.registry.services.context import actor_for_call, port_actor
from apps.reporting import core, services
from apps.reporting import render as files
from apps.reporting.models import ReportRun, ReportSubscription
from apps.safety import incidents as inc

from .conftest import act
from .test_stats import past_calls
from .test_web import login


def section(report, title):
    return next(s for s in report["sections"] if s["title"] == title)


def kpi(report, label):
    return next(k["value"] for s in report["sections"] if s["kind"] == "kpis" for k in s["kpis"] if k["label"] == label)


def build(world, role, code, **data):
    actor = port_actor(world.users[role])
    return core.build(code, actor, core.parse_params(world.port, {k.replace("start", "from").replace("end", "to"): v for k, v in data.items()}))


def year_back():
    today = timezone.localdate()
    return {"start": (today - timedelta(days=364)).isoformat(), "end": today.isoformat()}


def second_agency(world):
    org = Organization.objects.create(port=world.port, name="Other Agency", allowed_roles=["AGE"], email="other@org.test")
    user = User.objects.create_user(email="age2@test.local", password="pw-test-123456", full_name="User AGE2", organization=org, roles=["AGE"])
    return org, user


# ------------------------------------------------------------------------------------------------ who reads what
@pytest.mark.django_db
def test_the_centre_lists_the_reports_a_role_reads_and_no_other(world, client):
    login(client, world, "CAP")
    html = client.get("/rapports/").content.decode()
    for title in ("Daily situation of the port", "Call file", "Port activity", "Terminal report", "Port safety", "Comparison of call durations"):
        assert title in html
    client.logout()
    login(client, world, "ADM")  # customs, immigration, health: the situation and the call files, not the terminal's figures
    html = client.get("/rapports/").content.decode()
    assert "Daily situation of the port" in html and "Call file" in html
    assert "Terminal report" not in html and "Port activity" not in html
    assert client.get("/rapports/terminal/").status_code == 404
    assert client.get("/rapports/situation/").status_code == 200
    assert client.get("/rapports/inconnu/").status_code == 404
    # the port decides: the administrator opens the terminal report to the administrations
    ReportAccess.objects.update_or_create(port=world.port, code="RPT_TERMINAL", defaults={"reader_roles": ["TER", "ADM"]})
    assert client.get("/rapports/terminal/").status_code == 200
    client.logout()
    login(client, world, "CAP")
    assert client.get("/rapports/terminal/").status_code == 404  # … and withdrew it from the harbour master


@pytest.mark.django_db
def test_reading_a_report_is_recorded_in_the_access_trail(world, client):
    login(client, world, "DIR")
    assert client.get("/rapports/activite/").status_code == 200
    assert AuditEntry.objects.filter(user=world.users["DIR"], action="view", object_kind="report", detail__startswith="RPT_ACTIVITY").exists()
    assert client.get("/rapports/activite/?format=pdf").status_code == 200
    assert AuditEntry.objects.filter(user=world.users["DIR"], action="export", object_kind="report", detail__contains="pdf").exists()


# ------------------------------------------------------------------------------------------------ the reports
@pytest.mark.django_db
def test_the_daily_situation_shows_the_port_and_keeps_each_agency_to_its_calls(world):
    first, second = past_calls(world)  # the first is closed; the second is declared, expected in the past (late tasks)
    PortCall.objects.filter(pk=second.pk).update(eta=timezone.now() + timedelta(hours=30))
    other_org, other_user = second_agency(world)
    report = build(world, "CAP", "RPT_DAILY")
    assert report["title"] == "Daily situation of the port" and report["port"]["code"] == "SLFNA"
    expected = section(report, "Expected within 72 hours")
    assert len(expected["rows"]) == 1 and "MT TEST SPIRIT" in expected["rows"][0][1]
    assert expected["links"] == [f"/escales/{second.pk}/"]  # the harbour master opens the call
    assert kpi(report, "Expected within 72 h") == 1 and kpi(report, "Security level of the port") == 1
    # the other agency reads the same vessels on the board — no link, no request, no task of a call that is not its own
    theirs = core.build("RPT_DAILY", port_actor(other_user), core.parse_params(world.port, {}))
    assert len(section(theirs, "Expected within 72 hours")["rows"]) == 1
    assert section(theirs, "Expected within 72 hours")["links"] == [""]
    assert section(theirs, "Blocking tasks late")["rows"] == [] and section(theirs, "Requests awaiting a decision")["rows"] == []
    assert "Other Agency" in theirs["scope"]


@pytest.mark.django_db
def test_port_activity_gives_the_figures_of_the_registry_within_the_readers_scope(world):
    first, second = past_calls(world)
    report = build(world, "DIR", "RPT_ACTIVITY", **year_back())
    start, end = stats.period(None, None, days=365)
    data = stats.compute(world.port, start, end)
    assert kpi(report, "Calls") == data["totals"]["calls"] == 2
    assert kpi(report, "Declared tonnage (MT)") == 50000
    assert kpi(report, "Waiting in the roads — average (h)") == 10.0
    months = section(report, "Month by month")
    assert months["total"][1] == 2 and sum(r[1] for r in months["rows"]) == 2
    assert section(report, "Interruptions by cause")["rows"][0][2:] == [1, 1.5]
    # the side a stop is attributed to is said in words, and a figure inside a sentence takes the decimal mark of
    # the language (the hint under the average read « médiane : 10.0 h » on a French page)
    assert section(report, "Interruptions by cause")["rows"][0][1] == "the shore"
    with translation.override("fr"):
        french = build(world, "DIR", "RPT_ACTIVITY", **year_back())
    hints = [k["hint"] for s in french["sections"] if s["kind"] == "kpis" for k in s["kpis"] if k["hint"].startswith("médiane")]
    assert hints == ["médiane : 10,0 h"], hints
    assert next(s for s in french["sections"] if s["title"] == "Interruptions par cause")["rows"][0][1] == "la terre"
    assert any(s["title"] == "Tasks done, by role" for s in report["sections"])  # those who run the port
    # an agency reads its own activity — and not the table that measures the other roles
    mine = build(world, "AGE", "RPT_ACTIVITY", **year_back())
    assert kpi(mine, "Calls") == 2 and not any(s["title"] in ("Tasks done, by role", "Decisions") for s in mine["sections"])
    _org, other_user = second_agency(world)  # nothing of this port's calls is theirs
    theirs = core.build("RPT_ACTIVITY", port_actor(other_user), core.parse_params(world.port, {"from": year_back()["start"]}))
    assert kpi(theirs, "Calls") == 0 and section(theirs, "Month by month")["total"][1] == 0
    # filters narrow the selection and are printed on the report
    berth = world.port.berths.filter(kind="JETTY").first()
    filtered = build(world, "DIR", "RPT_ACTIVITY", berth=str(berth.pk), **year_back())
    assert kpi(filtered, "Calls") == 1 and {"label": "Berth", "value": berth.code} in filtered["filters"]


@pytest.mark.django_db
def test_the_terminal_report_compares_the_figures_and_respects_who_reads_quantities(world):
    first, _second = past_calls(world)
    eta = first.eta
    PortCall.objects.filter(pk=first.pk).update(t0=eta + timedelta(hours=14), t1=eta + timedelta(hours=34))
    # the three sides enter their final figure while the call is open (the ship before she leaves)
    PortCall.objects.filter(pk=first.pk).update(status="IN_OPERATION", atd=None)
    first.refresh_from_db()
    m = meas_svc.create_measurement(first, act(world, first, "INS"), "FINAL", unit="MT", product="Gasoil")
    meas_svc.add_value(m, act(world, first, "TER"), "SHORE", "29950")
    meas_svc.add_value(m, act(world, first, "INS"), "SURVEYOR", "29990")
    link, _token, _code = call_svc.issue_master_link(first, act(world, first, "AGE"), master_name="Capt. Figures",
                                                     expires_at=timezone.now() + timedelta(days=1))
    meas_svc.add_value(m, actor_for_call(first, master=link), "SHIP", "30010")
    PortCall.objects.filter(pk=first.pk).update(status="CLOSED", atd=eta + timedelta(hours=40))
    report = build(world, "TER", "RPT_TERMINAL", **year_back())
    table = section(report, "Calls at the berths")
    assert len(table["rows"]) == 1 and table["rows"][0][1] == "MT TEST SPIRIT (9999993)"
    row = dict(zip([c["label"] for c in table["columns"]], table["rows"][0]))
    assert row["Gross transfer (h)"] == 20.0 and row["Stops (h)"] == 1.5 and row["Net transfer (h)"] == 18.5
    assert (row["Ship figure"], row["Shore figure"], row["Surveyor figure"], row["Unit"]) == (30010.0, 29950.0, 29990.0, "MT")
    assert row["Shore − ship (%)"] == -0.2 and row["Rate (unit/h)"] == round(29950 / 18.5, 1)
    assert kpi(report, "Shore − ship gap — average (%)") == -0.2
    assert section(report, "Stops by cause")["rows"][0][2:] == [1, 1.5]
    # the port authority reads the report but not the quantities (Settings › Report access: measurements)
    apo = build(world, "APO", "RPT_TERMINAL", **year_back())
    row = dict(zip([c["label"] for c in section(apo, "Calls at the berths")["columns"]], section(apo, "Calls at the berths")["rows"][0]))
    assert row["Ship figure"] == "" and row["Shore figure"] == "" and "left out" in section(apo, "Calls at the berths")["note"]


@pytest.mark.django_db
def test_the_comparison_shows_a_third_party_its_own_calls_and_the_port_median_only_when_it_is_an_aggregate(world):
    first, _second = past_calls(world)
    report = build(world, "CAP", "RPT_BENCH", **year_back())
    berths = section(report, "By berth")
    assert berths["rows"][0][1] == 1 and berths["total"][0] == "The whole port" and berths["total"][2] == 10.0
    # the terminal: its own line; one call does not make a median of the port
    mine = build(world, "TER", "RPT_BENCH", **year_back())
    assert section(mine, "By berth")["total"] == [] and "at least 5 calls" in section(mine, "By berth")["note"]
    assert section(mine, "Your organisation")["rows"][0][0] == "Test Terminal"
    assert kpi(mine, "Waiting in the roads — median of the port (h)") == "—"


@pytest.mark.django_db
def test_the_call_file_follows_the_rights_of_its_reader(world):
    first, second = past_calls(world)
    report = build(world, "AGE", "RPT_CALL", call=first.reference)
    titles = [s["title"] for s in report["sections"]]
    assert report["subtitle"].startswith(first.reference)
    for title in ("The call", "Times", "Durations", "Parties", "Tasks by role", "Milestones", "Stops", "Requests", "Documents", "Facts for billing"):
        assert title in titles
    assert section(report, "Stops")["rows"][0][2] == 1.5
    assert section(report, "Durations")["rows"][0] == ["Waiting in the roads (arrival to all fast)", 10.0]
    # by its number as well as by its reference; an unknown call says so
    assert build(world, "AGE", "RPT_CALL", call=str(first.pk))["subtitle"] == report["subtitle"]
    assert build(world, "AGE", "RPT_CALL", call="NOPE-1")["subtitle"] == "Choose a call"
    # another agency: nothing of the call, not even that it exists
    _org, other_user = second_agency(world)
    theirs = core.build("RPT_CALL", port_actor(other_user), core.parse_params(world.port, {"call": first.reference}))
    assert [s["title"] for s in theirs["sections"]] == ["Not your call"] and first.reference not in str(theirs["sections"])
    # a provider reads what concerns it: no cargo, no stops, no billing facts
    pre = build(world, "PRE", "RPT_CALL", call=first.reference)
    assert "Stops" not in [s["title"] for s in pre["sections"]] and "Facts for billing" not in [s["title"] for s in pre["sections"]]
    assert next(k for k in section(pre, "The call")["kpis"] if k["label"] == "Cargo")["value"] == "—"
    # a partial access reads the parts it was given
    CallParty.objects.filter(call=second, organization=world.orgs.surveyor, role="INS").update(access="PARTIAL", scopes=["documents"])
    ins = build(world, "INS", "RPT_CALL", call=second.reference)
    titles = [s["title"] for s in ins["sections"]]
    assert "Documents" in titles and "Tasks by role" not in titles and "Requests" not in titles and "Parties" not in titles


@pytest.mark.django_db(databases=["default", "secure"])
def test_port_safety_counts_the_incidents_one_reads_and_never_the_security_space(world):
    cap = port_actor(world.users["CAP"])
    age = port_actor(world.users["AGE"])
    kind, incident = inc.report(age, category="NEAR_MISS", severity="NEAR_MISS", title="Hose nearly parted", description="Seen in time.",
                                occurred_at=timezone.now() - timedelta(hours=3))
    assert kind == "INCIDENT"
    kind, _receipt = inc.report(age, category="SEC_ACCESS", severity="SERIOUS", title="Intruder on the jetty",
                                description="Reported to the PFSO.", occurred_at=timezone.now() - timedelta(hours=2))
    assert kind == "N4"
    report = core.build("RPT_SAFETY", cap, core.parse_params(world.port, {}))
    assert kpi(report, "Incidents") == 1 and [r[0] for r in section(report, "Incidents")["rows"]] == [incident.reference]
    assert "Intruder" not in str(report["sections"]) and "security space" in section(report, "What this report leaves out")["paragraphs"][0]
    assert any(s["title"] == "Where each cycle stands" for s in report["sections"])
    # the terminal did not report it and is not on a call it concerns: it does not read it
    ter = core.build("RPT_SAFETY", port_actor(world.users["TER"]), core.parse_params(world.port, {}))
    assert kpi(ter, "Incidents") == 0 and not any(s["title"] == "Where each cycle stands" for s in ter["sections"])
    daily = core.build("RPT_DAILY", cap, core.parse_params(world.port, {}))
    assert kpi(daily, "Open incidents") == 1 and "Intruder" not in str(daily["sections"])


# ------------------------------------------------------------------------------------------------ outputs
@pytest.mark.django_db
def test_a_report_is_taken_as_a_workbook_and_as_a_pdf(world, client):
    from openpyxl import load_workbook
    from pypdf import PdfReader

    first, _second = past_calls(world)
    world.vessel.name = "=HYPERLINK(1)"  # what a person typed is text in the workbook, never a formula
    world.vessel.save()
    login(client, world, "DIR")
    period = f"from={year_back()['start']}&to={year_back()['end']}"
    response = client.get(f"/rapports/terminal/?{period}&format=xlsx")
    assert response.status_code == 200 and response["Content-Type"].startswith("application/vnd.openxmlformats")
    assert response["Content-Disposition"].endswith('.xlsx"')
    book = load_workbook(io.BytesIO(response.content))
    assert book.sheetnames[0] == "Summary" and "Calls at the berths" in book.sheetnames
    summary = book["Summary"]
    assert summary["A1"].value == "Terminal report" and any("SHA-256" in str(c.value) for c in summary["A"])
    sheet = book["Calls at the berths"]
    assert sheet["B4"].value == "=HYPERLINK(1) (9999993)" and sheet["B4"].data_type == "s"
    assert sheet.auto_filter.ref.startswith("A3:") and sheet.freeze_panes == "A4"
    assert sheet["N3"].value == "Stops (h)" and sheet["N4"].value == 1.5  # a duration stays a number: it can be summed
    response = client.get(f"/rapports/activite/?{period}&format=pdf")
    assert response.status_code == 200 and response["Content-Type"] == "application/pdf" and response.content.startswith(b"%PDF")
    text = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(response.content)).pages)
    assert "Port activity" in text and "Month by month" in text and "SHA-256" in text and "Page 1" in text
    # a wide table is laid out on a landscape page
    wide = PdfReader(io.BytesIO(client.get(f"/rapports/terminal/?{period}&format=pdf").content)).pages[0]
    assert float(wide.mediabox.width) > float(wide.mediabox.height)


@pytest.mark.django_db
def test_the_page_prints_as_a_paper_in_both_languages(world, client):
    past_calls(world)
    login(client, world, "CAP")
    html = client.get("/rapports/situation/").content.decode()
    assert 'class="report' in html and "data-print" in html and "Fingerprint (SHA-256)" in html and "Computed on" in html
    assert "Have it sent to me" in html and "Keep this report" in html
    client.post("/compte/langue/", {"language": "fr", "next": "/rapports/"})
    html = client.get("/rapports/situation/").content.decode()
    assert "Situation journalière du port" in html and "Imprimer" in html and "Empreinte (SHA-256)" in html
    assert "Classeur (.xlsx)" in html and "Conserver ce rapport" in html
    html = client.get("/rapports/").content.decode()
    assert "Rapports" in html and "Dossier d'escale" in html.replace("&#x27;", "'")


# ------------------------------------------------------------------------------------------------ kept reports
@pytest.mark.django_db
def test_a_kept_report_is_read_again_as_it_was_and_cannot_be_altered(world, client):
    first, _second = past_calls(world)
    login(client, world, "DIR")
    period = year_back()
    response = client.post("/rapports/activite/", {"action": "archive", "from": period["start"], "to": period["end"]})
    run = ReportRun.objects.get()
    assert response.status_code == 302 and response["Location"] == f"/rapports/conserves/{run.reference}/"
    assert run.reference == f"RPT-SLFNA-{timezone.localdate().year}-00001" and run.code == "RPT_ACTIVITY" and len(run.sha256) == 64
    assert AuditEntry.objects.filter(action="report.archived", detail__startswith=run.reference).exists()
    html = client.get(response["Location"]).content.decode()
    assert "intact" in html and run.reference in html and "Kept under" in html
    # the registry moves on; the kept report does not
    PortCall.objects.filter(pk=first.pk).update(quantity=1)
    assert kpi(run.payload, "Declared tonnage (MT)") == 50000
    assert kpi(build(world, "DIR", "RPT_ACTIVITY", **period), "Declared tonnage (MT)") == 20001
    assert core.fingerprint(run.payload) == run.sha256
    # written once: neither the application nor the database changes it
    run.title = "Altered"
    with pytest.raises(ImmutableRecordError):
        run.save()
    if connection.vendor == "postgresql":
        with pytest.raises(Exception), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("UPDATE reporting_reportrun SET title = 'x' WHERE id = %s", [run.pk])
    # files of a kept report carry its reference
    assert run.reference.lower() in client.get(f"/rapports/conserves/{run.reference}/?format=xlsx")["Content-Disposition"]
    assert client.get(f"/rapports/conserves/{run.reference}/?format=pdf").content.startswith(b"%PDF")
    # who reads it again: a colleague of the same organisation with the same role; not another organisation
    colleague = User.objects.create_user(email="dir2@test.local", password="pw-test-123456", full_name="Second DIR",
                                         organization=world.orgs.authority, roles=["DIR"])
    assert services.can_read_run(colleague, run) and not services.can_read_run(world.users["AGE"], run)
    assert not services.can_read_run(world.users["CAP"], run)  # same organisation, another role: not the same reading
    client.logout()
    login(client, world, "AGE")
    assert client.get(f"/rapports/conserves/{run.reference}/").status_code == 404
    assert run.reference not in client.get("/rapports/conserves/").content.decode()


# ------------------------------------------------------------------------------------------------ sent on a schedule
@pytest.mark.django_db
def test_a_report_is_sent_on_a_schedule_as_a_link_never_as_figures(world, client):
    past_calls(world)
    login(client, world, "CAP")
    response = client.post("/rapports/situation/", {"action": "subscribe", "frequency": "DAILY", "hour": "6"})
    assert response.status_code == 302
    sub = ReportSubscription.objects.get(user=world.users["CAP"], code="RPT_DAILY")
    assert sub.is_active and sub.hour_local == 6 and "Sent to you" in client.get("/rapports/situation/").content.decode()
    zone = zoneinfo.ZoneInfo(world.port.timezone)
    day = datetime(2026, 11, 19, tzinfo=zone)
    assert services.send_due(day.replace(hour=5)) == 0  # not yet the hour
    mail.outbox.clear()
    assert services.send_due(day.replace(hour=6, minute=1)) == 1
    run = ReportRun.objects.get(scheduled=True)
    note = Notification.objects.get(user=world.users["CAP"], dedupe_key=f"report:{run.reference}")
    assert note.url == f"/rapports/conserves/{run.reference}/"
    assert len(mail.outbox) == 1 and run.reference in mail.outbox[0].body and "MT TEST SPIRIT" not in mail.outbox[0].body
    assert services.send_due(day.replace(hour=9)) == 0  # once a day
    assert services.send_due(day.replace(hour=7) + timedelta(days=1)) == 1
    # weekly and monthly reports cover the week or the month that just ended
    assert services._period_for("WEEKLY", day.date()) == (day.date() - timedelta(days=7), day.date() - timedelta(days=1))
    assert services._period_for("MONTHLY", day.date().replace(day=1)) == (datetime(2026, 10, 1).date(), datetime(2026, 10, 31).date())
    client.post("/rapports/activite/", {"action": "subscribe", "frequency": "WEEKLY", "hour": "7"})
    monday = datetime(2026, 11, 23, 8, tzinfo=zone)
    assert services.send_due(monday - timedelta(days=2)) == 1  # the daily one only: Saturday is not the day of the weekly
    assert services.send_due(monday) == 2
    weekly = ReportRun.objects.filter(code="RPT_ACTIVITY", scheduled=True).get()
    assert weekly.subtitle == "from 16/11/2026 to 22/11/2026"
    # the person stops it; the port may also withdraw the report from the role
    client.post("/rapports/situation/", {"action": "unsubscribe"})
    assert services.send_due(monday + timedelta(days=1)) == 0
    ReportAccess.objects.update_or_create(port=world.port, code="RPT_ACTIVITY", defaults={"reader_roles": ["DIR"]})
    assert services.send_due(monday + timedelta(days=7)) == 0
    assert not ReportSubscription.objects.get(user=world.users["CAP"], code="RPT_ACTIVITY").is_active
    # a report read call by call is not sent on a schedule
    response = client.post("/rapports/escale/", {"action": "subscribe", "frequency": "DAILY", "hour": "6"}, follow=True)
    assert "cannot be sent on a schedule" in response.content.decode()


def test_figures_are_written_for_reading_in_each_language():
    from apps.reporting.templatetags.reports import figure

    with translation.override("fr"):
        assert figure(1234.5) == "1 234,5" and figure(50000) == "50 000" and figure("MT X") == "MT X"
    with translation.override("en"):
        assert figure(1234.5) == "1,234.5" and figure(0.125) == "0.125"
    assert files._latin("Shore − ship → 12 000 ≥ 1") == "Shore - ship -> 12 000 >= 1"
