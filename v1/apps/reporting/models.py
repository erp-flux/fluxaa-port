"""The report centre (v1.9): reports read on screen, printed, exported and kept.

A report is computed from the registry when it is opened — nothing is stored — unless the person archives it, or a
subscription sends it: the run is then kept as it was read (its data, its fingerprint, its author), so that what was
printed on a given day can be read again and checked, whatever the registry became since.
"""
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.guards import AppendOnlyModel
from apps.core.models import Port


class ReportRun(AppendOnlyModel):
    """A report as it was read at a given moment: kept, numbered, fingerprinted. Written once."""

    port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="report_runs")
    reference = models.CharField(max_length=30, unique=True)
    code = models.CharField(max_length=20)
    title = models.CharField(max_length=200)
    subtitle = models.CharField(max_length=300, blank=True)
    params = models.JSONField(default=dict, blank=True)
    payload = models.JSONField(default=dict)  # the sections as read: what the screen, the print and the files show
    sha256 = models.CharField(max_length=64)
    language = models.CharField(max_length=2, default="fr")
    generated_at = models.DateTimeField(default=timezone.now)
    generated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    author_label = models.CharField(max_length=200)
    # who may read it again: the roles that read this report when it was kept, within the same organisation scope
    reader_roles = models.JSONField(default=list, blank=True)
    organization = models.ForeignKey("core.Organization", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    scheduled = models.BooleanField(default=False)

    class Meta:
        ordering = ["-generated_at", "-pk"]
        verbose_name = _("archived report")
        verbose_name_plural = _("archived reports")

    def __str__(self) -> str:
        return f"{self.reference} — {self.title}"


class ReportSubscription(models.Model):
    """A report sent on a schedule to one person: daily, weekly or monthly, at an hour of the port. The message
    carries a link, never the figures: the report is read on the platform, by the person, within their rights."""

    class Frequency(models.TextChoices):
        DAILY = "DAILY", _("Every day")
        WEEKLY = "WEEKLY", _("Every week (Monday)")
        MONTHLY = "MONTHLY", _("Every month (the 1st)")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="report_subscriptions")
    code = models.CharField(max_length=20)
    params = models.JSONField(default=dict, blank=True)
    frequency = models.CharField(max_length=8, choices=Frequency.choices, default=Frequency.DAILY)
    hour_local = models.PositiveSmallIntegerField(default=6)
    language = models.CharField(max_length=2, default="fr")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)
    last_sent_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["user", "code"]
        constraints = [models.UniqueConstraint(fields=["user", "code"], name="uniq_report_subscription")]
        verbose_name = _("report subscription")
        verbose_name_plural = _("report subscriptions")
