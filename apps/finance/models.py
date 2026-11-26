"""Money around a call (v1.9), kept apart from the registry of facts.

Three things, three audiences:
- the port's tariff, public to the port community, and the pro forma of port dues computed from it for a call;
- the port account an agency keeps for its principal — estimate (PDA), advance, final account (FDA) with its vouchers,
  approved or queried by the principal. It is private to the two of them: neither the port nor the other parties read it;
- the laytime simulation of one organisation, private to it: a calculation on the times of the registry, never a record.

The platform issues no invoice and holds no payment.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.guards import AppendOnlyModel, NoDeleteModel
from apps.core.models import Organization, Port, pick
from apps.registry.models import PortCall


class Section(models.TextChoices):
    PORT_DUES = "PORT_DUES", _("Port dues")
    PILOTAGE = "PILOTAGE", _("Pilotage")
    TOWAGE = "TOWAGE", _("Towage")
    MOORING = "MOORING", _("Mooring and unmooring")
    CARGO = "CARGO", _("Cargo and terminal")
    AGENCY = "AGENCY", _("Agency fee")
    CREW = "CREW", _("Crew and husbandry")
    SUPPLIES = "SUPPLIES", _("Supplies and services")
    OTHER = "OTHER", _("Other")


class TariffItem(models.Model):
    """A line of the port's public tariff: what is charged, on which basis, at which rate."""

    class Basis(models.TextChoices):
        CALL = "CALL", _("Per call (flat)")
        GT = "GT", _("Per gross ton (GT)")
        GT_DAY = "GT_DAY", _("Per gross ton and per day in the port")
        LOA_HOUR = "LOA_H", _("Per metre of length overall and per hour alongside")
        TONNE = "TONNE", _("Per tonne of cargo")
        HOUR = "HOUR", _("Per hour alongside")
        MOVE = "MOVE", _("Per movement (number below)")
        UNIT = "UNIT", _("Per unit (number below)")
        # v1.10 — the validity fixed when the call is announced is a basis of the port's bill (EXG-R-02): the days
        # reserved are charged whether the call closes before their end or not, and the days beyond them apart
        VALIDITY_DAY = "VAL_DAY", _("Per day of validity of the announcement")
        GT_VALIDITY_DAY = "GT_VAL", _("Per gross ton and per day of validity of the announcement")
        OVERRUN_DAY = "OVR_DAY", _("Per day beyond the validity of the announcement")

    port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="tariff_items", verbose_name=_("port"))
    code = models.CharField(_("code"), max_length=20)
    section = models.CharField(_("section"), max_length=10, choices=Section.choices, default=Section.PORT_DUES)
    label_fr = models.CharField(_("label (French)"), max_length=200)
    label_en = models.CharField(_("label (English)"), max_length=200)
    basis = models.CharField(_("basis"), max_length=8, choices=Basis.choices)
    rate = models.DecimalField(_("rate"), max_digits=14, decimal_places=4)
    minimum = models.DecimalField(_("minimum charge"), max_digits=14, decimal_places=2, null=True, blank=True)
    default_quantity = models.DecimalField(_("number (movements, units)"), max_digits=10, decimal_places=2, null=True, blank=True,
                                           help_text=_("For the bases “per movement” and “per unit”: the number counted for an ordinary call."))
    cargo_kinds = models.JSONField(_("kinds of cargo concerned"), default=list, blank=True, help_text=_("Empty = every cargo."))
    berth_kinds = models.JSONField(_("operating areas concerned"), default=list, blank=True, help_text=_("Empty = every area."))
    reference = models.CharField(_("reference text"), max_length=200, blank=True, help_text=_("Article of the tariff, decree…"))
    order = models.PositiveIntegerField(_("order"), default=0)
    is_active = models.BooleanField(_("in force"), default=True)

    class Meta:
        ordering = ["port", "order", "code"]
        constraints = [models.UniqueConstraint(fields=["port", "code"], name="uniq_tariff_code_per_port")]
        verbose_name = _("tariff line")
        verbose_name_plural = _("port tariff")

    def __str__(self) -> str:
        return f"{self.code} — {self.label}"

    @property
    def label(self) -> str:
        return pick(self.label_fr, self.label_en)


def voucher_upload_to(instance, filename):
    safe = "".join(c for c in filename if c.isalnum() or c in "._-")[-80:] or "voucher"
    call = instance.account.call
    return f"accounts/{call.port.code}/{call.reference}/{uuid.uuid4().hex}_{safe}"


class PortAccount(NoDeleteModel):
    """The account of a call, kept by the agency for its principal (owner or charterer)."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", _("In preparation")
        PDA_SENT = "PDA_SENT", _("Estimate sent")
        FDA_SENT = "FDA_SENT", _("Final account sent")
        QUERIED = "QUERIED", _("Queried by the principal")
        APPROVED = "APPROVED", _("Approved by the principal")

    call = models.OneToOneField(PortCall, on_delete=models.PROTECT, related_name="port_account")
    agency = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="+")
    currency = models.CharField(max_length=3, default="USD")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    advance_requested = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    advance_received = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    advance_received_on = models.DateField(null=True, blank=True)
    pda_sent_at = models.DateTimeField(null=True, blank=True)
    fda_sent_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by_label = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")

    class Meta:
        verbose_name = _("port account")
        verbose_name_plural = _("port accounts")

    def __str__(self) -> str:
        return f"{self.call.reference} — {self.get_status_display()}"

    @property
    def estimate_frozen(self) -> bool:
        return self.status != self.Status.DRAFT

    @property
    def final_open(self) -> bool:
        return self.status in (self.Status.DRAFT, self.Status.PDA_SENT, self.Status.QUERIED)


class AccountLine(NoDeleteModel):
    account = models.ForeignKey(PortAccount, on_delete=models.PROTECT, related_name="lines")
    section = models.CharField(max_length=10, choices=Section.choices, default=Section.OTHER)
    label = models.CharField(max_length=200)
    tariff_code = models.CharField(max_length=20, blank=True)
    basis_note = models.CharField(max_length=200, blank=True)
    estimated = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    final = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    supplier = models.CharField(max_length=160, blank=True)
    invoice_number = models.CharField(max_length=60, blank=True)
    invoice_date = models.DateField(null=True, blank=True)
    voucher = models.FileField(upload_to=voucher_upload_to, max_length=300, blank=True)
    voucher_name = models.CharField(max_length=255, blank=True)
    voucher_type = models.CharField(max_length=120, blank=True)
    voucher_sha256 = models.CharField(max_length=64, blank=True)
    note = models.CharField(max_length=300, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["order", "pk"]

    @property
    def variance(self) -> Decimal | None:
        if self.final is None or self.estimated is None:
            return None
        return self.final - self.estimated


class AccountEvent(AppendOnlyModel):
    """The trail of an account — sent, advance, queried, approved — with the totals at that moment. As private as the account."""

    class Kind(models.TextChoices):
        OPENED = "OPENED", _("Account opened")
        PDA_SENT = "PDA_SENT", _("Estimate sent to the principal")
        ADVANCE = "ADVANCE", _("Advance recorded")
        FDA_SENT = "FDA_SENT", _("Final account sent to the principal")
        QUERIED = "QUERIED", _("Queried by the principal")
        APPROVED = "APPROVED", _("Approved by the principal")

    account = models.ForeignKey(PortAccount, on_delete=models.PROTECT, related_name="events")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    at = models.DateTimeField(default=timezone.now)
    by_label = models.CharField(max_length=200)
    by_role = models.CharField(max_length=3, blank=True)
    text = models.TextField(blank=True)
    totals = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["at", "pk"]


class LaytimeScenario(models.Model):
    """A laytime calculation one organisation keeps for itself on a call: its clauses, its result. Never a record of
    the registry; read by that organisation alone."""

    call = models.ForeignKey(PortCall, on_delete=models.PROTECT, related_name="+")
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=120)
    params = models.JSONField(default=dict)
    result = models.JSONField(default=dict)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    updated_at = models.DateTimeField(default=timezone.now)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [models.UniqueConstraint(fields=["call", "organization", "name"], name="uniq_laytime_scenario")]
