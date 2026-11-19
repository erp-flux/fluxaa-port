"""The terminal's own checks and the parcels of cargo (v1.9)."""
from __future__ import annotations

from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.numbers import parse_decimal
from apps.registry.models import QUANTITY_UNITS
from apps.registry.services import journal, rights
from apps.registry.services.errors import PermissionRefused, RuleViolation

from .models import CargoParcel, TerminalCheck

PART = "T"
PART_LABEL = ("Exigences propres du terminal", "The terminal's own requirements")
UNITS = {code for code, _label in QUANTITY_UNITS}


# ================================================================================================ the terminal's own checks
def can_manage_checks(actor) -> bool:
    return actor.user is not None and actor.org is not None and actor.has("TER")


def checks_of(organization):
    return TerminalCheck.objects.filter(organization=organization)


def save_check(actor, *, text_fr: str, text_en: str, side: str = "BOTH", is_value: bool = False, repetitive: bool = False, check_id=None,
               is_active: bool = True) -> TerminalCheck:
    if not can_manage_checks(actor):
        raise PermissionRefused(_("A terminal keeps its own checks."))
    text_fr, text_en = " ".join((text_fr or "").split()), " ".join((text_en or "").split())
    if len(text_fr) < 5 and len(text_en) < 5:
        raise RuleViolation(_("Write the check, in French or in English."))
    if side not in TerminalCheck.Side.values:
        raise RuleViolation(_("Say who answers the check."))
    if is_value and repetitive:
        # the repetitions of a checklist are ticks (yes / no / not applicable): said here, not dropped in silence
        raise RuleViolation(_("A value written in is agreed once, before the transfer: a check repeated during the transfer is answered by yes or no. "
                              "Keep one of the two boxes."))
    if check_id:
        check = checks_of(actor.org).filter(pk=check_id).first()
        if check is None:
            raise RuleViolation(_("Unknown check."))
    else:
        order = (checks_of(actor.org).order_by("-order").values_list("order", flat=True).first() or 0) + 10
        check = TerminalCheck(port=actor.port, organization=actor.org, order=order)
    check.text_fr, check.text_en = (text_fr or text_en)[:300], (text_en or text_fr)[:300]
    check.side, check.is_value, check.repetitive, check.is_active = side, is_value, repetitive, is_active
    check.updated_at, check.updated_label = timezone.now(), actor.label[:200]
    check.save()
    return check


def items_for(call) -> list[dict]:
    """The checks the terminals of a call add to its ship/shore checklist, in the shape of the catalogue's items:
    copied into the checklist when it is opened, so that a signed list stays as it was signed."""
    organizations = list(call.parties.filter(role="TER", revoked_at__isnull=True).values_list("organization_id", flat=True))
    items = []
    for index, check in enumerate(TerminalCheck.objects.filter(organization_id__in=organizations, is_active=True), start=1):
        items.append({"code": f"T.{index}", "part": PART, "side": check.side, "kind": "value" if check.is_value else "check",
                      "fr": check.text_fr, "en": check.text_en, "repetitive": check.repetitive, "terminal_check": check.pk})
    return items


# ================================================================================================ parcels
def can_edit_parcels(actor, call) -> bool:
    """The agency of the call declares the parcels; the terminal that receives or ships them completes them."""
    if call.is_terminal_state or not rights.can_act_in(actor, call, "apercu"):
        return False
    return rights.is_principal_agent(actor, call) or (actor.has("TER") and rights.speaks_for_shore(actor, "TER", call))


def can_read_parcels(actor) -> bool:
    return rights.can_see_full_call(actor)


def _quantity(value, label):
    if value in (None, ""):
        return None
    try:
        number = parse_decimal(value)
    except ValueError as exc:
        raise RuleViolation(_("%(field)s: write a quantity, for example 12 500,250.") % {"field": label}) from exc
    if number < 0:
        raise RuleViolation(_("%(field)s: a quantity is not negative.") % {"field": label})
    return number.quantize(Decimal("0.001"))


@transaction.atomic
def save_parcel(actor, call, *, product: str, quantity=None, unit: str = "", shipper: str = "", consignee: str = "", bl_number: str = "",
                bl_quantity=None, outturn_quantity=None, stowage: str = "", note: str = "", parcel: CargoParcel | None = None) -> CargoParcel:
    if not can_edit_parcels(actor, call):
        raise PermissionRefused(_("The parcels of a call are entered by its agency or by the terminal."))
    product = " ".join((product or "").split())
    if len(product) < 2:
        raise RuleViolation(_("Name the product of the parcel."))
    unit = unit or call.quantity_unit or "MT"
    if unit not in UNITS:
        raise RuleViolation(_("Unknown unit."))
    created = parcel is None
    if created:
        number = (call.parcels.order_by("-number").values_list("number", flat=True).first() or 0) + 1
        parcel = CargoParcel(call=call, number=number, created_label=actor.label[:200])
    elif parcel.call_id != call.pk or parcel.withdrawn_at is not None:
        raise RuleViolation(_("This parcel was withdrawn."))
    parcel.product, parcel.unit = product[:120], unit
    parcel.quantity = _quantity(quantity, _("Quantity"))
    parcel.bl_quantity, parcel.outturn_quantity = _quantity(bl_quantity, _("Bill of lading quantity")), _quantity(outturn_quantity, _("Outturn"))
    parcel.shipper, parcel.consignee = " ".join(shipper.split())[:160], " ".join(consignee.split())[:160]
    parcel.bl_number, parcel.stowage, parcel.note = " ".join(bl_number.split())[:60], " ".join(stowage.split())[:120], " ".join(note.split())[:300]
    parcel.updated_label = actor.label[:200]
    parcel.save()
    journal.record(port=call.port, call=call, actor=actor, action="parcel.recorded" if created else "parcel.updated", obj=parcel, object_kind="parcel",
                   summary_fr=f"Parcelle {parcel.number} {'enregistrée' if created else 'modifiée'} : {parcel.product}",
                   summary_en=f"Parcel {parcel.number} {'recorded' if created else 'updated'}: {parcel.product}",
                   visible_roles=["AGE", "NAV", "TER", "CAP", "APO", "INS", "COM", "DIR", "ADM"])
    return parcel


def withdraw_parcel(actor, parcel: CargoParcel) -> None:
    if not can_edit_parcels(actor, parcel.call):
        raise PermissionRefused(_("The parcels of a call are entered by its agency or by the terminal."))
    if parcel.withdrawn_at is None:
        parcel.withdrawn_at, parcel.updated_label = timezone.now(), actor.label[:200]
        parcel.save(update_fields=["withdrawn_at", "updated_label"])


def parcels_of(call) -> dict:
    """The parcels in force with their totals, and how they stand against the quantity declared for the call."""
    rows = [p for p in call.parcels.all() if p.withdrawn_at is None]
    unit = call.quantity_unit or "MT"
    same_unit = [p for p in rows if p.unit == unit]
    total = sum((p.quantity or Decimal("0") for p in same_unit), Decimal("0"))
    bl = sum((p.bl_quantity or Decimal("0") for p in same_unit), Decimal("0"))
    outturn = sum((p.outturn_quantity or Decimal("0") for p in same_unit), Decimal("0"))
    gap = (total - call.quantity) if rows and call.quantity is not None and len(same_unit) == len(rows) else None
    return {"parcels": rows, "unit": unit, "total": total, "bl_total": bl if any(p.bl_quantity is not None for p in same_unit) else None,
            "outturn_total": outturn if any(p.outturn_quantity is not None for p in same_unit) else None,
            "gap": gap if gap else None, "mixed_units": len(same_unit) != len(rows)}
