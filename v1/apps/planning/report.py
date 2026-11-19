"""The movements of the day as a report of the centre (v1.9)."""
from __future__ import annotations

from datetime import datetime, timedelta

from django.utils import timezone
from django.utils.translation import gettext as _

from apps.reporting.core import Params, Spec, day_label, kpis, pick, register, table, when

from . import services
from .models import BerthClosure


def _emergency_note(movement) -> str:
    if not movement.emergency:
        return ""
    state = _("to be regularised") if movement.to_regularise else _("regularised") if movement.regularised_at else ""
    return _("EMERGENCY: %(reason)s") % {"reason": movement.emergency_reason} + (f" ({state})" if state else "")


def movements(actor, params: Params):
    """The movements planned for a day — arrivals, berthings, shiftings, departures — with the pilots, tugs and gangs
    assigned, and the berths closed that day. Vessels and times are those of the placement conference."""
    day = params.day or timezone.localdate()
    zone = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(day, datetime.min.time()), zone)
    end = start + timedelta(days=1)
    rows = services.movements_of(actor.port, start, end)
    live = [r for r in rows if r["movement"].status != "CANCELLED"]
    closures = BerthClosure.objects.filter(port=actor.port, cancelled_at__isnull=True, starts_at__lt=end, ends_at__gt=start).select_related("berth")
    sections = [
        kpis(_("The day"), [(_("Movements"), len(live)), (_("Confirmed by the marine services"), sum(1 for r in live if r["movement"].status in ("CONFIRMED", "DONE"))),
                            (_("Done"), sum(1 for r in live if r["movement"].status == "DONE")),
                            (_("Without pilot or tug assigned"), sum(1 for r in live if not r["resources"] and r["movement"].status != "DONE")),
                            (_("Berths closed"), closures.count()),
                            (_("Emergency movements"), sum(1 for r in live if r["movement"].emergency))]),
        table(_("Movements"), [_("Time"), _("Vessel"), _("Call"), _("Movement"), _("From"), _("To"), _("Pilots, tugs, gangs"), _("State"), _("Remark")],
              [[when(r["movement"].planned_at, day=False), r["movement"].call.vessel.name, r["movement"].call.reference, r["movement"].get_kind_display(),
                r["movement"].place_from, r["movement"].place_to, ", ".join(str(x) for x in r["resources"]), r["movement"].get_status_display(),
                " ".join(x for x in (_emergency_note(r["movement"]), r["movement"].note, r["movement"].cancel_reason, " ".join(r["clashes"])) if x)]
               for r in rows],
              empty=_("No movement planned for this day.")),
        table(_("Berths closed that day"), [_("Berth"), _("From"), _("To"), _("Kind"), _("Reason")],
              [[c.berth.code, when(c.starts_at), when(c.ends_at), c.get_kind_display(), c.reason] for c in closures], empty=_("No berth closed.")),
    ]
    return pick(f"Journée du {day_label(day)}", f"Day of {day_label(day)}"), sections


register(Spec("RPT_MOVES", "mouvements", ("Mouvements du jour", "Movements of the day"),
              ("Arrivées, accostages, déhalages et départs d'une journée, avec les pilotes, remorqueurs et équipes affectés.",
               "Arrivals, berthings, shiftings and departures of a day, with the pilots, tugs and gangs assigned."),
              ("day",), movements, frequency="DAILY"))
