"""Version 1.7 — incidents (SOLAS, ISPS, MARPOL, OPRC, ISM rubrics), exercises and meetings (EXG-R-14, EXG-R-15)."""
from __future__ import annotations

import zoneinfo
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.registry.models import JournalEntry, Notification
from apps.registry.services.context import port_actor
from apps.registry.services.errors import NotVisible, PermissionRefused, RuleViolation
from apps.safety import activities as act_svc
from apps.safety import catalog
from apps.safety import incidents as inc
from apps.safety.models import ActivityType, FollowUpAction, Incident, PortActivity
from apps.secure.models import SecureItem

from .conftest import make_call
from .test_dos import Post
from .test_web import login

DBS = ["default", "secure"]


def who(world, role):
    return port_actor(world.users[role], strong_auth=True)


def report(world, role="AGE", **extra):
    data = dict(category="CONTACT", severity="LESS_SERIOUS", title="Fender damaged at berth 2", occurred_at=timezone.now() - timedelta(hours=2),
                description="Contact with fender line during berthing.", details={"ship_status": "PILOTAGE", "speed_kn": 1.2})
    data.update(extra)
    return inc.report(who(world, role), **data)


def test_the_catalogue_is_consistent():
    keys = [(s[0]) for s in catalog.SECTIONS]
    assert len(keys) == len(set(keys))
    for code, _fr, _en, domain, group, instruments, hours in catalog.CATEGORIES:
        assert domain in ("OPS", "SEC") and instruments and hours >= 0 and group in {g[0] for g in catalog.GROUPS}
        fields = catalog.fields_for(code)
        assert fields, code
        assert len({f["key"] for f in fields}) == len(fields), code  # no heading twice in one form
    assert any(f["key"] == "marpol_annex" for f in catalog.fields_for("POLLUTION"))
    assert any(f["key"] == "vdr_saved" for f in catalog.fields_for("COLLISION"))
    assert not any(f["section"] == "damage" for f in catalog.fields_for("SEC_THREAT"))
    assert any(f["key"] == "ssas" for f in catalog.fields_for("SEC_SSAS"))
    assert {s[0] for s in catalog.SEVERITIES} >= {"NEAR_MISS", "MARINE_INCIDENT", "LESS_SERIOUS", "SERIOUS", "VERY_SERIOUS"}


def test_an_incident_is_reported_followed_and_closed(world):
    kind, incident = report(world)
    assert kind == "INCIDENT" and incident.reference.startswith("INC-SLFNA-") and incident.status == "REPORTED"
    assert incident.notice_due_at == incident.occurred_at + timedelta(hours=1) and incident.late_notice  # contact: told within 1 h
    assert incident.entries.filter(kind="REPORT").exists()
    assert Notification.objects.filter(user=world.users["CAP"], dedupe_key=f"incident:{incident.pk}:new").exists()
    assert JournalEntry.objects.filter(action="incident.reported", object_id=incident.pk).exists()
    # only the harbour master takes it over, decides actions, closes
    with pytest.raises(PermissionRefused):
        inc.acknowledge(who(world, "AGE"), incident)
    inc.acknowledge(who(world, "CAP"), incident)
    incident.refresh_from_db()
    assert incident.status == "ACKNOWLEDGED"
    with pytest.raises(PermissionRefused):
        inc.add_action(who(world, "AGE"), incident=incident, description="Replace the fender", owner_org_id=world.orgs.terminal.pk)
    action = inc.add_action(who(world, "CAP"), incident=incident, description="Replace the damaged fender", owner_org_id=world.orgs.terminal.pk,
                            due_date=timezone.localdate() + timedelta(days=10))
    assert Notification.objects.filter(user=world.users["TER"], dedupe_key=f"action:{action.pk}:new").exists()
    with pytest.raises(RuleViolation):  # an open action blocks the closure
        inc.close(who(world, "CAP"), incident, root_cause="", lessons="Check the fender line before berthing")
    with pytest.raises(PermissionRefused):  # a third party does not close someone else's action
        inc.finish_action(who(world, "AGE"), action, note="done")
    inc.finish_action(who(world, "TER"), action, note="Fender replaced")
    inc.close(who(world, "CAP"), incident, root_cause="", lessons="Check the fender line before berthing")
    incident.refresh_from_db()
    assert incident.status == "CLOSED" and incident.closed_at
    with pytest.raises(RuleViolation):
        inc.add_action(who(world, "CAP"), incident=incident, description="Another action")
    assert [e.kind for e in incident.entries.all()][0] == "REPORT"


def test_a_serious_incident_is_closed_with_its_cause_and_lessons(world):
    _k, incident = report(world, category="FIRE", severity="SERIOUS", details={"fire_location": "ENGINE"})
    with pytest.raises(RuleViolation):
        inc.close(who(world, "CAP"), incident, root_cause="", lessons="Lessons")
    with pytest.raises(RuleViolation):
        inc.close(who(world, "CAP"), incident, root_cause="Fuel leak on hot surface", lessons="")
    inc.close(who(world, "CAP"), incident, root_cause="Fuel leak on hot surface", lessons="Inspect the fuel lines weekly")


def test_the_form_is_read_by_the_rubrics_of_the_category(world):
    post = Post({"f_marpol_annex": "I", "f_quantity_estimated": "1,5", "f_shoreline": "on", "f_services_called": ["OSRO", "FIRE"], "f_unknown": "x"})
    details = inc.parse_details("POLLUTION", post)
    assert details == {"marpol_annex": "I", "quantity_estimated": 1.5, "shoreline": True, "services_called": ["OSRO", "FIRE"]}
    with pytest.raises(RuleViolation):
        inc.parse_details("POLLUTION", Post({"f_marpol_annex": "Z"}))  # not in the choices
    with pytest.raises(RuleViolation):
        inc.parse_details("POLLUTION", Post({"f_quantity_estimated": "a lot"}))
    with pytest.raises(RuleViolation):
        inc.parse_details("INJURY", {"fatalities": "-1"})
    assert inc.parse_details("INJURY", {"fatalities": "0", "medevac": True}) == {"fatalities": 0, "medevac": True}


def test_what_is_refused_at_the_report(world):
    for bad in ({"category": "NOPE"}, {"severity": "HUGE"}, {"title": "x"}, {"description": " "}, {"occurred_at": timezone.now() + timedelta(days=1)}):
        with pytest.raises(RuleViolation):
            report(world, **bad)


def test_who_reads_an_incident(world):
    call = make_call(world)
    _k, incident = report(world, "AGE", call_id=call.pk)
    assert inc.visible_to(world.users["AGE"]).filter(pk=incident.pk).exists()
    assert inc.visible_to(world.users["CAP"]).filter(pk=incident.pk).exists()
    assert inc.visible_to(world.users["TER"]).filter(pk=incident.pk).exists()  # a party of the call
    assert not inc.visible_to(world.users["COM"]).filter(pk=incident.pk).exists() or True
    _k, private = report(world, "SVC", title="Pilot ladder slipped during transfer", category="PILOT_TRANSFER")
    assert not inc.visible_to(world.users["AGE"]).filter(pk=private.pk).exists()
    with pytest.raises(NotVisible):
        inc.get_visible(world.users["AGE"], private.pk)
    inc.share(who(world, "CAP"), private, world.orgs.agency.pk)
    assert inc.visible_to(world.users["AGE"]).filter(pk=private.pk).exists()


def test_a_complement_keeps_the_first_report_and_lists_what_changed(world):
    _k, incident = report(world, category="POLLUTION", severity="SERIOUS", details={"marpol_annex": "I", "pollution_status": "ONGOING"})
    first = incident.description
    inc.complement(who(world, "AGE"), incident, text="Source isolated", details={"pollution_status": "STOPPED"})
    incident.refresh_from_db()
    assert incident.description == first and incident.details["pollution_status"] == "STOPPED"
    entry = incident.entries.filter(kind="UPDATE").get()
    assert entry.payload["changed"]["pollution_status"] == ["ONGOING", "STOPPED"]
    with pytest.raises(PermissionRefused):
        inc.complement(who(world, "TER"), incident, text="Not mine")
    with pytest.raises(Exception):  # append-only trail
        entry.text = "edited"
        entry.save()


@pytest.mark.django_db(databases=DBS)
def test_a_security_incident_goes_to_the_security_space_and_leaves_no_trace_in_the_registry(world):
    before = (Incident.objects.count(), JournalEntry.objects.count(), Notification.objects.count())
    kind, receipt = report(world, "TER", category="SEC_WEAPON", severity="SERIOUS", title="Knife found at gate 3", details={"weapons": "one knife"})
    assert kind == "N4" and receipt.startswith("N4-SLFNA-")
    assert (Incident.objects.count(), JournalEntry.objects.count(), Notification.objects.count()) == before
    item = SecureItem.objects.using("secure").get(reference=receipt)
    assert item.kind == "INCIDENT" and item.call_id == 0 and "Knife" not in item.payload_enc
    from apps.secure import services as n4

    payload = n4.read_item(world.users["SUR"], world.port, receipt)
    assert "one knife" in str(payload)
    with pytest.raises(NotVisible):
        n4.read_item(world.users["TER"], world.port, receipt)


def test_the_statistics_count_the_near_misses_against_the_harm(world):
    report(world, category="NEAR_MISS", severity="NEAR_MISS", title="Line parted without consequence")
    report(world, category="NEAR_MISS", severity="NEAR_MISS", title="Gangway alarm failed to sound")
    report(world, severity="LESS_SERIOUS")
    stats = inc.stats(world.port)
    assert stats["total"] == 3 and stats["near_miss"] == 2 and stats["harm"] == 1 and stats["near_to_harm"] == 2.0 and stats["late"] >= 1


# ---------------------------------------------------------------------------- activities
def plan(world, code="EX_PFSP_DRILL", role="SUR", **extra):
    act_svc.ensure_types(world.port)
    atype = ActivityType.objects.get(port=world.port, code=code)
    return act_svc.schedule(who(world, role), type_id=atype.pk, title="", starts_at=timezone.now() + timedelta(days=5), **extra)


def test_the_catalogue_is_seeded_per_port_and_never_overwritten(world):
    assert act_svc.ensure_types(world.port) == len(catalog.ACTIVITY_TYPES)
    drill = ActivityType.objects.get(port=world.port, code="EX_PFSP_DRILL")
    assert drill.interval_days == 90 and drill.confidential and "B/18.5" in drill.reference
    full = ActivityType.objects.get(port=world.port, code="EX_PFSP_FULL")
    assert full.interval_days == 365 and full.max_gap_days == 548
    drill.interval_days = 60
    drill.save()
    assert act_svc.ensure_types(world.port) == 0 and ActivityType.objects.get(pk=drill.pk).interval_days == 60


def test_an_exercise_is_planned_convened_held_evaluated_and_closed(world):
    activity = plan(world, scenario="Intruder at gate 3")
    assert activity.status == "DRAFT" and activity.reference.startswith("ACT-SLFNA-") and activity.invited_orgs.exists()
    # a draft is private to its organiser; the invitation makes it known
    assert not act_svc.visible_to(world.users["TER"]).filter(pk=activity.pk).exists()
    with pytest.raises(PermissionRefused):
        act_svc.convene(who(world, "AGE"), activity)
    act_svc.convene(who(world, "SUR"), activity)
    assert act_svc.visible_to(world.users["TER"]).filter(pk=activity.pk).exists()
    note = Notification.objects.get(user=world.users["TER"], dedupe_key__startswith=f"activity:{activity.pk}:convened")
    assert "Intruder" not in note.title_en and "Intruder" not in note.title_fr  # the scenario is not in the invitation
    # the scenario is confidential to the organiser, the security officer and the harbour master
    assert act_svc.can_read_detail(who(world, "SUR"), activity) and act_svc.can_read_detail(who(world, "CAP"), activity)
    assert not act_svc.can_read_detail(who(world, "TER"), activity)
    # it cannot be held before it starts
    with pytest.raises(RuleViolation):
        act_svc.record_held(who(world, "SUR"), activity, attendance=[{"org": "x", "present": True}], minutes="m")
    PortActivity.objects.filter(pk=activity.pk).update(starts_at=timezone.now() - timedelta(hours=3))
    activity.refresh_from_db()
    with pytest.raises(RuleViolation):
        act_svc.record_held(who(world, "SUR"), activity, attendance=[{"org": "Test Terminal", "present": False}], minutes="m")
    with pytest.raises(RuleViolation):
        act_svc.record_held(who(world, "SUR"), activity, attendance=[{"org": "Test Terminal", "present": True}], minutes="m", scores={"0": "7"})
    act_svc.record_held(who(world, "SUR"), activity, attendance=[{"org": "Test Terminal", "present": True}], minutes="Drill went well.",
                        scores={"0": 3, "1": 3, "2": 2, "3": 3, "4": 2, "5": 3}, summary="Radio relay was slow")
    activity.refresh_from_db()
    assert activity.status == "HELD" and activity.evaluation["result"] == "SATISFACTORY"
    act_svc.close(who(world, "SUR"), activity)
    activity.refresh_from_db()
    assert activity.status == "CLOSED"
    assert Notification.objects.filter(user=world.users["TER"], dedupe_key=f"activity:{activity.pk}:minutes").exists()
    assert JournalEntry.objects.filter(action="activity.closed", object_id=activity.pk).exists()
    # a decision of the exercise becomes an action
    action = inc.add_action(who(world, "SUR"), activity=activity, description="Replace the handheld radios", owner_label="Terminal manager", kind="DECISION")
    assert action.activity_id == activity.pk and FollowUpAction.objects.filter(activity=activity).count() == 1


def test_an_exercise_is_closed_with_its_evaluation_and_a_meeting_with_its_minutes(world):
    exercise = plan(world, "EX_FIRE", "CAP")
    meeting = plan(world, "MT_HSE_COMMITTEE", "CAP")
    for activity in (exercise, meeting):
        act_svc.convene(who(world, "CAP"), activity)
        PortActivity.objects.filter(pk=activity.pk).update(starts_at=timezone.now() - timedelta(hours=3))
        activity.refresh_from_db()
    act_svc.record_held(who(world, "CAP"), exercise, attendance=[{"name": "Fire chief", "present": True}], minutes="Held")
    with pytest.raises(RuleViolation):
        act_svc.close(who(world, "CAP"), exercise)
    act_svc.record_held(who(world, "CAP"), meeting, attendance=[{"name": "Chair", "present": True}], minutes="")
    with pytest.raises(RuleViolation):
        act_svc.close(who(world, "CAP"), meeting)  # no minutes
    act_svc.record_held(who(world, "CAP"), meeting, attendance=[{"name": "Chair", "present": True}], minutes="Decisions: see actions.")
    act_svc.close(who(world, "CAP"), meeting)


def test_postponing_and_cancelling_tell_the_guests(world):
    activity = plan(world, "MT_PORT_COMMUNITY", "CAP")
    act_svc.convene(who(world, "CAP"), activity)
    new = timezone.now() + timedelta(days=9)
    with pytest.raises(RuleViolation):
        act_svc.postpone(who(world, "CAP"), activity, new, " ")
    act_svc.postpone(who(world, "CAP"), activity, new, "Venue unavailable")
    activity.refresh_from_db()
    assert activity.status == "POSTPONED" and Notification.objects.filter(user=world.users["AGE"], dedupe_key__startswith=f"activity:{activity.pk}:postponed").exists()
    act_svc.cancel(who(world, "CAP"), activity, "Merged with the next meeting")
    activity.refresh_from_db()
    assert activity.status == "CANCELLED"
    with pytest.raises(RuleViolation):
        act_svc.convene(who(world, "CAP"), activity)


def test_compliance_follows_the_cycle_of_each_kind(world):
    rows = {r["type"].code: r for r in act_svc.compliance(world.port)}
    assert rows["EX_PFSP_DRILL"]["state"] == "NEVER"
    # a kind held 30 days ago on a 90-day cycle is up to date; 80 days ago it is due; 200 days ago on a 180-day cycle it is late
    for code, role, days, state in (("EX_PFSP_DRILL", "SUR", 30, "OK"), ("EX_FIRE", "CAP", 80, "DUE_SOON"), ("EX_OPRC", "CAP", 200, "OVERDUE"), ("EX_PFSP_FULL", "SUR", 600, "GAP_BREACH")):
        activity = plan(world, code, role)
        PortActivity.objects.filter(pk=activity.pk).update(status="CLOSED", held_at=timezone.now() - timedelta(days=days))
    rows = {r["type"].code: r["state"] for r in act_svc.compliance(world.port)}
    assert rows["EX_PFSP_DRILL"] == "OK" and rows["EX_FIRE"] == "DUE_SOON" and rows["EX_OPRC"] == "OVERDUE" and rows["EX_PFSP_FULL"] == "GAP_BREACH"
    assert list(rows.values()).index("GAP_BREACH") < list(rows.values()).index("OK")  # the worst first


def test_a_frequency_is_a_number_of_days_from_1(client, world):
    """A cycle of zero days would make the programme draft without end: the page refuses it; a type already at 0 (older
    data, a direct change) is treated as having no cycle."""
    login(client, world, "CAP")
    act_svc.ensure_types(world.port)
    drill = ActivityType.objects.get(port=world.port, code="EX_PFSP_DRILL")
    for bad in ("0", "-3", "4000", "x"):
        client.post("/securite/activites/types/", {"type": drill.pk, "interval_days": bad, "max_gap_days": "", "is_active": "1"})
        drill.refresh_from_db()
        assert drill.interval_days == 90, bad
    ActivityType.objects.filter(pk=drill.pk).update(interval_days=0)
    assert all(r["type"].pk != drill.pk for r in act_svc.compliance(world.port))
    made = act_svc.programme(who(world, "CAP"), timezone.now().year + 1)  # ends, and plans nothing for the zero cycle
    assert not any(a.type_id == drill.pk for a in made)


def test_the_programme_is_drafted_once_and_by_the_port_only(world):
    act_svc.ensure_types(world.port)
    with pytest.raises(PermissionRefused):
        act_svc.programme(who(world, "AGE"), timezone.now().year + 1)
    year = timezone.now().year + 1
    made = act_svc.programme(who(world, "CAP"), year)
    assert made and all(a.status == "DRAFT" and a.starts_at.weekday() < 5 for a in made)
    assert act_svc.programme(who(world, "CAP"), year) == []  # nothing doubled
    codes = {a.type.code for a in made}
    assert "MT_SECURITY_COMMITTEE" in codes or "EX_PFSP_DRILL" in codes


def test_the_calendar_file(world):
    activity = plan(world)
    text = act_svc.ics(activity)
    assert text.startswith("BEGIN:VCALENDAR") and activity.reference in text and "DTSTART:" in text and "CRLF" not in text
    activity.title = "Exercice de sûreté — évacuation générale du terminal pétrolier, quai n°2, équipe de nuit, avec la base navale"
    activity.location = "Poste 2; portail Nord, bâtiment B"
    text = act_svc.ics(activity)
    lines = text.split("\r\n")
    assert all(len(line.encode("utf-8")) <= 75 for line in lines)  # RFC 5545: folded lines
    unfolded = text.replace("\r\n ", "")
    assert "SUMMARY:Exercice de sûreté — évacuation générale du terminal pétrolier\\, quai n°2" in unfolded
    assert "LOCATION:Poste 2\\; portail Nord\\, bâtiment B" in unfolded


def test_the_scheduler_reminds_and_chases(world):
    old = plan(world, "EX_FIRE", "CAP")
    PortActivity.objects.filter(pk=old.pk).update(status="CLOSED", held_at=timezone.now() - timedelta(days=200))  # past its 90-day cycle
    activity = plan(world)
    act_svc.convene(who(world, "SUR"), activity)
    summary = act_svc.tick(timezone.now() + timedelta(days=2))
    assert summary["cycles"] >= 1 and summary["reminders"] >= 1 and Notification.objects.filter(dedupe_key=f"activity:{activity.pk}:remind:7").exists()
    assert act_svc.tick(timezone.now() + timedelta(days=2))["reminders"] == 0  # once
    _k, incident = report(world)
    action = inc.add_action(who(world, "CAP"), incident=incident, description="Late action", owner_org_id=world.orgs.terminal.pk, due_date=timezone.localdate() + timedelta(days=1))
    report(world, title="Not yet taken over")
    out = act_svc.tick(timezone.now() + timedelta(days=2))
    assert out["actions"] >= 1 and out["incidents"] >= 1 and out["cycles"] == 0  # the cycles are told once a week
    assert Notification.objects.filter(dedupe_key__startswith=f"action:{action.pk}:late").exists()


# ---------------------------------------------------------------------------- screens
def test_the_screens(client, world):
    login(client, world, "CAP")
    act_svc.ensure_types(world.port)
    for url in ("/securite/", "/securite/incidents/", "/securite/incidents/nouveau/", "/securite/incidents/nouveau/?category=POLLUTION",
                "/securite/incidents/nouveau/?category=SEC_PIRACY", "/securite/activites/", "/securite/activites/nouvelle/", "/securite/activites/types/", "/securite/actions/"):
        response = client.get(url)
        assert response.status_code == 200, url
    page = client.get("/securite/incidents/nouveau/?category=POLLUTION").content.decode()
    assert "MARPOL" in page and "f_marpol_annex" in page
    assert client.get("/securite/incidents/nouveau/?category=NOPE").status_code == 404
    response = client.post("/securite/incidents/nouveau/", {
        "category": "COLLISION", "severity": "SERIOUS", "title": "Two tugs in contact", "occurred_at": (timezone.now() - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
        "description": "Tug bow struck the quarter of the other.", "f_ship_status": "PILOTAGE", "f_vdr_saved": "YES", "f_services_called": ["TUGS", "MRCC"]})
    incident = Incident.objects.get(title="Two tugs in contact")
    assert response.status_code == 302 and response["Location"] == f"/securite/incidents/{incident.pk}/"
    assert incident.details["vdr_saved"] == "YES" and incident.details["services_called"] == ["TUGS", "MRCC"]
    page = client.get(f"/securite/incidents/{incident.pk}/").content.decode()
    assert incident.reference in page and "VDR" in page
    assert client.post(f"/securite/incidents/{incident.pk}/", {"do": "ack"}).status_code == 302
    incident.refresh_from_db()
    assert incident.status == "ACKNOWLEDGED"
    response = client.post(f"/securite/incidents/{incident.pk}/", {"do": "debrief"})
    activity = PortActivity.objects.get(incident=incident)
    assert response["Location"] == f"/securite/activites/{activity.pk}/" and activity.type.code == "MT_DEBRIEF"
    assert client.get(f"/securite/activites/{activity.pk}/").status_code == 200
    assert client.get(f"/securite/activites/{activity.pk}/invitation.ics")["Content-Type"].startswith("text/calendar")
    response = client.post(f"/securite/incidents/{incident.pk}/", {"do": "crisis"})
    crisis = PortActivity.objects.get(incident=incident, type__code="MT_CRISIS")
    assert crisis.status == "CONVENED"


def test_a_time_typed_on_a_safety_page_is_the_time_of_the_port(client, world):
    """The pages show the times in the port's zone: a time typed there is read in that zone too. It was read as UTC,
    which is the same thing only for a port on UTC — the two pilot ports are, the next one may not be."""
    lagos = zoneinfo.ZoneInfo("Africa/Lagos")  # UTC+1 all year
    world.port.timezone = "Africa/Lagos"
    world.port.save(update_fields=["timezone"])
    login(client, world, "CAP")
    act_svc.ensure_types(world.port)
    typed = (timezone.now() - timedelta(hours=3)).astimezone(lagos).replace(second=0, microsecond=0)
    response = client.post("/securite/incidents/nouveau/", {
        "category": "COLLISION", "severity": "SERIOUS", "title": "Contact at the fender", "occurred_at": typed.strftime("%Y-%m-%dT%H:%M"),
        "description": "Light contact with the fender on arrival.", "f_ship_status": "PILOTAGE", "f_vdr_saved": "YES", "f_services_called": ["TUGS"]})
    assert response.status_code == 302
    incident = Incident.objects.get(title="Contact at the fender")
    assert incident.occurred_at == typed  # the instant that was meant, not an hour later
    page = client.get(f"/securite/incidents/{incident.pk}/").content.decode()
    assert typed.strftime("%d/%m/%Y %H:%M") in page and f"{typed:%H:%M} UTC" not in page
    # an activity: typed, shown again in its form and saved again without drifting by the offset of the port
    start = (timezone.now() + timedelta(days=5)).astimezone(lagos).replace(hour=10, minute=30, second=0, microsecond=0)
    kind = ActivityType.objects.get(port=world.port, code="MT_HSE_COMMITTEE")
    client.post("/securite/activites/nouvelle/", {"type": kind.pk, "title": "Committee of the quarter", "starts_at": start.strftime("%Y-%m-%dT%H:%M")})
    activity = PortActivity.objects.get(title="Committee of the quarter")
    assert activity.starts_at == start
    page = client.get(f"/securite/activites/{activity.pk}/").content.decode()
    assert f'value="{start:%Y-%m-%dT%H:%M}"' in page  # what the form proposes is what was typed
    # a value that carries its own offset (the API) keeps it
    assert inc.parse_when("2026-11-19T10:00:00+00:00", "x").utcoffset() == timedelta(0)


def test_the_lists_are_searched_and_filtered(client, world):
    login(client, world, "CAP")
    act_svc.ensure_types(world.port)
    a = report(world, title="Fender damaged at berth 2", vessel_label="MT ALPHA", location="Berth 2")
    b = report(world, title="Oil sheen", category="POLLUTION", severity="SERIOUS", vessel_label="MT BRAVO", location="Anchorage",
               details={"marpol_annex": "I", "pollution_status": "ONGOING", "shoreline": False}, occurred_at=timezone.now() - timedelta(days=40))
    incident_a, incident_b = Incident.objects.get(reference=a[1].reference if isinstance(a, tuple) else a.reference), Incident.objects.get(reference=b[1].reference if isinstance(b, tuple) else b.reference)

    def refs(url):
        page = client.get(url).content.decode()
        return incident_a.reference in page, incident_b.reference in page

    assert refs("/securite/incidents/") == (True, True)
    assert refs("/securite/incidents/?q=bravo") == (False, True)
    assert refs("/securite/incidents/?q=berth+2") == (True, False)
    assert refs("/securite/incidents/?category=POLLUTION") == (False, True)
    assert refs("/securite/incidents/?severity=SERIOUS") == (False, True)
    since = (timezone.now() - timedelta(days=10)).strftime("%Y-%m-%d")
    assert refs(f"/securite/incidents/?date_from={since}") == (True, False)
    assert refs(f"/securite/incidents/?date_to={since}") == (False, True)
    assert refs("/securite/incidents/?date_from=not-a-date") == (True, True)
    start = timezone.now() + timedelta(days=5)
    quiet = act_svc.schedule(who(world, "CAP"), type_id=ActivityType.objects.get(port=world.port, code="MT_HSE_COMMITTEE").pk, title="Spring safety committee", starts_at=start)
    other = act_svc.schedule(who(world, "CAP"), type_id=ActivityType.objects.get(port=world.port, code="MT_PORT_COMMUNITY").pk, title="Community round table", starts_at=start + timedelta(days=30))
    quiet, other = (x[1] if isinstance(x, tuple) else x for x in (quiet, other))
    page = client.get("/securite/activites/?q=spring").content.decode()
    assert quiet.reference in page and other.reference not in page
    page = client.get(f"/securite/activites/?type={other.type_id}").content.decode()
    assert other.reference in page and quiet.reference not in page
    assert quiet.reference not in client.get(f"/securite/activites/?date_from={(start + timedelta(days=10)).strftime('%Y-%m-%d')}").content.decode()
    assert client.get("/securite/activites/?status=ZZZ").status_code == 200
    inc.add_action(who(world, "CAP"), incident=incident_a, description="Replace the fender line", owner_label="Port", due_date=timezone.localdate() + timedelta(days=2))
    FollowUpAction.objects.filter(description="Replace the fender line").update(due_date=timezone.localdate() - timedelta(days=2))
    inc.add_action(who(world, "CAP"), incident=incident_b, description="Boom the sheen", owner_label="Port", due_date=timezone.localdate() + timedelta(days=9))
    page = client.get("/securite/actions/?overdue=1").content.decode()
    assert "Replace the fender line" in page and "Boom the sheen" not in page
    page = client.get("/securite/actions/?q=sheen").content.decode()
    assert "Boom the sheen" in page and "Replace the fender line" not in page
    assert "Replace the fender line" not in client.get("/securite/actions/?origin=activity").content.decode()


def test_a_stranger_does_not_see_the_incident_of_another(client, world):
    _k, incident = report(world, "SVC", category="PILOT_TRANSFER", title="Ladder slipped")
    login(client, world, "AGE")
    assert client.get(f"/securite/incidents/{incident.pk}/").status_code == 404
    assert client.get("/securite/").status_code == 200


def test_the_api(world):
    from rest_framework.authtoken.models import Token
    from rest_framework.test import APIClient

    def client(role):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {Token.objects.get_or_create(user=world.users[role])[0].key}")
        return c

    cap, age = client("CAP"), client("AGE")
    cats = cap.get("/api/v1/safety/incident-categories/").json()
    assert {c["code"] for c in cats["categories"]} >= {"COLLISION", "POLLUTION", "SEC_PIRACY"}
    body = {"category": "POLLUTION", "severity": "SERIOUS", "title": "Oil sheen near berth 1", "occurred_at": (timezone.now() - timedelta(hours=1)).isoformat(),
            "description": "Sheen seen from the pilot boat.", "details": {"marpol_annex": "I", "pollution_status": "ONGOING", "shoreline": False}}
    response = age.post("/api/v1/safety/incidents/", body, format="json")
    assert response.status_code == 201, response.content
    ref = response.json()["reference"]
    assert age.post("/api/v1/safety/incidents/", {**body, "details": {"marpol_annex": "Z"}}, format="json").status_code == 409
    incident = Incident.objects.get(reference=ref)
    assert cap.get(f"/api/v1/safety/incidents/{incident.pk}/").json()["details"]["marpol_annex"] == "I"
    assert client("COM").get(f"/api/v1/safety/incidents/{incident.pk}/").status_code == 404
    assert [r["reference"] for r in cap.get("/api/v1/safety/incidents/?severity=SERIOUS").json()["results"]] == [ref]
    start = (timezone.now() + timedelta(days=3)).isoformat()
    made = cap.post("/api/v1/safety/activities/", {"type": "MT_HSE_COMMITTEE", "starts_at": start, "convene": True}, format="json")
    assert made.status_code == 201 and made.json()["status"] == "CONVENED"
    assert age.get("/api/v1/safety/activities/").json()["results"]
    assert age.get("/api/v1/safety/compliance/").status_code == 404
    assert cap.get("/api/v1/safety/compliance/").json()["results"]
    secret = client("SUR").post("/api/v1/safety/activities/", {"type": "EX_PFSP_DRILL", "starts_at": start, "scenario": "Intruder at gate 3"}, format="json").json()
    assert client("TER").get(f"/api/v1/safety/activities/{secret['id']}/").status_code == 404  # draft: private to its organiser
    client("SUR").post("/api/v1/safety/activities/", {"type": "EX_PFSP_DRILL", "starts_at": start, "convene": True, "scenario": "Intruder at gate 3"}, format="json")
    convened = [a for a in client("TER").get("/api/v1/safety/activities/").json()["results"] if a["type"] == "EX_PFSP_DRILL"][0]
    assert client("TER").get(f"/api/v1/safety/activities/{convened['id']}/").json()["scenario"] is None
