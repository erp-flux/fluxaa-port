"""Sign-in of version 1.9: the second factor may be a code sent by e-mail when the port accepts it, a browser may be
remembered for sign-in — never for a decision —, and the person sees and forgets their remembered devices."""
from __future__ import annotations

import re
from datetime import timedelta

import pyotp
import pytest
from django.core import mail
from django.utils import timezone

from apps.core import mfa, throttle
from apps.core.models import EmailCode, TrustedDevice
from apps.registry.models import AuditEntry

PASSWORD = "A-long-test-passphrase-2026"


def sign_in(client, user):
    user.set_password(PASSWORD)
    user.save()
    return client.post("/compte/connexion/", {"username": user.email, "password": PASSWORD})


def code_sent(user) -> str:
    message = next(m for m in reversed(mail.outbox) if user.email in m.to)
    return re.search(r"\b(\d{6})\b", message.body).group(1)


@pytest.mark.django_db
def test_a_deciding_role_signs_in_with_a_code_sent_by_e_mail(world, client):
    cap = world.users["CAP"]
    assert cap.requires_mfa_login and not cap.mfa_enabled
    assert sign_in(client, cap).status_code == 302
    response = client.get("/escales/")
    assert response.status_code == 302 and "/compte/mfa/verifier/" in response["Location"]  # no enrolment imposed
    page = client.get(response["Location"])
    html = page.content.decode()
    assert page.status_code == 200 and "Verify your identity" in html
    assert cap.email not in html and mfa.mask_email(cap.email) in html  # the address is recognised, not disclosed
    assert len(mail.outbox) == 1 and cap.email in mail.outbox[0].to
    client.get("/compte/mfa/verifier/")  # opening the page again sends nothing while a code is waiting
    assert len(mail.outbox) == 1
    wrong = "000000" if code_sent(cap) != "000000" else "111111"
    assert client.post("/compte/mfa/verifier/", {"method": "email", "code": wrong}).status_code == 200
    assert client.get("/escales/").status_code == 302
    response = client.post("/compte/mfa/verifier/", {"method": "email", "code": code_sent(cap), "next": "/escales/"})
    assert response.status_code == 302 and response["Location"] == "/escales/"
    assert client.get("/escales/").status_code == 200
    assert mfa.session_is_strong(type("R", (), {"user": cap, "session": client.session})())  # a code was typed
    assert AuditEntry.objects.filter(user=cap, action="mfa.verified", detail="email").exists()
    # the code served once
    client.logout()
    sign_in(client, cap)
    assert client.post("/compte/mfa/verifier/", {"method": "email", "code": code_sent(cap)}).status_code == 200


@pytest.mark.django_db
def test_a_code_expires_and_a_new_one_replaces_the_old(world, client):
    cap = world.users["CAP"]
    sign_in(client, cap)
    client.get("/compte/mfa/verifier/")
    first = code_sent(cap)
    EmailCode.objects.filter(user=cap).update(created_at=timezone.now() - timedelta(minutes=3))
    client.post("/compte/mfa/verifier/", {"method": "email", "action": "resend"})
    second = code_sent(cap)
    assert len(mail.outbox) == 2
    if first != second:
        assert client.post("/compte/mfa/verifier/", {"method": "email", "code": first}).status_code == 200  # replaced
    EmailCode.objects.filter(user=cap).update(expires_at=timezone.now() - timedelta(seconds=1))
    assert client.post("/compte/mfa/verifier/", {"method": "email", "code": second}).status_code == 200  # expired
    assert not mfa.session_verified(type("R", (), {"user": cap, "session": client.session})())


@pytest.mark.django_db
def test_codes_are_not_sent_without_limit(world, client):
    cap = world.users["CAP"]
    sign_in(client, cap)
    client.get("/compte/mfa/verifier/")
    response = client.post("/compte/mfa/verifier/", {"method": "email", "action": "resend"})
    assert len(mail.outbox) == 1 and "less than a minute ago" in response.content.decode()
    for _ in range(throttle.LIMITS["mfa-email-send"][0]):
        EmailCode.objects.filter(user=cap).update(created_at=timezone.now() - timedelta(minutes=2))
        client.post("/compte/mfa/verifier/", {"method": "email", "action": "resend"})
    assert len(mail.outbox) == throttle.LIMITS["mfa-email-send"][0]
    EmailCode.objects.filter(user=cap).update(created_at=timezone.now() - timedelta(minutes=2))
    assert client.post("/compte/mfa/verifier/", {"method": "email", "action": "resend"}).status_code == 429


@pytest.mark.django_db
def test_a_port_may_require_the_authenticator_application(world, client):
    world.port.second_factor = "TOTP_ONLY"
    world.port.save()
    cap = world.users["CAP"]
    sign_in(client, cap)
    response = client.get("/escales/")
    assert response.status_code == 302 and "/compte/mfa/activer/" in response["Location"]
    assert client.get("/compte/mfa/verifier/").status_code == 302 and not mail.outbox
    assert mfa.send_email_code(cap) == "refused" and not mfa.verify_email_code(cap, "123456")
    # with the application enrolled, the e-mail method is not offered
    secret = mfa.new_secret()
    cap.set_mfa_secret(secret)
    cap.mfa_enabled = True
    cap.save()
    html = client.get("/compte/mfa/verifier/?method=email").content.decode()
    assert "authenticator application" in html and "by e-mail instead" not in html and not mail.outbox
    assert client.post("/compte/mfa/verifier/", {"method": "email", "code": pyotp.TOTP(secret).now()}).status_code == 302


@pytest.mark.django_db
def test_the_person_chooses_between_the_application_and_the_e_mail(world, client):
    cap = world.users["CAP"]
    secret = mfa.new_secret()
    cap.set_mfa_secret(secret)
    cap.mfa_enabled = True
    cap.save()
    sign_in(client, cap)
    html = client.get("/compte/mfa/verifier/").content.decode()
    assert "Open your authenticator application" in html and "Receive a code by e-mail instead" in html and not mail.outbox
    html = client.get("/compte/mfa/verifier/?method=email").content.decode()
    assert "Use your authenticator application instead" in html and len(mail.outbox) == 1
    # a code of one method is not accepted for the other
    assert client.post("/compte/mfa/verifier/", {"method": "totp", "code": code_sent(cap)}).status_code == 200
    assert client.post("/compte/mfa/verifier/", {"method": "totp", "code": pyotp.TOTP(secret).now()}).status_code == 302
    assert AuditEntry.objects.filter(user=cap, action="mfa.verified", detail="totp").exists()


@pytest.mark.django_db(databases=["default", "secure"])
def test_a_remembered_device_spares_the_code_at_sign_in_never_for_a_decision(world, client):
    cap = world.users["CAP"]
    sign_in(client, cap)
    client.get("/compte/mfa/verifier/")
    response = client.post("/compte/mfa/verifier/", {"method": "email", "code": code_sent(cap), "remember": "on"})
    assert response.status_code == 302 and mfa.DEVICE_COOKIE in response.cookies
    cookie = response.cookies[mfa.DEVICE_COOKIE]
    assert cookie["httponly"] and int(cookie["max-age"]) == 30 * 24 * 3600
    device = TrustedDevice.objects.get(user=cap)
    assert cookie.value not in device.token_hash and len(device.token_hash) == 64  # only a hash is kept
    client.post("/compte/deconnexion/")
    mail.outbox.clear()
    # the same browser, later: the password, no code — and no code sent
    assert sign_in(client, cap).status_code == 302
    assert client.get("/escales/").status_code == 200 and not mail.outbox
    assert AuditEntry.objects.filter(user=cap, action="login", detail="remembered device").exists()
    # … but not strong enough for a decision: the security space asks for a code
    request = type("R", (), {"user": cap, "session": client.session})()
    assert mfa.session_verified(request) and not mfa.session_is_strong(request)
    assert client.get("/surete/").status_code == 200  # reading is a sign-in matter
    response = client.post("/surete/niveau/", {"level": "2", "reason": "Threat reported against the oil jetties"})
    assert response.status_code == 302 and "/compte/mfa/verifier/" in response["Location"]
    world.port.refresh_from_db()
    assert world.port.security_level == 1  # nothing was decided
    # the device is not another person's
    client.post("/compte/deconnexion/")
    apo = world.users["APO"]
    sign_in(client, apo)
    response = client.get("/escales/")
    assert response.status_code == 302 and "/compte/mfa/verifier/" in response["Location"]


@pytest.mark.django_db
def test_the_person_sees_and_forgets_their_remembered_devices(world, client):
    cap = world.users["CAP"]
    sign_in(client, cap)
    client.get("/compte/mfa/verifier/")
    client.post("/compte/mfa/verifier/", {"method": "email", "code": code_sent(cap), "remember": "on"},
                HTTP_USER_AGENT="Mozilla/5.0 (Windows NT 10.0) Chrome/130.0")
    device = TrustedDevice.objects.get(user=cap)
    assert device.label == "Chrome · Windows"
    html = client.get("/compte/").content.decode()
    assert "Chrome · Windows" in html and "Forget" in html
    client.post("/compte/", {"action": "device_forget", "device": device.pk})
    device.refresh_from_db()
    assert device.revoked_at is not None
    assert "No device is remembered" in client.get("/compte/").content.decode()
    assert AuditEntry.objects.filter(user=cap, action="mfa.device_forgotten").exists()
    # forgotten: the next sign-in from that browser asks for a code again
    client.post("/compte/deconnexion/")
    sign_in(client, cap)
    assert client.get("/escales/").status_code == 302
    # an expired device no longer vouches either
    client.get("/compte/mfa/verifier/")
    EmailCode.objects.filter(user=cap).update(created_at=timezone.now() - timedelta(minutes=2), used_at=timezone.now())
    client.get("/compte/mfa/verifier/")
    client.post("/compte/mfa/verifier/", {"method": "email", "code": code_sent(cap), "remember": "on"})
    TrustedDevice.objects.filter(user=cap, revoked_at__isnull=True).update(expires_at=timezone.now() - timedelta(minutes=1))
    client.post("/compte/deconnexion/")
    sign_in(client, cap)
    assert client.get("/escales/").status_code == 302


@pytest.mark.django_db
def test_a_new_second_factor_forgets_the_remembered_devices(world, client):
    cap = world.users["CAP"]
    sign_in(client, cap)
    client.get("/compte/mfa/verifier/")
    client.post("/compte/mfa/verifier/", {"method": "email", "code": code_sent(cap), "remember": "on"})
    assert TrustedDevice.objects.filter(user=cap, revoked_at__isnull=True).count() == 1
    client.get("/compte/mfa/activer/")
    secret = client.session["mfa_pending_secret"]
    assert client.post("/compte/mfa/activer/", {"code": pyotp.TOTP(secret).now()}).status_code == 302
    assert TrustedDevice.objects.filter(user=cap, revoked_at__isnull=True).count() == 0


@pytest.mark.django_db
def test_the_entry_pages_are_served_in_both_languages(world, client):
    client.post("/compte/langue/", {"language": "en", "next": "/compte/connexion/"})
    page = client.get("/compte/connexion/")
    html = page.content.decode()
    assert page.status_code == 200 and "Enter with an access code" in html and "Verify an authorization" in html
    # 1.12: the decoration is a photograph carried by the stylesheet, one per door; nothing of it is read out loud.
    assert 'class="entry-chart"' in html and 'data-scene="vraquier"' in html
    assert 'aria-hidden="true"' in html
    client.post("/compte/langue/", {"language": "fr", "next": "/compte/connexion/"})
    html = client.get("/compte/connexion/").content.decode()
    assert "Connexion" in html and "Entrer avec un code d'accès" in html
    assert client.get("/bord/").status_code == 200


def test_the_address_is_masked_enough_to_be_recognised_only():
    assert mfa.mask_email("kandia.doe@example.org") == "kand******@exam*******"
    assert mfa.mask_email("ab@x.io") == "a***@x****" or mfa.mask_email("ab@x.io").startswith("a")
    assert "@" in mfa.mask_email("a@b") and mfa.mask_email("") == "***@***"
