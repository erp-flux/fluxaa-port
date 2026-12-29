from django.conf import settings

from . import designs

THEME_COOKIE = "fluxaa_theme"
THEMES = ("light", "dark")  # the first is the default: the light theme is the one tuned for daylight on a jetty (ENF-5)


def theme_of(request) -> str:
    """The look chosen on this device (1.11). A preference of the device, not of the account: the phone on the quay
    and the screen of the office may differ. Anything else than a known name is the default."""
    value = getattr(request, "COOKIES", {}).get(THEME_COOKIE, "")
    return value if value in THEMES else THEMES[0]


def fluxaa(request):
    user = getattr(request, "user", None)
    context = {"PORT": getattr(request, "port", None), "SITE_URL": settings.SITE_URL, "AI_ENABLED": settings.FLUXAA_AI_ENABLED,
               "THEME": theme_of(request), "DESIGN": designs.current(),
               "DESIGN_SWITCH": getattr(getattr(request, "resolver_match", None), "view_name", "") != designs.FIELD_VIEW}
    if user is not None and not user.is_authenticated and getattr(request, "session", None) is not None \
            and request.session.get("fluxaa_master_link_id"):
        from apps.registry.services.access import master_from_session

        context["LINK"] = master_from_session(request)
    if user is not None and user.is_authenticated:
        context["USER_ROLES"] = sorted(user.role_set)
        context["UNREAD_NOTIFICATIONS"] = user.notifications.filter(read_at__isnull=True).count()
        context["IS_SECURITY"] = bool(set(user.roles or []) & {"SUR", "CAP"})
        context["IS_STATISTICS"] = bool(set(user.roles or []) & {"DIR", "APO", "CAP"}) or user.is_port_admin or user.is_superuser
        context["IS_COMPLIANCE"] = bool(set(user.roles or []) & {"CAP", "APO", "SUR", "DIR", "ADM", "AGE", "TER"})
        context["IS_WATCH"] = bool(set(user.roles or []) & {"CAP", "APO", "DIR"})
        context["IS_FINANCE"] = bool(set(user.roles or []) & {"AGE", "COM", "CAP", "APO", "DIR"})
        port = getattr(user, "port", None)
        # the assistant serves every role of a port that enabled it (v1.9): each within what it may read
        context["IS_ASSISTANT"] = bool(user.roles) and bool(
            port is not None and settings.FLUXAA_AI_ENABLED and port.ai_assistance_enabled and (port.ai_agreement_reference or "").strip())
    return context
