"""The vessel's particulars ("fiche navire"), entered at the announcement and kept up to date (FLX-CDC-002 v1.7).

One list of fields serves the announcement of a new vessel, the vessel's own page and the API. Impossible
figures are refused (a beam wider than the hull is long, a net tonnage above the gross); unusual ones are
returned as remarks for the person to confirm — a vessel of an odd shape exists, a typing slip is more common.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.core.numbers import parse_decimal

from ..models import PortCall, Vessel
from . import journal
from .errors import PermissionRefused, RuleViolation

# (field, kind, group): the groups are the blocks of the form
FIELDS = [
    ("flag", "text", "identity"), ("vessel_type", "text", "identity"), ("call_sign", "text", "identity"), ("mmsi", "text", "identity"),
    ("built_year", "int", "identity"), ("class_society", "text", "identity"), ("pi_club", "text", "identity"),
    ("owner_name", "text", "identity"), ("manager_name", "text", "identity"),
    ("loa_m", "dec", "hull"), ("lbp_m", "dec", "hull"), ("beam_m", "dec", "hull"), ("depth_m", "dec", "hull"),
    ("gt", "int", "hull"), ("nt", "int", "hull"), ("dwt", "int", "hull"),
    ("draft_m", "dec", "weights"), ("displacement_t", "int", "weights"), ("light_displacement_t", "int", "weights"), ("tpc", "dec", "weights"),
    ("manifold_height_m", "dec", "equipment"), ("air_draft_m", "dec", "equipment"), ("crane_swl_t", "dec", "equipment"),
    ("company_imo", "text", "security"), ("cso_name", "text", "security"), ("cso_phone", "text", "security"),
    ("issc_issuer", "text", "security"), ("issc_valid_until", "date", "security"),
]
GROUPS = [
    ("identity", gettext_lazy("Identity, class, owner")), ("hull", gettext_lazy("Dimensions and tonnages")),
    ("weights", gettext_lazy("Summer draught and displacement")), ("equipment", gettext_lazy("Equipment that the berth limits")),
    ("security", gettext_lazy("Security (SOLAS XI-2, ISPS Code)")),
]
KIND = {name: kind for name, kind, _g in FIELDS}
MAX_DIGITS = {"loa_m": 4, "lbp_m": 4, "beam_m": 3, "depth_m": 3, "draft_m": 3, "manifold_height_m": 3, "air_draft_m": 3,
              "crane_swl_t": 4, "tpc": 4}


def _parse(name: str, raw):
    kind = KIND[name]
    value = (str(raw) if raw is not None else "").strip()
    if value == "":
        return None
    label = str(Vessel._meta.get_field(name).verbose_name)
    try:
        if kind == "dec":
            number = parse_decimal(value)
            if number < 0:
                raise ValueError(value)
            return number
        if kind == "int":
            number = parse_decimal(value)
            if number != number.to_integral_value() or number < 0:
                raise ValueError(value)
            return int(number)
        if kind == "date":
            return date.fromisoformat(value)
    except (InvalidOperation, ValueError):
        raise RuleViolation(_("%(label)s: a valid value is expected.") % {"label": label}) from None
    return value[:160]


def parse(data, prefix: str = "") -> dict:
    """The particulars posted (``<prefix><field>``); an absent or empty field is not touched (None)."""
    getter = data.get if hasattr(data, "get") else data
    out = {}
    for name, _kind, _group in FIELDS:
        raw = getter(f"{prefix}{name}")
        if raw is not None and str(raw).strip() != "":
            out[name] = _parse(name, raw)
    return out


def _check(values: dict, vessel: Vessel) -> list[str]:
    """Refuse the impossible, return the remarks on the unusual."""
    def get(name):
        return values[name] if name in values else getattr(vessel, name)

    loa, lbp, beam, depth, draft = get("loa_m"), get("lbp_m"), get("beam_m"), get("depth_m"), get("draft_m")
    gt, nt, disp, light, dwt = get("gt"), get("nt"), get("displacement_t"), get("light_displacement_t"), get("dwt")
    if loa and beam and beam >= loa:
        raise RuleViolation(_("The beam (%(b)s m) is not shorter than the length overall (%(l)s m).") % {"b": beam, "l": loa})
    if loa and lbp and lbp > loa:
        raise RuleViolation(_("The length between perpendiculars (%(p)s m) exceeds the length overall (%(l)s m).") % {"p": lbp, "l": loa})
    if gt and nt and nt > gt:
        raise RuleViolation(_("The net tonnage (%(n)s) exceeds the gross tonnage (%(g)s).") % {"n": nt, "g": gt})
    if disp and light and light >= disp:
        raise RuleViolation(_("The light displacement (%(l)s t) is not below the displacement at the summer draught (%(d)s t).") % {"l": light, "d": disp})
    if depth and draft and draft >= depth:
        raise RuleViolation(_("The summer draught (%(d)s m) is not below the moulded depth (%(m)s m).") % {"d": draft, "m": depth})
    if disp and dwt and light and abs((disp - light) - dwt) > max(0.1 * dwt, 500):
        remarks_dwt = _("Displacement − light displacement (%(c)s t) does not match the DWT (%(w)s t): check the three figures.") % {"c": disp - light, "w": dwt}
    else:
        remarks_dwt = ""
    remarks = [remarks_dwt] if remarks_dwt else []
    if loa and beam and not (Decimal("3") <= Decimal(loa) / Decimal(beam) <= Decimal("9.5")):
        remarks.append(_("Length/beam ratio %(r)s: unusual for a seagoing vessel — check the dimensions.") % {"r": round(Decimal(loa) / Decimal(beam), 1)})
    if draft and loa and Decimal(draft) > Decimal(loa) / 6:
        remarks.append(_("A summer draught of %(d)s m for a vessel %(l)s m long is deep: check it.") % {"d": draft, "l": loa})
    if values.get("tpc") and beam and loa:
        waterplane_max = Decimal(loa) * Decimal(beam) * Decimal("1.025") / 100
        if Decimal(values["tpc"]) > waterplane_max:
            remarks.append(_("A TPC of %(t)s exceeds the area of a rectangle LOA × beam: check it.") % {"t": values["tpc"]})
    year = get("built_year")
    if year and not (1900 <= year <= date.today().year + 3):
        raise RuleViolation(_("Year built: %(y)s is not plausible.") % {"y": year})
    return remarks


def validated(vessel: Vessel, values: dict) -> list[str]:
    """Apply *values* to *vessel* (not saved) after the checks; returns the remarks."""
    remarks = _check(values, vessel)
    for name, value in values.items():
        setattr(vessel, name, value)
    try:
        vessel.full_clean(validate_unique=False)
    except ValidationError as exc:
        raise RuleViolation("; ".join(f"{', '.join(v)}" for v in exc.message_dict.values())) from None
    return remarks


# ---------------------------------------------------------------------------- rights and update
def can_edit(actor, vessel: Vessel) -> bool:
    """The harbour master and the port authority maintain every vessel of the port; an agency those of its own
    calls and the vessels it registered and has not used yet."""
    if actor.has("CAP", "APO"):
        return True
    if "AGE" in actor.roles and actor.org is not None:
        calls = PortCall.objects.filter(vessel=vessel)
        return not calls.exists() or calls.filter(agency=actor.org).exists()
    return False


def update(actor, vessel: Vessel, data, prefix: str = "") -> list[str]:
    if not can_edit(actor, vessel):
        raise PermissionRefused(_("The particulars of this vessel are kept by its agency and by the harbour master."))
    values = parse(data, prefix)
    # a field cleared on purpose: posted empty and known
    getter = data.get if hasattr(data, "get") else data
    cleared = [n for n, _k, _g in FIELDS if f"{prefix}{n}" in data and str(getter(f"{prefix}{n}")).strip() == "" and getattr(vessel, n) not in (None, "")]
    before = {n: getattr(vessel, n) for n in [*values, *cleared]}
    with transaction.atomic():
        for name in cleared:
            values[name] = None if KIND[name] != "text" else ""
        remarks = validated(vessel, values)
        vessel.save()
        changed = {n: [str(before[n]), str(getattr(vessel, n))] for n in before if before[n] != getattr(vessel, n)}
        if changed:
            journal.record(
                port=vessel.port, actor=actor, action="vessel.updated", obj=vessel, object_kind="vessel",
                summary_fr=f"Fiche navire {vessel.name} (IMO {vessel.imo}) mise à jour : {', '.join(changed)}",
                summary_en=f"Vessel particulars of {vessel.name} (IMO {vessel.imo}) updated: {', '.join(changed)}",
                visible_roles=["CAP", "APO", "DIR", "AGE"], payload={"changes": changed},
            )
    return remarks
