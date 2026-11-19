"""Draughts of a call in each phase, and what the platform makes of them (FLX-CDC-002 v1.7, EXG-R-12).

The agency (or the master) announces the draughts expected on arrival, at the deepest point of the operation and on
departure; the pilot, the terminal, the port and the surveyor add what they read or measure. Each statement is a
row; the latest per phase is the one in force. The platform computes, never types: the mean draught, the trim, the
load-line allowance of the water the vessel floats in, the limit of the berth, the under-keel clearance, and a
cross-check of the cargo against the change of draught. A check is a finding for people to read — it never refuses
a statement and it never decides: the harbour master's authorization does.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.core.numbers import parse_decimal

from ..models import CallDraught, DraughtCondition, DraughtSource
from . import journal
from .calls import call_url
from .errors import PermissionRefused, RuleViolation, ensure_open
from .notifications import notify
from .rights import can_see_full_call, require_act

# who may state a draught, and from which source
SOURCES_BY_ROLE = {
    "AGE": [DraughtSource.DECLARED], "NAV": [DraughtSource.DECLARED], "INS": [DraughtSource.SURVEY],
    "SVC": [DraughtSource.PILOT], "CAP": [DraughtSource.PILOT, DraughtSource.MEASURED],
    "APO": [DraughtSource.MEASURED], "TER": [DraughtSource.MEASURED],
}
SEA_WATER = Decimal("1.025")
TRIM_VIGILANCE_PCT = Decimal("1.0")  # of the length overall; indicative — the pilot's own limits prevail


def _dec(raw, label: str, *, required: bool = False):
    value = (str(raw) if raw is not None else "").strip()
    if value == "":
        if required:
            raise RuleViolation(_("%(label)s is required.") % {"label": label})
        return None
    try:
        return parse_decimal(value)
    except (InvalidOperation, ValueError):
        raise RuleViolation(_("%(label)s: a number is expected.") % {"label": label}) from None


def declare(call, actor, *, condition: str, fwd, aft, mid=None, displacement=None, density=None,
            source: str = "", note: str = "") -> CallDraught:
    """Add a draught statement for one phase. Nothing is replaced: the statement before stays in the record."""
    require_act(actor, call, "apercu")
    ensure_open(call)
    if condition not in DraughtCondition.values:
        raise RuleViolation(_("Choose the phase: arrival, operation or departure."))
    roles = [r for r in SOURCES_BY_ROLE if r in actor.roles]
    if not roles:
        raise PermissionRefused(_("Draughts are stated by the agency, the master, the pilot, the terminal, the port or the surveyor."))
    allowed = [s for r in roles for s in SOURCES_BY_ROLE[r]]
    source = source or allowed[0]
    if source not in allowed:
        raise PermissionRefused(_("Your role states a draught from its own source only."))
    role = next(r for r in roles if source in SOURCES_BY_ROLE[r])
    disp = _dec(displacement, _("Displacement"))
    row = CallDraught(
        call=call, condition=condition, fwd_m=_dec(fwd, _("Forward draught"), required=True),
        aft_m=_dec(aft, _("Aft draught"), required=True), mid_m=_dec(mid, _("Midship draught")),
        displacement_t=int(disp) if disp is not None else None, water_density=_dec(density, _("Density of the water")),
        source=source, note=(note or "")[:300], recorded_by_label=actor.label, recorded_role=role,
    )
    try:
        row.full_clean(exclude=["call"])
    except ValidationError as exc:
        raise RuleViolation("; ".join(m for msgs in exc.message_dict.values() for m in msgs)) from None
    with transaction.atomic():
        row.save()
        phase = row.get_condition_display()
        journal.record(
            port=call.port, call=call, actor=actor, role=role, action="draught.stated", obj=row,
            summary_fr=f"Tirant d'eau ({phase}) : AV {row.fwd_m} / AR {row.aft_m} m, moyen {row.mean_m} m",
            summary_en=f"Draught ({phase}): fwd {row.fwd_m} / aft {row.aft_m} m, mean {row.mean_m} m",
            payload={"condition": condition, "fwd": str(row.fwd_m), "aft": str(row.aft_m),
                     "mid": str(row.mid_m) if row.mid_m is not None else None, "source": source},
        )
    stops = [f for f in assess(call, can_full=True) if f["level"] == "stop" and f["phase"] == condition]
    if stops:
        notify(call, ["CAP", "AGE"], key=f"draught:{call.pk}:{row.pk}", exclude_user=actor.user, url=call_url(call),
               title_fr=f"{call.reference} : un tirant d'eau annoncé dépasse une limite — {stops[0]['fr']}",
               title_en=f"{call.reference}: a stated draught exceeds a limit — {stops[0]['en']}")
    return row


def current(call) -> dict[str, CallDraught]:
    """The statement in force of each phase: the latest recorded."""
    latest: dict[str, CallDraught] = {}
    for row in call.draughts.order_by("recorded_at", "pk"):
        latest[row.condition] = row
    return latest


def history(call) -> list[CallDraught]:
    return list(call.draughts.order_by("-recorded_at", "-pk"))


def freshwater_allowance_mm(vessel, density: Decimal | None) -> Decimal:
    """The draught a vessel may add in water lighter than sea water without passing her load line (the fresh water
    allowance Δ / (4 · TPC) mm, proportionally for brackish water). Zero when a figure is missing."""
    if density is None or density >= SEA_WATER or not vessel.tpc or not vessel.displacement_t:
        return Decimal("0")
    fwa = Decimal(vessel.displacement_t) / (4 * Decimal(vessel.tpc))
    return (fwa * (SEA_WATER - density) / Decimal("0.025")).quantize(Decimal("1"))


def _finding(level: str, phase: str, fr: str, en: str) -> dict:
    return {"level": level, "phase": phase, "fr": fr, "en": en}


def assess(call, *, can_full: bool = True) -> list[dict]:
    """The reading of the statements in force: findings with a level — ``ok``, ``info``, ``warn`` or ``stop`` (a
    limit the berth sets is exceeded). *can_full* is False for a reader who does not see the quantity: the cargo
    cross-check, which would give it away, is left out."""
    vessel = call.vessel
    berth = call.berth or call.requested_berth
    rows = current(call)
    out: list[dict] = []
    for condition in DraughtCondition.values:
        row = rows.get(condition)
        if row is None:
            continue
        phase = condition
        label_fr = {"ARRIVAL": "arrivée", "OPERATION": "opération", "DEPARTURE": "départ"}[condition]
        label_en = {"ARRIVAL": "arrival", "OPERATION": "operation", "DEPARTURE": "departure"}[condition]
        deepest = row.max_m
        # the load line, with the water's own density
        if vessel.draft_m:
            allowance = freshwater_allowance_mm(vessel, row.water_density) / 1000
            limit = vessel.draft_m + allowance
            if row.mean_m > limit + Decimal("0.01"):
                out.append(_finding("warn", phase,
                                    f"Tirant d'eau moyen ({label_fr}) {row.mean_m} m au-delà de la ligne de charge d'été {vessel.draft_m} m"
                                    + (f" (+ {allowance * 1000:.0f} mm de tolérance eau peu salée)" if allowance else "") + " : à vérifier.",
                                    f"Mean draught ({label_en}) {row.mean_m} m beyond the summer load line {vessel.draft_m} m"
                                    + (f" (+ {allowance * 1000:.0f} mm for the lighter water)" if allowance else "") + ": to be checked."))
        # the berth's limits
        if berth is not None:
            if berth.max_draft_m is not None and deepest > berth.max_draft_m:
                out.append(_finding("stop", phase,
                                    f"{label_fr.capitalize()} : tirant d'eau {deepest} m, limite du poste {berth.code} {berth.max_draft_m} m.",
                                    f"{label_en.capitalize()}: draught {deepest} m, limit of berth {berth.code} {berth.max_draft_m} m."))
            if berth.depth_m is not None:
                ukc = berth.depth_m - deepest
                needed = berth.min_ukc_m
                if needed is not None and ukc < needed:
                    out.append(_finding("stop", phase,
                                        f"{label_fr.capitalize()} : pied de pilote {ukc} m au plus bas des cartes (sondes {berth.depth_m} m), minimum {needed} m — sans marée.",
                                        f"{label_en.capitalize()}: under-keel clearance {ukc} m at chart datum (depth {berth.depth_m} m), minimum {needed} m — before tide."))
                elif needed is not None:
                    out.append(_finding("ok", phase, f"{label_fr.capitalize()} : pied de pilote {ukc} m au zéro des cartes (minimum {needed} m).",
                                        f"{label_en.capitalize()}: under-keel clearance {ukc} m at chart datum (minimum {needed} m)."))
        # the trim
        if vessel.loa_m and abs(row.trim_m) * 100 > TRIM_VIGILANCE_PCT * vessel.loa_m:
            out.append(_finding("info", phase,
                                f"{label_fr.capitalize()} : assiette {row.trim_m:+} m ({abs(row.trim_m) * 100 / vessel.loa_m:.1f} % de la LHT) : à confronter aux limites du pilote.",
                                f"{label_en.capitalize()}: trim {row.trim_m:+} m ({abs(row.trim_m) * 100 / vessel.loa_m:.1f} % of LOA): to compare with the pilot's limits."))
    # the cargo against the change of draught between arrival and departure
    arr, dep = rows.get("ARRIVAL"), rows.get("DEPARTURE")
    if can_full and arr and dep and call.quantity and call.quantity_unit == "MT":
        quantity = Decimal(call.quantity)
        if arr.displacement_t and dep.displacement_t:
            moved = abs(Decimal(dep.displacement_t - arr.displacement_t))
            how_fr, how_en = "des déplacements", "of the displacements"
        elif vessel.tpc:
            moved = abs(dep.mean_m - arr.mean_m) * 100 * Decimal(vessel.tpc)
            how_fr, how_en = "du TPC (estimation)", "of the TPC (estimate)"
        else:
            moved = None
        if moved is not None and quantity > 0:
            gap = abs(moved - quantity) / quantity
            if gap > Decimal("0.25"):
                out.append(_finding("info", "DEPARTURE",
                                    f"Le changement de tirant d'eau correspond à environ {moved:.0f} t ({how_fr}) ; {quantity:.0f} t sont déclarées. "
                                    "Lest, soutes et eau douce peuvent l'expliquer — le draft survey tranchera.",
                                    f"The change of draught stands for about {moved:.0f} t ({how_en}); {quantity:.0f} t are declared. "
                                    "Ballast, bunkers and fresh water may explain it — the draft survey will settle it."))
            else:
                out.append(_finding("ok", "DEPARTURE",
                                    f"Changement de tirant d'eau cohérent avec la quantité déclarée (≈ {moved:.0f} t pour {quantity:.0f} t).",
                                    f"Change of draught consistent with the declared quantity (≈ {moved:.0f} t for {quantity:.0f} t)."))
    return out


def summary_for(call, actor) -> dict:
    """What the overview and the API show: the statements in force, the findings, the history."""
    full = can_see_full_call(actor)
    rows = current(call)
    findings = assess(call, can_full=full)
    return {"current": [rows[c] for c in DraughtCondition.values if c in rows], "findings": findings, "history": history(call),
            "can_state": bool([r for r in SOURCES_BY_ROLE if r in actor.roles]) and not call.is_terminal_state,
            "sources": sorted({s for r in SOURCES_BY_ROLE if r in actor.roles for s in SOURCES_BY_ROLE[r]}),
            "full": full}
