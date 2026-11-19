from django.contrib import admin

from apps.core.admin import PortScopedAdmin

from .models import TariffItem


@admin.register(TariffItem)
class TariffItemAdmin(PortScopedAdmin):
    """The port's tariff, kept by the port administrator. A line is taken out of force, never deleted."""

    list_display = ("code", "section", "label_fr", "basis", "rate", "minimum", "is_active", "port")
    list_filter = ("section", "basis", "is_active")
    search_fields = ("code", "label_fr", "label_en")
    ordering = ("port", "order", "code")
