"""Planning of the port (v1.9): what the harbour master's office keeps beside the calls.

Berths that are closed for a time, the time of arrival it asks of a vessel, the position it gives her at anchor, the
movements of the day with their pilots and tugs, the log of the watch and the weather read at the berths. None of it
replaces a decision recorded on a call: it is what the decisions are taken with.
"""
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.guards import AppendOnlyModel, NoDeleteModel
from apps.core.models import Berth, Organization, Port
from apps.registry.models import PortCall


class BerthClosure(NoDeleteModel):
    """A berth or an area out of use for a period: maintenance, dredging, works, weather."""

    class Kind(models.TextChoices):
        MAINTENANCE = "MAINTENANCE", _("Maintenance")
        WORKS = "WORKS", _("Works")
        DREDGING = "DREDGING", _("Dredging")
        WEATHER = "WEATHER", _("Weather")
        OTHER = "OTHER", _("Other")

    port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="berth_closures")
    berth = models.ForeignKey(Berth, on_delete=models.PROTECT, related_name="closures")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.MAINTENANCE)
    reason = models.CharField(max_length=300)
    created_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    created_label = models.CharField(max_length=200)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["starts_at"]


class ArrivalRequest(NoDeleteModel):
    """The time at which the harbour master asks a vessel to arrive at the pilot station (just-in-time arrival): the
    berth is not free before, so the vessel may slow down rather than wait at anchor."""

    call = models.ForeignKey(PortCall, on_delete=models.PROTECT, related_name="arrival_requests")
    rta = models.DateTimeField(_("requested time of arrival"))
    reason = models.CharField(max_length=300)
    issued_at = models.DateTimeField(default=timezone.now)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    issued_label = models.CharField(max_length=200)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    acknowledged_label = models.CharField(max_length=200, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-issued_at"]


class AnchoragePosition(NoDeleteModel):
    """The position given to a vessel at anchor, with the circle she may swing in. Her AIS position is watched against it."""

    call = models.ForeignKey(PortCall, on_delete=models.PROTECT, related_name="anchorage_positions")
    berth = models.ForeignKey(Berth, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    radius_m = models.PositiveIntegerField(default=300)
    assigned_at = models.DateTimeField(default=timezone.now)
    assigned_label = models.CharField(max_length=200)
    released_at = models.DateTimeField(null=True, blank=True)
    last_alert_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-assigned_at"]


class MarineResource(models.Model):
    """A pilot, a tug, a mooring gang or a launch of the port's marine services."""

    class Kind(models.TextChoices):
        PILOT = "PILOT", _("Pilot")
        TUG = "TUG", _("Tug")
        MOORING = "MOORING", _("Mooring gang")
        LAUNCH = "LAUNCH", _("Pilot boat / launch")

    port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="marine_resources")
    kind = models.CharField(max_length=8, choices=Kind.choices)
    name = models.CharField(max_length=120)
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    detail = models.CharField(max_length=200, blank=True, help_text=_("Bollard pull of a tug, licence of a pilot…"))
    is_active = models.BooleanField(default=True)
    unavailable_from = models.DateTimeField(null=True, blank=True)
    unavailable_until = models.DateTimeField(null=True, blank=True)
    unavailable_reason = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["kind", "name"]
        constraints = [models.UniqueConstraint(fields=["port", "kind", "name"], name="uniq_marine_resource")]
        verbose_name = _("marine resource")
        verbose_name_plural = _("marine resources")

    def __str__(self) -> str:
        """“Pilot S. Adjovi”, “Tug Mono” — and not “Pilot Pilot S. Adjovi” when the name already says what it is."""
        kind = str(self.get_kind_display())
        said = self.name.casefold().startswith(kind.split()[0].casefold())
        return self.name if said else f"{kind} {self.name}"

    def unavailable_at(self, when) -> bool:
        return bool(self.unavailable_from and self.unavailable_from <= when and (self.unavailable_until is None or when < self.unavailable_until))


class Movement(NoDeleteModel):
    """A movement of a vessel in the port waters, with the pilots, tugs and gangs that serve it."""

    class Kind(models.TextChoices):
        ARRIVAL = "ARRIVAL", _("Arrival (to the roads)")
        BERTHING = "BERTHING", _("Berthing")
        SHIFTING = "SHIFTING", _("Shifting")
        UNBERTHING = "UNBERTHING", _("Unberthing")
        DEPARTURE = "DEPARTURE", _("Departure")

    class Status(models.TextChoices):
        PLANNED = "PLANNED", _("Planned")
        CONFIRMED = "CONFIRMED", _("Confirmed by the marine services")
        DONE = "DONE", _("Done")
        CANCELLED = "CANCELLED", _("Cancelled")

    port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="movements")
    call = models.ForeignKey(PortCall, on_delete=models.PROTECT, related_name="movements")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    planned_at = models.DateTimeField()
    place_from = models.CharField(max_length=80, blank=True)
    place_to = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PLANNED)
    resource_ids = models.JSONField(default=list, blank=True)
    note = models.CharField(max_length=300, blank=True)
    ordered_label = models.CharField(max_length=200)
    created_at = models.DateTimeField(default=timezone.now)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    confirmed_label = models.CharField(max_length=200, blank=True)
    done_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True)
    # Emergency movement (v1.9, EXG-M-08): ordered at once by the harbour master, it stands for the movement
    # authorization until ``stands_until``; it is regularised afterwards by the harbour master's written account
    emergency = models.BooleanField(default=False)
    emergency_reason = models.CharField(max_length=400, blank=True)
    ordered_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    stands_until = models.DateTimeField(null=True, blank=True)
    regularised_at = models.DateTimeField(null=True, blank=True)
    regularised_label = models.CharField(max_length=200, blank=True)
    regularisation = models.TextField(blank=True)

    class Meta:
        ordering = ["planned_at", "pk"]
        indexes = [models.Index(fields=["port", "planned_at"])]

    @property
    def to_regularise(self) -> bool:
        return self.emergency and self.regularised_at is None and self.status != self.Status.CANCELLED


class WatchLogEntry(AppendOnlyModel):
    """The log of the harbour master's watch: what happened, what was instructed, what is handed over. Written once."""

    class Category(models.TextChoices):
        EVENT = "EVENT", _("Event")
        INSTRUCTION = "INSTRUCTION", _("Instruction")
        INFORMATION = "INFO", _("Information")
        HANDOVER = "HANDOVER", _("Handover of the watch")

    port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="watch_log")
    at = models.DateTimeField(default=timezone.now)
    category = models.CharField(max_length=12, choices=Category.choices, default=Category.EVENT)
    text = models.TextField()
    call = models.ForeignKey(PortCall, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    author_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    author_label = models.CharField(max_length=200)
    author_role = models.CharField(max_length=3, blank=True)
    snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-at", "-pk"]


class WeatherObservation(AppendOnlyModel):
    """The weather read at a berth or for the port: by a person, or sent by a station through the API."""

    port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="weather")
    berth = models.ForeignKey(Berth, on_delete=models.PROTECT, null=True, blank=True, related_name="weather")
    observed_at = models.DateTimeField(default=timezone.now)
    wind_kn = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    gust_kn = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    wind_dir_deg = models.PositiveSmallIntegerField(null=True, blank=True)
    swell_m = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    current_kn = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    visibility_nm = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    source = models.CharField(max_length=40, default="manual")
    entered_label = models.CharField(max_length=200, blank=True)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-observed_at", "-pk"]
        indexes = [models.Index(fields=["port", "observed_at"])]
