"""What a port plans, organises, conducts and follows: exercises, trainings, audits, inspections and meetings
(FLX-CDC-002 v1.7, EXG-R-15).

A port keeps a catalogue of activity types — seeded from the instruments (ISPS Code B/18 for security drills and
exercises, OPRC for pollution, the port's own emergency plan) — whose frequencies it adjusts. From it the platform
shows what is up to date and what is overdue, drafts the year's programme, convenes the participants, keeps the
agenda, the attendance, the minutes and the evaluation, and turns the decisions into actions with owners and dates.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.models import Organization, User
from apps.registry.services import journal
from apps.registry.services.calls import next_number
from apps.registry.services.errors import NotVisible, PermissionRefused, RuleViolation

from . import catalog
from .incidents import MANAGERS, is_manager, tell_managers, tell_users
from .models import ActivityType, FollowUpAction, PortActivity

SCORES = (0, 1, 2, 3)
DUE_SOON_RATIO = 0.85


def url_of(activity) -> str:
    return f"/securite/activites/{activity.pk}/"


def ensure_types(port) -> int:
    """Seed the catalogue of a port once; a port adjusts it afterwards and its choices are never overwritten."""
    created = 0
    for (code, family, domain, fr, en, ref, interval, gap, hours, confidential, organisers, invitees, agenda, criteria) in catalog.ACTIVITY_TYPES:
        _obj, new = ActivityType.objects.get_or_create(port=port, code=code, defaults={
            "family": family, "domain": domain, "name_fr": fr, "name_en": en, "reference": ref, "reference_en": catalog.REFERENCE_EN.get(code, ""), "interval_days": interval, "max_gap_days": gap,
            "duration_hours": hours, "confidential": confidential, "organiser_roles": organisers, "invite_roles": invitees,
            "agenda": [list(a) for a in agenda], "criteria": [list(c) for c in criteria]})
        created += int(new)
    return created


# ---------------------------------------------------------------------------- who
def can_organise(actor, atype) -> bool:
    return is_manager(actor) or actor.has(*atype.organiser_roles)


def is_organiser(actor, activity) -> bool:
    return is_manager(actor) or (actor.org is not None and activity.organiser_org_id == actor.org.pk)


def can_read_detail(actor, activity) -> bool:
    """The scenario and the evaluation of a confidential activity (a security drill) are read by the organiser, the port's
    security officer and the harbour master only: those taking part learn the day, the place and their part, not the scenario."""
    if not activity.type.confidential:
        return True
    return is_organiser(actor, activity) or actor.has("SUR", "CAP", "APO")


def visible_to(user):
    from apps.registry.services.context import port_actor

    actor = port_actor(user)
    qs = PortActivity.objects.filter(port=actor.port).select_related("type")
    if is_manager(actor) or actor.has("SUR"):
        return qs
    return qs.filter(Q(organiser_org=actor.org) | (Q(invited_orgs=actor.org) & ~Q(status="DRAFT"))).distinct()


def get_visible(user, pk):
    obj = visible_to(user).filter(pk=pk).first()
    if obj is None:
        raise NotVisible()
    return obj


def default_invitees(port, roles) -> list[Organization]:
    wanted = set(roles)
    ids = {u.organization_id for u in User.objects.filter(organization__port=port, is_active=True, is_integration=False) if set(u.roles or []) & wanted}
    return list(Organization.objects.filter(pk__in=ids, is_active=True))


# ---------------------------------------------------------------------------- planning
def _clean_agenda(items) -> list[dict]:
    out = []
    for it in items or []:
        title = " ".join(str(it.get("title", it) if isinstance(it, dict) else it).split())[:200]
        if title:
            out.append({"title": title, "notes": str(it.get("notes", "") if isinstance(it, dict) else "")[:1000]})
    return out


def schedule(actor, *, type_id, title: str, starts_at, ends_at=None, location: str = "", call_id=None, incident_id=None,
             objectives: str = "", scenario: str = "", invited_ids=None, agenda=None) -> PortActivity:
    from apps.registry.models import PortCall

    from .models import Incident

    atype = ActivityType.objects.filter(pk=type_id, port=actor.port, is_active=True).first()
    if atype is None:
        raise RuleViolation(_("Choose the kind of activity."))
    if not can_organise(actor, atype):
        raise PermissionRefused(_("Your role does not organise this kind of activity."))
    if actor.org is None or actor.user is None:
        raise PermissionRefused(_("An activity is organised from an account of the port."))
    title = " ".join((title or atype.name).split())[:200]
    if starts_at < timezone.now() - timedelta(hours=1):
        raise RuleViolation(_("The start is in the past: record what already took place as an activity held, from the programme."))
    if ends_at is None:
        ends_at = starts_at + timedelta(hours=atype.duration_hours)
    if ends_at <= starts_at:
        raise RuleViolation(_("The end must follow the start."))
    call = PortCall.objects.filter(pk=call_id, port=actor.port).first() if call_id else None
    incident = Incident.objects.filter(pk=incident_id, port=actor.port).first() if incident_id else None
    year = starts_at.year
    with transaction.atomic():
        number = next_number(actor.port, "ACT", year)
        activity = PortActivity.objects.create(
            port=actor.port, type=atype, reference=f"ACT-{actor.port.code}-{year}-{number:04d}", title=title, starts_at=starts_at, ends_at=ends_at,
            location=(location or "").strip()[:200], call=call, incident=incident, organiser_org=actor.org, organiser_label=actor.label,
            objectives=(objectives or "").strip(), scenario=(scenario or "").strip(),
            agenda=_clean_agenda(agenda if agenda is not None else [{"title": fr if _is_fr() else en} for fr, en in atype.agenda]))
        orgs = Organization.objects.filter(pk__in=invited_ids or [], port=actor.port, is_active=True) if invited_ids else default_invitees(actor.port, atype.invite_roles)
        activity.invited_orgs.set(orgs)
        journal.record(port=actor.port, call=call, actor=actor, action="activity.scheduled", obj=activity, object_kind="activity",
                       summary_fr=f"{atype.name_fr} prévu(e) le {starts_at:%d/%m/%Y %H:%M} UTC : {title}", summary_en=f"{atype.name_en} planned for {starts_at:%Y-%m-%d %H:%M} UTC: {title}",
                       visible_roles=list(MANAGERS) + ["SUR"], payload={"type": atype.code})
    return activity


def _is_fr() -> bool:
    from django.utils import translation

    return not (translation.get_language() or "fr").startswith("en")


def update(actor, activity, *, title=None, starts_at=None, ends_at=None, location=None, objectives=None, scenario=None, agenda=None, invited_ids=None):
    if not is_organiser(actor, activity):
        raise PermissionRefused(_("Only the organiser changes the preparation."))
    if not activity.is_planned:
        raise RuleViolation(_("This activity can no longer be changed."))
    if title:
        activity.title = " ".join(title.split())[:200]
    if starts_at is not None:
        activity.starts_at = starts_at
        activity.ends_at = ends_at or starts_at + timedelta(hours=activity.type.duration_hours)
    if location is not None:
        activity.location = location.strip()[:200]
    if objectives is not None:
        activity.objectives = objectives.strip()
    if scenario is not None:
        activity.scenario = scenario.strip()
    if agenda is not None:
        activity.agenda = _clean_agenda(agenda)
    if activity.ends_at and activity.ends_at <= activity.starts_at:
        raise RuleViolation(_("The end must follow the start."))
    activity.save()
    if invited_ids is not None:
        activity.invited_orgs.set(Organization.objects.filter(pk__in=invited_ids, port=activity.port, is_active=True))


def _invitee_users(activity):
    return list(User.objects.filter(organization__in=activity.invited_orgs.all(), is_active=True, is_integration=False))


def convene(actor, activity):
    """Send the invitation: the day, the place and the agenda. A confidential activity's scenario is never in the message."""
    if not is_organiser(actor, activity):
        raise PermissionRefused(_("Only the organiser convenes."))
    if activity.status not in (PortActivity.Status.DRAFT, PortActivity.Status.POSTPONED):
        raise RuleViolation(_("This activity is already convened."))
    if activity.starts_at < timezone.now():
        raise RuleViolation(_("The start is in the past."))
    if not activity.invited_orgs.exists():
        raise RuleViolation(_("Invite at least one organisation."))
    with transaction.atomic():
        activity.status = PortActivity.Status.CONVENED
        activity.save(update_fields=["status"])
        journal.record(port=activity.port, call=activity.call, actor=actor, action="activity.convened", obj=activity, object_kind="activity",
                       summary_fr=f"Convocation : {activity.title} le {activity.starts_at:%d/%m/%Y %H:%M} UTC", summary_en=f"Convened: {activity.title} on {activity.starts_at:%Y-%m-%d %H:%M} UTC",
                       visible_roles=list(MANAGERS) + ["SUR"])
    tell_users(_invitee_users(activity), key=f"activity:{activity.pk}:convened:{activity.starts_at:%Y%m%d%H%M}", url=url_of(activity), realtime=True,
               fr=f"Convocation — {activity.type.name_fr} : {activity.title}, le {activity.starts_at:%d/%m/%Y à %H:%M} UTC" + (f", {activity.location}" if activity.location else ""),
               en=f"Invitation — {activity.type.name_en}: {activity.title}, {activity.starts_at:%Y-%m-%d at %H:%M} UTC" + (f", {activity.location}" if activity.location else ""))


def postpone(actor, activity, new_start, reason: str):
    if not is_organiser(actor, activity):
        raise PermissionRefused(_("Only the organiser postpones."))
    if not activity.is_planned:
        raise RuleViolation(_("This activity can no longer be postponed."))
    if not (reason or "").strip():
        raise RuleViolation(_("Say why."))
    if new_start < timezone.now():
        raise RuleViolation(_("The new date is in the past."))
    was_convened = activity.status != PortActivity.Status.DRAFT
    old = activity.starts_at
    activity.starts_at, activity.ends_at = new_start, new_start + timedelta(hours=activity.type.duration_hours)
    activity.status, activity.reason, activity.reminded = PortActivity.Status.POSTPONED, reason.strip()[:300], []
    activity.save()
    journal.record(port=activity.port, call=activity.call, actor=actor, action="activity.postponed", obj=activity, object_kind="activity",
                   summary_fr=f"Reporté : {activity.title} ({old:%d/%m} → {new_start:%d/%m/%Y})", summary_en=f"Postponed: {activity.title} ({old:%m-%d} → {new_start:%Y-%m-%d})",
                   visible_roles=list(MANAGERS) + ["SUR"], payload={"reason": activity.reason})
    if was_convened:
        tell_users(_invitee_users(activity), key=f"activity:{activity.pk}:postponed:{new_start:%Y%m%d%H%M}", url=url_of(activity), realtime=True,
                   fr=f"Reporté — {activity.title} : nouvelle date {new_start:%d/%m/%Y à %H:%M} UTC ({activity.reason})",
                   en=f"Postponed — {activity.title}: new date {new_start:%Y-%m-%d at %H:%M} UTC ({activity.reason})")


def cancel(actor, activity, reason: str):
    if not is_organiser(actor, activity):
        raise PermissionRefused(_("Only the organiser cancels."))
    if not activity.is_planned:
        raise RuleViolation(_("This activity can no longer be cancelled."))
    if not (reason or "").strip():
        raise RuleViolation(_("Say why."))
    was_convened = activity.status != PortActivity.Status.DRAFT
    activity.status, activity.reason = PortActivity.Status.CANCELLED, reason.strip()[:300]
    activity.save(update_fields=["status", "reason"])
    journal.record(port=activity.port, call=activity.call, actor=actor, action="activity.cancelled", obj=activity, object_kind="activity",
                   summary_fr=f"Annulé : {activity.title}", summary_en=f"Cancelled: {activity.title}", visible_roles=list(MANAGERS) + ["SUR"],
                   payload={"reason": activity.reason})
    if was_convened:
        tell_users(_invitee_users(activity), key=f"activity:{activity.pk}:cancelled", url=url_of(activity), realtime=True,
                   fr=f"Annulé — {activity.title} ({activity.reason})", en=f"Cancelled — {activity.title} ({activity.reason})")


# ---------------------------------------------------------------------------- holding it
def result_of(scores: dict) -> str:
    values = [v for v in scores.values() if v is not None]
    if not values:
        return ""
    mean = sum(values) / len(values)
    return "SATISFACTORY" if mean >= 2.5 else "TO_IMPROVE" if mean >= 1.5 else "INSUFFICIENT"


def record_held(actor, activity, *, held_at=None, attendance=None, agenda=None, minutes: str = "", scores: dict | None = None, summary: str = ""):
    """The activity took place: who came, what was said, how the exercise went. Until closed the record can be completed."""
    if not is_organiser(actor, activity):
        raise PermissionRefused(_("Only the organiser records the activity."))
    if activity.status not in (PortActivity.Status.CONVENED, PortActivity.Status.DRAFT, PortActivity.Status.POSTPONED, PortActivity.Status.HELD):
        raise RuleViolation(_("This activity cannot be recorded."))
    held_at = held_at or activity.starts_at
    if held_at > timezone.now() + timedelta(minutes=5):
        raise RuleViolation(_("The activity has not taken place yet."))
    attendance = [{"org": str(a.get("org", ""))[:120], "name": str(a.get("name", ""))[:120], "present": bool(a.get("present"))} for a in (attendance or [])
                  if a.get("org") or a.get("name")]
    if not any(a["present"] for a in attendance):
        raise RuleViolation(_("Record who was present."))
    clean_scores = {}
    for key, value in (scores or {}).items():
        if value in (None, ""):
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise RuleViolation(_("A score is 0, 1, 2 or 3.")) from None
        if number not in SCORES:
            raise RuleViolation(_("A score is 0, 1, 2 or 3."))
        clean_scores[str(key)] = number
    with transaction.atomic():
        activity.status, activity.held_at = PortActivity.Status.HELD, held_at
        activity.attendance = attendance
        if agenda is not None:
            activity.agenda = [{"title": a.get("title", ""), "notes": str(a.get("notes", ""))[:2000]} for a in agenda if a.get("title")]
        activity.minutes = (minutes or "").strip()
        if clean_scores or summary:
            activity.evaluation = {"scores": clean_scores, "summary": (summary or "").strip(), "result": result_of(clean_scores)}
        activity.save()
        journal.record(port=activity.port, call=activity.call, actor=actor, action="activity.held", obj=activity, object_kind="activity",
                       summary_fr=f"Tenu(e) : {activity.title} ({sum(1 for a in attendance if a['present'])} présent(s))",
                       summary_en=f"Held: {activity.title} ({sum(1 for a in attendance if a['present'])} present)", visible_roles=list(MANAGERS) + ["SUR"])


def close(actor, activity):
    """Closing seals the minutes — the minutes go to those invited — and, for an exercise, requires its evaluation."""
    if not is_organiser(actor, activity):
        raise PermissionRefused(_("Only the organiser closes."))
    if activity.status != PortActivity.Status.HELD:
        raise RuleViolation(_("Record the activity as held first."))
    if not activity.minutes.strip():
        raise RuleViolation(_("Write the minutes before closing."))
    if activity.type.family == "EXERCISE" and not activity.evaluation.get("scores"):
        raise RuleViolation(_("An exercise is closed with its evaluation."))
    with transaction.atomic():
        activity.status, activity.closed_at = PortActivity.Status.CLOSED, timezone.now()
        activity.save(update_fields=["status", "closed_at"])
        journal.record(port=activity.port, call=activity.call, actor=actor, action="activity.closed", obj=activity, object_kind="activity",
                       summary_fr=f"Clôturé(e) : {activity.title}", summary_en=f"Closed: {activity.title}", visible_roles=list(MANAGERS) + ["SUR"],
                       payload={"result": activity.evaluation.get("result", "")})
    tell_users(_invitee_users(activity), key=f"activity:{activity.pk}:minutes", url=url_of(activity), realtime=False,
               fr=f"Compte rendu disponible — {activity.title}", en=f"Minutes available — {activity.title}")


# ---------------------------------------------------------------------------- compliance and programme
def compliance(port, now=None) -> list[dict]:
    """Per kind of activity with a frequency: the last one held, the next planned, and where the port stands."""
    now = now or timezone.now()
    ensure_types(port)
    rows = []
    for atype in ActivityType.objects.filter(port=port, is_active=True, interval_days__gte=1):
        last = PortActivity.objects.filter(type=atype, status__in=("HELD", "CLOSED")).order_by("-held_at").first()
        nxt = PortActivity.objects.filter(type=atype, status__in=PortActivity.PLANNED, starts_at__gte=now).order_by("starts_at").first()
        since = (now - last.held_at).days if last and last.held_at else None
        if since is None:
            state = "NEVER"
        elif atype.max_gap_days and since > atype.max_gap_days:
            state = "GAP_BREACH"
        elif since > atype.interval_days:
            state = "OVERDUE"
        elif since >= DUE_SOON_RATIO * atype.interval_days:
            state = "DUE_SOON"
        else:
            state = "OK"
        rows.append({"type": atype, "last": last, "next": nxt, "days_since": since, "state": state,
                     "due_on": (last.held_at + timedelta(days=atype.interval_days)).date() if last and last.held_at else None})
    order = {"GAP_BREACH": 0, "OVERDUE": 1, "NEVER": 2, "DUE_SOON": 3, "OK": 4}
    return sorted(rows, key=lambda r: (order[r["state"]], r["type"].name))


def programme(actor, year: int) -> list[PortActivity]:
    """Draft the year's programme: for each kind with a frequency, the occurrences it needs that are not already planned."""
    if not is_manager(actor):
        raise PermissionRefused(_("The programme is drafted by the harbour master or the port authority."))
    ensure_types(actor.port)
    created = []
    year_start = datetime(year, 1, 1, 9, 0, tzinfo=dt_timezone.utc)
    year_end = datetime(year, 12, 31, 23, 59, tzinfo=dt_timezone.utc)
    now = timezone.now()
    for atype in ActivityType.objects.filter(port=actor.port, is_active=True, interval_days__gte=1):  # a cycle of days, never zero
        if not can_organise(actor, atype):
            continue
        last = PortActivity.objects.filter(type=atype, status__in=("HELD", "CLOSED")).order_by("-held_at").first()
        cursor = max(year_start, (last.held_at + timedelta(days=atype.interval_days)) if last and last.held_at else year_start, now + timedelta(days=1))
        step = timedelta(days=atype.interval_days)
        while cursor <= year_end:
            day = cursor
            while day.weekday() >= 5:
                day += timedelta(days=1)
            near = PortActivity.objects.filter(type=atype, status__in=("DRAFT", "CONVENED", "POSTPONED"),
                                               starts_at__gte=day - step / 2, starts_at__lte=day + step / 2).exists()
            if not near and day <= year_end:
                created.append(schedule(actor, type_id=atype.pk, title=f"{atype.name} — {day:%m/%Y}", starts_at=day))
            cursor += step
    return created


def ics(activity) -> str:
    def fmt(d):
        return d.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    def esc(t):
        return str(t).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

    end = activity.ends_at or activity.starts_at + timedelta(hours=activity.type.duration_hours)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//FLUXAA Port//Activities//EN", "BEGIN:VEVENT", f"UID:{activity.reference}@fluxaa-port",
             f"DTSTAMP:{fmt(timezone.now())}", f"DTSTART:{fmt(activity.starts_at)}", f"DTEND:{fmt(end)}", f"SUMMARY:{esc(activity.title)}",
             f"LOCATION:{esc(activity.location)}", f"DESCRIPTION:{esc(activity.type.name + ' — ' + activity.reference)}",
             f"STATUS:{'CANCELLED' if activity.status == 'CANCELLED' else 'CONFIRMED' if activity.status != 'DRAFT' else 'TENTATIVE'}", "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


def _fold(line: str) -> str:
    """RFC 5545 §3.1: content lines of at most 75 octets, continued on lines starting with a space."""
    data = line.encode("utf-8")
    if len(data) <= 75:
        return line
    parts, start, limit = [], 0, 75
    while start < len(data):
        end = min(start + limit, len(data))
        while end < len(data) and (data[end] & 0xC0) == 0x80:  # never cut a UTF-8 character
            end -= 1
        parts.append(data[start:end].decode("utf-8"))
        start, limit = end, 74  # the continuation lines begin with one space
    return "\r\n ".join(parts)


# ---------------------------------------------------------------------------- scheduler
def tick(now=None) -> dict:
    """Reminders (7 days and 1 day before), actions past their date, incidents not taken over in time, cycles overdue."""
    now = now or timezone.now()
    out = {"reminders": 0, "actions": 0, "incidents": 0, "cycles": 0}
    for activity in PortActivity.objects.filter(status="CONVENED", starts_at__gt=now, starts_at__lte=now + timedelta(days=7)).select_related("type"):
        days = 1 if activity.starts_at - now <= timedelta(days=1) else 7
        if days in activity.reminded:
            continue
        activity.reminded = [*activity.reminded, days]
        activity.save(update_fields=["reminded"])
        out["reminders"] += tell_users(_invitee_users(activity), key=f"activity:{activity.pk}:remind:{days}", url=url_of(activity), realtime=days == 1,
                                       fr=f"Rappel — {activity.title} le {activity.starts_at:%d/%m/%Y à %H:%M} UTC", en=f"Reminder — {activity.title} on {activity.starts_at:%Y-%m-%d at %H:%M} UTC")
    today = now.date()
    for action in FollowUpAction.objects.filter(status="OPEN", due_date__lt=today).select_related("owner_org", "port", "incident", "activity"):
        link = f"/securite/incidents/{action.incident_id}/" if action.incident_id else f"/securite/activites/{action.activity_id}/" if action.activity_id else "/securite/actions/"
        users = list(User.objects.filter(organization=action.owner_org, is_active=True, is_integration=False)) if action.owner_org_id else []
        out["actions"] += tell_users(users, key=f"action:{action.pk}:late:{today:%Y%m%d}", url=link, realtime=True,
                                     fr=f"Action en retard (échéance {action.due_date:%d/%m/%Y}) : {action.description[:160]}",
                                     en=f"Action overdue (due {action.due_date:%Y-%m-%d}): {action.description[:160]}")
    from .models import Incident

    for incident in Incident.objects.filter(status="REPORTED", notice_due_at__lt=now).select_related("port"):
        out["incidents"] += tell_managers(incident.port, key=f"incident:{incident.pk}:unacknowledged", url=f"/securite/incidents/{incident.pk}/",
                                          fr=f"{incident.reference} : incident non pris en charge — {incident.title}", en=f"{incident.reference}: incident not taken over — {incident.title}")
    from apps.core.models import Port

    week = now.isocalendar()
    for port in Port.objects.all():
        late = [r for r in compliance(port, now) if r["state"] in ("OVERDUE", "GAP_BREACH")]
        if late:
            names = ", ".join(r["type"].name_fr for r in late[:4])
            names_en = ", ".join(r["type"].name_en for r in late[:4])
            out["cycles"] += tell_managers(port, key=f"safety:cycles:{week.year}{week.week}", url="/securite/activites/", realtime=False,
                                           fr=f"Exercices et réunions en retard sur leur cycle : {names}", en=f"Exercises and meetings behind their cycle: {names_en}")
    return out
