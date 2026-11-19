"""Screens of the terminal's own checks and of the parcels of a call (v1.9)."""
from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from apps.registry.models import QUANTITY_UNITS
from apps.registry.services import journal
from apps.registry.services.context import port_actor
from apps.registry.services.errors import PermissionRefused, RuleViolation
from apps.registry.views import account_or_master, resolve, web_action

from . import services
from .models import CargoParcel, TerminalCheck


@login_required
@web_action
def checks(request):
    """The checks a terminal adds to the ship/shore checklist of the calls at its berths."""
    try:
        actor = port_actor(request.user)
    except PermissionRefused:
        raise Http404
    if not services.can_manage_checks(actor):
        raise Http404
    if request.method == "POST":
        post = request.POST
        services.save_check(actor, text_fr=post.get("text_fr", ""), text_en=post.get("text_en", ""), side=post.get("side", "BOTH"),
                            is_value=post.get("is_value") == "1", repetitive=post.get("repetitive") == "1", check_id=post.get("check") or None,
                            is_active=post.get("is_active", "1") == "1")
        messages.success(request, _("Recorded."))
        return redirect("terminal:checks")
    return render(request, "terminal/checks.html", {"checks": services.checks_of(actor.org), "sides": TerminalCheck.Side.choices, "org": actor.org})


@account_or_master
@web_action
def parcels(request, pk):
    call, actor = resolve(request, pk)
    if not services.can_read_parcels(actor):
        raise Http404
    can_edit = services.can_edit_parcels(actor, call)
    if request.method == "POST":
        post, do = request.POST, request.POST.get("do", "save")
        parcel = get_object_or_404(CargoParcel, pk=post.get("parcel"), call=call) if post.get("parcel") else None
        if do == "withdraw":
            if parcel is None:
                raise RuleViolation(_("Unknown action."))
            services.withdraw_parcel(actor, parcel)
        else:
            services.save_parcel(actor, call, product=post.get("product", ""), quantity=post.get("quantity"), unit=post.get("unit", ""),
                                 shipper=post.get("shipper", ""), consignee=post.get("consignee", ""), bl_number=post.get("bl_number", ""),
                                 bl_quantity=post.get("bl_quantity"), outturn_quantity=post.get("outturn_quantity"), stowage=post.get("stowage", ""),
                                 note=post.get("note", ""), parcel=parcel)
        messages.success(request, _("Recorded."))
        return redirect("terminal:parcels", pk=call.pk)
    journal.audit(port=call.port, call=call, user=actor.user, master=actor.master, action="view", object_kind="parcels", request=request)
    return render(request, "terminal/parcels.html", {"call": call, "data": services.parcels_of(call), "can_edit": can_edit, "units": QUANTITY_UNITS})
