"""Port safety: incidents, activities (exercises, meetings…), actions (FLX-CDC-002 v1.7, EXG-R-14/15)."""
from __future__ import annotations

from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import urlencode
from django.utils.translation import gettext as _

from apps.ai import client as ai_client
from apps.ai import services as ai
from apps.ai import views as ai_views
from apps.core.models import Organization
from apps.registry.services.context import port_actor
from apps.registry.services.errors import RuleViolation
from apps.registry.views import web_action

from . import activities as act
from . import catalog
from . import incidents as inc
from .models import ActivityType, FollowUpAction, Incident, PortActivity


def _assistant(request, key: str, run, back):
    """Ask the assistant for a draft and keep it for the form it serves (v1.9): shown as a proposal, never recorded
    until the person writes it themselves."""
    try:
        result = run()
        ai_views.remember_key(request, key, result.pk)
        messages.info(request, _("The assistant wrote a draft: read it, rewrite it, then record it yourself."))
    except ai_client.AssistantUnavailable as exc:
        messages.error(request, _("The assistant could not complete this request: %(e)s") % {"e": exc})
    return back


def _draft(request, key: str) -> dict:
    run, _entry = ai_views.recall_key(request, key)
    return {**run.output, "at": run.created_at} if run is not None else {}


def _sections(category: str, values: dict | None = None) -> list[dict]:
    values = values or {}
    out = []
    for section, title, fields in catalog.sections_for(category):
        rows = []
        for key, fr, en, ftype, options in fields:
            rows.append({"key": key, "label": catalog.pick(fr, en), "type": ftype, "value": values.get(key),
                         "choices": [(o[0], catalog.pick(o[1], o[2])) for o in (options or [])]})
        out.append({"key": section, "title": title, "fields": rows})
    return out


def _posted_values(category: str, post) -> dict:
    out = {}
    for field in catalog.fields_for(category):
        out[field["key"]] = post.getlist(f"f_{field['key']}") if field["type"] == "multiselect" else post.get(f"f_{field['key']}")
    return out


def _filled(category: str, details: dict) -> list[dict]:
    """The headings of a declaration that have an answer, readable."""
    out = []
    for section in _sections(category, details):
        rows = []
        for f in section["fields"]:
            v = f["value"]
            if v in (None, "", []):
                continue
            labels = dict(f["choices"])
            if f["type"] == "boolean":
                v = _("Yes") if v else _("No")
            elif f["type"] == "multiselect":
                v = ", ".join(labels.get(x, x) for x in v)
            elif f["type"] == "select":
                v = labels.get(v, v)
            rows.append({"label": f["label"], "value": v})
        if rows:
            out.append({"title": section["title"], "rows": rows})
    return out


def _managers_only(actor):
    if not inc.is_manager(actor):
        raise Http404


# ---------------------------------------------------------------------------- hub
@login_required
def hub(request):
    actor = port_actor(request.user)
    port = actor.port
    manager = inc.is_manager(actor)
    incidents = inc.visible_to(request.user)
    act.ensure_types(port)
    ctx = {
        "section": "safety", "manager": manager, "open_incidents": list(incidents.filter(status__in=Incident.OPEN)[:8]),
        "upcoming": list(act.visible_to(request.user).filter(status__in=("CONVENED", "POSTPONED", "DRAFT"), starts_at__gte=timezone.now()).order_by("starts_at")[:6]),
        "my_actions": list(FollowUpAction.objects.filter(port=port, status="OPEN", owner_org=actor.org).order_by("due_date")[:8]) if actor.org else [],
        "level": port.security_level,
    }
    if manager:
        ctx["stats"] = inc.stats(port, since=timezone.now() - timedelta(days=365))
        ctx["compliance"] = [r for r in act.compliance(port) if r["state"] != "OK"][:8]
        ctx["unacknowledged"] = incidents.filter(status="REPORTED").count()
    return render(request, "safety/hub.html", ctx)


# ---------------------------------------------------------------------------- incidents
def _day(raw: str):
    """A date typed in a filter (YYYY-MM-DD); anything else is ignored."""
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


@login_required
def incident_list(request):
    qs = inc.visible_to(request.user).select_related("call", "reporter_org")
    f = {k: request.GET.get(k, "").strip() for k in ("status", "category", "severity", "q", "date_from", "date_to", "late")}
    if f["q"]:
        qs = qs.filter(Q(reference__icontains=f["q"]) | Q(title__icontains=f["q"]) | Q(description__icontains=f["q"])
                       | Q(vessel_label__icontains=f["q"]) | Q(location__icontains=f["q"]) | Q(call__vessel__name__icontains=f["q"]))
    if day := _day(f["date_from"]):
        qs = qs.filter(occurred_at__date__gte=day)
    if day := _day(f["date_to"]):
        qs = qs.filter(occurred_at__date__lte=day)
    if f["status"] == "open":
        qs = qs.filter(status__in=Incident.OPEN)
    elif f["status"]:
        qs = qs.filter(status=f["status"])
    if f["category"]:
        qs = qs.filter(category=f["category"])
    if f["severity"]:
        qs = qs.filter(severity=f["severity"])
    incidents = list(qs[:300])
    if f["late"]:
        incidents = [i for i in incidents if i.late_notice]
    return render(request, "safety/incident_list.html", {
        "incidents": incidents, "f": f, "section": "safety", "categories": [(c[0], catalog.category_label(c[0])) for c in catalog.CATEGORIES if c[3] == "OPS"],
        "severities": [(s[0], catalog.pick(s[1], s[2]).split(" (")[0]) for s in catalog.SEVERITIES],
        "stats": inc.stats(port_actor(request.user).port, since=timezone.now() - timedelta(days=365)) if inc.is_manager(port_actor(request.user)) else None})


@login_required
@web_action
def incident_new(request):
    from apps.registry.services import rights

    actor = port_actor(request.user)
    category = request.POST.get("category") or request.GET.get("category") or ""
    calls = list(rights.call_queryset_for_user(request.user).exclude(status__in=["CLOSED", "CANCELLED"]).select_related("vessel").order_by("-eta")[:60])
    ctx = {"section": "safety", "calls": calls, "groups": catalog.GROUPS, "categories": catalog.CATEGORIES, "severities": catalog.SEVERITIES,
           "now": timezone.now(), "call_id": request.GET.get("call", "")}
    if category and category not in catalog.CATEGORY:
        raise Http404
    if request.method == "POST":
        try:
            occurred = inc.parse_when(request.POST.get("occurred_at", ""), _("Occurred at"))
            details = inc.parse_details(category, request.POST)
            kind, result = inc.report(actor, category=category, severity=request.POST.get("severity", ""), title=request.POST.get("title", ""),
                                      occurred_at=occurred, description=request.POST.get("description", ""), call_id=request.POST.get("call") or None,
                                      vessel_label=request.POST.get("vessel_label", ""), location=request.POST.get("location", ""), details=details, request=request)
        except RuleViolation as exc:
            messages.error(request, exc.message)
            ctx.update({"category": category, "cat": catalog.CATEGORY[category], "sections": _sections(category, _posted_values(category, request.POST)), "posted": request.POST})
            return render(request, "safety/incident_form.html", ctx)
        if kind == "N4":
            messages.success(request, _("Security incident filed in the security space. Receipt: %(ref)s — keep it; the registry holds no trace of it.") % {"ref": result})
            return redirect("safety:hub")
        messages.success(request, _("Incident %(ref)s recorded; the harbour master is told.") % {"ref": result.reference})
        return redirect("safety:incident_detail", pk=result.pk)
    if category:
        ctx.update({"category": category, "cat": catalog.CATEGORY[category], "sections": _sections(category), "posted": {}})
        return render(request, "safety/incident_form.html", ctx)
    return render(request, "safety/incident_choose.html", ctx)


@login_required
@web_action
def incident_detail(request, pk):
    actor = port_actor(request.user)
    incident = inc.get_visible(request.user, pk)
    manager = inc.is_manager(actor)
    if request.method == "POST":
        what, post = request.POST.get("do", ""), request.POST
        if what == "ack":
            inc.acknowledge(actor, incident)
        elif what in ("investigate", "actions"):
            inc.set_status(actor, incident, "INVESTIGATING" if what == "investigate" else "ACTIONS")
        elif what == "complement":
            inc.complement(actor, incident, text=post.get("text", ""), details=inc.parse_details(incident.category, post))
        elif what == "note":
            inc.note(actor, incident, post.get("text", ""))
        elif what == "reclassify":
            inc.reclassify(actor, incident, post.get("severity", ""), post.get("reason", ""))
        elif what == "share":
            inc.share(actor, incident, post.get("organization") or None)
        elif what == "action":
            inc.add_action(actor, incident=incident, description=post.get("description", ""), due_date=post.get("due_date") or None,
                           owner_org_id=post.get("owner_org") or None, owner_label=post.get("owner_label", ""), kind=post.get("kind") or "CORRECTIVE")
        elif what in ("action_done", "action_cancel"):
            action = get_object_or_404(FollowUpAction, pk=post.get("action"), incident=incident)
            inc.finish_action(actor, action, note=post.get("note", ""), cancel=what == "action_cancel")
        elif what == "close":
            inc.close(actor, incident, root_cause=post.get("root_cause", ""), lessons=post.get("lessons", ""))
        elif what == "assistant_draft":
            return _assistant(request, f"incident:{incident.pk}", lambda: ai.draft_incident_review(incident, actor),
                              redirect("safety:incident_detail", pk=incident.pk))
        elif what in ("debrief", "crisis"):
            act.ensure_types(actor.port)
            code = "MT_DEBRIEF" if what == "debrief" else "MT_CRISIS"
            atype = ActivityType.objects.get(port=actor.port, code=code)
            start = timezone.now() + (timedelta(minutes=30) if what == "crisis" else timedelta(days=3))
            if what == "debrief":
                while start.weekday() >= 5:
                    start += timedelta(days=1)
                start = start.replace(hour=9, minute=0, second=0, microsecond=0)
            activity = act.schedule(actor, type_id=atype.pk, title=f"{atype.name} — {incident.reference}", starts_at=start, incident_id=incident.pk,
                                    call_id=incident.call_id, objectives=incident.title)
            if what == "crisis":
                act.convene(actor, activity)
            return redirect("safety:activity_detail", pk=activity.pk)
        else:
            raise RuleViolation(_("Unknown action."))
        messages.success(request, _("Recorded."))
        return redirect("safety:incident_detail", pk=incident.pk)
    details = incident.details
    investigation = [s for s in _sections(incident.category, details) if s["key"] == "investigation"]
    return render(request, "safety/incident_detail.html", {
        "section": "safety", "incident": incident, "manager": manager, "sections": _filled(incident.category, details),
        "entries": list(incident.entries.all()), "actions": list(incident.actions.all()), "activities": list(incident.activities.all()),
        "can_complement": inc.can_complement(actor, incident), "complement_sections": _sections(incident.category, details),
        "orgs": list(Organization.objects.filter(port=actor.port, is_active=True).order_by("name")) if manager else [],
        "shared": list(incident.shared_with.all()), "severities": catalog.SEVERITIES, "cat": catalog.CATEGORY[incident.category],
        "my_org": actor.org, "investigation": investigation,
        "assistant": manager and ai_views.available_to(request.user), "draft": _draft(request, f"incident:{incident.pk}")})


# ---------------------------------------------------------------------------- activities
@login_required
def activity_list(request):
    actor = port_actor(request.user)
    act.ensure_types(actor.port)
    qs = act.visible_to(request.user)
    family = request.GET.get("family", "")
    if family:
        qs = qs.filter(type__family=family)
    f = {k: request.GET.get(k, "").strip() for k in ("q", "type", "status", "date_from", "date_to")}
    if f["q"]:
        qs = qs.filter(Q(reference__icontains=f["q"]) | Q(title__icontains=f["q"]) | Q(location__icontains=f["q"]) | Q(type__name_fr__icontains=f["q"]) | Q(type__name_en__icontains=f["q"]))
    if f["type"].isdigit():
        qs = qs.filter(type_id=int(f["type"]))
    if f["status"] in dict(PortActivity.Status.choices):
        qs = qs.filter(status=f["status"])
    if day := _day(f["date_from"]):
        qs = qs.filter(starts_at__date__gte=day)
    if day := _day(f["date_to"]):
        qs = qs.filter(starts_at__date__lte=day)
    # a search looks through everything unless the reader chose a view: the bar sends the view only when it was chosen
    searching = any(f[k] for k in ("q", "status", "date_from", "date_to"))
    chosen = request.GET.get("show", "")
    show = chosen if chosen in ("planned", "past", "all") else ("all" if searching else "planned")
    keep = urlencode({k: v for k, v in {**f, "family": family}.items() if v})
    now = timezone.now()
    if show == "all":
        qs = qs.order_by("-starts_at")
    elif show == "planned":
        qs = qs.filter(status__in=PortActivity.PLANNED, starts_at__gte=now - timedelta(days=1)).order_by("starts_at")
    else:
        qs = qs.exclude(status__in=PortActivity.PLANNED).order_by("-starts_at")
    return render(request, "safety/activity_list.html", {
        "section": "safety", "activities": list(qs[:200]), "family": family, "f": f, "types": ActivityType.objects.filter(port=actor.port, is_active=True).order_by("name_fr"),
        "statuses": PortActivity.Status.choices, "show": show, "families": catalog.FAMILIES, "chosen_view": bool(chosen), "keep": ("&" + keep) if keep else "",
        "compliance": act.compliance(actor.port) if (inc.is_manager(actor) or actor.has("SUR")) else [], "manager": inc.is_manager(actor),
        "can_plan": any(act.can_organise(actor, t) for t in ActivityType.objects.filter(port=actor.port, is_active=True)), "year": now.year})


@login_required
@web_action
def activity_new(request):
    actor = port_actor(request.user)
    act.ensure_types(actor.port)
    types = [t for t in ActivityType.objects.filter(port=actor.port, is_active=True) if act.can_organise(actor, t)]
    if not types:
        raise Http404
    if request.method == "POST":
        post = request.POST
        if post.get("do") == "programme":
            made = act.programme(actor, int(post.get("year") or timezone.now().year))
            messages.success(request, _("%(n)s activities drafted in the programme; convene them one by one.") % {"n": len(made)})
            return redirect("safety:activity_list")
        starts = inc.parse_when(post.get("starts_at", ""), _("Start"))
        activity = act.schedule(actor, type_id=post.get("type"), title=post.get("title", ""), starts_at=starts,
                                ends_at=inc.parse_when(post["ends_at"], _("End")) if post.get("ends_at") else None, location=post.get("location", ""),
                                call_id=post.get("call") or None, objectives=post.get("objectives", ""), scenario=post.get("scenario", ""),
                                invited_ids=post.getlist("invited") or None)
        messages.success(request, _("%(ref)s prepared. Check the agenda and the guests, then convene.") % {"ref": activity.reference})
        return redirect("safety:activity_detail", pk=activity.pk)
    return render(request, "safety/activity_form.html", {
        "section": "safety", "types": types, "orgs": list(Organization.objects.filter(port=actor.port, is_active=True).order_by("name")),
        "manager": inc.is_manager(actor), "year": timezone.now().year, "selected": request.GET.get("type", "")})


@login_required
@web_action
def activity_detail(request, pk):
    actor = port_actor(request.user)
    activity = act.get_visible(request.user, pk)
    organiser = act.is_organiser(actor, activity)
    detail = act.can_read_detail(actor, activity)
    if request.method == "POST":
        what, post = request.POST.get("do", ""), request.POST
        if what == "update":
            agenda = [{"title": t, "notes": n} for t, n in zip(post.getlist("agenda_title"), post.getlist("agenda_notes"), strict=False)]
            act.update(actor, activity, title=post.get("title"), starts_at=inc.parse_when(post["starts_at"], _("Start")) if post.get("starts_at") else None,
                       location=post.get("location"), objectives=post.get("objectives"), scenario=post.get("scenario"), agenda=agenda, invited_ids=post.getlist("invited"))
        elif what == "convene":
            act.convene(actor, activity)
        elif what == "postpone":
            act.postpone(actor, activity, inc.parse_when(post.get("new_start", ""), _("New date")), post.get("reason", ""))
        elif what == "cancel":
            act.cancel(actor, activity, post.get("reason", ""))
        elif what == "held":
            attendance = [{"org": str(o), "name": "", "present": post.get(f"att_{o.pk}") == "1"} for o in activity.invited_orgs.all()]
            attendance += [{"org": "", "name": n.strip(), "present": True} for n in post.get("others", "").splitlines() if n.strip()]
            agenda = [{"title": t, "notes": n} for t, n in zip(post.getlist("agenda_title"), post.getlist("agenda_notes"), strict=False)]
            scores = {k[3:]: v for k, v in post.items() if k.startswith("ev_")}
            act.record_held(actor, activity, held_at=inc.parse_when(post["held_at"], _("Held on")) if post.get("held_at") else None,
                            attendance=attendance, agenda=agenda, minutes=post.get("minutes", ""), scores=scores, summary=post.get("summary", ""))
        elif what == "close":
            act.close(actor, activity)
        elif what == "assistant_minutes":
            return _assistant(request, f"activity:{activity.pk}", lambda: ai.draft_minutes(activity, actor),
                              redirect("safety:activity_detail", pk=activity.pk))
        elif what == "action":
            inc.add_action(actor, activity=activity, description=post.get("description", ""), due_date=post.get("due_date") or None,
                           owner_org_id=post.get("owner_org") or None, owner_label=post.get("owner_label", ""), kind=post.get("kind") or "DECISION")
        elif what in ("action_done", "action_cancel"):
            action = get_object_or_404(FollowUpAction, pk=post.get("action"), activity=activity)
            inc.finish_action(actor, action, note=post.get("note", ""), cancel=what == "action_cancel")
        else:
            raise RuleViolation(_("Unknown action."))
        messages.success(request, _("Recorded."))
        return redirect("safety:activity_detail", pk=activity.pk)
    criteria = activity.type.criteria
    scores = activity.evaluation.get("scores", {}) if detail else {}
    return render(request, "safety/activity_detail.html", {
        "section": "safety", "activity": activity, "organiser": organiser, "detail": detail, "actions": list(activity.actions.all()),
        "criteria": [{"i": i, "label": catalog.pick(c[0], c[1]), "score": scores.get(str(i))} for i, c in enumerate(criteria)],
        "orgs": list(Organization.objects.filter(port=actor.port, is_active=True).order_by("name")), "invited_ids": set(activity.invited_orgs.values_list("pk", flat=True)),
        "invited": list(activity.invited_orgs.all()), "manager": inc.is_manager(actor), "agenda": activity.agenda,
        "result_label": {"SATISFACTORY": _("Satisfactory"), "TO_IMPROVE": _("To improve"), "INSUFFICIENT": _("Insufficient")}.get(activity.evaluation.get("result", ""), ""),
        "now": timezone.now(), "present": sum(1 for a in (activity.attendance or []) if a.get("present")),
        # the persons written in at the first record are proposed again: recording a second time must not drop them
        "others": "\n".join(a.get("name", "") for a in (activity.attendance or []) if not a.get("org") and a.get("name")),
        "can_hold": activity.status in ("CONVENED", "DRAFT", "POSTPONED", "HELD") and activity.starts_at <= timezone.now() + timedelta(hours=1),
        "assistant": organiser and not activity.type.confidential and ai_views.available_to(request.user),
        "draft": _draft(request, f"activity:{activity.pk}")})


@login_required
def activity_ics(request, pk):
    activity = act.get_visible(request.user, pk)
    response = HttpResponse(act.ics(activity), content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{activity.reference}.ics"'
    return response


@login_required
@web_action
def activity_types(request):
    actor = port_actor(request.user)
    _managers_only(actor)
    act.ensure_types(actor.port)
    if request.method == "POST":
        atype = get_object_or_404(ActivityType, pk=request.POST.get("type"), port=actor.port)

        def num(name):
            raw = (request.POST.get(name) or "").strip()
            if raw == "":
                return None
            if not raw.isdigit() or not 1 <= int(raw) <= 3650:
                raise RuleViolation(_("A number of days from 1 to 3650 is expected."))
            return int(raw)

        interval, gap = num("interval_days"), num("max_gap_days")
        if interval and gap and gap < interval:
            raise RuleViolation(_("The longest gap cannot be shorter than the interval."))
        atype.interval_days, atype.max_gap_days, atype.is_active = interval, gap, request.POST.get("is_active") == "1"
        atype.save()
        from apps.registry.services import journal

        journal.record(port=actor.port, actor=actor, action="activity.type_changed", obj=atype, object_kind="activity_type",
                       summary_fr=f"Fréquence de « {atype.name_fr} » : {interval or '—'} j (écart max {gap or '—'} j)",
                       summary_en=f"Frequency of “{atype.name_en}”: {interval or '—'} d (longest gap {gap or '—'} d)", visible_roles=list(inc.MANAGERS))
        messages.success(request, _("Recorded."))
        return redirect("safety:activity_types")
    return render(request, "safety/activity_types.html", {"section": "safety", "types": ActivityType.objects.filter(port=actor.port), "families": catalog.FAMILIES})


@login_required
def action_list(request):
    actor = port_actor(request.user)
    qs = FollowUpAction.objects.filter(port=actor.port).select_related("incident", "activity", "owner_org")
    if not (inc.is_manager(actor) or actor.has("SUR")):
        qs = qs.filter(owner_org=actor.org)
    status = request.GET.get("status", "OPEN")
    if status not in ("OPEN", "DONE", "CANCELLED"):
        status = "ALL"
    f = {k: request.GET.get(k, "").strip() for k in ("q", "owner", "origin", "overdue")}
    if f["q"]:
        qs = qs.filter(Q(description__icontains=f["q"]) | Q(owner_label__icontains=f["q"]) | Q(incident__reference__icontains=f["q"]) | Q(activity__reference__icontains=f["q"]))
    if f["owner"].isdigit():
        qs = qs.filter(owner_org_id=int(f["owner"]))
    if f["origin"] == "incident":
        qs = qs.filter(incident__isnull=False)
    elif f["origin"] == "activity":
        qs = qs.filter(activity__isnull=False)
    if f["overdue"]:
        qs = qs.filter(status="OPEN", due_date__lt=timezone.localdate())
    # how many in each state under the same search, so that each view says what it holds before it is opened
    counts = {key: 0 for key in ("OPEN", "DONE", "CANCELLED")}
    counts.update(dict(qs.order_by().values_list("status").annotate(n=Count("pk"))))
    if status != "ALL":
        qs = qs.filter(status=status)
    keep = urlencode({k: v for k, v in f.items() if v})
    owners = Organization.objects.filter(pk__in=FollowUpAction.objects.filter(port=actor.port).values("owner_org_id")).order_by("name") if inc.is_manager(actor) or actor.has("SUR") else []
    return render(request, "safety/action_list.html", {"section": "safety", "actions": list(qs[:300]), "status": status, "f": f, "owners": owners, "counts": counts,
                                                       "keep": ("&" + keep) if keep else ""})
