"""Two designs of the same application, for the client to compare (December 2026).

Version 1 is the interface as it was before the new design, version 2 the new design. Both run on the same code, the
same database and the same rights: only the pages differ. `templates_v1/` holds the pages version 1 draws differently
(any other page is shared), `static/css/fluxaa-v1.css` its stylesheet. No button shows it: any address
followed by `?v=2` (or `?v=1`) opens that version, which the device then keeps in a cookie like the theme. Once the client has chosen, the other version and this module are to be removed."""
from __future__ import annotations

from contextvars import ContextVar

from django.conf import settings
from django.template.loaders import cached, filesystem

DESIGN_COOKIE = "fluxaa_design"
DESIGN_PARAM = "v"
DESIGNS = ("1", "2")
FIELD_VIEW = "registry:field_app"  # kept on the devices for offline use: one design, whatever the choice

_current: ContextVar[str | None] = ContextVar("fluxaa_design", default=None)


def default() -> str:
    return settings.FLUXAA_DEFAULT_DESIGN if settings.FLUXAA_DEFAULT_DESIGN in DESIGNS else DESIGNS[0]


def current() -> str:
    return _current.get() or default()


def asked(request) -> str:
    """The version the address asks for, or nothing."""
    value = request.GET.get(DESIGN_PARAM, "") if request.method in ("GET", "HEAD") else ""
    return value if value in DESIGNS else ""


def design_of(request) -> str:
    value = getattr(request, "COOKIES", {}).get(DESIGN_COOKIE, "")
    return value if value in DESIGNS else default()


class DesignMiddleware:
    """The design of the device holds for the whole request, pages of refusal and of error included."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        wanted = asked(request)
        token = _current.set(wanted or design_of(request))
        try:
            response = self.get_response(request)
            if wanted:  # on a redirect to the sign-in page as well: the version holds from the first page
                response.set_cookie(DESIGN_COOKIE, wanted, max_age=365 * 24 * 3600, samesite="Lax", httponly=True,
                                    secure=bool(getattr(settings, "SESSION_COOKIE_SECURE", False)))
            return response
        finally:
            _current.reset(token)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if request.resolver_match.view_name == FIELD_VIEW:
            _current.set("2")


class Version1Loader(filesystem.Loader):
    """The pages of version 1, found first — and only — when version 1 is shown."""

    def get_dirs(self):
        return [settings.BASE_DIR / "templates_v1"] if current() == "1" else []


class CachedLoader(cached.Loader):
    """The compiled pages kept in memory, apart for each design: both have a "base.html"."""

    def cache_key(self, template_name, skip=None):
        return f"{current()}:{super().cache_key(template_name, skip)}"
