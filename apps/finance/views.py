"""Screens of the money around a call (v1.9): the port's tariff, the pro forma of port dues, the port account an
agency keeps for its principal, and the laytime simulator."""
from __future__ import annotations

import re
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.ai import client as ai_client
from apps.ai import services as ai
from apps.ai import views as ai_views
from apps.core.dates import parse_date
from apps.core.models import Berth
from apps.core.roles import role_label
from apps.registry.labels import STOP_SIDES
from apps.registry.models import CargoKind
from apps.registry.services import journal, rights
from apps.registry.services.context import port_actor
from apps.registry.services.errors import PermissionRefused, RuleViolation
from apps.registry.views import resolve, web_action
from apps.reporting import core as papers
from apps.reporting import render as files
from apps.reporting.core import kpis, table, text, when

from . import laytime, services
from .models import AccountLine, LaytimeScenario, PortAccount, Section, TariffItem

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _head(label) -> str:
    """“Liquid bulk (petroleum, chemicals…)” → “Liquid bulk”: the head of a catalogue label, for a table cell."""
    return re.split(r" \(|, | ?: ", str(label))[0]


def _paper_response(request, paper: dict, template_context: dict):
    fmt = request.GET.get("format", "")
    if fmt == "pdf":
        response = HttpResponse(files.to_pdf(paper), content_type="application/pdf")
    elif fmt == "xlsx":
        response = HttpResponse(files.to_xlsx(paper), content_type=XLSX)
    else:
        wide = any(sec["kind"] == "table" and len(sec["columns"]) > files.WIDE_COLUMNS for sec in paper["sections"])
        return render(request, "finance/paper.html", {"report": paper, "wide": wide, **template_context})
    response["Content-Disposition"] = f'attachment; filename="{files.filename(paper, fmt)}"'
    return response


# ================================================================================================ hub and tariff
@login_required
def hub(request):
    try:
        actor = port_actor(request.user)
    except PermissionRefused:
        raise Http404
    rows = services.accounts_for(request.user)
    mine = rights.call_queryset_for_user(request.user)
    without = []
    if actor.has("AGE"):
        opened = {a.call_id for a, _side in rows}
        # the calls an account is still likely to be opened for: those under way, and those gone for less than 45 days
        # (the final account follows the departure); an older call keeps its account page, reached from the call
        recent = timezone.now() - timedelta(days=45)
        without = [c for c in mine.filter(agency=actor.org).exclude(status__in=("DRAFT", "CANCELLED", "REJECTED", "EXPIRED"))
                   .select_related("vessel").order_by("-eta")[:60]
                   if c.pk not in opened and (c.status not in ("CLOSED", "ARCHIVED") or (c.atd or c.eta) >= recent)][:20]
    waiting = [a for a, side in rows if side == "PRINCIPAL" and a.status == "FDA_SENT"]
    return render(request, "finance/hub.html", {
        "rows": [{"account": a, "side": side, "totals": services.totals(a)} for a, side in rows], "without": without, "waiting": waiting,
        "agent": actor.has("AGE"), "principal": actor.has("COM"), "simulator": actor.has("AGE", "COM"),
        "account_states": [(value, label) for value, label in PortAccount.Status.choices if any(a.status == value for a, _s in rows)],
        "tariff_count": TariffItem.objects.filter(port=actor.port, is_active=True).count(),
        "calls": mine.exclude(status="DRAFT").select_related("vessel").order_by("-eta")[:25] if actor.has(*services.PROFORMA_ROLES) else []})


@login_required
def tariff(request):
    """The tariff of the port, as the port administrator keeps it: public to the port community."""
    port = request.user.port
    if port is None:
        raise Http404
    items = list(TariffItem.objects.filter(port=port, is_active=True))
    met = {i.section for i in items}
    cargo, areas = dict(CargoKind.choices), dict(Berth.Kind.choices)
    for item in items:
        # words, not the codes of the catalogue; and the count of a “per movement” line read as a sentence (the label
        # of the choice says “number below”, which only makes sense on the form of the administrator)
        item.applies = " · ".join(filter(None, [
            ", ".join(_head(cargo.get(code, code)) for code in item.cargo_kinds) or _("every cargo"),
            ", ".join(_head(areas.get(code, code)) for code in item.berth_kinds)]))
        if item.basis in (TariffItem.Basis.MOVE, TariffItem.Basis.UNIT):
            word = services.basis_words(item)
            item.basis_text = (_("%(basis)s — %(n)s for an ordinary call") % {"basis": word, "n": services.short(item.default_quantity)}
                               if item.default_quantity else word)
        else:
            item.basis_text = services.basis_words(item)
        item.rate_text = services.short(item.rate)
    return render(request, "finance/tariff.html", {"items": items, "port": port,
                                                   "sections": [(value, label) for value, label in Section.choices if value in met]})


# ================================================================================================ pro forma of port dues
@login_required
@web_action
def proforma(request, pk):
    call, actor = resolve(request, pk)
    if not services.can_read_proforma(actor):
        raise Http404
    data = services.proforma(call)
    q = data["quantities"]
    rows = [[r["section"], r["label"], r["basis"], r["reading"], float(r["rate"]), float(r["amount"]),
             _("minimum charge applied") if r["minimum_applied"] else ""] for r in data["lines"]]
    sections = [
        kpis(_("The call"), [(_("Vessel"), call.vessel.name, f"IMO {call.vessel.imo}"),
                             (_("Gross tonnage (GT)"), float(q["gt"]) if q["gt"] else None), (_("Length overall (m)"), float(q["loa"]) if q["loa"] else None),
                             (_("Days in the port"), float(q["days_in_port"]) if q["days_in_port"] else None),
                             (_("Validity of the announcement (days)"), float(q["validity_days"]) if q["validity_days"] else None,
                              _("until %(date)s") % {"date": timezone.localtime(q["valid_until"]).strftime("%d/%m/%Y %H:%M")} if q["valid_until"] else ""),
                             (_("Beyond the validity (days)"), float(q["overrun_days"]) if q["overrun_days"] else None),
                             (_("Hours alongside"), float(q["hours_alongside"]) if q["hours_alongside"] else None),
                             (_("Cargo (t)"), float(q["tonnes"]) if q["tonnes"] else None)]),
        table(_("Port dues from the tariff of the port"),
              [_("Section"), _("Charge"), _("Basis"), _("Quantity"), (_("Rate"), "n"), (_("Amount (%(c)s)") % {"c": data["currency"]}, "n"), _("Remark")],
              rows, total=[_("Total"), "", "", "", "", float(data["total"]), ""], empty=_("The port has not published its tariff on the platform yet."),
              note=_("Computed from the estimated times of the call: it will change with the actual times.") if data["estimated"]
              else _("Computed from the actual times of the call.")),
    ]
    if data["missing"]:
        sections.append(table(_("Charges not computed"), [_("Charge"), _("What is missing")],
                              [[m["item"].label, m["lack"]] for m in data["missing"]],
                              note=_("Complete the vessel's file or the call and open this page again.")))
    sections.append(text(_("What this paper is"), [
        _("An estimate computed by the platform from the tariff the port published. It is not an invoice: the invoice of the port prevails.")]))
    paper = papers.paper(call.port, actor.label, code="PROFORMA", title=_("Pro forma of port dues"),
                         subtitle=f"{call.reference} — {call.vessel.name}", sections=sections, scope=_("The call named above."))
    journal.audit(port=call.port, call=call, user=actor.user, action="view", object_kind="proforma", request=request)
    return _paper_response(request, paper, {"call": call, "back": f"/escales/{call.pk}/", "kind": "proforma"})


# ================================================================================================ the port account
def _account_paper(account: PortAccount, actor, which: str) -> dict:
    call = account.call
    final = which == "fda"
    t = services.totals(account)
    lines = [line for line in account.lines.all() if line.cancelled_at is None and (final or line.estimated is not None)]
    c = account.currency
    if final:
        columns = [_("Section"), _("Line"), _("Supplier"), _("Invoice"), (_("Estimate (%(c)s)") % {"c": c}, "n"), (_("Final (%(c)s)") % {"c": c}, "n"),
                   (_("Difference"), "n"), _("Voucher")]
        rows = [[line.get_section_display(), line.label, line.supplier, " ".join(x for x in (line.invoice_number, line.invoice_date.strftime("%d/%m/%Y") if line.invoice_date else "") if x),
                 float(line.estimated) if line.estimated is not None else None, float(line.final) if line.final is not None else None,
                 float(line.variance) if line.variance is not None else None, _("attached") if line.voucher else ""] for line in lines]
        total = [_("Total"), "", "", "", float(t["estimated"]), float(t["final"]) if t["final"] is not None else None,
                 float(t["variance"]) if t["variance"] is not None else None, ""]
    else:
        columns = [_("Section"), _("Line"), _("Basis"), (_("Estimate (%(c)s)") % {"c": c}, "n")]
        rows = [[line.get_section_display(), line.label, line.basis_note, float(line.estimated)] for line in lines]
        total = [_("Total"), "", "", float(t["estimated"])]
    figures = [(_("Total of the estimate (%(c)s)") % {"c": c}, float(t["estimated"]))]
    if final:
        figures += [(_("Total of the final account (%(c)s)") % {"c": c}, float(t["final"]) if t["final"] is not None else None,
                     _("difference: %(p)s %%") % {"p": t["variance_pct"]} if t["variance_pct"] is not None else ""),
                    (_("Advance received (%(c)s)") % {"c": c}, float(t["advance"])),
                    (_("Balance due to the agency (%(c)s)") % {"c": c} if (t["balance"] or 0) >= 0 else _("Balance due to the principal (%(c)s)") % {"c": c},
                     abs(float(t["balance"])) if t["balance"] is not None else None)]
    elif account.advance_requested:
        figures.append((_("Advance requested (%(c)s)") % {"c": c}, float(account.advance_requested)))
    sections = [kpis(_("The account"), figures),
                table(_("Final disbursement account") if final else _("Estimate of the disbursements"), columns, rows, total=total)]
    if final and account.status == PortAccount.Status.APPROVED:
        sections.append(text(_("Approval"), [_("Approved by %(who)s on %(when)s.") % {"who": account.approved_by_label, "when": when(account.approved_at)}]))
    title = _("Final port account (FDA)") if final else _("Estimate of the port account (PDA)")
    return papers.paper(call.port, actor.label, code="FDA" if final else "PDA", title=title, subtitle=f"{call.reference} — {call.vessel.name}",
                        sections=sections, scope=_("Account kept by %(agency)s for its principal: private to the two of them.") % {"agency": account.agency},
                        filters=[(_("Agency"), str(account.agency)), (_("State"), account.get_status_display())])


def _trail(account: PortAccount, side: str) -> list[dict]:
    """The trail as each side reads it: the principal sees what was sent to it — never a final amount before the
    final account was sent."""
    rows = []
    for event in account.events.all():
        final_known = event.kind in ("FDA_SENT", "QUERIED", "APPROVED")
        if side == "PRINCIPAL" and event.kind == "OPENED":
            continue
        final = event.totals.get("final")
        rows.append({"event": event, "estimated": event.totals.get("estimated"),
                     "final": final if final not in (None, "None") and (side == "AGENT" or final_known) else None,
                     # the amount received, written by the page in the figures of the reader (the event keeps "23242.00 USD")
                     "advance": event.totals.get("advance") if event.kind == "ADVANCE" else None})
    return rows


@login_required
@web_action
def account(request, pk):
    call, actor = resolve(request, pk)
    side = services.account_side(actor, call)
    if not side:
        raise Http404
    acc = services.get_account(call)
    if side == "PRINCIPAL" and (acc is None or acc.status == PortAccount.Status.DRAFT):
        raise Http404  # nothing was sent to the principal yet
    if request.method == "POST":
        post, do = request.POST, request.POST.get("do", "")
        if do == "open":
            services.open_account(call, actor, currency=post.get("currency", ""))
        elif acc is None:
            raise Http404
        elif do == "add":
            services.add_line(acc, actor, section=post.get("section", ""), label=post.get("label", ""), estimated=post.get("estimated"),
                              final=post.get("final"), supplier=post.get("supplier", ""), invoice_number=post.get("invoice_number", ""),
                              invoice_date=parse_date(post.get("invoice_date") or ""), note=post.get("note", ""), voucher=request.FILES.get("voucher"))
        elif do in ("line", "withdraw", "read"):
            line = get_object_or_404(AccountLine, pk=post.get("line"), account=acc)
            if do == "withdraw":
                services.withdraw_line(line, actor)
            elif do == "read":
                try:
                    run = ai.read_invoice(line, actor)
                    ai_views.remember_key(request, f"voucher:{line.pk}", run.pk)
                    messages.info(request, _("The assistant read the voucher: check each value against it, then save the line."))
                except ai_client.AssistantUnavailable as exc:
                    messages.error(request, _("The assistant could not complete this request: %(e)s") % {"e": exc})
                return redirect(f"/escales/{call.pk}/compte/#l{line.pk}")
            else:
                services.update_line(line, actor, estimated=post.get("estimated") if "estimated" in post else None, final=post.get("final"),
                                     supplier=post.get("supplier"), invoice_number=post.get("invoice_number"),
                                     invoice_date=parse_date(post.get("invoice_date") or "") if "invoice_date" in post else None,
                                     note=post.get("note"), voucher=request.FILES.get("voucher"), label=post.get("label"))
        elif do == "send_estimate":
            services.send_estimate(acc, actor, advance=post.get("advance"))
        elif do == "advance":
            services.record_advance(acc, actor, amount=post.get("amount"), received_on=parse_date(post.get("received_on") or ""))
        elif do == "send_final":
            services.send_final(acc, actor)
        elif do == "approve":
            services.approve(acc, actor)
        elif do == "query":
            services.query(acc, actor, post.get("text", ""))
        else:
            raise RuleViolation(_("Unknown action."))
        messages.success(request, _("Recorded."))
        return redirect(f"/escales/{call.pk}/compte/")
    if acc is not None and request.GET.get("paper") in ("pda", "fda"):
        which = request.GET["paper"]
        if which == "fda" and side == "PRINCIPAL" and acc.fda_sent_at is None:
            raise Http404
        journal.audit(port=call.port, call=call, user=actor.user, action="view", object_kind="port_account", detail=which, request=request)
        return _paper_response(request, _account_paper(acc, actor, which), {"call": call, "back": f"/escales/{call.pk}/compte/", "kind": which})
    journal.audit(port=call.port, call=call, user=actor.user, action="view", object_kind="port_account", request=request)
    lines = []
    if acc is not None:
        for line in acc.lines.all():
            if side == "PRINCIPAL" and (line.cancelled_at is not None or (acc.fda_sent_at is None and line.estimated is None)):
                continue
            run, _kept = ai_views.recall_key(request, f"voucher:{line.pk}") if side == "AGENT" else (None, {})
            lines.append({"line": line, "read": run.output if run is not None else None,
                          "final_shown": line.final if side == "AGENT" or acc.fda_sent_at is not None else None})
    return render(request, "finance/account.html", {
        "call": call, "account": acc, "side": side, "lines": lines, "totals": services.totals(acc) if acc else None,
        "sections": Section.choices, "events": _trail(acc, side) if acc else [], "today": timezone.localdate(),
        "principals": [p.organization for p in call.parties.filter(role="COM", revoked_at__isnull=True).select_related("organization")],
        "assistant": side == "AGENT" and ai_views.available_to(request.user), "currency": call.port.tariff_currency,
        "final_visible": acc is not None and (side == "AGENT" or acc.fda_sent_at is not None)})


@login_required
def voucher(request, pk, line_id):
    call, actor = resolve(request, pk)
    side = services.account_side(actor, call)
    line = AccountLine.objects.filter(pk=line_id, account__call=call).select_related("account").first()
    if not side or line is None or not line.voucher or line.cancelled_at is not None:
        raise Http404
    if side == "PRINCIPAL" and line.account.fda_sent_at is None:
        raise Http404
    journal.audit(port=call.port, call=call, user=actor.user, action="download", object_kind="voucher", detail=str(line.pk), request=request)
    inline = request.GET.get("inline") == "1" and services.voucher_inline(line)
    response = FileResponse(line.voucher.open("rb"), as_attachment=not inline, filename=line.voucher_name or "voucher",
                            content_type=line.voucher_type if inline else "application/octet-stream")
    if not (inline and line.voucher_type == "application/pdf"):
        response["Content-Security-Policy"] = "sandbox; default-src 'none'; img-src data:; form-action 'none'; base-uri 'none'; frame-ancestors 'none'"
    return response


# ================================================================================================ laytime simulator
LAYTIME_ROLES = ("AGE", "COM")


def _named(role: str) -> str:
    """How the other party of a laytime statement is named inside a sentence."""
    return str(_("the owner or charterer") if role == "COM" else _("the shipping agency"))


ATTRIBUTIONS = [("SHIP", gettext_lazy("the ship")), ("SHORE", gettext_lazy("the shore")), ("WEATHER", gettext_lazy("the weather")),
                ("THIRD", gettext_lazy("a third party")), ("", gettext_lazy("not stated"))]
# the same sides named on their own, for the column of a table (in French the list above carries its preposition:
# « imputable au navire, à la terre »): STOP_SIDES, shared with the statistics and the statement of facts
START_RULES = [("NOR_NOTICE", gettext_lazy("Notice of readiness + notice time, or the start of the transfer if sooner")),
               ("ALL_FAST", gettext_lazy("All fast")), ("START", gettext_lazy("Start of the transfer"))]


def _laytime_paper(call, actor, params: dict, result: dict, *, proposed_to: str = "") -> dict:
    c = result["currency"]
    stops = [[when(s["from"]), when(s["to"]) if s["to"] else _("still running"),
              str(STOP_SIDES.get(s["attribution"] or "", s["attribution"])),  # words on the paper, not the codes of the registry
              papers.pick(s["cause"].label_fr, s["cause"].label_en) if s["cause"] else "", s["hours_in_laytime"],
              _("counts") if s["counts"] else _("does not count")] for s in result["stops"]]
    outcome = [(_("Laytime allowed (h)"), result["allowed_hours"], result["how_allowed"]),
               (_("Laytime used (h)"), result["used_hours"], _("still running") if result["running"] else ""),
               (_("Time saved (h)") if result["balance_hours"] >= 0 else _("Time on demurrage (h)"), abs(result["balance_hours"]))]
    if result["demurrage"] is not None:
        outcome.append((_("Demurrage (%(c)s)") % {"c": c}, result["demurrage"], _("at %(r)s per day, pro rata") % {"r": services.short(result["demurrage_rate"])}))
    if result["despatch"] is not None:
        outcome.append((_("Despatch (%(c)s)") % {"c": c}, result["despatch"], _("at %(r)s per day, pro rata") % {"r": services.short(result["despatch_rate"])}))
    sections = [
        kpis(_("Result"), outcome),
        table(_("How it is counted"), [_("Step"), _("Moment or hours"), _("Remark")], [
            [_("Laytime starts"), when(result["start"]), result["how_start"]],
            [_("Laytime ends"), when(result["end"]), _("now: the transfer is not ended") if result["running"] else _("end of the transfer")],
            [_("Time between the two (h)"), result["gross_hours"], ""],
            [_("Stops that do not count (h)"), result["excluded_hours"], ""],
            [_("Laytime used (h)"), result["used_hours"], ""],
        ]),
        table(_("Stops of the registry within the laytime"), [_("From"), _("To"), _("Attributable to"), _("Cause"), (_("Hours within the laytime"), "n"), _("In this calculation")],
              stops, empty=_("No stop recorded on this call.")),
    ]
    terms = [(_("Laytime starts at"), dict(START_RULES).get(params.get("start_rule"), "")), (_("Notice time (hours)"), params.get("notice_hours") or "0"),
             (_("Hours counted after the end of the transfer"), params.get("after_hours") or "0"),
             (_("A stop counts as laytime when it is attributable to"),
              ", ".join(str(label) for key, label in ATTRIBUTIONS if params.get(f"count_{key}")) or _("none"))]
    if proposed_to:
        other = _named(proposed_to)
        sections.insert(1, table(_("Terms applied"), [_("Term"), _("Value")], [[label, str(value)] for label, value in terms]))
        sections.append(text(_("What this paper is"), [
            _("A laytime statement computed from the times of the registry and the terms above, proposed by %(who)s to %(other)s for "
              "agreement. It binds the two parties once both have signed it; until then it is one party's computation.")
            % {"who": actor.org, "other": other},
            _("FLUXAA Port computes and records. It never decides between two statements: the charter-party prevails, and a "
              "disagreement is settled by the parties.")]))
        return papers.paper(call.port, actor.label, code="LAYTIME", title=_("Laytime statement — proposed for agreement"),
                            subtitle=f"{call.reference} — {call.vessel.name}", sections=sections,
                            scope=_("Read by %(org)s and by %(other)s only.") % {"org": actor.org, "other": other})
    sections.append(text(_("What this paper is"), [
        _("A simulation computed from the times of the registry and the terms entered by its author. It is not recorded in the call and "
          "binds nobody: the charter-party and the statement of facts signed by the parties prevail.")]))
    return papers.paper(call.port, actor.label, code="LAYTIME", title=_("Laytime statement — simulation"), subtitle=f"{call.reference} — {call.vessel.name}",
                        sections=sections, scope=_("Private to %(org)s.") % {"org": actor.org})


PROPOSAL_TYPE = "LAYTIME_STATEMENT"


def _proposals(call, actor) -> list:
    """The laytime statements proposed on this call that this reader may read: its own and those proposed to it."""
    return [d for d in rights.visible_documents(actor, call) if d.type.code == PROPOSAL_TYPE]


def _propose(request, call, actor, params: dict):
    """File the statement as a document of the call, read by its author's organisation and by the other party, who is
    asked to sign it (EXG-M-05). A statement proposed again replaces the one still unsigned."""
    from django.core.files.base import ContentFile

    from apps.registry.models import Confidentiality, DocumentStatus
    from apps.registry.services import documents as doc_svc
    from apps.reporting import render as files

    doc_svc.ensure_open(call)  # a closed call receives nothing more: the statement can still be printed
    role = actor.pick_role({"AGE", "COM"})
    other = "COM" if role == "AGE" else "AGE"
    result = laytime.compute(call, params)
    if result["running"]:
        raise RuleViolation(_("A statement is proposed once the transfer is ended: until then the laytime is still running."))
    if not call.parties.filter(role=other, revoked_at__isnull=True).exists() and not (other == "AGE" and call.agency_id):
        raise RuleViolation(_("Nobody holds the role « %(role)s » on this call: there is nobody to propose the statement to.") % {"role": role_label(other)})
    paper = _laytime_paper(call, actor, params, result, proposed_to=other)
    previous = next((d for d in _proposals(call, actor) if d.issuer_org_id == actor.org.pk and d.status == DocumentStatus.ISSUED and not d.signatures.exists()), None)
    balance = (_("%(h)s h on demurrage") if result["on_demurrage"] else _("%(h)s h saved")) % {"h": services.short(abs(result["balance_hours"]))}
    doc = doc_svc.upload_document(
        call, actor, PROPOSAL_TYPE, ContentFile(files.to_pdf(paper), name=f"laytime-{call.reference}.pdf"), as_role=role, generated=True,
        title=(_("Laytime statement — %(balance)s") % {"balance": balance})[:200], confidentiality=Confidentiality.N3, counterpart_role=other,
        signers=[other], previous=previous)
    messages.success(request, _("Statement proposed to %(other)s under the documents of the call: they are asked to sign it. "
                                "Nothing is decided by the platform.") % {"other": _named(other)})
    return doc


@login_required
@web_action
def laytime_view(request, pk):
    call, actor = resolve(request, pk)
    if not actor.has(*LAYTIME_ROLES) or actor.org is None or not rights.can_see_full_call(actor):
        raise Http404
    scenarios = LaytimeScenario.objects.filter(call=call, organization=actor.org, is_active=True)
    params = dict(laytime.DEFAULTS)
    session_key = f"fluxaa_laytime_{call.pk}"
    if request.method == "POST":
        do = request.POST.get("do", "compute")
        if do == "clauses":
            try:
                run = ai.read_clauses(call, actor, request.POST.get("clauses", ""))
                ai_views.remember_key(request, f"clauses:{call.pk}", run.pk)
                messages.info(request, _("The assistant read the clauses: check every figure against the charter-party before you compute."))
            except ai_client.AssistantUnavailable as exc:
                messages.error(request, _("The assistant could not complete this request: %(e)s") % {"e": exc})
            return redirect(f"/escales/{call.pk}/staries/")
        if do == "forget":
            LaytimeScenario.objects.filter(call=call, organization=actor.org, pk=request.POST.get("scenario")).update(is_active=False)
            return redirect(f"/escales/{call.pk}/staries/")
        params = laytime.clean(request.POST)
        request.session[session_key] = params
        if do == "propose":
            _propose(request, call, actor, params)
            return redirect(f"/escales/{call.pk}/staries/")
        if do == "save":
            name = " ".join(request.POST.get("name", "").split())[:120]
            if not name:
                raise RuleViolation(_("Name the scenario to keep it."))
            result = laytime.compute(call, params)
            LaytimeScenario.objects.update_or_create(
                call=call, organization=actor.org, name=name,
                defaults={"params": params, "created_by": request.user, "updated_at": timezone.now(), "is_active": True,
                          "result": {k: v for k, v in result.items() if isinstance(v, (int, float, str, bool)) or v is None}})
            messages.success(request, _("Scenario kept for your organisation."))
        return redirect(f"/escales/{call.pk}/staries/")
    chosen = scenarios.filter(pk=request.GET.get("scenario")).first() if (request.GET.get("scenario") or "").isdigit() else None
    if chosen is not None:
        params = {**laytime.DEFAULTS, **chosen.params}
        request.session[session_key] = params
    elif request.session.get(session_key):
        params = {**laytime.DEFAULTS, **request.session[session_key]}
    read, _kept = ai_views.recall_key(request, f"clauses:{call.pk}")
    if read is not None and not request.session.get(session_key) and chosen is None:
        out = read.output
        for key in ("allowed_hours", "quantity", "rate_per_day", "notice_hours", "demurrage_per_day", "despatch_per_day", "currency"):
            if out.get(key):
                params[key] = str(out[key])
        if out.get("weather_time_counts") is not None:
            params["count_WEATHER"] = bool(out["weather_time_counts"])
    result, problem = None, ""
    if params.get("allowed_hours") or (params.get("quantity") and params.get("rate_per_day")):
        try:
            result = laytime.compute(call, params)
        except RuleViolation as exc:
            problem = exc.message
    journal.audit(port=call.port, call=call, user=actor.user, action="view", object_kind="laytime", request=request)
    if result is not None and request.GET.get("paper") == "1":
        return _paper_response(request, _laytime_paper(call, actor, params, result), {"call": call, "back": f"/escales/{call.pk}/staries/", "kind": "laytime"})
    return render(request, "finance/laytime.html", {
        "call": call, "facts": laytime.facts(call), "params": params, "result": result, "problem": problem, "scenarios": scenarios,
        "chosen": chosen, "assistant": ai_views.available_to(request.user), "read": read.output if read is not None else None,
        "attributions": ATTRIBUTIONS, "attribution_names": STOP_SIDES, "start_rules": START_RULES,
        "proposals": _proposals(call, actor), "frozen": call.is_terminal_state, "other_party": _named("COM" if actor.pick_role({"AGE", "COM"}) == "AGE" else "AGE")})
