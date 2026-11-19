"""The security level in force in the port (ISPS Code part A §4, part B §4.8 and §16.8; FLX-CDC-002 v1.7).

The port authority sets it — the security authority acting as port facility security officer, the harbour master,
the port authority — and every change is recorded with its reason and who made it, and told at once to the agency
and the master of every call in progress: a ship at a lower level than the port will be asked for a declaration of
security. The level is a fact the ships must know, not a secret: it is kept in the operational registry; what the
authority does about a threat is not.
"""
from __future__ import annotations

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.models import SecurityLevelChange

from ..models import ACTIVE_STATUSES, PortCall
from . import journal
from .calls import call_url
from .errors import PermissionRefused, RuleViolation, StrongAuthRequired
from .notifications import notify

SETTERS = {"SUR", "CAP", "APO"}


def can_set(actor) -> bool:
    return bool(set(actor.roles) & SETTERS)


def set_level(actor, level: int, reason: str, *, valid_until=None) -> SecurityLevelChange | None:
    """Raise or lower the port's level. Returns the change recorded, None when the level is already that one."""
    if not can_set(actor):
        raise PermissionRefused(_("The security level is set by the security authority, the harbour master or the port authority."))
    if not actor.strong_auth:
        raise StrongAuthRequired()
    if level not in (1, 2, 3):
        raise RuleViolation(_("A security level is 1, 2 or 3."))
    if not (reason or "").strip():
        raise RuleViolation(_("State the reason for the change of level."))
    port = actor.port
    if level == port.security_level:
        return None
    if valid_until is not None:
        if timezone.is_naive(valid_until):  # typed in the page: the port's time
            valid_until = timezone.make_aware(valid_until, timezone.get_current_timezone())
        if valid_until <= timezone.now():
            raise RuleViolation(_("The end of the level must be in the future."))
    with transaction.atomic():
        change = SecurityLevelChange.objects.create(port=port, from_level=port.security_level, to_level=level, reason=reason.strip()[:400],
                                                    set_by_label=actor.label, valid_until=valid_until)
        port.security_level = level
        port.save(update_fields=["security_level"])
        journal.record(
            port=port, actor=actor, action="security.level_changed", obj=change, object_kind="security_level",
            summary_fr=f"Niveau de sûreté du port : {change.from_level} → {level}", summary_en=f"Port security level: {change.from_level} → {level}",
            visible_roles=["*"], payload={"from": change.from_level, "to": level},
        )
    for call in PortCall.objects.filter(port=port, status__in=ACTIVE_STATUSES):
        notify(call, ["AGE", "NAV", "CAP", "SUR", "TER"], key=f"seclevel:{change.pk}:{call.pk}", realtime=True, url=call_url(call),
               title_fr=f"{call.reference} : le port passe au niveau de sûreté {level} (était {change.from_level}). Une déclaration de sûreté peut être demandée.",
               title_en=f"{call.reference}: the port moves to security level {level} (was {change.from_level}). A declaration of security may be asked for.")
    return change


def history(port, limit: int = 20):
    return list(SecurityLevelChange.objects.filter(port=port).order_by("-at", "-pk")[:limit])


def in_force(port) -> SecurityLevelChange | None:
    """The change that set the level in force, if any (its reason and its planned end)."""
    return SecurityLevelChange.objects.filter(port=port, to_level=port.security_level).order_by("-at", "-pk").first()


def remind_planned_ends(now=None) -> int:
    """A level set until a date stays in force after it: the platform never lowers it — the authority decides. Once
    the date has passed, those who set the level are reminded, once, to confirm or change it."""
    from django.db import IntegrityError

    from apps.core.models import Port, User

    from ..models import Notification

    now = now or timezone.now()
    sent = 0
    for port in Port.objects.filter(security_level__gt=1):
        change = in_force(port)
        if change is None or change.valid_until is None or change.valid_until > now:
            continue
        for user in User.objects.filter(organization__port=port, is_active=True, is_integration=False):
            if not set(user.roles or []) & SETTERS:
                continue
            try:
                with transaction.atomic():
                    Notification.objects.create(
                        user=user, call=None, dedupe_key=f"seclevel:end:{change.pk}", realtime=True, url="/surete/",
                        title_fr=f"Niveau de sûreté {port.security_level} : sa fin prévue ({timezone.localtime(change.valid_until):%d/%m/%Y %H:%M}) est passée — confirmez-le ou changez-le.",
                        title_en=f"Security level {port.security_level}: its planned end ({timezone.localtime(change.valid_until):%Y-%m-%d %H:%M}) has passed — confirm it or change it.")
            except IntegrityError:
                continue
            sent += 1
    return sent
