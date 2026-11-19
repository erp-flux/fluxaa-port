"""Version 1.7 — the vessel's particulars and the draughts of the three phases (FLX-CDC-002 v1.7, EXG-R-12)."""
from __future__ import annotations

from decimal import Decimal

import pytest
from rest_framework.authtoken.models import Token

from apps.core.models import Berth
from apps.registry.models import CallDraught, JournalEntry, Notification, Vessel
from apps.registry.services import draughts as dr
from apps.registry.services import vessels as vessel_svc
from apps.registry.services.errors import PermissionRefused, RuleViolation
from apps.registry.services.rights import can_see_full_call

from .conftest import act, make_call
from .test_announcement import announcement
from .test_web import login


def fill(vessel, **values):
    for k, v in values.items():
        setattr(vessel, k, v)
    vessel.save()
    return vessel


@pytest.fixture
def ship(world):
    return fill(world.vessel, loa_m=Decimal("183"), lbp_m=Decimal("174"), beam_m=Decimal("32.2"), depth_m=Decimal("17.5"),
                draft_m=Decimal("11.5"), displacement_t=52000, light_displacement_t=8500, dwt=45000, tpc=Decimal("51"), gt=29000, nt=13000)


# ============================================================================ particulars
@pytest.mark.django_db
def test_impossible_particulars_are_refused_and_unusual_ones_remarked(world, ship):
    actor = act(world, make_call(world), "AGE")
    for bad, why in [({"beam_m": "190"}, "beam"), ({"nt": "40000"}, "net tonnage"), ({"lbp_m": "200"}, "perpendiculars"),
                     ({"light_displacement_t": "60000"}, "light displacement"), ({"draft_m": "18"}, "moulded depth"),
                     ({"built_year": "2090"}, "Year built")]:
        with pytest.raises(RuleViolation):
            vessel_svc.update(actor, ship, bad)
    ship.refresh_from_db()
    assert ship.beam_m == Decimal("32.20") and ship.gt == 29000
    remarks = vessel_svc.update(actor, ship, {"beam_m": "15"})  # ratio 12: unusual, not impossible
    assert any("ratio" in r for r in remarks)
    # French typing is understood
    vessel_svc.update(actor, ship, {"beam_m": "32,2", "draft_m": "11,5"})
    ship.refresh_from_db()
    assert ship.beam_m == Decimal("32.20")
    assert JournalEntry.objects.filter(port=world.port, action="vessel.updated").count() == 2


@pytest.mark.django_db
def test_only_the_agency_of_the_calls_and_the_harbour_master_change_a_vessel(world, ship):
    call = make_call(world)
    from .test_announcement import second_agency

    _org, other = second_agency(world)
    from apps.registry.services.context import port_actor

    with pytest.raises(PermissionRefused):
        vessel_svc.update(port_actor(other), ship, {"gt": "30000"})
    with pytest.raises(PermissionRefused):
        vessel_svc.update(port_actor(world.users["TER"]), ship, {"gt": "30000"})
    vessel_svc.update(port_actor(world.users["CAP"]), ship, {"gt": "30000"})
    vessel_svc.update(port_actor(world.users["AGE"]), ship, {"gt": "31000"})
    ship.refresh_from_db()
    assert ship.gt == 31000 and call.vessel_id == ship.pk


@pytest.mark.django_db
def test_a_new_vessel_is_announced_with_its_particulars_and_its_draughts(world, client):
    login(client, world, "AGE")
    response = announcement(world, client, vessel="", new_imo="9074729", new_name="mt galaxy", new_flag="Panama", new_kind="TANKER_PRODUCT",
                            new_dwt="50000", new_loa_m="183,2", new_beam_m="32,2", new_draft_m="12,1", new_displacement_t="62000", new_gt="30000",
                            drg_ARRIVAL_fwd="7,4", drg_ARRIVAL_aft="8,2", drg_DEPARTURE_fwd="11,4", drg_DEPARTURE_aft="11,9")
    assert response.status_code == 302, response.content[:600]
    vessel = Vessel.objects.get(port=world.port, imo="9074729")
    assert vessel.loa_m == Decimal("183.20") and vessel.displacement_t == 62000 and vessel.name == "MT GALAXY"
    call = world.port.calls.get(vessel=vessel)
    assert {d.condition: (d.fwd_m, d.aft_m) for d in call.draughts.all()} == {"ARRIVAL": (Decimal("7.40"), Decimal("8.20")),
                                                                              "DEPARTURE": (Decimal("11.40"), Decimal("11.90"))}
    # an impossible beam refuses the whole announcement, and nothing is left registered
    refused = announcement(world, client, vessel="", new_imo="9074731", new_name="mt other", new_loa_m="100", new_beam_m="150")
    assert refused.status_code == 200 and not Vessel.objects.filter(imo="9074731").exists()
    # half a draught is refused
    half = announcement(world, client, drg_ARRIVAL_fwd="7,4")
    assert half.status_code == 200 and world.port.calls.count() == 1


# ============================================================================ draughts
@pytest.mark.django_db
def test_mean_trim_and_the_mean_of_means(world, ship):
    call = make_call(world)
    actor = act(world, call, "AGE")
    d = dr.declare(call, actor, condition="ARRIVAL", fwd="7,0", aft="8,0")
    assert d.mean_m == Decimal("7.50") and d.trim_m == Decimal("1.00")
    d2 = dr.declare(call, actor, condition="ARRIVAL", fwd="7,0", aft="8,0", mid="7,6")
    assert d2.mean_m == Decimal("7.58")  # (7 + 8 + 6 × 7.6) / 8
    assert dr.current(call)["ARRIVAL"].pk == d2.pk and call.draughts.count() == 2  # the earlier one stays


@pytest.mark.django_db
def test_a_draught_over_the_berth_limit_is_flagged_and_the_harbour_master_told(world, ship):
    call = make_call(world)
    berth = Berth.objects.filter(port=world.port, kind="JETTY").first()
    berth.max_draft_m, berth.depth_m, berth.min_ukc_m = Decimal("11.0"), Decimal("12.0"), Decimal("1.0")
    berth.save()
    call.requested_berth = berth
    call.status = "DECLARED"  # a draft call is known to its agency alone: nobody else is told about it
    call.save()
    dr.declare(call, act(world, call, "AGE"), condition="OPERATION", fwd="11,2", aft="11,4")
    stops = [f for f in dr.assess(call) if f["level"] == "stop"]
    assert len(stops) == 2  # the limit of the berth and the under-keel clearance (12.0 − 11.4 = 0.6 < 1.0)
    assert Notification.objects.filter(user=world.users["CAP"], dedupe_key__startswith="draught:").exists()
    # within the limits: nothing flagged, the clearance reads consistent
    dr.declare(call, act(world, call, "AGE"), condition="OPERATION", fwd="10,6", aft="10,8")
    assert not [f for f in dr.assess(call) if f["level"] == "stop"]


@pytest.mark.django_db
def test_the_river_berth_allowance_and_the_load_line(world, ship):
    call = make_call(world)
    actor = act(world, call, "AGE")
    # fresh-water allowance Δ / (4 × TPC) = 52000 / 204 ≈ 255 mm; in water of 1.000 the whole of it
    assert dr.freshwater_allowance_mm(ship, Decimal("1.000")) == Decimal("255")
    assert dr.freshwater_allowance_mm(ship, Decimal("1.0125")) == Decimal("127") or dr.freshwater_allowance_mm(ship, Decimal("1.0125")) == Decimal("128")
    assert dr.freshwater_allowance_mm(ship, Decimal("1.025")) == 0
    dr.declare(call, actor, condition="DEPARTURE", fwd="11,6", aft="11,9")  # mean 11.75 > 11.5 in sea water
    assert any(f["level"] == "warn" for f in dr.assess(call))
    dr.declare(call, actor, condition="DEPARTURE", fwd="11,6", aft="11,9", density="1,000")  # in fresh water: allowed to 11.755
    assert not any(f["level"] == "warn" for f in dr.assess(call))


@pytest.mark.django_db
def test_the_cargo_is_read_against_the_change_of_draught_but_never_given_to_a_provider(world, ship):
    call = make_call(world)  # 30 000 t of gasoil declared
    actor = act(world, call, "AGE")
    dr.declare(call, actor, condition="ARRIVAL", fwd="6,0", aft="7,0", displacement=22000)
    dr.declare(call, actor, condition="DEPARTURE", fwd="10,9", aft="11,1", displacement=52000)
    assert any(f["level"] == "ok" and "30" in f["en"] for f in dr.assess(call, can_full=True))
    dr.declare(call, actor, condition="DEPARTURE", fwd="8,0", aft="8,2", displacement=30000)  # only 8 000 t more
    gap = [f for f in dr.assess(call, can_full=True) if f["level"] == "info"]
    assert gap and "draft survey" in gap[0]["en"]
    assert not any("declared" in f["en"] and "t" in f["en"] and "change of draught" in f["en"] for f in dr.assess(call, can_full=False))
    # the displacement itself is not given to a provider: not shown, not in the API
    provider = act(world, call, "PRE")
    assert not can_see_full_call(provider)
    token = Token.objects.get_or_create(user=world.users["PRE"])[0].key
    from rest_framework.test import APIClient

    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    body = api.get(f"/api/v1/calls/{call.reference}/draughts/")
    # a provider with no party on the call does not even see it: the draughts are not given by the back door
    assert body.status_code == 404
    # nor the cargo cross-check to a reader who sees the file but not the quantity: the assessment omits it
    assert not any("change of draught" in f["en"] for f in dr.summary_for(call, provider)["findings"])


@pytest.mark.django_db
def test_each_role_states_a_draught_from_its_own_source_only(world, ship):
    call = make_call(world)
    with pytest.raises(PermissionRefused):
        dr.declare(call, act(world, call, "AGE"), condition="ARRIVAL", fwd="7", aft="8", source="SURVEY")
    s = dr.declare(call, act(world, call, "INS"), condition="DEPARTURE", fwd="11", aft="11,2")
    assert s.source == "SURVEY" and s.recorded_role == "INS"
    with pytest.raises(PermissionRefused):
        dr.declare(call, act(world, call, "COM"), condition="ARRIVAL", fwd="7", aft="8")
    with pytest.raises(RuleViolation):
        dr.declare(call, act(world, call, "AGE"), condition="ARRIVAL", fwd="0,1", aft="8")
    with pytest.raises(RuleViolation):
        dr.declare(call, act(world, call, "AGE"), condition="LATER", fwd="7", aft="8")
    assert CallDraught.objects.filter(call=call).count() == 1


@pytest.mark.django_db
def test_draughts_are_append_only_and_reach_the_api(world, ship):
    from apps.core.guards import ImmutableRecordError

    call = make_call(world)
    d = dr.declare(call, act(world, call, "AGE"), condition="ARRIVAL", fwd="7", aft="8")
    d.note = "edited"
    with pytest.raises(ImmutableRecordError):
        d.save()
    from rest_framework.test import APIClient

    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {Token.objects.get_or_create(user=world.users['AGE'])[0].key}")
    posted = api.post(f"/api/v1/calls/{call.reference}/draughts/", {"condition": "DEPARTURE", "fwd_m": "10.5", "aft_m": "10.9", "displacement_t": 50000}, format="json")
    assert posted.status_code == 201 and posted.json()["current"][-1]["mean_m"] == "10.70"
    detail = api.get(f"/api/v1/calls/{call.reference}/").json()
    assert len(detail["draughts"]["current"]) == 2
    v = api.patch(f"/api/v1/vessels/{ship.pk}/", {"gt": 30500, "beam_m": "400"}, format="json")
    assert v.status_code == 409
    v = api.patch(f"/api/v1/vessels/{ship.pk}/", {"gt": 30500}, format="json")
    assert v.status_code == 200 and v.json()["gt"] == 30500


@pytest.mark.django_db
def test_the_overview_and_the_vessel_page_show_them(world, client, ship):
    call = make_call(world)
    dr.declare(call, act(world, call, "AGE"), condition="ARRIVAL", fwd="7", aft="8")
    login(client, world, "AGE")
    html = client.get(f"/escales/{call.pk}/?tab=apercu").content.decode()
    assert "tirants-d-eau" in html and "Arrival" in html or "On arrival" in html
    assert client.post(f"/escales/{call.pk}/action/draught_declare/", {"condition": "OPERATION", "fwd": "10", "aft": "10,4", "back": "?tab=apercu"}).status_code == 302
    assert call.draughts.count() == 2
    page = client.get(f"/navires/{ship.pk}/")
    assert page.status_code == 200 and "Record the particulars" in page.content.decode()
    assert client.post(f"/navires/{ship.pk}/", {"gt": "31000", "loa_m": "183"}).status_code == 302
    listing = client.get("/navires/?q=SPIRIT")
    assert listing.status_code == 200 and "MT TEST SPIRIT" in listing.content.decode()
