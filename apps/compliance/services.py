"""Compliance of the vessels (v1.9): certificates, screening lists, inspections and detentions."""
from __future__ import annotations

import csv
import io
import re
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.bilingual import both
from apps.core.dates import parse_date
from apps.registry.models import ACTIVE_STATUSES, Alert, AlertKind, PortCall
from apps.registry.services import journal, rights
from apps.registry.services.calls import call_url
from apps.registry.services.errors import PermissionRefused, RuleViolation
from apps.registry.services.notifications import notify

from .models import (
    CERTIFICATE_KINDS,
    Inspection,
    Screening,
    ScreeningReview,
    VesselCertificate,
    WatchList,
    WatchListEntry,
)

SOON_DAYS = 30
PORT_LIST_ROLES = ("CAP", "APO", "SUR")            # keep the lists of the port and review what a screening found
PORT_LIST_READERS = ("CAP", "APO", "SUR", "DIR", "ADM", "AGE")
AUTHORITIES = ("CAP", "APO", "ADM", "SUR")         # may detain a vessel and lift a detention
INSPECTORS = (*AUTHORITIES, "TER")                 # record an inspection (a terminal: its own safety inspection)
CERT_WRITERS = ("AGE", "CAP", "APO")
KIND_CODES = {code for code, _label in CERTIFICATE_KINDS}
# words of a certificate's name → its line of the list (read from a validated extraction)
KIND_WORDS = (("ISSC", ("ISSC", "SHIP SECURITY")), ("IOPP", ("IOPP", "OIL POLLUTION PREVENTION")), ("IAPP", ("IAPP", "AIR POLLUTION")),
              ("ISPP", ("ISPP", "SEWAGE")), ("BWM", ("BALLAST",)), ("SMC", ("SMC", "SAFETY MANAGEMENT")), ("DOC", ("DOCUMENT OF COMPLIANCE",)),
              ("CLC", ("CLC", "CIVIL LIABILITY")), ("BUNKERS", ("BUNKER",)), ("PANDI", ("P&I", "P & I", "BLUE CARD", "CERTIFICATE OF ENTRY")),
              ("MLC", ("MLC", "MARITIME LABOUR")), ("LOADLINE", ("LOAD LINE", "LOADLINE")), ("SAFCON", ("SAFETY CONSTRUCTION",)),
              ("SAFEQ", ("SAFETY EQUIPMENT",)), ("SAFRADIO", ("SAFETY RADIO",)), ("CLASS", ("CLASS",)), ("REGISTRY", ("REGISTRY",)),
              ("COF", ("FITNESS",)), ("TONNAGE", ("TONNAGE",)))


# ================================================================================================ certificates
def can_record_certificate(actor, vessel) -> bool:
    return actor.user is not None and actor.has(*CERT_WRITERS) and vessel.port_id == actor.port.pk


def kind_from_name(name: str) -> str:
    upper = (name or "").upper()
    for code, words in KIND_WORDS:
        if any(word in upper for word in words):
            return code
    return "OTHER"


def current_certificates(vessel):
    return VesselCertificate.objects.filter(vessel=vessel, superseded_at__isnull=True)


@transaction.atomic
def record_certificate(actor, vessel, *, kind: str, name: str = "", number: str = "", issued_by: str = "", issued_on=None, expires_on=None,
                       document=None, source: str = "manual") -> VesselCertificate:
    """Enter — or renew — a certificate of the vessel. The one it renews (same line, same name) is superseded, kept."""
    if not can_record_certificate(actor, vessel):
        raise PermissionRefused(_("The certificates of a vessel are entered by her agency or the harbour master's office."))
    if kind not in KIND_CODES:
        raise RuleViolation(_("Choose the certificate."))
    name = " ".join((name or "").split())[:160]
    if kind == "OTHER" and not name:
        raise RuleViolation(_("Name the certificate."))
    if issued_on and expires_on and expires_on < issued_on:
        raise RuleViolation(_("A certificate expires after it is issued."))
    now = timezone.now()
    previous = current_certificates(vessel).filter(kind=kind)
    if kind == "OTHER":
        previous = previous.filter(name__iexact=name)
    previous.update(superseded_at=now)
    return VesselCertificate.objects.create(
        vessel=vessel, kind=kind, name=name, number=" ".join((number or "").split())[:80], issued_by=" ".join((issued_by or "").split())[:160],
        issued_on=issued_on, expires_on=expires_on, document=document, source=source[:12], recorded_by=actor.user, recorded_label=actor.label[:200])


def register_from_validated(vessel, certificates: list[dict], document, actor) -> int:
    """The certificates a person validated from a document read by the assistant enter the register of the vessel."""
    if not can_record_certificate(actor, vessel):
        return 0
    count = 0
    for row in certificates or []:
        name = (row.get("name") or "").strip()
        if not name:
            continue
        kind = kind_from_name(name)
        record_certificate(actor, vessel, kind=kind, name=name if kind == "OTHER" else "", number=row.get("number") or "",
                           issued_by=row.get("issued_by") or "", expires_on=parse_date(row.get("expiry_date") or "") if row.get("expiry_date") else None,
                           document=document, source="extraction")
        count += 1
    return count


def certificate_state(cert: VesselCertificate, today: date | None = None, etd: date | None = None) -> str:
    """EXPIRED, BEFORE_DEPARTURE (expires before the vessel leaves), SOON (within thirty days), VALID, or UNDATED."""
    today = today or timezone.localdate()
    if cert.expires_on is None:
        return "UNDATED"
    if cert.expires_on < today:
        return "EXPIRED"
    if etd is not None and cert.expires_on < etd:
        return "BEFORE_DEPARTURE"
    if cert.expires_on <= today + timedelta(days=SOON_DAYS):
        return "SOON"
    return "VALID"


def call_certificate_findings(call) -> list[dict]:
    """The certificates of the vessel that are expired or expire before she leaves, for one call."""
    departure = call.atd or call.etd
    etd = timezone.localtime(departure).date() if departure else None
    out = []
    for cert in current_certificates(call.vessel):
        state = certificate_state(cert, etd=etd)
        if state in ("EXPIRED", "BEFORE_DEPARTURE"):
            out.append({"certificate": cert, "state": state})
    return out


def watch_certificates(now=None) -> int:
    """The scheduler's step: a certificate that is expired or expires before the departure of a call under way is
    told once to the agency and the harbour master, and written on the call."""
    now = now or timezone.now()
    raised = 0
    for call in PortCall.objects.filter(status__in=ACTIVE_STATUSES).exclude(status="DRAFT").select_related("vessel", "port"):
        for finding in call_certificate_findings(call):
            cert = finding["certificate"]
            if call.pk in (cert.warned_calls or []):
                continue
            when = cert.expires_on.strftime("%d/%m/%Y")
            expired = finding["state"] == "EXPIRED"
            label_fr, label_en = both(lambda cert=cert: cert.label)
            with transaction.atomic():
                Alert.objects.create(
                    call=call, kind=AlertKind.CERTIFICATE, recipient_roles=["AGE", "CAP", "TER"],
                    message_fr=f"{label_fr} du navire : {'expiré depuis le' if expired else 'expire le'} {when}"
                               f"{'' if expired else ' — avant le départ prévu'}. À renouveler ou à présenter."[:500],
                    message_en=f"{label_en} of the vessel: {'expired on' if expired else 'expires on'} {when}"
                               f"{'' if expired else ' — before the planned departure'}. To renew or to present."[:500])
                cert.warned_calls = [*(cert.warned_calls or []), call.pk]
                cert.save(update_fields=["warned_calls"])
            notify(call, ["AGE", "CAP"], key=f"cert:{cert.pk}:{call.pk}", url=call_url(call),
                   title_fr=f"{call.reference} : {label_fr} — {'expiré' if expired else 'expire avant le départ'} ({when})",
                   title_en=f"{call.reference}: {label_en} — {'expired' if expired else 'expires before the departure'} ({when})")
            raised += 1
    return raised


# ================================================================================================ screening lists
def _norm(text: str) -> str:
    text = re.sub(r"[^A-Z0-9 ]+", " ", (text or "").upper())
    text = re.sub(r"\b(MT|MV|M T|M V|SS|LNG C|LPG C)\b", " ", text)
    return " ".join(text.split())


def can_manage_list(actor, watch_list: WatchList | None = None, *, owner_org=None) -> bool:
    if actor.user is None:
        return False
    owner = watch_list.owner_org_id if watch_list is not None else (owner_org.pk if owner_org is not None else None)
    if owner is None:
        return actor.has(*PORT_LIST_ROLES)
    return actor.has("TER") and actor.org is not None and actor.org.pk == owner


def can_read_list(actor, watch_list: WatchList) -> bool:
    if watch_list.owner_org_id is None:
        return actor.has(*PORT_LIST_READERS)
    return can_manage_list(actor, watch_list) or actor.has("CAP", "APO")


def visible_lists(actor):
    return [w for w in WatchList.objects.filter(port=actor.port).select_related("owner_org") if can_read_list(actor, w)]


def create_list(actor, *, name: str, kind: str, source: str = "", own: bool = False) -> WatchList:
    """A list of the port (harbour master, authority, security officer) or, for a terminal, its own list of vessels
    it does not receive."""
    owner = actor.org if own else None
    if not can_manage_list(actor, owner_org=owner):
        raise PermissionRefused(_("A list of the port is kept by the harbour master's office or the security officer; a terminal keeps its own."))
    name = " ".join((name or "").split())
    if len(name) < 3:
        raise RuleViolation(_("Name the list."))
    if kind not in WatchList.Kind.values or (own and kind != WatchList.Kind.EXCLUSION):
        raise RuleViolation(_("Choose the kind of list."))
    if WatchList.objects.filter(port=actor.port, name__iexact=name).exists():
        raise RuleViolation(_("A list already has this name."))
    return WatchList.objects.create(port=actor.port, name=name[:160], kind=kind, owner_org=owner, source=source.strip()[:300],
                                    updated_label=actor.label[:200])


def _touch(watch_list, actor):
    watch_list.updated_at, watch_list.updated_label = timezone.now(), actor.label[:200]
    watch_list.save(update_fields=["updated_at", "updated_label"])


def _clean_entry(row: dict) -> dict:
    imo = re.sub(r"\D", "", str(row.get("imo") or ""))
    entry = {"imo": imo if len(imo) == 7 else "", "vessel_name": " ".join(str(row.get("vessel_name") or row.get("name") or "").split())[:160],
             "company": " ".join(str(row.get("company") or "").split())[:200], "reason": " ".join(str(row.get("reason") or "").split())[:300],
             "reference": " ".join(str(row.get("reference") or "").split())[:120],
             "listed_on": parse_date(str(row.get("listed_on") or "")) if row.get("listed_on") else None}
    return entry if (entry["imo"] or entry["vessel_name"] or entry["company"]) else {}


def add_entries(actor, watch_list: WatchList, rows: list[dict]) -> int:
    """Add entries (one typed, or many pasted) and screen again the calls under way: what a new entry finds is said
    at once."""
    if not can_manage_list(actor, watch_list):
        raise PermissionRefused(_("This list is kept by its owner."))
    added = 0
    with transaction.atomic():
        for row in rows:
            entry = _clean_entry(row)
            if not entry:
                continue
            same = watch_list.entries.filter(delisted_at__isnull=True, imo=entry["imo"], vessel_name__iexact=entry["vessel_name"],
                                             company__iexact=entry["company"])
            if same.exists():
                continue
            WatchListEntry.objects.create(watch_list=watch_list, added_label=actor.label[:200], **entry)
            added += 1
        if added:
            _touch(watch_list, actor)
    if added and watch_list.is_active:
        for call in PortCall.objects.filter(port=watch_list.port, status__in=ACTIVE_STATUSES).exclude(status="DRAFT").select_related("vessel"):
            screen_call(call, trigger="list")
    return added


def parse_import(text: str) -> list[dict]:
    """Rows pasted from a spreadsheet or a file: imo ; name ; company ; reason ; reference ; date — separated by
    semicolons, commas or tabs, with or without a heading line."""
    text = (text or "").strip()
    if not text:
        raise RuleViolation(_("Paste the lines of the list."))
    first = text.splitlines()[0]
    delimiter = "\t" if "\t" in first else (";" if first.count(";") >= first.count(",") else ",")
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    keys = ["imo", "vessel_name", "company", "reason", "reference", "listed_on"]
    heading = [c.strip().lower() for c in rows[0]]
    if any(h in ("imo", "name", "vessel", "vessel_name", "navire", "nom", "company", "société", "compagnie") for h in heading):
        alias = {"name": "vessel_name", "vessel": "vessel_name", "navire": "vessel_name", "nom": "vessel_name", "société": "company",
                 "compagnie": "company", "motif": "reason", "référence": "reference", "date": "listed_on"}
        keys = [alias.get(h, h) for h in heading]
        rows = rows[1:]
    if len(rows) > 5000:
        raise RuleViolation(_("At most 5 000 lines at a time."))
    return [dict(zip(keys, (c.strip() for c in row), strict=False)) for row in rows if any(c.strip() for c in row)]


def delist(actor, entry: WatchListEntry) -> None:
    if not can_manage_list(actor, entry.watch_list):
        raise PermissionRefused(_("This list is kept by its owner."))
    if entry.delisted_at is None:
        entry.delisted_at = timezone.now()
        entry.save(update_fields=["delisted_at"])
        _touch(entry.watch_list, actor)


def screen_vessel(vessel) -> tuple[list[dict], int]:
    """The vessel against every list in force in her port: by IMO number, by name, by the names of her owner and
    manager. Returns (hits, number of lists checked). A name alone is a namesake until a person says otherwise."""
    lists = list(WatchList.objects.filter(port_id=vessel.port_id, is_active=True))
    name = _norm(vessel.name)
    companies = {c for c in (_norm(vessel.owner_name), _norm(vessel.manager_name)) if len(c) >= 4}
    hits = []
    for entry in WatchListEntry.objects.filter(watch_list__in=lists, delisted_at__isnull=True).select_related("watch_list"):
        match = ""
        if entry.imo and entry.imo == vessel.imo:
            match = "IMO"
        elif entry.vessel_name and not entry.imo and _norm(entry.vessel_name) == name:
            match = "NAME"
        elif entry.company and _norm(entry.company) in companies:
            match = "COMPANY"
        if match:
            hits.append({"list": entry.watch_list.name, "list_id": entry.watch_list_id, "kind": entry.watch_list.kind, "entry": entry.pk,
                         "owner_org": entry.watch_list.owner_org_id, "match": match, "listed_as": entry.vessel_name or entry.company or entry.imo,
                         "reason": entry.reason, "reference": entry.reference})
    return hits, len(lists)


def _signature(hits) -> list:
    return sorted((h["entry"], h["match"]) for h in hits)


def screen_call(call, trigger: str = "manual") -> Screening | None:
    """Screen the vessel of a call and keep the result. Hits are written on the call and told to those who review
    them — unless the same hits were already reviewed. Nothing is refused: a person concludes."""
    hits, checked = screen_vessel(call.vessel)
    if not checked:
        return None
    last = call.screenings.first()
    if last is not None and _signature(last.hits) == _signature(hits) and trigger != "manual":
        return last  # nothing new to say
    screening = Screening.objects.create(call=call, trigger=trigger[:12], lists_checked=checked, hits=hits)
    if not hits:
        return screening
    port_hits = [h for h in hits if h["owner_org"] is None]
    terminal_orgs = sorted({h["owner_org"] for h in hits if h["owner_org"] is not None})
    names = ", ".join(sorted({h["list"] for h in hits}))
    Alert.objects.create(
        call=call, kind=AlertKind.SCREENING, recipient_roles=["CAP", "APO", "SUR"] + (["AGE"] if port_hits else []),
        message_fr=f"Contrôle des listes : le navire correspond à {len(hits)} inscription(s) ({names}) — à examiner : homonymie ou navire inscrit ; la plateforme ne refuse rien"[:500],
        message_en=f"List screening: the vessel matches {len(hits)} entry(ies) ({names}) — to review: namesake or listed vessel; the platform refuses nothing"[:500])
    roles = ["CAP", "APO", "SUR"] + (["AGE"] if port_hits else [])
    notify(call, roles, key=f"screening:{screening.pk}", url=call_url(call), realtime=True,
           title_fr=f"{call.reference} : {call.vessel.name} correspond à une inscription d'une liste de contrôle — à examiner",
           title_en=f"{call.reference}: {call.vessel.name} matches an entry of a screening list — to review")
    if terminal_orgs:
        notify(call, ["TER"], organizations=terminal_orgs, key=f"screening:{screening.pk}:ter", url=call_url(call), realtime=True,
               title_fr=f"{call.reference} : {call.vessel.name} figure sur votre liste de navires non reçus",
               title_en=f"{call.reference}: {call.vessel.name} is on your list of vessels not received")
    return screening


def can_review(actor) -> bool:
    return actor.user is not None and actor.has(*PORT_LIST_ROLES)


def visible_hits(actor, screening: Screening) -> list[dict]:
    """The hits a reader may see: those of the port's lists for the port's readers and the agency of the call, those
    of a terminal's own list for that terminal and the harbour master's office."""
    out = []
    for hit in screening.hits or []:
        if hit["owner_org"] is None:
            if actor.has(*PORT_LIST_READERS):
                out.append(hit)
        elif actor.has("CAP", "APO") or (actor.has("TER") and actor.org is not None and actor.org.pk == hit["owner_org"]):
            out.append(hit)
    return out


def review_screening(actor, screening: Screening, *, outcome: str, note: str) -> ScreeningReview:
    if not can_review(actor):
        raise PermissionRefused(_("What a screening found is reviewed by the harbour master's office or the security officer."))
    if not screening.hits:
        raise RuleViolation(_("This screening found nothing."))
    if outcome not in ScreeningReview.Outcome.values:
        raise RuleViolation(_("Say what you conclude."))
    note = " ".join((note or "").split())
    if len(note) < 5:
        raise RuleViolation(_("Say on what you conclude: the number checked, the document seen."))
    review = ScreeningReview.objects.create(screening=screening, outcome=outcome, note=note[:400], by_label=actor.label[:200],
                                            by_role=actor.pick_role(set(PORT_LIST_ROLES)))
    call = screening.call
    outcome_fr, outcome_en = both(review.get_outcome_display)
    journal.record(port=call.port, call=call, actor=actor, action="screening.reviewed", obj=screening, object_kind="screening",
                   summary_fr=f"Contrôle des listes examiné : {outcome_fr}", summary_en=f"List screening reviewed: {outcome_en}",
                   visible_roles=["CAP", "APO", "SUR", "DIR"])
    if outcome == ScreeningReview.Outcome.CONFIRMED:
        notify(call, ["AGE", "TER", "CAP", "APO"], key=f"screening:{screening.pk}:confirmed", url=call_url(call), realtime=True, exclude_user=actor.user,
               title_fr=f"{call.reference} : inscription du navire sur une liste de contrôle confirmée par {actor.label}",
               title_en=f"{call.reference}: the vessel's entry on a screening list is confirmed by {actor.label}")
    return review


def screening_state(call, actor) -> dict | None:
    """The last screening of a call as a reader may see it."""
    last = call.screenings.first()
    if last is None:
        return None
    hits = visible_hits(actor, last)
    if not hits and not actor.has(*PORT_LIST_READERS):
        return None
    review = last.reviews.last()
    return {"screening": last, "hits": hits, "review": review, "pending": bool(hits) and review is None}


# ================================================================================================ inspections and detention
def can_inspect(actor) -> bool:
    return actor.user is not None and actor.has(*INSPECTORS)


def record_inspection(actor, call, *, kind: str, authority: str, inspector: str = "", outcome: str = "PENDING", deficiencies=0,
                      findings: str = "", actions: str = "", started_at=None, ended_at=None) -> Inspection:
    """An inspection on board and what it found. A detention is ordered by an authority — the harbour master, the
    port authority, an administration, the security officer —, never by a terminal."""
    if not can_inspect(actor):
        raise PermissionRefused(_("An inspection is recorded by an authority of the port or, for its own inspection, by the terminal."))
    if call.is_terminal_state:
        raise RuleViolation(_("The call is closed."))
    if kind not in Inspection.Kind.values:
        raise RuleViolation(_("Choose the kind of inspection."))
    if outcome not in Inspection.Outcome.values:
        raise RuleViolation(_("Choose the outcome."))
    authority = " ".join((authority or "").split())
    if len(authority) < 2:
        raise RuleViolation(_("Name the authority or the body that inspected."))
    detained = outcome == Inspection.Outcome.DETENTION
    if not actor.has(*AUTHORITIES):
        if kind != Inspection.Kind.TERMINAL:
            raise PermissionRefused(_("A terminal records its own safety inspection only."))
        if detained:
            raise PermissionRefused(_("A detention is ordered by an authority of the port."))
    if detained and len((findings or "").strip()) < 5:
        raise RuleViolation(_("A detention states its grounds."))
    try:
        count = max(int(deficiencies or 0), 0)
    except (TypeError, ValueError) as exc:
        raise RuleViolation(_("Number of deficiencies: write a whole number.")) from exc
    role = actor.pick_role(set(INSPECTORS))
    with transaction.atomic():
        inspection = Inspection.objects.create(
            call=call, kind=kind, authority=authority[:160], inspector=" ".join((inspector or "").split())[:160], outcome=outcome,
            deficiencies=count, findings=(findings or "").strip(), actions=(actions or "").strip(), detained=detained,
            started_at=started_at or timezone.now(), ended_at=ended_at, recorded_by=actor.user, recorded_label=actor.label[:200],
            recorded_role=role, organization=actor.org)
        (kind_fr, kind_en), (result_fr, result_en) = both(inspection.get_kind_display), both(inspection.get_outcome_display)
        journal.record(port=call.port, call=call, actor=actor, role=role, action="inspection.recorded", obj=inspection, object_kind="inspection",
                       summary_fr=f"Inspection à bord ({kind_fr}, {authority}) : {result_fr}",
                       summary_en=f"Inspection on board ({kind_en}, {authority}): {result_en}",
                       visible_roles=["AGE", "NAV", "TER", "CAP", "APO", "ADM", "SUR", "DIR", "COM"], payload={"outcome": outcome, "deficiencies": count})
        if detained:
            Alert.objects.create(
                call=call, kind=AlertKind.DETENTION, blocking=True, recipient_roles=["AGE", "NAV", "TER", "CAP", "APO", "COM"],
                message_fr=f"Navire retenu par {authority} : {inspection.findings[:300]} — le congé de départ n'est pas délivré tant que la retenue n'est pas levée"[:500],
                message_en=f"Vessel detained by {authority}: {inspection.findings[:300]} — no departure clearance is issued until the detention is lifted"[:500])
    if detained:
        notify(call, ["AGE", "TER", "CAP", "APO", "COM"], key=f"detention:{inspection.pk}", url=call_url(call), realtime=True, blocking=True,
               exclude_user=actor.user, title_fr=f"{call.reference} : {call.vessel.name} est retenu par {authority}",
               title_en=f"{call.reference}: {call.vessel.name} is detained by {authority}")
    elif outcome == Inspection.Outcome.DEFICIENCIES:
        notify(call, ["AGE", "CAP"], key=f"inspection:{inspection.pk}", url=call_url(call), exclude_user=actor.user,
               title_fr=f"{call.reference} : inspection à bord — {count} déficience(s) à lever", title_en=f"{call.reference}: inspection on board — {count} deficiency(ies) to rectify")
    return inspection


def lift_detention(actor, inspection: Inspection, note: str) -> Inspection:
    if actor.user is None or not actor.has(*AUTHORITIES):
        raise PermissionRefused(_("A detention is lifted by an authority of the port."))
    if not inspection.detention_in_force:
        raise RuleViolation(_("No detention is in force on this inspection."))
    note = " ".join((note or "").split())
    if len(note) < 5:
        raise RuleViolation(_("Say on what the detention is lifted: deficiencies rectified, re-inspection."))
    call = inspection.call
    with transaction.atomic():
        inspection.detention_lifted_at, inspection.lifted_label, inspection.lifted_note = timezone.now(), actor.label[:200], note[:400]
        inspection.save(update_fields=["detention_lifted_at", "lifted_label", "lifted_note"])
        journal.record(port=call.port, call=call, actor=actor, action="detention.lifted", obj=inspection, object_kind="inspection",
                       summary_fr=f"Retenue du navire levée ({inspection.authority}) : {note}", summary_en=f"Detention of the vessel lifted ({inspection.authority}): {note}",
                       visible_roles=["AGE", "NAV", "TER", "CAP", "APO", "ADM", "SUR", "DIR", "COM"])
    notify(call, ["AGE", "TER", "CAP", "APO", "COM"], key=f"detention:{inspection.pk}:lifted", url=call_url(call), realtime=True, exclude_user=actor.user,
           title_fr=f"{call.reference} : la retenue de {call.vessel.name} est levée", title_en=f"{call.reference}: the detention of {call.vessel.name} is lifted")
    return inspection


def detention_in_force(call) -> Inspection | None:
    return call.inspections.filter(detained=True, detention_lifted_at__isnull=True).first()


def detention_reason(call) -> tuple[str, str] | None:
    """Why the departure clearance is refused, for the hold point (French, English) — None when nothing holds her."""
    inspection = detention_in_force(call)
    if inspection is None:
        return None
    return (f"Le navire est retenu par {inspection.authority} depuis le {inspection.started_at:%d/%m/%Y %H:%M} UTC : le congé de départ "
            f"n'est délivré qu'une fois la retenue levée par l'autorité.",
            f"The vessel is detained by {inspection.authority} since {inspection.started_at:%Y-%m-%d %H:%M} UTC: the departure clearance "
            f"is issued only once the authority has lifted the detention.")


# ================================================================================================ what the pages show
def call_context(call, actor) -> dict:
    if actor.is_system:
        return {}
    full = rights.can_see_full_call(actor)
    detention = detention_in_force(call)
    return {
        "detention": detention, "inspections": list(call.inspections.all()) if full else [],
        "certificates": call_certificate_findings(call) if full else [],
        "screening": screening_state(call, actor) if actor.user is not None else None,
        "can_inspect": can_inspect(actor) and not call.is_terminal_state, "can_detain": actor.has(*AUTHORITIES),
        "can_lift": actor.user is not None and actor.has(*AUTHORITIES), "can_review": can_review(actor),
        "inspection_kinds": Inspection.Kind.choices if actor.has(*AUTHORITIES) else [(Inspection.Kind.TERMINAL, Inspection.Kind.TERMINAL.label)],
        "outcomes": [o for o in Inspection.Outcome.choices if o[0] != "DETENTION" or actor.has(*AUTHORITIES)],
    }


def vessel_context(vessel, actor, user) -> dict:
    """The file of a vessel beyond her particulars: her certificates, her calls in this port, the inspections she
    had here. The history is the reader's own calls — the port's offices read all of them."""
    today = timezone.localdate()
    certificates = [{"certificate": c, "state": certificate_state(c, today)} for c in current_certificates(vessel)]
    calls = PortCall.objects.filter(vessel=vessel).exclude(status="DRAFT")
    if not actor.has("CAP", "APO", "SUR", "DIR"):
        calls = calls.filter(pk__in=rights.call_queryset_for_user(user).values("pk"))
    calls = list(calls.select_related("agency", "berth").order_by("-eta")[:60])
    mine = set(rights.call_queryset_for_user(user).values_list("pk", flat=True))
    inspections = list(Inspection.objects.filter(call__in=[c.pk for c in calls]).select_related("call")) if not actor.has("PRE") or len(actor.roles) > 1 else []
    return {"certificates": certificates, "history": [{"call": c, "link": c.pk in mine} for c in calls], "inspections": inspections,
            "can_record_certificate": can_record_certificate(actor, vessel), "certificate_kinds": CERTIFICATE_KINDS,
            "detentions": sum(1 for i in inspections if i.detained)}
