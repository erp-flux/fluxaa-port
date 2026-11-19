"""A laytime calculation on the times of the registry (v1.9): a simulation an owner, a charterer or an agency runs
for itself with the clauses of its own charter-party. Nothing of it is recorded in the call; the charter-party prevails."""
from __future__ import annotations

from datetime import timedelta

from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.numbers import parse_decimal
from apps.registry.services import reports as call_reports
from apps.registry.services.errors import RuleViolation

ATTRIBUTIONS = ("SHIP", "SHORE", "WEATHER", "THIRD", "")
START_RULES = ("NOR_NOTICE", "ALL_FAST", "START")
DEFAULTS = {"allowed_hours": "", "quantity": "", "rate_per_day": "", "notice_hours": "6", "start_rule": "NOR_NOTICE",
            "demurrage_per_day": "", "despatch_per_day": "", "currency": "USD", "after_hours": "0",
            "count_SHIP": False, "count_SHORE": True, "count_WEATHER": True, "count_THIRD": True, "count_": True}


def _number(params, key, label, *, required=False, default=None):
    raw = params.get(key, "")
    if raw in ("", None):
        if required:
            raise RuleViolation(_("%(field)s: a figure is needed.") % {"field": label})
        return default
    try:
        value = float(parse_decimal(raw))
    except ValueError as exc:
        raise RuleViolation(_("%(field)s: write a number.") % {"field": label}) from exc
    if value < 0:
        raise RuleViolation(_("%(field)s: a figure is not negative.") % {"field": label})
    return value


def facts(call) -> dict:
    """The times of the registry a laytime calculation rests on."""
    stops = [{"start": s["start"].declared_at, "end": s["end"].declared_at if s["end"] else None,
              "attribution": s["attribution"] or "", "cause": s["cause"], "hours": s["duration_h"]} for s in call_reports.interruptions(call)]
    return {"nor": call.nor_at, "all_fast": call.atb, "start": call.t0, "end": call.t1, "departure": call.atd, "stops": stops}


def clean(data) -> dict:
    """The parameters of a calculation as posted: text kept as typed, ticks as booleans."""
    params = {}
    for key, default in DEFAULTS.items():
        if isinstance(default, bool):
            params[key] = bool(data.get(key)) if "counts" in data else default  # "counts": the ticks were on the form
        else:
            params[key] = str(data.get(key, default) or "").strip()[:40]
    if params["start_rule"] not in START_RULES:
        params["start_rule"] = "NOR_NOTICE"
    params["currency"] = (params["currency"] or "USD").upper()[:3]
    return params


def compute(call, params: dict, now=None) -> dict:
    """Laytime used against laytime allowed, and what follows at the rates given. Every step is listed, so that the
    statement reads like the one a laytime clerk would write."""
    now = now or timezone.now()
    f = facts(call)
    allowed = _number(params, "allowed_hours", _("Laytime allowed (hours)"))
    quantity, rate = _number(params, "quantity", _("Quantity")), _number(params, "rate_per_day", _("Rate per day"))
    how_allowed = _("as entered")
    if allowed is None:
        if not quantity or not rate:
            raise RuleViolation(_("Give the laytime allowed, in hours — or the quantity and the rate per day it is computed from."))
        allowed = round(quantity / rate * 24, 2)
        how_allowed = _("%(q)s ÷ %(r)s per day") % {"q": f"{quantity:g}", "r": f"{rate:g}"}
    notice = _number(params, "notice_hours", _("Notice time (hours)"), default=0.0)
    after = _number(params, "after_hours", _("Time counted after the end of the transfer (hours)"), default=0.0)
    demurrage, despatch = _number(params, "demurrage_per_day", _("Demurrage per day"), default=0.0), _number(params, "despatch_per_day", _("Despatch per day"), default=0.0)

    rule = params.get("start_rule", "NOR_NOTICE")
    start, how_start = None, ""
    if rule == "NOR_NOTICE" and f["nor"]:
        start, how_start = f["nor"] + timedelta(hours=notice), _("notice of readiness + %(h)s h") % {"h": f"{notice:g}"}
        if f["start"] and f["start"] < start:
            start, how_start = f["start"], _("start of the transfer, sooner than the end of the notice time")
    elif rule == "ALL_FAST" and f["all_fast"]:
        start, how_start = f["all_fast"], _("all fast")
    elif f["start"]:
        start, how_start = f["start"], _("start of the transfer")
    if start is None:
        raise RuleViolation(_("The registry has no time yet from which laytime can start (notice of readiness, all fast or start of the transfer)."))
    running = f["end"] is None
    end = (f["end"] + timedelta(hours=after)) if f["end"] else now
    if end < start:
        end = start
    gross = (end - start).total_seconds() / 3600
    excluded, lines = 0.0, []
    for stop in f["stops"]:
        s, e = max(stop["start"], start), min(stop["end"] or now, end)
        hours = max((e - s).total_seconds() / 3600, 0)
        counts = bool(params.get(f"count_{stop['attribution']}", True))
        if hours > 0 and not counts:
            excluded += hours
        lines.append({"from": stop["start"], "to": stop["end"], "attribution": stop["attribution"], "cause": stop["cause"],
                      "hours_in_laytime": round(hours, 2), "counts": counts})
    used = max(gross - excluded, 0)
    balance = allowed - used
    result = {
        "start": start, "how_start": how_start, "end": end, "running": running, "gross_hours": round(gross, 2),
        "excluded_hours": round(excluded, 2), "used_hours": round(used, 2), "allowed_hours": round(allowed, 2), "how_allowed": how_allowed,
        "balance_hours": round(balance, 2), "stops": lines, "currency": params.get("currency", "USD"),
        "on_demurrage": balance < 0, "demurrage": round(-balance / 24 * demurrage, 2) if balance < 0 and demurrage else None,
        "despatch": round(balance / 24 * despatch, 2) if balance > 0 and despatch else None,
        "demurrage_rate": demurrage, "despatch_rate": despatch,
    }
    return result
