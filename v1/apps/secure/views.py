"""Security space (N4): reserved to SUR and CAP; everyone else gets "not found" (S5)."""
from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core import mfa
from apps.registry.services.errors import NotVisible, RegistryError, RuleViolation, StrongAuthRequired

from . import dos
from . import services as n4
from .models import SecureItem


def _guard(request):
    if n4.n4_role(request.user, request.user.port) is None:
        raise Http404


@login_required
def index(request):
    _guard(request)
    try:
        items = n4.list_items(request.user, request.user.port, request=request)
    except NotVisible:
        raise Http404
    from apps.registry.services import security_level as levels
    from apps.registry.services.context import port_actor

    port = request.user.port
    return render(request, "secure/index.html", {
        "items": items, "role": n4.n4_role(request.user), "port": port, "level_history": levels.history(port, 8),
        "level_in_force": levels.in_force(port), "now": timezone.now(),
        "can_set_level": levels.can_set(port_actor(request.user)),
        "dos_states": {i.pk: dos.state(i) for i in items if i.kind == SecureItem.Kind.DOS},
        # the choices of the search bar: only what the list holds (v1.9)
        "kinds": [(value, label) for value, label in SecureItem.Kind.choices if any(i.kind == value for i in items)],
        "statuses": [(value, label) for value, label in SecureItem.Status.choices if any(i.status == value for i in items)]})


@login_required
def security_level(request):
    """Raise or lower the port's security level (ISPS part A §4)."""
    from apps.registry.services import security_level as levels
    from apps.registry.services.context import port_actor

    _guard(request)
    if request.method != "POST":
        return redirect("secure:index")
    try:
        actor = port_actor(request.user, strong_auth=mfa.session_is_strong(request))
        until = (request.POST.get("until") or "").strip()
        from apps.core.dates import parse_datetime

        parsed = parse_datetime(until) if until else None
        if until and parsed is None:
            raise RuleViolation(_("Invalid date and time."))
        try:
            level = int(request.POST.get("level") or 0)
        except ValueError:
            level = 0
        change = levels.set_level(actor, level, request.POST.get("reason", ""), valid_until=parsed)
        messages.success(request, _("Security level %(l)s recorded; the calls in progress are told.") % {"l": change.to_level} if change
                         else _("The port is already at that level."))
    except StrongAuthRequired:
        return redirect(f"{reverse('core:mfa_verify')}?next={reverse('secure:index')}")
    except RegistryError as exc:
        messages.error(request, exc.message)
    return redirect("secure:index")


@login_required
def item(request, reference):
    _guard(request)
    port = request.user.port
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "decide":
                n4.decide(request.user, port, reference, decision=request.POST.get("decision", ""),
                          modalities=request.POST.get("modalities", ""), strong_auth=mfa.session_is_strong(request),
                          request=request)
                messages.success(request, _("Decision recorded in the security space."))
            elif action == "confirm":
                n4.confirm(request.user, port, reference, what=request.POST.get("what", ""), request=request)
                messages.success(request, _("Confirmation recorded."))
            elif action == "dos_ack":
                dos.acknowledge(request.user, port, reference, request=request)
                messages.success(request, _("Request acknowledged."))
            elif action == "dos_amend":
                for remark in dos.amend_facility(request.user, port, reference, request.POST, request=request):
                    messages.warning(request, remark)
                messages.success(request, _("Changes recorded; the signatures given before are void."))
            elif action == "dos_sign":
                dos.sign_facility(request.user, port, reference, signatory=request.POST.get("signatory", ""),
                                  strong_auth=mfa.session_is_strong(request), request=request)
                messages.success(request, _("Signed for the port facility."))
            elif action == "dos_refuse":
                dos.refuse(request.user, port, reference, reason=request.POST.get("reason", ""), request=request)
                messages.success(request, _("Declaration refused."))
            elif action == "dos_close":
                dos.close(request.user, port, reference, request=request)
                messages.success(request, _("Declaration closed."))
            elif action == "attach" and request.FILES.get("file"):
                n4.add_attachment(request.user, port, reference, request.FILES["file"], request=request)
                messages.success(request, _("Attachment encrypted and stored."))
        except StrongAuthRequired:
            return redirect(f"{reverse('core:mfa_verify')}?next={request.path}")
        except NotVisible:
            raise Http404
        except RegistryError as exc:
            messages.error(request, exc.message)
        return redirect(request.path)
    try:
        found, _role = n4._item_for(request.user, reference, port)  # no trace yet: the reading is logged once, below
        if found.kind == SecureItem.Kind.DOS:
            content = dos.read_for_authority(request.user, port, reference, request=request)
            content.update({"form": dos.form_view(content["payload"]), "open": content["item"].status in dos.OPEN_STATES,
                            "amendable": content["item"].status in dos.AMENDABLE, "port": port})
            return render(request, "secure/dos.html", content)
        content = n4.read_item(request.user, port, reference, request=request)
    except NotVisible:
        raise Http404
    return render(request, "secure/item.html", content)


@login_required
def attachment(request, attachment_id):
    _guard(request)
    try:
        att, data = n4.read_attachment(request.user, request.user.port, attachment_id, request=request)
    except NotVisible:
        raise Http404
    response = HttpResponse(data, content_type=att.mime_type or "application/octet-stream")
    response["Content-Disposition"] = f'attachment; filename="{att.name}"'
    return response


@login_required
def access_log(request):
    _guard(request)
    try:
        entries = n4.access_log(request.user, request.user.port, request=request)
    except NotVisible:
        raise Http404
    return render(request, "secure/log.html", {"entries": entries})
