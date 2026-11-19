"""The reports of the centre (v1.9). Each builder returns (subtitle, sections) for one reader and one selection.

Every figure is read from the registry as it stands; a report never writes anything. The lists of vessels are those
of the placement conference (what every party of the port already reads); what goes further — requests, late tasks,
quantities, incidents — goes through the same rights as the screens of the application (apps.registry.services.rights).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from django.urls import reverse
from django.utils import formats, timezone
from django.utils.translation import gettext as _
from django.utils.translation import pgettext

from apps.core.roles import role_label
from apps.registry.labels import stop_side
from apps.registry.models import (
    ACTIVE_STATUSES,
    AlertLevel,
    CallStatus,
    Criticality,
    MeasurementParty,
    PortCall,
    RequestStatus,
    ServiceRequest,
    Task,
    TaskStatus,
)
from apps.registry.services import board, rights, stats
from apps.registry.services import reports as call_reports
from apps.registry.services.context import actor_for_call
from apps.registry.services.errors import NotVisible

from .core import (
    MIN_GROUP,
    Params,
    Spec,
    apply_filters,
    average,
    calls_in_scope,
    hours,
    kpis,
    manages_port,
    median,
    num,
    pick,
    register,
    table,
    text,
    when,
)

PENDING_REQUESTS = (RequestStatus.SUBMITTED, RequestStatus.UNDER_REVIEW, RequestStatus.INFO_REQUIRED)
FINAL_KINDS = ["FINAL", "DRAFT_F", "SCALE", "TALLY", "BL", "OTHER"]


def call_url(call) -> str:
    return reverse("registry:call_detail", args=[call.pk])


def operations(call) -> str:
    return ", ".join(code for code in call.template_codes if code != "M0")


def vessel_label(vessel) -> str:
    return f"{vessel.name} ({vessel.imo})" if vessel.imo else vessel.name


def role_name(code: str) -> str:
    return _("any party") if code == "ANY" else role_label(code)


def can_open(actor) -> set:
    """The calls the reader may open: a line links to its call only then."""
    return set(rights.call_queryset_for_user(actor.user).values_list("pk", flat=True))


# ================================================================================================ daily situation
def daily(actor, params: Params):
    """The port now: who is alongside, in the roads, expected, gone; what waits for a decision; what is late."""
    from apps.safety import incidents as inc
    from apps.safety.models import Incident

    port, now, user = actor.port, timezone.now(), actor.user
    rows = board.rows(port, user, now)
    if params.berth is not None:
        rows = [r for r in rows if r["area"] == params.berth.code]
    if params.agency is not None:
        rows = [r for r in rows if r["call"].agency_id == params.agency.pk]
    if params.cargo:
        rows = [r for r in rows if r["call"].cargo_kind == params.cargo]
    groups = defaultdict(list)
    for r in rows:
        groups[r["group"]].append(r)
    horizon = now + timedelta(hours=72)
    expected = sorted((r for r in groups["expected"] if r["eta"] <= horizon), key=lambda r: r["eta"])
    in_roads = sorted(groups["roads"], key=lambda r: r["ata"] or r["eta"])
    operating = [r for r in groups["alongside"] if r["status_code"] == CallStatus.IN_OPERATION]

    scope = apply_filters(calls_in_scope(actor), params).filter(status__in=ACTIVE_STATUSES)
    mine = can_open(actor)
    pending = [q for q in ServiceRequest.objects.filter(call__in=scope, status__in=PENDING_REQUESTS)
               .select_related("call", "call__vessel", "type", "provider_org").order_by("submitted_at")[:400]
               if rights.request_visible(actor, q)][:200]
    late = [t for t in Task.objects.filter(call__in=scope, status=TaskStatus.PENDING, criticality=Criticality.BLOCKING,
                                           alert_level__in=(AlertLevel.LATE, AlertLevel.ESCALATED))
            .select_related("call", "call__vessel").order_by("due_at")[:400] if rights.task_visible(actor, t)][:200]
    incidents = list(inc.visible_to(user).filter(status__in=Incident.OPEN).select_related("vessel").order_by("-occurred_at")[:50])

    def link(r):
        return call_url(r["call"]) if r["link"] else ""

    def cargo(r):
        return " ".join(str(x) for x in (r["cargo"], r["quantity"]) if x)

    sections = [
        kpis(_("The port now"), [
            (_("Alongside"), len(groups["alongside"]), _("in operation: %(n)s") % {"n": len(operating)}),
            (_("In the roads"), len(in_roads)),
            (_("Expected within 72 h"), len(expected)),
            (_("Departed in the last 24 h"), len(groups["departed"])),
            (_("Requests awaiting a decision"), len(pending)),
            (_("Blocking tasks late"), len(late)),
            (_("Open incidents"), len(incidents)),
            (_("Security level of the port"), port.security_level),
        ]),
        table(_("Alongside"), [_("Berth"), _("Vessel"), _("Agency"), _("Operations"), _("Cargo"), _("State"), _("All fast"),
                               _("Start of transfer"), _("ETD")],
              [[r["area"], f'{r["vessel"]} ({r["imo"]})', r["agency"], ", ".join(r["operations"]), cargo(r), r["status"],
                when(r["atb"]), when(r["call"].t0), when(r["etd"])] for r in groups["alongside"]],
              links=[link(r) for r in groups["alongside"]], empty=_("No vessel alongside.")),
        table(_("In the roads"), [_("Vessel"), _("Agency"), _("Area"), _("Operations"), _("Arrived"), (_("Waiting (h)"), "n"), _("ETB"), _("State")],
              [[f'{r["vessel"]} ({r["imo"]})', r["agency"], r["area"], ", ".join(r["operations"]), when(r["ata"]),
                hours(now - r["ata"]) if r["ata"] else None, when(r["etb"]), r["status"]] for r in in_roads],
              links=[link(r) for r in in_roads], empty=_("No vessel in the roads.")),
        table(_("Expected within 72 hours"), [_("ETA"), _("Vessel"), _("Agency"), _("Area"), _("Operations"), _("Cargo"), _("State"),
                                              _("Announcement valid until"), _("Remark")],
              [[when(r["eta"]), f'{r["vessel"]} ({r["imo"]})', r["agency"], r["area"], ", ".join(r["operations"]), cargo(r),
                r["status"], when(r["valid_until"]),
                _("ETA passed by %(h)s h") % {"h": int((now - r["eta"]).total_seconds() // 3600)} if r["eta"] < now - timedelta(hours=1) else ""]
               for r in expected],
              links=[link(r) for r in expected], empty=_("No arrival expected within 72 hours.")),
        table(_("Departed in the last 24 hours"), [_("Departure"), _("Vessel"), _("Agency"), _("Area"), _("Operations")],
              [[when(r["atd"]), f'{r["vessel"]} ({r["imo"]})', r["agency"], r["area"], ", ".join(r["operations"])]
               for r in groups["departed"]],
              links=[link(r) for r in groups["departed"]], empty=_("No departure in the last 24 hours.")),
        table(_("Requests awaiting a decision"), [_("Request"), _("Kind"), _("Call"), _("Vessel"), _("Submitted"), (_("Waiting (h)"), "n"), _("State")],
              [[q.reference, q.type.label, q.call.reference, q.call.vessel.name, when(q.submitted_at),
                hours(now - q.submitted_at) if q.submitted_at else None, q.get_status_display()] for q in pending],
              links=[f"{call_url(q.call)}?tab=demandes#r{q.pk}" if q.call_id in mine else "" for q in pending],
              empty=_("No request is waiting for a decision.")),
        table(_("Blocking tasks late"), [_("Call"), _("Vessel"), _("Task"), _("Answerable"), _("Due"), (_("Late (h)"), "n"), _("Level")],
              [[t.call.reference, t.call.vessel.name, f"{t.template_code} {t.number} — {pick(t.title_fr, t.title_en)}"[:120],
                role_name(t.role), when(t.due_at), hours(now - t.due_at) if t.due_at else None, t.get_alert_level_display()] for t in late],
              links=[f"{call_url(t.call)}?tab=taches#t{t.pk}" if t.call_id in mine else "" for t in late],
              empty=_("No blocking task is late.")),
        table(_("Open incidents"), [_("Reference"), _("Category"), _("Severity"), _("Occurred"), _("Vessel"), _("State")],
              [[i.reference, i.category_label, i.severity_label, when(i.occurred_at),
                i.vessel_label or (i.vessel.name if i.vessel_id else ""), i.get_status_display()] for i in incidents],
              links=[reverse("safety:incident_detail", args=[i.pk]) for i in incidents],
              empty=_("No open incident."), note=_("Security incidents are kept in the security space and never listed here.")),
    ]
    local = timezone.localtime(now)
    subtitle = pick(f"Situation du {local:%d/%m/%Y} à {local:%H:%M}", f"Situation on {local:%d/%m/%Y} at {local:%H:%M}")
    return subtitle, sections


# ================================================================================================ port activity
def activity(actor, params: Params):
    """The port over a period: calls, tonnage, waiting, durations, interruptions, decisions, tasks."""
    visible = apply_filters(calls_in_scope(actor), params)
    data = stats.compute(actor.port, params.start_at, params.end_at, visible_calls=visible)
    t = data["totals"]
    dash = "—"
    sections = [
        kpis(_("Over the period"), [
            (_("Calls"), t["calls"]), (pgettext("count", "Completed"), t["completed"]), (_("Cancelled or rejected"), t["cancelled"]),
            (_("Declared tonnage (MT)"), num(t["quantity_mt"], 0)),
            (_("Waiting in the roads — average (h)"), t["waiting_h"],
             _("median: %(m)s h") % {"m": formats.number_format(t["waiting_median_h"], 1, use_l10n=True) if t["waiting_median_h"] is not None else dash}),
            (_("Net transfer — average (h)"), t["transfer_h"]), (_("Stay in the port — average (h)"), t["stay_h"]),
            (_("Interruptions (h)"), t["interruption_hours"], _("%(n)s interruptions") % {"n": t["interruptions"]}),
        ]),
        table(_("Month by month"), [_("Month"), (_("Calls"), "n"), (pgettext("count", "Completed"), "n"), (pgettext("count", "Cancelled"), "n"), (_("Tonnage (MT)"), "n"),
                                    (_("Waiting (h)"), "n"), (_("Net transfer (h)"), "n"), (_("Stay (h)"), "n")],
              [[m["month"], m["calls"], m["completed"], m["cancelled"], num(m["quantity_mt"], 0), m["waiting_h"], m["transfer_h"], m["stay_h"]]
               for m in data["monthly"]],
              total=[_("Total"), t["calls"], t["completed"], t["cancelled"], num(t["quantity_mt"], 0), t["waiting_h"], t["transfer_h"], t["stay_h"]],
              note=_("Calls are counted in the month of their ETA; durations are averages over the calls that have both times.")),
        table(_("Operations"), [_("Operation"), (_("Calls"), "n")], [[k, v] for k, v in data["operations"]]),
        table(_("Operating areas"), [_("Area"), (_("Calls"), "n")], [[k, v] for k, v in data["areas"]]),
        table(_("Products (first ten, MT)"), [_("Product"), (_("Tonnage (MT)"), "n")], [[k, num(v, 0)] for k, v in data["products"]]),
        table(_("Berths"), [_("Berth"), (_("Calls"), "n"), (_("Hours occupied"), "n"), (_("Occupancy (%)"), "n")],
              [[b["berth"].code, b["calls"], b["hours"], b["rate_pct"]] for b in data["berths"] if b["calls"] or params.berth is None]),
        table(_("Interruptions by cause"), [_("Cause"), _("Attributable to"), (_("Count"), "n"), (_("Hours"), "n")],
              [[c["cause"], stop_side(c["attribution"]), c["count"], c["hours"]] for c in data["causes"]],
              empty=_("No interruption over the period.")),
    ]
    if manages_port(actor):
        sections += [
            table(_("Decisions"), [_("Kind of request"), (pgettext("count", "Decided"), "n"), (_("Average delay (h)"), "n"), (_("Median (h)"), "n"),
                                   (_("Longest (h)"), "n"), (pgettext("count", "Refused"), "n"), (pgettext("count", "With conditions"), "n")],
                  [[d["type"], d["count"], d["avg_h"], d["median_h"], d["max_h"], d["refused"], d["conditions"]] for d in data["decisions"]],
                  empty=_("No decision over the period.")),
            table(_("Tasks done, by role"), [_("Role"), (pgettext("count", "Done"), "n"), (_("On time (%)"), "n"), (pgettext("count", "Blocking"), "n"),
                                             (_("Blocking on time (%)"), "n")],
                  [[role_name(r["role"]), r["done"], r["on_time_pct"], r["blocking"], r["blocking_on_time_pct"]] for r in data["tasks"]],
                  note=_("To tune deadlines and thresholds, never to judge people.")),
        ]
    return params.period_label(), sections


# ================================================================================================ terminal
def final_figures(call) -> dict:
    """The last figure each side entered for the final quantity of the call (final gauging, else final draft survey,
    scale, tally, bill of lading): what the terminal report compares. Empty when nothing was measured."""
    by_kind = {m.kind: m for m in call.measurements.all()}
    for kind in FINAL_KINDS:
        m = by_kind.get(kind)
        if m is None:
            continue
        latest = {}
        for v in sorted(m.values.all(), key=lambda v: (v.entered_at, v.pk)):
            latest[v.party] = float(v.value)
        if latest:
            return {"unit": m.unit, "tolerance": float(m.tolerance_pct), "kind": m.get_kind_display(),
                    "ship": latest.get(MeasurementParty.SHIP), "shore": latest.get(MeasurementParty.SHORE),
                    "surveyor": latest.get(MeasurementParty.SURVEYOR)}
    return {}


def terminal(actor, params: Params):
    """What happened at the berths over a period: figures of the three sides and their gap, transfer times, rates,
    stops by cause. A terminal reads its own calls."""
    qs = apply_filters(calls_in_scope(actor), params).filter(atb__isnull=False, atb__gte=params.start_at, atb__lt=params.end_at)
    calls = list(qs.select_related("vessel", "berth", "agency").prefetch_related("measurements__values").order_by("atb"))
    quantities = rights.measurements_visible(actor) or actor.has("TER", "INS")
    full = rights.can_see_full_call(actor)
    mine = can_open(actor)
    rows, links, gaps, rates, nets = [], [], [], [], []
    causes = defaultdict(lambda: [0, 0.0])
    stops_total, beyond = 0.0, 0
    protests_total, disputes_total, disputes_open = 0, 0, 0
    for call in calls:
        # letters of protest and disputes (EXG-M-16): those this reader reads on the call, never more
        try:
            reader = actor_for_call(call, user=actor.user)
            protests = sum(1 for d in rights.visible_documents(reader, call) if d.type.code == "PROTEST" and d.status != "CANCELLED")
            disputes = [d for d in call.disputes.all() if rights.dispute_header_visible(reader, d)]
        except NotVisible:
            protests, disputes = 0, []
        protests_total += protests
        disputes_total += len(disputes)
        disputes_open += sum(1 for d in disputes if d.status in ("OPEN", "ANSWERED"))
        sheet = call_reports.time_sheet(call)
        fig = final_figures(call) if quantities else {}
        ship, shore, surveyor = fig.get("ship"), fig.get("shore"), fig.get("surveyor")
        gap = round((shore - ship) / ship * 100, 3) if ship and shore else None
        if gap is not None:
            gaps.append(gap)
            beyond += int(abs(gap) > fig["tolerance"])
        net = sheet["transfer_net_h"]
        quantity = shore or ship
        rate = round(quantity / net, 1) if quantity and net and net > 0 else None
        if rate is not None and fig.get("unit") == "MT":
            rates.append(rate)
        nets.append(net)
        for stop in call_reports.interruptions(call):
            key = (pick(stop["cause"].label_fr, stop["cause"].label_en) if stop["cause"] else _("(cause not stated)"), stop["attribution"] or "")
            causes[key][0] += 1
            causes[key][1] += stop["duration_h"] or 0
            stops_total += stop["duration_h"] or 0
        rows.append([call.berth.code if call.berth_id else "", vessel_label(call.vessel), str(call.agency), operations(call),
                     call.product if full else "", when(call.atb), when(call.atd), ship, shore, surveyor, fig.get("unit", ""), gap,
                     sheet["transfer_gross_h"], sheet["stops_h"] or None, net, rate, protests or None, len(disputes) or None])
        links.append(call_url(call) if call.pk in mine else "")
    sections = [
        kpis(_("Over the period"), [
            (_("Calls berthed"), len(calls)),
            (_("Shore − ship gap — average (%)"), round(sum(gaps) / len(gaps), 3) if gaps else None,
             _("beyond the tolerance: %(n)s") % {"n": beyond}),
            (_("Net transfer — median (h)"), median(nets)),
            (_("Rate — median (MT/h)"), median(rates)),
            (_("Stops (h)"), round(stops_total, 1)),
            (_("Letters of protest"), protests_total),
            (_("Disputes"), disputes_total, _("not closed: %(n)s") % {"n": disputes_open}),
        ]),
        table(_("Calls at the berths"),
              [_("Berth"), _("Vessel"), _("Agency"), _("Operations"), _("Product"), _("All fast"), _("Departure"),
               (_("Ship figure"), "n"), (_("Shore figure"), "n"), (_("Surveyor figure"), "n"), _("Unit"), (_("Shore − ship (%)"), "n"),
               (_("Gross transfer (h)"), "n"), (_("Stops (h)"), "n"), (_("Net transfer (h)"), "n"), (_("Rate (unit/h)"), "n"),
               (_("Protests"), "n"), (_("Disputes"), "n")],
              rows, links=links, empty=_("No call berthed over the period."),
              note=_("The figures are those each side entered for the final quantity; the platform never picks one of them as the reference.")
              if quantities else _("Quantities are read by the roles the port decided (Settings › Report access): they are left out here.")),
        table(_("Stops by cause"), [_("Cause"), _("Attributable to"), (_("Count"), "n"), (_("Hours"), "n")],
              sorted(([k[0], stop_side(k[1]), v[0], round(v[1], 1)] for k, v in causes.items()), key=lambda r: -r[3]),
              empty=_("No stop over the period.")),
    ]
    return params.period_label(), sections


# ================================================================================================ port safety
def safety(actor, params: Params):
    """Incidents, follow-up actions, exercises and meetings over a period — never the security space."""
    from apps.safety import activities as act_svc
    from apps.safety import incidents as inc
    from apps.safety.catalog import category_label
    from apps.safety.models import FollowUpAction

    user = actor.user
    manager = inc.is_manager(actor) or actor.has("SUR")
    incidents = list(inc.visible_to(user).filter(occurred_at__gte=params.start_at, occurred_at__lt=params.end_at)
                     .select_related("vessel").order_by("-occurred_at"))
    by_category, by_severity = defaultdict(int), defaultdict(int)
    for i in incidents:
        by_category[i.category] += 1
        by_severity[i.severity_label] += 1
    delays = [hours(i.acknowledged_at - i.reported_at) for i in incidents if i.acknowledged_at]
    today = timezone.localdate()
    actions = FollowUpAction.objects.filter(port=actor.port, status="OPEN")
    if not manager:
        actions = actions.filter(owner_org=actor.org)
    open_actions = list(actions.select_related("incident", "activity", "owner_org").order_by("due_date")[:200])
    activities = list(act_svc.visible_to(user).filter(starts_at__gte=params.start_at, starts_at__lt=params.end_at).order_by("starts_at"))
    held = [a for a in activities if a.status in ("HELD", "CLOSED")]
    results = {"SATISFACTORY": _("satisfactory"), "TO_IMPROVE": _("to improve"), "INSUFFICIENT": _("insufficient")}
    states = {"OK": _("up to date"), "DUE_SOON": _("due soon"), "OVERDUE": _("overdue"), "GAP_BREACH": _("longest gap exceeded"),
              "NEVER": _("never held")}
    sections = [
        kpis(_("Over the period"), [
            (_("Incidents"), len(incidents), _("still open: %(n)s") % {"n": sum(1 for i in incidents if i.is_open)}),
            (_("Reported late"), sum(1 for i in incidents if i.late_notice)),
            (_("Taken over — average (h)"), average(delays)),
            (_("Open actions"), len(open_actions), _("overdue: %(n)s") % {"n": sum(1 for a in open_actions if a.due_date and a.due_date < today)}),
            (_("Activities planned"), len(activities)), (_("Activities held"), len(held)),
        ]),
        table(_("Incidents by category"), [_("Category"), (_("Count"), "n")],
              sorted(([category_label(k), v] for k, v in by_category.items()), key=lambda r: -r[1]), empty=_("No incident over the period.")),
        table(_("Incidents by severity"), [_("Severity"), (_("Count"), "n")],
              sorted(([k, v] for k, v in by_severity.items()), key=lambda r: -r[1]), empty=_("No incident over the period.")),
        table(_("Incidents"), [_("Reference"), _("Occurred"), _("Category"), _("Severity"), _("Vessel"), _("Place"), _("State"), _("Reported late")],
              [[i.reference, when(i.occurred_at), i.category_label, i.severity_label, i.vessel_label or (i.vessel.name if i.vessel_id else ""),
                i.location, i.get_status_display(), _("yes") if i.late_notice else ""] for i in incidents],
              links=[reverse("safety:incident_detail", args=[i.pk]) for i in incidents], empty=_("No incident over the period.")),
        table(_("Open follow-up actions"), [_("Action"), _("Owner"), _("Due"), _("Origin"), _("Overdue")],
              [[a.description[:140], a.owner_label or (str(a.owner_org) if a.owner_org_id else ""), a.due_date.strftime("%d/%m/%Y") if a.due_date else "",
                (a.incident.reference if a.incident_id else (a.activity.reference if a.activity_id else "")),
                _("yes") if a.due_date and a.due_date < today else ""] for a in open_actions], empty=_("No open action.")),
        table(_("Exercises, training, audits and meetings"), [_("Date"), _("Reference"), _("Kind"), _("Title"), _("State"), _("Result")],
              [[when(a.starts_at), a.reference, a.type.name, a.title, a.get_status_display(),
                results.get((a.evaluation or {}).get("result", ""), "") if act_svc.can_read_detail(actor, a) else ""] for a in activities],
              links=[reverse("safety:activity_detail", args=[a.pk]) for a in activities], empty=_("No activity over the period.")),
    ]
    if manager:
        sections.append(table(
            _("Where each cycle stands"), [_("Kind"), (_("Every (days)"), "n"), _("Last held"), _("Next planned"), _("Standing")],
            [[c["type"].name, c["type"].interval_days, when(c["last"].held_at) if c["last"] else "",
              when(c["next"].starts_at) if c["next"] else "", states[c["state"]]] for c in act_svc.compliance(actor.port)],
            empty=_("No kind of activity has a frequency.")))
    sections.append(text(_("What this report leaves out"), [
        _("Security incidents and declarations of security are kept encrypted in the security space: they are read there, "
          "by the port security officer and the harbour master, and appear in no report."),
        "" if manager else _("You read the incidents you reported, those shared with your organisation and those of your calls; "
                             "the actions are those your organisation owns."),
    ]))
    return params.period_label(), sections


# ================================================================================================ comparison of durations
def benchmark(actor, params: Params):
    """How long calls take, berth by berth and terminal by terminal: waiting, time alongside before and after the
    transfer, net transfer, rate. Those who run the port read every line; a terminal or an agency reads its own
    calls against the median of the port — an aggregate, shown only when enough calls make it up."""
    everything = PortCall.objects.filter(port=actor.port).exclude(status=CallStatus.DRAFT)
    departed = apply_filters(everything, params).filter(atd__isnull=False, atd__gte=params.start_at, atd__lt=params.end_at)
    calls = list(departed.select_related("berth", "vessel").prefetch_related("parties__organization"))
    wide = manages_port(actor)
    mine = set(calls_in_scope(actor).values_list("pk", flat=True))

    def measures(call):
        sheet = call_reports.time_sheet(call)
        quantity = float(call.quantity) if call.quantity else None
        net = sheet["transfer_net_h"]
        return {"waiting": sheet["waiting_h"], "before": sheet["berth_to_start_h"], "net": net, "stops": sheet["stops_h"] or 0,
                "after": sheet["end_to_departure_h"], "alongside": hours(call.atd - call.atb) if call.atb and call.atd else None,
                "stay": sheet["stay_h"],
                "rate": round(quantity / net, 1) if quantity and net and net > 0 and (call.quantity_unit or "MT") == "MT" else None}

    def line(label, group):
        ms = [measures(c) for c in group]
        return [label, len(group), median(m["waiting"] for m in ms), median(m["before"] for m in ms), median(m["net"] for m in ms),
                round(sum(m["stops"] for m in ms) / len(ms), 1) if ms else None, median(m["after"] for m in ms),
                median(m["alongside"] for m in ms), median(m["stay"] for m in ms), median(m["rate"] for m in ms)]

    columns = [_("Group"), (_("Calls"), "n"), (_("Waiting in the roads (h)"), "n"), (_("Alongside before the transfer (h)"), "n"),
               (_("Net transfer (h)"), "n"), (_("Stops per call (h)"), "n"), (_("Alongside after the transfer (h)"), "n"),
               (_("Time alongside (h)"), "n"), (_("Port stay, arrival to departure (h)"), "n"), (_("Rate (MT/h)"), "n")]
    by_berth, by_terminal = defaultdict(list), defaultdict(list)
    for call in calls:
        by_berth[call.berth.code if call.berth_id else _("(no berth)")].append(call)
        terminals = {p.organization for p in call.parties.all() if p.role == "TER" and p.revoked_at is None}
        for org in terminals or {None}:
            by_terminal[org].append(call)
    enough = len(calls) >= MIN_GROUP
    port_line = line(_("The whole port"), calls) if (wide or enough) else None
    if wide:
        berth_rows = [line(code, group) for code, group in sorted(by_berth.items())]
        terminal_rows = [line(str(org) if org else _("(no terminal named)"), group)
                         for org, group in sorted(by_terminal.items(), key=lambda kv: str(kv[0] or ""))]
        note = _("Medians over the calls that left during the period. A line with few calls says little: read the count first.")
    else:
        own = [c for c in calls if c.pk in mine]
        berth_rows = [line(code, [c for c in group if c.pk in mine]) for code, group in sorted(by_berth.items())
                      if any(c.pk in mine for c in group)]
        terminal_rows = [line(str(actor.org), own)] if own else []
        note = (_("Your calls against the median of the port. The lines of the other organisations are read by those who run the port.")
                if enough else _("Your calls. The median of the port is shown when at least %(n)s calls left during the period.") % {"n": MIN_GROUP})
    own_count = len(calls) if wide else sum(1 for c in calls if c.pk in mine)
    sections = [
        kpis(_("Over the period"), [
            (_("Calls that left"), own_count),
            (_("Waiting in the roads — median of the port (h)"), port_line[2] if port_line else None),
            (_("Net transfer — median of the port (h)"), port_line[4] if port_line else None),
            (_("Time alongside — median of the port (h)"), port_line[7] if port_line else None),
            (_("Port stay — median of the port (h)"), port_line[8] if port_line else None),
            (_("Rate — median of the port (MT/h)"), port_line[9] if port_line else None)]),
        table(_("By berth"), columns, berth_rows, total=port_line, note=note, empty=_("No call left over the period.")),
        table(_("By terminal") if wide else _("Your organisation"), columns, terminal_rows, total=port_line,
              empty=_("No call left over the period.")),
        notices_and_slots([c for c in calls if wide or c.pk in mine], wide),
    ]
    return params.period_label(), sections


NOTICE_HOURS = 72  # the first of the usual notices of arrival (72 / 48 / 24 h)


def notices_and_slots(calls: list, wide: bool) -> dict:
    """How far ahead the calls were announced and how well the plan was kept (EXG-M-16): the notice given by the
    announcement, the arrival against the last estimate, the berthing against the window of its authorization."""
    from apps.registry.models import Authorization

    notice = [hours(c.ata - c.declared_at) for c in calls if c.ata and c.declared_at and c.ata > c.declared_at]
    drift = [abs((c.ata - c.eta).total_seconds()) / 3600 for c in calls if c.ata and c.eta]
    windows: dict[int, list] = defaultdict(list)
    for a in Authorization.objects.filter(call__in=calls, type_code="BERTH"):
        windows[a.call_id].append(a)
    judged = [(c, windows[c.pk]) for c in calls if c.atb and windows.get(c.pk)]
    kept = sum(1 for c, ws in judged if any(w.valid_from <= c.atb <= w.valid_until for w in ws))

    def share(n, total):
        return round(100 * n / total, 1) if total else None

    rows = [
        [_("Announcement before the arrival — median (h)"), median(notice), len(notice)],
        [_("Announced at least %(n)s h before the arrival (%%)") % {"n": NOTICE_HOURS}, share(sum(1 for h in notice if h >= NOTICE_HOURS), len(notice)), len(notice)],
        [_("Arrival against the last estimate declared — median gap (h)"), median(round(d, 1) for d in drift), len(drift)],
        [_("Berthed inside the window of the berthing authorization (%)"), share(kept, len(judged)), len(judged)],
    ]
    return table(_("Notices and slots") if wide else _("Notices and slots — your calls"), [_("Indicator"), (_("Value"), "n"), (_("Calls counted"), "n")], rows,
                 note=_("Over the calls that left during the period. A call counts for an indicator when the registry holds the two times it compares."))


# ================================================================================================ call file
def call_file(actor, params: Params):
    """One call from the announcement to the departure, on a few pages: identity, times, parties, tasks, milestones,
    requests, documents, stops, quantities. Each part follows the reader's rights on that call — a partial access
    reads the parts it was given."""
    call = params.call
    if call is None:
        return _("Choose a call"), [text(_("Which call?"), [
            _("Enter the reference of a call in the filter above. You read the calls on which your organisation holds a role.")])]
    try:
        reader = actor_for_call(call, user=actor.user)
    except NotVisible:
        return _("Choose a call"), [text(_("Not your call"), [_("Your organisation holds no role on the call you asked for.")])]
    if not rights.draft_visible(reader, call):
        return _("Choose a call"), [text(_("Not your call"), [_("Your organisation holds no role on the call you asked for.")])]
    tabs = rights.allowed_tabs(reader, call)

    def allowed(tab: str) -> bool:
        return tabs is None or tab in tabs

    full = rights.can_see_full_call(reader)
    sheet = call_reports.time_sheet(call)
    vessel = call.vessel
    area = call.berth.code if call.berth_id else (call.requested_berth.code if call.requested_berth_id else call.get_requested_berth_kind_display())
    sections = [
        kpis(_("The call"), [
            (_("Vessel"), vessel.name, " · ".join(x for x in (f"IMO {vessel.imo}" if vessel.imo else "", vessel.flag, vessel.get_vessel_kind_display()) if x)),
            (_("Agency"), str(call.agency)),
            (_("State"), call.get_status_display()),
            (_("Operations"), operations(call) or "—", str(area)),
            (_("Cargo"), (call.product or call.get_cargo_kind_display()) if full else "—", board.quantity_label(call) if full else ""),
            (_("Voyage"), call.voyage_number or "—", " → ".join(x for x in (call.last_port, call.next_port) if x)),
        ]),
        table(_("Times"), [_("Moment"), _("Estimated"), _("Actual")], [
            [_("Arrival"), when(call.eta), when(call.ata)],
            [_("Notice of readiness tendered"), "", when(call.nor_at)],
            [_("All fast"), when(call.etb), when(call.atb)],
            [_("Start of transfer"), when(call.ets), when(call.t0)],
            [_("End of transfer"), when(call.etc), when(call.t1)],
            [_("Departure"), when(call.etd), when(call.atd)],
        ]),
        table(_("Durations"), [_("Interval"), (_("Hours"), "n")], [
            [_("Waiting in the roads (arrival to all fast)"), sheet["waiting_h"]],
            [_("Notice of readiness to all fast"), sheet["nor_to_berth_h"]],
            [_("Alongside before the transfer"), sheet["berth_to_start_h"]],
            [_("Transfer, gross"), sheet["transfer_gross_h"]],
            [_("Stops"), sheet["stops_h"] or None],
            [_("Transfer, net"), sheet["transfer_net_h"]],
            [_("Alongside after the transfer"), sheet["end_to_departure_h"]],
            [_("Stay in the port"), sheet["stay_h"]],
        ], note=_("Computed from the milestones recorded on the call; an empty line is a time not recorded yet.")),
    ]
    if allowed("parties"):
        parties = call.parties.filter(revoked_at__isnull=True).select_related("organization").order_by("role", "organization__name")
        sections.append(table(_("Parties"), [_("Role"), _("Organisation"), _("Since"), _("Access")],
                              [[role_label(p.role), str(p.organization), when(p.valid_from), p.get_access_display()] for p in parties]))
    if allowed("taches"):
        tasks = list(rights.visible_tasks(reader, call))
        by_role = defaultdict(lambda: [0, 0, 0, 0])
        for t in tasks:
            row = by_role[t.role]
            row[0] += 1
            row[1] += int(t.status == TaskStatus.DONE)
            row[2] += int(t.status == TaskStatus.PENDING)
            row[3] += int(t.status == TaskStatus.PENDING and t.alert_level in (AlertLevel.LATE, AlertLevel.ESCALATED))
        sections.append(table(_("Tasks by role"), [_("Role"), (_("Tasks"), "n"), (pgettext("count", "Done"), "n"), (_("To do"), "n"), (pgettext("count", "Late"), "n")],
                              [[role_name(role), *row] for role, row in sorted(by_role.items())],
                              total=[_("Total"), *[sum(r[i] for r in by_role.values()) for i in range(4)]] if by_role else None,
                              empty=_("No task to read on this call.")))
        todo = [t for t in tasks if t.status == TaskStatus.PENDING and t.criticality == Criticality.BLOCKING]
        sections.append(table(_("Blocking tasks still to do"), [_("Task"), _("Answerable"), _("Due"), _("Level")],
                              [[f"{t.template_code} {t.number} — {pick(t.title_fr, t.title_en)}"[:140], role_name(t.role), when(t.due_at),
                                t.get_alert_level_display()] for t in todo],
                              links=[f"{call_url(call)}?tab=taches#t{t.pk}" for t in todo], empty=_("No blocking task is waiting.")))
    if allowed("jalons"):
        milestones = [m for m in rights.visible_milestones(reader, call) if not m.is_conflict]
        sections.append(table(_("Milestones"), [_("Declared at"), _("Fact"), _("Recorded by"), _("Cause"), _("Note")],
                              [[when(m.declared_at), pick(m.type.label_fr, m.type.label_en), m.emitter_label,
                                pick(m.cause.label_fr, m.cause.label_en) if m.cause_id else "",
                                " · ".join(x for x in (_("deferred entry") if m.deferred else "", _("rectification") if m.is_rectification else "") if x)]
                               for m in sorted(milestones, key=lambda m: (m.declared_at, m.recorded_at))],
                              empty=_("No milestone recorded yet.")))
        if full:
            stops = call_reports.interruptions(call)
            sections.append(table(_("Stops"), [_("From"), _("To"), (_("Hours"), "n"), _("Cause"), _("Attributable to"), _("Countersigned")],
                                  [[when(s["start"].declared_at), when(s["end"].declared_at) if s["end"] else "", s["duration_h"],
                                    pick(s["cause"].label_fr, s["cause"].label_en) if s["cause"] else "", stop_side(s["attribution"]),
                                    _("yes") if s["established"] else ""] for s in stops], empty=_("No stop recorded.")))
    if allowed("demandes"):
        requests = sorted(rights.visible_requests(reader, call), key=lambda q: q.created_at)
        sections.append(table(_("Requests"), [_("Request"), _("Kind"), _("State"), _("Submitted"), _("Decided"), _("By")],
                              [[q.reference, q.type.label, q.get_status_display(), when(q.submitted_at), when(q.decided_at),
                                role_label(q.decision_role) if q.decision_role else ""] for q in requests],
                              links=[f"{call_url(call)}?tab=demandes#r{q.pk}" for q in requests], empty=_("No request to read on this call.")))
    if allowed("documents"):
        documents = sorted(rights.visible_documents(reader, call), key=lambda d: d.created_at)
        sections.append(table(_("Documents"), [_("Kind"), _("Title"), (_("Version"), "n"), _("State"), _("Issued by"), _("Date"), _("Fingerprint")],
                              [[pick(d.type.label_fr, d.type.label_en), d.title, d.version, d.get_status_display(), d.issuer_label,
                                when(d.issued_at or d.created_at), d.sha256[:12]] for d in documents],
                              links=[f"{call_url(call)}?tab=documents#d{d.pk}" for d in documents],
                              empty=_("No document to read on this call."),
                              note=_("The fingerprint is the beginning of the SHA-256 of the file: the whole of it is on the document itself.")))
    if allowed("mesures") and (rights.measurements_visible(reader) or reader.has("NAV", "TER", "INS")):
        rows = []
        for m in call.measurements.all():
            values = m.current_values()
            gap = m.discrepancy()
            rows.append([m.get_kind_display(), m.product, m.unit, *[float(values[p].value) if p in values else None for p in ("SHIP", "SHORE", "SURVEYOR")],
                         round(float(gap["percent"]), 3) if gap and gap["percent"] is not None else None,
                         _("beyond the tolerance") if gap and gap["exceeds"] else ""])
        sections.append(table(_("Quantities"), [_("Measurement"), _("Product"), _("Unit"), (_("Ship figure"), "n"), (_("Shore figure"), "n"),
                                                (_("Surveyor figure"), "n"), (_("Ship − shore (%)"), "n"), _("Remark")],
                              rows, empty=_("No quantity measured yet."),
                              note=_("Each side enters its own figure; the platform never picks one of them as the reference.")))
    if full:
        from apps.terminal.services import parcels_of

        parcels = parcels_of(call)
        if parcels["parcels"]:
            sections.append(table(
                _("Parcels of cargo"), [(_("No."), "n"), _("Product"), (_("Quantity"), "n"), _("Unit"), _("Shipper"), _("Consignee"), _("Bill of lading"),
                                        (_("B/L quantity"), "n"), (_("Outturn"), "n"), (_("Difference (%)"), "n"), _("Stowage")],
                [[p.number, p.product, float(p.quantity) if p.quantity is not None else None, p.unit, p.shipper, p.consignee, p.bl_number,
                  float(p.bl_quantity) if p.bl_quantity is not None else None, float(p.outturn_quantity) if p.outturn_quantity is not None else None,
                  p.difference["percent"] if p.difference else None, p.stowage] for p in parcels["parcels"]],
                total=[_("Total"), "", float(parcels["total"]), parcels["unit"], "", "", "", float(parcels["bl_total"]) if parcels["bl_total"] is not None else None,
                       float(parcels["outturn_total"]) if parcels["outturn_total"] is not None else None, "", ""]))
    if reader.has("AGE", "CAP", "APO", "DIR") and full:
        basis = call.billing_basis()
        sections.append(table(_("Facts for billing"), [_("Fact"), _("Value")], [
            [_("Validity of the announcement (days)"), basis["validity_days"]],
            [_("Announcement valid until"), when(basis["valid_until"])],
            [_("Arrived"), when(basis["arrived_at"])], [_("Departed"), when(basis["departed_at"])],
            [_("Hours in the port"), basis["hours_in_port"]],
            [_("Hours beyond the validity"), basis["overrun_hours"]],
        ], note=_("Facts of the registry the invoices rest on.")))
    subtitle = f"{call.reference} — {vessel_label(vessel)}"
    return subtitle, sections


# ================================================================================================ catalogue
register(Spec("RPT_DAILY", "situation", ("Situation journalière du port", "Daily situation of the port"),
              ("Les navires à quai, en rade, attendus et partis ; les demandes en attente de décision, les tâches bloquantes en retard, "
               "les incidents ouverts.",
               "Vessels alongside, in the roads, expected and gone; requests awaiting a decision, late blocking tasks, open incidents."),
              ("berth", "agency", "cargo"), daily, frequency="DAILY"))
register(Spec("RPT_CALL", "escale", ("Dossier d'escale", "Call file"),
              ("Une escale de l'annonce au départ : temps, parties, tâches, jalons, demandes, documents, arrêts, quantités.",
               "One call from the announcement to the departure: times, parties, tasks, milestones, requests, documents, stops, quantities."),
              ("call",), call_file, frequency=""))
register(Spec("RPT_ACTIVITY", "activite", ("Activité du port", "Port activity"),
              ("Escales, tonnages, attente en rade, durées, interruptions, décisions et tâches sur une période.",
               "Calls, tonnage, waiting in the roads, durations, interruptions, decisions and tasks over a period."),
              ("period", "berth", "terminal", "agency", "cargo"), activity))
register(Spec("RPT_TERMINAL", "terminal", ("Rapport du terminal", "Terminal report"),
              ("Les escales aux postes : chiffres bord, terre et inspecteur, écart, durées de transfert, cadences, arrêts par cause.",
               "The calls at the berths: ship, shore and surveyor figures, gap, transfer times, rates, stops by cause."),
              ("period", "berth", "terminal", "agency", "cargo"), terminal))
register(Spec("RPT_SAFETY", "securite", ("Sécurité du port", "Port safety"),
              ("Incidents par catégorie et gravité, actions de suivi, exercices et réunions, respect des cycles.",
               "Incidents by category and severity, follow-up actions, exercises and meetings, standing of each cycle."),
              ("period",), safety))
register(Spec("RPT_BENCH", "durees", ("Comparaison des durées d'escale", "Comparison of call durations"),
              ("Attente, temps à quai, transfert net et cadence, poste par poste et terminal par terminal.",
               "Waiting, time alongside, net transfer and rate, berth by berth and terminal by terminal."),
              ("period", "berth", "terminal", "cargo"), benchmark))
