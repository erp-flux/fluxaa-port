"""The pro forma of port dues and the port account of a call (v1.9)."""
from __future__ import annotations

import hashlib
import math
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.utils import formats, timezone
from django.utils.translation import gettext as _

from apps.core.numbers import parse_decimal
from apps.registry.services import journal, rights
from apps.registry.services.documents import SNIFFED_TYPES, content_type
from apps.registry.services.errors import PermissionRefused, RuleViolation
from apps.registry.services.notifications import notify

from .models import AccountEvent, AccountLine, PortAccount, Section, TariffItem

CENT = Decimal("0.01")
PROFORMA_ROLES = ("AGE", "COM", "CAP", "APO", "DIR")


def money(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def _amount(value, label: str) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        amount = money(parse_decimal(value))
    except ValueError as exc:
        raise RuleViolation(_("%(field)s: write an amount, for example 1 250,50.") % {"field": label}) from exc
    if amount < 0:
        raise RuleViolation(_("%(field)s: an amount is not negative.") % {"field": label})
    return amount


# ================================================================================================ pro forma of port dues
def quantities(call) -> dict:
    """What the tariff bases are computed from: the vessel's file, the declared cargo, the times of the call — the
    actual ones when recorded, else the estimates (the pro forma then says so)."""
    vessel = call.vessel
    start, end = call.ata or call.eta, call.atd or call.etd
    berthed, left = call.atb or call.etb, call.atd or call.etd
    in_port = (end - start).total_seconds() / 3600 if start and end and end > start else None
    alongside = (left - berthed).total_seconds() / 3600 if berthed and left and left > berthed else None
    tonnes = call.quantity if call.quantity is not None and (call.quantity_unit or "MT") == "MT" else None
    # the validity fixed at the announcement and what ran beyond it (v1.10): a day begun is a day due
    basis = call.billing_basis()
    overrun = basis["overrun_hours"]
    return {
        "gt": Decimal(vessel.gt) if vessel.gt else None, "loa": vessel.loa_m, "tonnes": tonnes,
        "hours_alongside": Decimal(str(round(alongside, 2))) if alongside is not None else None,
        "days_in_port": Decimal(max(math.ceil(in_port / 24), 1)) if in_port is not None else None,
        "validity_days": Decimal(call.validity_days) if call.valid_until else None,
        "valid_from": basis["valid_from"], "valid_until": basis["valid_until"], "overrun_hours": overrun,
        "overrun_days": Decimal(math.ceil(overrun / 24)) if overrun else Decimal(0),
        "estimated": not (call.ata and call.atd),
    }


def short(value) -> str:
    """A rate, a count or a length written short for reading — 0.12, 2, 41.83, 1 250 000 — without the zeros that carry
    nothing and with the separators of the language. (It was a ``%g``, which writes 1.25e+06 for a rate in CFA francs.)"""
    number = Decimal(str(value)).quantize(Decimal("0.0001"))
    decimals = max(-number.normalize().as_tuple().exponent, 0)
    return formats.number_format(number, decimals, use_l10n=True, force_grouping=True)


def basis_words(item: TariffItem) -> str:
    """The basis of a charge as a reader meets it. The label of the choice says “number below” for a charge per
    movement or per unit: that only makes sense on the form of the administrator, where the number is typed below."""
    if item.basis == TariffItem.Basis.MOVE:
        return str(_("Per movement"))
    if item.basis == TariffItem.Basis.UNIT:
        return str(_("Per unit"))
    return str(item.get_basis_display())


def _quantity(item: TariffItem, q: dict) -> tuple[Decimal | None, str, str]:
    """(quantity, how it reads, what is missing)."""
    B = TariffItem.Basis
    gt, loa, tonnes, hours, days = q["gt"], q["loa"], q["tonnes"], q["hours_alongside"], q["days_in_port"]
    if item.basis == B.CALL:
        return Decimal(1), _("1 call"), ""
    if item.basis == B.GT:
        return (gt, f"GT {gt:,.0f}".replace(",", " "), "") if gt else (None, "", _("gross tonnage of the vessel"))
    if item.basis == B.GT_DAY:
        if gt and days:
            return gt * days, f"GT {gt:,.0f} × {days:.0f} ".replace(",", " ") + _("day(s)"), ""
        return None, "", _("gross tonnage of the vessel") if not gt else _("times of arrival and departure")
    if item.basis == B.LOA_HOUR:
        if loa and hours:
            return loa * hours, f"LOA {short(loa)} m × {short(hours)} h", ""
        return None, "", _("length overall of the vessel") if not loa else _("times alongside")
    if item.basis == B.TONNE:
        return (tonnes, f"{tonnes:,.0f} t".replace(",", " "), "") if tonnes else (None, "", _("declared quantity in tonnes"))
    if item.basis == B.HOUR:
        return (hours, f"{short(hours)} h", "") if hours else (None, "", _("times alongside"))
    validity, beyond = q["validity_days"], q["overrun_days"]
    if item.basis == B.VALIDITY_DAY:
        return (validity, f"{validity:.0f} " + _("day(s) of validity"), "") if validity else (None, "", _("validity of the announcement"))
    if item.basis == B.GT_VALIDITY_DAY:
        if gt and validity:
            return gt * validity, f"GT {gt:,.0f} × {validity:.0f} ".replace(",", " ") + _("day(s) of validity"), ""
        return None, "", _("gross tonnage of the vessel") if not gt else _("validity of the announcement")
    if item.basis == B.OVERRUN_DAY:  # nothing ran beyond the validity: the charge is not due (a quantity of zero)
        return beyond, f"{beyond:.0f} " + _("day(s) beyond the validity"), ""
    number = item.default_quantity
    unit = _("movement(s)") if item.basis == B.MOVE else _("unit(s)")
    return (number, f"{short(number)} {unit}", "") if number else (None, "", _("number of movements or units"))


def proforma(call) -> dict:
    """The port dues of a call computed from the public tariff: an estimate for the agency and its principal, a
    check for the port. The port's invoice prevails."""
    q = quantities(call)
    lines, missing, total = [], [], Decimal("0")
    for item in TariffItem.objects.filter(port=call.port, is_active=True):
        if item.cargo_kinds and call.cargo_kind not in item.cargo_kinds:
            continue
        kind = call.berth.kind if call.berth_id else call.requested_berth_kind
        if item.berth_kinds and kind not in item.berth_kinds:
            continue
        quantity, reading, lack = _quantity(item, q)
        if quantity is None:
            missing.append({"item": item, "lack": lack})
            continue
        if quantity == 0:  # a charge that is not due (no day beyond the validity): no line, and no minimum charge
            continue
        amount = money(quantity * item.rate)
        floor = item.minimum is not None and amount < item.minimum
        if floor:
            amount = money(item.minimum)
        total += amount
        lines.append({"item": item, "section": item.get_section_display(), "label": item.label, "reading": reading, "rate": item.rate,
                      "amount": amount, "minimum_applied": floor, "basis": basis_words(item), "quantity": quantity})
    return {"lines": lines, "missing": missing, "total": total, "currency": call.port.tariff_currency, "estimated": q["estimated"],
            "quantities": q}


def can_read_proforma(actor) -> bool:
    return actor.is_system or actor.has(*PROFORMA_ROLES)


# ================================================================================================ the port account
def account_side(actor, call) -> str:
    """"AGENT" for the agency that keeps the account (the principal agent of the call), "PRINCIPAL" for an owner or
    charterer party to the call, "" for everyone else — the port included: the account is private to the two."""
    if actor.user is None or actor.org is None:
        return ""
    if rights.is_principal_agent(actor, call) and not actor.is_system:
        return "AGENT"
    if actor.has("COM"):
        return "PRINCIPAL"
    return ""


def get_account(call) -> PortAccount | None:
    return PortAccount.objects.filter(call=call).first()


def totals(account: PortAccount) -> dict:
    lines = [line for line in account.lines.all() if line.cancelled_at is None]
    estimated = sum((line.estimated or Decimal("0") for line in lines), Decimal("0"))
    final = sum((line.final or Decimal("0") for line in lines), Decimal("0"))
    has_final = any(line.final is not None for line in lines)
    advance = account.advance_received or Decimal("0")
    return {"estimated": estimated, "final": final if has_final else None, "variance": (final - estimated) if has_final else None,
            "variance_pct": round(float((final - estimated) / estimated * 100), 1) if has_final and estimated else None,
            "advance": advance, "balance": (final - advance) if has_final else None,
            "vouchers": sum(1 for line in lines if line.voucher), "lines": len(lines)}


def _event(account, actor, kind, text=""):
    t = totals(account)
    AccountEvent.objects.create(account=account, kind=kind, by_label=actor.label[:200], by_role=actor.pick_role({"AGE", "COM"}), text=text,
                                totals={k: (str(v) if isinstance(v, Decimal) else v) for k, v in t.items()})


def _agent(actor, call):
    if account_side(actor, call) != "AGENT":
        raise PermissionRefused(_("The port account is kept by the agency of the call."))


def _url(call) -> str:
    return f"/escales/{call.pk}/compte/"


@transaction.atomic
def open_account(call, actor, *, currency: str = "") -> PortAccount:
    """The agency opens the account of its call; the estimate starts from the port's tariff."""
    _agent(actor, call)
    if get_account(call) is not None:
        raise RuleViolation(_("The account of this call is already open."))
    currency = (currency or call.port.tariff_currency or "USD").upper()[:3]
    account = PortAccount.objects.create(call=call, agency=actor.org, currency=currency, created_by=actor.user)
    order = 0
    if currency == call.port.tariff_currency:
        for row in proforma(call)["lines"]:
            order += 10
            AccountLine.objects.create(account=account, section=row["item"].section, label=row["label"][:200], tariff_code=row["item"].code,
                                       basis_note=f'{row["reading"]} × {short(row["rate"])}'[:200], estimated=row["amount"], order=order)
    _event(account, actor, AccountEvent.Kind.OPENED)
    journal.audit(port=call.port, call=call, user=actor.user, action="account.opened", object_kind="port_account", obj=account)
    return account


def _editable(account):
    if account.status == PortAccount.Status.APPROVED:
        raise RuleViolation(_("The account is approved: it is no longer changed."))
    if account.status == PortAccount.Status.FDA_SENT:
        raise RuleViolation(_("The final account is with the principal: it is changed again if the principal queries it."))


def add_line(account, actor, *, section: str, label: str, estimated=None, final=None, supplier: str = "", invoice_number: str = "",
             invoice_date=None, note: str = "", voucher=None) -> AccountLine:
    _agent(actor, account.call)
    _editable(account)
    label = " ".join((label or "").split())
    if len(label) < 2:
        raise RuleViolation(_("Name the line of the account."))
    if section not in Section.values:
        raise RuleViolation(_("Choose the section of the line."))
    estimated, final = _amount(estimated, _("Estimate")), _amount(final, _("Final amount"))
    if account.estimate_frozen and estimated is not None:
        raise RuleViolation(_("The estimate was sent: a new line carries a final amount only."))
    if estimated is None and final is None and voucher is None:
        raise RuleViolation(_("Give the line an amount, or attach its voucher."))
    order = (account.lines.order_by("-order").values_list("order", flat=True).first() or 0) + 10
    line = AccountLine(account=account, section=section, label=label[:200], estimated=estimated, final=final, supplier=supplier.strip()[:160],
                       invoice_number=invoice_number.strip()[:60], invoice_date=invoice_date or None, note=note.strip()[:300], order=order)
    if voucher is not None:
        _attach(line, voucher)
    line.save()
    return line


def _attach(line: AccountLine, uploaded) -> None:
    data = b"".join(uploaded.chunks()) if hasattr(uploaded, "chunks") else uploaded.read()
    if not data:
        raise RuleViolation(_("The file is empty."))
    if len(data) > settings.FLUXAA_MAX_UPLOAD_MB * 1024 * 1024:
        raise RuleViolation(_("File too large (max %(mb)s MB).") % {"mb": settings.FLUXAA_MAX_UPLOAD_MB})
    from django.core.files.base import ContentFile

    name = getattr(uploaded, "name", "voucher")[-200:]
    line.voucher_name, line.voucher_sha256 = name, hashlib.sha256(data).hexdigest()
    line.voucher_type = content_type(data, getattr(uploaded, "content_type", "") or "")
    line.voucher.save(name, ContentFile(data), save=False)


def update_line(line: AccountLine, actor, *, estimated=None, final=None, supplier=None, invoice_number=None, invoice_date=None,
                note=None, voucher=None, label=None) -> AccountLine:
    account = line.account
    _agent(actor, account.call)
    _editable(account)
    if line.cancelled_at is not None:
        raise RuleViolation(_("This line was withdrawn."))
    if estimated is not None:
        value = _amount(estimated, _("Estimate"))
        if account.estimate_frozen and value != line.estimated:
            raise RuleViolation(_("The estimate was sent to the principal: it is no longer changed. Enter the final amount."))
        line.estimated = value
    if final is not None:
        line.final = _amount(final, _("Final amount"))
    if label is not None and not account.estimate_frozen:
        line.label = " ".join(label.split())[:200] or line.label
    for field, value, size in (("supplier", supplier, 160), ("invoice_number", invoice_number, 60), ("note", note, 300)):
        if value is not None:
            setattr(line, field, value.strip()[:size])
    if invoice_date is not None:
        line.invoice_date = invoice_date or None
    if voucher is not None:
        _attach(line, voucher)
    line.save()
    return line


def withdraw_line(line: AccountLine, actor) -> None:
    account = line.account
    _agent(actor, account.call)
    _editable(account)
    if account.estimate_frozen and line.estimated is not None:
        raise RuleViolation(_("A line of the estimate sent stays in the account: give it a final amount of 0 and say why in its note."))
    line.cancelled_at = timezone.now()
    line.save(update_fields=["cancelled_at"])


def _principals(call) -> list[int]:
    return list(call.parties.filter(role="COM", revoked_at__isnull=True).values_list("organization_id", flat=True))


@transaction.atomic
def send_estimate(account: PortAccount, actor, *, advance=None) -> PortAccount:
    """The estimate (pro forma disbursement account) goes to the principal; its amounts are then frozen."""
    call = account.call
    _agent(actor, call)
    if account.status != PortAccount.Status.DRAFT:
        raise RuleViolation(_("The estimate was already sent."))
    if not any(line.estimated is not None for line in account.lines.filter(cancelled_at__isnull=True)):
        raise RuleViolation(_("The estimate has no line yet."))
    if not _principals(call):
        raise RuleViolation(_("No owner or charterer is party to this call: add the principal to the parties first."))
    account.advance_requested = _amount(advance, _("Advance requested"))
    account.status, account.pda_sent_at = PortAccount.Status.PDA_SENT, timezone.now()
    account.save(update_fields=["advance_requested", "status", "pda_sent_at"])
    _event(account, actor, AccountEvent.Kind.PDA_SENT)
    notify(call, ["COM"], key=f"account:{account.pk}:pda", url=_url(call), exclude_user=actor.user,
           title_fr=f"{call.reference} : compte d'escale prévisionnel reçu de {account.agency}",
           title_en=f"{call.reference}: estimate of the port account received from {account.agency}")
    return account


def record_advance(account: PortAccount, actor, *, amount, received_on=None) -> PortAccount:
    _agent(actor, account.call)
    if account.status == PortAccount.Status.APPROVED:
        raise RuleViolation(_("The account is approved: it is no longer changed."))
    account.advance_received = _amount(amount, _("Advance received"))
    account.advance_received_on = received_on or timezone.localdate()
    account.save(update_fields=["advance_received", "advance_received_on"])
    _event(account, actor, AccountEvent.Kind.ADVANCE, text=f"{account.advance_received} {account.currency}")
    return account


@transaction.atomic
def send_final(account: PortAccount, actor) -> PortAccount:
    """The final account goes to the principal: every line carries its final amount; the vouchers go with it."""
    call = account.call
    _agent(actor, call)
    if account.status not in (PortAccount.Status.PDA_SENT, PortAccount.Status.QUERIED, PortAccount.Status.DRAFT):
        raise RuleViolation(_("The final account was already sent."))
    lines = list(account.lines.filter(cancelled_at__isnull=True))
    if not lines:
        raise RuleViolation(_("The account has no line."))
    open_lines = [line.label for line in lines if line.final is None]
    if open_lines:
        raise RuleViolation(_("These lines have no final amount yet (0 when nothing was spent): %(lines)s.") % {"lines": ", ".join(open_lines[:6])})
    if not _principals(call):
        raise RuleViolation(_("No owner or charterer is party to this call: add the principal to the parties first."))
    account.status, account.fda_sent_at = PortAccount.Status.FDA_SENT, timezone.now()
    account.save(update_fields=["status", "fda_sent_at"])
    _event(account, actor, AccountEvent.Kind.FDA_SENT)
    notify(call, ["COM"], key=f"account:{account.pk}:fda:{account.events.count()}", url=_url(call), exclude_user=actor.user, realtime=True,
           title_fr=f"{call.reference} : compte d'escale définitif à approuver ({account.agency})",
           title_en=f"{call.reference}: final port account to approve ({account.agency})")
    return account


def _principal(actor, account):
    if account_side(actor, account.call) != "PRINCIPAL":
        raise PermissionRefused(_("The final account is approved or queried by the principal (owner or charterer) of the call."))
    if account.status != PortAccount.Status.FDA_SENT:
        raise RuleViolation(_("There is no final account waiting for your answer."))


@transaction.atomic
def approve(account: PortAccount, actor) -> PortAccount:
    _principal(actor, account)
    account.status, account.approved_at, account.approved_by_label = PortAccount.Status.APPROVED, timezone.now(), actor.label[:200]
    account.save(update_fields=["status", "approved_at", "approved_by_label"])
    _event(account, actor, AccountEvent.Kind.APPROVED)
    call = account.call
    notify(call, ["AGE"], organizations=[account.agency_id], key=f"account:{account.pk}:approved", url=_url(call), exclude_user=actor.user,
           title_fr=f"{call.reference} : compte d'escale approuvé par le mandant", title_en=f"{call.reference}: port account approved by the principal")
    return account


@transaction.atomic
def query(account: PortAccount, actor, text: str) -> PortAccount:
    _principal(actor, account)
    text = (text or "").strip()
    if len(text) < 5:
        raise RuleViolation(_("Say what you query: the line, the amount, the voucher missing."))
    account.status = PortAccount.Status.QUERIED
    account.save(update_fields=["status"])
    _event(account, actor, AccountEvent.Kind.QUERIED, text=text)
    call = account.call
    notify(call, ["AGE"], organizations=[account.agency_id], key=f"account:{account.pk}:query:{account.events.count()}", url=_url(call),
           exclude_user=actor.user, realtime=True, title_fr=f"{call.reference} : le mandant demande des précisions sur le compte d'escale",
           title_en=f"{call.reference}: the principal queries the port account")
    return account


def voucher_inline(line: AccountLine) -> bool:
    return line.voucher_type in SNIFFED_TYPES


# ================================================================================================ lists
def accounts_for(user):
    """The accounts a person reads: those their agency keeps, those addressed to them as principal."""
    from apps.registry.services.context import port_actor

    actor = port_actor(user)
    qs = PortAccount.objects.filter(call__port=actor.port).select_related("call", "call__vessel", "agency")
    rows = []
    if actor.has("AGE"):
        rows += [(a, "AGENT") for a in qs.filter(agency=actor.org, call__agency=actor.org)]
    if actor.has("COM"):
        mine = rights.call_queryset_for_user(user).values("pk")
        rows += [(a, "PRINCIPAL") for a in qs.filter(call__in=mine).exclude(status=PortAccount.Status.DRAFT)
                 if a.call.parties.filter(role="COM", organization=actor.org, revoked_at__isnull=True).exists()]
    return sorted(rows, key=lambda r: r[0].created_at, reverse=True)


def links(call, actor) -> dict:
    """What the page of a call offers of the money around it, to those concerned only."""
    if actor.user is None or actor.is_system:
        return {}
    side = account_side(actor, call)
    account = get_account(call) if side else None
    return {
        "proforma": can_read_proforma(actor) and call.status != "DRAFT",
        "account": side == "AGENT" or (side == "PRINCIPAL" and account is not None and account.status != PortAccount.Status.DRAFT),
        "account_waiting": side == "PRINCIPAL" and account is not None and account.status == PortAccount.Status.FDA_SENT,
        "laytime": actor.has("AGE", "COM") and rights.can_see_full_call(actor),
    }
