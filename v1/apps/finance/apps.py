from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class FinanceConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.finance"
    label = "finance"
    verbose_name = _("Port dues and port accounts")

    def ready(self):
        from . import report  # noqa: F401  (registers the report of the billing facts)
