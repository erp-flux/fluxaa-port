"""Compliance of the vessels that call (v1.9): the register of their certificates, the lists a vessel is screened
against, the inspections on board and the detentions.

The platform points out — a certificate that expires before the departure, a name found on a list, a detention in
force — and people decide. One rule only is enforced by the registry: no departure clearance while a detention stands.
"""
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.guards import AppendOnlyModel, NoDeleteModel
from apps.core.models import Organization, Port
from apps.registry.models import Document, PortCall, Vessel

CERTIFICATE_KINDS = [
    ("REGISTRY", _("Certificate of registry")), ("CLASS", _("Certificate of class")), ("LOADLINE", _("International load line certificate")),
    ("SAFCON", _("Safety construction certificate")), ("SAFEQ", _("Safety equipment certificate")), ("SAFRADIO", _("Safety radio certificate")),
    ("SMC", _("Safety management certificate (ISM)")), ("DOC", _("Document of compliance (ISM)")), ("ISSC", _("International ship security certificate (ISPS)")),
    ("IOPP", _("International oil pollution prevention certificate")), ("IAPP", _("International air pollution prevention certificate")),
    ("ISPP", _("International sewage pollution prevention certificate")), ("BWM", _("Ballast water management certificate")),
    ("CLC", _("Civil liability certificate (CLC, oil pollution)")), ("BUNKERS", _("Bunkers convention certificate")),
    ("PANDI", _("P&I certificate of entry")), ("MLC", _("Maritime labour certificate")), ("COF", _("Certificate of fitness (chemicals, gas)")),
    ("TONNAGE", _("International tonnage certificate")), ("OTHER", _("Other certificate")),
]


class VesselCertificate(NoDeleteModel):
    """One certificate of a vessel as last presented: who issued it, until when it holds. A renewal supersedes it."""

    vessel = models.ForeignKey(Vessel, on_delete=models.PROTECT, related_name="certificates")
    kind = models.CharField(max_length=10, choices=CERTIFICATE_KINDS)
    name = models.CharField(max_length=160, blank=True, help_text=_("As written on the document, when the list has no line for it."))
    number = models.CharField(max_length=80, blank=True)
    issued_by = models.CharField(max_length=160, blank=True)
    issued_on = models.DateField(null=True, blank=True)
    expires_on = models.DateField(null=True, blank=True)
    document = models.ForeignKey(Document, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    source = models.CharField(max_length=12, default="manual")
    recorded_at = models.DateTimeField(default=timezone.now)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    recorded_label = models.CharField(max_length=200)
    superseded_at = models.DateTimeField(null=True, blank=True)
    warned_calls = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["vessel", "kind", "-recorded_at"]

    @property
    def label(self) -> str:
        return self.name or self.get_kind_display()


class WatchList(models.Model):
    """A list vessels are screened against: a sanctions list the port follows, or the list of vessels a port or a
    terminal does not receive."""

    class Kind(models.TextChoices):
        SANCTIONS = "SANCTIONS", _("Sanctions list")
        EXCLUSION = "EXCLUSION", _("Vessels not received (port or terminal)")

    port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="watch_lists")
    name = models.CharField(max_length=160)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    owner_org = models.ForeignKey(Organization, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
                                  help_text=_("Empty for a list of the port; a terminal for its own list."))
    source = models.CharField(max_length=300, blank=True, help_text=_("Where the list comes from: authority, publication, date."))
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)
    updated_label = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["kind", "name"]
        constraints = [models.UniqueConstraint(fields=["port", "name"], name="uniq_watch_list_name")]
        verbose_name = _("screening list")
        verbose_name_plural = _("screening lists")

    def __str__(self) -> str:
        return self.name


class WatchListEntry(NoDeleteModel):
    watch_list = models.ForeignKey(WatchList, on_delete=models.PROTECT, related_name="entries")
    imo = models.CharField(max_length=7, blank=True)
    vessel_name = models.CharField(max_length=160, blank=True)
    company = models.CharField(max_length=200, blank=True)
    reason = models.CharField(max_length=300, blank=True)
    reference = models.CharField(max_length=120, blank=True)
    listed_on = models.DateField(null=True, blank=True)
    added_at = models.DateTimeField(default=timezone.now)
    added_label = models.CharField(max_length=200, blank=True)
    delisted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["vessel_name", "imo", "company"]
        indexes = [models.Index(fields=["watch_list", "imo"])]


class Screening(AppendOnlyModel):
    """One screening of the vessel of a call against the lists in force: what was found, or that nothing was."""

    call = models.ForeignKey(PortCall, on_delete=models.PROTECT, related_name="screenings")
    at = models.DateTimeField(default=timezone.now)
    trigger = models.CharField(max_length=12)
    lists_checked = models.PositiveIntegerField(default=0)
    hits = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-at", "-pk"]


class ScreeningReview(AppendOnlyModel):
    """What a person concluded of the hits of a screening: a namesake set aside, or a match confirmed."""

    class Outcome(models.TextChoices):
        CLEARED = "CLEARED", _("Set aside (not this vessel)")
        CONFIRMED = "CONFIRMED", _("Confirmed (this vessel is on the list)")

    screening = models.ForeignKey(Screening, on_delete=models.PROTECT, related_name="reviews")
    outcome = models.CharField(max_length=10, choices=Outcome.choices)
    note = models.CharField(max_length=400)
    at = models.DateTimeField(default=timezone.now)
    by_label = models.CharField(max_length=200)
    by_role = models.CharField(max_length=3, blank=True)

    class Meta:
        ordering = ["at", "pk"]


class Inspection(NoDeleteModel):
    """An inspection on board during a call — port state control, flag, class, terminal, administration — with its
    outcome. A detention stands until the authority lifts it."""

    class Kind(models.TextChoices):
        PSC = "PSC", _("Port state control")
        FLAG = "FLAG", _("Flag state")
        CLASS = "CLASS", _("Classification society")
        TERMINAL = "TERMINAL", _("Terminal safety inspection")
        CUSTOMS = "CUSTOMS", _("Customs")
        HEALTH = "HEALTH", _("Health")
        OTHER = "OTHER", _("Other")

    class Outcome(models.TextChoices):
        PENDING = "PENDING", _("In progress")
        CLEAR = "CLEAR", _("No deficiency")
        DEFICIENCIES = "DEFICIENCY", _("Deficiencies to rectify")
        DETENTION = "DETENTION", _("Detention")

    call = models.ForeignKey(PortCall, on_delete=models.PROTECT, related_name="inspections")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    authority = models.CharField(max_length=160)
    inspector = models.CharField(max_length=160, blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)
    outcome = models.CharField(max_length=10, choices=Outcome.choices, default=Outcome.PENDING)
    deficiencies = models.PositiveSmallIntegerField(default=0)
    findings = models.TextField(blank=True)
    actions = models.TextField(blank=True)
    detained = models.BooleanField(default=False)
    detention_lifted_at = models.DateTimeField(null=True, blank=True)
    lifted_label = models.CharField(max_length=200, blank=True)
    lifted_note = models.CharField(max_length=400, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    recorded_label = models.CharField(max_length=200)
    recorded_role = models.CharField(max_length=3, blank=True)
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-started_at"]

    @property
    def detention_in_force(self) -> bool:
        return self.detained and self.detention_lifted_at is None
