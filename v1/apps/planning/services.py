"""Planning of the port (v1.9): berth plan and closures, time of arrival, anchorage, movements, watch log, weather.

Every alert raised here is information for the people who decide — the harbour master, the terminal, the master, the
agency: the platform stops nothing by itself.
"""
from __future__ import annotations

import math
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.ais.models import VesselPosition
from apps.core.bilingual import both, in_language
from apps.core.models import Berth
from apps.core.numbers import parse_decimal
from apps.registry.models import ACTIVE_STATUSES, Alert, AlertKind, CallStatus, PortCall
from apps.registry.services import journal, rights
from apps.registry.services.calls import call_url
from apps.registry.services.errors import PermissionRefused, RuleViolation
from apps.registry.services.notifications import notify

from .models import (
    AnchoragePosition,
    ArrivalRequest,
    BerthClosure,
    MarineResource,
    Movement,
    WatchLogEntry,
    WeatherObservation,
)

OFFICE = ("CAP", "APO")                 # the harbour master's office: plans, closes a berth, keeps the watch log
MARINE = ("SVC", "CAP", "APO")          # the marine services assign their pilots and tugs
WEATHER_ROLES = ("CAP", "APO", "TER", "SVC")
AIS_FRESH = timedelta(hours=2)
RESOURCE_GAP = timedelta(minutes=90)    # a pilot or a tug is not on two movements closer than this
ALONGSIDE = (CallStatus.AT_BERTH, CallStatus.IN_OPERATION, CallStatus.OPS_COMPLETE)


def can_read_plan(actor) -> bool:
    return rights.can_read_report(actor, "PORT_PLAN")


def _office(actor, message=None):
    if not actor.has(*OFFICE) or actor.user is None:
        raise PermissionRefused(message or _("This is done by the harbour master's office."))


# ================================================================================================ berths
LIMITS = (("loa_m", "max_loa_m", gettext_lazy("length overall (m)")), ("beam_m", "max_beam_m", gettext_lazy("beam (m)")), ("draft_m", "max_draft_m", gettext_lazy("draught (m)")),
          ("dwt", "max_dwt", gettext_lazy("deadweight (t)")), ("displacement_t", "max_displacement_t", gettext_lazy("displacement (t)")),
          ("air_draft_m", "max_air_draft_m", gettext_lazy("air draught (m)")))


def fit(berth: Berth, vessel) -> list[str]:
    """What of the vessel's file exceeds the limits of the berth: one line per limit exceeded."""
    out = []
    for attr, limit_attr, label in LIMITS:
        value, limit = getattr(vessel, attr, None), getattr(berth, limit_attr, None)
        if value is not None and limit is not None and value > limit:
            out.append(f"{label} {value:g} > {limit:g}")
    return out


def window(call) -> tuple:
    """The time a call holds — or is expected to hold — its berth."""
    start = call.atb or call.etb or call.eta
    end = call.atd or call.etd or (start + timedelta(hours=36) if start else None)
    if start and end and end <= start:
        end = start + timedelta(hours=1)
    return start, end


def _overlap(a_start, a_end, b_start, b_end) -> bool:
    return a_start < b_end and b_start < a_end


def berth_plan(port, start, end, user=None) -> list[dict]:
    """Berth by berth over a period: the calls that hold or ask for it, the closures, and what collides."""
    mine = set(rights.call_queryset_for_user(user).values_list("pk", flat=True)) if user is not None else set()
    calls = list(PortCall.objects.filter(port=port, status__in=[*ACTIVE_STATUSES, CallStatus.DEPARTED]).exclude(status=CallStatus.DRAFT)
                 .filter(Q(berth__isnull=False) | Q(requested_berth__isnull=False)).select_related("vessel", "berth", "requested_berth", "agency"))
    closures = list(BerthClosure.objects.filter(port=port, cancelled_at__isnull=True, ends_at__gt=start, starts_at__lt=end).select_related("berth"))
    span = (end - start).total_seconds()

    def bar(a, b):
        left = max((a - start).total_seconds() / span * 100, 0)
        right = min((b - start).total_seconds() / span * 100, 100)
        return {"left": round(left, 2), "width": round(max(right - left, 0.6), 2)}

    rows = []
    for berth in Berth.objects.filter(port=port, is_active=True).order_by("kind", "code"):
        items = []
        for call in calls:
            assigned = call.berth_id == berth.pk
            if not assigned and not (call.berth_id is None and call.requested_berth_id == berth.pk):
                continue
            s, e = window(call)
            if s is None or not _overlap(s, e, start, end):
                continue
            items.append({"kind": "call", "call": call, "assigned": assigned, "start": s, "end": e, "link": call.pk in mine,
                          "label": call.vessel.name, "exceeds": fit(berth, call.vessel), **bar(s, e)})
        for closure in (c for c in closures if c.berth_id == berth.pk):
            items.append({"kind": "closure", "closure": closure, "start": closure.starts_at, "end": closure.ends_at,
                          "label": closure.get_kind_display(), **bar(closure.starts_at, closure.ends_at)})
        items.sort(key=lambda i: i["start"])
        clashes = []
        firm = [i for i in items if i["kind"] == "closure" or i["assigned"]]
        for index, a in enumerate(firm):
            for b in firm[index + 1:]:
                if a["kind"] == "closure" and b["kind"] == "closure":
                    continue
                if _overlap(a["start"], a["end"], b["start"], b["end"]):
                    clashes.append({"a": a, "b": b, "from": max(a["start"], b["start"]), "to": min(a["end"], b["end"])})
        # a berth asked for while it is held or closed: nothing is committed yet, and it is the question the planner has
        # to settle (another berth, another time, a wait at anchor) — said in words, not left to two bars on each other
        asks = [{"a": wish, "b": held, "from": max(wish["start"], held["start"]), "to": min(wish["end"], held["end"])}
                for wish in items if wish["kind"] == "call" and not wish["assigned"]
                for held in firm if _overlap(wish["start"], wish["end"], held["start"], held["end"])]
        rows.append({"berth": berth, "items": items, "clashes": clashes, "asks": asks})
    return rows


def assignment_warnings(call, berth, start=None, end=None) -> list[tuple[str, str]]:
    """What the harbour master should know when a berth is given to a call: limits exceeded, another vessel there
    at the same time, the berth closed. (French, English) pairs."""
    start = start or window(call)[0]
    end = end or window(call)[1]
    out = []
    # the names of the limits are read in each language: the alert is kept in both
    text_fr, text_en = both(lambda: "; ".join(fit(berth, call.vessel)))
    if text_fr:
        out.append((f"le navire dépasse les limites du poste {berth.code} ({text_fr})", f"the vessel exceeds the limits of berth {berth.code} ({text_en})"))
    if start is None:
        return out
    others = PortCall.objects.filter(port=call.port, berth=berth, status__in=ACTIVE_STATUSES).exclude(pk=call.pk).select_related("vessel")
    for other in others:
        s, e = window(other)
        if s and _overlap(start, end, s, e):
            out.append((f"{other.vessel.name} ({other.reference}) tient le poste {berth.code} du {s:%d/%m %H:%M} au {e:%d/%m %H:%M} UTC",
                        f"{other.vessel.name} ({other.reference}) holds berth {berth.code} from {s:%d/%m %H:%M} to {e:%d/%m %H:%M} UTC"))
    for closure in BerthClosure.objects.filter(berth=berth, cancelled_at__isnull=True, ends_at__gt=start, starts_at__lt=end):
        out.append((f"le poste {berth.code} est indisponible du {closure.starts_at:%d/%m %H:%M} au {closure.ends_at:%d/%m %H:%M} UTC ({closure.reason})",
                    f"berth {berth.code} is closed from {closure.starts_at:%d/%m %H:%M} to {closure.ends_at:%d/%m %H:%M} UTC ({closure.reason})"))
    return out


def alert_on_assignment(call, berth) -> Alert | None:
    """Called when a berth is assigned (authorization of berthing): what collides is written on the call as an alert
    for the port authority that assigns, the harbour master, the agency and the terminal (EXG-M-01, M-03: told to the
    one who decides and to the one who asked). The assignment stands — people decide."""
    warnings = assignment_warnings(call, berth)
    if not warnings:
        return None
    alert = Alert.objects.create(
        call=call, kind=AlertKind.BERTH, recipient_roles=["CAP", "APO", "AGE", "TER"],
        message_fr=(f"Poste {berth.code} attribué : " + " ; ".join(w[0] for w in warnings))[:500],
        message_en=(f"Berth {berth.code} assigned: " + "; ".join(w[1] for w in warnings))[:500])
    notify(call, ["CAP", "APO", "AGE", "TER"], key=f"berth-alert:{alert.pk}", url=call_url(call), realtime=True,
           title_fr=f"{call.reference} : poste {berth.code} — {warnings[0][0]}"[:300], title_en=f"{call.reference}: berth {berth.code} — {warnings[0][1]}"[:300])
    return alert


@transaction.atomic
def close_berth(actor, *, berth_id, starts_at, ends_at, kind: str, reason: str) -> BerthClosure:
    _office(actor, _("A berth is closed by the harbour master's office."))
    berth = Berth.objects.filter(pk=berth_id, port=actor.port).first()
    if berth is None:
        raise RuleViolation(_("Choose the berth."))
    if starts_at is None or ends_at is None or ends_at <= starts_at:
        raise RuleViolation(_("The closure ends after it starts."))
    reason = " ".join((reason or "").split())
    if len(reason) < 3:
        raise RuleViolation(_("Say why the berth is closed."))
    if kind not in BerthClosure.Kind.values:
        kind = BerthClosure.Kind.OTHER
    closure = BerthClosure.objects.create(port=actor.port, berth=berth, starts_at=starts_at, ends_at=ends_at, kind=kind, reason=reason[:300],
                                          created_by=actor.user, created_label=actor.label[:200])
    journal.record(port=actor.port, call=None, actor=actor, action="berth.closed", obj=closure, object_kind="berth_closure",
                   summary_fr=f"Poste {berth.code} indisponible du {starts_at:%d/%m %H:%M} au {ends_at:%d/%m %H:%M} UTC : {reason}",
                   summary_en=f"Berth {berth.code} closed from {starts_at:%d/%m %H:%M} to {ends_at:%d/%m %H:%M} UTC: {reason}",
                   visible_roles=["CAP", "APO", "DIR", "AGE", "TER", "SVC"])
    for call in PortCall.objects.filter(port=actor.port, status__in=ACTIVE_STATUSES).filter(Q(berth=berth) | Q(berth__isnull=True, requested_berth=berth)):
        s, e = window(call)
        if s and _overlap(s, e, starts_at, ends_at):
            notify(call, ["AGE", "TER", "CAP"], key=f"closure:{closure.pk}:{call.pk}", url=call_url(call), exclude_user=actor.user,
                   title_fr=f"{call.reference} : le poste {berth.code} sera indisponible du {starts_at:%d/%m %H:%M} au {ends_at:%d/%m %H:%M} UTC",
                   title_en=f"{call.reference}: berth {berth.code} will be closed from {starts_at:%d/%m %H:%M} to {ends_at:%d/%m %H:%M} UTC")
    return closure


def reopen_berth(actor, closure: BerthClosure, reason: str = "") -> None:
    _office(actor)
    if closure.cancelled_at is None:
        closure.cancelled_at, closure.cancel_reason = timezone.now(), (reason or "").strip()[:300]
        closure.save(update_fields=["cancelled_at", "cancel_reason"])


# ================================================================================================ time of arrival
def _distance_nm(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(float(lat1)), math.radians(float(lat2))
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(float(lon2) - float(lon1)) / 2) ** 2
    return 2 * 3440.065 * math.asin(math.sqrt(a))


def _latest_position(call, now, max_age=AIS_FRESH):
    mmsi = call.vessel.mmsi
    if not mmsi:
        return None
    return VesselPosition.objects.filter(port=call.port, mmsi=mmsi, observed_at__gte=now - max_age).order_by("-observed_at").first()


def ais_eta(call, now=None) -> dict | None:
    """The time of arrival at the pilot station computed from the last AIS position and speed of the vessel — beside
    the ETA her agency declared, never instead of it. None when the vessel is not heard, not under way or arrived."""
    now = now or timezone.now()
    port = call.port
    if call.ata is not None or port.pilot_station_lat is None or port.pilot_station_lon is None:
        return None
    position = _latest_position(call, now)
    if position is None or position.speed_kn is None or position.speed_kn < 3:
        return None
    distance = _distance_nm(position.latitude, position.longitude, port.pilot_station_lat, port.pilot_station_lon)
    eta = position.observed_at + timedelta(hours=distance / float(position.speed_kn))
    return {"eta": eta, "distance_nm": round(distance, 1), "speed_kn": float(position.speed_kn), "observed_at": position.observed_at,
            "gap_hours": round((eta - call.eta).total_seconds() / 3600, 1)}


@transaction.atomic
def request_arrival(actor, call, rta, reason: str) -> ArrivalRequest:
    """The harbour master asks the vessel to arrive at a given time (just-in-time arrival)."""
    if not actor.has("CAP") or actor.user is None:
        raise PermissionRefused(_("The time of arrival is requested by the harbour master."))
    if call.ata is not None or call.is_terminal_state:
        raise RuleViolation(_("The vessel has arrived: there is no time of arrival to request."))
    if rta is None or rta <= timezone.now():
        raise RuleViolation(_("The requested time of arrival is in the future."))
    reason = " ".join((reason or "").split())
    if len(reason) < 3:
        raise RuleViolation(_("Say why this time is requested (berth occupied until…, tide, pilot)."))
    call.arrival_requests.filter(cancelled_at__isnull=True).update(cancelled_at=timezone.now())
    req = ArrivalRequest.objects.create(call=call, rta=rta, reason=reason[:300], issued_by=actor.user, issued_label=actor.label[:200])
    Alert.objects.create(call=call, kind=AlertKind.ARRIVAL, recipient_roles=["AGE", "NAV", "TER", "SVC"],
                         message_fr=f"Heure d'arrivée demandée par la capitainerie : {rta:%d/%m %H:%M} UTC à la station de pilotage — {reason}"[:500],
                         message_en=f"Requested time of arrival from the harbour master: {rta:%d/%m %H:%M} UTC at the pilot station — {reason}"[:500])
    journal.record(port=call.port, call=call, actor=actor, role="CAP", action="arrival.requested", obj=req, object_kind="arrival_request",
                   summary_fr=f"Heure d'arrivée demandée : {rta:%d/%m %H:%M} UTC ({reason})", summary_en=f"Requested time of arrival: {rta:%d/%m %H:%M} UTC ({reason})",
                   visible_roles=["AGE", "NAV", "TER", "CAP", "APO", "SVC", "DIR"])
    notify(call, ["AGE", "TER", "SVC"], key=f"rta:{req.pk}", url=call_url(call), realtime=True, exclude_user=actor.user,
           title_fr=f"{call.reference} : arrivée demandée le {rta:%d/%m à %H:%M} UTC — à transmettre au navire",
           title_en=f"{call.reference}: arrival requested on {rta:%d/%m at %H:%M} UTC — to pass on to the vessel")
    return req


def current_arrival_request(call) -> ArrivalRequest | None:
    return call.arrival_requests.filter(cancelled_at__isnull=True).order_by("-issued_at").first()


def acknowledge_arrival(actor, req: ArrivalRequest) -> ArrivalRequest:
    """The agency (or the master through his link) confirms the vessel received the requested time."""
    if not (actor.has("NAV") or rights.is_principal_agent(actor, req.call)):
        raise PermissionRefused(_("The agency of the call or the master acknowledges the requested time of arrival."))
    if req.cancelled_at is not None:
        raise RuleViolation(_("This request was replaced."))
    if req.acknowledged_at is None:
        req.acknowledged_at, req.acknowledged_label = timezone.now(), actor.label[:200]
        req.save(update_fields=["acknowledged_at", "acknowledged_label"])
        journal.record(port=req.call.port, call=req.call, actor=actor, action="arrival.acknowledged", obj=req, object_kind="arrival_request",
                       summary_fr=f"Heure d'arrivée demandée ({req.rta:%d/%m %H:%M} UTC) reçue par le navire",
                       summary_en=f"Requested time of arrival ({req.rta:%d/%m %H:%M} UTC) received by the vessel",
                       visible_roles=["AGE", "NAV", "TER", "CAP", "APO", "SVC", "DIR"])
        notify(req.call, ["CAP"], key=f"rta:{req.pk}:ack", url=call_url(req.call),
               title_fr=f"{req.call.reference} : heure d'arrivée demandée reçue par le navire", title_en=f"{req.call.reference}: requested time of arrival received by the vessel")
    return req


def cancel_arrival(actor, req: ArrivalRequest) -> None:
    if not actor.has("CAP"):
        raise PermissionRefused(_("The time of arrival is requested by the harbour master."))
    if req.cancelled_at is None:
        req.cancelled_at = timezone.now()
        req.save(update_fields=["cancelled_at"])
        notify(req.call, ["AGE", "TER", "SVC"], key=f"rta:{req.pk}:cancelled", url=call_url(req.call), exclude_user=actor.user,
               title_fr=f"{req.call.reference} : l'heure d'arrivée demandée est levée — l'ETA de l'agence s'applique",
               title_en=f"{req.call.reference}: the requested time of arrival is lifted — the agency's ETA applies")


# ================================================================================================ anchorage
def _coordinate(value, label, low, high) -> float:
    try:
        number = float(parse_decimal(value))
    except (ValueError, TypeError) as exc:
        raise RuleViolation(_("%(field)s: write decimal degrees, for example 6.0915.") % {"field": label}) from exc
    if not low <= number <= high:
        raise RuleViolation(_("%(field)s: out of range.") % {"field": label})
    return number


@transaction.atomic
def assign_anchorage(actor, call, *, latitude, longitude, radius_m=300, berth_id=None) -> AnchoragePosition:
    if not actor.has("CAP") or actor.user is None:
        raise PermissionRefused(_("The anchorage position is given by the harbour master."))
    if call.is_terminal_state:
        raise RuleViolation(_("The call is closed."))
    lat, lon = _coordinate(latitude, _("Latitude"), -90, 90), _coordinate(longitude, _("Longitude"), -180, 180)
    try:
        radius = int(float(parse_decimal(radius_m or 300)))
    except (ValueError, TypeError) as exc:
        raise RuleViolation(_("Radius: write a number of metres.")) from exc
    if not 50 <= radius <= 5000:
        raise RuleViolation(_("Radius: between 50 and 5 000 metres."))
    berth = Berth.objects.filter(pk=berth_id, port=call.port).first() if berth_id else None
    call.anchorage_positions.filter(released_at__isnull=True).update(released_at=timezone.now())
    position = AnchoragePosition.objects.create(call=call, berth=berth, latitude=lat, longitude=lon, radius_m=radius, assigned_label=actor.label[:200])
    journal.record(port=call.port, call=call, actor=actor, role="CAP", action="anchorage.assigned", obj=position, object_kind="anchorage",
                   summary_fr=f"Position de mouillage attribuée : {lat:.4f}, {lon:.4f} (rayon {radius} m)",
                   summary_en=f"Anchorage position assigned: {lat:.4f}, {lon:.4f} (radius {radius} m)",
                   visible_roles=["AGE", "NAV", "CAP", "APO", "SVC", "DIR"])
    notify(call, ["AGE", "SVC"], key=f"anchorage:{position.pk}", url=call_url(call), exclude_user=actor.user,
           title_fr=f"{call.reference} : position de mouillage {lat:.4f}, {lon:.4f} (rayon {radius} m)",
           title_en=f"{call.reference}: anchorage position {lat:.4f}, {lon:.4f} (radius {radius} m)")
    return position


def release_anchorage(actor, position: AnchoragePosition) -> None:
    if not actor.has("CAP"):
        raise PermissionRefused(_("The anchorage position is given by the harbour master."))
    if position.released_at is None:
        position.released_at = timezone.now()
        position.save(update_fields=["released_at"])


def anchorage_state(position: AnchoragePosition, now=None) -> dict:
    """Where the vessel is heard against the position she was given."""
    now = now or timezone.now()
    report = _latest_position(position.call, now, max_age=timedelta(minutes=45))
    if report is None:
        return {"heard": False}
    metres = _distance_nm(position.latitude, position.longitude, report.latitude, report.longitude) * 1852
    return {"heard": True, "distance_m": int(round(metres)), "outside": metres > position.radius_m, "observed_at": report.observed_at,
            "speed_kn": float(report.speed_kn) if report.speed_kn is not None else None}


def watch_anchorages(now=None) -> int:
    """The scheduler's step: a vessel heard outside the circle she was given at anchor raises an alert — at most
    once an hour — for the harbour master, the agency and the master to look at. Dragging is theirs to judge."""
    now = now or timezone.now()
    raised = 0
    active = AnchoragePosition.objects.filter(released_at__isnull=True, call__status__in=ACTIVE_STATUSES).select_related("call", "call__vessel", "call__port")
    for position in active:
        if position.call.atb is not None and position.call.status in ALONGSIDE:
            continue  # she went alongside: the position no longer applies
        if position.last_alert_at and now - position.last_alert_at < timedelta(hours=1):
            continue
        state = anchorage_state(position, now)
        if not state.get("heard") or not state["outside"]:
            continue
        call = position.call
        with transaction.atomic():
            Alert.objects.create(
                call=call, kind=AlertKind.ANCHOR, recipient_roles=["CAP", "AGE", "NAV", "SVC"],
                message_fr=f"AIS : le navire est entendu à {state['distance_m']} m de sa position de mouillage (rayon {position.radius_m} m) — à vérifier : dérapage d'ancre ?",
                message_en=f"AIS: the vessel is heard {state['distance_m']} m from her anchorage position (radius {position.radius_m} m) — to check: dragging anchor?")
            position.last_alert_at = now
            position.save(update_fields=["last_alert_at"])
        notify(call, ["CAP", "AGE", "SVC"], key=f"anchor:{position.pk}:{now:%Y%m%d%H}", url=call_url(call), realtime=True,
               title_fr=f"{call.reference} : {call.vessel.name} à {state['distance_m']} m de sa position de mouillage — à vérifier",
               title_en=f"{call.reference}: {call.vessel.name} {state['distance_m']} m from her anchorage position — to check")
        raised += 1
    return raised


# ================================================================================================ movements
def _resources(port, ids) -> list[MarineResource]:
    wanted = [int(i) for i in ids if str(i).isdigit()]
    return list(MarineResource.objects.filter(port=port, pk__in=wanted, is_active=True))


def resource_clashes(movement: Movement, resources) -> list[str]:
    """Why a pilot, a tug or a gang cannot serve this movement: out of service, or on another movement too close."""
    out = []
    others = Movement.objects.filter(port=movement.port, status__in=("PLANNED", "CONFIRMED"), planned_at__gt=movement.planned_at - RESOURCE_GAP,
                                     planned_at__lt=movement.planned_at + RESOURCE_GAP).exclude(pk=movement.pk).select_related("call__vessel")
    for resource in resources:
        if resource.unavailable_at(movement.planned_at):
            out.append(_("%(r)s is out of service at that time (%(why)s).") % {"r": resource, "why": resource.unavailable_reason or "—"})
        for other in others:
            if resource.pk in (other.resource_ids or []):
                out.append(_("%(r)s is already on the %(kind)s of %(vessel)s at %(at)s.") % {
                    "r": resource, "kind": other.get_kind_display().lower(), "vessel": other.call.vessel.name,
                    "at": timezone.localtime(other.planned_at).strftime("%H:%M")})
    return out


def plan_movement(actor, call, *, kind: str, planned_at, place_from: str = "", place_to: str = "", note: str = "") -> Movement:
    if not actor.has(*MARINE) or actor.user is None:
        raise PermissionRefused(_("A movement is planned by the harbour master's office or the marine services."))
    if call.port_id != actor.port.pk or call.is_terminal_state or call.status == CallStatus.DRAFT:
        raise RuleViolation(_("Choose a call under way or expected."))
    if kind not in Movement.Kind.values:
        raise RuleViolation(_("Choose the kind of movement."))
    if planned_at is None:
        raise RuleViolation(_("Give the time of the movement."))
    return Movement.objects.create(port=call.port, call=call, kind=kind, planned_at=planned_at, place_from=place_from.strip()[:80],
                                   place_to=place_to.strip()[:80], note=note.strip()[:300], ordered_label=actor.label[:200])


def propose_movements(actor, day_start, day_end) -> int:
    """The movements the estimates of the calls imply for a day — arrival, berthing, unberthing — proposed as planned
    movements where none exists yet. The office and the marine services then adjust and assign."""
    if not actor.has(*MARINE) or actor.user is None:
        raise PermissionRefused(_("A movement is planned by the harbour master's office or the marine services."))
    calls = PortCall.objects.filter(port=actor.port, status__in=ACTIVE_STATUSES).exclude(status=CallStatus.DRAFT).select_related("berth", "requested_berth")
    # what is written on a proposal is kept and read by everyone: in the language of the port, not of whoever clicked
    with translation.override(actor.port.default_language or "fr"):
        return _propose(actor, calls, day_start, day_end)


def _propose(actor, calls, day_start, day_end) -> int:
    created = 0
    for call in calls:
        berth = call.berth or call.requested_berth
        place = berth.code if berth else call.get_requested_berth_kind_display()
        wanted = []
        if call.ata is None and day_start <= call.eta < day_end:
            wanted.append((Movement.Kind.ARRIVAL, call.eta, _("sea"), _("roads")))
        if call.atb is None and call.etb and day_start <= call.etb < day_end:
            wanted.append((Movement.Kind.BERTHING, call.etb, _("roads"), place))
        if call.atd is None and call.etd and day_start <= call.etd < day_end:
            wanted.append((Movement.Kind.UNBERTHING, call.etd, place, _("sea")))
        for kind, at, source, target in wanted:
            if not call.movements.filter(kind=kind).exclude(status="CANCELLED").exists():
                Movement.objects.create(port=call.port, call=call, kind=kind, planned_at=at, place_from=str(source), place_to=str(target),
                                        ordered_label=actor.label[:200], note=str(_("proposed from the estimates of the call")))
                created += 1
    return created


def update_movement(actor, movement: Movement, *, planned_at=None, resource_ids=None, note=None, confirm: bool = False) -> list[str]:
    """Change the time, assign pilots and tugs, confirm. Returns what collides — the assignment is recorded anyway:
    the person who assigns knows their crews, the platform tells them what it sees."""
    if not actor.has(*MARINE) or actor.user is None:
        raise PermissionRefused(_("Pilots and tugs are assigned by the marine services or the harbour master's office."))
    if movement.status in (Movement.Status.DONE, Movement.Status.CANCELLED):
        raise RuleViolation(_("This movement is finished."))
    if planned_at is not None:
        movement.planned_at = planned_at
    warnings = []
    if resource_ids is not None:
        resources = _resources(movement.port, resource_ids)
        movement.resource_ids = [r.pk for r in resources]
        warnings = resource_clashes(movement, resources)
    if note is not None:
        movement.note = note.strip()[:300]
    if confirm:
        movement.status, movement.confirmed_at, movement.confirmed_label = Movement.Status.CONFIRMED, timezone.now(), actor.label[:200]
    movement.save()
    if confirm:
        call = movement.call
        kind_fr, kind_en = both(movement.get_kind_display)
        notify(call, ["AGE", "TER", "CAP"], key=f"movement:{movement.pk}:confirmed:{movement.planned_at:%Y%m%d%H%M}", url="/port/mouvements/",
               exclude_user=actor.user, title_fr=f"{call.reference} : {kind_fr} — confirmé pour le {movement.planned_at:%d/%m à %H:%M} UTC",
               title_en=f"{call.reference}: {kind_en} — confirmed for {movement.planned_at:%d/%m at %H:%M} UTC")
    return warnings


def finish_movement(actor, movement: Movement, *, cancel: bool = False, reason: str = "") -> None:
    if not actor.has(*MARINE) or actor.user is None:
        raise PermissionRefused(_("A movement is closed by the marine services or the harbour master's office."))
    if movement.status in (Movement.Status.DONE, Movement.Status.CANCELLED):
        return
    if cancel:
        if len((reason or "").strip()) < 3:
            raise RuleViolation(_("Say why the movement is cancelled."))
        movement.status, movement.cancel_reason = Movement.Status.CANCELLED, reason.strip()[:300]
    else:
        movement.status, movement.done_at = Movement.Status.DONE, timezone.now()
    movement.save()


# ------------------------------------------------------------------------------------------------ emergency movement
EMERGENCY_KINDS = (Movement.Kind.SHIFTING, Movement.Kind.UNBERTHING, Movement.Kind.BERTHING)  # inside the port waters
EMERGENCY_HOURS = 12            # how long the order stands for the movement authorization
REGULARISE_WITHIN_HOURS = 24    # after which the missing account is recalled to the harbour master and the management
EVERY_PARTY = ["AGE", "NAV", "TER", "SVC", "CAP", "APO", "ADM", "SUR", "COM", "DIR"]


@transaction.atomic
def order_emergency(actor, call, *, kind: str, reason: str, place_from: str = "", place_to: str = "", ordered_at=None) -> Movement:
    """The harbour master orders a movement at once: fire, weather, security, damage to the berth or to the vessel.

    The order is told to every party of the call, written in the journal of the call and in the watch log, and it
    stands for twelve hours for the movement authorization that the facts of the movement wait for. It stands for
    nothing else: a departure from the port keeps its clearance, a detention keeps the vessel. It is regularised
    afterwards by the harbour master's written account — the call is not closed before (EXG-M-08).

    *ordered_at* is the time the order was given (by radio, on the quay) when it is entered afterwards: the facts of
    the movement are judged at their own time, like every fact of the registry. Not in the future, not older than a
    day: beyond, the regular way — a request, a decision — applies."""
    from apps.registry.services.errors import StrongAuthRequired

    if not actor.has("CAP") or actor.user is None:
        raise PermissionRefused(_("An emergency movement is ordered by the harbour master."))
    if not actor.strong_auth:
        raise StrongAuthRequired()
    if call.port_id != actor.port.pk or call.status not in ACTIVE_STATUSES or call.status == CallStatus.DRAFT:
        raise RuleViolation(_("An emergency movement is ordered for a call under way."))
    if kind not in EMERGENCY_KINDS:
        raise RuleViolation(_("In an emergency a vessel is berthed, shifted or unberthed. A departure from the port keeps its clearance."))
    reason = " ".join((reason or "").split())
    if len(reason) < 10:
        raise RuleViolation(_("Say what makes the movement urgent: the order is read by every party of the call."))
    now = timezone.now()
    given = ordered_at or now
    if given > now + timedelta(minutes=5):
        raise RuleViolation(_("An emergency order is not given in advance: plan the movement, or enter the time the order was given."))
    if given < now - timedelta(hours=REGULARISE_WITHIN_HOURS):
        raise RuleViolation(_("An order given more than a day ago is no longer entered as an emergency: the movement is regularised by a decided request."))
    given = min(given, now)
    if emergency_in_force(call, given) is not None or emergency_in_force(call, now) is not None:
        raise RuleViolation(_("An emergency order is already in force for this call."))
    if not place_from.strip() and call.berth_id and kind != Movement.Kind.BERTHING:
        place_from = call.berth.code  # she leaves the berth she holds: said without being typed
    movement = Movement.objects.create(
        port=call.port, call=call, kind=kind, planned_at=given, place_from=" ".join(place_from.split())[:80], place_to=" ".join(place_to.split())[:80],
        status=Movement.Status.CONFIRMED, ordered_label=actor.label[:200], confirmed_at=now, confirmed_label=actor.label[:200],
        emergency=True, emergency_reason=reason[:400], ordered_by=actor.user, stands_until=given + timedelta(hours=EMERGENCY_HOURS))
    at_fr = f" (ordre donné à {given:%d/%m %H:%M} UTC)" if given < now - timedelta(minutes=5) else ""
    at_en = f" (order given at {given:%d/%m %H:%M} UTC)" if given < now - timedelta(minutes=5) else ""
    what = ({"BERTHING": "berthing", "SHIFTING": "shifting", "UNBERTHING": "unberthing"}[kind],
            {"BERTHING": "accostage", "SHIFTING": "déhalage", "UNBERTHING": "appareillage du poste"}[kind])
    where_fr = f" vers {movement.place_to}" if movement.place_to else ""
    where_en = f" to {movement.place_to}" if movement.place_to else ""
    journal.record(port=call.port, call=call, actor=actor, role="CAP", action="movement.emergency", obj=movement, object_kind="movement",
                   summary_fr=f"Mouvement d'urgence ordonné par la capitainerie{at_fr} : {what[1]}{where_fr}. Motif : {reason}. "
                              f"L'ordre tient lieu d'autorisation de mouvement jusqu'au {movement.stands_until:%d/%m %H:%M} UTC ; à régulariser.",
                   summary_en=f"Emergency movement ordered by the harbour master{at_en}: {what[0]}{where_en}. Reason: {reason}. "
                              f"The order stands for the movement authorization until {movement.stands_until:%d/%m %H:%M} UTC; to be regularised.",
                   payload={"kind": kind, "ordered_at": given.isoformat(), "stands_until": movement.stands_until.isoformat()})
    Alert.objects.create(call=call, kind=AlertKind.EMERGENCY, recipient_roles=EVERY_PARTY, blocking=True,
                         message_fr=f"Mouvement d'urgence ordonné ({what[1]}{where_fr}) : {reason}"[:500],
                         message_en=f"Emergency movement ordered ({what[0]}{where_en}): {reason}"[:500])
    notify(call, EVERY_PARTY, key=f"emergency:{movement.pk}", url=call_url(call), realtime=True, blocking=True, exclude_user=actor.user,
           title_fr=f"URGENCE — {call.reference} {call.vessel.name} : {what[1]}{where_fr} ordonné par la capitainerie. {reason}"[:300],
           title_en=f"EMERGENCY — {call.reference} {call.vessel.name}: {what[0]}{where_en} ordered by the harbour master. {reason}"[:300])
    WatchLogEntry.objects.create(
        port=call.port, category=WatchLogEntry.Category.INSTRUCTION, call=call, author_user=actor.user, author_label=actor.label[:200],
        author_role="CAP", snapshot={},
        text=(f"Mouvement d'urgence ordonné — {call.reference} {call.vessel.name} : {what[1]}{where_fr}. Motif : {reason}" if call.port.default_language == "fr"
              else f"Emergency movement ordered — {call.reference} {call.vessel.name}: {what[0]}{where_en}. Reason: {reason}"))
    return movement


def emergency_in_force(call, at=None) -> Movement | None:
    """The emergency order that stands for the movement authorization of this call at *at*, if any."""
    at = at or timezone.now()
    return (Movement.objects.filter(call=call, emergency=True, planned_at__lte=at, stands_until__gt=at)
            .exclude(status=Movement.Status.CANCELLED).order_by("-planned_at").first())


def unregularised(call) -> list[Movement]:
    return [m for m in Movement.objects.filter(call=call, emergency=True).order_by("planned_at") if m.to_regularise]


@transaction.atomic
def regularise_emergency(actor, movement: Movement, account: str) -> Movement:
    """The written account that closes an emergency order: what happened, what was done, how it ended. Written once,
    by the harbour master's office, read by every party of the call."""
    _office(actor, _("An emergency movement is regularised by the harbour master's office."))
    if not movement.emergency or movement.port_id != actor.port.pk:
        raise RuleViolation(_("This movement was not ordered in an emergency."))
    if movement.regularised_at is not None:
        raise RuleViolation(_("This emergency movement is already regularised."))
    if movement.status == Movement.Status.CANCELLED:
        raise RuleViolation(_("A cancelled order has nothing to regularise."))
    account = (account or "").strip()
    if len(account) < 30:
        raise RuleViolation(_("Write the account: what happened, what was done, how it ended (30 characters at least)."))
    now = timezone.now()
    movement.regularised_at, movement.regularised_label, movement.regularisation = now, actor.label[:200], account
    if movement.stands_until and movement.stands_until > now:
        movement.stands_until = now  # the account closes the emergency: the order stands for nothing after it
    if movement.status != Movement.Status.DONE:
        movement.status, movement.done_at = Movement.Status.DONE, movement.done_at or now
    movement.save()
    call = movement.call
    short = account if len(account) <= 300 else account[:297] + "…"
    journal.record(port=call.port, call=call, actor=actor, role=actor.pick_role(set(OFFICE)), action="movement.regularised", obj=movement,
                   object_kind="movement", summary_fr=f"Mouvement d'urgence du {movement.planned_at:%d/%m %H:%M} UTC régularisé. Compte rendu : {short}",
                   summary_en=f"Emergency movement of {movement.planned_at:%d/%m %H:%M} UTC regularised. Account: {short}")
    notify(call, ["AGE", "NAV", "TER", "SVC", "COM", "DIR"], key=f"emergency-regularised:{movement.pk}", url=call_url(call), exclude_user=actor.user,
           title_fr=f"{call.reference} : le mouvement d'urgence du {movement.planned_at:%d/%m %H:%M} UTC est régularisé par la capitainerie."[:300],
           title_en=f"{call.reference}: the emergency movement of {movement.planned_at:%d/%m %H:%M} UTC is regularised by the harbour master."[:300])
    return movement


def watch_emergencies(now=None) -> int:
    """The scheduler's step: an emergency order left without its account after a day is recalled, once, to the harbour
    master and to the port management."""
    now = now or timezone.now()
    limit = now - timedelta(hours=REGULARISE_WITHIN_HOURS)
    recalled = 0
    for m in Movement.objects.filter(emergency=True, regularised_at__isnull=True, planned_at__lt=limit).exclude(
            status=Movement.Status.CANCELLED).select_related("call", "call__vessel"):
        call = m.call
        created = notify(call, ["CAP", "DIR"], key=f"emergency-recall:{m.pk}", url=call_url(call), realtime=True,
                         title_fr=f"{call.reference} : le mouvement d'urgence du {m.planned_at:%d/%m %H:%M} UTC n'est pas régularisé. "
                                  "L'escale ne peut pas être clôturée avant."[:300],
                         title_en=f"{call.reference}: the emergency movement of {m.planned_at:%d/%m %H:%M} UTC is not regularised. "
                                  "The call cannot be closed before."[:300])
        recalled += 1 if created else 0
    return recalled


def movements_of(port, start, end) -> list[dict]:
    resources = {r.pk: r for r in MarineResource.objects.filter(port=port)}
    rows = []
    for m in Movement.objects.filter(port=port, planned_at__gte=start, planned_at__lt=end).select_related("call", "call__vessel", "call__agency"):
        assigned = [resources[i] for i in (m.resource_ids or []) if i in resources]
        rows.append({"movement": m, "resources": assigned, "clashes": resource_clashes(m, assigned) if m.status in ("PLANNED", "CONFIRMED") else []})
    return rows


def save_resource(actor, *, kind: str, name: str, detail: str = "", resource_id=None, is_active: bool = True, unavailable_from=None,
                  unavailable_until=None, unavailable_reason: str = "") -> MarineResource:
    if not actor.has(*MARINE) or actor.user is None:
        raise PermissionRefused(_("The list of pilots and tugs is kept by the marine services or the harbour master's office."))
    name = " ".join((name or "").split())
    if len(name) < 2:
        raise RuleViolation(_("Name the pilot, the tug or the gang."))
    if kind not in MarineResource.Kind.values:
        raise RuleViolation(_("Choose what it is: pilot, tug, mooring gang or launch."))
    if resource_id:
        resource = MarineResource.objects.filter(port=actor.port, pk=resource_id).first()
        if resource is None:
            raise RuleViolation(_("Unknown resource."))
    else:
        if MarineResource.objects.filter(port=actor.port, kind=kind, name__iexact=name).exists():
            raise RuleViolation(_("This name is already in the list."))
        resource = MarineResource(port=actor.port, organization=actor.org)
    resource.kind, resource.name, resource.detail, resource.is_active = kind, name[:120], detail.strip()[:200], is_active
    resource.unavailable_from, resource.unavailable_until = unavailable_from, unavailable_until
    resource.unavailable_reason = unavailable_reason.strip()[:200]
    resource.save()
    return resource


# ================================================================================================ watch log
def can_read_log(actor) -> bool:
    return rights.can_read_report(actor, "WATCH_LOG")


def situation(port, user) -> dict:
    """The figures a handover carries: what the next watch finds."""
    from apps.registry.services import board

    rows = board.rows(port, user)
    counts = {"alongside": 0, "roads": 0, "expected": 0, "departed": 0}
    for row in rows:
        counts[row["group"]] += 1
    now = timezone.now()
    counts["movements_12h"] = Movement.objects.filter(port=port, status__in=("PLANNED", "CONFIRMED"), planned_at__gte=now,
                                                      planned_at__lt=now + timedelta(hours=12)).count()
    counts["closures"] = BerthClosure.objects.filter(port=port, cancelled_at__isnull=True, starts_at__lte=now, ends_at__gt=now).count()
    counts["security_level"] = port.security_level
    return counts


def log(actor, *, category: str, text: str, call_reference: str = "") -> WatchLogEntry:
    _office(actor, _("The watch log is kept by the harbour master's office."))
    text = (text or "").strip()
    if len(text) < 3:
        raise RuleViolation(_("Write the entry."))
    if category not in WatchLogEntry.Category.values:
        category = WatchLogEntry.Category.EVENT
    call = None
    if call_reference.strip():
        call = PortCall.objects.filter(port=actor.port, reference__iexact=call_reference.strip()).first()
        if call is None:
            raise RuleViolation(_("Unknown call reference."))
    snapshot = situation(actor.port, actor.user) if category == WatchLogEntry.Category.HANDOVER else {}
    return WatchLogEntry.objects.create(port=actor.port, category=category, text=text, call=call, author_user=actor.user,
                                        author_label=actor.label[:200], author_role=actor.pick_role(set(OFFICE)), snapshot=snapshot)


# ================================================================================================ weather
WEATHER_KEYS = (("wind_kn", gettext_lazy("wind (kn)")), ("gust_kn", gettext_lazy("gusts (kn)")), ("swell_m", gettext_lazy("swell (m)")), ("current_kn", gettext_lazy("current (kn)")),
                ("visibility_nm", gettext_lazy("visibility (NM)")))


def exceeded(berth: Berth, obs: WeatherObservation) -> list[dict]:
    """What of an observation is beyond the limits the port set for a berth. Visibility is a floor, the rest ceilings;
    gusts are read against their own limit when the port set one, else against the wind limit."""
    limits = berth.weather_limits or {}
    out = []
    for key, label in WEATHER_KEYS:
        value = getattr(obs, key)
        limit = limits.get(key)
        if key == "gust_kn" and limit in (None, ""):
            limit = limits.get("wind_kn")
        if value is None or limit in (None, ""):
            continue
        beyond = float(value) < float(limit) if key == "visibility_nm" else float(value) > float(limit)
        if beyond:
            out.append({"key": key, "label": str(label), "value": float(value), "limit": float(limit)})
    return out


def _number(values, key, low, high):
    raw = values.get(key)
    if raw in (None, ""):
        return None
    try:
        number = float(parse_decimal(raw))
    except (ValueError, TypeError) as exc:
        raise RuleViolation(_("%(field)s: write a number.") % {"field": key}) from exc
    if not low <= number <= high:
        raise RuleViolation(_("%(field)s: out of range.") % {"field": key})
    return number


@transaction.atomic
def record_weather(port, *, values: dict, berth: Berth | None = None, source: str = "manual", label: str = "", observed_at=None,
                   note: str = "") -> tuple[WeatherObservation, list[Alert]]:
    """Keep an observation and tell the calls alongside when a limit of their berth is exceeded — at most one alert
    per call every three hours. The terminal's procedures say what to stop; the platform says what was read."""
    obs = WeatherObservation(
        port=port, berth=berth, observed_at=observed_at or timezone.now(), source=source[:40], entered_label=label[:200], note=note.strip()[:200],
        wind_kn=_number(values, "wind_kn", 0, 200), gust_kn=_number(values, "gust_kn", 0, 250), swell_m=_number(values, "swell_m", 0, 30),
        current_kn=_number(values, "current_kn", 0, 20), visibility_nm=_number(values, "visibility_nm", 0, 50))
    direction = _number(values, "wind_dir_deg", 0, 360)
    obs.wind_dir_deg = int(direction) if direction is not None else None
    if all(getattr(obs, key) is None for key, _label in WEATHER_KEYS):
        raise RuleViolation(_("Give at least one reading: wind, gusts, swell, current or visibility."))
    obs.save()
    alerts = []
    now = timezone.now()
    if obs.observed_at < now - timedelta(hours=2):
        return obs, alerts  # an old reading is kept, it warns nobody
    calls = PortCall.objects.filter(port=port, status__in=ALONGSIDE, berth__isnull=False).select_related("berth", "vessel")
    if berth is not None:
        calls = calls.filter(berth=berth)
    for call in calls:
        beyond = exceeded(call.berth, obs)
        if not beyond:
            continue
        if Alert.objects.filter(call=call, kind=AlertKind.WEATHER, emitted_at__gte=now - timedelta(hours=3)).exists():
            continue
        # the names of the readings in each language: a station posts through the API, whose language is nobody's
        names = dict(WEATHER_KEYS)
        text_fr = ", ".join(f"{in_language('fr', names[b['key']])} {b['value']:g} (limite {b['limit']:g})" for b in beyond)
        text_en = ", ".join(f"{in_language('en', names[b['key']])} {b['value']:g} (limit {b['limit']:g})" for b in beyond)
        alert = Alert.objects.create(
            call=call, kind=AlertKind.WEATHER, recipient_roles=["TER", "NAV", "CAP", "AGE"],
            message_fr=f"Météo au poste {call.berth.code} au-delà des limites : {text_fr} — appliquer les procédures du terminal ; la plateforme n'arrête rien"[:500],
            message_en=f"Weather at berth {call.berth.code} beyond the limits: {text_en} — apply the terminal's procedures; the platform stops nothing"[:500])
        alerts.append(alert)
        notify(call, ["TER", "CAP", "AGE"], key=f"weather:{alert.pk}", url=call_url(call), realtime=True,
               title_fr=f"{call.reference} : météo au-delà des limites du poste {call.berth.code} — {text_fr}"[:300],
               title_en=f"{call.reference}: weather beyond the limits of berth {call.berth.code} — {text_en}"[:300])
    return obs, alerts


def weather_board(port) -> list[dict]:
    """For each berth: the last reading that applies to it (its own, else the port's) against its limits."""
    since = timezone.now() - timedelta(hours=12)
    port_wide = WeatherObservation.objects.filter(port=port, berth__isnull=True, observed_at__gte=since).first()
    rows = []
    for berth in Berth.objects.filter(port=port, is_active=True).order_by("kind", "code"):
        own = WeatherObservation.objects.filter(port=port, berth=berth, observed_at__gte=since).first()
        obs = own if own is not None and (port_wide is None or own.observed_at >= port_wide.observed_at) else (port_wide or own)
        call = PortCall.objects.filter(port=port, berth=berth, status__in=ALONGSIDE).select_related("vessel").first()
        limits = berth.weather_limits or {}
        rows.append({"berth": berth, "obs": obs, "limits": limits, "beyond": exceeded(berth, obs) if obs else [], "call": call,
                     # the limits as they are read on the screen: named, in the order of the readings
                     "limits_shown": [(str(label), limits[key]) for key, label in WEATHER_KEYS if limits.get(key) not in (None, "")]})
    return rows


# ================================================================================================ what a call page shows
def call_context(call, actor) -> dict:
    """The planning facts shown on the page of a call: the time of arrival requested and the one computed from the
    AIS, the anchorage position and where the vessel is heard against it."""
    if actor.is_system:
        return {}
    request = current_arrival_request(call) if call.ata is None else None
    position = call.anchorage_positions.filter(released_at__isnull=True).first()
    return {
        "arrival_request": request, "ais_eta": ais_eta(call) if not actor.has("PRE") or len(actor.roles) > 1 else None,
        "anchorage": position, "anchorage_state": anchorage_state(position) if position is not None else None,
        "can_request_arrival": actor.has("CAP") and call.ata is None and not call.is_terminal_state,
        "can_acknowledge": request is not None and request.acknowledged_at is None and (actor.has("NAV") or rights.is_principal_agent(actor, call)),
        "can_anchor": actor.has("CAP") and not call.is_terminal_state,
        # emergency movements (EXG-M-08): the orders of this call, read by every party
        "emergencies": list(Movement.objects.filter(call=call, emergency=True).order_by("-planned_at")),
        "emergency_in_force": emergency_in_force(call),
        "can_order_emergency": actor.has("CAP") and call.status in ACTIVE_STATUSES and call.status != CallStatus.DRAFT,
        "can_regularise": actor.has(*OFFICE),
        "emergency_kinds": [(k.value, k.label) for k in EMERGENCY_KINDS],
    }
