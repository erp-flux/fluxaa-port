"""Compliance of the vessels as a report of the centre (v1.9)."""
from __future__ import annotations

from django.utils.translation import gettext as _
from django.utils.translation import pgettext

from apps.registry.models import ACTIVE_STATUSES
from apps.reporting.core import Params, Spec, apply_filters, calls_in_scope, kpis, register, table, when

from . import services
from .models import Inspection, Screening


def compliance(actor, params: Params):
    """Certificates expired or expiring before departure on the calls under way; inspections and detentions of the
    period; what the screenings found and what was concluded."""
    scope = apply_filters(calls_in_scope(actor), params)
    active = list(scope.filter(status__in=ACTIVE_STATUSES).select_related("vessel"))
    cert_rows = []
    for call in active:
        for finding in services.call_certificate_findings(call):
            cert = finding["certificate"]
            cert_rows.append([call.vessel.name, call.reference, cert.label, cert.number, cert.expires_on.strftime("%d/%m/%Y"),
                              pgettext("certificate", "expired") if finding["state"] == "EXPIRED" else _("expires before the departure")])
    inspections = list(Inspection.objects.filter(call__in=scope, started_at__gte=params.start_at, started_at__lt=params.end_at)
                       .select_related("call", "call__vessel"))
    in_force = [i for i in Inspection.objects.filter(call__in=scope, detained=True, detention_lifted_at__isnull=True).select_related("call", "call__vessel")]
    screenings = [s for s in Screening.objects.filter(call__in=scope, at__gte=params.start_at, at__lt=params.end_at).select_related("call", "call__vessel")
                  .prefetch_related("reviews") if services.visible_hits(actor, s)]
    sections = [
        kpis(_("Standing"), [
            (_("Certificates expired or expiring before departure"), len(cert_rows), _("on the calls under way")),
            (_("Detentions in force"), len(in_force)),
            (_("Inspections over the period"), len(inspections), _("with deficiencies: %(n)s") % {"n": sum(1 for i in inspections if i.outcome in ("DEFICIENCY", "DETENTION"))}),
            (_("Screenings with a match"), len(screenings), _("not reviewed yet: %(n)s") % {"n": sum(1 for s in screenings if not s.reviews.all())}),
        ]),
        table(_("Certificates to renew"), [_("Vessel"), _("Call"), _("Certificate"), _("Number"), _("Expires on"), _("Standing")], cert_rows,
              empty=_("No certificate of a vessel under way is expired or expires before her departure.")),
        table(_("Detentions in force"), [_("Vessel"), _("Call"), _("Authority"), _("Since"), _("Grounds")],
              [[i.call.vessel.name, i.call.reference, i.authority, when(i.started_at), i.findings[:200]] for i in in_force], empty=_("No vessel is detained.")),
        table(_("Inspections on board"), [_("Date"), _("Vessel"), _("Call"), _("Kind"), _("Authority"), _("Outcome"), (_("Deficiencies"), "n"), _("Detention lifted")],
              [[when(i.started_at), i.call.vessel.name, i.call.reference, i.get_kind_display(), i.authority, i.get_outcome_display(), i.deficiencies,
                when(i.detention_lifted_at) if i.detained else ""] for i in inspections], empty=_("No inspection over the period.")),
        table(_("Screenings with a match"), [_("Date"), _("Vessel"), _("Call"), _("Lists"), _("Matched on"), _("Conclusion")],
              [[when(s.at), s.call.vessel.name, s.call.reference, ", ".join(sorted({h["list"] for h in services.visible_hits(actor, s)})),
                ", ".join(sorted({h["match"] for h in services.visible_hits(actor, s)})),
                s.reviews.all()[len(s.reviews.all()) - 1].get_outcome_display() if s.reviews.all() else _("to review")] for s in screenings],
              empty=_("No screening found a match over the period.")),
    ]
    return params.period_label(), sections


register(Spec("RPT_COMPLY", "conformite", ("Conformité des navires", "Compliance of the vessels"),
              ("Certificats à renouveler, inspections à bord et retenues, résultats des contrôles de listes.",
               "Certificates to renew, inspections on board and detentions, results of the list screenings."),
              ("period", "agency"), compliance))
