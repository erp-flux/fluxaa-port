"""Web interface of the registry. Every action goes through the services layer, which enforces rights,
hold points and invariants; the views only collect input and present results."""
from __future__ import annotations

import functools
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.defaultfilters import floatformat
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import get_language, gettext_lazy, gettext_noop
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core import mfa, throttle
from apps.core.dates import parse_date, parse_datetime
from apps.core.models import Berth, Organization, Port, pick
from apps.core.parties import kinds_for_role, parties_for_operation
from apps.core.roles import ALL_ROLES, ANY_PARTY, role_label

from . import checklists
from .models import (
    ACTIVE_STATUSES,
    QUANTITY_UNITS,
    UNITS_BY_CARGO,
    AlertLevel,
    CallParty,
    CallStatus,
    CallTemplate,
    CargoKind,
    CountersignState,
    Document,
    DocumentStatus,
    DocumentType,
    DraughtCondition,
    InterruptionCause,
    Measurement,
    MeasurementParty,
    Milestone,
    MilestoneType,
    PortCall,
    PumpingLogSheet,
    RequestStatus,
    RequestType,
    ServiceRequest,
    StsRole,
    TankReading,
    Task,
    TaskStatus,
    TemplateKind,
    Thread,
    Vessel,
    VesselKind,
)
from .services import board as board_svc
from .services import calls as call_svc
from .services import checklist as checklist_svc
from .services import correspondence, disputes, exports, holdpoints, journal, preparation, reports, rights, stats
from .services import documents as doc_svc
from .services import draughts as draught_svc
from .services import forms as form_svc
from .services import intake as intake_svc
from .services import measurements as meas_svc
from .services import milestones as ms_svc
from .services import requests as req_svc
from .services import stages as stage_svc
from .services import tasks as task_svc
from .services import vessels as vessel_svc
from .services.access import MASTER_SESSION_KEY, call_and_actor, master_from_session
from .services.context import port_actor
from .services.errors import (
    HoldPointRefused,
    NotVisible,
    PermissionRefused,
    RegistryError,
    RuleViolation,
    StrongAuthRequired,
)
from .services.forms import cargo as cargo_forms

TABS = [
    ("apercu", gettext_noop("Overview")), ("taches", gettext_noop("Tasks")), ("jalons", gettext_noop("Milestones")), ("demandes", gettext_noop("Requests")),
    ("documents", gettext_noop("Documents")), ("mesures", gettext_noop("Measurements")), ("contestations", gettext_noop("Disputes")),
    ("echanges", gettext_noop("Correspondence")), ("journal", gettext_noop("Journal")), ("parties", gettext_noop("Parties")),
]


# ============================================================================ helpers
def parse_local(value):
    """Parse a datetime-local value in the active (port) time zone."""
    if not value:
        return None
    parsed = parse_datetime(value)
    if parsed is None:
        raise ValidationError(_("Invalid date and time."))
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


def refusal_context(exc: HoldPointRefused) -> dict:
    lang = "en" if (get_language() or "fr").startswith("en") else "fr"
    head = exc.message.split("\n")[0] if exc.message else ""
    from .models import Nature

    return {
        "head": head,
        "missing": [{"task": m["task"], "title": m["title_en"] if lang == "en" else m["title_fr"],
                     "roles": ", ".join(role_label(r) for r in [m["role"], *m.get("co_roles", [])]),
                     "action": str(Nature(m["nature"]).label)} for m in exc.missing],
        "reasons": exc.reasons,
    }


def pop_refusal(request):
    return request.session.pop("fluxaa_refusal", None)


def enrich_refusal(refusal: dict | None, call, actor) -> dict | None:
    """The refusal box names, for each missing task, the organisations that answer for it and whether they can
    act, and offers the actor its own way out: provide the document, confirm, remind the party, hand the master his
    access (FLX-CDC-002 v1.4, EXG-Q-09)."""
    if not refusal:
        return refusal
    tasks = {t.code: t for t in call.tasks.filter(status=TaskStatus.PENDING)}
    for item in refusal.get("missing", []):
        task = tasks.get(item["task"])
        if task is None:
            continue
        item["id"] = task.pk
        item["responsible"] = preparation.responsible(call, task)
        item["hint"] = preparation.hint(task)
        item["can_act"] = (task.role in actor.roles or bool(set(task.co_roles) & set(actor.roles)) or task.role == "ANY") \
            and not actor.has("COM")
        item["can_remind"] = actor.has("AGE", "CAP")
        item["needs_master_link"] = task.role == "NAV" and preparation.master_link(call) is None
    refusal["can_manage_parties"] = actor.has("AGE", "CAP")
    return refusal


def call_url(call, tab=None) -> str:
    url = reverse("registry:call_detail", args=[call.pk])
    return f"{url}?tab={tab}" if tab else url


def back_url(request) -> str:
    """Where to return after an action: a relative "?tab=…" is resolved against the call page."""
    back = request.POST.get("back") or ""
    if back.startswith(("?", "#")) and "/action/" in request.path:
        return request.path.split("/action/", 1)[0] + "/" + back
    if back.startswith("/") and not back.startswith("//"):
        return back
    return request.META.get("HTTP_REFERER", "/")


def web_action(view):
    """Translate business refusals into user messages; hold point refusals get the dedicated box."""

    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except NotVisible:
            raise Http404
        except StrongAuthRequired:
            messages.warning(request, _("Confirm your identity with your second factor to take this decision."))
            from urllib.parse import quote

            return redirect(f"{reverse('core:mfa_verify')}?next={quote(back_url(request))}")
        except HoldPointRefused as exc:
            request.session["fluxaa_refusal"] = refusal_context(exc)
        except RegistryError as exc:
            messages.error(request, exc.message)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        return redirect(back_url(request))

    return wrapper


def resolve(request, pk):
    try:
        return call_and_actor(request, pk)
    except NotVisible:
        raise Http404


def account_or_master(view):
    """The master has no account: the account-less session opened by /bord/ is accepted."""

    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            link = master_from_session(request)
            if link is None:
                return redirect(f"{settings.LOGIN_URL and reverse(settings.LOGIN_URL)}?next={request.get_full_path()}")
            if not link.master_name:  # a party's link issued by the platform: the holder names themselves first
                return redirect("registry:link_name")
        return view(request, *args, **kwargs)

    return wrapper


# ============================================================================ strip (passage plan of a call)
def build_strip(call) -> dict | None:
    now = timezone.now()
    start = call.ata or call.eta
    end = call.atd or call.etd or (call.t1 + timedelta(hours=6) if call.t1 else None) or (start + timedelta(hours=48))
    if end <= start:
        end = start + timedelta(hours=24)
    span = (end - start).total_seconds()

    def pct(moment):
        return max(0.0, min(100.0, (moment - start).total_seconds() / span * 100))

    def seg(kind, a, b, label):
        if a is None:
            return None
        b = b or min(now, end)
        if b <= a:
            return None
        return {"kind": kind, "left": round(pct(a), 2), "width": round(pct(b) - pct(a), 2), "label": label}

    segs = []
    if call.ata:
        segs.append(seg("wait", call.ata, call.atb or (now if not call.atd else call.atd), _("Waiting")))
    if call.atb:
        segs.append(seg("alongside", call.atb, call.t0, _("Alongside, before transfer")))
    if call.t0:
        segs.append(seg("transfer", call.t0, call.t1, _("Transfer")))
    for stop in call.milestones.filter(type__code="INTERRUPTION_START", is_conflict=False).select_related("cause"):
        end_m = call.milestones.filter(type__code="INTERRUPTION_END", related=stop).first()
        segs.append(seg("stop", stop.declared_at, end_m.declared_at if end_m else None,
                        _("Interruption") + (f" — {stop.cause.label}" if stop.cause else "")))
    if call.t1:
        segs.append(seg("alongside", call.t1, call.atd, _("After transfer")))
    if now < end:
        segs.append({"kind": "future", "left": round(pct(max(now, start)), 2), "width": round(100 - pct(max(now, start)), 2),
                     "label": _("Estimated")})
    marks = []  # the times written under the strip in version 1 of the interface
    for label, moment in (("ATA", call.ata or call.eta), ("NOR", call.nor_at), ("ATB", call.atb or call.etb),
                          ("T0", call.t0), ("T1", call.t1), ("ATD", call.atd or call.etd)):
        if moment and start <= moment <= end:
            actual = {"ATA": call.ata, "ATB": call.atb, "ATD": call.atd}.get(label, moment)
            left = round(pct(moment), 2)
            marks.append({"label": label, "left": left, "time": moment, "estimate": actual is None, "end": left > 86})
    # avoid overlapping labels: keep marks at least 7 % apart
    spaced, last = [], -100.0
    for m in sorted(marks, key=lambda m: m["left"]):
        if m["left"] - last >= 7:
            spaced.append(m)
            last = m["left"]
    now_pct = round(pct(now), 2) if start < now < end else None
    return {"segments": [s for s in segs if s], "marks": spaced, "start": start, "end": end,
            "now": now_pct, "now_end": now_pct is not None and now_pct > 86}


# ============================================================================ dashboard
PLAN_LANE = 38  # px between two lines of bars of a row of the 72-hour plan (1.11)
PLAN_NARROW = 14  # % of the plan under which a bar cannot hold the name of its vessel: the name is written beside it
PLAN_NOTE = 16  # % of the plan kept free beside such a bar for that name


def plan_lanes(bars: list[dict]) -> int:
    """Bars of a row that overlap in time are drawn on separate lines (1.11): until then the later one covered the
    earlier — a vessel coming alongside another hid it. A bar too short for the name of its vessel has the name
    written beside it — before it in the second half of the plan, after it in the first — and that room counts as
    part of the bar. Each bar receives its line and its offset; the number of lines of the row is returned."""
    for bar in bars:
        left, right = bar["left"], bar["left"] + bar["width"]
        bar["note"] = ""
        if bar["width"] < PLAN_NARROW:
            bar["note"] = "before" if left >= 50 else "after"
            bar["note_at"] = round(100 - left, 2) if bar["note"] == "before" else round(right, 2)
            left, right = (left - PLAN_NOTE, right) if bar["note"] == "before" else (left, right + PLAN_NOTE)
        bar["room"] = (left, right)
    ends: list[float] = []  # right edge of what the last bar of each line occupies
    for bar in sorted(bars, key=lambda b: (b["room"][0], -b["width"])):
        left, right = bar["room"]
        for index, end in enumerate(ends):
            if left >= end - 0.01:
                bar["lane"] = index
                ends[index] = right
                break
        else:
            bar["lane"] = len(ends)
            ends.append(right)
        bar["top"] = 11 + bar["lane"] * PLAN_LANE
    return max(1, len(ends))


def build_plan(port, calls, now) -> dict:
    window_start = now - timedelta(hours=12)
    window_end = now + timedelta(hours=60)
    span = (window_end - window_start).total_seconds()

    def pct(moment):
        return (moment - window_start).total_seconds() / span * 100

    rows = []
    berths = list(Berth.objects.filter(port=port, is_active=True).order_by("kind", "code"))
    first_anchorage = next((b for b in berths if b.kind == Berth.Kind.ANCHORAGE), None)
    bars_by_berth = {b.pk: [] for b in berths}
    unassigned = []
    for call in calls:
        start = call.atb or call.etb
        area_based = call.requested_berth_kind in (Berth.Kind.ANCHORAGE, Berth.Kind.STS_AREA)
        if area_based:
            start = call.ata or call.eta
        if start is None:
            continue
        end = call.berth_held_until(start, now)
        if end < window_start or start > window_end:
            continue
        bar = {"call": call, "left": max(0, pct(start)), "right": min(100, pct(end)), "estimate": not (call.atb or call.ata),
               "op": call.status == CallStatus.IN_OPERATION, "late": getattr(call, "escalated", False)}
        bar["width"] = max(1.5, bar["right"] - bar["left"])
        # the share of the bar already lived: drawn solid, the rest of it — an estimate — hatched
        bar["elapsed"] = round(max(0.0, min(100.0, (pct(now) - bar["left"]) / bar["width"] * 100)), 1)
        target = call.berth or call.requested_berth
        if target is not None and target.pk in bars_by_berth:
            bars_by_berth[target.pk].append(bar)
        else:
            unassigned.append(bar)
        # a jetty-bound vessel waiting in the roads also appears on the anchorage lane
        if not area_based and first_anchorage and call.ata and (call.atb is None or call.atb > call.ata + timedelta(hours=1)):
            w_end = call.atb or now
            if w_end > window_start:
                bars_by_berth[first_anchorage.pk].append({
                    "call": call, "left": max(0, pct(call.ata)), "width": max(1.5, min(100, pct(w_end)) - max(0, pct(call.ata))),
                    "estimate": False, "op": False, "late": False, "waiting": True})
    for berth in berths:
        rows.append({"berth": berth, "bars": bars_by_berth[berth.pk]})
    if unassigned:
        rows.append({"berth": None, "bars": unassigned})
    for row in rows:
        row["lanes"] = plan_lanes(row["bars"])
        row["height"] = 22 + row["lanes"] * PLAN_LANE - 6
    scale = []
    for hours in range(0, 73, 12):
        moment = window_start + timedelta(hours=hours)
        scale.append({"left": round(hours / 72 * 100, 2), "time": moment})
    return {"rows": rows, "scale": scale, "now": round(pct(now), 2)}


# The eight hold points of a call, in its order (the overview of a call names them), and how many of them its status
# says are behind it. Read from the status alone: the board of every call asks nothing more of the database.
GATES_PASSED = {
    CallStatus.DECLARED: 1, CallStatus.ACCEPTED: 2, CallStatus.PLANNED: 3, CallStatus.APPROACHING: 3, CallStatus.SHIFTING: 5,
    CallStatus.AT_BERTH: 5, CallStatus.IN_OPERATION: 6, CallStatus.OPS_COMPLETE: 6, CallStatus.DEPARTED: 7,
    CallStatus.CLOSED: 8, CallStatus.ARCHIVED: 8,
}


def place_on_board(call) -> None:
    """What the line of a call shows on the dashboard: its hold points, and the next time expected of it."""
    call.gates_passed = GATES_PASSED.get(call.status, 0)
    call.gates = ["passed" if i < call.gates_passed else "current" if i == call.gates_passed else "ahead" for i in range(8)]
    call.next_estimate = call.atd is None
    if call.atd:
        call.next_label, call.next_at = "ATD", call.atd
    elif call.atb or (call.ata and not call.etb):
        call.next_label, call.next_at = "ETD", call.etd
    elif call.ata:
        call.next_label, call.next_at = "ETB", call.etb
    else:
        call.next_label, call.next_at = "ETA", call.eta


@login_required
def dashboard(request):
    user = request.user
    if not (set(user.role_set) & rights.roles_with("V", "dashboard")):
        return redirect("registry:call_list")
    port = user.port
    if port is None:
        raise Http404
    now = timezone.now()
    visible = rights.call_queryset_for_user(user).exclude(status=CallStatus.DRAFT)
    calls = list(visible.filter(Q(status__in=ACTIVE_STATUSES) | Q(status=CallStatus.DEPARTED, atd__gte=now - timedelta(hours=24)))
                 .select_related("vessel", "berth", "requested_berth").order_by("eta"))
    escalated = set(Task.objects.filter(call__in=calls, alert_level="ESCALATED", status=TaskStatus.PENDING)
                    .values_list("call_id", flat=True))
    for call in calls:
        call.escalated = call.pk in escalated
    groups = [
        ("expected", _("Expected"), [c for c in calls if c.status in (CallStatus.DECLARED, CallStatus.ACCEPTED, CallStatus.PLANNED)]),
        ("roads", _("At anchorage / approaching / shifting"), [c for c in calls if c.status in (CallStatus.APPROACHING, CallStatus.SHIFTING)]),
        ("alongside", _("Alongside / in operation"), [c for c in calls if c.status in (CallStatus.AT_BERTH, CallStatus.IN_OPERATION, CallStatus.OPS_COMPLETE)]),
        ("departed", _("Departed (24 h)"), [c for c in calls if c.status == CallStatus.DEPARTED]),
    ]
    for call in groups[2][2]:  # alongside: the card of the vessel shows its passage so far (1.11)
        call.strip = build_strip(call)
    for call in calls:
        place_on_board(call)
    my_roles = list(user.role_set)
    my_tasks = list(Task.objects.filter(call__in=[c.pk for c in calls], status=TaskStatus.PENDING, due_at__isnull=False)
                    .filter(Q(role__in=my_roles)).select_related("call", "call__vessel").order_by("due_at")[:12])
    context = {
        "plan": build_plan(port, calls, now), "groups": groups, "my_tasks": my_tasks, "now": now,
        "tasks_late": sum(1 for task in my_tasks if task.due_at < now),  # of the tasks shown, those past their time
        "kpis": reports.indicators(port, visible_calls=visible), "draft_count": rights.call_queryset_for_user(user)
        .filter(status=CallStatus.DRAFT).count() if "AGE" in my_roles else 0,
    }
    template = "registry/_dashboard_body.html" if request.headers.get("HX-Request") else "registry/dashboard.html"
    return render(request, template, context)


@login_required
def calibration(request):
    """Alert and workload calibration for the port administrator and management (EF-6.5, ENF-8)."""
    user = request.user
    if user.port is None or not (user.is_port_admin or "DIR" in user.role_set):
        raise Http404
    days = 90
    if (request.GET.get("days") or "").isdigit():
        days = max(7, min(365, int(request.GET["days"])))
    journal.audit(port=user.port, user=user, action="view", object_kind="calibration", detail=f"{days} days",
                  request=request)
    return render(request, "registry/calibration.html", {"data": reports.calibration(user.port, days=days),
                                                          "days": days})


STATISTICS_ROLES = {"DIR", "APO", "CAP"}


@login_required
def statistics(request):
    """Statistics of the port over a period (EF-10.2 extended): direction, authority, harbour master, port admin.

    A superuser of a national instance chooses the port with ?port=CODE. Every figure is recomputed from the
    registry; the CSV carries the same tables as the page.
    """
    user = request.user
    if not (set(user.role_set) & STATISTICS_ROLES or user.is_port_admin or user.is_superuser):
        raise Http404
    port = user.port
    if user.is_superuser and request.GET.get("port"):
        port = Port.objects.filter(code=request.GET["port"].upper()).first() or port
    if port is None:
        raise Http404
    start = parse_date(request.GET.get("from", "") or "")
    end = parse_date(request.GET.get("to", "") or "")
    period_start, period_end = stats.period(start, end)
    visible = None if (user.is_superuser or user.is_port_admin) else rights.call_queryset_for_user(user)
    data = stats.compute(port, period_start, period_end, visible_calls=visible)
    detail = f"{period_start.date()}→{(period_end - timedelta(days=1)).date()}"
    if request.GET.get("format") == "csv":
        journal.audit(port=port, user=user, action="export", object_kind="statistics", detail=detail, request=request)
        response = HttpResponse(stats.to_csv(data), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="fluxaa-{port.code}-statistiques-{detail}.csv"'
        return response
    journal.audit(port=port, user=user, action="view", object_kind="statistics", detail=detail, request=request)
    def label(month: str) -> str:  # "2026-03" → "03/26"
        return f"{month[5:]}/{month[2:4]}"

    charts = {
        "calls": stats.bar_chart([(label(m["month"]), m["calls"]) for m in data["monthly"]]),
        "quantity": stats.bar_chart([(label(m["month"]), m["quantity_mt"]) for m in data["monthly"]], unit="t"),
        "waiting": stats.bar_chart([(label(m["month"]), m["waiting_h"]) for m in data["monthly"]], unit="h", decimals=1),
        "transfer": stats.bar_chart([(label(m["month"]), m["transfer_h"]) for m in data["monthly"]], unit="h", decimals=1),
    }
    ports = Port.objects.order_by("code") if user.is_superuser else None
    return render(request, "registry/statistics.html", {
        "data": data, "charts": charts, "port": port, "ports": ports,
        "from": period_start.date().isoformat(), "to": (period_end - timedelta(days=1)).date().isoformat(),
    })


# ============================================================================ calls list and creation
@login_required
def call_list(request):
    """The calls of the reader's organisation, with the filters that find one among many (v1.9)."""
    user = request.user
    qs = rights.call_queryset_for_user(user).select_related("vessel", "berth", "agency")
    if "AGE" not in user.role_set:
        qs = qs.exclude(status=CallStatus.DRAFT)
    f = {k: request.GET.get(k, "").strip() for k in ("q", "scope", "status", "berth", "cargo", "agency", "operation", "eta_from", "eta_to", "late")}
    scope = f["scope"] or "active"
    if scope == "active" and not f["status"]:
        qs = qs.filter(status__in=[CallStatus.DRAFT, *ACTIVE_STATUSES, CallStatus.DEPARTED])
    if q := f["q"]:
        qs = qs.filter(Q(reference__icontains=q) | Q(vessel__name__icontains=q) | Q(vessel__imo__icontains=q) | Q(voyage_number__icontains=q)
                       | Q(product__icontains=q))
    if f["status"] in CallStatus.values:
        qs = qs.filter(status=f["status"])
    if f["berth"].isdigit():
        qs = qs.filter(Q(berth_id=int(f["berth"])) | Q(berth__isnull=True, requested_berth_id=int(f["berth"])))
    elif f["berth"] in Berth.Kind.values:
        qs = qs.filter(requested_berth_kind=f["berth"])
    if f["cargo"] in CargoKind.values:
        qs = qs.filter(cargo_kind=f["cargo"])
    if f["agency"].isdigit():
        qs = qs.filter(agency_id=int(f["agency"]))
    if f["operation"]:
        qs = qs.filter(template_uses__template_version__template__code=f["operation"])
    if day := parse_date(f["eta_from"]):
        qs = qs.filter(eta__date__gte=day)
    if day := parse_date(f["eta_to"]):
        qs = qs.filter(eta__date__lte=day)
    if f["late"]:
        qs = qs.filter(tasks__status=TaskStatus.PENDING, tasks__criticality="B", tasks__alert_level__in=("LATE", "ESCALATED"))
    port = user.port
    calls = list(qs.distinct().order_by("-eta").prefetch_related("template_uses__template_version__template")[:300])
    # the most serious alert among the tasks still to be done of each call, by the rule of the alerts, at this moment
    now, worst = timezone.now(), {}
    live = {c.pk: c for c in calls if c.status in ACTIVE_STATUSES}
    if live:
        horizon = now + timedelta(hours=port.reminder_lead_hours)
        for task in Task.objects.filter(call__in=live, status=TaskStatus.PENDING, continuous=False, due_at__lte=horizon).only(
                "call_id", "status", "due_at", "criticality", "continuous"):
            level = call_svc.alert_level_for(task, port, now)
            if call_svc.LEVEL_RANK[level] > call_svc.LEVEL_RANK[worst.get(task.call_id, AlertLevel.NONE)]:
                worst[task.call_id] = level
    for call in calls:
        place_on_board(call)
        call.stopped = call.status in (CallStatus.REJECTED, CallStatus.CANCELLED, CallStatus.EXPIRED)
        call.alert = worst.get(call.pk, AlertLevel.NONE) if call.pk in live else ""
        call.operation_codes = sorted(code for use in call.template_uses.all() if (code := use.template_version.template.code) != "M0")
    filtered = any(f[k] for k in ("status", "berth", "cargo", "agency", "operation", "eta_from", "eta_to", "late"))
    return render(request, "registry/call_list.html", {
        "calls": calls, "scope": scope, "q": f["q"], "f": f, "filtered": filtered, "can_create": "AGE" in user.role_set,
        "statuses": CallStatus.choices, "cargoes": CargoKind.choices, "berth_kinds": Berth.Kind.choices,
        "berths": Berth.objects.filter(port=port, is_active=True).order_by("kind", "code") if port else [],
        "agencies": [o for o in Organization.objects.filter(port=port, is_active=True) if "AGE" in (o.allowed_roles or [])]
        if port and "AGE" not in user.role_set else [],
        "operations": CallTemplate.objects.filter(port=port, kind=TemplateKind.OPERATION).order_by("code") if port else []})


def pk_of(value):
    """A posted identifier as an integer, or None when it is empty or not a number (then no object matches:
    the caller answers "not visible" or ignores it instead of a server error)."""
    try:
        return int(str(value).strip()) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


# The access a party row may be given at the announcement (v1.5): presets of CallParty.access + scopes; the
# Parties tab offers the fine-grained choice afterwards
# (lazy: a list built when the module is imported would keep the words of the default language for every reader —
# it did, until 1.9: the English pages showed these labels in French)
ACCESS_PRESETS = [
    ("FULL", gettext_lazy("Full access")), ("READ", gettext_lazy("Reading only")),
    ("PARTIAL:taches,documents", gettext_lazy("Partial — tasks and documents")),
    ("PARTIAL:apercu,jalons,journal", gettext_lazy("Partial — follow-up (overview, milestones, journal)")),
    ("PARTIAL:mesures,documents", gettext_lazy("Partial — measurements and documents")),
    ("PARTIAL:demandes,taches", gettext_lazy("Partial — requests and tasks")),
    ("PARTIAL:apercu,taches,demandes,documents", gettext_lazy("Partial — operations (overview, tasks, requests, documents)")),
]
SCOPE_LABELS = [("apercu", gettext_lazy("Overview")), ("parties", gettext_lazy("Parties")), ("taches", gettext_lazy("Tasks")), ("demandes", gettext_lazy("Requests")),
                ("jalons", gettext_lazy("Milestones")), ("documents", gettext_lazy("Documents")), ("mesures", gettext_lazy("Measurements")),
                ("contestations", gettext_lazy("Disputes")), ("echanges", gettext_lazy("Correspondence")), ("journal", gettext_lazy("Journal"))]
DOC_ROLES = ["AGE", "NAV", "TER", "COM", "INS", "PRE", "SVC"]


def parse_access(value: str) -> tuple[str, list[str]]:
    value = (value or "FULL").strip()
    if value.startswith("PARTIAL"):
        return "PARTIAL", [c for c in value.partition(":")[2].split(",") if c]
    return ("READ" if value == "READ" else "FULL"), []


def party_rows(data) -> list[dict]:
    """The rows of the open party list as posted (empty rows kept for the form); three blank rows by default."""
    roles, orgs = data.getlist("party_role"), data.getlist("party_org")
    names, kinds = data.getlist("party_name"), data.getlist("party_kind")
    emails, phones, access = data.getlist("party_email"), data.getlist("party_phone"), data.getlist("party_access")
    rows = []
    for i in range(max(len(roles), len(orgs), len(names))):
        pick_ = lambda values: values[i] if i < len(values) else ""  # noqa: E731
        rows.append({"role": pick_(roles), "org": pick_(orgs), "name": pick_(names).strip(), "kind": pick_(kinds).strip(),
                     "email": pick_(emails).strip(), "phone": pick_(phones).strip(), "access": pick_(access) or "FULL"})
    for role in call_svc.AGENCY_INVITABLE_ROLES:  # the former fixed slots (party_TER=<id>…) are still accepted
        for org_id in data.getlist(f"party_{role}"):
            rows.append({"role": role, "org": org_id, "name": "", "kind": "", "email": "", "phone": "", "access": "FULL"})
    while len(rows) < 3:
        rows.append({"role": ["TER", "INS", "PRE"][len(rows)], "org": "", "name": "", "kind": "", "email": "", "phone": "", "access": "FULL"})
    return rows


def resolve_parties(actor, rows: list[dict]) -> list[tuple]:
    """(organisation, role, access, scopes) of the posted rows: a registered organisation by id, or a new one
    registered on the spot (services.calls.register_organization); rows without organisation nor name are ignored."""
    parties = []
    for row in rows:
        role = row["role"]
        if row["org"] and row["org"] != "new":
            org = Organization.objects.filter(port=actor.port, pk=pk_of(row["org"])).first()
            if org is None:
                raise NotVisible()
        elif row["name"] or row["org"] == "new":
            org = call_svc.register_organization(actor, name=row["name"], role=role, kind=row["kind"], email=row["email"],
                                                 phone=row["phone"])
        else:
            continue
        if all((org, role) != (p[0], p[1]) for p in parties):
            access, scopes = parse_access(row.get("access", "FULL"))
            parties.append((org, role, access, scopes))
    return parties


def custom_doc_rows(data) -> list[dict]:
    labels, roles, hours = data.getlist("custom_doc_label"), data.getlist("custom_doc_role"), data.getlist("custom_doc_hours")
    rows = []
    for i in range(max(len(labels), 1)):
        rows.append({"label": (labels[i] if i < len(labels) else "").strip(), "role": roles[i] if i < len(roles) else "AGE",
                     "hours": hours[i] if i < len(hours) else "24"})
    return rows


def template_documents(port) -> dict[str, list[dict]]:
    """The documents each published template requires: shown at the announcement for the operations chosen."""
    docs = {}
    for template in CallTemplate.objects.filter(port=port, is_active=True).order_by("order"):
        version = template.published_version
        if version is None:
            continue
        rows = [{"number": tt.number, "title": tt.title, "role": tt.role}
                for tt in version.tasks.exclude(document_type_code="").order_by("order", "number")]
        if rows:
            docs[template.code] = rows
    return docs


def _new_vessel(port, data, prefix: str):
    imo = (data.get(f"{prefix}_imo") or "").strip()
    if not imo:
        return None
    known = Vessel.objects.filter(port=port, imo=imo).first()
    if known is not None:
        raise RuleViolation(_("IMO %(imo)s is already registered in the port: %(name)s. Choose it in the list of registered vessels instead of registering it again.")
                            % {"imo": imo, "name": known.name})
    vessel = Vessel(port=port, imo=imo, name=(data.get(f"{prefix}_name") or "").strip().upper(),
                    flag=data.get(f"{prefix}_flag", ""), vessel_type=data.get(f"{prefix}_type", ""),
                    vessel_kind=data.get(f"{prefix}_kind") or "TANKER_PRODUCT", dwt=data.get(f"{prefix}_dwt") or None)
    # the particulars asked with the announcement (loa, beam, tonnages, summer draught, displacement…): the same
    # checks as the vessel's own page
    vessel_svc.validated(vessel, vessel_svc.parse(data, f"{prefix}_"))
    vessel.full_clean()
    vessel.save()
    return vessel


def _announce(user, actor, port, data):
    """The announcement form turned into a call — and, for a transfer or a double banking whose other vessel has no
    call yet, into that vessel's call under its own agency. Every refusal is raised: the caller holds the
    transaction, so that nothing registered on the way (a new vessel, a new organisation) outlives a refusal."""
    vessel = Vessel.objects.filter(port=port, pk=pk_of(data.get("vessel"))).first()
    if vessel is None and data.get("new_imo"):
        vessel = _new_vessel(port, data, "new")
    if vessel is None:
        raise RuleViolation(_("Choose a vessel or register a new one."))
    parties = resolve_parties(actor, party_rows(data))
    berth = Berth.objects.filter(port=port, pk=pk_of(data.get("requested_berth"))).first() if data.get("requested_berth") else None
    partner = PortCall.objects.filter(port=port, pk=pk_of(data.get("linked_call"))).first() if data.get("linked_call") else None

    def agency_of(select: str, name: str, email: str):
        # a registered agency of the port, or one the port does not know yet, named on the spot (v1.6)
        chosen = Organization.objects.filter(port=port, pk=pk_of(data.get(select))).first() if data.get(select) else None
        return call_svc.partner_agency(actor, organization=chosen, name=data.get(name, ""), email=data.get(email, ""))

    sts_partner = None
    if partner is None and ("M3" in data.getlist("operations") or data.get("sts_role")):
        partner_vessel = Vessel.objects.filter(port=port, pk=pk_of(data.get("partner_vessel"))).first() if data.get("partner_vessel") else None
        if partner_vessel is None and data.get("partner_imo"):
            partner_vessel = _new_vessel(port, data, "partner")
        if partner_vessel is not None:
            sts_partner = {"vessel": partner_vessel, "agency": agency_of("partner_agency", "partner_agency_name", "partner_agency_email")}
    custom = [row for row in custom_doc_rows(data) if row["label"]]
    codes = ["M0", *data.getlist("operations"), *data.getlist("modules")]
    db_partner = None
    if "M9" in codes:
        db_call = PortCall.objects.filter(port=port, pk=pk_of(data.get("db_partner_call"))).first() if data.get("db_partner_call") else None
        db_vessel = Vessel.objects.filter(port=port, pk=pk_of(data.get("db_partner_vessel"))).first() if data.get("db_partner_vessel") else None
        if db_call is None and db_vessel is None and data.get("db_imo"):
            db_vessel = _new_vessel(port, data, "db")
        if db_call is None and db_vessel is None:
            raise RuleViolation(_("A double banking names the other vessel: a call of the port, a registered vessel or a new one."))
        db_agency = agency_of("db_partner_agency", "db_agency_name", "db_agency_email") if db_call is None else None
        db_partner = {"call": db_call, "vessel": db_vessel, "agency": db_agency, "position": data.get("db_position") or "OUTER"}
    operation_details = intake_svc.parse_intake(port, codes, data.get)
    call = call_svc.create_call(
        user, vessel=vessel, eta=parse_local(data.get("eta")), requested_berth_kind=data.get("kind", ""),
        operations=data.getlist("operations"), modules=data.getlist("modules"), requested_berth=berth,
        etb=parse_local(data.get("etb")), ets=parse_local(data.get("ets")), etc=parse_local(data.get("etc")),
        etd=parse_local(data.get("etd")), product=data.get("product", ""), quantity=data.get("quantity") or None,
        quantity_unit=data.get("quantity_unit", "MT"), voyage_number=data.get("voyage", ""),
        last_port=data.get("last_port", ""), next_port=data.get("next_port", ""), parties=parties,
        linked_call=partner, link_kind="STS" if partner else "",
        planned_pump_hours=data.get("planned_pump_hours") or None, batch_reference=data.get("batch_reference", ""),
        cargo_kind=data.get("cargo_kind") or "LIQUID", validity_days=data.get("validity_days") or None,
        sts_role=data.get("sts_role", ""), sts_partner=sts_partner,
        expected_documents=data.getlist("expected_documents"),
        custom_documents=[{"label": r["label"], "role": r["role"], "hours_before_eta": r["hours"]} for r in custom],
        operation_details=operation_details, db_partner=db_partner,
    )
    _announce_draughts(call, user, data)
    return call, sts_partner, db_partner, berth, codes


def _announce_draughts(call, user, data) -> None:
    """The draughts announced with the call, phase by phase (v1.7): forward and aft, both or none."""
    from .services.context import actor_for_call

    actor = actor_for_call(call, user=user)
    for condition in ("ARRIVAL", "OPERATION", "DEPARTURE"):
        fwd, aft = (data.get(f"drg_{condition}_fwd") or "").strip(), (data.get(f"drg_{condition}_aft") or "").strip()
        if not fwd and not aft:
            continue
        draught_svc.declare(call, actor, condition=condition, fwd=fwd, aft=aft, mid=data.get(f"drg_{condition}_mid"),
                            displacement=data.get(f"drg_{condition}_disp"), density=data.get(f"drg_{condition}_density"))


# ============================================================================ the vessel's particulars (v1.7)
def _vessel_groups(vessel, posted=None):
    """The blocks of the particulars: key, title and field views — the value as the form takes it, and as it is read."""
    groups = []
    for key, title in vessel_svc.GROUPS:
        rows = []
        for name, kind, group in vessel_svc.FIELDS:
            if group != key:
                continue
            field = Vessel._meta.get_field(name)
            value = posted.get(name, "") if posted is not None else getattr(vessel, name)
            if value is None:
                value = ""
            rows.append({"name": name, "label": field.verbose_name, "help": field.help_text, "kind": kind,
                         "value": value.isoformat() if hasattr(value, "isoformat") else value, "shown": _shown(name, kind, value)})
        groups.append({"key": key, "title": title, "rows": rows})
    return groups


def _shown(name, kind, value) -> str:
    """A particular as it is read on the page: thousands grouped (never a year), no useless decimals."""
    if value == "":
        return ""
    if kind == "date":
        return date_format(value, "d/m/Y") if hasattr(value, "isoformat") else str(value)
    if kind == "dec" or (kind == "int" and name != "built_year"):
        return floatformat(value, "-2g")
    return str(value)


BERTH_PARTICULARS = ("loa_m", "beam_m", "draft_m", "displacement_t", "dwt", "gt")  # what the berth grid reads


def _missing_particulars(vessel) -> list[str]:
    return [str(Vessel._meta.get_field(name).verbose_name) for name in BERTH_PARTICULARS if getattr(vessel, name) in (None, "")]


@login_required
def vessel_list(request):
    actor = port_actor(request.user)
    f = {k: (request.GET.get(k) or "").strip() for k in ("q", "kind", "flag", "state")}
    q = f["q"]
    vessels = Vessel.objects.filter(port=actor.port)
    if q:
        vessels = vessels.filter(Q(name__icontains=q) | Q(imo__icontains=q) | Q(call_sign__icontains=q) | Q(mmsi__icontains=q)
                                 | Q(owner_name__icontains=q) | Q(manager_name__icontains=q))
    if f["kind"] in VesselKind.values:
        vessels = vessels.filter(vessel_kind=f["kind"])
    if f["flag"]:
        vessels = vessels.filter(flag__icontains=f["flag"])
    if f["state"] == "calling":
        vessels = vessels.filter(calls__status__in=ACTIVE_STATUSES).distinct()
    vessels = list(vessels.order_by("name")[:300])
    # the call under way, among those the reader may open
    current = {}
    for call in rights.call_queryset_for_user(request.user).filter(vessel__in=vessels, status__in=ACTIVE_STATUSES).order_by("-eta"):
        current[call.vessel_id] = call
    for v in vessels:
        v.missing_particulars = _missing_particulars(v)
        v.current_call = current.get(v.pk)
    if f["state"] == "incomplete":
        vessels = [v for v in vessels if v.missing_particulars]
    return render(request, "registry/vessel_list.html", {"vessels": vessels, "q": q, "f": f, "filtered": any(f.values()),
                                                         "section": "vessels", "kinds": VesselKind.choices})


@login_required
@web_action
def vessel_detail(request, pk):
    actor = port_actor(request.user)
    vessel = get_object_or_404(Vessel, pk=pk, port=actor.port)
    editable = vessel_svc.can_edit(actor, vessel)
    posted = None
    if request.method == "POST":
        remarks = vessel_svc.update(actor, vessel, request.POST)
        for remark in remarks:
            messages.warning(request, remark)
        messages.success(request, _("Particulars of %(name)s recorded.") % {"name": vessel.name})
        return redirect("registry:vessel_detail", pk=vessel.pk)
    current_call = rights.call_queryset_for_user(request.user).filter(vessel=vessel, status__in=ACTIVE_STATUSES).order_by("eta").first()
    # the short list of version 1 of the interface; version 2 reads the history below
    calls = list(rights.call_queryset_for_user(request.user).filter(vessel=vessel).select_related("agency", "berth").order_by("-eta").distinct()[:10])
    from apps.compliance.services import vessel_context  # certificates, history in the port, inspections (v1.9)

    return render(request, "registry/vessel_detail.html", {
        "vessel": vessel, "groups": _vessel_groups(vessel, posted), "editable": editable, "current_call": current_call, "calls": calls, "section": "vessels",
        "missing": _missing_particulars(vessel),
        "kind_label": vessel.get_vessel_kind_display(), "file": vessel_context(vessel, actor, request.user),
    })


# ============================================================================ the security page of a call (v1.7)
@account_or_master
@web_action
def call_security(request, pk):
    """The declaration of security of the call, for the two parties who make it: the agency and the master (EXG-R-13).
    Nothing of it is in the call's overview, journal or export; the security authority reads it in the security space."""
    from apps.secure import dos as dos_svc

    call, actor = resolve(request, pk)
    if not actor.has("AGE", "NAV"):
        raise Http404
    if request.method == "POST":
        rights.require_act(actor, call, "apercu")
        action = request.POST.get("action")
        if action == "open":
            reference, remarks = dos_svc.open_request(call, actor, request.POST, request=request)
            messages.success(request, _("Declaration of security asked. Reference %(r)s: the port facility security officer is told, without any detail, and acknowledges it.") % {"r": reference})
        elif action == "amend":
            remarks = dos_svc.amend_ship(call, actor, request.POST.get("reference", ""), request.POST, request=request)
            messages.success(request, _("Changes recorded; the signatures given before are void."))
        elif action == "sign":
            dos_svc.sign_ship(call, actor, request.POST.get("reference", ""), signatory=request.POST.get("signatory", ""), request=request)
            remarks = []
            messages.success(request, _("Signed for the ship."))
        else:
            raise Http404
        for remark in remarks:
            messages.warning(request, remark)
        return redirect("registry:call_security", pk=call.pk)
    declarations = dos_svc.for_ship_side(call, actor, request=request)
    for d in declarations:
        d["form"] = dos_svc.form_view(d["payload"])
        d["open"] = d["item"].status in dos_svc.OPEN_STATES
        d["amendable"] = d["item"].status in dos_svc.AMENDABLE
    return render(request, "registry/call_security.html", {
        "call": call, "actor": actor, "declarations": declarations, "hints": dos_svc.hints(call),
        "form": dos_svc.form_view(dos_svc.prefill(call)), "section": "call_detail", "port_level": call.port.security_level,
        "can_ask": not call.is_terminal_state,
    })


@login_required
@web_action
def call_create(request):
    user = request.user
    actor = port_actor(user)
    if "AGE" not in actor.roles:
        messages.error(request, _("Only a shipping agency can create a call."))
        return redirect("registry:call_list")
    port = actor.port
    templates = CallTemplate.objects.filter(port=port, is_active=True)
    data = request.POST
    posted = dict(data.items()) if request.method == "POST" else {}
    posted.update({"operations_list": data.getlist("operations"), "modules_list": data.getlist("modules"),
                   "expected_documents_list": data.getlist("expected_documents")})
    context = {
        "vessels": Vessel.objects.filter(port=port).order_by("name"),
        "vessel_kinds": VesselKind.choices, "draught_rows": [(c, lbl, {k: posted.get(f"drg_{c}_{k}", "") for k in ("fwd", "aft", "disp")}) for c, lbl in DraughtCondition.choices], "cargo_kinds": CargoKind.choices, "sts_roles": StsRole.choices,
        "units": [(value, label, " ".join(k for k, allowed in UNITS_BY_CARGO.items() if value in allowed)) for value, label in QUANTITY_UNITS],
        "operations": templates.filter(kind=TemplateKind.OPERATION),
        "modules": templates.filter(kind=TemplateKind.MODULE),
        "berths": Berth.objects.filter(port=port, is_active=True),
        "kinds": Berth.Kind.choices,
        # the parties of a call: an open list — any number of rows, registered organisations or new ones
        "orgs": Organization.objects.filter(port=port, is_active=True).exclude(allowed_roles=[]).order_by("name"),
        "invitable": sorted(call_svc.AGENCY_INVITABLE_ROLES, key=["TER", "INS", "COM", "PRE", "SVC", "AGE"].index),
        "party_kinds": {role: kinds_for_role(role) for role in call_svc.AGENCY_INVITABLE_ROLES},
        "party_hints": {t.code: parties_for_operation(t.code, get_language() or "fr") for t in templates.order_by("order")
                        if parties_for_operation(t.code)},
        "party_rows": party_rows(data), "access_presets": ACCESS_PRESETS,
        "agencies": Organization.objects.filter(port=port, is_active=True, allowed_roles__contains=["AGE"]).exclude(pk=user.organization_id).order_by("name"),
        # only the agency's own calls: another agency's call is linked by the harbour master
        "partners": rights.call_queryset_for_user(request.user).filter(
            status__in=[CallStatus.DRAFT, *ACTIVE_STATUSES]).select_related("vessel"),
        "template_docs": template_documents(port),
        "optional_doc_types": DocumentType.objects.filter(port=port, is_active=True, generated=False).exclude(code="OTHER").order_by("label_fr"),
        "custom_rows": custom_doc_rows(data), "doc_roles": DOC_ROLES,
        # the announcement adapts to the operation (v1.6, EXG-R-11): each model's own questions, shown when it is
        # chosen; the vessel at the berth for a double banking — any agency's call the port's board shows
        "intake": _intake_with_values(intake_svc.templates_with_intake(port), posted),
        "db_candidates": _double_banking_candidates(port, actor),
        "sts_candidates": _sts_candidates(port, actor, user),
        "data": posted,
    }
    if request.method != "POST":
        return render(request, "registry/call_create.html", context)
    try:
        # one transaction: a refused announcement registers nothing on the way — neither the new vessel, nor a new
        # organisation, nor the other vessel's call — and the form comes back as it was typed
        with transaction.atomic():
            call, sts_partner, db_partner, berth, codes = _announce(user, actor, port, data)
    except NotVisible:
        raise
    except (RegistryError, ValidationError) as exc:
        messages.error(request, getattr(exc, "message", "") or " ".join(getattr(exc, "messages", [])) or str(exc))
        return render(request, "registry/call_create.html", context)
    messages.success(request, _("Call %(ref)s created as a draft: provide the vessel data, then declare it.") % {"ref": call.reference})
    if call.linked_call_id and (sts_partner is not None or db_partner is not None and db_partner.get("call") is None):
        messages.info(request, _("The partner vessel's call %(ref)s was created and linked to this one.") % {"ref": call.linked_call.reference})
    elif call.linked_call_id and db_partner is None and call.linked_call.agency_id != call.agency_id:
        messages.info(request, _("%(ref)s belongs to another agency: it has been told, and nothing of its file is read through the link until the harbour master authorises the STS area and window.") % {"ref": call.linked_call.reference})
    elif call.linked_call_id and db_partner is not None:
        if call.linked_call.linked_call_id == call.pk:
            messages.info(request, _("Linked to %(ref)s for the double banking: the inner vessel's express consent is required before the authorization.") % {"ref": call.linked_call.reference})
        else:
            messages.info(request, _("%(ref)s belongs to another agency: it has been told, and the two files will show each other once the harbour master authorises the double banking.") % {"ref": call.linked_call.reference})
    created_partner = call.linked_call if call.linked_call_id and (sts_partner is not None or db_partner is not None and db_partner.get("call") is None) else None
    if created_partner is not None and created_partner.agency_id != call.agency_id and not call_svc.agency_has_account(created_partner.agency):
        messages.warning(request, _("%(agency)s has no account on the platform yet: the port's administrator has been told. It alone declares %(ref)s; until its accounts are open you keep an associated-agency access on that call.")
                         % {"agency": created_partner.agency.name, "ref": created_partner.reference})
    occupied = call_svc.berth_occupation(port, berth, call.etb or call.eta, call.etd, exclude=call)
    if occupied and "M9" not in codes:
        messages.warning(request, _("%(berth)s is held or expected over the same window by %(who)s — ask for another berth, revise the times, or announce a double banking (M9).")
                         % {"berth": berth.code, "who": ", ".join(f"{o.vessel.name} ({o.reference}, {o.agency})" for o in occupied[:3])})
    return redirect(call_url(call))


def _intake_with_values(intake: list[dict], posted: dict) -> list[dict]:
    """The questions of each model with what the agency already typed (a refused form comes back filled)."""
    for template in intake:
        for field in template["fields"]:
            field["value"] = posted.get(f"op_{template['code']}_{field['key']}", "")
    return intake


def _sts_candidates(port, actor, user):
    """The vessels an announcing agency may name as the partner of a ship-to-ship transfer besides its own calls:
    the calls of the other agencies the port's board shows at the anchorage or the STS area — the mother vessel
    several daughter vessels of different agencies come to."""
    if not rights.can_read_report(actor, "CALL_BOARD"):
        return []
    return (PortCall.objects.filter(port=port, status__in=ACTIVE_STATUSES).exclude(status=CallStatus.DRAFT)
            .exclude(agency=user.organization)
            .filter(Q(requested_berth_kind__in=["STS_AREA", "ANCHORAGE"]) | Q(berth__kind__in=["STS_AREA", "ANCHORAGE"]) | ~Q(sts_role=""))
            .select_related("vessel", "agency", "berth", "requested_berth").order_by("eta"))


def _double_banking_candidates(port, actor):
    """The vessels an announcing agency may name as the other vessel of a double banking: the calls the port's
    board shows at a berth or expected there — of any agency."""
    if not rights.can_read_report(actor, "CALL_BOARD"):
        return []
    return (PortCall.objects.filter(port=port, status__in=ACTIVE_STATUSES).exclude(status=CallStatus.DRAFT)
            .filter(Q(requested_berth_kind="JETTY") | Q(berth__kind="JETTY")).select_related("vessel", "agency", "berth", "requested_berth")
            .order_by("etb", "eta"))


@login_required
def berth_occupation(request):
    """HTMX fragment of the announcement: who holds or expects the requested berth over the window asked (v1.6)."""
    actor = port_actor(request.user)
    if "AGE" not in actor.roles:
        return HttpResponse("")
    berth = Berth.objects.filter(port=actor.port, pk=pk_of(request.GET.get("requested_berth"))).first() if request.GET.get("requested_berth") else None
    try:
        start = parse_local(request.GET.get("etb")) or parse_local(request.GET.get("eta"))
        end = parse_local(request.GET.get("etd"))
    except ValidationError:
        start = end = None
    rows = call_svc.berth_occupation(actor.port, berth, start, end) if berth is not None and start is not None else []
    # the vessel against the berth's acceptance limits, before the berth is asked for (the terminal's vetting grid,
    # read at the announcement): a registered vessel's particulars, or the DWT typed for a new one
    vessel = Vessel.objects.filter(port=actor.port, pk=pk_of(request.GET.get("vessel"))).first() if request.GET.get("vessel") else None
    if vessel is None and (request.GET.get("new_dwt") or "").strip().isdigit():
        vessel = Vessel(port=actor.port, imo=request.GET.get("new_imo", ""), name=request.GET.get("new_name", ""),
                        dwt=int(request.GET.get("new_dwt")))
    fit = cargo_forms.vetting_rows_for(vessel, berth, start) if berth is not None and vessel is not None else []
    assessed = [r for r in fit if r["status"] != "Z"]
    verdict = cargo_forms.vetting_verdict(fit) if assessed else None
    cargo_kind = request.GET.get("cargo_kind", "")
    kind_mismatch = bool(berth is not None and berth.cargo_kinds and cargo_kind and cargo_kind not in berth.cargo_kinds)
    return render(request, "registry/_berth_occupation.html", {
        "berth": berth, "rows": rows, "start": start, "end": end, "vessel": vessel, "fit": assessed,
        "verdict": (verdict[1] if (get_language() or "fr").startswith("en") else verdict[0]) if verdict else None,
        "unsuitable": bool(verdict and verdict[1].startswith("UNSUITABLE")), "kind_mismatch": kind_mismatch,
        "berth_kinds": [CargoKind(k).label for k in (berth.cargo_kinds or [])] if berth is not None else [],
    })


# ============================================================================ call detail
@account_or_master
def call_detail(request, pk):
    call, actor = resolve(request, pk)
    tab = request.GET.get("tab", "apercu")
    full = rights.can_see_full_call(actor)
    access, scopes = rights.access_of(actor, call)  # the part of the file this party was given (v1.5)
    tabs = [(k, _(v)) for k, v in TABS if full or k in ("apercu", "taches", "jalons", "demandes", "documents", "echanges")]
    if scopes is not None:
        tabs = [(k, v) for k, v in tabs if k in scopes]
    if tab not in dict(tabs):
        tab = tabs[0][0] if tabs else "apercu"
    journal.audit(port=call.port, call=call, user=actor.user, master=actor.master, action="view", obj=call,
                  object_kind="call", detail=tab, request=request)
    tasks = rights.visible_tasks(actor, call).prefetch_related("signatures")
    context = {
        "call": call, "actor": actor, "tab": tab, "full": full, "now": timezone.now(),
        "tabs": tabs, "access": access, "access_scopes": sorted(scopes) if scopes else None,
        "can_act_here": rights.can_act_in(actor, call, tab), "is_principal": rights.is_principal_agent(actor, call),
        "strip": build_strip(call) if full else None,
        "refusal": enrich_refusal(pop_refusal(request), call, actor),
        "my_open_tasks": [t for t in tasks if t.status == TaskStatus.PENDING and (t.role in actor.roles or t.role == "ANY"
                          or set(t.co_roles) & set(actor.roles))][:8],
        "counts": {
            "taches": sum(1 for t in tasks if t.status == TaskStatus.PENDING),
            "contestations": call.disputes.filter(status="OPEN").count(),
        },
        "is_age": actor.has("AGE"), "is_cap": actor.has("CAP"), "is_master": actor.is_master,
        "security_filing": actor.has("AGE", "NAV", "SUR", "CAP") and not call.is_terminal_state,
        "can_dos": actor.has("AGE", "NAV"),
        "linked": call.linked_call,
        # a partner of another agency is named, not opened: the header shows it without a link (v1.6)
        "linked_open": bool(call.linked_call_id and actor.user is not None
                            and rights.call_queryset_for_user(actor.user).filter(pk=call.linked_call_id).exists()),
        "link_confirmed": call_svc.link_confirmed(call) if call.linked_call_id else False,
        "incoming_links": call_svc.incoming_links(call, actor),
    }
    builder = TAB_BUILDERS.get(tab)
    if builder:
        context.update(builder(request, call, actor))
    if not context["can_act_here"]:
        _strip_acts(context)
    if request.user.is_authenticated:
        from apps.ai.views import tab_context  # optional EF-17 assistance; empty when switched off

        context.update(tab_context(request, call, actor, tab))
        from apps.finance.services import (
            links as finance_links,  # money around the call (v1.9): shown to those concerned
        )

        context["finance"] = finance_links(call, actor)
    from apps.planning.services import call_context as planning_context  # requested arrival, AIS time, anchorage (v1.9)

    context["planning"] = planning_context(call, actor)
    from apps.compliance.services import call_context as compliance_context  # detention, certificates, screening (v1.9)

    context["compliance"] = compliance_context(call, actor)
    context["parcel_count"] = call.parcels.filter(withdrawn_at__isnull=True).count() if full else 0  # parcels of cargo (v1.9)
    return render(request, "registry/call_detail.html", context)


_ACT_FLAGS = ("is_age", "is_cap", "is_principal", "can_act_tasks", "security_filing")
# the lists whose mere presence opens a form: the roles one may invite, the milestones one may record, the document
# types one may provide, the access links one may issue
_ACT_LISTS = ("invitable", "recordable", "doc_types", "doc_tasks", "master_links", "party_links", "linkable")


def _strip_acts(context: dict, depth: int = 0) -> None:
    """A party in reading only, or whose partial access leaves this tab out, is offered no act on it (v1.5, EXG-R-05):
    the server refuses such a POST anyway (ACTION_SCOPES / rights.require_act), the screen does not pretend otherwise.
    Every `can_…` flag of the tab's context — on the context itself, in its lists and dicts, on the objects the tabs
    decorate (tasks, requests, documents, parties, readings…) — is turned off, and so are the role flags that open
    the role's own forms (ad hoc task, security deposit, documents asked for, estimates)."""
    if depth > 4:
        return
    if isinstance(context, dict):
        for key in list(context):
            if key in _ACT_FLAGS or (key.startswith("can_") and key != "can_act_here"):
                context[key] = False
            elif key in _ACT_LISTS:
                context[key] = []
            else:
                _strip_acts(context[key], depth + 1)
    elif isinstance(context, (list, tuple)):
        for item in context:
            _strip_acts(item, depth + 1)
    elif hasattr(context, "__dict__") and not isinstance(context, type):
        for key, value in list(vars(context).items()):
            if key.startswith("can_") and isinstance(value, bool):
                setattr(context, key, False)
            elif key == "execute":
                setattr(context, key, None)
            elif isinstance(value, (list, tuple, dict)) and not key.startswith("_"):
                _strip_acts(value, depth + 1)


def _transfer_so_far(call, actor) -> dict | None:
    """What the pumping log says of the transfer, to the readers of that log: the shore's figure, else the ship's."""
    if not (rights.can_see_full_call(actor) and (rights.can_read_report(actor, "PUMPING_LOG") or actor.has("NAV", "TER"))):
        return None
    summary = meas_svc.pumping_summary(call)
    side = next((summary[k] for k in ("SHORE", "SHIP") if summary[k]["last"] is not None), None)
    if side is None:
        return None
    in_tonnes = side["cumulative_mt"] is not None
    done = side["cumulative_mt"] if in_tonnes else side["cumulative_m3"]
    if done is None:
        return None
    total = call.quantity if call.quantity and call.quantity_unit == ("MT" if in_tonnes else "M3") else None
    return {"done": done, "unit": "t" if in_tonnes else "m³", "total": total, "rate": side["last"].flow_rate_m3h,
            "left": max(total - done, 0) if total else None, "at": side["last"].declared_at,
            "percent": min(100, int(done / total * 100)) if total else None}


def _tab_overview(request, call, actor):
    readiness = []
    for transition, label in (("DECLARE", _("Declaration")), ("GREEN_LIGHT", _("Green light")),
                              ("BERTH_ASSIGN", _("Berth assignment")), ("MOVEMENT_AUTH", _("Movement authorization")),
                              ("BERTHING", _("Berthing")),
                              ("START_TRANSFER", _("Start of transfer")), ("DEPARTURE_CLEARANCE", _("Departure clearance")),
                              ("CLOSE", _("Closure"))):
        _t, missing, reasons = holdpoints.evaluate(call, transition)
        readiness.append({"label": label, "ready": not missing and not reasons, "missing": missing,
                          "reasons": [pick(fr, en) for fr, en in reasons]})
    nor = call.milestones.filter(type__code="NOR_TENDERED", is_conflict=False).first()
    can_plan_stage = actor.has("AGE", "CAP") and not call.is_terminal_state and call.status != CallStatus.DEPARTED
    checklist = checklist_svc.current(call)
    lights = task_svc.green_lights(call)
    for light in lights:  # who may give or withdraw each green light from the panel
        t = light["task"]
        light["can_give"] = (t.status == TaskStatus.PENDING and not t.request_type_code and not call.is_terminal_state
                             and (t.role in actor.roles or set(t.co_roles) & set(actor.roles)))
        light["can_withdraw"] = light["withdrawable"] and not call.is_terminal_state and (t.role in actor.roles or actor.has("CAP"))
    _access, scopes = rights.access_of(actor, call)  # a partial access reads here only what its tabs give it
    milestones = rights.visible_milestones(actor, call) if scopes is None or "jalons" in scopes else []
    latest = sorted(milestones, key=lambda m: m.declared_at, reverse=True)[:5]
    return {
        "latest_milestones": [{"m": m, "overall": ms_svc.overall_state(m)} for m in latest],
        "transfer": _transfer_so_far(call, actor) if scopes is None or "mesures" in scopes else None,
        "readiness": readiness, "nor": nor, "nor_states": ms_svc.state_by_role(nor) if nor else {},
        "readiness_held": [gate for gate in readiness if not gate["ready"]],  # said under the line of the hold points (1.11)
        "green_lights": lights, "lights_given": sum(1 for light in lights if light["state"] == "GIVEN"),
        "validity": call.billing_basis(), "can_renew": call.status in ("EXPIRED", "CANCELLED", "REJECTED") and rights.is_principal_agent(actor, call)
        and not call.renewals.exclude(status__in=["CANCELLED", "EXPIRED", "REJECTED"]).exists(),
        "renewal": call.renewals.exclude(status__in=["CANCELLED", "EXPIRED", "REJECTED"]).first(),
        # what the declaration waits for, who answers for it, what the viewer can do about it (EXG-Q-09)
        "declaration": preparation.readiness(call, actor) if call.status == CallStatus.DRAFT and actor.has("AGE", "CAP") else None,
        "checklist": checklist, "checklist_progress": checklist_svc.progress(checklist) if checklist else None,
        "checklist_label": checklists.label(checklist.standard if checklist else checklists.standard_for(call.cargo_kind)),
        "checklist_visible": checklist_svc.visible(actor, call), "checklist_can_complete": checklist_svc.can_complete(actor, call),
        "stages": list(call.stages.select_related("berth").order_by("order")),
        "can_plan_stage": can_plan_stage,
        "berth_kinds": Berth.Kind.choices,
        "berths": Berth.objects.filter(port=call.port, is_active=True).order_by("kind", "code") if can_plan_stage else [],
        "operation_templates": CallTemplate.objects.filter(port=call.port, kind=TemplateKind.OPERATION, is_active=True)
        .order_by("order") if can_plan_stage else [],
        "master_links": call.master_links.all() if actor.has("AGE", "CAP") else [],
        "parties": call.parties.filter(revoked_at__isnull=True).select_related("organization").order_by("role"),
        "estimate_fields": [("eta", "ETA", call.eta), ("etb", "ETB", call.etb), ("ets", _("Start of operations"), call.ets),
                            ("etc", _("Completion"), call.etc), ("etd", "ETD", call.etd)],
        # what the agency declared for each operation at the announcement (v1.6, EXG-R-11) — commercial like the
        # product and the quantity: a provider reads what concerns it in the request addressed to it, not here
        "declared": intake_svc.declared(call) if rights.can_see_full_call(actor) else [],
        # draughts of the three phases and what the platform makes of them (v1.7, EXG-R-12)
        "draughts": draught_svc.summary_for(call, actor),
        "draught_conditions": DraughtCondition.choices,
    }


def _tab_tasks(request, call, actor):
    tasks = list(rights.visible_tasks(actor, call).prefetch_related("signatures"))
    only_mine = request.GET.get("mine") == "1"
    if only_mine:
        tasks = [t for t in tasks if t.role in actor.roles or set(t.co_roles) & set(actor.roles) or t.role == "ANY"]
    groups: dict[str, list] = {}
    # a party in reading only, or whose partial access leaves the tasks out, is offered no act at all (v1.5, EXG-R-05):
    # the server refuses them anyway (ACTION_SCOPES), the screen does not pretend otherwise
    can_act_here = rights.can_act_in(actor, call, "taches")
    for t in tasks:
        t.can_act = can_act_here and t.status == TaskStatus.PENDING and (t.role in actor.roles or t.role == "ANY" or set(t.co_roles) & set(actor.roles))
        t.signed_roles = {s.role for s in t.signatures.all() if s.kind == "SIGNED"}
        # a joint task tied to a milestone (the NOR acknowledged by the terminal and the principal) is completed by the
        # countersignatures of that milestone, on the milestones tab: no separate signature here (v1.8)
        t.can_sign = t.can_act and t.joint and not t.milestone_codes and any(
            r in actor.roles and r not in t.signed_roles and r != "COM" for r in t.all_roles)
        # the assigned role completes the task; its co-roles only a confirmation (C) — as tasks.complete_task decides
        completing = {t.role} | (set(t.co_roles) if t.nature == "C" else set()) if t.role != ANY_PARTY else set(actor.roles)
        t.can_complete = (t.can_act and not t.joint and not t.request_type_code and not t.milestone_codes
                          and not t.document_type_code and t.nature in ("C", "R", "D") and bool(completing & (set(actor.roles) - {"COM"})))
        # a co-role that neither completes nor signs the task takes part by countersigning it once it is done (v1.8)
        t.follows = (t.can_act and not t.joint and not t.can_complete and t.role not in actor.roles and t.role != ANY_PARTY
                     and not t.request_type_code and not t.milestone_codes and not t.document_type_code)
        t.countersigned = sorted({s.role for s in t.signatures.all() if s.kind == "COUNTERSIGNED"})
        t.contested = sorted({s.role for s in t.signatures.all() if s.kind == "CONTESTED"})
        answered = set(t.countersigned) | set(t.contested)
        t.can_countersign = (can_act_here and t.status == TaskStatus.DONE and not t.joint and not call.is_terminal_state
                             and bool((set(t.co_roles) - {t.completed_role} - answered) & set(actor.roles)))
        t.can_na = can_act_here and t.status == TaskStatus.PENDING and bool(task_svc.na_roles(t) & set(actor.roles)) \
            and not call.is_terminal_state
        # how the task is carried out, right here (v1.5, EXG-R-01): the document to upload, the request to file or
        # to decide, the milestone to record, the confirmation to give
        t.execute = _execution(call, actor, t) if t.can_act and not call.is_terminal_state else None
        key = t.template_code or _("Ad hoc")
        groups.setdefault(key, []).append(t)
    task_roles = sorted({r for t in tasks for r in (t.role, *t.co_roles) if r and r != ANY_PARTY})
    return {"task_groups": groups, "only_mine": only_mine, "can_act_tasks": can_act_here, "task_roles": task_roles,
            "cause_list": InterruptionCause.objects.filter(port=call.port, is_active=True).order_by("order")}


def _execution(call, actor, t) -> dict | None:
    """What the tasks tab offers in line to carry a pending task out — or, to a role that takes part without carrying
    it out, who does and what is left to it (v1.8)."""
    mine = set(actor.roles)
    # only a co-role of a task carried out by another countersigns it once done (task_countersign) — not a party that
    # sees an « any party » task, nor a role of a joint task, which signs it instead
    cosigns = not t.joint and bool(mine & set(t.co_roles))
    if t.document_type_code:
        dtype = DocumentType.objects.filter(port=call.port, code=t.document_type_code, is_active=True).first()
        if dtype is None:
            return None
        forms = [f for f in form_svc.available(call, actor) if f.document_type == dtype.code]
        allowed = set(dtype.issuer_roles or []) or rights.roles_with("C", "document")
        if t.role != ANY_PARTY:
            allowed &= {t.role, *t.co_roles}
        can_upload = not dtype.generated and bool(mine & allowed)
        statement = dtype.code == "SOF" and "AGE" in mine
        if forms or can_upload or statement:
            return {"kind": "document", "type": dtype, "generated": dtype.generated, "forms": forms, "can_upload": can_upload,
                    "statement": statement}
        to_sign = [d for d in rights.visible_documents(actor, call) if d.type_id == dtype.pk and d.status == "ISSUED"
                   and (set(d.required_signers) - {s.role for s in d.signatures.all()}) & mine]
        return {"kind": "document_follow", "type": dtype, "by": sorted(allowed - mine) or [t.role],
                "signs": bool(mine & set(dtype.signer_roles or [])), "to_sign": to_sign, "cosigns": cosigns}
    if t.request_type_code:
        rtype = RequestType.objects.filter(port=call.port, code=t.request_type_code, is_active=True).first()
        if rtype is None:
            return None
        if t.request_side == "decide" and rtype.executor_role and rtype.executor_role in mine and not set(rtype.decision_roles) & mine:
            orders = [r for r in call.requests.filter(type=rtype, status__in=[*req_svc.OPEN_ORDER_STATUSES, "SCHEDULED"]).order_by("-pk")
                      if rights.request_visible(actor, r)]
            return {"kind": "order", "type": rtype, "orders": orders}
        if t.request_side == "decide":
            if not set(rtype.decision_roles) & mine:
                return {"kind": "follow", "by": sorted(rtype.decision_roles) or [t.role], "cosigns": cosigns}
            pending = [r for r in call.requests.filter(type=rtype, status__in=["SUBMITTED", "UNDER_REVIEW", "INFO_REQUIRED"]).order_by("-pk")
                       if rights.request_visible(actor, r)]
            return {"kind": "decide", "type": rtype, "requests": pending}
        if not set(rtype.requester_roles) & mine:
            return {"kind": "follow", "by": sorted(rtype.requester_roles) or [t.role], "cosigns": cosigns}
        # from the announcement's answers (v1.6) — which a provider does not read, like the product and the quantity
        prefill = intake_svc.prefill_for_request(call, rtype) if rights.can_see_full_call(actor) else {}
        fields = [{**intake_svc.field_view(f), "value": prefill.get(f.get("key"), "")}
                  for f in (rtype.form_schema or []) if isinstance(f, dict) and f.get("key")]
        return {"kind": "request", "type": rtype, "fields": fields, "prefilled": bool(prefill), "idprefix": f"xr{t.pk}_"}
    if t.milestone_codes:
        types = list(MilestoneType.objects.filter(port=call.port, code__in=t.milestone_codes, is_active=True).order_by("order"))
        recorded = set(call.milestones.filter(is_conflict=False).values_list("type__code", flat=True))
        can_record = any(m.emitter_role in mine or m.emitter_role == "ORIGIN" for m in types)
        # recorded by another role: this one follows it, and countersigns the milestone when it is one of its
        # countersigners — otherwise the task itself, once done (v1.8)
        by = sorted({m.emitter_role for m in types if m.emitter_role not in ("ORIGIN", *mine)})
        countersigns = any(mine & set(m.countersigner_roles or []) for m in types)
        return {"kind": "milestone", "types": [m for m in types if m.code not in recorded] or types, "can_record": can_record,
                "by": by, "countersigns": countersigns, "cosigns": cosigns}
    if t.green_light:
        return {"kind": "green"}
    return {"kind": "confirm"}


def _tab_milestones(request, call, actor):
    items = list(rights.visible_milestones(actor, call).prefetch_related("signatures"))
    # a terminal or provider that does not speak for the shore side neither countersigns nor contests in its name
    answering = set(actor.roles) - {r for r in rights.SHORE_ROLES
                                    if r in actor.roles and not rights.speaks_for_shore(actor, r, call)}
    rows = []
    for m in items:
        states = ms_svc.state_by_role(m)
        rows.append({"m": m, "states": states, "overall": ms_svc.overall_state(m),
                     "can_countersign": any(r in answering and states.get(r) == "PENDING" for r in m.countersigner_roles),
                     "can_contest": bool(answering & ((set(m.type.contester_roles) | {"AGE", "NAV", "TER", "CAP", "APO", "SVC", "ADM", "SUR", "INS", "COM"}
                                                              if "*" in m.type.contester_roles else set(m.type.contester_roles))
                                                             | set(m.countersigner_roles))) and m.emitter_role not in actor.roles})
    types = []
    for t in MilestoneType.objects.filter(port=call.port, is_active=True).exclude(emitter_role=MilestoneType.SYSTEM).order_by("order"):
        if t.emitter_role == MilestoneType.ORIGIN:
            if set(actor.roles) & set(ms_svc.ORIGIN_ROLES) and not actor.has("COM"):
                types.append(t)
        elif t.emitter_role in actor.roles and t.field_entry:
            types.append(t)
    open_stops = [r["m"] for r in rows if r["m"].type.code == "INTERRUPTION_START"
                  and not any(x["m"].related_id == r["m"].pk and x["m"].type.code == "INTERRUPTION_END" for x in rows)]
    labels = dict(CountersignState.choices)
    return {"milestone_rows": rows, "recordable": types, "open_stops": open_stops,
            "milestone_states": [(s, labels[s]) for s in CountersignState.values if any(r["overall"] == s for r in rows)],
            "milestone_roles": sorted({r["m"].emitter_role for r in rows if r["m"].emitter_role}),
            "causes": InterruptionCause.objects.filter(port=call.port, is_active=True)}


def _tab_requests(request, call, actor):
    visible = rights.visible_requests(actor, call)
    for r in visible:
        r.reason_visible = bool(r.decision_reason) and rights.can_see_refusal_reason(actor, r)
        r.can_decide = r.status in ("SUBMITTED", "UNDER_REVIEW") and bool(set(r.type.decision_roles) & set(actor.roles)) \
            and r.requester_role not in actor.roles
        provider_ok = not r.type.executor_role or (actor.org is not None and r.provider_org_id == actor.org.pk) \
            or (r.provider_org_id is None and len(req_svc.provider_candidates(call, r.type)) == 1)
        r.can_execute = bool(r.type.executor_role in actor.roles) and provider_ok and r.status in (
            ("SUBMITTED", "APPROVED", "APPROVED_COND", "SCHEDULED") if not r.type.decision_roles else ("APPROVED", "APPROVED_COND", "SCHEDULED"))
        own = rights.acts_for(actor, r.requester_role, r.requester_org_id)
        r.provider_choices = req_svc.provider_candidates(call, r.type) if r.type.executor_role else []
        r.can_assign_provider = own and r.type.executor_role and r.provider_org_id is None \
            and r.status in req_svc.OPEN_ORDER_STATUSES and len(r.provider_choices) > 1 and not call.is_terminal_state
        r.can_cancel = own and r.status in ("CREATED", "SUBMITTED", "INFO_REQUIRED")
        r.can_resubmit = own and r.status == "INFO_REQUIRED"
        try:
            r.auth = r.authorization
        except Exception:
            r.auth = None
    creatable = [t for t in RequestType.objects.filter(port=call.port, is_active=True) if set(t.requester_roles) & set(actor.roles)]
    selected = next((t for t in creatable if t.code == request.GET.get("type")), None)
    fields, prefill = [], {}
    if selected:
        prefill = intake_svc.prefill_for_request(call, selected) if rights.can_see_full_call(actor) else {}  # (v1.6)
        for f in selected.form_schema or []:
            fields.append({**intake_svc.field_view(f), "value": prefill.get(f.get("key"), "")})
    providers = req_svc.provider_candidates(call, selected) if selected and selected.executor_role else []
    met = {r.status for r in visible}
    return {"requests": visible, "creatable": creatable, "selected_type": selected, "form_fields": fields, "prefilled": bool(prefill),
            "request_statuses": [(value, label) for value, label in RequestStatus.choices if value in met],
            "providers": providers if len(providers) > 1 else [],
            "berths": Berth.objects.filter(port=call.port, is_active=True, kind=call.requested_berth_kind),
            "strong": mfa.session_is_strong(request)}


def _tab_documents(request, call, actor):
    docs = rights.visible_documents(actor, call)
    my_forms = form_svc.available(call, actor)
    can_file_forms = rights.can_act_in(actor, call, "documents") and not call.is_terminal_state
    for d in docs:
        # a form its issuer filed (on line or as it stood) is edited on line: the next version (v1.8)
        d.edit_form = next((f.code for f in my_forms if d.generated and d.title.startswith(f"{f.title[0]} / {f.title[1]} — ")), None) \
            if can_file_forms and d.status in ("ISSUED", "SIGNED") and rights.is_document_issuer(actor, d) else None
        signed = {s.role for s in d.signatures.all()}
        d.can_sign = d.status == "ISSUED" and any(r in actor.roles and r not in signed for r in d.required_signers)
        d.can_replace = rights.is_document_issuer(actor, d) and d.status in ("ISSUED", "SIGNED") and not d.generated \
            and not call.is_terminal_state
        # its issuer withdraws a document filed by mistake, with the reason, traced (v1.8)
        d.can_cancel = rights.is_document_issuer(actor, d) and d.status in ("DRAFT", "ISSUED", "SIGNED") \
            and not call.is_terminal_state and rights.can_act_in(actor, call, "documents")
    types = [t for t in DocumentType.objects.filter(port=call.port, is_active=True, generated=False)
             if set(t.issuer_roles or rights.roles_with("C", "document")) & set(actor.roles)]
    my_doc_tasks = [t for t in call.tasks.filter(status=TaskStatus.PENDING).exclude(document_type_code="")
                    if t.role in actor.roles or set(t.co_roles) & set(actor.roles)]
    met = {d.status for d in docs}
    return {"documents": docs, "doc_types": types, "doc_tasks": my_doc_tasks, "forms": my_forms,
            "doc_statuses": [(value, label) for value, label in DocumentStatus.choices if value in met],
            "issuer_roles": sorted({d.issuer_role for d in docs if d.issuer_role}),
            "preselect_task": request.GET.get("task"), "preselect_type": request.GET.get("type"),
            # the documents asked for at the announcement or afterwards, beyond the templates (v1.5, EXG-R-06)
            "expected_tasks": list(call.tasks.filter(requested_at_creation=True).order_by("order")),
            "optional_doc_types": DocumentType.objects.filter(port=call.port, is_active=True, generated=False).exclude(code="OTHER").order_by("label_fr")
            if actor.has("AGE", "CAP") else [], "doc_roles": DOC_ROLES}


def _tab_measurements(request, call, actor):
    quantities = rights.measurements_visible(actor) or actor.has("NAV", "TER", "INS")
    pumping_visible = rights.can_read_report(actor, "PUMPING_LOG") or actor.has("NAV", "TER")
    if not quantities and not pumping_visible:
        return {"measurements_hidden": True}
    rows = []
    my_side = "SHIP" if actor.has("NAV") else ("SHORE" if actor.has("TER") and rights.speaks_for_shore(actor, "TER", call) else "")
    if quantities:
        for m in call.measurements.all():
            totals = meas_svc.tank_totals(m, actor)
            for side in ("SHIP", "SHORE"):
                for r in totals[side]["readings"]:
                    r.review = r.latest_review()
                    r.can_review = actor.has("INS") and r.state == "PENDING" and not call.is_terminal_state
                    r.can_correct = my_side == side and r.state != "VALIDATED" and not call.is_terminal_state
            rows.append({"m": m, "values": m.current_values(), "differences": m.differences(), "tanks": totals,
                         "declared": {p: v.value for p, v in m.current_values().items()}})
    my_parties = [p for p, role in (("SHIP", "NAV"), ("SHORE", "TER"), ("SURVEYOR", "INS")) if role in actor.roles]
    summary = meas_svc.pumping_summary(call) if pumping_visible else None
    my_sheets = [sh for sh in call.pumping_sheets.filter(side=my_side, closed_at__isnull=True)] if my_side else []
    return {"measure_rows": rows, "my_parties": my_parties, "my_side": my_side,
            "tank_sides": [("SHIP", _("Ship tanks")), ("SHORE", _("Shore tanks"))],
            "pumping": call.pumping_log.select_related("sheet") if pumping_visible else [],
            "pumping_rows": meas_svc.compare_sides(call) if pumping_visible else [], "pumping_summary": summary,
            "pumping_visible": pumping_visible, "quantities_visible": quantities, "my_sheets": my_sheets,
            "tolerance": call.port.quantity_tolerance_pct,
            "kinds": Measurement.Kind.choices, "parties_labels": dict(MeasurementParty.choices),
            "units": QUANTITY_UNITS, "counterpart": pick(*meas_svc.counterpart_label(call)),
            "can_open": actor.has("INS", "TER", "NAV") and not call.is_terminal_state,
            "can_pump": bool(my_side) and meas_svc.can_keep_log(actor, call) and not call.is_terminal_state,
            "can_read_tanks": bool(my_side) and not call.is_terminal_state,
            "can_contest": bool(set(actor.roles) & disputes.OPENING_ROLES) and not call.is_terminal_state,
            "contest_counterparts": [r for r in ("NAV", "TER", "INS", "AGE") if r not in actor.roles]}


def _tab_disputes(request, call, actor):
    items = [d for d in call.disputes.all() if rights.dispute_header_visible(actor, d)]
    for d in items:
        d.content_visible = rights.dispute_content_visible(actor, d)
        opener = rights.is_dispute_opener(actor, d)
        unresolved = d.status in ("OPEN", "ANSWERED") and call.status not in ("CLOSED", "ARCHIVED")
        d.can_respond = unresolved and (rights.is_dispute_counterpart(actor, d) or (d.status == "ANSWERED" and opener))
        d.can_close = unresolved and (opener or actor.has("CAP"))
        d.close_agreement = opener  # the harbour master records a closure without agreement only
    return {"disputes": items, "can_open_dispute": bool(set(actor.roles) & disputes.OPENING_ROLES)
            and not call.is_terminal_state}


def _tab_threads(request, call, actor):
    threads = [t for t in call.threads.prefetch_related("messages") if rights.thread_visible(actor, t)]
    return {"threads": threads, "all_roles": [(r, role_label(r)) for r in ALL_ROLES if r not in actor.roles],
            "can_write": bool(set(actor.roles) & correspondence.WRITERS)}


def _tab_journal(request, call, actor):
    entries = [e for e in call.journal.order_by("-seq")[:400] if journal.entry_visible(e, actor)]
    audit = []
    if rights.can_read_audit(actor):
        from .models import AuditEntry

        audit = AuditEntry.objects.filter(call=call).order_by("-seq")[:200]
    chain = journal.verify_chain(call.port) if actor.has("CAP", "DIR") else None
    return {"entries": entries, "audit": audit, "chain": chain,
            "journal_roles": sorted({e.actor_role for e in entries if e.actor_role}),
            "audit_actions": sorted({a.action for a in audit})}


def _tab_parties(request, call, actor):
    can_manage = actor.has("AGE", "CAP")
    orgs = Organization.objects.filter(port=call.port, is_active=True).order_by("name") if can_manage else []
    parties = list(call.parties.select_related("organization").order_by("role", "created_at"))
    shore = {role: rights.shore_org_id(call, role) for role in rights.SHORE_ROLES}
    holders = {role: {p.organization_id for p in parties if p.role == role and p.revoked_at is None}
               for role in rights.SHORE_ROLES}
    principal = rights.is_principal_agent(actor, call)
    for p in parties:  # same rule as calls.revoke_party: the agency revokes only the parties it invited
        p.can_revoke = p.revoked_at is None and (actor.has("CAP") or (
            actor.has("AGE") and not p.is_default and p.role in call_svc.AGENCY_INVITABLE_ROLES))
        # the principal agent (or the harbour master) sets the access of the parties it invited (v1.5)
        p.can_set_access = p.revoked_at is None and not p.is_default and not p.is_principal and (principal or actor.has("CAP")) \
            and not call.is_terminal_state
        p.principal = p.is_principal
        several = p.role in holders and len(holders[p.role]) > 1
        p.shore = several and p.revoked_at is None and shore.get(p.role) == p.organization_id
        p.can_designate = several and not p.shore and p.revoked_at is None and can_manage \
            and not call.is_terminal_state
    links = list(call.master_links.select_related("organization")) if can_manage else []
    return {"all_parties": parties,
            "master_links": [lk for lk in links if lk.role == "NAV"],
            "party_links": [lk for lk in links if lk.role != "NAV"],
            "linkable": [p for p in parties if p.revoked_at is None and p.role in call_svc.LINK_ROLES] if can_manage else [],
            "orgs": orgs, "invitable": sorted(call_svc.AGENCY_INVITABLE_ROLES) if actor.has("AGE") and not actor.has("CAP") else list(ALL_ROLES),
            "party_kinds": {role: kinds_for_role(role) for role in ALL_ROLES},
            "scope_labels": SCOPE_LABELS, "access_presets": ACCESS_PRESETS, "is_principal": principal,
            "new_link": request.session.pop("fluxaa_new_master_link", None)}


TAB_BUILDERS = {
    "apercu": _tab_overview, "taches": _tab_tasks, "jalons": _tab_milestones, "demandes": _tab_requests,
    "documents": _tab_documents, "mesures": _tab_measurements, "contestations": _tab_disputes, "echanges": _tab_threads,
    "journal": _tab_journal, "parties": _tab_parties,
}


# ============================================================================ actions
# The part of the file each action belongs to: a partial access acts in its tabs only, a reading access never
# acts (FLX-CDC-002 v1.5, EXG-R-04). Actions outside this map belong to the overview.
ACTION_SCOPES = {
    "party_add": "parties", "party_shore": "parties", "party_revoke": "parties", "party_link": "parties", "party_access": "parties",
    "master_link": "parties", "master_revoke": "parties", "link_revoke": "parties", "remind": "apercu",
    "task_complete": "taches", "task_sign": "taches", "task_na": "taches", "task_countersign": "taches", "task_adhoc": "taches",
    "green_withdraw": "apercu", "documents_request": "documents",
    "milestone": "jalons", "countersign": "jalons",
    "request_create": "demandes", "request_provider": "demandes", "request_review": "demandes", "request_decide": "demandes",
    "request_schedule": "demandes", "request_execute": "demandes", "request_cancel": "demandes", "request_submit": "demandes",
    "document_upload": "documents", "document_sign": "documents", "document_cancel": "documents", "statement": "documents",
    "form_issue": "documents",
    "measurement_open": "mesures", "measurement_value": "mesures", "pumping": "mesures", "sheet_open": "mesures",
    "sheet_close": "mesures", "tank_reading": "mesures", "tank_review": "mesures",
    "draught_declare": "apercu", "checklist_open": "apercu", "checklist_answer": "apercu", "checklist_sign": "apercu", "checklist_cancel": "apercu",
    "dispute_open": "contestations", "dispute_respond": "contestations", "dispute_close": "contestations",
    "thread_create": "echanges", "thread_post": "echanges",
}


@require_POST
@account_or_master
@web_action
def call_action(request, pk, action):
    call, actor = resolve(request, pk)
    data = request.POST
    back = back_url(request) if data.get("back") else call_url(call)
    done = _("Recorded.")
    rights.require_act(actor, call, ACTION_SCOPES.get(action, "apercu"))

    def task():
        t = Task.objects.filter(call=call, pk=pk_of(data.get("task_id"))).first()
        if t is None or not rights.task_visible(actor, t):
            raise NotVisible()
        return t

    def obj(model, key):
        o = model.objects.filter(call=call, pk=data.get(key)).first()
        if o is None:
            raise NotVisible()
        return o

    def visible_document():
        d = obj(Document, "document_id")
        if not rights.document_visible(actor, d):
            raise NotVisible()
        return d

    if action == "declare":
        call_svc.declare_call(call, actor)
        done = _("Call declared: every party has been notified and the green light requested.")
    elif action == "estimates":
        call_svc.update_estimates(call, actor, reason=data.get("reason", ""),
                                  **{f: parse_local(data.get(f)) for f in call_svc.ESTIMATE_FIELDS if data.get(f)})
        done = _("Times revised: deadlines recomputed.")
    elif action == "cancel":
        call_svc.cancel_call(call, actor, data.get("reason", ""))
    elif action == "stage_add":
        berth = Berth.objects.filter(port=call.port, pk=pk_of(data.get("berth"))).first() if data.get("berth") else None
        stage = stage_svc.add_stage(call, actor, berth_kind=data.get("berth_kind", ""), operations=data.getlist("operations"),
                                    berth=berth, planned_from=parse_local(data.get("planned_from")),
                                    planned_to=parse_local(data.get("planned_to")), reason=data.get("reason", ""))
        done = _("Stage %(n)d planned: its tasks have been created for every party.") % {"n": stage.order}
    elif action == "stage_cancel":
        stage = call.stages.filter(pk=pk_of(data.get("stage_id"))).first()
        if stage is None:
            raise NotVisible()
        stage_svc.cancel_stage(call, actor, stage, data.get("reason", ""))
    elif action == "close_request":
        call_svc.confirm_closure(call, actor)
        done = _("Closure requested from the harbour master.")
    elif action == "close":
        call_svc.close_call(call, actor)
        done = _("Call closed.")
    elif action == "archive":
        call_svc.archive_call(call, actor)
    elif action == "link":
        wanted = (data.get("partner") or "").strip().upper()
        partner = PortCall.objects.filter(port=call.port, reference=wanted).first() if wanted else None
        if partner is None and wanted.isdigit():
            partner = PortCall.objects.filter(port=call.port, pk=int(wanted)).first()
        if partner is None:
            raise NotVisible()
        call_svc.link_partner(call, actor, partner, data.get("link_kind", "STS"))
    elif action == "party_add":
        if data.get("organization") == "new" or (not data.get("organization") and data.get("party_name")):
            org = call_svc.register_organization(actor, name=data.get("party_name", ""), role=data.get("role", ""),
                                                 kind=data.get("party_kind", ""), email=data.get("party_email", ""),
                                                 phone=data.get("party_phone", ""))
        else:
            org = Organization.objects.filter(port=call.port, pk=pk_of(data.get("organization"))).first()
            if org is None:
                raise NotVisible()
        access, scopes = parse_access(data.get("access", "FULL"))
        call_svc.add_party(call, actor, org, data.get("role", ""), access=access, scopes=scopes)
    elif action == "party_shore":
        party = call.parties.filter(pk=pk_of(data.get("party_id"))).first()
        if party is None:
            raise NotVisible()
        call_svc.designate_shore_side(call, actor, party)
        done = _("Shore side designated.")
    elif action == "party_revoke":
        party = call.parties.filter(pk=pk_of(data.get("party_id"))).first()
        if party is None:
            raise NotVisible()
        call_svc.revoke_party(call, actor, party, data.get("reason", ""))
    elif action == "party_access":
        party = call.parties.filter(pk=pk_of(data.get("party_id"))).first()
        if party is None:
            raise NotVisible()
        access = data.get("access", "FULL")
        call_svc.set_party_access(call, actor, party, access, data.getlist("scopes"))
        done = _("Access of %(org)s set: %(access)s.") % {"org": party.organization, "access": CallParty.Access(access).label}
        back = call_url(call, "parties")
    elif action == "renew":
        new = call_svc.renew_call(call, actor)
        messages.success(request, _("Announcement made again: new call %(ref)s created as a draft (validity %(days)d days).")
                         % {"ref": new.reference, "days": new.validity_days})
        return redirect(call_url(new))
    elif action == "green_withdraw":
        task_svc.withdraw_green_light(task(), actor, data.get("reason", ""))
        done = _("Green light withdrawn: everyone concerned has been told.")
        back = call_url(call) + "#feux-verts"
    elif action == "documents_request":
        custom = [row for row in custom_doc_rows(data) if row["label"]]
        created = task_svc.request_documents(call, actor, document_types=data.getlist("expected_documents"),
                                             custom=[{"label": r["label"], "role": r["role"], "hours_before_eta": r["hours"]} for r in custom])
        done = _("%(n)d document(s) now expected on the call.") % {"n": len(created)}
        back = call_url(call, "documents")
    elif action == "master_link":
        link, token, code = call_svc.issue_master_link(call, actor, master_name=data.get("master_name", ""),
                                                       channel=data.get("channel", "EMAIL"), note=data.get("note", ""),
                                                       vessel_position=data.get("vessel_position", "OWN"),
                                                       send_to=data.get("send_to", ""))
        url = f"{settings.SITE_URL}{reverse('registry:master_token', args=[token])}"
        request.session["fluxaa_new_master_link"] = {"url": url, "code": code, "name": link.master_name,
                                                     "qr": mfa.svg_data_uri(mfa.qr_svg(url))}
        done = _("Access issued: hand the link or the code to the master now — they will not be shown again.")
        if link.sent_to:
            done = _("Access issued and e-mailed to %(email)s with the list of what the port expects from the master; "
                     "the link and the code are shown once below.") % {"email": link.sent_to}
        back = call_url(call, "parties")
    elif action == "remind":
        reached = preparation.remind(call, actor, task())
        done = _("Reminder sent (%(n)d recipient(s)) and recorded in the journal.") % {"n": reached}
    elif action == "party_link":
        party = call.parties.filter(pk=pk_of(data.get("party_id")), revoked_at__isnull=True).select_related("organization").first()
        if party is None:
            raise NotVisible()
        link, token, code = call_svc.issue_party_link(call, actor, party=party, holder_name=data.get("holder_name", ""),
                                                      channel=data.get("channel", "EMAIL"), note=data.get("note", ""))
        url = f"{settings.SITE_URL}{reverse('registry:master_token', args=[token])}"
        request.session["fluxaa_new_master_link"] = {
            "url": url, "code": code, "qr": mfa.svg_data_uri(mfa.qr_svg(url)),
            "name": f"{link.master_name or party.organization.name} — {role_label(party.role)}"}
        done = _("Access issued: hand the link or the code to the party now — they will not be shown again.")
        back = call_url(call, "parties")
    elif action in ("master_revoke", "link_revoke"):
        link = call.master_links.filter(pk=pk_of(data.get("link_id"))).first()
        if link is None:
            raise NotVisible()
        call_svc.revoke_master_link(link, actor, data.get("reason", "") or "—")
    elif action == "task_complete":
        task_svc.complete_task(task(), actor, note=data.get("note", ""))
    elif action == "task_sign":
        task_svc.sign_task(task(), actor, comment=data.get("note", ""))
    elif action == "task_na":
        task_svc.mark_not_applicable(task(), actor, data.get("reason", ""))
    elif action == "task_countersign":
        task_svc.countersign_task(task(), actor, contest=data.get("contest") == "1", comment=data.get("comment", ""))
    elif action == "task_adhoc":
        task_svc.create_ad_hoc_task(call, actor, title_fr=data.get("title_fr", ""), title_en=data.get("title_en", ""),
                                    role=data.get("role", ""), anchor=data.get("anchor", ""),
                                    offset_minutes=int(data.get("offset_hours") or 0) * 60)
    elif action == "milestone":
        related = Milestone.objects.filter(call=call, pk=pk_of(data.get("related_id"))).first() if data.get("related_id") else None
        ms_svc.record_milestone(call, actor, data.get("type", ""), parse_local(data.get("declared_at")) or timezone.now(),
                                cause_code=data.get("cause", ""), cause_reason=data.get("cause_reason", ""),
                                note=data.get("note", ""), related=related,
                                source="PAPER" if data.get("paper") == "1" else "ONLINE")
        done = _("Milestone recorded.")
    elif action == "countersign":
        milestone = obj(Milestone, "milestone_id")
        if not rights.milestone_visible(actor, milestone):
            raise NotVisible()
        ms_svc.countersign_milestone(milestone, actor, contest=data.get("contest") == "1",
                                     comment=data.get("comment", ""))
        done = _("Countersignature recorded.") if data.get("contest") != "1" else _("Contest recorded: a dispute is open.")
    elif action == "request_create":
        rtype = RequestType.objects.filter(port=call.port, code=data.get("type")).first()
        if rtype is None:
            raise NotVisible()
        # a tick box of the request form posts "1" (``_schema_fields.html``); a box written without a value posts "on".
        # From 1.6 to 1.8 only "on" was read: every yes/no ticked on the screen was recorded as "no".
        values = {f["key"]: (data.get(f["key"]) in ("1", "on", "true", "True") if f.get("type") == "boolean" else
                             (parse_local(data.get(f["key"])).isoformat() if f.get("type") == "datetime" and data.get(f["key"]) else data.get(f["key"], "")))
                  for f in rtype.form_schema or []}
        req_svc.create_request(call, actor, rtype.code, values, provider=data.get("provider") or None)
        done = _("Request submitted to the competent authority.")
        back = call_url(call, "demandes")
    elif action == "request_provider":
        req = obj(ServiceRequest, "request_id")
        if not rights.request_visible(actor, req):
            raise NotVisible()
        req_svc.assign_provider(req, actor, data.get("provider") or None)
        done = _("Provider named.")
        back = call_url(call, "demandes")
    elif action in ("request_review", "request_decide", "request_schedule", "request_execute", "request_cancel", "request_submit"):
        req = obj(ServiceRequest, "request_id")
        if not rights.request_visible(actor, req):
            raise NotVisible()
        if action == "request_review":
            req_svc.take_under_review(req, actor)
        elif action == "request_decide":
            berth = Berth.objects.filter(port=call.port, pk=pk_of(data.get("berth"))).first() if data.get("berth") else None
            req_svc.decide_request(req, actor, data.get("decision", ""), reason=data.get("reason", ""),
                                   conditions=data.get("conditions", ""), valid_from=parse_local(data.get("valid_from")),
                                   valid_until=parse_local(data.get("valid_until")), berth=berth)
            done = _("Decision recorded.")
        elif action == "request_schedule":
            req_svc.schedule_request(req, actor, parse_local(data.get("scheduled_for")) or timezone.now())
        elif action == "request_execute":
            req_svc.execute_request(req, actor, note=data.get("note", ""))
        elif action == "request_cancel":
            req_svc.cancel_request(req, actor, data.get("reason", ""))
        elif action == "request_submit":
            req_svc.submit_request(req, actor)
    elif action == "document_upload":
        uploaded = request.FILES.get("file")
        if uploaded is None:
            messages.error(request, _("Choose a file."))
            return redirect(back)
        t = Task.objects.filter(call=call, pk=pk_of(data.get("task_id"))).first() if data.get("task_id") else None
        previous = Document.objects.filter(call=call, pk=pk_of(data.get("previous_id"))).first() if data.get("previous_id") else None
        doc_svc.upload_document(call, actor, data.get("type", ""), uploaded, title=data.get("title", ""),
                                confidentiality=data.get("confidentiality", ""),
                                counterpart_role=data.get("counterpart_role", ""), task=t, previous=previous)
        done = _("Document issued and fingerprinted.")
    elif action == "document_sign":
        doc_svc.sign_document(visible_document(), actor, signature_image=data.get("signature_image", ""), reservation=data.get("reservation", ""))
        done = _("Document signed under reserve: your reservation is recorded with your signature.") if (data.get("reservation") or "").strip() else _("Document signed.")
    elif action == "document_cancel":
        doc_svc.cancel_document(visible_document(), actor, data.get("reason", ""))
    elif action == "statement":
        reports.issue_statement_of_facts(call, actor, remarks=data.get("remarks", ""),
                                         remarks_assisted=data.get("remarks_assisted") == "1")
        done = _("Statement of facts generated from the registry and sent for signature.")
        back = call_url(call, "documents")
    elif action == "form_issue":
        doc = form_svc.issue(call, actor, data.get("code", ""))
        done = _("Form %(title)s filed in the call's documents (version %(version)s).") % {
            "title": doc.display_title, "version": doc.version}
        back = call_url(call, "documents")
    elif action == "measurement_open":
        meas_svc.create_measurement(call, actor, data.get("kind", ""), unit=data.get("unit", "MT"))
    elif action == "measurement_value":
        if not rights.measurements_visible(actor):
            raise NotVisible()
        meas_svc.add_value(obj(Measurement, "measurement_id"), actor, data.get("party", ""), data.get("value"),
                           temperature=data.get("temperature_c"), density=data.get("density"), note=data.get("note", ""))
    elif action == "pumping":
        sheet = PumpingLogSheet.objects.filter(call=call, pk=pk_of(data.get("sheet_id"))).first() if data.get("sheet_id") else None
        meas_svc.add_pumping_entry(call, actor, declared_at=parse_local(data.get("declared_at")) or timezone.now(), sheet=sheet,
                                   tank=data.get("tank", ""), level_mm=data.get("level_mm"), hourly_m3=data.get("hourly_m3"),
                                   cumulative_m3=data.get("cumulative_m3"),
                                   manifold_pressure_bar=data.get("pressure_bar"), flow_rate_m3h=data.get("rate_m3h"),
                                   temperature_c=data.get("temperature_c"), note=data.get("note", ""))
        back = call_url(call, "mesures") + "#pompage"
    elif action == "sheet_open":
        figures = {name: data.get(name) for name in meas_svc.SHEET_FIELDS}
        meas_svc.open_pumping_sheet(call, actor, tank=data.get("tank", ""), product=data.get("product", ""),
                                    estimated_start=parse_local(data.get("estimated_start")),
                                    estimated_completion=parse_local(data.get("estimated_completion")),
                                    note=data.get("note", ""), **figures)
        done = _("Pumping log sheet opened: enter your readings as the transfer goes.")
        back = call_url(call, "mesures") + "#pompage"
    elif action == "sheet_close":
        sheet = PumpingLogSheet.objects.filter(call=call, pk=pk_of(data.get("sheet_id"))).first()
        if sheet is None:
            raise NotVisible()
        meas_svc.close_pumping_sheet(sheet, actor, actual_stop_level_mm=data.get("actual_stop_level_mm"),
                                     final_volume_m3=data.get("final_volume_m3"), note=data.get("note", ""))
        done = _("Sheet completed.")
        back = call_url(call, "mesures") + "#pompage"
    elif action == "tank_reading":
        m = obj(Measurement, "measurement_id")
        supersedes = TankReading.objects.filter(measurement=m, pk=pk_of(data.get("supersedes"))).first() if data.get("supersedes") else None
        figures = {name: data.get(name) for name in meas_svc.TANK_FIELDS}
        meas_svc.add_tank_reading(m, actor, tank=data.get("tank", ""), declared_at=parse_local(data.get("declared_at")),
                                  note=data.get("note", ""), supersedes=supersedes, **figures)
        done = _("Tank reading recorded: it is shown to the other parties once the surveyor has validated it.")
        back = call_url(call, "mesures") + f"#q{m.pk}"
    elif action == "tank_review":
        reading = TankReading.objects.filter(measurement__call=call, pk=pk_of(data.get("reading_id"))).first()
        if reading is None or not rights.tank_reading_visible(actor, reading):
            raise NotVisible()
        validate = data.get("decision") == "validate"
        meas_svc.review_tank_reading(reading, actor, validate=validate, note=data.get("note", ""))
        done = _("Reading validated: it is now visible to every reader of the measurements.") if validate else _("Reading rejected: the party is asked for a corrected reading.")
        back = call_url(call, "mesures") + f"#q{reading.measurement_id}"
    elif action == "checklist_open":
        checklist_svc.open_checklist(call, actor, repeat_interval_h=data.get("repeat_interval_h") or None)
        done = _("Ship/shore safety checklist opened.")
        back = reverse("registry:checklist", args=[call.pk])
    elif action == "checklist_answer":
        record = checklist_svc.current(call)
        if record is None:
            raise NotVisible()
        rows = []
        for code in data.getlist("item_code"):
            rows.append({"item_code": code, "state": data.get(f"state_{code}", ""), "value": data.get(f"value_{code}", ""),
                         "remark": data.get(f"remark_{code}", ""), "repetition": data.get("repetition", 0) or 0})
        recorded = checklist_svc.answer_many(record, actor, rows)
        done = _("%(n)d answer(s) recorded.") % {"n": len(recorded)} if recorded else _("Nothing new to record.")
        back = reverse("registry:checklist", args=[call.pk]) + (f"#{data.get('part')}" if data.get("part") else "")
    elif action == "checklist_sign":
        record = checklist_svc.current(call)
        if record is None:
            raise NotVisible()
        checklist_svc.sign(record, actor, comment=data.get("comment", ""))
        done = _("Checklist signed for your side.")
        back = reverse("registry:checklist", args=[call.pk])
    elif action == "checklist_cancel":
        record = checklist_svc.current(call)
        if record is None:
            raise NotVisible()
        checklist_svc.cancel(record, actor, data.get("reason", ""))
        back = reverse("registry:checklist", args=[call.pk])
    elif action == "dispute_open":
        disputes.open_dispute(call, actor, target_kind=data.get("target_kind", "OTHER"), target_id=data.get("target_id") or None,
                              subject=data.get("subject", ""), statement=data.get("statement", ""),
                              counterpart_role=data.get("counterpart_role", ""))
    elif action == "dispute_respond":
        d = call.disputes.filter(pk=pk_of(data.get("dispute_id"))).first()
        if d is None:
            raise NotVisible()
        disputes.respond(d, actor, data.get("text", ""))
    elif action == "dispute_close":
        d = call.disputes.filter(pk=pk_of(data.get("dispute_id"))).first()
        if d is None:
            raise NotVisible()
        disputes.close(d, actor, agreed=data.get("agreed") == "1", text=data.get("text", ""))
    elif action == "thread_create":
        correspondence.create_thread(call, actor, subject=data.get("subject", ""), participant_roles=data.getlist("participants"),
                                     body=data.get("body", ""), confidentiality=data.get("confidentiality", "N2"))
    elif action == "thread_post":
        t = Thread.objects.filter(call=call, pk=pk_of(data.get("thread_id"))).first()
        if t is None:
            raise NotVisible()
        correspondence.post_message(t, actor, data.get("body", ""))
    elif action == "draught_declare":
        draught_svc.declare(call, actor, condition=data.get("condition", ""), fwd=data.get("fwd"), aft=data.get("aft"),
                            mid=data.get("mid"), displacement=data.get("displacement"), density=data.get("density"),
                            source=data.get("source", ""), note=data.get("note", ""))
    elif action == "secure_deposit":
        from apps.secure import services as n4

        receipt = n4.deposit(call, actor, kind=data.get("kind", ""), payload={
            "guards": data.get("guards", ""), "company": data.get("company", ""), "embark": data.get("embark", ""),
            "disembark": data.get("disembark", ""), "escort": data.get("escort", ""), "details": data.get("details", "")},
            request=request)
        messages.success(request, _("Filed in the security space. Receipt: %(r)s — keep it: this request will not appear "
                                    "anywhere else in the call.") % {"r": receipt})
        return redirect(call_url(call))
    else:
        raise Http404
    messages.success(request, done)
    return redirect(back)


# ============================================================================ documents, exports, reports
@account_or_master
def document_download(request, pk, doc_id):
    call, actor = resolve(request, pk)
    doc = Document.objects.filter(call=call, pk=doc_id).select_related("type").first()
    if doc is None or not rights.document_visible(actor, doc):
        raise Http404
    journal.audit(port=call.port, call=call, user=actor.user, master=actor.master, action="download", obj=doc, request=request)
    # Shown in the browser: PDF and images recognised from their content, and the HTML documents the platform
    # generates itself (statement of facts). A file sent by a party is never rendered as a page of this site.
    html_generated = doc.mime_type == "text/html" and doc.generated
    inline = request.GET.get("inline") == "1" and (doc.mime_type in doc_svc.SNIFFED_TYPES or html_generated)
    response = FileResponse(doc.file.open("rb"), as_attachment=not inline, filename=doc.original_name,
                            content_type=doc.mime_type if inline else "application/octet-stream")
    response["Content-Security-Policy"] = ("sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:; "
                                           "form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
    if doc.mime_type == "application/pdf" and inline:
        del response["Content-Security-Policy"]  # the browser's PDF viewer does not run in a sandboxed document
    return response


@login_required
def export_call(request, pk):
    call, actor = resolve(request, pk)
    try:
        payload = exports.export_call(call, actor, request=request)
    except RegistryError as exc:
        messages.error(request, exc.message)
        return redirect(call_url(call))
    response = HttpResponse(payload, content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="{call.reference}.zip"'
    return response


@account_or_master
def statement_preview(request, pk):
    call, actor = resolve(request, pk)
    if not rights.can_see_full_call(actor):
        raise Http404
    journal.audit(port=call.port, call=call, user=actor.user, master=actor.master, action="view", obj=call,
                  object_kind="statement", request=request)
    response = HttpResponse(reports.render_statement(call))
    return response


@account_or_master
def form_list(request, pk):
    """The standard forms of the call, in one structure: what the registry knows is pre-filled, the rest is left
    to the people who complete and sign the paper (docs/FORMULAIRES.md)."""
    call, actor = resolve(request, pk)
    forms = form_svc.available(call, actor)
    filed, mine = {}, {}
    for doc in rights.visible_documents(actor, call):
        if doc.generated and doc.status in ("ISSUED", "SIGNED"):
            title = doc.title.rsplit(" — ", 1)[0]
            filed.setdefault(title, doc)  # one generated document per form title (the reference last)
            if rights.is_document_issuer(actor, doc):
                mine.setdefault(title, doc)  # this party's own, which it edits as the next version (v1.8)
    groups = [(code, label, [{"form": f, "filed": filed.get(f"{f.title[0]} / {f.title[1]}"), "mine": mine.get(f"{f.title[0]} / {f.title[1]}")}
                             for f in members])
              for code, label, members in form_svc.grouped(forms)]
    others = form_svc.grouped([f for f in form_svc.for_call(call) if f not in forms])
    journal.audit(port=call.port, call=call, user=actor.user, master=actor.master, action="view", obj=call,
                  object_kind="forms", request=request)
    return render(request, "registry/forms.html", {"call": call, "actor": actor, "groups": groups, "count": len(forms),
                                                   "others": others, "others_count": sum(len(m) for _c, _l, m in others),
                                                   # a party without the right to act on the documents previews, but does not file (v1.5)
                                                   "can_issue": rights.can_act_in(actor, call, "documents")})


@account_or_master
def form_preview(request, pk, code):
    """The form as it would be filed, to read or print: as the registry gives it, or — ``?draft=1`` — with what the
    person has typed in its draft (v1.10)."""
    from apps.registry.services.forms import fill

    call, actor = resolve(request, pk)
    form = form_svc.FORMS.get(code)
    if form is None or form not in form_svc.available(call, actor):
        raise Http404
    journal.audit(port=call.port, call=call, user=actor.user, master=actor.master, action="view", obj=call,
                  object_kind=f"form:{code}", request=request)
    values, roles = None, sorted(set(actor.roles) & form.roles)
    if request.GET.get("draft"):
        entry = fill.current(call, actor, code)
        values = dict(entry.values) if entry else fill.starting_values(call, actor, code)[0]
    return HttpResponse(form_svc.render(call, code, actor, values=values, policy=fill.policy_of(call, actor, code),
                                        issuer_role=roles[0] if roles else ""))


def _form_registry(call, actor, form) -> dict:
    """What this person may record in the registry without leaving the form (v1.10): an event of the time sheet, a
    reading of the pumping log, a tank of the gauging report. The registry keeps its own rules — who emits what,
    hold points, countersignatures, the surveyor's validation: the form only brings the entry beside the document."""
    out = {}
    if call.is_terminal_state or not form.registry_entry:
        return out
    if "milestone" in form.registry_entry and rights.can_act_in(actor, call, "jalons"):
        types = []
        for t in MilestoneType.objects.filter(port=call.port, is_active=True).exclude(emitter_role=MilestoneType.SYSTEM).order_by("order"):
            if t.emitter_role == MilestoneType.ORIGIN:
                if set(actor.roles) & set(ms_svc.ORIGIN_ROLES) and not actor.has("COM"):
                    types.append(t)
            elif t.emitter_role in actor.roles and t.field_entry:
                types.append(t)
        if types:
            starts = list(rights.visible_milestones(actor, call).filter(type__code="INTERRUPTION_START"))
            ended = set(call.milestones.filter(type__code="INTERRUPTION_END").values_list("related_id", flat=True))
            out["milestone"] = {"types": types, "causes": InterruptionCause.objects.filter(port=call.port, is_active=True),
                                "open_stops": [m for m in starts if m.pk not in ended]}
    side = "SHIP" if actor.has("NAV") else ("SHORE" if actor.has("TER") and rights.speaks_for_shore(actor, "TER", call) else "")
    if side and rights.can_act_in(actor, call, "mesures"):
        if "pumping" in form.registry_entry:
            out["pumping"] = {"side": side, "sheets": list(call.pumping_sheets.filter(side=side, closed_at__isnull=True))}
        if "tank" in form.registry_entry and rights.measurements_visible(actor):
            measurements = list(call.measurements.all().order_by("created_at"))
            if measurements:
                out["tank"] = {"side": side, "measurements": measurements}
    return out


def _record_from_form(request, call, actor, what: str) -> str:
    """Record in the registry the fact typed in the entry panel of a form (fields ``reg_…``). Returns the message."""
    data = request.POST
    if what == "milestone":
        rights.require_act(actor, call, "jalons")
        related = Milestone.objects.filter(call=call, pk=pk_of(data.get("reg_related"))).first() if data.get("reg_related") else None
        ms_svc.record_milestone(call, actor, data.get("reg_type", ""), parse_local(data.get("reg_at")) or timezone.now(),
                                cause_code=data.get("reg_cause", ""), cause_reason=data.get("reg_cause_reason", ""),
                                note=data.get("reg_note", ""), related=related)
        return _("Event recorded in the registry: it now stands in the form, and the parties concerned are asked to countersign it.")
    rights.require_act(actor, call, "mesures")
    if what == "pumping":
        sheet = PumpingLogSheet.objects.filter(call=call, pk=pk_of(data.get("reg_sheet"))).first() if data.get("reg_sheet") else None
        meas_svc.add_pumping_entry(call, actor, declared_at=parse_local(data.get("reg_at")) or timezone.now(), sheet=sheet,
                                   level_mm=data.get("reg_level_mm"), hourly_m3=data.get("reg_hourly_m3"),
                                   cumulative_m3=data.get("reg_cumulative_m3"), manifold_pressure_bar=data.get("reg_pressure_bar"),
                                   flow_rate_m3h=data.get("reg_rate_m3h"), temperature_c=data.get("reg_temperature_c"),
                                   note=data.get("reg_note", ""))
        return _("Reading recorded in the pumping log of the registry: it now stands in the form.")
    if what == "tank":
        if not rights.measurements_visible(actor):
            raise NotVisible()
        measurement = Measurement.objects.filter(call=call, pk=pk_of(data.get("reg_measurement"))).first()
        if measurement is None:
            raise NotVisible()
        figures = {name: data.get(f"reg_{name}") for name in meas_svc.TANK_FIELDS}
        meas_svc.add_tank_reading(measurement, actor, tank=data.get("reg_tank", ""), declared_at=parse_local(data.get("reg_at")),
                                  note=data.get("reg_note", ""), **figures)
        return _("Tank reading recorded in the registry: it stands in the form once the surveyor has validated it.")
    raise RuleViolation(_("Nothing to record."))


ABILITY_LABELS = [
    ("texts", gettext_lazy("rewrite, remove or add paragraphs")), ("rows", gettext_lazy("add rows to the tables")),
    ("items", gettext_lazy("add checks or tests")), ("fields", gettext_lazy("add headings")),
    ("amend", gettext_lazy("correct the values of the registry (the document shows both)")),
    ("templates", gettext_lazy("keep and use models")),
]


@account_or_master
def form_fill(request, pk, code):
    """Complete a standard form on the screen (v1.8): the fields, tables and boxes are typed here, kept as a draft,
    submitted (filed into the call as a generated document, a new version each time) and signed. Since 1.10 the
    issuer makes the form its own within what the port allows its role — wording, rows, checks, headings,
    corrections, models —, the places have a kind and the computations are made by the server as the person types.
    The ship/shore safety checklists have their own page, where each side answers for itself: the form leads there."""
    from urllib.parse import quote

    from django.utils.html import format_html_join

    from apps.registry import checklists
    from apps.registry.services.forms import fill

    call, actor = resolve(request, pk)
    form = form_svc.FORMS.get(code)
    if form is None or form not in form_svc.available(call, actor):
        raise Http404
    if form.document_type in {checklists.document_code(s) for s in checklists.STANDARDS}:
        messages.info(request, _("The safety checklist is completed on its own page, each side for itself; the form is filed from it once signed."))
        return redirect("registry:checklist", pk=call.pk)
    can_file = rights.can_act_in(actor, call, "documents") and not call.is_terminal_state  # a frozen call takes no form
    language = "en" if (get_language() or "fr").startswith("en") else "fr"
    here = reverse("registry:form_fill", args=[call.pk, code])
    entry = fill.current(call, actor, code)
    base = fill.last_submitted(call, actor, code)
    values, origin = (dict(entry.values), "draft") if entry else fill.starting_values(call, actor, code)
    if request.method == "POST":
        do = request.POST.get("do", "save")
        if do == "calc":  # the computed places, recomputed from what is on the page — nothing is kept
            shown = fill.sections_for(call, code, fill.read_post(call, actor, code, values, request.POST, strict=False), actor, language)
            return HttpResponse(format_html_join("", '<output id="{}" class="computed" hx-swap-oob="true">{}</output>',
                                                 fill.computed_places(shown).items()))
        try:
            if call.is_terminal_state:
                raise RuleViolation(_("The call is closed."))
            if not can_file:
                raise PermissionRefused(_("Your access to this call is read-only."))
            entry = fill.open_entry(call, actor, code)
            part = do.split(":")
            if do == "discard":
                fill.discard(call, actor, entry)
                messages.success(request, _("Draft discarded."))
                return redirect("registry:form_list", pk=call.pk)
            if do in ("submit", "submit_sign"):
                doc = fill.submit(call, actor, entry, request.POST, sign=do == "submit_sign",
                                  signature_image=request.POST.get("signature_image", ""), as_role=request.POST.get("as_role") or None)
                messages.success(request, (_("Form %(title)s filed and signed (version %(version)s).") if do == "submit_sign"
                                           else _("Form %(title)s filed in the call's documents (version %(version)s), awaiting signatures.")) % {"title": doc.display_title, "version": doc.version})
                return redirect(call_url(call, "documents") + f"#d{doc.pk}")
            if part[0] == "more" and len(part) == 3:  # more rows, paragraphs, checks, headings in a section
                fill.add_places(call, actor, entry, request.POST, part[1], part[2])
                return redirect(f"{here}#s-{part[2]}")
            if part[0] in ("amend", "amend_off") and len(part) == 2:
                fill.open_corrections(call, actor, entry, request.POST, part[1], on=part[0] == "amend")
                return redirect(f"{here}#s-{part[1]}")
            if part[0] == "restore" and len(part) == 3 and part[2].isdigit():
                fill.restore_text(call, actor, entry, request.POST, part[1], int(part[2]))
                return redirect(f"{here}#s-{part[1]}")
            if do == "model:use":
                fill.start_from(call, actor, entry, request.POST.get("model", ""))
                messages.success(request, _("The draft starts again from the model chosen."))
                return redirect(here)
            if do == "model:keep":
                template = fill.keep_model(call, actor, entry, request.POST, request.POST.get("model_name", ""),
                                           usual=bool(request.POST.get("model_usual")))
                messages.success(request, _("Model “%(name)s” kept for your organisation: your next forms of this kind can start from it.") % {"name": template.name})
                return redirect(here)
            if part[0] == "model" and part[1:2] == ["retire"] and len(part) == 3:
                fill.keep(call, actor, entry, request.POST)
                fill.retire_model(call, actor, part[2])
                messages.success(request, _("Model withdrawn."))
                return redirect(here)
            if part[0] == "reg" and len(part) == 2:  # a fact of the registry, recorded from the form: the draft is kept first
                fill.keep(call, actor, entry, request.POST)
                messages.success(request, _record_from_form(request, call, actor, part[1]))
                return redirect(f"{here}#registry")
            if do == "preview":
                fill.keep(call, actor, entry, request.POST)
                return redirect(reverse("registry:form_preview", args=[call.pk, code]) + "?draft=1")
            fill.save(call, actor, entry, request.POST)
            messages.success(request, _("Draft saved."))
            return redirect("registry:form_fill", pk=call.pk, code=code)
        except StrongAuthRequired:
            messages.warning(request, _("Confirm your identity with your second factor to take this decision."))
            return redirect(f"{reverse('core:mfa_verify')}?next={quote(request.get_full_path())}")
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
            values = fill.read_post(call, actor, code, entry.values if entry else values, request.POST, strict=False)
        except HoldPointRefused as exc:
            messages.error(request, exc.message)
            values = fill.read_post(call, actor, code, entry.values if entry else values, request.POST, strict=False)
        except RegistryError as exc:
            messages.error(request, exc.message)
            values = fill.read_post(call, actor, code, entry.values if entry else values, request.POST, strict=False)
    policy = fill.policy_of(call, actor, code)
    sections = fill.sections_for(call, code, values, actor, language)
    journal.audit(port=call.port, call=call, user=actor.user, master=actor.master, action="view", obj=call,
                  object_kind=f"form:{code}", request=request)
    title_prefix = f"{form.title[0]} / {form.title[1]}"
    filed = [d for d in rights.visible_documents(actor, call) if d.generated and d.title.startswith(title_prefix)]
    to_sign = [d for d in filed if d.status == "ISSUED"
               and set(d.required_signers) - set(d.signatures.values_list("role", flat=True)) & set(actor.roles)]
    my_roles = sorted(set(actor.roles) & form.roles)
    block = fill.signature_block(call, form, values, my_roles[0] if my_roles else "")
    signers = [(role, role_label(role) if role else "", fr, en) for role, (fr, en) in block]
    number = call.documents.filter(type__code=form.document_type, title__startswith=form.title[0]).count() + 1
    present = fill.present_roles(call)
    return render(request, "registry/form_fill.html", {
        "call": call, "actor": actor, "form": form, "sections": sections, "entry": entry, "base": base, "can_file": can_file, "frozen": call.is_terminal_state,
        "ro": not can_file,
        "number": f"{form.code}-{call.reference}-{number:02d}", "signers": signers, "filed": filed[:6], "to_sign": to_sign,
        "absent_signers": [r for r, _l in block if r and r not in present],
        "my_roles": my_roles, "origin": origin, "model_name": values.get("#model", ""),
        "can_sign_roles": [] if call.is_terminal_state else sorted(set(actor.roles) & {r for r, _l in block if r}),
        "policy": policy, "abilities": [(label, policy.allows(name)) for name, label in ABILITY_LABELS],
        "models": fill.models_for(call, actor, code) if can_file else {"any": False},
        "has_calc": bool(fill.computed_places(sections)), "port_tz": call.port.timezone,
        "registry": _form_registry(call, actor, form) if can_file else {}, "made": fill.said(sections),
        "left_to_registry": fill.left_to_registry(sections), "section": "calls"})


@account_or_master
def checklist_page(request, pk):
    """The ship/shore safety checklist of the call, completed on line by the ship and the terminal (EXG-Q-10)."""
    call, actor = resolve(request, pk)
    if not checklist_svc.visible(actor, call):
        raise Http404
    record = checklist_svc.current(call)
    journal.audit(port=call.port, call=call, user=actor.user, master=actor.master, action="view", obj=call,
                  object_kind="checklist", request=request)
    can_complete = checklist_svc.can_complete(actor, call) and not call.is_terminal_state
    my_side = "SHIP" if actor.has("NAV") else ("SHORE" if actor.has("TER") else "")
    standard = record.standard if record else checklists.standard_for(call.cargo_kind)  # ISGOTT, BLU or CARGO (v1.5)
    context = {"call": call, "actor": actor, "checklist": record, "can_complete": can_complete, "my_side": my_side,
               "standard": standard, "standard_label": checklists.label(standard), "standard_basis": checklists.basis(standard),
               "form_code": checklists.document_code(standard),
               "parts": checklist_svc.rows(record, actor) if record else [],
               "progress": checklist_svc.progress(record) if record else None,
               "signed_sides": record.signed_sides() if record else set(),
               "can_cancel": actor.has("AGE", "CAP") and record is not None and record.status == "OPEN",
               "versions": list(call.safety_checklists.order_by("version")), "now": timezone.now(),
               "refusal": enrich_refusal(pop_refusal(request), call, actor), "is_master": actor.is_master,
               "next_repetition": (checklist_svc._last_repetition(record, my_side) + 1) if record and my_side else 1,
               "task": call.tasks.filter(template_code="M0", number="28").first()}
    return render(request, "registry/checklist.html", context)


@login_required
def board(request):
    """The port call board: every declared call of the port, for consultation by the agencies, the other parties of
    the port and the interested parties (EXG-Q-04); no operational data of another agency's call (EXG-Q-03)."""
    user = request.user
    if user.port is None:
        raise Http404
    actor = port_actor(user)
    if not rights.can_read_report(actor, "CALL_BOARD"):
        raise Http404
    journal.audit(port=user.port, user=user, action="view", object_kind="board", request=request)
    now = timezone.now()
    if request.GET.get("format") == "csv":
        response = HttpResponse(board_svc.to_csv(user.port, user, now), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="conference-placement-{user.port.code}-{now:%Y%m%d}.csv"'
        return response
    groups = board_svc.grouped(user.port, user, now)
    return render(request, "registry/board.html", {"groups": groups, "now": now, "port": user.port, "show_cargo": user.port.board_shows_cargo,
                                                   "total": sum(len(rows) for _k, _l, rows in groups)})


@login_required
def board_occupation(request):
    """The berth occupation plan of a period (v1.5, EXG-R-07): the calls per berth, as the terminals' own sheets."""
    user = request.user
    if user.port is None:
        raise Http404
    actor = port_actor(user)
    if not rights.can_read_report(actor, "CALL_BOARD"):
        raise Http404
    journal.audit(port=user.port, user=user, action="view", object_kind="board", detail="occupation", request=request)
    now = timezone.now()
    try:
        start = datetime.strptime(request.GET.get("start", ""), "%Y-%m-%d").replace(tzinfo=dt_timezone.utc)
    except ValueError:
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    try:
        end = datetime.strptime(request.GET.get("end", ""), "%Y-%m-%d").replace(hour=23, minute=59, tzinfo=dt_timezone.utc)
    except ValueError:
        # the month of the start and the one after it: on the 25th the arrivals of next week are in the plan (until 1.9
        # the period ended with the calendar month, and the plan emptied as the month went by)
        end = (start + timedelta(days=62)).replace(day=1) - timedelta(minutes=1)
    if request.GET.get("format") == "csv":
        response = HttpResponse(board_svc.occupation_csv(user.port, user, start, end), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="plan-occupation-{user.port.code}-{start:%Y%m}.csv"'
        return response
    plan = board_svc.occupation(user.port, user, start, end)
    return render(request, "registry/board_occupation.html", {"plan": plan, "start": start, "end": end, "port": user.port,
                                                              "show_cargo": user.port.board_shows_cargo})


@login_required
def notifications(request):
    if request.method == "POST":
        request.user.notifications.filter(read_at__isnull=True).update(read_at=timezone.now())
        return redirect("registry:notifications")
    f = {k: request.GET.get(k, "").strip() for k in ("q", "state", "date_from", "date_to")}
    notes = request.user.notifications.select_related("call").order_by("-created_at")
    if f["q"]:
        notes = notes.filter(Q(title_fr__icontains=f["q"]) | Q(title_en__icontains=f["q"]) | Q(call__reference__icontains=f["q"]))
    if f["state"] == "unread":
        notes = notes.filter(read_at__isnull=True)
    elif f["state"] == "blocking":
        notes = notes.filter(blocking=True)
    if day := parse_date(f["date_from"]):
        notes = notes.filter(created_at__date__gte=day)
    if day := parse_date(f["date_to"]):
        notes = notes.filter(created_at__date__lte=day)
    return render(request, "registry/notifications.html", {"notes": notes[:300], "f": f, "unread": request.user.notifications.filter(read_at__isnull=True).count()})


# ============================================================================ master (account-less) and public verification
def master_entry(request):
    if request.method == "POST":
        address = throttle.client_ip(request)
        if throttle.blocked("master-ip", address):  # access codes are short: guessing must stay out of reach
            messages.error(request, _("Too many unsuccessful attempts. Wait up to fifteen minutes before trying again."))
            return render(request, "registry/master_entry.html", status=429)
        link = call_svc.authenticate_master(code=request.POST.get("code", ""), request=request)
        if link is None:
            throttle.failure("master-ip", address)
            messages.error(request, _("This code is not valid, has expired or was revoked. Ask your agent for a new access."))
            return render(request, "registry/master_entry.html")
        request.session.cycle_key()
        request.session[MASTER_SESSION_KEY] = link.pk
        if not link.master_name:
            return redirect("registry:link_name")
        return redirect(call_url(link.call))
    return render(request, "registry/master_entry.html")


def master_token(request, token):
    link = call_svc.authenticate_master(token=token, request=request)
    if link is None:
        messages.error(request, _("This link is not valid, has expired or was revoked. Ask your agent for a new access."))
        return redirect("registry:master_entry")
    request.session.cycle_key()
    request.session[MASTER_SESSION_KEY] = link.pk
    if not link.master_name:
        return redirect("registry:link_name")
    return redirect(call_url(link.call))


def link_name(request):
    """A party's access link issued by the platform carries no name yet: the holder gives theirs before any act,
    so that every entry, signature and countersignature stays nominative (EF-13)."""
    link = master_from_session(request)
    if link is None:
        return redirect("registry:master_entry")
    if link.master_name:
        return redirect(call_url(link.call))
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()[:160]
        if len(name) < 3:
            messages.error(request, _("Enter your full name."))
        else:
            link.master_name = name
            link.save(update_fields=["master_name"])
            journal.audit(port=link.call.port, call=link.call, master=link, action="link.named", obj=link,
                          object_kind="link", detail=name, request=request)
            return redirect(call_url(link.call))
    return render(request, "registry/link_name.html", {"link": link, "role": role_label(link.role)})


@require_POST
def master_logout(request):
    request.session.pop(MASTER_SESSION_KEY, None)
    response = redirect(f"{reverse('registry:master_entry')}?sortie=1")
    response["Clear-Site-Data"] = '"cache"'
    return response


def verify(request, code=None):
    code = code or request.GET.get("code", "").strip()
    info = req_svc.verify_authorization(code) if code else None
    return render(request, "registry/verify.html", {"code": code, "info": info, "searched": bool(code)})


# ============================================================================ field app (PWA)
@account_or_master
def field_app(request, pk):
    call, actor = resolve(request, pk)
    return render(request, "registry/field.html", {"call": call, "actor": actor})


def manifest(request):
    return JsonResponse({
        "name": "FLUXAA Port — terrain", "short_name": "FLUXAA", "start_url": "/escales/", "display": "standalone",
        "background_color": "#EEF2F5", "theme_color": "#08121B", "lang": get_language() or "fr",  # the paper of the light theme, the frame
        "icons": [{"src": "/static/img/favicon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"}],
    }, content_type="application/manifest+json")


def service_worker(request):
    from django.contrib.staticfiles import finders

    path = finders.find("js/sw.js")
    if not path:
        raise Http404
    with open(path, "rb") as handle:
        response = HttpResponse(handle.read(), content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache"
    return response
