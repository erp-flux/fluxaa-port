"""Incident declaration and follow-up (FLX-CDC-002 v1.7, EXG-R-14).

Anyone of the port community reports what happened in the headings of the instruments the category answers to
(``catalog``). A security incident is not kept in the operational registry: it is filed in the encrypted security
space (N4) and the registry keeps no trace of it. The others are followed here — taken over by the harbour master,
investigated, answered by actions with owners and dates, closed with the cause and the lessons.
"""
from __future__ import annotations

from datetime import timedelta
from decimal import InvalidOperation

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.bilingual import both
from apps.core.dates import parse_date, parse_datetime
from apps.core.models import Organization, User
from apps.core.numbers import parse_decimal
from apps.registry.services import journal
from apps.registry.services.calls import next_number
from apps.registry.services.errors import NotVisible, PermissionRefused, RuleViolation
from apps.registry.services.notifications import notify
from apps.registry.services.rights import call_queryset_for_user

from . import catalog
from .models import FollowUpAction, Incident, IncidentEntry

MANAGERS = ("CAP", "APO", "DIR")
SEVERITY_CODES = [s[0] for s in catalog.SEVERITIES]
GRAVE = ("SERIOUS", "VERY_SERIOUS")


def is_manager(actor) -> bool:
    return actor.has(*MANAGERS)


def url_of(incident) -> str:
    return f"/securite/incidents/{incident.pk}/"


# ---------------------------------------------------------------------------- reading the form
def _aware(value: str):
    """A time typed on a screen is the time of the port, as everywhere else in the application (the pages show the
    times in the port's zone); a value that carries its own offset — the API — keeps it. It used to be read as UTC
    while the page showed it in the port's zone: the same thing for a port on UTC, an hour or more apart elsewhere."""
    parsed = parse_datetime((value or "").strip())
    if parsed is None:
        return None
    return parsed if timezone.is_aware(parsed) else timezone.make_aware(parsed, timezone.get_current_timezone())


def parse_when(value: str, label: str):
    when = _aware(value)
    if when is None:
        raise RuleViolation(_("%(label)s: a date and a time are expected.") % {"label": label})
    return when


def parse_details(category: str, data) -> dict:
    """The headings filled in: ``f_<key>`` of a form, or a mapping key → value (API). Empty answers are dropped."""
    web = hasattr(data, "getlist")
    out: dict = {}
    for field in catalog.fields_for(category):
        key, kind = field["key"], field["type"]
        if web:
            raw = data.getlist(f"f_{key}") if kind == "multiselect" else data.get(f"f_{key}")
        else:
            raw = data.get(key)
        if raw in (None, "", [], ()):
            continue
        try:
            if kind == "multiselect":
                values = [raw] if isinstance(raw, str) else list(raw)
                allowed = {c[0] for c in field["choices"]}
                bad = [v for v in values if v not in allowed]
                if bad:
                    raise ValueError(bad)
                out[key] = values
            elif kind == "select":
                if str(raw) not in {c[0] for c in field["choices"]}:
                    raise ValueError(raw)
                out[key] = str(raw)
            elif kind == "boolean":
                out[key] = str(raw).lower() in ("1", "on", "true", "yes", "oui")
            elif kind == "integer":
                number = parse_decimal(str(raw))
                if number < 0 or number != number.to_integral_value():
                    raise ValueError(raw)
                out[key] = int(number)
            elif kind == "number":
                number = parse_decimal(str(raw))
                if number < 0:
                    raise ValueError(raw)
                out[key] = float(number)
            elif kind == "datetime":
                when = _aware(str(raw))
                if when is None:
                    raise ValueError(raw)
                out[key] = when.isoformat()
            else:
                out[key] = str(raw).strip()[:2000]
        except (ValueError, InvalidOperation):
            raise RuleViolation(_("%(label)s: the value is not valid.") % {"label": field["label"]}) from None
    return out


def _vessel_and_call(actor, call_id, vessel_label):
    from apps.registry.models import PortCall

    call = None
    if call_id:
        try:
            call = PortCall.objects.select_related("vessel").get(pk=int(call_id), port=actor.port)
        except (PortCall.DoesNotExist, ValueError):
            raise RuleViolation(_("This call does not exist in the port.")) from None
        if actor.user is not None and not call_queryset_for_user(actor.user).filter(pk=call.pk).exists():
            raise NotVisible()
    return call, (call.vessel if call else None), (call.vessel.name if call else (vessel_label or "").strip()[:160])


# ---------------------------------------------------------------------------- notification of the port
def _managers(port):
    return [u for u in User.objects.filter(organization__port=port, is_active=True, is_integration=False)
            if set(u.roles or []) & set(MANAGERS)]


def tell_managers(port, *, key, fr, en, url, realtime=True, exclude_user=None):
    from apps.registry.models import Notification
    from apps.registry.services.notifications import _send_email_now

    n = 0
    for user in _managers(port):
        if exclude_user is not None and user.pk == exclude_user.pk:
            continue
        try:
            with transaction.atomic():
                note = Notification.objects.create(user=user, call=None, dedupe_key=key[:160], title_fr=fr[:300], title_en=en[:300],
                                                   url=url, realtime=realtime)
        except IntegrityError:
            continue
        n += 1
        if realtime:
            _send_email_now(note)
    return n


def tell_users(users, *, key, fr, en, url, realtime=False):
    from apps.registry.models import Notification

    n = 0
    for user in users:
        try:
            with transaction.atomic():
                Notification.objects.create(user=user, call=None, dedupe_key=key[:160], title_fr=fr[:300], title_en=en[:300],
                                            url=url, realtime=realtime)
        except IntegrityError:
            continue
        n += 1
    return n


# ---------------------------------------------------------------------------- reporting
def _entry(incident, actor, kind, text="", payload=None):
    return IncidentEntry.objects.create(incident=incident, kind=kind, by_label=actor.label,
                                        by_role=(sorted(actor.roles)[0] if actor.roles else ""), text=text, payload=payload or {})


def _check_actor(actor):
    if actor.user is None or actor.org is None:
        raise PermissionRefused(_("An incident is reported from an account of the port."))


def report(actor, *, category: str, severity: str, title: str, occurred_at, description: str, call_id=None,
           vessel_label: str = "", location: str = "", details: dict | None = None, berth_id=None, request=None):
    """Report an incident. Returns ``("INCIDENT", incident)`` or, for a security incident, ``("N4", receipt)``."""
    _check_actor(actor)
    if category not in catalog.CATEGORY:
        raise RuleViolation(_("Choose the category of the incident."))
    if severity not in SEVERITY_CODES:
        raise RuleViolation(_("Choose the severity of the incident."))
    title = " ".join((title or "").split())
    if len(title) < 4:
        raise RuleViolation(_("Give the incident a short title."))
    if not (description or "").strip():
        raise RuleViolation(_("Say what happened."))
    if occurred_at > timezone.now() + timedelta(minutes=5):
        raise RuleViolation(_("The incident cannot be in the future."))
    call, vessel, label = _vessel_and_call(actor, call_id, vessel_label)
    details = details or {}
    if catalog.is_security(category):
        from apps.secure import services as n4

        payload = {"category": category, "category_label": catalog.category_label(category), "severity": severity, "title": title,
                   "occurred_at": occurred_at.isoformat(), "description": description.strip(), "location": location.strip(),
                   "vessel": label, "call_reference": call.reference if call else "", **{f"f_{k}": v for k, v in details.items()}}
        return "N4", n4.deposit_incident(actor, call=call, vessel_label=label, payload=payload, request=request)
    berth = None
    if berth_id:
        from apps.core.models import Berth

        berth = Berth.objects.filter(pk=berth_id, port=actor.port).first()
    port = actor.port
    year = timezone.now().year
    with transaction.atomic():
        number = next_number(port, "INC", year)
        incident = Incident.objects.create(
            port=port, reference=f"INC-{port.code}-{year}-{number:04d}", category=category, severity=severity, call=call, berth=berth,
            vessel=vessel, vessel_label=label, title=title[:200], occurred_at=occurred_at, location=location.strip()[:200],
            description=description.strip(), details=details, reporter_user=actor.user, reporter_label=actor.label, reporter_org=actor.org,
            notice_due_at=occurred_at + timedelta(hours=catalog.notice_hours(category)))
        _entry(incident, actor, IncidentEntry.Kind.REPORT, description.strip(), {"category": category, "severity": severity})
        journal.record(
            port=port, call=call, actor=actor, action="incident.reported", obj=incident, object_kind="incident",
            summary_fr=f"Incident {incident.reference} — {catalog.CATEGORY[category][1]} ({incident.get_severity_label('fr')}) : {incident.title}",
            summary_en=f"Incident {incident.reference} — {catalog.CATEGORY[category][2]} ({incident.get_severity_label('en')}): {incident.title}",
            visible_roles=["CAP", "APO", "DIR"], payload={"category": category, "severity": severity, "late": incident.late_notice})
    grave = severity in GRAVE
    tell_managers(port, key=f"incident:{incident.pk}:new", url=url_of(incident), exclude_user=actor.user,
                  fr=f"{'URGENT — ' if grave else ''}{incident.reference} : {catalog.CATEGORY[category][1]} — {incident.title}",
                  en=f"{'URGENT — ' if grave else ''}{incident.reference}: {catalog.CATEGORY[category][2]} — {incident.title}")
    if call is not None:
        notify(call, ["AGE", "TER"], key=f"incident:{incident.pk}:call", url=url_of(incident), exclude_user=actor.user,
               title_fr=f"{call.reference} : incident déclaré — {incident.title}", title_en=f"{call.reference}: incident reported — {incident.title}")
    return "INCIDENT", incident


# ---------------------------------------------------------------------------- who reads what
def visible_to(user):
    """The incidents a person reads: the port's managers all of them; the others the ones they reported, the ones shared
    with their organisation and those of the calls they take part in."""
    from apps.registry.services.context import port_actor

    actor = port_actor(user)
    qs = Incident.objects.filter(port=actor.port)
    if is_manager(actor) or actor.has("SUR"):
        return qs
    calls = call_queryset_for_user(user).values("pk")
    return qs.filter(Q(reporter_org=actor.org) | Q(shared_with=actor.org) | Q(call__in=calls)).distinct()


def get_visible(user, pk):
    obj = visible_to(user).filter(pk=pk).first()
    if obj is None:
        raise NotVisible()
    return obj


# ---------------------------------------------------------------------------- follow-up
def acknowledge(actor, incident):
    if not is_manager(actor):
        raise PermissionRefused(_("The harbour master takes an incident over."))
    if incident.status != Incident.Status.REPORTED:
        raise RuleViolation(_("This incident has already been taken over."))
    with transaction.atomic():
        incident.status = Incident.Status.ACKNOWLEDGED
        incident.acknowledged_at, incident.acknowledged_by = timezone.now(), actor.label
        incident.save(update_fields=["status", "acknowledged_at", "acknowledged_by"])
        _entry(incident, actor, IncidentEntry.Kind.STATUS, payload={"to": incident.status})
        journal.record(port=incident.port, call=incident.call, actor=actor, action="incident.acknowledged", obj=incident, object_kind="incident",
                       summary_fr=f"Incident {incident.reference} pris en charge", summary_en=f"Incident {incident.reference} taken over",
                       visible_roles=["CAP", "APO", "DIR"])
    if incident.reporter_user:
        tell_users([incident.reporter_user], key=f"incident:{incident.pk}:ack", url=url_of(incident),
                   fr=f"{incident.reference} : pris en charge par la capitainerie", en=f"{incident.reference}: taken over by the harbour master")


def set_status(actor, incident, status: str):
    if not is_manager(actor):
        raise PermissionRefused(_("The harbour master follows an incident through its states."))
    if status not in (Incident.Status.INVESTIGATING, Incident.Status.ACTIONS):
        raise RuleViolation(_("This change of state is not allowed."))
    if incident.status == Incident.Status.CLOSED:
        raise RuleViolation(_("This incident is closed."))
    with transaction.atomic():
        incident.status = status
        if incident.acknowledged_at is None:
            incident.acknowledged_at, incident.acknowledged_by = timezone.now(), actor.label
        incident.save(update_fields=["status", "acknowledged_at", "acknowledged_by"])
        _entry(incident, actor, IncidentEntry.Kind.STATUS, payload={"to": status})
        status_fr, status_en = both(incident.get_status_display)
        journal.record(port=incident.port, call=incident.call, actor=actor, action="incident.status", obj=incident, object_kind="incident",
                       summary_fr=f"Incident {incident.reference} : {status_fr}", summary_en=f"Incident {incident.reference}: {status_en}",
                       visible_roles=["CAP", "APO", "DIR"], payload={"to": status})


def can_complement(actor, incident) -> bool:
    return incident.status != Incident.Status.CLOSED and (is_manager(actor) or (actor.org is not None and incident.reporter_org_id == actor.org.pk))


def complement(actor, incident, *, text: str = "", details: dict | None = None):
    """The reporter adds what is learnt later; the harbour master completes the investigation headings. The first
    report stays as it was written: a complement is a new line of the trail, and the headings changed are listed."""
    if not can_complement(actor, incident):
        raise PermissionRefused(_("Only the reporting organisation and the harbour master complete this incident."))
    details = details or {}
    changed = {k: [incident.details.get(k), v] for k, v in details.items() if incident.details.get(k) != v}
    if not (text or "").strip() and not changed:
        raise RuleViolation(_("Nothing to add."))
    with transaction.atomic():
        if changed:
            incident.details = {**incident.details, **details}
            incident.save(update_fields=["details"])
        _entry(incident, actor, IncidentEntry.Kind.UPDATE, (text or "").strip(), {"changed": changed})
        journal.record(port=incident.port, call=incident.call, actor=actor, action="incident.updated", obj=incident, object_kind="incident",
                       summary_fr=f"Incident {incident.reference} complété ({len(changed)} rubrique(s))", summary_en=f"Incident {incident.reference} completed ({len(changed)} heading(s))",
                       visible_roles=["CAP", "APO", "DIR"], payload={"changed": sorted(changed)})
    if not is_manager(actor):
        tell_managers(incident.port, key=f"incident:{incident.pk}:upd:{incident.entries.count()}", url=url_of(incident), realtime=False,
                      fr=f"{incident.reference} : complément reçu", en=f"{incident.reference}: complement received", exclude_user=actor.user)


def note(actor, incident, text: str):
    if not is_manager(actor):
        raise PermissionRefused(_("Internal notes are kept by the harbour master."))
    if not (text or "").strip():
        raise RuleViolation(_("Write the note."))
    _entry(incident, actor, IncidentEntry.Kind.NOTE, text.strip())


def reclassify(actor, incident, severity: str, reason: str):
    if not is_manager(actor):
        raise PermissionRefused(_("The harbour master classifies an incident."))
    if severity not in SEVERITY_CODES or severity == incident.severity:
        raise RuleViolation(_("Choose another severity."))
    if not (reason or "").strip():
        raise RuleViolation(_("Say why the severity changes."))
    before = incident.severity
    with transaction.atomic():
        incident.severity = severity
        incident.save(update_fields=["severity"])
        _entry(incident, actor, IncidentEntry.Kind.SEVERITY, reason.strip(), {"from": before, "to": severity})
        journal.record(port=incident.port, call=incident.call, actor=actor, action="incident.reclassified", obj=incident, object_kind="incident",
                       summary_fr=f"Incident {incident.reference} reclassé : {before} → {severity}", summary_en=f"Incident {incident.reference} reclassified: {before} → {severity}",
                       visible_roles=["CAP", "APO", "DIR"], payload={"from": before, "to": severity})


def share(actor, incident, organization_id):
    """Tell another party of the port — the terminal, a provider, the owner's agency — so that it reads and completes its side."""
    if not is_manager(actor):
        raise PermissionRefused(_("The harbour master shares an incident."))
    org = Organization.objects.filter(pk=organization_id, port=actor.port, is_active=True).first()
    if org is None:
        raise RuleViolation(_("Choose an organisation of the port."))
    incident.shared_with.add(org)
    _entry(incident, actor, IncidentEntry.Kind.SHARED, payload={"organization": str(org)})
    tell_users(User.objects.filter(organization=org, is_active=True, is_integration=False), key=f"incident:{incident.pk}:share:{org.pk}",
               url=url_of(incident), realtime=True, fr=f"{incident.reference} : la capitainerie vous informe d'un incident — {incident.title}",
               en=f"{incident.reference}: the harbour master informs you of an incident — {incident.title}")


def _owner(actor, owner_org_id, owner_label):
    org = Organization.objects.filter(pk=owner_org_id, port=actor.port).first() if owner_org_id else None
    return org, (owner_label or (str(org) if org else "")).strip()[:200]


def add_action(actor, *, incident=None, activity=None, description: str, due_date=None, owner_org_id=None, owner_label="", kind="CORRECTIVE"):
    if not is_manager(actor) and not (activity is not None and actor.org is not None and activity.organiser_org_id == actor.org.pk):
        raise PermissionRefused(_("Actions are decided by the harbour master or the organiser."))
    description = " ".join((description or "").split())
    if len(description) < 4:
        raise RuleViolation(_("Describe the action."))
    if incident is not None and incident.status == Incident.Status.CLOSED:
        raise RuleViolation(_("This incident is closed."))
    if isinstance(due_date, str):
        due_date = parse_date(due_date) if due_date else None
    if due_date is not None and due_date < timezone.localdate():
        raise RuleViolation(_("The due date is in the past."))
    org, label = _owner(actor, owner_org_id, owner_label)
    if not label:
        raise RuleViolation(_("Name who owns the action."))
    with transaction.atomic():
        action = FollowUpAction.objects.create(port=actor.port, incident=incident, activity=activity, description=description[:400], kind=kind,
                                               owner_org=org, owner_label=label, due_date=due_date, created_by_label=actor.label)
        if incident is not None:
            _entry(incident, actor, IncidentEntry.Kind.NOTE, f"{_('Action')} : {description}", {"action": action.pk})
            if incident.status in (Incident.Status.ACKNOWLEDGED, Incident.Status.INVESTIGATING, Incident.Status.REPORTED):
                incident.status = Incident.Status.ACTIONS
                incident.save(update_fields=["status"])
        journal.record(port=actor.port, call=incident.call if incident else None, actor=actor, action="safety.action_created", obj=action, object_kind="action",
                       summary_fr=f"Action décidée : {description[:200]}", summary_en=f"Action decided: {description[:200]}", visible_roles=["CAP", "APO", "DIR"])
    if org is not None:
        link = url_of(incident) if incident else f"/securite/activites/{activity.pk}/"
        tell_users(User.objects.filter(organization=org, is_active=True, is_integration=False), key=f"action:{action.pk}:new", url=link, realtime=True,
                   fr=f"Action à mener : {description[:160]}" + (f" (avant le {due_date:%d/%m/%Y})" if due_date else ""),
                   en=f"Action for you: {description[:160]}" + (f" (by {due_date:%Y-%m-%d})" if due_date else ""))
    return action


def can_close_action(actor, action) -> bool:
    return is_manager(actor) or (actor.org is not None and action.owner_org_id == actor.org.pk)


def finish_action(actor, action, *, note: str = "", cancel: bool = False):
    if not can_close_action(actor, action):
        raise PermissionRefused(_("Only the owner of the action or the harbour master closes it."))
    if action.status != FollowUpAction.Status.OPEN:
        raise RuleViolation(_("This action is already closed."))
    if cancel and not is_manager(actor):
        raise PermissionRefused(_("Only the harbour master cancels an action."))
    if not cancel and not (note or "").strip():
        raise RuleViolation(_("Say what was done."))
    action.status = FollowUpAction.Status.CANCELLED if cancel else FollowUpAction.Status.DONE
    action.done_at, action.done_note = timezone.now(), (note or "").strip()[:400]
    action.save(update_fields=["status", "done_at", "done_note"])
    journal.record(port=actor.port, call=action.incident.call if action.incident else None, actor=actor, action="safety.action_closed", obj=action,
                   object_kind="action", summary_fr=f"Action {'annulée' if cancel else 'réalisée'} : {action.description[:200]}",
                   summary_en=f"Action {'cancelled' if cancel else 'done'}: {action.description[:200]}", visible_roles=["CAP", "APO", "DIR"])


def close(actor, incident, *, root_cause: str, lessons: str):
    if not is_manager(actor):
        raise PermissionRefused(_("The harbour master closes an incident."))
    if incident.status == Incident.Status.CLOSED:
        raise RuleViolation(_("This incident is already closed."))
    if incident.actions.filter(status=FollowUpAction.Status.OPEN).exists():
        raise RuleViolation(_("Actions are still open: finish or cancel them first."))
    root_cause, lessons = (root_cause or "").strip(), (lessons or "").strip()
    if incident.severity in GRAVE and not root_cause:
        raise RuleViolation(_("A serious incident is closed with its cause."))
    if not lessons:
        raise RuleViolation(_("Write the lessons — even for a near miss: that is what the file is for."))
    with transaction.atomic():
        incident.status, incident.closed_at, incident.root_cause, incident.lessons = Incident.Status.CLOSED, timezone.now(), root_cause, lessons
        incident.save(update_fields=["status", "closed_at", "root_cause", "lessons"])
        _entry(incident, actor, IncidentEntry.Kind.CLOSURE, lessons, {"root_cause": root_cause})
        journal.record(port=incident.port, call=incident.call, actor=actor, action="incident.closed", obj=incident, object_kind="incident",
                       summary_fr=f"Incident {incident.reference} clos", summary_en=f"Incident {incident.reference} closed", visible_roles=["CAP", "APO", "DIR"])


# ---------------------------------------------------------------------------- reading the figures
def stats(port, *, since=None) -> dict:
    """The incidents of the port, by category and severity, with the ratio of near misses to damage-causing events
    (the "pyramid": a port that reports many near misses is one that learns), the delay to take over and the late reports."""
    qs = Incident.objects.filter(port=port)
    if since is not None:
        qs = qs.filter(occurred_at__gte=since)
    rows = list(qs)
    by_cat: dict = {}
    for i in rows:
        by_cat[i.category] = by_cat.get(i.category, 0) + 1
    by_sev = {s: sum(1 for i in rows if i.severity == s) for s in SEVERITY_CODES}
    near = by_sev["NEAR_MISS"]
    harm = by_sev["LESS_SERIOUS"] + by_sev["SERIOUS"] + by_sev["VERY_SERIOUS"]
    delays = [(i.acknowledged_at - i.reported_at).total_seconds() / 3600 for i in rows if i.acknowledged_at]
    return {"total": len(rows), "open": sum(1 for i in rows if i.is_open), "by_category": sorted(by_cat.items(), key=lambda kv: -kv[1]),
            "by_severity": by_sev, "near_miss": near, "harm": harm, "near_to_harm": round(near / harm, 1) if harm else None,
            "mean_ack_hours": round(sum(delays) / len(delays), 1) if delays else None, "late": sum(1 for i in rows if i.late_notice),
            "overdue_actions": FollowUpAction.objects.filter(port=port, status="OPEN", due_date__lt=timezone.localdate()).count()}
