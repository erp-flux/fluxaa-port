"""The billing facts of the calls (v1.9, EXG-M-11): what the port, the marine services and the providers invoice
from, read from the registry call by call — the vessel, her times, the cargo, the movements done with the pilots and
tugs that served them, the services carried out — and the port dues the public tariff gives for those facts.

It is the same data on the screen, on paper, in the workbook and through the API (``/api/v1/billing-facts/``): one
function, ``facts()``, feeds them all. Nothing here is an invoice: the amounts are a computation from the tariff, the
port's invoice prevails. A reader gets the calls on which its organisation holds a role, like every report."""
from __future__ import annotations

import math
from datetime import timezone as dt_timezone

from django.urls import reverse
from django.utils.translation import gettext as _

from apps.planning.models import MarineResource, Movement
from apps.registry.models import RequestStatus
from apps.registry.services import rights
from apps.registry.services.context import actor_for_call
from apps.registry.services.errors import NotVisible
from apps.reporting.builders import can_open, final_figures
from apps.reporting.core import Params, Spec, apply_filters, calls_in_scope, kpis, num, register, table, text, when

from . import services


def _hours(start, end) -> float | None:
    return round((end - start).total_seconds() / 3600, 1) if start and end and end > start else None


def facts(actor, params: Params) -> list[dict]:
    """One entry per call that left the port in the period, with everything that is billed from it. Each value is what
    this reader may read elsewhere in the application: the final figure of the cargo for the roles the port named for
    the measurements, the service orders the reader sees on the call."""
    qs = apply_filters(calls_in_scope(actor), params).filter(atd__isnull=False, atd__gte=params.start_at, atd__lt=params.end_at)
    calls = list(qs.select_related("vessel", "berth", "agency", "port").prefetch_related("measurements__values").order_by("atd"))
    measures = rights.measurements_visible(actor)
    dues = services.can_read_proforma(actor)
    resources = {r.pk: r for r in MarineResource.objects.filter(port=actor.port)}
    movements: dict[int, list] = {}
    for m in Movement.objects.filter(call__in=calls, status=Movement.Status.DONE).order_by("done_at"):
        movements.setdefault(m.call_id, []).append(m)
    rows = []
    for call in calls:
        vessel = call.vessel
        figure = final_figures(call) if measures else {}
        final = figure.get("shore") or figure.get("ship")
        in_port = _hours(call.ata, call.atd)
        try:
            reader = actor_for_call(call, user=actor.user)
            executed = [r for r in rights.visible_requests(reader, call) if r.status == RequestStatus.EXECUTED]
        except NotVisible:
            executed = []
        proforma = services.proforma(call) if dues else None
        rows.append({
            "call": call,
            "reference": call.reference,
            "vessel": {"name": vessel.name, "imo": vessel.imo, "flag": vessel.flag, "gt": vessel.gt, "loa_m": float(vessel.loa_m) if vessel.loa_m else None},
            "agency": call.agency.name if call.agency_id else "",
            "berth": call.berth.code if call.berth_id else "",
            "arrived_at": call.ata, "berthed_at": call.atb, "departed_at": call.atd,
            "days_in_port": max(math.ceil(in_port / 24), 1) if in_port is not None else None,
            "waiting_hours": _hours(call.ata, call.atb),
            "hours_alongside": _hours(call.atb, call.atd),
            "cargo_kind": call.cargo_kind, "cargo": call.get_cargo_kind_display() if call.cargo_kind else "", "product": call.product,
            "declared_quantity": float(call.quantity) if call.quantity is not None else None, "declared_unit": call.quantity_unit or "",
            "final_quantity": final, "final_unit": figure.get("unit", "") if final else "", "final_kind": str(figure.get("kind", "")) if final else "",
            # the validity fixed at the announcement is a fact of the bill (v1.10): the days reserved, their end, what
            # ran beyond them — and whether the call was closed within them
            "validity_days": call.validity_days if call.valid_until else None, "valid_from": call.created_at if call.valid_until else None,
            "valid_until": call.valid_until, "overrun_hours": call.billing_basis()["overrun_hours"],
            "closed_within_validity": (not call.billing_basis()["overrun_hours"]) if call.valid_until else None,
            "movements": [{"kind": m.kind, "label": m.get_kind_display(), "done_at": m.done_at, "from": m.place_from, "to": m.place_to,
                           "emergency": m.emergency,
                           "resources": [{"kind": resources[i].kind, "name": resources[i].name, "label": str(resources[i])}
                                         for i in (m.resource_ids or []) if i in resources]}
                          for m in movements.get(call.pk, [])],
            "services": [{"type": r.type.code, "label": r.type.label, "label_fr": r.type.label_fr, "label_en": r.type.label_en,
                          "executed_at": r.executed_at, "provider": r.provider_org.name if r.provider_org_id else ""}
                         for r in sorted(executed, key=lambda r: r.executed_at or r.created_at)],
            "port_dues": None if proforma is None else {
                "currency": proforma["currency"], "total": float(proforma["total"]), "estimated": proforma["estimated"],
                "missing": [{"code": x["item"].code, "basis": x["item"].basis} for x in proforma["missing"]],
                "lines": [{"code": line["item"].code, "label_fr": line["item"].label_fr, "label_en": line["item"].label_en,
                           "section": line["item"].section, "basis": line["item"].basis, "quantity": float(line["quantity"]),
                           "rate": float(line["rate"]), "amount": float(line["amount"]), "minimum_applied": bool(line["minimum_applied"])}
                          for line in proforma["lines"]]},
        })
    return rows


def as_json(rows: list[dict]) -> list[dict]:
    """The same facts for a machine: dates in ISO 8601 (UTC), codes instead of words — the words that are kept (a
    request type, a tariff line) come in the two languages of the port, so that the answer does not depend on the
    language of the account that asks."""
    def iso(value):
        return value.astimezone(dt_timezone.utc).isoformat().replace("+00:00", "Z") if value else None

    out = []
    for row in rows:
        item = {k: v for k, v in row.items() if k not in ("call", "cargo", "final_kind")}
        for key in ("arrived_at", "berthed_at", "departed_at", "valid_from", "valid_until"):
            item[key] = iso(row[key])
        item["movements"] = [{**{k: v for k, v in m.items() if k != "label"}, "done_at": iso(m["done_at"]),
                              "resources": [{"kind": x["kind"], "name": x["name"]} for x in m["resources"]]} for m in row["movements"]]
        item["services"] = [{**{k: v for k, v in s.items() if k != "label"}, "executed_at": iso(s["executed_at"])} for s in row["services"]]
        out.append(item)
    return out


def billing(actor, params: Params):
    """The facts the calls departed in the period are billed from, and the port dues the public tariff gives for them."""
    rows = facts(actor, params)
    openable = can_open(actor)
    measures = rights.measurements_visible(actor)
    with_dues = bool(rows) and rows[0]["port_dues"] is not None
    currency = rows[0]["port_dues"]["currency"] if with_dues else ""
    lines, links, services_rows = [], [], []
    for r in rows:
        call = r["call"]
        moves = r["movements"]
        tugs = sum(1 for m in moves for x in m["resources"] if x["kind"] == MarineResource.Kind.TUG)
        line = [r["reference"], r["vessel"]["name"], r["vessel"]["imo"], r["vessel"]["flag"], r["vessel"]["gt"], r["vessel"]["loa_m"], r["agency"], r["berth"],
                when(r["arrived_at"]), when(r["berthed_at"]), when(r["departed_at"]), r["days_in_port"], r["waiting_hours"], r["hours_alongside"],
                r["validity_days"], when(r["valid_until"]), r["overrun_hours"],
                r["product"] or str(r["cargo"]).split(" (")[0], r["declared_quantity"], r["declared_unit"]]
        if measures:
            line.append(r["final_quantity"])
        line += [len(moves), tugs, len(r["services"])]
        if with_dues:
            line.append(r["port_dues"]["total"] if r["port_dues"]["lines"] else None)
        lines.append(line)
        links.append(reverse("registry:call_detail", args=[call.pk]) if call.pk in openable else "")
        for m in moves:
            services_rows.append((m["done_at"], [when(m["done_at"]), r["reference"], r["vessel"]["name"],
                                                 str(m["label"]) + (" — " + _("emergency") if m["emergency"] else ""),
                                                 ", ".join(x["label"] for x in m["resources"]) or "—", " → ".join(x for x in (m["from"], m["to"]) if x)]))
        for s in r["services"]:
            services_rows.append((s["executed_at"], [when(s["executed_at"]), r["reference"], r["vessel"]["name"], str(s["label"]), s["provider"] or "—", ""]))
    columns = [_("Call"), _("Vessel"), "IMO", _("Flag"), ("GT", "n"), (_("Length overall (m)"), "n"), _("Agency"), _("Berth"), _("Arrived"), _("Berthed"),
               _("Departure"),
               (_("Days in port"), "n"), (_("Waiting (h)"), "n"), (_("Alongside (h)"), "n"),
               (_("Validity of the announcement (days)"), "n"), _("Valid until"), (_("Beyond the validity (h)"), "n"),
               _("Cargo"), (_("Declared quantity"), "n"), _("Unit")]
    if measures:
        columns.append((_("Final figure"), "n"))
    columns += [(_("Movements done"), "n"), (_("Tugs"), "n"), (_("Services carried out"), "n")]
    if with_dues:
        columns.append((_("Port dues, pro forma (%(c)s)") % {"c": currency}, "n"))
    total_gt = sum(r["vessel"]["gt"] or 0 for r in rows)
    tonnes = sum(r["declared_quantity"] or 0 for r in rows if (r["declared_unit"] or "MT") == "MT")
    figures = [(_("Calls departed"), len(rows)), (_("Gross tonnage, total"), num(total_gt, 0) if rows else None),
               (_("Days in port, total"), sum(r["days_in_port"] or 0 for r in rows)),
               (_("Days of validity announced, total"), sum(r["validity_days"] or 0 for r in rows)),
               (_("Calls beyond their validity"), sum(1 for r in rows if r["overrun_hours"])),
               (_("Hours alongside, total"), num(sum(r["hours_alongside"] or 0 for r in rows), 1)),
               (_("Declared cargo (t)"), num(tonnes, 0) if tonnes else None),
               (_("Movements done"), sum(len(r["movements"]) for r in rows)), (_("Services carried out"), sum(len(r["services"]) for r in rows))]
    if with_dues:
        figures.append((_("Port dues, pro forma (%(c)s)") % {"c": currency}, num(sum(r["port_dues"]["total"] for r in rows), 2)))
    incomplete = [r["reference"] for r in rows if r["port_dues"] and r["port_dues"]["missing"]]
    notes = [_("The calls listed are those that left the port in the period: their facts are final. Times are those recorded in the registry, "
               "countersigned or not; quantities are those declared by the agency%(final)s.")
             % {"final": _(" and the final figure agreed at the berth") if measures else ""},
             _("The validity is the number of days fixed when the call was announced: the port bills on it whether the call closed before "
               "its end or not, and what ran beyond it is shown apart."),
             _("The port dues are computed from the public tariff of the port for these facts. They are a check, not an invoice: the invoice "
               "of the port prevails.") if with_dues else _("Amounts are not part of this report: it gives the facts an invoice is checked against.")]
    if incomplete:
        notes.append(_("Port dues incomplete for %(calls)s: a fact the tariff needs is missing (gross tonnage, length, quantity).") % {"calls": ", ".join(incomplete)})
    sections = [
        kpis(_("The period"), figures),
        table(_("Facts of each call"), columns, lines, links=links, empty=_("No call left the port in this period.")),
        table(_("Movements and services of these calls"), [_("Done on"), _("Call"), _("Vessel"), _("Movement or service"), _("Carried out by"), _("From, to")],
              [row for _at, row in sorted(services_rows, key=lambda pair: (pair[0] is None, pair[0]))],
              empty=_("No movement marked as done nor service order carried out on these calls.")),
        text(_("How to read these facts"), notes),
    ]
    return params.period_label(), sections


register(Spec("RPT_BILLING", "facturation", ("Faits de facturation des escales", "Billing facts of the calls"),
              ("Par escale partie sur la période : navire, temps, cargaison, mouvements faits et moyens nautiques, services exécutés, droits de port "
               "calculés au barème. Le même contenu est servi aux logiciels de facturation par l'API.",
               "For each call departed in the period: vessel, times, cargo, movements done and the pilots and tugs that served them, services "
               "carried out, port dues computed from the tariff. The same content is served to billing software through the API."),
              ("period", "berth", "terminal", "agency", "cargo"), billing))
