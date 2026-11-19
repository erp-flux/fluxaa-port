"""Declaration of security (DoS) — SOLAS XI-2 regulation 9, ISPS Code part A §5, part B §5 and appendix 1
(FLX-CDC-002 v1.7, EXG-R-13).

A DoS is an agreement between a ship and the port facility (or between two ships) on who does what for security
during an interface. The platform keeps it in the security space — encrypted with the N4 keys, nothing of it in the
operational registry — and carries it through the Code's own steps:

* a request, by the ship's side (agency, master) or by the facility (the security authority, who acts as PFSO);
* the acknowledgement by the other side (part A §5.3);
* the content of appendix 1: the ship, the facility, the period, the activities, the security level of each side,
  the eleven security duties with the side that answers for each, the contacts, the annex of additional measures;
* the signatures: the master or the ship security officer for the ship (part A §5.4.1), the port facility security
  officer for the facility (§5.4.2) — a change after a signature voids both;
* the closing, and the retention for the period the Contracting Government sets (part A §5.6–5.7, SOLAS XI-2/9.2.3).

The ship's side reads and signs *its own* declaration only, by call. Nobody else but the security authority and the
harbour master reads it. The platform does not decide whether a DoS is required: it shows the situations in which
the Code provides for one (part A §5.2) from the data of the call, and the authority decides.
"""
from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.dates import parse_datetime
from apps.core.models import pick
from apps.registry.services.errors import NotVisible, PermissionRefused, RuleViolation, StrongAuthRequired

from . import services as n4
from .models import SecureItem

DB = n4.DB
SHIP_SIDE_ROLES = {"AGE", "NAV"}
OPEN_STATES = (SecureItem.Status.SUBMITTED, SecureItem.Status.UNDER_REVIEW)
# what can still be changed: a signed declaration too — the change voids the signatures and it goes back to be agreed
AMENDABLE = (*OPEN_STATES, SecureItem.Status.APPROVED, SecureItem.Status.APPROVED_COND)

# appendix 1 of the ISPS Code: the table of the security duties, each answered by the port facility, the ship, or both
MEASURES = [
    ("duties", "Exécution de toutes les tâches de sûreté", "Ensuring the performance of all security duties"),
    ("restricted", "Surveillance des zones d'accès restreint : seules les personnes autorisées y accèdent", "Monitoring restricted areas to ensure that only authorised personnel have access"),
    ("facility_access", "Contrôle de l'accès à l'installation portuaire", "Controlling access to the port facility"),
    ("ship_access", "Contrôle de l'accès au navire", "Controlling access to the ship"),
    ("facility_monitoring", "Surveillance de l'installation portuaire, y compris les postes à quai et les abords du navire", "Monitoring of the port facility, including berthing areas and areas surrounding the ship"),
    ("ship_monitoring", "Surveillance du navire, y compris les postes à quai et ses abords", "Monitoring of the ship, including berthing areas and areas surrounding the ship"),
    ("cargo", "Manutention de la cargaison", "Handling of cargo"),
    ("stores", "Livraison des provisions de bord", "Delivery of ship's stores"),
    ("baggage", "Manutention des bagages non accompagnés", "Handling unaccompanied baggage"),
    ("embarkation", "Contrôle de l'embarquement des personnes et de leurs effets", "Controlling the embarkation of persons and their effects"),
    ("communication", "Communications de sûreté disponibles à tout moment entre le navire et l'installation portuaire", "Ensuring that security communication is readily available between the ship and the port facility"),
]
MEASURE_SIDES = ("FACILITY", "SHIP", "BOTH")

# the situations in which the Code provides for a declaration (part A §5.2; part B §5.2–5.3) and the platform's own
REASONS = [
    ("LEVEL_HIGHER", "Le navire est à un niveau de sûreté supérieur à celui de l'installation ou de l'autre navire (A/5.2.1)", "The ship operates at a higher security level than the facility or the other ship (A/5.2.1)"),
    ("AGREEMENT", "Accord entre gouvernements contractants pour certains voyages ou navires (A/5.2.2)", "Agreement between Contracting Governments for certain voyages or ships (A/5.2.2)"),
    ("THREAT_INCIDENT", "Menace ou incident de sûreté touchant le navire ou l'installation (A/5.2.3)", "Security threat or incident involving the ship or the facility (A/5.2.3)"),
    ("NO_PFSP", "Navire dans un port dont l'installation n'a pas de plan de sûreté approuvé (A/5.2.4)", "Ship at a port facility with no approved port facility security plan (A/5.2.4)"),
    ("SHIP_TO_SHIP", "Opération de navire à navire avec un navire sans plan de sûreté approuvé (A/5.2.5)", "Ship-to-ship activity with a ship with no approved ship security plan (A/5.2.5)"),
    ("FACILITY_CONCERN", "Interface jugée préoccupante par l'évaluation de sûreté de l'installation, à l'initiative de l'agent de sûreté (B/5.3)", "Interface of particular concern in the port facility security assessment, at the officer's initiative (B/5.3)"),
    ("HIGH_LEVEL", "Niveau de sûreté élevé (niveau 2 ou 3) : déclaration probable (B/5.2)", "Heightened security level (2 or 3): a declaration is likely (B/5.2)"),
    ("OTHER", "Autre motif (à préciser dans l'annexe)", "Other reason (state it in the annex)"),
]
ACTIVITIES = [
    ("CARGO_LIQUID", "Transfert de cargaison liquide (chargement / déchargement)", "Liquid cargo transfer (loading / discharge)"),
    ("CARGO_DRY", "Manutention de vrac solide ou de marchandises diverses", "Dry bulk or general cargo handling"),
    ("CARGO_UNITISED", "Conteneurs, rouliers, véhicules", "Containers, ro-ro, vehicles"),
    ("BUNKERING", "Soutage", "Bunkering"),
    ("STORES", "Livraison de provisions et de pièces", "Delivery of stores and spares"),
    ("STS", "Transfert de navire à navire", "Ship-to-ship transfer"),
    ("DOUBLE_BANKING", "Accostage à couple", "Double banking"),
    ("PERSONS", "Embarquement / débarquement de personnes (relève d'équipage, visiteurs)", "Embarkation / disembarkation of persons (crew change, visitors)"),
    ("BAGGAGE", "Bagages non accompagnés", "Unaccompanied baggage"),
    ("REPAIR", "Réparations, travaux, personnel de terre à bord", "Repairs, works, shore personnel on board"),
    ("WASTE", "Collecte de déchets et d'eaux résiduelles", "Waste and slop collection"),
    ("OTHER", "Autre activité (à préciser)", "Other activity (specify)"),
]
# the activities the call's own operation models stand for, to prefill the request (M5 — ballast — and MX1 — any
# other — have none of their own: the parties tick them)
ACTIVITIES_OF_OPERATION = {
    "M1": ("CARGO_LIQUID",), "M2": ("CARGO_LIQUID",), "M3": ("CARGO_LIQUID", "STS"), "M4": ("BUNKERING",),
    "M6": ("WASTE",), "M7": ("REPAIR",), "M8": ("PERSONS", "STORES"), "M9": ("DOUBLE_BANKING",),
    "MB1": ("CARGO_DRY",), "MB2": ("CARGO_DRY",), "MG1": ("CARGO_DRY",), "MC1": ("CARGO_UNITISED",), "MR1": ("CARGO_UNITISED",),
}
CONTACTS = [
    ("pfso_name", "Agent de sûreté de l'installation portuaire (PFSO)", "Port facility security officer (PFSO)"),
    ("pfso_phone", "PFSO — téléphone ou canal VHF", "PFSO — telephone or VHF channel"),
    ("facility_contact", "Installation portuaire — contact permanent", "Port facility — 24 h contact"),
    ("master_name", "Capitaine", "Master"),
    ("sso_name", "Agent de sûreté du navire (SSO)", "Ship security officer (SSO)"),
    ("sso_phone", "SSO — téléphone ou canal VHF", "SSO — telephone or VHF channel"),
    ("cso_name", "Agent de sûreté de la compagnie (CSO)", "Company security officer (CSO)"),
    ("cso_phone", "CSO — contact 24 h", "CSO — 24 h contact"),
    ("company", "Compagnie", "Company"),
]
TEXT_KEYS = ["ship_name", "imo", "flag", "facility", "place", "annex", "reason_note", "activity_note", "other_ship_name",
             "other_ship_imo", "other_ship_signatory", *[c[0] for c in CONTACTS]]


def label(item) -> str:
    return pick(item[1], item[2])


# ---------------------------------------------------------------------------- what the call suggests
def hints(call) -> list[dict]:
    """The situations of the Code (part A §5.2) the call's data point to: shown to the parties of the call and to the
    authority, never stored. The Code leaves the decision to the officers; these are the reasons to ask the question."""
    out = []
    vessel = call.vessel
    if call.is_sts or call.link_kind in ("STS", "INNER", "OUTER") or {"M3", "M9"} & set(call.template_codes):
        out.append({"code": "SHIP_TO_SHIP", "fr": "Opération de navire à navire ou accostage à couple : l'autre navire a-t-il un plan de sûreté approuvé ? (A/5.2.5)",
                    "en": "Ship-to-ship or double-banked operation: does the other ship hold an approved ship security plan? (A/5.2.5)"})
    if call.port.security_level >= 2:
        out.append({"code": "HIGH_LEVEL", "fr": f"Le port est au niveau de sûreté {call.port.security_level} : une déclaration est probable (B/5.2).",
                    "en": f"The port is at security level {call.port.security_level}: a declaration is likely (B/5.2)."})
    today = timezone.localdate()
    if vessel.issc_valid_until is not None and vessel.issc_valid_until < today:
        out.append({"code": "ISSC", "fr": f"Le certificat ISSC du navire a expiré le {vessel.issc_valid_until:%d/%m/%Y} : à signaler à l'autorité.",
                    "en": f"The ship's ISSC expired on {vessel.issc_valid_until:%Y-%m-%d}: to be reported to the authority."})
    elif vessel.issc_valid_until is None:
        out.append({"code": "ISSC", "fr": "La fiche du navire n'indique pas la validité de son certificat ISSC.",
                    "en": "The vessel's page does not give the validity of its ISSC."})
    return out


def prefill(call) -> dict:
    """The request as the call and the vessel's page let it be filled."""
    vessel = call.vessel
    berth = call.berth or call.requested_berth
    activities = {a for c in call.template_codes for a in ACTIVITIES_OF_OPERATION.get(c, ())}
    # the call's own pairing says it too: a ship-to-ship partner, a ship double banked inside or outside another
    if call.is_sts:
        activities.add("STS")
    if call.link_kind in ("INNER", "OUTER"):
        activities.add("DOUBLE_BANKING")
    level = call.port.security_level
    return {
        "interface": "SHIP_SHIP" if call.is_sts else "SHIP_FACILITY",
        "ship_name": vessel.name, "imo": vessel.imo, "flag": vessel.flag, "facility": berth.name if berth else "",
        "place": call.port.name, "activities": sorted(activities), "ship_level": level, "facility_level": level,
        # only what the registry knows as a fact: the port's level. Whether the other ship of a ship-to-ship or
        # double-banked operation holds an approved plan (A/5.2.5) is a question the hints ask, not an answer
        "reasons": [h["code"] for h in hints(call) if h["code"] == "HIGH_LEVEL"],
        "continuous": False, "cso_name": vessel.cso_name, "cso_phone": vessel.cso_phone, "company": vessel.manager_name or vessel.owner_name,
        "valid_from": (call.atb or call.etb or call.eta), "valid_until": (call.etd or None), "measures": {},
    }


# ---------------------------------------------------------------------------- parsing and checks
def _when(value, label_):
    if not value:
        return None
    if hasattr(value, "isoformat"):
        return value
    parsed = parse_datetime(str(value))
    if parsed is None:
        raise RuleViolation(_("%(label)s: a date and time are expected.") % {"label": label_})
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


def parse(data, prefix: str = "dos_") -> dict:
    """The posted form (``dos_<key>``, ``dos_measure_<key>``, ``dos_activities`` …) or the API's object, as a payload."""
    if not hasattr(data, "getlist") and not any(str(k).startswith(prefix) for k in data):
        source = data
        getter, lister = source.get, lambda k: list(source.get(k) or [])
        measures = {k: v for k, v in (source.get("measures") or {}).items() if v}
        raw = lambda k: source.get(k)  # noqa: E731
    else:
        getter = data.get
        lister = (lambda k: data.getlist(f"{prefix}{k}")) if hasattr(data, "getlist") else (lambda k: list(data.get(f"{prefix}{k}") or []))
        measures = {key: getter(f"{prefix}measure_{key}") for key, _fr, _en in MEASURES if getter(f"{prefix}measure_{key}")}
        raw = lambda k: getter(f"{prefix}{k}")  # noqa: E731
    out = {k: (str(raw(k)).strip()[:1500] if raw(k) not in (None, "") else "") for k in TEXT_KEYS}
    out["interface"] = raw("interface") if raw("interface") in ("SHIP_FACILITY", "SHIP_SHIP") else "SHIP_FACILITY"
    out["activities"] = [a for a in lister("activities") if a in {c for c, _fr, _en in ACTIVITIES}]
    out["reasons"] = [r for r in lister("reasons") if r in {c for c, _fr, _en in REASONS}]
    for key in ("ship_level", "facility_level"):
        try:
            level = int(raw(key))
        except (TypeError, ValueError):
            level = None
        out[key] = level
    out["continuous"] = str(raw("continuous") or "").lower() in ("1", "true", "on", "yes")
    bad = [k for k, v in measures.items() if v not in MEASURE_SIDES or k not in {m[0] for m in MEASURES}]
    if bad:
        raise RuleViolation(_("Each security duty is answered by the facility, the ship or both."))
    out["measures"] = measures
    out["valid_from"] = _when(raw("valid_from"), _("Valid from"))
    out["valid_until"] = _when(raw("valid_until"), _("Valid until"))
    return out


def check(payload: dict, port, *, final: bool) -> list[str]:
    """Refuse what cannot be (an end before the start, a level out of 1–3), return the remarks. *final* is the check
    before a signature: every duty answered, the officers named."""
    remarks = []
    start, end = payload.get("valid_from"), payload.get("valid_until")
    if not payload.get("ship_name") or not payload.get("facility" if payload["interface"] == "SHIP_FACILITY" else "other_ship_name"):
        raise RuleViolation(_("Name the ship and the port facility (or the other ship) the declaration is between."))
    if not payload["activities"]:
        raise RuleViolation(_("List the activities the declaration covers."))
    if not payload["reasons"]:
        raise RuleViolation(_("State why a declaration of security is asked (part A §5.2)."))
    for key in ("ship_level", "facility_level"):
        if payload.get(key) not in (1, 2, 3):
            raise RuleViolation(_("A security level is 1, 2 or 3, for the ship and for the other side."))
    if not start or not end or end <= start:
        raise RuleViolation(_("Give the period of validity: it ends after it starts."))
    if payload["continuous"]:
        days = (end - start).total_seconds() / 86400
        if days > port.dos_continuous_max_days:
            raise RuleViolation(_("A continuous declaration lasts %(max)s days at most in this port (set by the port authority).") % {"max": port.dos_continuous_max_days})
        if payload["ship_level"] != payload["facility_level"]:
            raise RuleViolation(_("A continuous declaration holds at one security level: the levels of the ship and of the facility differ."))
    elif (end - start).days > 14:
        remarks.append(_("A declaration of more than two weeks covers several interfaces: make it a continuous declaration."))
    if "LEVEL_HIGHER" in payload["reasons"] and payload["ship_level"] <= payload["facility_level"]:
        raise RuleViolation(_("The reason 'ship at a higher level' needs a ship level above the facility's."))
    if payload["facility_level"] != port.security_level and payload["interface"] == "SHIP_FACILITY":
        remarks.append(_("The port is at security level %(l)s: the facility's level written here is %(f)s.") % {"l": port.security_level, "f": payload["facility_level"]})
    if final:
        missing = [label(m) for m in MEASURES if m[0] not in payload["measures"]]
        if missing:
            raise RuleViolation(_("Every security duty is answered before a signature: %(n)s left.") % {"n": len(missing)})
        if not (payload.get("pfso_name") or payload.get("other_ship_signatory")) or not (payload.get("sso_name") or payload.get("master_name")):
            raise RuleViolation(_("Name the officers who sign: the PFSO and the master or the ship security officer."))
        if not (payload.get("pfso_phone") or payload.get("facility_contact")) or not (payload.get("sso_phone") or payload.get("cso_phone")):
            raise RuleViolation(_("Give the telephone numbers or radio channels of the officers."))
    return remarks


def _stored(payload: dict) -> dict:
    out = {k: v for k, v in payload.items() if k not in ("valid_from", "valid_until")}
    return out


# ---------------------------------------------------------------------------- the two sides
def _side_user(actor):
    """The actor of the ship's side as the access log wants it, with or without an account."""
    if actor.user is not None:
        return actor.user
    return SimpleNamespace(pk=0, full_name=actor.label, email="master-link")


def _ship_role(actor) -> str:
    roles = set(actor.roles) & SHIP_SIDE_ROLES
    if not roles:
        raise NotVisible()
    return "NAV" if "NAV" in roles and actor.is_master else sorted(roles)[0]


def _item_of_call(call, reference) -> SecureItem:
    item = SecureItem.objects.using(DB).filter(reference=reference, call_id=call.pk, kind=SecureItem.Kind.DOS, port_code=call.port.code).first()
    if item is None:
        raise NotVisible()
    return item


def state(item: SecureItem, now=None) -> str:
    """OPEN (being agreed), TO_SIGN, IN_FORCE, EXPIRED, REFUSED or CLOSED — what a reader asks first."""
    now = now or timezone.now()
    if item.status == SecureItem.Status.REFUSED:
        return "REFUSED"
    if item.status == SecureItem.Status.CLOSED or item.closed_at:
        return "CLOSED"
    if item.status in (SecureItem.Status.APPROVED, SecureItem.Status.APPROVED_COND):
        if item.valid_until and item.valid_until < now:
            return "EXPIRED"
        return "IN_FORCE" if item.valid_from is None or item.valid_from <= now else "SIGNED"
    if item.signed_ship_at or item.signed_facility_at:
        return "TO_SIGN"
    return "OPEN"


def _summary(item: SecureItem, payload: dict) -> dict:
    return {"item": item, "payload": payload, "state": state(item),
            "measures": [{"key": m[0], "label": label(m), "side": payload.get("measures", {}).get(m[0], "")} for m in MEASURES],
            "activities": [label(a) for a in ACTIVITIES if a[0] in payload.get("activities", [])],
            "reasons": [label(r) for r in REASONS if r[0] in payload.get("reasons", [])],
            "contacts": [(label(c), payload.get(c[0], "")) for c in CONTACTS if payload.get(c[0])]}


def _write(item: SecureItem, payload: dict, *, changed: list[str], actor_label: str) -> None:
    stored = _stored(payload)
    stored["revisions"] = (payload.get("revisions") or []) + [{"at": timezone.now().isoformat(), "by": actor_label, "changed": changed}]
    item.payload_enc = n4.encrypt(stored)


def _load(item: SecureItem) -> dict:
    payload = n4.decrypt(item.payload_enc)
    payload["valid_from"], payload["valid_until"] = item.valid_from, item.valid_until
    return payload


def _changes(old: dict, new: dict) -> list[str]:
    keys = {*old, *new} - {"revisions"}
    return sorted(k for k in keys if old.get(k) != new.get(k))


# ---------------------------------------------------------------------------- operations
def open_request(call, actor, data, *, request=None) -> tuple[str, list[str]]:
    """The ship's side asks for a DoS (or proposes its terms). Returns the reference and the remarks."""
    role = _ship_role(actor)
    if call.is_terminal_state:
        raise RuleViolation(_("The call is closed."))
    payload = parse(data)
    remarks = check(payload, call.port, final=False)
    return _create(call, actor, role, payload, initiated_by="SHIP", request=request), remarks


def _create(call, actor, role, payload, *, initiated_by, request=None) -> str:
    port = call.port
    year = timezone.now().year
    payload = {**payload, "initiated_by": initiated_by}
    with transaction.atomic(using=DB):
        n4.SecureSequence.objects.using(DB).get_or_create(port_code=port.code, year=year)
        seq = n4.SecureSequence.objects.using(DB).select_for_update().get(port_code=port.code, year=year)
        seq.last_value += 1
        seq.save(using=DB, update_fields=["last_value"])
        reference = f"N4-{port.code}-{year}-{seq.last_value:04d}"
        item = SecureItem(
            reference=reference, port_code=port.code, call_id=call.pk, call_reference=call.reference, vessel_name=call.vessel.name,
            kind=SecureItem.Kind.DOS, submitted_by_id=actor.user.pk if actor.user else 0, submitted_by_label=actor.label,
            submitted_role=role, submitted_org_label=str(actor.org) if actor.org else "", valid_from=payload["valid_from"],
            valid_until=payload["valid_until"], due_at=payload["valid_from"],
        )
        _write(item, payload, changed=["created"], actor_label=actor.label)
        item.save(using=DB)
    n4._log(port.code, _side_user(actor), role, "CREATE", item, detail=reference, request=request)
    n4._alert_security_users(port, reference)
    return reference


def for_ship_side(call, actor, *, request=None) -> list[dict]:
    """The declarations of this call, to the parties who make them: agency and master, nobody else."""
    role = _ship_role(actor)
    items = list(SecureItem.objects.using(DB).filter(port_code=call.port.code, call_id=call.pk, kind=SecureItem.Kind.DOS).order_by("-submitted_at"))
    if items:
        n4._log(call.port.code, _side_user(actor), role, "DOS_VIEW", detail=f"{len(items)} DoS", request=request)
    return [_summary(i, _load(i)) for i in items]


def amend_ship(call, actor, reference, data, *, request=None) -> list[str]:
    role = _ship_role(actor)
    item = _item_of_call(call, reference)
    if item.status not in AMENDABLE:
        raise RuleViolation(_("This declaration is no longer open to changes."))
    return _amend(item, call.port, actor, role, data, request)


def amend_facility(user, port, reference, data, *, request=None) -> list[str]:
    item, role = n4._item_for(user, reference, port)
    if role != "SUR" or item.kind != SecureItem.Kind.DOS:
        raise PermissionRefused(_("Only the security authority amends the facility's side."))
    if item.status not in AMENDABLE:
        raise RuleViolation(_("This declaration is no longer open to changes."))
    return _amend(item, port, SimpleNamespace(user=user, label=f"{user.full_name} <{user.email}>"), "SUR", data, request)


def _amend(item, port, actor, role, data, request) -> list[str]:
    old = _load(item)
    new = parse(data)
    new["initiated_by"] = old.get("initiated_by", "SHIP")
    new["revisions"] = old.get("revisions", [])
    remarks = check(new, port, final=False)
    changed = _changes(old, new)
    if not changed:
        return remarks
    with transaction.atomic(using=DB):
        voided = bool(item.signed_ship_at or item.signed_facility_at)
        _write(item, new, changed=changed, actor_label=actor.label)
        item.valid_from, item.valid_until = new["valid_from"], new["valid_until"]
        item.signed_ship_at = item.signed_facility_at = None
        item.signed_ship_by = item.signed_facility_by = ""
        if voided:
            item.status = SecureItem.Status.UNDER_REVIEW
        item.save(using=DB)
    user = actor.user if getattr(actor, "user", None) is not None else _side_user(actor)
    n4._log(port.code, user, role, "DOS_AMEND", item, detail=", ".join(changed)[:280] + (" (signatures void)" if voided else ""), request=request)
    return remarks


def acknowledge(user, port, reference, *, request=None) -> SecureItem:
    """The facility acknowledges the request (part A §5.3)."""
    item, role = n4._item_for(user, reference, port)
    if role != "SUR" or item.kind != SecureItem.Kind.DOS:
        raise PermissionRefused(_("Only the security authority acknowledges a request."))
    if item.status != SecureItem.Status.SUBMITTED:
        raise RuleViolation(_("This request is already acknowledged."))
    item.status = SecureItem.Status.UNDER_REVIEW
    item.save(using=DB)
    n4._log(port.code, user, role, "DOS_ACK", item, request=request)
    return item


def sign_ship(call, actor, reference, *, signatory: str, request=None) -> SecureItem:
    """The master or the ship security officer signs for the ship (part A §5.4.1): the declaration complete, in the
    name typed — the account or the master's link is the proof, the name is what the form carries."""
    role = _ship_role(actor)
    item = _item_of_call(call, reference)
    if item.status not in OPEN_STATES:
        raise RuleViolation(_("This declaration is not open to signature."))
    if item.signed_ship_at:
        raise RuleViolation(_("The ship has already signed."))
    if not (signatory or "").strip():
        raise RuleViolation(_("Give the name of the master or ship security officer who signs."))
    check(_load(item), call.port, final=True)
    item.signed_ship_at = timezone.now()
    item.signed_ship_by = f"{signatory.strip()[:120]} — {actor.label}"[:200]
    _both_signed(item)
    item.save(using=DB)
    n4._log(call.port.code, _side_user(actor), role, "DOS_SIGN", item, detail="ship", request=request)
    return item


def sign_facility(user, port, reference, *, signatory: str = "", strong_auth: bool, request=None) -> SecureItem:
    """The port facility security officer signs for the facility (part A §5.4.2): a decision, so a recent second factor."""
    item, role = n4._item_for(user, reference, port)
    if role != "SUR" or item.kind != SecureItem.Kind.DOS:
        raise PermissionRefused(_("Only the security authority signs for the port facility."))
    if not strong_auth:
        raise StrongAuthRequired()
    if item.status not in OPEN_STATES:
        raise RuleViolation(_("This declaration is not open to signature."))
    if item.signed_facility_at:
        raise RuleViolation(_("The facility has already signed."))
    check(_load(item), port, final=True)
    item.signed_facility_at = timezone.now()
    item.signed_facility_by = f"{(signatory or user.full_name).strip()[:120]} — {user.email}"[:200]
    _both_signed(item)
    item.save(using=DB)
    n4._log(port.code, user, role, "DOS_SIGN", item, detail="facility", request=request)
    return item


def _both_signed(item: SecureItem) -> None:
    if item.signed_ship_at and item.signed_facility_at:
        item.status = SecureItem.Status.APPROVED
        item.decided_at = max(item.signed_ship_at, item.signed_facility_at)
        item.decided_by_label = f"{item.signed_facility_by}; {item.signed_ship_by}"[:200]
        item.decision_enc = n4.encrypt({"decision": "SIGNED", "modalities": "Declaration signed by both sides."})
    else:
        item.status = SecureItem.Status.UNDER_REVIEW


def refuse(user, port, reference, *, reason: str, request=None) -> SecureItem:
    item, role = n4._item_for(user, reference, port)
    if role != "SUR" or item.kind != SecureItem.Kind.DOS:
        raise PermissionRefused(_("Only the security authority refuses a request."))
    if item.status not in OPEN_STATES:
        raise RuleViolation(_("This declaration is not open to a decision."))
    if not (reason or "").strip():
        raise RuleViolation(_("State the reason."))
    item.status = SecureItem.Status.REFUSED
    item.decided_at, item.decided_by_id = timezone.now(), user.pk
    item.decided_by_label = f"{user.full_name} <{user.email}>"
    item.decision_enc = n4.encrypt({"decision": "REFUSED", "modalities": reason.strip()})
    item.save(using=DB)
    n4._log(port.code, user, role, "DOS_REFUSE", item, request=request)
    return item


def close(user, port, reference, *, request=None) -> SecureItem:
    """The activities are over and the declaration is kept for the period the port sets (part A §5.6)."""
    item, role = n4._item_for(user, reference, port)
    if role != "SUR" or item.kind != SecureItem.Kind.DOS:
        raise PermissionRefused(_("Only the security authority closes a declaration."))
    if item.closed_at or item.status in (SecureItem.Status.REFUSED, SecureItem.Status.CLOSED):
        raise RuleViolation(_("This declaration is already closed."))
    item.closed_at = timezone.now()
    item.status = SecureItem.Status.CLOSED
    item.save(using=DB)
    n4._log(port.code, user, role, "DOS_CLOSE", item, request=request)
    return item


def read_for_authority(user, port, reference, *, request=None) -> dict:
    """The declaration as the security authority and the harbour master read it."""
    content = n4.read_item(user, port, reference, request=request)
    item = content["item"]
    if item.kind != SecureItem.Kind.DOS:
        raise NotVisible()
    ends = item.closed_at or item.valid_until or timezone.now()
    return {**content, **_summary(item, _load(item)), "retention_until": ends + timedelta(days=365 * port.retention_years)}


# ---------------------------------------------------------------------------- the form
def _local(value) -> str:
    return timezone.localtime(value).strftime("%Y-%m-%dT%H:%M") if value else ""


def form_view(payload: dict | None) -> dict:
    """The declaration as the form shows it: every choice with its label and whether it is ticked."""
    p = payload or {}
    return {
        "p": p, "valid_from": _local(p.get("valid_from")), "valid_until": _local(p.get("valid_until")),
        "interface": p.get("interface", "SHIP_FACILITY"),
        "activities": [(a[0], label(a), a[0] in p.get("activities", [])) for a in ACTIVITIES],
        "reasons": [(r[0], label(r), r[0] in p.get("reasons", [])) for r in REASONS],
        "measures": [(m[0], label(m), (p.get("measures") or {}).get(m[0], "")) for m in MEASURES],
        "contacts": [(c[0], label(c), p.get(c[0], "")) for c in CONTACTS],
    }
