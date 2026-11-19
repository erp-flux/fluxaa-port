"""Two-factor authentication — mandatory for CAP, APO, SUR and for every decision (CDC ENF-3.1).

Two factors are known (v1.9): the authenticator application (TOTP, RFC 6238), which works with any application and
without network, and a one-time code sent to the person's e-mail address, which asks nothing to install and is worth
what the mailbox is worth — each port accepts it or not (``Port.second_factor``). A browser may be remembered: for a
limited time it stands for the second factor at sign-in, never for a decision. No SMS dependency.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import secrets
import time
from datetime import timedelta

import pyotp
import qrcode
import qrcode.image.svg
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from . import throttle

SESSION_KEY = "fluxaa_mfa_verified_at"
SESSION_USER_KEY = "fluxaa_mfa_verified_user"
SESSION_METHOD_KEY = "fluxaa_mfa_method"   # "totp" or "email": how the last code was given
SESSION_DEVICE_KEY = "fluxaa_mfa_device"   # the remembered device that vouched for this sign-in
SESSION_DEVICE_USER_KEY = "fluxaa_mfa_device_user"
ISSUER = "FLUXAA Port"
DEVICE_COOKIE = "fluxaa_device"
EMAIL_CODE_MINUTES = 10
EMAIL_RESEND_SECONDS = 60


def new_secret() -> str:
    return pyotp.random_base32()


def provisioning_uri(user, secret: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name=ISSUER)


def qr_svg(uri: str) -> str:
    img = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=2)
    buffer = io.BytesIO()
    img.save(buffer)
    return buffer.getvalue().decode("utf-8")


def verify(secret: str, code: str) -> bool:
    if not secret or not code:
        return False
    return pyotp.TOTP(secret).verify(code.replace(" ", "").strip(), valid_window=1)


def verify_user(user, code: str) -> bool:
    """Check a code against the person's enrolled authenticator. Failures are counted: past the limit
    (throttle.LIMITS["mfa"]) every code is refused until the window ends, the right one included."""
    if not user.mfa_enabled or not code or throttle.blocked("mfa", user.pk):
        return False
    if verify(user.get_mfa_secret(), code):
        return True
    throttle.failure("mfa", user.pk)
    return False


def attempts_exhausted(user) -> bool:
    return throttle.blocked("mfa", user.pk)


def stamp(user, method: str = "totp") -> dict:
    """Session values recording that this person has just passed the second factor."""
    return {SESSION_KEY: int(time.time()), SESSION_USER_KEY: user.pk, SESSION_METHOD_KEY: method}


def mark_session(request, method: str = "totp") -> None:
    """After a successful check: new session key (no fixation), stamp bound to the person signed in."""
    request.session.cycle_key()
    request.session.update(stamp(request.user, method))


def _code_given(request) -> bool:
    """A code was typed in this browser session, by the person signed in to it."""
    user = getattr(request, "user", None)
    session = getattr(request, "session", None)
    return bool(user is not None and user.is_authenticated and session is not None
                and session.get(SESSION_KEY) and session.get(SESSION_USER_KEY) == user.pk)


def session_verified(request) -> bool:
    """The second factor was passed for this sign-in: a code was typed in this session, or the browser is one the
    person asked to be remembered (v1.9)."""
    if _code_given(request):
        return True
    user = getattr(request, "user", None)
    session = getattr(request, "session", None)
    return bool(user is not None and user.is_authenticated and session is not None
                and session.get(SESSION_DEVICE_KEY) and session.get(SESSION_DEVICE_USER_KEY) == user.pk)


def session_is_strong(request) -> bool:
    """True when a code was typed recently enough for a decision (step-up). A remembered device is never enough."""
    return _code_given(request) and time.time() - request.session[SESSION_KEY] <= settings.FLUXAA_MFA_STEPUP_SECONDS


# ---------------------------------------------------------------------------------------------- which factors
def email_allowed(user) -> bool:
    """May this person receive their code by e-mail? The platform allows it, their port accepts it, and the account
    has an address — a technical integration account never."""
    if not settings.FLUXAA_MFA_EMAIL or not getattr(user, "email", "") or getattr(user, "is_integration", False):
        return False
    port = user.port
    return port is None or port.second_factor != "TOTP_ONLY"


def methods(user) -> list[str]:
    """The second factors this person can give now, the strongest first."""
    out = []
    if user.mfa_enabled:
        out.append("totp")
    if email_allowed(user):
        out.append("email")
    return out


# ---------------------------------------------------------------------------------------------- code by e-mail
def _hash(kind: str, user_pk, value: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), f"{kind}:{user_pk}:{value}".encode("utf-8"), hashlib.sha256).hexdigest()


def mask_email(email: str) -> str:
    """kandia.doe@example.org → kand******@exam*******: enough to recognise one's own address, not to learn it."""
    local, _sep, domain = (email or "").partition("@")
    keep_l, keep_d = min(4, max(1, len(local) // 2)), min(4, max(1, len(domain) // 2))
    return f"{local[:keep_l]}{'*' * max(3, len(local) - keep_l)}@{domain[:keep_d]}{'*' * max(3, len(domain) - keep_d)}"


def email_code_pending(user, now=None):
    from .models import EmailCode

    now = now or timezone.now()
    return EmailCode.objects.filter(user=user, used_at__isnull=True, expires_at__gt=now).order_by("-created_at").first()


def send_email_code(user, *, force: bool = False, now=None) -> str:
    """Send a fresh code to the person's address. Returns "sent", "recent" (one was sent less than a minute ago: not
    sent again unless *force*… and then still at most one a minute), "limit" (too many in the hour) or "refused"."""
    from .models import EmailCode

    if not email_allowed(user):
        return "refused"
    now = now or timezone.now()
    last = EmailCode.objects.filter(user=user).order_by("-created_at").first()
    if last is not None and last.created_at > now - timedelta(seconds=EMAIL_RESEND_SECONDS):
        return "recent"
    if not force and last is not None and last.used_at is None and last.expires_at > now:
        return "recent"  # a code still valid is waiting in the mailbox: opening the page again sends nothing
    if throttle.blocked("mfa-email-send", user.pk):
        return "limit"
    throttle.failure("mfa-email-send", user.pk)
    code = f"{secrets.randbelow(10 ** 6):06d}"
    EmailCode.objects.filter(user=user, used_at__isnull=True).update(used_at=now)  # the previous code no longer serves
    EmailCode.objects.create(user=user, code_hash=_hash("email-code", user.pk, code), created_at=now,
                             expires_at=now + timedelta(minutes=EMAIL_CODE_MINUTES))
    with translation.override(user.language or (user.port.default_language if user.port else "fr")):
        subject = _("[FLUXAA Port] Your verification code: %(code)s") % {"code": code}
        body = _("Your verification code is %(code)s.\n\nIt is valid for %(minutes)s minutes and serves once. Type it "
                 "on the page that asked for it.\n\nIf you did not try to sign in, someone knows your password: tell "
                 "your port administrator at once. Never give this code to anyone — FLUXAA Port will never ask you "
                 "for it by phone or by message.") % {"code": code, "minutes": EMAIL_CODE_MINUTES}
    send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
    return "sent"


def verify_email_code(user, code: str, now=None) -> bool:
    """Check the code typed against the one sent. Failures are counted with those of the authenticator application
    (throttle "mfa"): past the limit every code is refused until the window ends. A code serves once."""
    code = (code or "").replace(" ", "").strip()
    if not code or not email_allowed(user) or throttle.blocked("mfa", user.pk):
        return False
    pending = email_code_pending(user, now)
    if pending is not None and hmac.compare_digest(pending.code_hash, _hash("email-code", user.pk, code)):
        pending.used_at = now or timezone.now()
        pending.save(update_fields=["used_at"])
        return True
    throttle.failure("mfa", user.pk)
    return False


# ---------------------------------------------------------------------------------------------- remembered device
def remember_days() -> int:
    return max(0, int(settings.FLUXAA_MFA_REMEMBER_DAYS))


def _device_label(request) -> str:
    agent = request.META.get("HTTP_USER_AGENT", "")
    browser = next((name for mark, name in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"),
                                            ("Safari/", "Safari")) if mark in agent), "")
    system = next((name for mark, name in (("Android", "Android"), ("iPhone", "iPhone"), ("iPad", "iPad"), ("Windows", "Windows"),
                                           ("Mac OS X", "macOS"), ("Linux", "Linux")) if mark in agent), "")
    return " · ".join(x for x in (browser, system) if x)[:200]


def remember_device(request, response, user):
    """Remember this browser for the person: a random token in a cookie the scripts cannot read, its hash here."""
    from .models import TrustedDevice

    days = remember_days()
    if not days:
        return None
    token = secrets.token_urlsafe(32)
    now = timezone.now()
    device = TrustedDevice.objects.create(user=user, token_hash=_hash("device", user.pk, token), label=_device_label(request),
                                          created_at=now, expires_at=now + timedelta(days=days), last_used_at=now)
    response.set_cookie(DEVICE_COOKIE, token, max_age=days * 24 * 3600, httponly=True, samesite="Lax",
                        secure=bool(getattr(settings, "SESSION_COOKIE_SECURE", False)), path="/")
    request.session[SESSION_DEVICE_KEY] = device.pk
    request.session[SESSION_DEVICE_USER_KEY] = user.pk
    return device


def device_for(request, user):
    """The remembered device this browser presents for this person, if it is still valid."""
    from .models import TrustedDevice

    token = request.COOKIES.get(DEVICE_COOKIE, "")
    if not token or not remember_days() or not methods(user):
        return None
    device = TrustedDevice.objects.filter(user=user, token_hash=_hash("device", user.pk, token)).first()
    return device if device is not None and device.is_valid() else None


def adopt_device(request, user) -> bool:
    """At sign-in: when the browser is one the person asked to be remembered, the second factor is not asked again.
    Returns True when the device vouched for this sign-in."""
    device = device_for(request, user)
    if device is None:
        return False
    device.last_used_at = timezone.now()
    device.save(update_fields=["last_used_at"])
    request.session[SESSION_DEVICE_KEY] = device.pk
    request.session[SESSION_DEVICE_USER_KEY] = user.pk
    return True


def revoke_devices(user, *, only=None) -> int:
    """Forget the remembered devices of a person (all, or one): the next sign-in from them asks for a code."""
    from .models import TrustedDevice

    qs = TrustedDevice.objects.filter(user=user, revoked_at__isnull=True)
    if only is not None:
        qs = qs.filter(pk=only)
    return qs.update(revoked_at=timezone.now())


def request_is_strong(request) -> bool:
    """Web: the session step-up. API: the X-MFA-Code header, checked on each request; a browser session (field app)
    may use its step-up, but a bearer token never borrows one — whoever holds the cookie."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return False
    code = request.META.get("HTTP_X_MFA_CODE", "")
    if code:
        return verify_user(user, code)
    authenticator = getattr(request, "successful_authenticator", None)
    if authenticator is not None and not getattr(authenticator, "uses_browser_session", False):
        return False
    return session_is_strong(request)


def svg_data_uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")
