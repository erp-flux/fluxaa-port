"""Screens of the planning of the port (v1.9)."""
from __future__ import annotations

from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.dates import parse_date, parse_datetime
from apps.core.models import Berth
from apps.registry.models import ACTIVE_STATUSES, CallStatus, PortCall
from apps.registry.services import journal, rights
from apps.registry.services.context import port_actor
from apps.registry.services.errors import PermissionRefused, RuleViolation
from apps.registry.views import account_or_master, resolve, web_action

from . import services
from .models import (
    AnchoragePosition,
    ArrivalRequest,
    BerthClosure,
    MarineResource,
    Movement,
    WatchLogEntry,
    WeatherObservation,
)


def _actor(request, *, right=services.can_read_plan):
    try:
        actor = port_actor(request.user)
    except PermissionRefused:
        raise Http404
    if not right(actor):
        raise Http404
    return actor


def _moment(value: str, label: str):
    """A date and time typed in the port's time zone."""
    if not value:
        return None
    parsed = parse_datetime(value)
    if parsed is None:
        raise RuleViolation(_("%(field)s: give a date and a time.") % {"field": label})
    return timezone.make_aware(parsed, timezone.get_current_timezone()) if timezone.is_naive(parsed) else parsed


def _day(request):
    day = parse_date(request.GET.get("day") or "") or timezone.localdate()
    start = timezone.make_aware(datetime.combine(day, datetime.min.time()), timezone.get_current_timezone())
    return day, start


# ================================================================================================ berth plan
@login_required
@web_action
def plan(request):
    actor = _actor(request)
    port = actor.port
    office = actor.has(*services.OFFICE)
    if request.method == "POST":
        post, do = request.POST, request.POST.get("do", "")
        if do == "close":
            services.close_berth(actor, berth_id=post.get("berth"), starts_at=_moment(post.get("starts_at", ""), _("From")),
                                 ends_at=_moment(post.get("ends_at", ""), _("To")), kind=post.get("kind", ""), reason=post.get("reason", ""))
        elif do == "reopen":
            services.reopen_berth(actor, get_object_or_404(BerthClosure, pk=post.get("closure"), port=port), post.get("reason", ""))
        else:
            raise RuleViolation(_("Unknown action."))
        messages.success(request, _("Recorded."))
        return redirect("planning:plan")
    days = int(request.GET.get("days")) if request.GET.get("days") in ("3", "7", "14") else 7
    day, start = _day(request)
    end = start + timedelta(days=days)
    rows = services.berth_plan(port, start, end, request.user)
    now = timezone.now()
    arriving = []
    for call in PortCall.objects.filter(port=port, status__in=ACTIVE_STATUSES, ata__isnull=True).exclude(status=CallStatus.DRAFT) \
            .select_related("vessel", "agency", "berth", "requested_berth").order_by("eta")[:40]:
        arriving.append({"call": call, "ais": services.ais_eta(call, now), "request": services.current_arrival_request(call)})
    anchored = [{"position": p, "state": services.anchorage_state(p, now)} for p in
                AnchoragePosition.objects.filter(call__port=port, released_at__isnull=True, call__status__in=ACTIVE_STATUSES)
                .select_related("call", "call__vessel", "berth")]
    mine = set(rights.call_queryset_for_user(request.user).values_list("pk", flat=True))
    journal.audit(port=port, user=request.user, action="view", object_kind="berth_plan", request=request)
    ticks = [{"left": round(i / days * 100, 2), "label": (start + timedelta(days=i))} for i in range(days)]
    return render(request, "planning/plan.html", {
        "rows": rows, "clashes": [(r["berth"], c) for r in rows for c in r["clashes"]],
        "asks": [(r["berth"], c) for r in rows for c in r["asks"]], "start": start, "end": end, "days": days, "day": day,
        "ticks": ticks, "now_left": round((now - start).total_seconds() / (end - start).total_seconds() * 100, 2) if start <= now < end else None,
        "arriving": arriving, "anchored": anchored, "mine": mine, "office": office,
        "closures": BerthClosure.objects.filter(port=port, cancelled_at__isnull=True, ends_at__gt=now).select_related("berth"),
        "berths": Berth.objects.filter(port=port, is_active=True).order_by("kind", "code"), "kinds": BerthClosure.Kind.choices,
        "previous": (day - timedelta(days=days)).isoformat(), "next": (day + timedelta(days=days)).isoformat(),
        "pilot_station": port.pilot_station_lat is not None})


@require_POST
@account_or_master
@web_action
def call_action(request, pk):
    """What the harbour master's office does for one call from its page: the requested time of arrival, the anchorage
    position — and the acknowledgement by the agency or the master."""
    call, actor = resolve(request, pk)
    post, do = request.POST, request.POST.get("do", "")
    if do == "rta":
        services.request_arrival(actor, call, _moment(post.get("rta", ""), _("Requested time of arrival")), post.get("reason", ""))
    elif do in ("rta_ack", "rta_cancel"):
        req = get_object_or_404(ArrivalRequest, pk=post.get("request"), call=call)
        if do == "rta_ack":
            services.acknowledge_arrival(actor, req)
        else:
            services.cancel_arrival(actor, req)
    elif do == "anchor":
        services.assign_anchorage(actor, call, latitude=post.get("latitude"), longitude=post.get("longitude"), radius_m=post.get("radius_m") or 300,
                                  berth_id=post.get("berth") or None)
    elif do == "anchor_release":
        services.release_anchorage(actor, get_object_or_404(AnchoragePosition, pk=post.get("position"), call=call))
    elif do == "emergency":
        services.order_emergency(actor, call, kind=post.get("kind", ""), reason=post.get("reason", ""), place_from=post.get("place_from", ""),
                                 place_to=post.get("place_to", ""), ordered_at=_moment(post.get("ordered_at", ""), _("Time the order was given")))
        messages.warning(request, _("Emergency movement ordered: every party of the call is told. Write its account once the emergency is over."))
        return redirect(post.get("next") if (post.get("next") or "").startswith("/") else f"/escales/{call.pk}/")
    elif do == "emergency_regularise":
        services.regularise_emergency(actor, get_object_or_404(Movement, pk=post.get("movement"), call=call, emergency=True), post.get("account", ""))
    else:
        raise RuleViolation(_("Unknown action."))
    messages.success(request, _("Recorded."))
    return redirect(post.get("next") if (post.get("next") or "").startswith("/") else f"/escales/{call.pk}/")


# ================================================================================================ movements
@login_required
@web_action
def movements(request):
    actor = _actor(request)
    port = actor.port
    marine = actor.has(*services.MARINE)
    day, start = _day(request)
    here = f"/port/mouvements/?day={day.isoformat()}"
    if request.method == "POST":
        post, do = request.POST, request.POST.get("do", "")
        if do == "plan":
            call = PortCall.objects.filter(port=port, reference__iexact=post.get("call", "").strip()).first()
            if call is None:
                raise RuleViolation(_("Unknown call reference."))
            services.plan_movement(actor, call, kind=post.get("kind", ""), planned_at=_moment(post.get("planned_at", ""), _("Time")),
                                   place_from=post.get("place_from", ""), place_to=post.get("place_to", ""), note=post.get("note", ""))
        elif do == "propose":
            n = services.propose_movements(actor, start, start + timedelta(days=1))
            messages.info(request, _("%(n)s movement(s) proposed from the estimates of the calls.") % {"n": n})
            return redirect(here)
        elif do in ("assign", "confirm", "done", "cancel"):
            movement = get_object_or_404(Movement, pk=post.get("movement"), port=port)
            if do in ("assign", "confirm"):
                warnings = services.update_movement(actor, movement, planned_at=_moment(post.get("planned_at", ""), _("Time")),
                                                    resource_ids=post.getlist("resources"), note=post.get("note"), confirm=do == "confirm")
                for warning in warnings:
                    messages.warning(request, warning)
            else:
                services.finish_movement(actor, movement, cancel=do == "cancel", reason=post.get("reason", ""))
        elif do == "resource":
            services.save_resource(actor, kind=post.get("kind", ""), name=post.get("name", ""), detail=post.get("detail", ""),
                                   resource_id=post.get("resource") or None, is_active=post.get("is_active", "1") == "1",
                                   unavailable_from=_moment(post.get("unavailable_from", ""), _("Out of service from")),
                                   unavailable_until=_moment(post.get("unavailable_until", ""), _("until")),
                                   unavailable_reason=post.get("unavailable_reason", ""))
        else:
            raise RuleViolation(_("Unknown action."))
        messages.success(request, _("Recorded."))
        return redirect(here)
    rows = services.movements_of(port, start, start + timedelta(days=1))
    journal.audit(port=port, user=request.user, action="view", object_kind="movements", detail=day.isoformat(), request=request)
    return render(request, "planning/movements.html", {
        "rows": rows, "day": day, "previous": (day - timedelta(days=1)).isoformat(), "next": (day + timedelta(days=1)).isoformat(),
        "marine": marine, "kinds": Movement.Kind.choices, "resource_kinds": MarineResource.Kind.choices,
        "resources": MarineResource.objects.filter(port=port).order_by("-is_active", "kind", "name"),
        "active_resources": MarineResource.objects.filter(port=port, is_active=True),
        "calls": PortCall.objects.filter(port=port, status__in=ACTIVE_STATUSES).exclude(status=CallStatus.DRAFT).select_related("vessel").order_by("eta")[:80] if marine else [],
        "default_time": start.replace(hour=timezone.localtime().hour).strftime("%Y-%m-%dT%H:00")})


# ================================================================================================ watch log
@login_required
@web_action
def watch(request):
    actor = _actor(request, right=services.can_read_log)
    port = actor.port
    office = actor.has(*services.OFFICE)
    if request.method == "POST":
        services.log(actor, category=request.POST.get("category", ""), text=request.POST.get("text", ""), call_reference=request.POST.get("call", ""))
        messages.success(request, _("Recorded."))
        return redirect("planning:watch")
    entries = WatchLogEntry.objects.filter(port=port).select_related("call")
    f = {k: request.GET.get(k, "").strip() for k in ("q", "category", "date_from", "date_to")}
    if f["q"]:
        entries = entries.filter(text__icontains=f["q"]) | entries.filter(author_label__icontains=f["q"]) | entries.filter(call__reference__icontains=f["q"])
    if f["category"] in WatchLogEntry.Category.values:
        entries = entries.filter(category=f["category"])
    if parse_date(f["date_from"]):
        entries = entries.filter(at__date__gte=parse_date(f["date_from"]))
    if parse_date(f["date_to"]):
        entries = entries.filter(at__date__lte=parse_date(f["date_to"]))
    journal.audit(port=port, user=request.user, action="view", object_kind="watch_log", request=request)
    return render(request, "planning/watch.html", {"entries": entries.distinct()[:300], "f": f, "office": office,
                                                   "categories": WatchLogEntry.Category.choices,
                                                   "situation": services.situation(port, request.user) if office else None})


# ================================================================================================ weather
@login_required
@web_action
def weather(request):
    actor = _actor(request)
    port = actor.port
    can_enter = actor.has(*services.WEATHER_ROLES)
    if request.method == "POST":
        if not can_enter:
            raise PermissionRefused(_("A reading is entered by the harbour master's office, a terminal or the marine services."))
        berth = Berth.objects.filter(port=port, pk=request.POST.get("berth")).first() if request.POST.get("berth") else None
        _obs, alerts = services.record_weather(port, values=request.POST, berth=berth, label=actor.label, note=request.POST.get("note", ""),
                                               observed_at=_moment(request.POST.get("observed_at", ""), _("Observed at")))
        if alerts:
            messages.warning(request, _("%(n)s call(s) alongside were told that a limit of their berth is exceeded.") % {"n": len(alerts)})
        messages.success(request, _("Recorded."))
        return redirect("planning:weather")
    journal.audit(port=port, user=request.user, action="view", object_kind="weather", request=request)
    return render(request, "planning/weather.html", {
        "rows": services.weather_board(port), "can_enter": can_enter, "berths": Berth.objects.filter(port=port, is_active=True).order_by("kind", "code"),
        "history": WeatherObservation.objects.filter(port=port).select_related("berth")[:60]})
