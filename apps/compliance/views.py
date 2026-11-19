"""Screens of the compliance of the vessels (v1.9)."""
from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.dates import parse_date
from apps.registry.models import ACTIVE_STATUSES, Vessel
from apps.registry.services import journal, rights
from apps.registry.services.context import port_actor
from apps.registry.services.errors import PermissionRefused, RuleViolation
from apps.registry.views import resolve, web_action

from . import services
from .models import Inspection, Screening, VesselCertificate, WatchList, WatchListEntry

HUB_ROLES = ("CAP", "APO", "SUR", "DIR", "ADM", "AGE", "TER")


def _actor(request):
    try:
        actor = port_actor(request.user)
    except PermissionRefused:
        raise Http404
    if not actor.has(*HUB_ROLES):
        raise Http404
    return actor


@login_required
@web_action
def hub(request):
    """Where the vessels under way stand: certificates, screenings to review, detentions, last inspections."""
    actor = _actor(request)
    port = actor.port
    mine = rights.call_queryset_for_user(request.user)
    calls = list(mine.filter(status__in=ACTIVE_STATUSES).exclude(status="DRAFT").select_related("vessel", "agency").order_by("eta")[:120])
    certificates = [{"call": c, **f} for c in calls for f in services.call_certificate_findings(c)]
    screenings = []
    for call in calls:
        state = services.screening_state(call, actor)
        if state and state["hits"]:
            screenings.append({"call": call, **state})
    inspections = Inspection.objects.filter(call__in=[c.pk for c in calls]).select_related("call", "call__vessel")[:40]
    journal.audit(port=port, user=request.user, action="view", object_kind="compliance", request=request)
    return render(request, "compliance/hub.html", {
        "certificates": certificates, "screenings": screenings, "inspections": inspections, "lists": services.visible_lists(actor),
        "detained": [i for i in inspections if i.detention_in_force], "can_review": services.can_review(actor)})


@login_required
@web_action
def lists(request):
    actor = _actor(request)
    if request.method == "POST":
        own = request.POST.get("own") == "1"
        watch_list = services.create_list(actor, name=request.POST.get("name", ""), kind=request.POST.get("kind", ""), source=request.POST.get("source", ""), own=own)
        messages.success(request, _("List created."))
        return redirect("compliance:list_detail", pk=watch_list.pk)
    rows = [{"list": w, "count": w.entries.filter(delisted_at__isnull=True).count(), "mine": services.can_manage_list(actor, w)}
            for w in services.visible_lists(actor)]
    return render(request, "compliance/lists.html", {"rows": rows, "port_manager": actor.has(*services.PORT_LIST_ROLES), "terminal": actor.has("TER"),
                                                     "kinds": WatchList.Kind.choices})


@login_required
@web_action
def list_detail(request, pk):
    actor = _actor(request)
    watch_list = get_object_or_404(WatchList, pk=pk, port=actor.port)
    if not services.can_read_list(actor, watch_list):
        raise Http404
    manage = services.can_manage_list(actor, watch_list)
    if request.method == "POST":
        do = request.POST.get("do", "")
        if do == "add":
            n = services.add_entries(actor, watch_list, [request.POST.dict()])
            if not n:
                raise RuleViolation(_("Give the IMO number, the name of the vessel or the company — or the entry is already on the list."))
        elif do == "import":
            n = services.add_entries(actor, watch_list, services.parse_import(request.POST.get("lines", "")))
            messages.info(request, _("%(n)s entry(ies) added.") % {"n": n})
        elif do == "delist":
            services.delist(actor, get_object_or_404(WatchListEntry, pk=request.POST.get("entry"), watch_list=watch_list))
        elif do == "active":
            if not manage:
                raise PermissionRefused(_("This list is kept by its owner."))
            watch_list.is_active = request.POST.get("is_active") == "1"
            watch_list.save(update_fields=["is_active"])
        else:
            raise RuleViolation(_("Unknown action."))
        messages.success(request, _("Recorded."))
        return redirect("compliance:list_detail", pk=watch_list.pk)
    entries = watch_list.entries.all()
    q, state = " ".join(request.GET.get("q", "").split()), request.GET.get("state", "listed")
    if q:
        entries = entries.filter(vessel_name__icontains=q) | entries.filter(imo__icontains=q) | entries.filter(company__icontains=q) | entries.filter(reference__icontains=q)
    if state == "listed":
        entries = entries.filter(delisted_at__isnull=True)
    elif state == "delisted":
        entries = entries.filter(delisted_at__isnull=False)
    journal.audit(port=actor.port, user=request.user, action="view", object_kind="watch_list", detail=str(watch_list.pk), request=request)
    return render(request, "compliance/list_detail.html", {"list": watch_list, "entries": entries.distinct()[:500], "manage": manage, "q": q, "state": state,
                                                           "total": watch_list.entries.filter(delisted_at__isnull=True).count()})


@require_POST
@login_required
@web_action
def certificate(request, pk):
    """Enter or renew a certificate of a vessel, from her page."""
    actor = port_actor(request.user)
    vessel = get_object_or_404(Vessel, pk=pk, port=actor.port)
    post = request.POST
    if post.get("do") == "supersede":
        if not services.can_record_certificate(actor, vessel):
            raise PermissionRefused(_("The certificates of a vessel are entered by her agency or the harbour master's office."))
        VesselCertificate.objects.filter(pk=post.get("certificate"), vessel=vessel, superseded_at__isnull=True).update(superseded_at=timezone.now())
    else:
        services.record_certificate(actor, vessel, kind=post.get("kind", ""), name=post.get("name", ""), number=post.get("number", ""),
                                    issued_by=post.get("issued_by", ""), issued_on=parse_date(post.get("issued_on") or ""),
                                    expires_on=parse_date(post.get("expires_on") or ""))
    messages.success(request, _("Recorded."))
    return redirect("registry:vessel_detail", pk=vessel.pk)


@require_POST
@login_required
@web_action
def call_action(request, pk):
    """Compliance acts on one call, from its page: an inspection, the lifting of a detention, a screening and its review."""
    call, actor = resolve(request, pk)
    post, do = request.POST, request.POST.get("do", "")
    if do == "inspect":
        services.record_inspection(actor, call, kind=post.get("kind", ""), authority=post.get("authority", ""), inspector=post.get("inspector", ""),
                                   outcome=post.get("outcome", "PENDING"), deficiencies=post.get("deficiencies") or 0, findings=post.get("findings", ""),
                                   actions=post.get("actions", ""))
    elif do == "lift":
        services.lift_detention(actor, get_object_or_404(Inspection, pk=post.get("inspection"), call=call), post.get("note", ""))
    elif do == "screen":
        if not services.can_review(actor) and not rights.is_principal_agent(actor, call):
            raise PermissionRefused(_("A screening is run by the harbour master's office, the security officer or the agency of the call."))
        if services.screen_call(call, trigger="manual") is None:
            messages.info(request, _("The port keeps no screening list yet."))
    elif do == "review":
        services.review_screening(actor, get_object_or_404(Screening, pk=post.get("screening"), call=call), outcome=post.get("outcome", ""), note=post.get("note", ""))
    else:
        raise RuleViolation(_("Unknown action."))
    messages.success(request, _("Recorded."))
    return redirect(f"/escales/{call.pk}/")
