"""What a terminal adds to the calls at its berths (v1.9): its own checks in the ship/shore checklist, and the parcels
of cargo of a call."""
from __future__ import annotations

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.guards import NoDeleteModel
from apps.core.models import Organization, Port, pick
from apps.registry.models import QUANTITY_UNITS, PortCall


class TerminalCheck(models.Model):
    """A check a terminal requires at its berths beyond the standard list: it is added to the ship/shore checklist
    of every call it receives, answered and signed with the rest."""

    class Side(models.TextChoices):
        SHIP = "SHIP", _("The ship")
        SHORE = "SHORE", _("The terminal")
        BOTH = "BOTH", _("Both, jointly")

    port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="+")
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="terminal_checks")
    text_fr = models.CharField(max_length=300)
    text_en = models.CharField(max_length=300)
    side = models.CharField(max_length=5, choices=Side.choices, default=Side.BOTH)
    is_value = models.BooleanField(default=False, help_text=_("An agreed figure or text written in, instead of yes / no."))
    repetitive = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(default=timezone.now)
    updated_label = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["organization", "order", "pk"]

    @property
    def text(self) -> str:
        return pick(self.text_fr, self.text_en)


class CargoParcel(NoDeleteModel):
    """One parcel of the cargo of a call: a grade, a consignee, a bill of lading. A call carries one or several."""

    call = models.ForeignKey(PortCall, on_delete=models.PROTECT, related_name="parcels")
    number = models.PositiveSmallIntegerField()
    product = models.CharField(max_length=120)
    quantity = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    unit = models.CharField(max_length=8, default="MT", choices=QUANTITY_UNITS)
    shipper = models.CharField(max_length=160, blank=True)
    consignee = models.CharField(max_length=160, blank=True)
    bl_number = models.CharField(max_length=60, blank=True)
    bl_quantity = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    outturn_quantity = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    stowage = models.CharField(max_length=120, blank=True, help_text=_("Tanks, holds or bays; shore tank or yard."))
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    created_label = models.CharField(max_length=200)
    updated_label = models.CharField(max_length=200, blank=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["call", "number"]
        constraints = [models.UniqueConstraint(fields=["call", "number"], name="uniq_parcel_number_per_call")]

    @property
    def difference(self):
        """Outturn against the bill of lading, in the parcel's unit and in per cent."""
        if self.bl_quantity is None or self.outturn_quantity is None:
            return None
        diff = self.outturn_quantity - self.bl_quantity
        return {"quantity": diff, "percent": round(float(diff / self.bl_quantity * 100), 3) if self.bl_quantity else None}
