"""The report centre (v1.9): reports read on screen, printed, exported, kept and sent on a schedule."""
from __future__ import annotations

from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.ai import client as ai_client
from apps.ai import services as ai
from apps.ai import views as ai_views
from apps.core.models import Berth, Organization
from apps.registry.models import CargoKind
from apps.registry.services import journal
from apps.registry.services.context import port_actor
from apps.registry.services.errors import PermissionRefused, RegistryError

from . import core, services
from . import render as files
from .models import ReportRun

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _actor(request):
    try:
        return port_actor(request.user)
    except PermissionRefused:
        raise Http404


def _download(report: dict, fmt: str) -> HttpResponse:
    if fmt == "xlsx":
        response = HttpResponse(files.to_xlsx(report), content_type=XLSX)
    else:
        response = HttpResponse(files.to_pdf(report), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{files.filename(report, fmt)}"'
    return response


def _wide(report: dict) -> bool:
    return any(s["kind"] == "table" and len(s["columns"]) > files.WIDE_COLUMNS for s in report["sections"])


def _ranges(today) -> list[tuple[str, str, str]]:
    """Quick periods offered above the dates: (label, from, to)."""
    first = today.replace(day=1)
    last_month_end = first - timedelta(days=1)
    return [
        (_("7 days"), (today - timedelta(days=6)).isoformat(), today.isoformat()),
        (_("30 days"), (today - timedelta(days=29)).isoformat(), today.isoformat()),
        (_("90 days"), (today - timedelta(days=89)).isoformat(), today.isoformat()),
        (_("This month"), first.isoformat(), today.isoformat()),
        (_("Last month"), last_month_end.replace(day=1).isoformat(), last_month_end.isoformat()),
        (_("This year"), today.replace(month=1, day=1).isoformat(), today.isoformat()),
    ]


@login_required
def centre(request):
    """Every report the person reads, what they keep and what is sent to them."""
    actor = _actor(request)
    specs = core.readable(actor)
    subs = services.subscriptions_of(request.user)
    journal.audit(port=actor.port, user=request.user, action="view", object_kind="reports", request=request)
    cards = [{"spec": s, "sub": subs.get(s.code)} for s in specs]
    return render(request, "reporting/centre.html", {"cards": cards, "runs": services.runs_for(request.user)[:8],
                                                     "frequencies": dict(services.ReportSubscription.Frequency.choices)})


@login_required
def report(request, slug: str):
    actor = _actor(request)
    spec = core.by_slug(slug)
    if spec is None or not core.can_read(actor, spec.code):
        raise Http404
    port = actor.port
    params = core.parse_params(port, request.POST if request.method == "POST" else request.GET)
    query = "&".join(f"{k}={v}" for k, v in params.raw.items() if v and (k in ("berth", "terminal", "agency", "cargo", "call")
                                                                         or (k in ("from", "to") and "period" in spec.params)
                                                                         or (k == "day" and "day" in spec.params)))
    here = reverse("reporting:report", args=[slug]) + (f"?{query}" if query else "")
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "archive":
                run = services.archive(actor, core.build(spec.code, actor, params), params, request=request)
                messages.success(request, _("Kept under %(ref)s: it can be read again as it is today.") % {"ref": run.reference})
                return redirect("reporting:run", reference=run.reference)
            if action == "subscribe":
                hour = request.POST.get("hour", "6")
                sub = services.subscribe(request.user, spec.code, frequency=request.POST.get("frequency", ""),
                                         hour=int(hour) if hour.isdigit() else -1, params=params)
                messages.success(request, _("You will receive this report: %(when)s, from %(hour)s h (time of the port).")
                                 % {"when": sub.get_frequency_display().lower(), "hour": sub.hour_local})
            elif action == "unsubscribe":
                if services.unsubscribe(request.user, spec.code):
                    messages.success(request, _("This report is no longer sent to you."))
            elif action == "comment":
                run = ai.comment_report(port, actor, core.build(spec.code, actor, params))
                ai_views.remember_key(request, f"report:{spec.code}", run.pk, query=query)
        except ai_client.AssistantUnavailable as exc:
            messages.error(request, _("The assistant could not complete this request: %(e)s") % {"e": exc})
        except RegistryError as exc:
            messages.error(request, exc.message)
        return redirect(here)
    data = core.build(spec.code, actor, params)
    fmt = request.GET.get("format", "")
    detail = f"{spec.code} {query}".strip()[:200]
    if fmt in ("xlsx", "pdf"):
        journal.audit(port=port, user=request.user, action="export", object_kind="report", detail=f"{detail} {fmt}"[:200], request=request)
        return _download(data, fmt)
    journal.audit(port=port, user=request.user, action="view", object_kind="report", detail=detail, request=request)
    wide_reader = core.manages_port(actor)
    comment, kept = ai_views.recall_key(request, f"report:{spec.code}")
    if comment is not None and kept.get("query") != query:
        comment = None  # written for another selection
    context = {
        "assistant": ai_views.available_to(request.user), "comment": comment,
        "spec": spec, "report": data, "params": params, "query": query, "wide": _wide(data),
        "sub": services.subscriptions_of(request.user).get(spec.code),
        "frequencies": services.ReportSubscription.Frequency.choices, "hours": range(0, 24),
        "ranges": _ranges(timezone.localdate()) if "period" in spec.params else [],
        "berths": Berth.objects.filter(port=port).order_by("kind", "code") if "berth" in spec.params else [],
        "terminals": [o for o in Organization.objects.filter(port=port, is_active=True) if "TER" in (o.allowed_roles or [])]
        if "terminal" in spec.params and wide_reader else [],
        "agencies": [o for o in Organization.objects.filter(port=port, is_active=True) if "AGE" in (o.allowed_roles or [])]
        if "agency" in spec.params and (wide_reader or not actor.has("AGE")) else [],
        "cargoes": CargoKind.choices if "cargo" in spec.params else [],
        "calls": core.calls_in_scope(actor).select_related("vessel").order_by("-eta")[:150] if "call" in spec.params else [],
    }
    return render(request, "reporting/report.html", context)


@login_required
def runs(request):
    """The kept reports the person may read again."""
    actor = _actor(request)
    rows = services.runs_for(request.user)
    code, text = request.GET.get("report", ""), " ".join(request.GET.get("q", "").split()).lower()
    if code:
        rows = [r for r in rows if r.code == code]
    if text:
        rows = [r for r in rows if text in f"{r.reference} {r.title} {r.subtitle} {r.author_label}".lower()]
    return render(request, "reporting/runs.html", {"runs": rows, "specs": core.readable(actor), "code": code, "q": request.GET.get("q", "")})


@login_required
def run(request, reference: str):
    """A kept report, as it was read: its data are those of that day, whatever the registry became since."""
    _actor(request)
    kept = ReportRun.objects.filter(port=request.user.port, reference=reference).first()
    if kept is None or not services.can_read_run(request.user, kept):
        raise Http404
    data = kept.payload
    intact = core.fingerprint(data) == kept.sha256
    fmt = request.GET.get("format", "")
    if fmt in ("xlsx", "pdf"):
        journal.audit(port=kept.port, user=request.user, action="export", object_kind="report", detail=f"{kept.reference} {fmt}", request=request)
        return _download(data, fmt)
    journal.audit(port=kept.port, user=request.user, action="view", object_kind="report", detail=kept.reference, request=request)
    return render(request, "reporting/run.html", {"run": kept, "report": data, "intact": intact, "wide": _wide(data),
                                                  "spec": core.CATALOGUE.get(kept.code)})
