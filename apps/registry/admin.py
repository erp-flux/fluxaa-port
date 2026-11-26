"""Settings of the port's call templates and reference lists — no code delivery needed (EF-16)."""
from __future__ import annotations

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.utils.text import capfirst
from django.utils.translation import gettext_lazy as _

from apps.core.admin import PortScopedAdmin, RolesField

from .models import (
    CallTemplate,
    DocumentType,
    FormPolicy,
    FormTemplate,
    HoldPoint,
    HoldPointRequirement,
    InterruptionCause,
    MilestoneType,
    PortDefaultParty,
    ReportAccess,
    RequestType,
    TemplateTask,
    TemplateVersion,
    Vessel,
    WebhookSubscription,
)
from .services.templates import new_draft_version, publish_version


class TemplateVersionInline(admin.TabularInline):
    model = TemplateVersion
    extra = 0
    fields = ("number", "status", "published_at", "notes")
    readonly_fields = ("number", "status", "published_at", "notes")
    show_change_link = True
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(CallTemplate)
class CallTemplateAdmin(PortScopedAdmin):
    list_display = ("code", "name_fr", "name_en", "kind", "cargo_kinds", "published", "is_active")
    list_filter = ("kind", "is_active")
    inlines = [TemplateVersionInline]
    actions = ["create_draft"]

    @admin.display(description=_("published version"))
    def published(self, obj):
        version = obj.published_version
        return f"v{version.number}" if version else "—"

    @admin.action(description=_("Create a draft version (copy of the published one) to edit"), permissions=["change"])
    def create_draft(self, request, queryset):
        for template in queryset:
            draft = new_draft_version(template, request.user)
            self.message_user(request, _("Draft v%(n)s of %(code)s ready to edit.") % {"n": draft.number, "code": template.code})


class TemplateTaskForm(forms.ModelForm):
    co_roles = RolesField(label=_("co-signing roles"))

    class Meta:
        model = TemplateTask
        fields = "__all__"


class TemplateTaskInline(admin.StackedInline):
    model = TemplateTask
    form = TemplateTaskForm
    extra = 0
    fieldsets = (
        (None, {"fields": (("number", "order"), ("section_fr", "section_en"), "title_fr", "title_en")}),
        (_("Who and how"), {"fields": (("role", "nature", "joint"), "co_roles")}),
        (_("Deadline (always relative)"), {"fields": (("anchor", "offset_minutes"), ("timing_fr", "timing_en"))}),
        (_("Criticality"), {"fields": (("criticality", "confidentiality"), "hold_basis", "not_applicable_allowed", "green_light")}),
        (_("Completed by"), {"classes": ("collapse",), "fields": (("request_type_code", "request_side"), "milestone_codes",
                                                                  "document_type_code", "auto_event", "continuous",
                                                                  "per_vessel", "berth_kinds", "cargo_kinds")}),
    )

    def _editable(self, obj):
        return obj is not None and obj.status == TemplateVersion.Status.DRAFT

    def has_add_permission(self, request, obj=None):
        return self._editable(obj)

    def has_change_permission(self, request, obj=None):
        return self._editable(obj)

    def has_delete_permission(self, request, obj=None):
        return self._editable(obj)


@admin.register(TemplateVersion)
class TemplateVersionAdmin(PortScopedAdmin):
    port_field = "template__port"
    list_display = ("template", "number", "status", "published_at")
    list_filter = ("status", "template__code")
    readonly_fields = ("template", "number", "status", "published_at", "published_by")
    fields = ("template", "number", "status", "published_at", "published_by", "notes")
    inlines = [TemplateTaskInline]
    actions = ["publish"]

    def has_add_permission(self, request):
        return False

    @admin.action(description=_("Publish the selected draft version (new calls will use it)"), permissions=["change"])
    def publish(self, request, queryset):
        for version in queryset:
            try:
                publish_version(version, request.user)
                self.message_user(request, _("%(v)s published.") % {"v": version})
            except ValidationError as exc:
                self.message_user(request, _("%(v)s not published: %(e)s") % {"v": version, "e": "; ".join(exc.messages)},
                                  level=messages.ERROR)


class HoldPointRequirementInline(admin.TabularInline):
    model = HoldPointRequirement
    extra = 1


@admin.register(HoldPoint)
class HoldPointAdmin(PortScopedAdmin):
    list_display = ("transition", "requirements_display")
    inlines = [HoldPointRequirementInline]

    @admin.display(description=_("required tasks"))
    def requirements_display(self, obj):
        return ", ".join(str(r) for r in obj.requirements.all())


class MilestoneTypeForm(forms.ModelForm):
    countersigner_roles = RolesField(label=_("countersigners"))

    class Meta:
        model = MilestoneType
        fields = "__all__"


@admin.register(MilestoneType)
class MilestoneTypeAdmin(PortScopedAdmin):
    form = MilestoneTypeForm
    list_display = ("number", "code", "label_fr", "label_en", "emitter_role", "hold_point", "is_active")
    list_filter = ("is_active", "emitter_role")
    ordering = ("order",)


class RequestTypeForm(forms.ModelForm):
    requester_roles = RolesField(label=_("requesting roles"))
    decision_roles = RolesField(label=_("deciding authorities"))

    class Meta:
        model = RequestType
        fields = "__all__"


@admin.register(RequestType)
class RequestTypeAdmin(PortScopedAdmin):
    form = RequestTypeForm
    list_display = ("code", "label_fr", "label_en", "requesters", "deciders", "confidentiality", "is_active")
    list_filter = ("is_active", "confidentiality")

    @admin.display(description=_("requesting roles"))
    def requesters(self, obj):
        return ", ".join(obj.requester_roles)

    @admin.display(description=_("deciding authorities"))
    def deciders(self, obj):
        return ", ".join(obj.decision_roles) or "—"


class DocumentTypeForm(forms.ModelForm):
    issuer_roles = RolesField(label=_("issuing roles"))
    signer_roles = RolesField(label=_("required signatories"))
    audience_roles = RolesField(label=_("readers (N2)"))

    class Meta:
        model = DocumentType
        fields = "__all__"


@admin.register(DocumentType)
class DocumentTypeAdmin(PortScopedAdmin):
    form = DocumentTypeForm
    list_display = ("code", "label_fr", "label_en", "default_confidentiality", "readers", "generated", "is_bill_of_lading", "is_active")
    list_filter = ("is_active", "default_confidentiality", "readers_exact")
    fieldsets = (
        (None, {"fields": ("port", "code", "label_fr", "label_en", "order", "is_active")}),
        (_("Who issues, who signs, who reads"), {
            "description": _("N1: every party of the call. N2: the issuer, the readers below and — unless the readers are "
                             "limited to that list — the agency, the harbour master, the port management and the owner. "
                             "N3: the issuer and one counterpart. A laboratory's quality certificate limits its readers."),
            "fields": ("issuer_roles", "signer_roles", "default_confidentiality", "audience_roles", "readers_exact")}),
        (_("Retention and nature"), {"fields": ("retention_years", "generated", "is_bill_of_lading")}),
    )

    @admin.display(description=_("readers"))
    def readers(self, obj):
        if obj.default_confidentiality == "N1":
            return _("every party")
        base = ", ".join(obj.audience_roles or []) or "—"
        return base if obj.readers_exact else f"{base} + AGE, CAP, DIR, COM"

    def get_readonly_fields(self, request, obj=None):
        return ("is_bill_of_lading", "generated")  # the bill-of-lading lock cannot be configured away


class ReportAccessForm(forms.ModelForm):
    reader_roles = RolesField(label=_("reading roles"))

    class Meta:
        model = ReportAccess
        fields = "__all__"


@admin.register(ReportAccess)
class ReportAccessAdmin(PortScopedAdmin):
    """Who reads the live reports of the port (EXG-Q-08): the pumping log, the validated tank measurements, the
    ship/shore safety checklist, the port call board. The documents (time sheet, statement of facts,
    certificates) have their readers on their document type."""

    form = ReportAccessForm
    list_display = ("code", "readers", "note")
    list_filter = ("code",)

    @admin.display(description=_("reading roles"))
    def readers(self, obj):
        return ", ".join(obj.reader_roles or []) or "—"

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(InterruptionCause)
class InterruptionCauseAdmin(PortScopedAdmin):
    list_display = ("code", "label_fr", "label_en", "attributable_to", "requires_reason", "is_active", "order")
    list_editable = ("order",)
    list_filter = ("attributable_to", "is_active")


@admin.register(PortDefaultParty)
class PortDefaultPartyAdmin(PortScopedAdmin):
    list_display = ("organization", "role")

    def has_delete_permission(self, request, obj=None):
        return self._allowed(request)


@admin.register(Vessel)
class VesselAdmin(PortScopedAdmin):
    list_display = ("name", "imo", "flag", "vessel_type", "dwt")
    search_fields = ("name", "imo")


@admin.register(WebhookSubscription)
class WebhookSubscriptionAdmin(PortScopedAdmin):
    list_display = ("name", "url", "is_active", "created_at")
    readonly_fields = ("secret",)


class FormPolicyForm(forms.ModelForm):
    """The form and the role of a customisation rule are chosen from the lists of the platform (v1.10)."""

    class Meta:
        model = FormPolicy
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        from apps.core.roles import Role
        from apps.registry.services import forms as form_svc

        super().__init__(*args, **kwargs)
        codes = [("", _("— every form —"))] + sorted(((f.code, f"{f.title[0]} / {f.title[1]} ({f.code})") for f in form_svc.FORMS.values()), key=lambda c: c[1])
        # (a field written here is not a model field: its label is not capitalised for it)
        self.fields["form_code"] = forms.ChoiceField(label=capfirst(_("form")), choices=codes, required=False)
        self.fields["role"] = forms.ChoiceField(label=capfirst(_("issuing role")), required=False,
                                                choices=[("", _("— every issuing role —"))] + [(code, f"{code} — {label}") for code, label in Role.choices])

    def clean(self):
        from apps.registry.services import forms as form_svc

        data = super().clean()
        form = form_svc.FORMS.get(data.get("form_code") or "")
        if form is not None and data.get("role") and data["role"] not in form.roles:
            raise ValidationError(_("This role does not issue this form: the rule would never apply."))
        return data


@admin.register(FormPolicy)
class FormPolicyAdmin(PortScopedAdmin):
    form = FormPolicyForm
    list_display = ("form_code", "role", "allow_texts", "allow_rows", "allow_items", "allow_fields", "allow_amend", "allow_templates", "note")
    list_filter = ("role",)
    fieldsets = (
        (None, {"fields": ("port", "form_code", "role", "note"),
                "description": _("What the issuer of a form may do to its content, beyond typing in the places left blank. "
                                 "The most specific rule applies: form and role, then form, then role, then every form. "
                                 "Without any rule everything is allowed. Whatever the rule, the registry is never changed "
                                 "from a form, and the filed document shows what the issuer added, rewrote or corrected.")}),
        (_("Allowed"), {"fields": ("allow_texts", "allow_rows", "allow_items", "allow_fields", "allow_amend", "allow_templates")}),
    )


@admin.register(FormTemplate)
class FormTemplateAdmin(PortScopedAdmin):
    """The models the organisations keep of their forms. The port publishes one for every issuer of the form, or
    withdraws it, from the actions; a model is written from the form's page, never here."""

    list_display = ("code", "name", "organization", "is_default", "is_active", "author_label", "updated_at")
    list_filter = ("is_active", "code")
    search_fields = ("name", "code")
    readonly_fields = ("code", "values", "author_label", "created_at", "updated_at")
    fields = ("port", "organization", "code", "name", "is_default", "is_active", "author_label", "created_at", "updated_at", "values")
    actions = ["publish_for_port", "withdraw"]

    def has_add_permission(self, request):
        return False

    @admin.action(description=_("Publish for every issuer of the form in the port (copy)"), permissions=["change"])
    def publish_for_port(self, request, queryset):
        for template in queryset.filter(is_active=True):
            FormTemplate.objects.update_or_create(
                port=template.port, organization=None, code=template.code, name=template.name,
                defaults={"values": template.values, "author_label": template.author_label, "is_active": True, "is_default": False})
            self.message_user(request, _("“%(name)s” is now offered to every issuer of %(code)s.") % {"name": template.name, "code": template.code})

    @admin.action(description=_("Withdraw (no longer offered)"), permissions=["change"])
    def withdraw(self, request, queryset):
        count = queryset.update(is_active=False, is_default=False)
        self.message_user(request, _("%(n)s model(s) withdrawn.") % {"n": count}, messages.SUCCESS)
