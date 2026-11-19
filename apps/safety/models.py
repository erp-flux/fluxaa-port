"""Incidents, follow-up actions, and the activities (exercises, meetings…) a port plans (FLX-CDC-002 v1.7, EXG-R-14/15)."""
from __future__ import annotations

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from apps.core.guards import AppendOnlyModel, NoDeleteModel
from apps.core.models import Organization, Port, User, pick

from . import catalog


class Incident(NoDeleteModel):
    class Status(models.TextChoices):
        REPORTED = "REPORTED", _("Reported")
        ACKNOWLEDGED = "ACKNOWLEDGED", _("Taken over by the harbour master")
        INVESTIGATING = "INVESTIGATING", _("Under investigation")
        ACTIONS = "ACTIONS", _("Corrective actions in progress")
        CLOSED = "CLOSED", _("Closed")

    OPEN = ("REPORTED", "ACKNOWLEDGED", "INVESTIGATING", "ACTIONS")

    port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="incidents")
    reference = models.CharField(max_length=30, unique=True)
    category = models.CharField(_("category"), max_length=20)
    severity = models.CharField(_("severity"), max_length=16)
    status = models.CharField(max_length=14, choices=Status.choices, default=Status.REPORTED)
    call = models.ForeignKey("registry.PortCall", on_delete=models.PROTECT, null=True, blank=True, related_name="incidents")
    berth = models.ForeignKey("core.Berth", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    vessel = models.ForeignKey("registry.Vessel", on_delete=models.PROTECT, null=True, blank=True, related_name="incidents")
    vessel_label = models.CharField(max_length=160, blank=True)
    title = models.CharField(_("title"), max_length=200)
    occurred_at = models.DateTimeField(_("occurred at"))
    reported_at = models.DateTimeField(default=timezone.now)
    location = models.CharField(_("place"), max_length=200, blank=True)
    description = models.TextField(_("what happened"))
    details = models.JSONField(default=dict, blank=True)
    reporter_user = models.ForeignKey(User, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    reporter_label = models.CharField(max_length=200)
    reporter_org = models.ForeignKey(Organization, on_delete=models.PROTECT, null=True, blank=True, related_name="incidents_reported")
    shared_with = models.ManyToManyField(Organization, blank=True, related_name="incidents_shared")
    notice_due_at = models.DateTimeField(null=True, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    acknowledged_by = models.CharField(max_length=200, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    root_cause = models.TextField(blank=True)
    lessons = models.TextField(blank=True)

    class Meta:
        ordering = ["-occurred_at", "-pk"]
        indexes = [models.Index(fields=["port", "status"]), models.Index(fields=["port", "category"])]
        verbose_name = _("incident")
        verbose_name_plural = _("incidents")

    def __str__(self) -> str:
        return f"{self.reference} — {self.title}"

    @property
    def category_label(self) -> str:
        return catalog.category_label(self.category)

    def get_severity_label(self, lang: str) -> str:
        row = next((s for s in catalog.SEVERITIES if s[0] == self.severity), None)
        if row is None:
            return self.severity
        return (row[1] if lang == "fr" else row[2]).split(" (")[0]

    @property
    def severity_label(self) -> str:
        return pick(self.get_severity_label("fr"), self.get_severity_label("en"))

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN

    @property
    def late_notice(self) -> bool:
        """Reported after the time the category allows, counted from the occurrence."""
        return bool(self.notice_due_at and self.reported_at > self.notice_due_at)

    @property
    def overdue_ack(self) -> bool:
        return bool(self.status == self.Status.REPORTED and self.notice_due_at and timezone.now() > self.notice_due_at)


class IncidentEntry(AppendOnlyModel):
    """The trail of an incident: the report, each complement, each change of state, each note."""

    class Kind(models.TextChoices):
        REPORT = "REPORT", _("Report")
        UPDATE = "UPDATE", _("Complement")
        STATUS = "STATUS", _("Change of state")
        NOTE = "NOTE", _("Note")
        SEVERITY = "SEVERITY", _("Reclassification")
        SHARED = "SHARED", _("Shared")
        CLOSURE = "CLOSURE", _("Closure")

    incident = models.ForeignKey(Incident, on_delete=models.PROTECT, related_name="entries")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    at = models.DateTimeField(default=timezone.now)
    by_label = models.CharField(max_length=200)
    by_role = models.CharField(max_length=3, blank=True)
    text = models.TextField(blank=True)
    payload = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["at", "pk"]


class FollowUpAction(NoDeleteModel):
    """An action decided after an incident, an exercise, a meeting or an audit; someone owns it, it has a date."""

    class Status(models.TextChoices):
        OPEN = "OPEN", _("Open")
        DONE = "DONE", _("Done")
        CANCELLED = "CANCELLED", _("Cancelled")

    port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="follow_up_actions")
    incident = models.ForeignKey(Incident, on_delete=models.PROTECT, null=True, blank=True, related_name="actions")
    activity = models.ForeignKey("safety.PortActivity", on_delete=models.PROTECT, null=True, blank=True, related_name="actions")
    kind = models.CharField(max_length=12, default="CORRECTIVE", choices=[
        ("CORRECTIVE", _("Corrective")), ("PREVENTIVE", _("Preventive")), ("DECISION", _("Decision")), ("FOLLOW_UP", _("Follow-up"))])
    description = models.CharField(_("action"), max_length=400)
    owner_org = models.ForeignKey(Organization, on_delete=models.PROTECT, null=True, blank=True, related_name="safety_actions")
    owner_label = models.CharField(_("owner"), max_length=200, blank=True)
    due_date = models.DateField(_("due date"), null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(default=timezone.now)
    created_by_label = models.CharField(max_length=200)
    done_at = models.DateTimeField(null=True, blank=True)
    done_note = models.CharField(max_length=400, blank=True)
    reminded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["status", "due_date", "pk"]

    @property
    def overdue(self) -> bool:
        return self.status == self.Status.OPEN and bool(self.due_date and self.due_date < timezone.localdate())


class ActivityType(NoDeleteModel):
    """What a port plans — a catalogue each port adjusts: its frequency, who organises, who is invited."""

    port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="activity_types")
    code = models.CharField(max_length=24)
    family = models.CharField(max_length=10, choices=[(f[0], f[1]) for f in catalog.FAMILIES])
    domain = models.CharField(max_length=10, choices=[(d[0], d[1]) for d in catalog.DOMAINS])
    name_fr = models.CharField(max_length=200)
    name_en = models.CharField(max_length=200)
    reference = models.CharField(_("reference text"), max_length=300, blank=True)
    reference_en = models.CharField(_("reference text (English)"), max_length=300, blank=True,
                                    help_text=_("Empty: the text above is shown to every reader."))
    interval_days = models.PositiveIntegerField(_("planned every (days)"), null=True, blank=True)
    max_gap_days = models.PositiveIntegerField(_("longest gap allowed (days)"), null=True, blank=True)
    duration_hours = models.PositiveIntegerField(default=2)
    confidential = models.BooleanField(_("confidential"), default=False, help_text=_(
        "The scenario and the evaluation are read by the organiser, the port security officer and the harbour master only."))
    organiser_roles = models.JSONField(default=list)
    invite_roles = models.JSONField(default=list)
    agenda = models.JSONField(default=list, blank=True)
    criteria = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["family", "name_fr"]
        constraints = [models.UniqueConstraint(fields=["port", "code"], name="uniq_activity_type_per_port")]

    @property
    def name(self) -> str:
        return pick(self.name_fr, self.name_en)

    @property
    def reference_text(self) -> str:
        """The reference text in the reader's language; a port that wrote only one is read as written."""
        return pick(self.reference, self.reference_en or self.reference)

    def __str__(self) -> str:
        return self.name


class PortActivity(NoDeleteModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", _("In preparation")
        CONVENED = "CONVENED", _("Convened")
        HELD = "HELD", pgettext_lazy("activity", "Held")  # “tenue”, not the “held” of a hold point (“bloqué”)
        CLOSED = "CLOSED", _("Closed")
        POSTPONED = "POSTPONED", _("Postponed")
        CANCELLED = "CANCELLED", _("Cancelled")

    PLANNED = ("DRAFT", "CONVENED", "POSTPONED")

    port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="activities")
    type = models.ForeignKey(ActivityType, on_delete=models.PROTECT, related_name="activities")
    reference = models.CharField(max_length=30, unique=True)
    title = models.CharField(max_length=200)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)
    location = models.CharField(max_length=200, blank=True)
    call = models.ForeignKey("registry.PortCall", on_delete=models.PROTECT, null=True, blank=True, related_name="activities")
    incident = models.ForeignKey(Incident, on_delete=models.PROTECT, null=True, blank=True, related_name="activities")
    organiser_org = models.ForeignKey(Organization, on_delete=models.PROTECT, null=True, blank=True, related_name="activities_organised")
    organiser_label = models.CharField(max_length=200)
    invited_orgs = models.ManyToManyField(Organization, blank=True, related_name="activities_invited")
    objectives = models.TextField(blank=True)
    scenario = models.TextField(blank=True)
    agenda = models.JSONField(default=list, blank=True)  # [{"title","notes"}]
    attendance = models.JSONField(default=list, blank=True)  # [{"org","name","present"}]
    minutes = models.TextField(blank=True)
    evaluation = models.JSONField(default=dict, blank=True)  # {"scores": {i: 0-3}, "summary", "result"}
    held_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    reminded = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-starts_at", "-pk"]
        indexes = [models.Index(fields=["port", "starts_at"])]

    def __str__(self) -> str:
        return f"{self.reference} — {self.title}"

    @property
    def is_planned(self) -> bool:
        return self.status in self.PLANNED
