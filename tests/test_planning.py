"""Planning of the port (v1.9): berth plan and closures, time of arrival, anchorage watch, movements with their pilots
and tugs, watch log, weather against the limits of the berths."""
from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.base import ContentFile
from django.utils import timezone
from rest_framework.authtoken.models import Token

from apps.ais import services as ais
from apps.core.guards import ImmutableRecordError
from apps.core.models import User
from apps.planning import services
from apps.planning.models import (
    AnchoragePosition,
    BerthClosure,
    MarineResource,
    Movement,
    WatchLogEntry,
    WeatherObservation,
)
from apps.registry.models import Alert, CallStatus, Notification, PortCall, RequestStatus, Vessel
from apps.registry.services import calls as call_svc
from apps.registry.services import documents as doc_svc
from apps.registry.services import requests as req_svc
from apps.registry.services import tasks as task_svc
from apps.registry.services.context import port_actor
from apps.registry.services.errors import PermissionRefused, RuleViolation
from apps.reporting import core as reports

from .conftest import act, make_call, master
from .test_web import login


def now(hours=0.0):
    return timezone.now() + timedelta(hours=hours)


def accepted(world, **extra):
    """A call declared, vetted and given the green light: ready for a berth."""
    call = make_call(world, **extra)
    age = act(world, call, "AGE")
    doc_svc.upload_document(call, age, "Q88", ContentFile(b"%PDF-1.4 q88", name="q88.pdf"))
    doc_svc.upload_document(call, master(world, call), "CERTIFICATES", ContentFile(b"%PDF-1.4 certs", name="certs.pdf"))
    task_svc.complete_task(call.tasks.get(template_code="M0", number="05"), age, note="screened")
    call_svc.declare_call(call, age)
    vet = req_svc.create_request(call, act(world, call, "TER"), "VESSEL_ACCEPTANCE", {
        "product": "Gasoil", "inspection": "SIRE", "last_cargoes": "ULSD", "vetting_result": "Accepted"})
    req_svc.decide_request(vet, act(world, call, "CAP"), RequestStatus.APPROVED, valid_until=now(24 * 30))
    req_svc.decide_request(call.requests.get(type__code="GREEN_LIGHT"), act(world, call, "CAP"), RequestStatus.APPROVED)
    call.refresh_from_db()
    return call


def give_berth(world, call, berth, start_hours=1.0):
    req = req_svc.create_request(call, act(world, call, "AGE"), "BERTH", {"window_from": now(start_hours).isoformat(), "arrival_draft": 10})
    req_svc.decide_request(req, act(world, call, "APO"), RequestStatus.APPROVED, berth=berth, valid_from=now(start_hours))
    call.refresh_from_db()
    return call


# ------------------------------------------------------------------------------------------------ berths
@pytest.mark.django_db(databases=["default", "secure"])
def test_assigning_a_berth_says_what_collides_and_lets_the_harbour_master_decide(world, client):
    berth = world.port.berths.get(code="KISSY-JETTY")
    berth.max_loa_m = Decimal("200.0")
    berth.save()
    first = give_berth(world, accepted(world, eta=now(2)), berth)
    assert first.berth == berth and not Alert.objects.filter(kind="BERTH").exists()  # nothing collides: no alert
    # a second, longer vessel is given the same berth over the same days, while the berth is closed for works
    big = Vessel.objects.create(port=world.port, imo="9999981", name="MT TOO LONG", flag="Malta", loa_m=Decimal("228.00"))
    world.vessel = big
    second = accepted(world, eta=now(6))
    services.close_berth(port_actor(world.users["CAP"]), berth_id=berth.pk, starts_at=now(20), ends_at=now(30), kind="WORKS", reason="Fender replacement")
    second = give_berth(world, second, berth, start_hours=8)
    assert second.berth == berth and second.status == CallStatus.PLANNED  # the assignment stands
    alert = Alert.objects.get(call=second, kind="BERTH")
    assert "exceeds the limits" in alert.message_en and first.reference in alert.message_en and "closed" in alert.message_en
    # told to the port authority that assigned the berth, the harbour master, the agency and the terminal — and it blocks nothing
    assert "length overall" in alert.message_en and alert.recipient_roles == ["CAP", "APO", "AGE", "TER"] and not alert.blocking
    # kept in the two languages, each one clean: the name of the limit is not left in the language of whoever decided
    assert "longueur hors tout" in alert.message_fr and "length overall" not in alert.message_fr and "longueur" not in alert.message_en
    for role in ("CAP", "APO"):
        assert Notification.objects.filter(user=world.users[role], dedupe_key=f"berth-alert:{alert.pk}").exists(), role
    # the plan shows the two vessels, the closure and what collides
    rows = services.berth_plan(world.port, now(-2), now(24 * 7), world.users["CAP"])
    row = next(r for r in rows if r["berth"].pk == berth.pk)
    assert [i["label"] for i in row["items"] if i["kind"] == "call"] == ["MT TEST SPIRIT", "MT TOO LONG"] and len(row["clashes"]) == 3
    assert next(i for i in row["items"] if i["label"] == "MT TOO LONG")["exceeds"]
    login(client, world, "TER")
    html = client.get("/port/planification/").content.decode()
    assert "What collides" in html and "MT TOO LONG" in html and "Fender replacement" in html and "Close a berth for a period" not in html
    client.logout()
    login(client, world, "CAP")
    assert "Close a berth for a period" in client.get("/port/planification/").content.decode()


@pytest.mark.django_db(databases=["default", "secure"])
def test_a_berth_is_closed_by_the_office_and_the_calls_concerned_are_told(world, client):
    berth = world.port.berths.get(code="KISSY-JETTY")
    call = give_berth(world, accepted(world, eta=now(2)), berth)
    with pytest.raises(PermissionRefused):
        services.close_berth(port_actor(world.users["TER"]), berth_id=berth.pk, starts_at=now(3), ends_at=now(9), kind="WORKS", reason="x y z")
    for bad in ({"starts_at": now(9), "ends_at": now(3), "reason": "Works"}, {"starts_at": now(3), "ends_at": now(9), "reason": ""}):
        with pytest.raises(RuleViolation):
            services.close_berth(port_actor(world.users["CAP"]), berth_id=berth.pk, kind="WORKS", **bad)
    login(client, world, "CAP")
    start, end = timezone.localtime(now(3)), timezone.localtime(now(9))
    response = client.post("/port/planification/", {"do": "close", "berth": berth.pk, "starts_at": start.strftime("%Y-%m-%dT%H:%M"),
                                                    "ends_at": end.strftime("%Y-%m-%dT%H:%M"), "kind": "DREDGING", "reason": "Dredging of the berth pocket"})
    assert response.status_code == 302
    closure = BerthClosure.objects.get()
    assert closure.kind == "DREDGING" and closure.created_label.startswith("User CAP")
    assert Notification.objects.filter(user=world.users["AGE"], dedupe_key=f"closure:{closure.pk}:{call.pk}").exists()
    assert services.assignment_warnings(call, berth)[0][1].startswith(f"berth {berth.code} is closed")
    client.post("/port/planification/", {"do": "reopen", "closure": closure.pk})
    closure.refresh_from_db()
    assert closure.cancelled_at is not None and services.assignment_warnings(call, berth) == []


# ------------------------------------------------------------------------------------------------ time of arrival
@pytest.mark.django_db(databases=["default", "secure"])
def test_the_time_of_arrival_is_declared_computed_from_the_ais_and_requested(world, client):
    port = world.port
    port.pilot_station_lat, port.pilot_station_lon = Decimal("8.500000"), Decimal("-13.300000")
    port.save()
    world.vessel.mmsi = "636099993"
    world.vessel.save()
    call = accepted(world, eta=now(1))
    assert services.ais_eta(call) is None  # not heard
    # heard 24 NM south of the pilot station, making 12 knots: two hours away, one hour after the ETA declared
    ais.ingest(port, [{"mmsi": "636099993", "lat": 8.5 - 24 / 60, "lon": -13.3, "speed_kn": 12.0, "observed_at": timezone.now().isoformat()}], source="test")
    computed = services.ais_eta(call)
    assert computed["distance_nm"] == 24.0 and abs((computed["eta"] - now(2)).total_seconds()) < 90 and computed["gap_hours"] == 1.0
    ais.ingest(port, [{"mmsi": "636099993", "lat": 8.4, "lon": -13.3, "speed_kn": 0.4, "observed_at": now(0.01).isoformat()}], source="test")
    assert services.ais_eta(call) is None  # not under way: nothing is computed
    # the berth is not free before: the harbour master asks her to arrive later
    cap, age = act(world, call, "CAP"), act(world, call, "AGE")
    with pytest.raises(PermissionRefused):
        services.request_arrival(age, call, now(9), "Berth occupied")
    with pytest.raises(RuleViolation):
        services.request_arrival(cap, call, now(-1), "Berth occupied")
    req = services.request_arrival(cap, call, now(9), "Berth occupied until 06:00")
    alert = Alert.objects.get(call=call, kind="ARRIVAL")
    assert "Requested time of arrival" in alert.message_en and "NAV" in alert.recipient_roles
    assert Notification.objects.filter(user=world.users["AGE"], dedupe_key=f"rta:{req.pk}").exists()
    call.refresh_from_db()
    assert call.eta < now(2)  # the agency's ETA is the agency's: it is not rewritten
    with pytest.raises(PermissionRefused):
        services.acknowledge_arrival(act(world, call, "TER"), req)
    login(client, world, "AGE")
    html = client.get(f"/escales/{call.pk}/").content.decode()
    assert "Arrival requested" in html and "Berth occupied until 06:00" in html and "The vessel received it" in html
    assert client.post(f"/escales/{call.pk}/planification/", {"do": "rta_ack", "request": req.pk}).status_code == 302
    req.refresh_from_db()
    assert req.acknowledged_label.startswith("User AGE") and Notification.objects.filter(user=world.users["CAP"], dedupe_key=f"rta:{req.pk}:ack").exists()
    newer = services.request_arrival(cap, call, now(11), "Pilot available at 08:00")
    req.refresh_from_db()
    assert req.cancelled_at is not None and services.current_arrival_request(call) == newer
    assert "Arrivals: the time declared" in client.get("/port/planification/").content.decode()
    # once she has arrived there is nothing left to request or to compute
    PortCall.objects.filter(pk=call.pk).update(ata=timezone.now())
    call.refresh_from_db()
    assert services.ais_eta(call) is None
    with pytest.raises(RuleViolation):
        services.request_arrival(cap, call, now(12), "Too late")


# ------------------------------------------------------------------------------------------------ anchorage
@pytest.mark.django_db(databases=["default", "secure"])
def test_a_vessel_heard_outside_her_anchorage_circle_raises_an_alert_at_most_once_an_hour(world):
    port = world.port
    world.vessel.mmsi = "636099993"
    world.vessel.save()
    call = accepted(world, eta=now(-3))  # arrived in the roads, waiting for her berth
    PortCall.objects.filter(pk=call.pk).update(status="APPROACHING", ata=now(-2))
    call.refresh_from_db()
    cap = act(world, call, "CAP")
    with pytest.raises(PermissionRefused):
        services.assign_anchorage(act(world, call, "AGE"), call, latitude="8.4", longitude="-13.2")
    with pytest.raises(RuleViolation):
        services.assign_anchorage(cap, call, latitude="95", longitude="-13.2")
    position = services.assign_anchorage(cap, call, latitude="8,4000", longitude="-13.2000", radius_m="300")
    assert float(position.latitude) == 8.4 and services.anchorage_state(position) == {"heard": False}
    ais.ingest(port, [{"mmsi": "636099993", "lat": 8.4010, "lon": -13.2, "speed_kn": 0.1, "observed_at": now(-0.1).isoformat()}], source="test")
    state = services.anchorage_state(position)
    assert state["heard"] and not state["outside"] and 100 < state["distance_m"] < 125 and services.watch_anchorages() == 0
    # half a mile away: outside the circle
    ais.ingest(port, [{"mmsi": "636099993", "lat": 8.4085, "lon": -13.2, "speed_kn": 0.6, "observed_at": timezone.now().isoformat()}], source="test")
    assert services.watch_anchorages() == 1
    alert = Alert.objects.get(call=call, kind="ANCHOR")
    assert "dragging anchor?" in alert.message_en and "to check" in alert.message_en and "CAP" in alert.recipient_roles
    assert services.watch_anchorages() == 0  # not again within the hour
    assert services.watch_anchorages(now(1.1)) == 0  # the last report is by then too old to say anything
    AnchoragePosition.objects.filter(pk=position.pk).update(last_alert_at=now(-2))
    assert services.watch_anchorages() == 1
    services.release_anchorage(cap, position)
    AnchoragePosition.objects.filter(pk=position.pk).update(last_alert_at=None)
    assert services.watch_anchorages() == 0


# ------------------------------------------------------------------------------------------------ movements
@pytest.mark.django_db(databases=["default", "secure"])
def test_movements_of_the_day_carry_their_pilots_and_tugs(world, client):
    berth = world.port.berths.get(code="KISSY-JETTY")
    call = give_berth(world, accepted(world, eta=now(2)), berth, start_hours=4)
    svc, cap = port_actor(world.users["SVC"]), port_actor(world.users["CAP"])
    with pytest.raises(PermissionRefused):
        services.save_resource(port_actor(world.users["AGE"]), kind="PILOT", name="Pilot Kamara")
    pilot = services.save_resource(svc, kind="PILOT", name="Pilot Kamara", detail="Unlimited licence")
    tug = services.save_resource(svc, kind="TUG", name="TUG LION", detail="60 t bollard pull")
    with pytest.raises(RuleViolation):
        services.save_resource(svc, kind="PILOT", name="pilot kamara")
    start = timezone.now().replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
    assert services.propose_movements(cap, start, start + timedelta(days=3)) == 3  # arrival, berthing, unberthing
    assert services.propose_movements(cap, start, start + timedelta(days=3)) == 0  # proposed once
    arrival, berthing = Movement.objects.get(call=call, kind="ARRIVAL"), Movement.objects.get(call=call, kind="BERTHING")
    assert berthing.place_to == berth.code and services.update_movement(svc, arrival, resource_ids=[pilot.pk]) == []
    # the same pilot two hours later is fine; within ninety minutes it is pointed out — and recorded all the same
    warnings = services.update_movement(svc, berthing, planned_at=arrival.planned_at + timedelta(minutes=45), resource_ids=[pilot.pk, tug.pk], confirm=True)
    assert len(warnings) == 1 and "Pilot Kamara is already on the arrival" in warnings[0]
    berthing.refresh_from_db()
    assert berthing.status == "CONFIRMED" and berthing.resource_ids == [pilot.pk, tug.pk]
    assert Notification.objects.filter(user=world.users["AGE"], dedupe_key__startswith=f"movement:{berthing.pk}:confirmed").exists()
    services.save_resource(svc, kind="TUG", name="TUG LION", resource_id=tug.pk, unavailable_from=now(-1), unavailable_until=now(48), unavailable_reason="dry dock")
    assert "out of service" in services.resource_clashes(berthing, [MarineResource.objects.get(pk=tug.pk)])[0]
    with pytest.raises(PermissionRefused):
        services.update_movement(port_actor(world.users["TER"]), berthing, resource_ids=[])
    with pytest.raises(RuleViolation):
        services.finish_movement(svc, arrival, cancel=True, reason="")
    services.finish_movement(svc, arrival)
    arrival.refresh_from_db()
    assert arrival.status == "DONE" and arrival.done_at is not None
    # the page, for everyone of the port; the report of the day
    login(client, world, "TER")
    day = timezone.localtime(berthing.planned_at).date().isoformat()
    html = client.get(f"/port/mouvements/?day={day}").content.decode()
    assert "Pilot Kamara" in html and "TUG LION" in html and "Plan a movement" not in html
    assert "is already on the arrival" not in html  # the arrival is done: the pilot is free again
    report = reports.build("RPT_MOVES", port_actor(world.users["TER"]), reports.parse_params(world.port, {"day": day}))
    table = next(s for s in report["sections"] if s["title"] == "Movements")
    assert report["title"] == "Movements of the day" and any("Pilot Kamara" in row[6] for row in table["rows"])
    assert client.get(f"/rapports/mouvements/?day={day}&format=pdf").content.startswith(b"%PDF")
    client.logout()
    login(client, world, "SVC")
    assert client.post(f"/port/mouvements/?day={day}", {"do": "confirm", "movement": berthing.pk, "resources": [pilot.pk], "planned_at": ""}).status_code == 302
    berthing.refresh_from_db()
    assert berthing.resource_ids == [pilot.pk]


# ------------------------------------------------------------------------------------------------ watch log
@pytest.mark.django_db
def test_the_watch_log_is_written_once_and_read_by_the_office(world, client):
    call = make_call(world)
    cap = port_actor(world.users["CAP"])
    with pytest.raises(PermissionRefused):
        services.log(port_actor(world.users["TER"]), category="EVENT", text="Not mine to write")
    with pytest.raises(RuleViolation):
        services.log(cap, category="EVENT", text="Hose test", call_reference="NOPE-1")
    entry = services.log(cap, category="INSTRUCTION", text="No berthing at KISSY before 06:00.", call_reference=call.reference)
    handover = services.log(cap, category="HANDOVER", text="Quiet night. One vessel expected at dawn.")
    assert entry.call == call and entry.snapshot == {} and handover.snapshot["security_level"] == 1 and "alongside" in handover.snapshot
    entry.text = "Changed"
    with pytest.raises(ImmutableRecordError):
        entry.save()
    login(client, world, "CAP")
    assert client.post("/port/main-courante/", {"category": "EVENT", "text": "Pilot boat back at 03:10."}).status_code == 302
    html = client.get("/port/main-courante/").content.decode()
    assert "Pilot boat back at 03:10." in html and "No berthing at KISSY before 06:00." in html and "At that moment" in html
    filtered = client.get("/port/main-courante/?category=HANDOVER").content.decode()
    assert "Quiet night" in filtered and "Pilot boat back" not in filtered
    assert "Quiet night" not in client.get("/port/main-courante/?q=pilot").content.decode()
    client.logout()
    login(client, world, "DIR")  # the direction reads, it does not write
    assert "Write in the log" not in client.get("/port/main-courante/").content.decode()
    assert client.post("/port/main-courante/", {"category": "EVENT", "text": "Not mine"}, follow=True).status_code == 200
    assert WatchLogEntry.objects.count() == 3
    client.logout()
    login(client, world, "AGE")
    assert client.get("/port/main-courante/").status_code == 404 and "Watch log" not in client.get("/").content.decode()


# ------------------------------------------------------------------------------------------------ weather
@pytest.mark.django_db(databases=["default", "secure"])
def test_weather_beyond_the_limits_of_a_berth_warns_the_calls_alongside(world, client):
    berth = world.port.berths.get(code="KISSY-JETTY")
    berth.weather_limits = {"wind_kn": 25, "swell_m": 1.5, "visibility_nm": 1}
    berth.save()
    call = give_berth(world, accepted(world, eta=now(-5)), berth)
    PortCall.objects.filter(pk=call.pk).update(status="IN_OPERATION", atb=now(-3), ata=now(-4))
    obs, alerts = services.record_weather(world.port, values={"wind_kn": "18", "gust_kn": "22"}, label="Harbour office")
    assert obs.berth is None and alerts == []
    obs, alerts = services.record_weather(world.port, values={"wind_kn": "24", "gust_kn": "32,5", "visibility_nm": "0.5"}, berth=berth)
    assert len(alerts) == 1 and [b["key"] for b in services.exceeded(berth, obs)] == ["gust_kn", "visibility_nm"]
    assert "the platform stops nothing" in alerts[0].message_en and "gusts (kn) 32.5 (limit 25)" in alerts[0].message_en
    assert "rafales (nd) 32.5 (limite 25)" in alerts[0].message_fr and "gusts" not in alerts[0].message_fr  # each language clean
    # a port that sets a limit of its own for the gusts is read against it, not against the wind limit
    berth.weather_limits = {**berth.weather_limits, "gust_kn": 40}
    berth.save(update_fields=["weather_limits"])
    assert [b["key"] for b in services.exceeded(berth, obs)] == ["visibility_nm"]
    assert next(r for r in services.weather_board(world.port) if r["berth"].pk == berth.pk)["limits_shown"][0][0].startswith("wind")
    berth.weather_limits = {k: v for k, v in berth.weather_limits.items() if k != "gust_kn"}
    berth.save(update_fields=["weather_limits"])
    assert set(alerts[0].recipient_roles) == {"TER", "NAV", "CAP", "AGE"}
    assert Notification.objects.filter(user=world.users["TER"], dedupe_key=f"weather:{alerts[0].pk}").exists()
    assert services.record_weather(world.port, values={"wind_kn": "35"}, berth=berth)[1] == []  # told already, within three hours
    with pytest.raises(RuleViolation):
        services.record_weather(world.port, values={"note": "nothing read"})
    with pytest.raises(RuleViolation):
        services.record_weather(world.port, values={"wind_kn": "900"})
    board = {r["berth"].code: r for r in services.weather_board(world.port)}
    assert board["KISSY-JETTY"]["beyond"][0]["value"] == 35.0 and board["KISSY-JETTY"]["call"].pk == call.pk
    # a station posts through the API; a party of the port reads but does not post; the page
    feed = User.objects.create_user(email="meteo@integration.test", password="pw-test-123456", full_name="Jetty anemometer",
                                    organization=world.orgs.authority, roles=[], is_integration=True, integration_scopes=["weather"])
    token = Token.objects.create(user=feed).key
    response = client.post("/api/v1/weather/", data=json.dumps({"observations": [{"berth": "KISSY-JETTY", "wind_kn": 12, "swell_m": 0.4}]}),
                           content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {token}")
    assert response.status_code == 200 and response.json() == {"stored": 1, "alerts": 0}
    assert WeatherObservation.objects.filter(source=f"api:{feed.pk}").count() == 1
    reader = Token.objects.create(user=world.users["TER"]).key
    assert client.post("/api/v1/weather/", data=json.dumps({"observations": [{"wind_kn": 1}]}), content_type="application/json",
                       HTTP_AUTHORIZATION=f"Bearer {reader}").status_code == 403
    listed = client.get("/api/v1/weather/", HTTP_AUTHORIZATION=f"Bearer {reader}").json()
    assert next(b for b in listed["berths"] if b["berth"] == "KISSY-JETTY")["reading"]["wind_kn"] == 12.0
    login(client, world, "TER")
    html = client.get("/port/meteo/").content.decode()
    assert "Weather at the berths" in html and "Enter a reading" in html and "within the limits" in html
    assert client.post("/port/meteo/", {"berth": berth.pk, "wind_kn": "14"}).status_code == 302
    client.logout()
    login(client, world, "AGE")
    assert "Enter a reading" not in client.get("/port/meteo/").content.decode()


# ================================================================================================ emergency movement
def lightered_offshore_then_quay(world):
    """A call that has lightered at the STS area and has its second stage planned at the quay. The movement
    authorization of the arrival has lapsed: nothing authorises the shift."""
    from apps.registry.services import milestones as ms_svc
    from apps.registry.services import stages

    from .conftest import force_done
    from .test_stages import decide

    def minutes(n):
        return timezone.now() + timedelta(minutes=n)

    parties = [(world.orgs.waste, "PRE"), (world.orgs.surveyor, "INS"), (world.orgs.owner, "COM"), (world.orgs.terminal, "TER")]
    partner = make_call(world, kind="STS_AREA", operations=("M3",), parties=parties)
    call = make_call(world, kind="STS_AREA", operations=("M3",), parties=parties, linked_call=partner, link_kind="STS")
    age = act(world, call, "AGE")
    stages.add_stage(call, age, berth_kind="JETTY", operations=["M1"], planned_from=minutes(60 * 30), reason="remainder at the quay")
    force_done(call, ["M0:02", "M0:03", "M0:05"])
    call_svc.declare_call(call, age)
    decide(world, call, "VESSEL_ACCEPTANCE", "TER", "CAP", {"product": "Crude", "inspection": "SIRE", "last_cargoes": "x", "vetting_result": "ok"},
           valid_until=minutes(60 * 24 * 30))
    req_svc.decide_request(call.requests.get(type__code="GREEN_LIGHT"), act(world, call, "CAP"), RequestStatus.APPROVED)
    decide(world, call, "BERTH", "AGE", "APO", {"window_from": minutes(60).isoformat(), "arrival_draft": 12.0},
           berth=world.port.berths.filter(kind="STS_AREA").first())
    decide(world, call, "BERTH", "AGE", "APO", {"window_from": minutes(60 * 30).isoformat(), "arrival_draft": 11.0},
           berth=world.port.berths.filter(kind="JETTY").first())
    decide(world, call, "FREE_PRATIQUE", "AGE", "ADM", {"crew": 22}, valid_from=minutes(-200), valid_until=minutes(60 * 48))
    decide(world, call, "CUSTOMS_IMMIGRATION", "AGE", "ADM", {"crew_list": True}, valid_from=minutes(-200), valid_until=minutes(60 * 48))
    decide(world, call, "MOVEMENT", "AGE", "CAP", {"movement": "ARRIVAL", "requested_time": minutes(0).isoformat()},
           valid_from=minutes(-180), valid_until=minutes(-60))  # covers the arrival only
    ms_svc.record_milestone(call, master(world, call), "ARRIVAL", minutes(-150))
    force_done(call, ["M3:3.03"])
    ms_svc.record_milestone(call, act(world, call, "PRE"), "STS_ALONGSIDE", minutes(-120))
    call.refresh_from_db()
    return call


@pytest.mark.django_db(databases=["default", "secure"])
def test_an_emergency_order_stands_for_the_movement_authorization_and_is_regularised(world, client):
    from apps.registry.models import JournalEntry, Transition
    from apps.registry.services import holdpoints
    from apps.registry.services import milestones as ms_svc
    from apps.registry.services.errors import HoldPointRefused, StrongAuthRequired

    def minutes(n):
        return timezone.now() + timedelta(minutes=n)

    call = lightered_offshore_then_quay(world)
    svc, cap = act(world, call, "SVC"), act(world, call, "CAP")
    with pytest.raises(HoldPointRefused):
        ms_svc.record_milestone(call, svc, "SHIFT_START", minutes(-30))  # no movement authorization in force

    # ---- who orders, and what
    order = dict(kind="SHIFTING", reason="Squall line forecast on the STS area within the hour", place_to="Jetty 1")
    for role in ("AGE", "TER", "SVC", "APO"):
        with pytest.raises(PermissionRefused):
            services.order_emergency(act(world, call, role), call, **order)
    with pytest.raises(StrongAuthRequired):
        services.order_emergency(act(world, call, "CAP", strong=False), call, **order)
    with pytest.raises(RuleViolation):
        services.order_emergency(cap, call, **{**order, "kind": "DEPARTURE"})   # a departure keeps its clearance
    with pytest.raises(RuleViolation):
        services.order_emergency(cap, call, **{**order, "reason": "urgent"})    # the reason is read by every party
    with pytest.raises(RuleViolation):
        services.order_emergency(cap, call, **order, ordered_at=minutes(30))    # not given in advance
    with pytest.raises(RuleViolation):
        services.order_emergency(cap, call, **order, ordered_at=minutes(-60 * 30))  # older than a day: the regular way
    assert not Movement.objects.filter(call=call, emergency=True).exists()

    # ---- the order, entered a few minutes after it was given by radio
    notes_before = Notification.objects.filter(call=call).count()
    movement = services.order_emergency(cap, call, **order, ordered_at=minutes(-35))
    assert movement.emergency and movement.status == Movement.Status.CONFIRMED and movement.to_regularise
    assert movement.place_from == (call.berth.code if call.berth_id else "")  # the place she leaves is the one she holds: not typed
    assert movement.stands_until - movement.planned_at == timedelta(hours=services.EMERGENCY_HOURS)
    entry = JournalEntry.objects.filter(call=call, action="movement.emergency").get()
    assert "Squall line" in entry.summary_en and "to be regularised" in entry.summary_en and "order given at" in entry.summary_en
    alert = Alert.objects.filter(call=call, kind="EMERGENCY").get()
    assert alert.blocking and {"AGE", "NAV", "TER", "SVC"} <= set(alert.recipient_roles)
    told = Notification.objects.filter(call=call, dedupe_key=f"emergency:{movement.pk}")
    assert told.count() >= 4 and all(n.blocking for n in told) and Notification.objects.filter(call=call).count() > notes_before
    assert not told.filter(user=world.users["CAP"]).exists()  # the person who ordered is not told by the platform
    assert {n.user.email for n in told} >= {world.users[r].email for r in ("AGE", "TER", "SVC")}
    log_entry = WatchLogEntry.objects.filter(call=call).get()
    assert log_entry.category == WatchLogEntry.Category.INSTRUCTION and "Squall line" in log_entry.text
    with pytest.raises(RuleViolation):
        services.order_emergency(cap, call, **order)  # one order in force at a time

    # ---- the facts of the movement are recorded under the order, and the journal says so
    shift = ms_svc.record_milestone(call, svc, "SHIFT_START", minutes(-30))
    call.refresh_from_db()
    assert shift.pk and call.status == CallStatus.SHIFTING
    passage = JournalEntry.objects.filter(call=call, action="holdpoint.emergency").first()
    assert passage is not None and "emergency order" in passage.summary_en and "M0:25" in passage.summary_en
    assert "ordre d'urgence" in passage.summary_fr
    ms_svc.record_milestone(call, svc, "PILOT_ON_BOARD_ARR", minutes(-25))
    ms_svc.record_milestone(call, svc, "FIRST_LINE", minutes(-20))
    all_fast = ms_svc.record_milestone(call, svc, "ALL_FAST", minutes(-15))   # the berthing hold point, under the same order
    # one trace per fact that passed a hold point under the order: the shift and the pilot's boarding, the first line
    # and the berthing
    traces = [e.payload["transition"] for e in JournalEntry.objects.filter(call=call, action="holdpoint.emergency").order_by("seq")]
    assert all_fast.pk and traces == ["PILOT_BOARDING", "PILOT_BOARDING", "BERTHING", "BERTHING"]

    # ---- what the order does not stand for
    _tasks, entries, reasons = holdpoints.evaluate(call, Transition.DEPARTURE)
    assert entries, "a departure from the port keeps its clearance under an emergency order"
    assert services.emergency_in_force(call, minutes(60 * 13)) is None  # twelve hours, no more
    assert services.emergency_in_force(call, minutes(-40)) is None       # nor before it was given
    _tasks, entries, reasons = holdpoints.evaluate(call, Transition.BERTHING, at=minutes(60 * 13))
    assert entries or reasons, "once the order has lapsed the movement authorization is asked again"

    # ---- the call is not closed before the account is written
    _tasks, _entries, reasons = holdpoints.evaluate(call, Transition.CLOSE)
    assert any("Emergency movement not regularised" in en for _fr, en in reasons)
    assert services.watch_emergencies(minutes(60 * 23)) == 0
    recalled = services.watch_emergencies(minutes(60 * 25))
    assert recalled >= 1 and services.watch_emergencies(minutes(60 * 26)) == 0  # recalled once
    assert Notification.objects.filter(dedupe_key=f"emergency-recall:{movement.pk}", user=world.users["CAP"]).exists()
    with pytest.raises(PermissionRefused):
        services.regularise_emergency(act(world, call, "AGE"), movement, "x" * 40)
    with pytest.raises(RuleViolation):
        services.regularise_emergency(cap, movement, "too short")
    account = "Squall passed at 14:10. Vessel shifted to Jetty 1 with two tugs, all fast 13:45, no damage, transfer to resume."
    services.regularise_emergency(cap, movement, account)
    movement.refresh_from_db()
    assert not movement.to_regularise and movement.regularisation == account and movement.status == Movement.Status.DONE
    assert JournalEntry.objects.filter(call=call, action="movement.regularised").count() == 1
    _tasks, _entries, reasons = holdpoints.evaluate(call, Transition.CLOSE)
    assert not any("Emergency movement" in en for _fr, en in reasons)
    with pytest.raises(RuleViolation):
        services.regularise_emergency(cap, movement, account)  # written once

    # ---- on the page of the call: every party reads the order and its account
    login(client, world, "TER")
    page = client.get(f"/escales/{call.pk}/").content.decode()
    assert "Emergency movement" in page and "Squall line forecast" in page and "Regularised on" in page and "no damage" in page
    assert "Order an emergency movement" not in page
    login(client, world, "CAP")
    assert "Order an emergency movement" in client.get(f"/escales/{call.pk}/").content.decode()
    report = reports.build("RPT_MOVES", port_actor(world.users["CAP"]), reports.parse_params(world.port, {"day": timezone.localdate().isoformat()}))
    assert "EMERGENCY: Squall line forecast" in json.dumps(report)


@pytest.mark.django_db(databases=["default", "secure"])
def test_an_emergency_movement_is_ordered_and_regularised_from_the_page_of_the_call(world, client):
    call = lightered_offshore_then_quay(world)
    url = f"/escales/{call.pk}/planification/"
    login(client, world, "AGE")
    answer = client.post(url, {"do": "emergency", "kind": "UNBERTHING", "reason": "Fire reported on the fender barge alongside"}, follow=True)
    assert not Movement.objects.filter(call=call, emergency=True).exists()
    assert "ordered by the harbour master" in answer.content.decode()
    login(client, world, "CAP")
    answer = client.post(url, {"do": "emergency", "kind": "UNBERTHING", "reason": "Fire reported on the fender barge alongside",
                               "place_to": "Anchorage A"}, follow=True)
    movement = Movement.objects.get(call=call, emergency=True)
    page = answer.content.decode()
    assert movement.place_to == "Anchorage A" and "Emergency movement ordered" in page and "To be regularised" in page
    assert "Order an emergency movement" not in page  # one order in force at a time
    answer = client.post(url, {"do": "emergency_regularise", "movement": movement.pk, "account": "short"}, follow=True)
    movement.refresh_from_db()
    assert movement.regularised_at is None and "30 characters" in answer.content.decode()
    client.post(url, {"do": "emergency_regularise", "movement": movement.pk,
                      "account": "Fire out at 03:40, barge towed clear, vessel back alongside at 05:10, no injury."}, follow=True)
    movement.refresh_from_db()
    assert movement.regularised_at is not None and movement.regularised_label
    # the movements of the day carry the mention
    board = client.get(f"/port/mouvements/?day={timezone.localdate().isoformat()}").content.decode()
    assert "Emergency" in board and "Fire reported" in board


@pytest.mark.django_db(databases=["default", "secure"])
def test_the_plan_names_a_berth_asked_for_while_it_is_held(world, client):
    """A request commits nothing, and it is the planner's question: the plan says it in words — who asks, from when to
    when, who holds the berth and until when — instead of leaving two bars on each other."""
    berth = world.port.berths.get(code="KISSY-JETTY")
    holder = give_berth(world, accepted(world, eta=now(2)), berth)
    world.vessel = Vessel.objects.create(port=world.port, imo="9999981", name="MT NEXT IN LINE", flag="Malta", loa_m=Decimal("180.00"))
    asking = accepted(world, eta=now(10), requested_berth=berth)  # her agency named the berth at the announcement
    assert asking.berth_id is None and asking.requested_berth_id == berth.pk
    rows = services.berth_plan(world.port, now(-2), now(24 * 7), world.users["CAP"])
    row = next(r for r in rows if r["berth"].pk == berth.pk)
    assert row["clashes"] == [] and len(row["asks"]) == 1  # nothing firm collides; one request meets a held berth
    ask = row["asks"][0]
    assert ask["a"]["label"] == "MT NEXT IN LINE" and not ask["a"]["assigned"] and ask["b"]["label"] == holder.vessel.name
    login(client, world, "CAP")
    html = client.get("/port/planification/").content.decode()
    assert "Berths asked for while they are held" in html and "MT NEXT IN LINE asks for it from" in html
    assert f"{holder.vessel.name} holds it until" in html and "What collides" not in html
    # a closure met by a request is named the same way
    services.close_berth(port_actor(world.users["CAP"]), berth_id=berth.pk, starts_at=now(60), ends_at=now(70), kind="WORKS", reason="Fender replacement")
    PortCall.objects.filter(pk=asking.pk).update(etb=now(58), etd=now(66))
    row = next(r for r in services.berth_plan(world.port, now(-2), now(24 * 7), world.users["CAP"]) if r["berth"].pk == berth.pk)
    assert any(a["b"]["kind"] == "closure" for a in row["asks"])
    assert "the berth is closed until" in client.get("/port/planification/").content.decode()


@pytest.mark.django_db
def test_a_pilot_or_a_tug_is_named_once(world):
    """“Pilot S. Adjovi”, “Tug Mono” — and not “Pilot Pilot S. Adjovi” when the port wrote the kind into the name."""
    kinds = {"plain": MarineResource(port=world.port, kind="PILOT", name="S. Adjovi"), "said": MarineResource(port=world.port, kind="PILOT", name="Pilot S. Adjovi"),
             "tug": MarineResource(port=world.port, kind="TUG", name="Mono"), "gang": MarineResource(port=world.port, kind="MOORING", name="Mooring gang 1")}
    assert str(kinds["plain"]) == "Pilot S. Adjovi" and str(kinds["said"]) == "Pilot S. Adjovi"
    assert str(kinds["tug"]) == "Tug Mono" and str(kinds["gang"]) == "Mooring gang 1"
