"""Keeping reports and sending them on a schedule (v1.9)."""
from __future__ import annotations

import logging
import zoneinfo
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from apps.registry.services import journal
from apps.registry.services.calls import next_number
from apps.registry.services.context import port_actor
from apps.registry.services.errors import PermissionRefused, RuleViolation

from . import (
    builders,  # noqa: F401  (registers the catalogue)
    core,
)
from .models import ReportRun, ReportSubscription

log = logging.getLogger(__name__)
SUBSCRIBABLE = ("DAILY", "WEEKLY", "MONTHLY")


# ------------------------------------------------------------------------------------------------ keeping a run
def archive(actor, report: dict, params: core.Params, *, scheduled: bool = False, request=None) -> ReportRun:
    """Keep the report as it was read: numbered, fingerprinted, written once. The run holds what its reader was
    entitled to read; it is read again by that reader and by the colleagues of the same organisation who hold the
    same roles (see ``can_read_run``)."""
    port = actor.port
    year = timezone.localtime(timezone.now()).year
    with transaction.atomic():
        number = next_number(port, "RPT", year)
        reference = f"RPT-{port.code}-{year}-{number:05d}"
        stored = {**report, "reference": reference}
        run = ReportRun.objects.create(
            port=port, reference=reference, code=report["code"], title=report["title"][:200], subtitle=report["subtitle"][:300],
            params=params.stored(), payload=stored, sha256=report["sha256"], language="fr" if core.fr() else "en",
            generated_by=actor.user, author_label=actor.label[:200], reader_roles=sorted(actor.roles),
            organization=actor.org, scheduled=scheduled)
        journal.audit(port=port, user=actor.user, action="report.archived", object_kind="report", detail=f"{reference} {report['code']}",
                      request=request)
    return run


def can_read_run(user, run: ReportRun) -> bool:
    """A kept report shows what its author could read: it is read again by the author, and by a person of the same
    organisation who holds every role the author held and may still read this report."""
    if user is None or not user.is_authenticated or user.port is None or run.port_id != user.port.pk:
        return False
    if run.generated_by_id == user.pk:
        return True
    if run.organization_id is None or run.organization_id != user.organization_id:
        return False
    if not set(run.reader_roles or []) <= set(user.role_set):
        return False
    return core.can_read(port_actor(user), run.code)


def runs_for(user):
    """The kept reports a person may read again, most recent first."""
    qs = ReportRun.objects.filter(port=user.port).select_related("generated_by")
    mine = qs.filter(generated_by=user)
    if user.organization_id:
        mine = mine | qs.filter(organization_id=user.organization_id)
    return [r for r in mine.distinct().order_by("-generated_at")[:400] if can_read_run(user, r)]


# ------------------------------------------------------------------------------------------------ subscriptions
def subscribe(user, code: str, *, frequency: str, hour: int, params: core.Params) -> ReportSubscription:
    actor = port_actor(user)
    spec = core.CATALOGUE.get(code)
    if spec is None or not core.can_read(actor, code):
        raise PermissionRefused(_("You do not read this report."))
    if not spec.frequency:
        raise RuleViolation(_("This report is read call by call: it cannot be sent on a schedule."))
    if frequency not in SUBSCRIBABLE:
        raise RuleViolation(_("Choose how often the report is sent."))
    if not 0 <= hour <= 23:
        raise RuleViolation(_("Choose an hour between 0 and 23."))
    language = "fr" if core.fr() else "en"
    sub, _created = ReportSubscription.objects.update_or_create(
        user=user, code=code, defaults={"frequency": frequency, "hour_local": hour, "params": params.stored(), "is_active": True,
                                        "language": language})
    journal.audit(port=actor.port, user=user, action="report.subscribed", object_kind="report", detail=f"{code} {frequency} {hour}h")
    return sub


def unsubscribe(user, code: str) -> bool:
    changed = ReportSubscription.objects.filter(user=user, code=code, is_active=True).update(is_active=False)
    if changed and user.port is not None:
        journal.audit(port=user.port, user=user, action="report.unsubscribed", object_kind="report", detail=code)
    return bool(changed)


def subscriptions_of(user) -> dict[str, ReportSubscription]:
    return {s.code: s for s in ReportSubscription.objects.filter(user=user, is_active=True)}


def _period_for(frequency: str, today):
    """The period a scheduled report covers: the day, the week or the month that just ended."""
    if frequency == "WEEKLY":
        end = today - timedelta(days=1)
        return end - timedelta(days=6), end
    if frequency == "MONTHLY":
        end = today.replace(day=1) - timedelta(days=1)
        return end.replace(day=1), end
    end = today - timedelta(days=1)
    return end, end


def _due(sub: ReportSubscription, local) -> bool:
    if sub.last_sent_on == local.date() or local.hour < sub.hour_local:
        return False
    if sub.frequency == "WEEKLY":
        return local.weekday() == 0
    if sub.frequency == "MONTHLY":
        return local.day == 1
    return True


def send_due(now=None) -> int:
    """The scheduler's step: compute each subscription that is due, keep the run and tell its reader where to read
    it. The message carries a link, never a figure."""
    from apps.registry.models import Notification
    from apps.registry.services.notifications import _send_email_now

    now = now or timezone.now()
    sent = 0
    subs = ReportSubscription.objects.filter(is_active=True, user__is_active=True).select_related("user", "user__organization__port")
    for sub in subs:
        user = sub.user
        port = user.port
        if port is None or sub.code not in core.CATALOGUE:
            continue
        zone = zoneinfo.ZoneInfo(port.timezone)
        local = now.astimezone(zone)
        if not _due(sub, local):
            continue
        try:
            with transaction.atomic(), timezone.override(zone), translation.override(sub.language or "fr"):
                actor = port_actor(user)
                if not core.can_read(actor, sub.code):
                    sub.is_active = False  # the port withdrew the reading right: the subscription ends
                    sub.save(update_fields=["is_active"])
                    continue
                start, end = _period_for(sub.frequency, local.date())
                data = {**{k: str(v) for k, v in (sub.params or {}).items()}, "from": start.isoformat(), "to": end.isoformat(),
                        "day": local.date().isoformat()}
                params = core.parse_params(port, data)
                report = core.build(sub.code, actor, params)
                run = archive(actor, report, params, scheduled=True)
                sub.last_sent_on = local.date()
                sub.save(update_fields=["last_sent_on"])
                url = reverse("reporting:run", args=[run.reference])
                note = Notification.objects.create(
                    user=user, call=None, dedupe_key=f"report:{run.reference}"[:160], url=url, realtime=True,
                    title_fr=f"Rapport programmé : {run.title} — {run.reference}"[:300] if run.language == "fr" else
                    f"Rapport programmé : {core.CATALOGUE[sub.code].title[0]} — {run.reference}"[:300],
                    title_en=f"Scheduled report: {core.CATALOGUE[sub.code].title[1]} — {run.reference}"[:300])
            _send_email_now(note)
            sent += 1
        except IntegrityError:
            continue
        except Exception:  # one failing subscription never blocks the others
            log.exception("Scheduled report %s for %s failed", sub.code, user.email)
    return sent
