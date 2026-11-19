from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PlanningConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.planning"
    label = "planning"
    verbose_name = _("Planning of the port")

    def ready(self):
        from . import report  # noqa: F401  (registers the report of the movements of the day)
