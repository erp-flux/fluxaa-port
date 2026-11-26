"""Standard forms of a call — every kind of cargo since 1.5 —, generated from the registry in ONE structure (docs/FORMULAIRES.md).

Every form shares the same frame: a header (port, call, vessel, berth or stage, dates, form number), a body made
of sections (fields, tables, checklists, text, a verification QR code), a signature block (one column per signing
role) and a sealed footer (generation time, journal sequence and hash of the registry at that moment). What the
registry knows is pre-filled; what it does not know is left blank for the people who complete and sign the paper.
A form filed into the call becomes a generated document (hash, versions, signatures) like the statement of facts.

Every party issues, from the platform, the documents the call asks of it — the tasks "provide a document" of the
templates and the decisions on the requests addressed to it — and the platform keeps them in the call's archive.
The forms are grouped by the party that issues them (``Form.family``): agency, vessel, terminal, harbour master,
port authority, customs / immigration / health, security, marine services, surveyor / laboratory, owner /
charterer, providers. Structures follow the industry references named on each form — ISGOTT (6th edition) for
the ship/shore interface, the OCIMF Ship to Ship Transfer Guide for STS, IMO FAL forms and the ISPS Code, the WHO
Maritime Declaration of Health (IHR 2005), MARPOL (advance waste notification, waste delivery receipt, bunker
delivery note), the BWM Convention (ballast water reporting form), API MPMS chapter 17 / EI HM for quantity, BIMCO
laytime definitions for the NOR and the time sheet, IMO resolution A.960 for the pilot card. Checklists reproduce
the parts and the kind of checks of those references in the platform's own words: the port keeps using its
licensed editions for the full item lists.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from django.core.files.base import ContentFile
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.roles import role_label

from ...models import JournalEntry, MilestoneSignature, PortCall
from ..errors import PermissionRefused, RuleViolation, ensure_open

# ------------------------------------------------------------------------------------------------ building blocks
Pair = tuple[str, str]  # (French, English)


# What a place of a form holds (v1.10): the kind decides the input offered on the screen, how the value is read,
# kept and printed, and what a computation may do with it. "text" is the kind of every place written before 1.10.
KINDS = ("text", "datetime", "date", "time", "number", "duration", "choice")
Choice = tuple[str, str, str]  # (code kept in the entry, French label, English label)


# Lists shared by the forms (v1.10): (code kept, French, English).
YES_NO = [("YES", "oui", "yes"), ("NO", "non", "no"), ("NA", "sans objet", "not applicable")]


def suggestions(*pairs) -> list:
    """The suggestions of an open list — the person picks one or writes its own words: (fr, en), …"""
    return [(str(n), fr, en) for n, (fr, en) in enumerate(pairs)]


class Col(tuple):
    """A column of a table: its two labels and, since 1.10, what the column holds — a kind of value (date and time,
    number, duration, a choice from a list), a computation (``calc``), a total at the foot of the table, and the
    name the computations call it by. A ``Col`` is the pair ``(fr, en)`` the columns always were: every reader of
    ``column[0]`` and ``column[1]`` reads it unchanged."""

    def __new__(cls, fr: str, en: str, *, name: str = "", kind: str = "text", choices: list | None = None, open: bool = False,
                calc: str = "", decimals: int | None = None, total: str = "", free: bool = False, always: bool = False,
                short: bool = False, signed: bool = False, suffix: str = "", alert=None, model: bool = True):
        self = super().__new__(cls, (fr, en))
        if kind not in KINDS:
            raise ValueError(f"unknown kind of column: {kind}")
        self.name, self.kind, self.choices, self.open = name, kind, list(choices or []), open
        self.calc, self.decimals, self.total = calc, decimals, total
        # free: the computed place may also be typed, and what is typed wins (a GSV read from the ship's tables);
        # always: computed on the rows of the registry too (the rank of a row, which follows the order printed);
        # short: a moment written dd/mm hh:mm, as the logs do
        self.free, self.always, self.short = free, always, short
        # how a computed number is written, like the values of the registry in the same column: with its sign
        # (a deviation), a suffix (" %"), and a mark beyond a threshold (the port's tolerance)
        self.signed, self.suffix, self.alert = signed, suffix, alert
        self.model = model  # False: what is typed in this column belongs to one call (a result) — never kept in a model
        return self


def as_col(column) -> Col:
    return column if isinstance(column, Col) else Col(column[0], column[1])


def F(fr: str, en: str, value=None, *, wide: bool = False, source: str = "", name: str = "", kind: str = "text",
      choices: list | None = None, open: bool = False, calc: str = "", decimals: int | None = None, free: bool = False) -> dict:
    """A labelled field: pre-filled when *value* is known, a blank line otherwise. *source* names, for the
    specification, where the value comes from (model field, milestone code, computation); empty = completed
    by hand on the printed form. Since 1.10 a field has a *kind* (the input offered on line), may offer *choices*
    (a closed list, or suggestions when *open*) and may be computed (*calc*) from other places of the form, which
    call it by its *name*; a computed field declared *free* may also be typed, and what is typed wins."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind of field: {kind}")
    return {"fr": fr, "en": en, "value": value, "wide": wide, "source": source, "name": name, "kind": kind,
            "choices": list(choices or []), "open": open, "calc": calc, "decimals": decimals, "free": free}


def fields(title: Pair, items: list[dict], *, note: Pair | None = None, addable: bool = True) -> dict:
    """*addable*: the issuer may add headings of its own under this section (v1.10)."""
    return {"kind": "fields", "title": title, "items": items, "note": note, "addable": addable}


def table(title: Pair, columns: list, rows: list[list], *, blank_rows: int = 0, note: Pair | None = None,
          source: str = "", name: str = "", footer: list[list] | None = None, addable: bool = True, order_by: str = "",
          fed: bool | None = None, model: bool = True) -> dict:
    """*rows* come from the registry; *blank_rows* are left for the people who complete the form. Since 1.10 the issuer
    adds as many rows as it needs (*addable*), a column may be typed, chosen from a list, computed or totalled (see
    ``Col``), *footer* rows are written under the rows whatever is added (a total the registry gives), *order_by*
    names the date-and-time column the printed rows follow, and *name* is how the computations of the form call the
    table (``sum(stops.counted)``). *fed* says the rows of the table are those of the registry — the stoppages, the
    readings of the pumping log — even when the registry holds none yet: a row typed there is marked on the document
    as absent from the registry, and a value corrected there is printed with what the registry said. By default a
    table is fed by the registry when it names its *source*; the rows another table is given are the standard content
    of the form (the tests of a certificate, the categories of a receipt): rows added to them are not marked, and a
    standard value changed is printed with the standard one. *model* = False: what is typed in this table belongs to
    one call (the facts of a letter, the events of a time sheet) and is never kept in a model of the form."""
    return {"kind": "table", "title": title, "columns": [as_col(c) for c in columns], "rows": rows, "blank": range(blank_rows),
            "note": note, "source": source, "name": name, "footer": [list(r) for r in (footer or [])], "addable": addable,
            "order_by": order_by, "fed": fed, "model": model}


def checklist(title: Pair, items: list[Pair], *, columns: list[Pair] | None = None, note: Pair | None = None,
              addable: bool = True) -> dict:
    """*addable*: the issuer may add checks or tests of its own under this list (v1.10)."""
    return {"kind": "checklist", "title": title, "items": items,
            "columns": columns or [("Navire", "Ship"), ("Terre", "Shore")], "note": note, "addable": addable}


def text(title: Pair, paragraphs: list[Pair], *, note: Pair | None = None, editable: bool = True, name: str = "") -> dict:
    """The standard wording of a section — a statement, a mandate, a reservation. Since 1.10 the issuer rewrites,
    removes or adds paragraphs (*editable*): the filed document says which ones are its own. *name* is how the
    ready-made versions of the form call the section."""
    return {"kind": "text", "title": title, "paragraphs": paragraphs, "note": note, "editable": editable, "name": name}


def qr(title: Pair, url: str, caption: Pair, *, note: Pair | None = None) -> dict:
    """A QR code of a public verification address (authorizations): drawn at rendering time."""
    return {"kind": "qr", "title": title, "url": url, "caption": caption, "note": note}


def dt(value) -> str | None:
    return f"{value:%d/%m/%Y %H:%M} UTC" if value else None


def d(value) -> str | None:
    return f"{value:%d/%m/%Y}" if value else None


def _m(call: PortCall, code: str):
    return call.milestones.filter(type__code=code, is_conflict=False).order_by("declared_at").first()


def _mt(call: PortCall, code: str) -> str | None:
    m = _m(call, code)
    return dt(m.declared_at) if m else None


def _stage(call: PortCall):
    return call.stages.filter(status="CURRENT").select_related("berth").first() or call.stages.select_related("berth").order_by("order").first()


def _where(call: PortCall) -> str:
    stage = _stage(call)
    if call.berth_id:
        return f"{call.berth.code} — {call.berth.name_fr}"
    if stage is not None:
        return stage.get_berth_kind_display()
    return call.get_requested_berth_kind_display()


def _party(call: PortCall, role: str) -> str | None:
    party = call.parties.filter(role=role, revoked_at__isnull=True).select_related("organization").first()
    return party.organization.name if party else None


def _parties(call: PortCall, role: str) -> str | None:
    names = [p.organization.name for p in call.parties.filter(role=role, revoked_at__isnull=True).select_related("organization")]
    return ", ".join(names) or None


def _vessel(call: PortCall) -> str:
    return f"{call.vessel.name} — IMO {call.vessel.imo}"


def _quantity(call: PortCall) -> str | None:
    return f"{call.quantity} {call.quantity_unit}" if call.quantity else None


OPERATION_LABELS = {
    "M1": "déchargement / discharge", "M2": "chargement / loading", "M3": "transbordement STS / STS transfer",
    "M4": "soutage / bunkering", "MB1": "déchargement de vrac sec / dry bulk discharge", "MB2": "chargement de vrac sec / dry bulk loading",
    "MC1": "opérations conteneurs / container operations", "MG1": "marchandises diverses / general cargo",
    "MR1": "roulier / ro-ro", "MX1": "autre opération / other operation",
}


def _operation(call: PortCall) -> str:
    """The operation of the call, named after its templates (every kind of cargo since 1.5)."""
    codes = call.template_codes
    for code, label in OPERATION_LABELS.items():
        if code in codes:
            return label
    return "escale / call"


def _partner(call: PortCall) -> str | None:
    partner = call.linked_call
    return f"{partner.vessel.name} — IMO {partner.vessel.imo} ({partner.reference})" if partner else None


def _request(call: PortCall, type_code: str):
    """The most recent request of this type on the call (decided first)."""
    qs = call.requests.filter(type__code=type_code).select_related("type", "requester_org", "provider_org")
    return qs.exclude(decided_at=None).order_by("-decided_at").first() or qs.order_by("-created_at").first()


def _authorization(call: PortCall, type_code: str):
    """The latest authorization of this type on the call, cancelled ones excluded."""
    for auth in call.authorizations.filter(type_code=type_code).select_related("request", "berth").order_by("-signed_at"):
        if not auth.is_cancelled:
            return auth
    return None


def _request_rows(req) -> list[dict]:
    """The request's form values as pre-filled fields, labelled after its type's schema."""
    from ...templatetags.fluxaa import request_fields  # labelled and formatted like the screen

    if req is None:
        return []
    return [F(label, label, value, wide=len(str(value)) > 60, source=f"ServiceRequest.data[{key}]")
            for (label, value), key in zip(request_fields(req), _request_keys(req))]


def _request_keys(req) -> list[str]:
    schema = [f for f in (req.type.form_schema or []) if isinstance(f, dict) and f.get("key")]
    data = req.data or {}
    keys = [f["key"] for f in schema if f["key"] in data]
    return keys + [k for k in data if k not in keys]


def identification(call: PortCall, *extra: dict) -> dict:
    """The identification block most forms open with."""
    return fields(("Navire et escale", "Vessel and call"), [
        F("Navire", "Vessel", _vessel(call), source="Vessel.name, Vessel.imo"),
        F("Pavillon / type", "Flag / type", " — ".join(filter(None, [call.vessel.flag, call.vessel.vessel_type])) or None, source="Vessel.flag, Vessel.vessel_type"),
        F("Escale / voyage", "Call / voyage", f"{call.reference}" + (f" — voy. {call.voyage_number}" if call.voyage_number else ""), source="PortCall.reference, PortCall.voyage_number"),
        F("Port", "Port", f"{call.port.name} ({call.port.code})", source="Port.name, Port.code"),
        F("Poste / zone", "Berth / area", _where(call), source="PortCall.berth ou CallStage.berth_kind de l'étape en cours"),
        F("Agence", "Agency", str(call.agency), source="PortCall.agency (Organization.name)"),
        *extra,
    ])


# ------------------------------------------------------------------------------------------------ the forms
FAMILIES: list[tuple[str, Pair]] = [
    ("AGE", ("Agence maritime", "Shipping agency")), ("NAV", ("Navire / capitaine", "Vessel / master")),
    ("TER", ("Terminal / dépôt", "Terminal / depot")), ("CAP", ("Capitainerie", "Harbour master")),
    ("APO", ("Autorité portuaire", "Port authority")), ("ADM", ("Douanes, immigration, santé", "Customs, immigration, health")),
    ("SUR", ("Sûreté", "Security")), ("SVC", ("Services nautiques", "Marine services")),
    ("INS", ("Inspecteur et laboratoire", "Surveyor and laboratory")), ("COM", ("Armateur / affréteur", "Owner / charterer")),
    ("PRE", ("Prestataires", "Service providers")),
]


@dataclass
class Form:
    code: str
    document_type: str
    title: Pair
    standard: Pair
    roles: frozenset  # roles that may generate and file the form
    signers: list[tuple[str, Pair]]
    build: Callable[[PortCall], list[dict]]
    intro: Pair | None = None
    landscape: bool = False
    confidentiality_note: Pair | None = None
    extra: dict = field(default_factory=dict)
    family: str = ""  # the party that issues the form (grouping on the screen and in the specification)
    templates: frozenset = frozenset()  # offered only when one of these templates is on the call (empty = always)
    needs_link: bool = False  # also offered when the call has a partner call (STS, double banking)
    answers: tuple = ()  # task references ("M0:12") or request types ("REQ:BERTH") this form answers
    purpose: Pair | None = None  # one line: what the form is for (catalogue, specification)
    cargo_kinds: frozenset = frozenset()  # offered only for these kinds of cargo (empty = every kind) — v1.5
    on_request: str = ""  # offered only once the call holds a request of this type (the act of an occasional request) — v1.9
    # v1.10 — ready-made versions of the form the issuer starts from: (code, (French name, English name), {place
    # name: value}); the registry facts a person records without leaving the form ("milestone", "pumping", "tank");
    # and the signature block when it depends on what was typed (the recipient of a letter of protest).
    presets: tuple = ()
    registry_entry: tuple = ()
    signers_from: Callable | None = None

    @property
    def family_label(self) -> Pair:
        return dict(FAMILIES).get(self.family, (self.family, self.family))


FORMS: dict[str, Form] = {}


def _register(form: Form) -> Form:
    if not form.family:
        form.family = sorted(form.roles)[0]
    FORMS[form.code] = form
    return form


# ------------------------------------------------------------------------------------------------ rendering, filing
def offered(call: PortCall, form: Form) -> bool:
    """Does this call call for the form (its kind of cargo, its operations and modules), whoever asks?"""
    if form.cargo_kinds and (call.cargo_kind or "LIQUID") not in form.cargo_kinds:
        return False
    if form.on_request:
        return call.requests.filter(type__code=form.on_request).exists()
    if not form.templates and not form.needs_link:
        return True
    codes = set(call.template_codes)
    if form.templates and codes & form.templates:
        return True
    return bool(form.needs_link and call.linked_call_id)


def available(call: PortCall, actor) -> list[Form]:
    """The forms this actor may generate on this call (its roles, the call's operations)."""
    return [form for form in FORMS.values() if set(actor.roles) & form.roles and offered(call, form)]


def for_call(call: PortCall) -> list[Form]:
    """Every form the call calls for, whatever the role (the catalogue screen)."""
    return [form for form in FORMS.values() if offered(call, form)]


def grouped(forms: list[Form]) -> list[tuple[str, Pair, list[Form]]]:
    """Forms by issuing party, in the order of FAMILIES."""
    groups = []
    for code, label in FAMILIES:
        members = [f for f in forms if f.family == code]
        if members:
            groups.append((code, label, members))
    return groups


def context(call: PortCall, code: str, actor=None, *, about=None, values: dict | None = None, policy=None,
            issuer_role: str = "") -> dict:
    """The rendering context of a form. *about* is the object the form is issued for when the registry holds
    several of its kind on the call (the request just decided, the milestone just recorded): a builder that
    accepts it draws on that one instead of the latest. *values*: what the issuer typed on line; *policy*: what the
    port lets it add or change (v1.10) — the places it may not use are not read from the values."""
    from apps.core import mfa  # QR drawing (SVG) shared with the second factor and the access links

    from . import fill

    form = FORMS.get(code)
    if form is None:
        raise RuleViolation(_("Unknown form."))
    last = JournalEntry.objects.filter(call=call).order_by("-seq").first()
    number = call.documents.filter(type__code=form.document_type, title__startswith=form.title[0]).count() + 1
    stage = _stage(call)
    sections = _build(form, call, about)
    # what was typed on line over what the registry knows, and the computations — on every rendering since 1.10: a
    # form filed as the registry gives it is laid out, ordered and totalled like one completed on line
    fill.apply_values(sections, values or {}, policy or fill.FULL, fill.port_tz(call))
    block = fill.signature_block(call, form, values, issuer_role)
    for s in sections:
        if s["kind"] == "qr":
            s["image"] = mfa.svg_data_uri(mfa.qr_svg(s["url"]))
    return {
        "form": form, "call": call, "vessel": call.vessel, "port": call.port, "stage": stage, "where": _where(call),
        "arrival": (f"ATA {dt(call.ata)}" if call.ata else f"ETA {dt(call.eta)}"), "multi_stage": call.stages.count() > 1,
        "sections": sections, "generated_at": timezone.now(),
        "registry_seq": last.seq if last else 0, "registry_hash": last.hash if last else "",
        "number": f"{form.code}-{call.reference}-{number:02d}",
        "signers": [(role, role_label(role) if role else "", fr, en) for role, (fr, en) in block],
        "customised": fill.said(sections), "model": (values or {}).get("#model", ""),
        "generated_by": actor.label if actor is not None else "",
        "signature_count": MilestoneSignature.objects.filter(milestone__call=call).count(),
    }


def _build(form: Form, call: PortCall, about) -> list[dict]:
    import inspect

    if about is not None and "about" in inspect.signature(form.build).parameters:
        return form.build(call, about=about)
    return form.build(call)


def keyed_sections(call: PortCall, code: str, about=None, *, values: dict | None = None, policy=None) -> list[dict]:
    """The sections of a form with the keys of their fillable places (the on-line completion, v1.8). *values* says
    how many rows, paragraphs, checks and headings the person added; *policy* what it may add at all (v1.10)."""
    from . import fill

    form = FORMS.get(code)
    if form is None:
        raise RuleViolation(_("Unknown form."))
    return fill.keyed(_build(form, call, about), values, policy or fill.FULL)


def render(call: PortCall, code: str, actor=None, *, about=None, values: dict | None = None, policy=None,
           issuer_role: str = "") -> str:
    return render_to_string("registry/reports/form.html",
                            context(call, code, actor, about=about, values=values, policy=policy, issuer_role=issuer_role))


def issue(call: PortCall, actor, code: str, **kwargs):
    """A form a person files — from the forms page, the documents tab or the API. Refused on a frozen call (closed,
    archived, rejected, cancelled, expired): nothing is added to it by hand. Only the written act of the very decision
    that froze a call is still filed there, and that goes through ``auto_issue``. (Until 1.9 this door was open: a
    party could file a new time sheet or a letter of protest on a call the harbour master had closed.)"""
    ensure_open(call)
    return _file(call, actor, code, **kwargs)


def _file(call: PortCall, actor, code: str, *, as_role: str | None = None, confidentiality: str = "",
          counterpart_role: str = "", audience_roles: list[str] | None = None, about=None, values: dict | None = None,
          signers: list[str] | None = None):
    """File the form into the call as a generated document (hash, version, signatures), under the actor's role
    (*as_role* when the actor holds several of the form's roles). A later issue of the same form by the same party
    becomes the next version of its document; the earlier one stays readable. Another party filing the same form
    (the second surveyor, the ship after the terminal) files its own document. *values*: what was typed on line;
    *signers*: the roles that sign it (default: those the port requires for the type of document)."""
    from ..documents import upload_document
    from ..rights import is_document_issuer

    form = FORMS.get(code)
    if form is None:
        raise RuleViolation(_("Unknown form."))
    roles = set(actor.roles) & form.roles
    if not roles:
        raise PermissionRefused(_("This form is not generated by your role."))
    if not offered(call, form):
        raise RuleViolation(_("This form does not apply to the operations of this call."))
    from . import fill

    role = as_role if as_role in roles else sorted(roles)[0]
    # the rule of the port as the screen applied it: what any of the issuing roles of the person allows
    html = render(call, code, actor, about=about, values=values, policy=fill.policy_for(call.port, code, sorted(roles)), issuer_role=role)
    content = ContentFile(html.encode("utf-8"), name=f"{call.reference}_{form.code.lower()}.html")
    content.content_type = "text/html"
    title = f"{form.title[0]} / {form.title[1]} — {call.reference}"
    previous = next((d for d in call.documents.filter(type__code=form.document_type, title=title, generated=True,
                                                      status__in=["ISSUED", "SIGNED"]).order_by("-created_at")
                     if d.issuer_role == role and is_document_issuer(actor, d)), None)
    return upload_document(call, actor, form.document_type, content, title=title, generated=True, previous=previous,
                           as_role=role, confidentiality=confidentiality, counterpart_role=counterpart_role,
                           audience_roles=audience_roles, signers=signers)


def auto_issue(call: PortCall, actor, code: str, **kwargs):
    """File a form as the consequence of another act of the same party — the written act of a decision, the
    notice of readiness once tendered, the safety checklist once signed by both sides, the time sheet with the
    statement of facts. The act itself is never blocked by its paperwork: a form that cannot be generated is
    logged and left to be issued by hand from the forms page."""
    import logging

    from django.db import transaction

    try:
        with transaction.atomic():
            return _file(call, actor, code, **kwargs)
    except Exception:  # noqa: BLE001 — see the docstring
        logging.getLogger("fluxaa.forms").exception("form %s could not be filed automatically on %s", code, call.reference)
        return None
