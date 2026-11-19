"""What a terminal adds to the calls at its berths (v1.9): its own checks in the ship/shore checklist, the parcels of
cargo, the readings of its gauging system — and the mate's receipt before the bill of lading."""
from __future__ import annotations

import json
import uuid
from decimal import Decimal

import pytest
from django.core.files.base import ContentFile
from rest_framework.authtoken.models import Token

from apps.core.models import Organization, User
from apps.registry.models import CallParty, PortCall, TankReading, Transition
from apps.registry.services import checklist as checklist_svc
from apps.registry.services import documents as doc_svc
from apps.registry.services import holdpoints
from apps.registry.services.context import port_actor
from apps.registry.services.errors import PermissionRefused, RuleViolation
from apps.reporting import core as reports
from apps.terminal import services
from apps.terminal.models import CargoParcel

from .conftest import act, make_call, master
from .test_web import login


# ------------------------------------------------------------------------------------------------ the terminal's own checks
@pytest.mark.django_db
def test_the_checks_of_a_terminal_join_the_ship_shore_checklist_of_its_calls(world, client):
    ter = port_actor(world.users["TER"])
    with pytest.raises(PermissionRefused):
        services.save_check(port_actor(world.users["AGE"]), text_fr="x", text_en="Gangway net rigged")
    with pytest.raises(RuleViolation):
        services.save_check(ter, text_fr="", text_en="")
    with pytest.raises(RuleViolation, match="agreed once"):  # the repetitions are ticks: said, not dropped in silence
        services.save_check(ter, text_fr="", text_en="Manifold pressure (bar)", side="SHORE", is_value=True, repetitive=True)
    first = services.save_check(ter, text_fr="", text_en="Gangway net rigged and lit", side="SHIP")
    services.save_check(ter, text_fr="Pression maximale au manifold (bar)", text_en="Maximum manifold pressure (bar)", side="BOTH", is_value=True)
    old = services.save_check(ter, text_fr="", text_en="Retired check", side="SHORE")
    services.save_check(ter, text_fr="", text_en="Retired check", side="SHORE", check_id=old.pk, is_active=False)
    assert first.text_fr == "Gangway net rigged and lit"  # written in one language, shown as written in the other
    # another terminal's checks are its own
    other_org = Organization.objects.create(port=world.port, name="Other Terminal", allowed_roles=["TER"], email="t2@org.test")
    other = User.objects.create_user(email="ter2@test.local", password="pw-test-123456", full_name="User TER2", organization=other_org, roles=["TER"])
    services.save_check(port_actor(other), text_fr="", text_en="Check of another terminal")
    call = make_call(world)
    PortCall.objects.filter(pk=call.pk).update(status="AT_BERTH")
    call.refresh_from_db()
    checklist = checklist_svc.open_checklist(call, act(world, call, "TER"))
    own = [i for i in checklist.items if i["part"] == "T"]
    assert [(i["code"], i["side"], i["kind"], i["en"]) for i in own] == [
        ("T.1", "SHIP", "check", "Gangway net rigged and lit"), ("T.2", "BOTH", "value", "Maximum manifold pressure (bar)")]
    # answered like the rest: the ship ticks hers, the value is an agreement, the list is not signed without them
    nav = master(world, call)
    with pytest.raises(PermissionRefused):
        checklist_svc.answer(checklist, act(world, call, "TER"), item_code="T.1", state="YES")
    checklist_svc.answer(checklist, nav, item_code="T.1", state="YES")
    progress = checklist_svc.progress(checklist)
    assert "T.1" not in progress["SHIP"]["missing"] and "T.2" in progress["agreements"]["missing"]
    rows = checklist_svc.rows(checklist, act(world, call, "TER"))
    assert rows[-1]["code"] == "T" and rows[-1]["en"] == "The terminal's own requirements" and len(rows[-1]["items"]) == 2
    # a check added afterwards does not rewrite a list already open
    services.save_check(ter, text_fr="", text_en="Added after the opening")
    checklist.refresh_from_db()
    assert len([i for i in checklist.items if i["part"] == "T"]) == 2
    login(client, world, "TER")
    html = client.get("/terminal/controles/").content.decode()
    assert "Gangway net rigged and lit" in html and "Check of another terminal" not in html and "Retired check" in html
    assert client.post("/terminal/controles/", {"text_en": "Fire wires rigged fore and aft", "side": "SHIP"}).status_code == 302
    page = client.get(f"/escales/{call.pk}/liste-de-controle/").content.decode().replace("&#x27;", "'")
    assert "The terminal's own requirements" in page and "Maximum manifold pressure (bar)" in page
    client.logout()
    login(client, world, "AGE")
    assert client.get("/terminal/controles/").status_code == 404


# ------------------------------------------------------------------------------------------------ parcels
@pytest.mark.django_db
def test_a_call_carries_its_parcels_of_cargo(world, client):
    call = make_call(world)  # 30 000 MT of gasoil declared
    age, ter = act(world, call, "AGE"), act(world, call, "TER")
    with pytest.raises(PermissionRefused):
        services.save_parcel(act(world, call, "INS"), call, product="Gasoil")
    with pytest.raises(RuleViolation):
        services.save_parcel(age, call, product="Gasoil", quantity="twelve")
    one = services.save_parcel(age, call, product="Gasoil 10 ppm", quantity="18 000", consignee="Depot A", bl_number="BL-001", bl_quantity="18000")
    two = services.save_parcel(age, call, product="Gasoil 50 ppm", quantity="11 500,5", consignee="Depot B", bl_number="BL-002", bl_quantity="11500.5")
    assert (one.number, two.number) == (1, 2) and two.quantity == Decimal("11500.500")
    data = services.parcels_of(call)
    assert data["total"] == Decimal("29500.500") and data["gap"] == Decimal("-499.500") and data["bl_total"] == Decimal("29500.500")
    # the terminal completes the stowage and the outturn
    services.save_parcel(ter, call, product="Gasoil 10 ppm", quantity="18000", consignee="Depot A", bl_number="BL-001", bl_quantity="18000",
                         outturn_quantity="17 955", stowage="Shore tank T-12", parcel=one)
    one.refresh_from_db()
    assert one.difference == {"quantity": Decimal("-45.000"), "percent": -0.25} and one.updated_label.startswith("User TER")
    services.withdraw_parcel(age, two)
    assert [p.number for p in services.parcels_of(call)["parcels"]] == [1] and CargoParcel.objects.filter(call=call).count() == 2
    with pytest.raises(RuleViolation):
        services.save_parcel(age, call, product="Gasoil 50 ppm", parcel=CargoParcel.objects.get(pk=two.pk))
    third = services.save_parcel(age, call, product="Jet A-1", quantity="500", unit="M3")
    assert third.number == 3 and services.parcels_of(call)["mixed_units"]
    login(client, world, "AGE")
    html = client.get(f"/escales/{call.pk}/parcelles/").content.decode()
    assert "Gasoil 10 ppm" in html and "Shore tank T-12" in html and "-0.25" in html and "Add a parcel" in html
    assert client.post(f"/escales/{call.pk}/parcelles/", {"product": "Kerosene", "quantity": "1200", "unit": "MT"}).status_code == 302
    assert "Parcels" in client.get(f"/escales/{call.pk}/").content.decode()
    report = reports.build("RPT_CALL", port_actor(world.users["AGE"]), reports.parse_params(world.port, {"call": call.reference}))
    table = next(s for s in report["sections"] if s["title"] == "Parcels of cargo")
    assert [row[1] for row in table["rows"]] == ["Gasoil 10 ppm", "Jet A-1", "Kerosene"]
    client.logout()
    # a provider does not read the cargo; a surveyor reads and does not write
    login(client, world, "PRE")
    assert client.get(f"/escales/{call.pk}/parcelles/").status_code == 404
    client.logout()
    login(client, world, "INS")
    assert "Add a parcel" not in client.get(f"/escales/{call.pk}/parcelles/").content.decode()


# ------------------------------------------------------------------------------------------------ gauging system
@pytest.mark.django_db
def test_the_gauging_system_of_a_terminal_posts_the_readings_of_its_shore_tanks(world, client):
    call = make_call(world)
    PortCall.objects.filter(pk=call.pk).update(status="AT_BERTH")
    CallParty.objects.filter(call=call, role="TER").update(shore_side=True)
    atg = User.objects.create_user(email="atg@integration.test", password="pw-test-123456", full_name="Depot ATG", organization=world.orgs.terminal,
                                   roles=["TER"], is_integration=True, integration_scopes=["atg"])
    token = Token.objects.create(user=atg).key
    stamp = str(uuid.uuid4())
    body = {"system": "Enraf", "readings": [
        {"call": call.reference, "kind": "INITIAL", "tank": "T-12", "level_mm": 10250, "temperature_c": 29.4, "gov_m3": 8450.2, "vcf": 0.9876, "density": 0.8412, "uuid": stamp},
        {"call": call.reference, "kind": "INITIAL", "tank": "T-14", "level_mm": 3120, "tov_m3": 2600}]}
    response = client.post("/api/v1/atg/", data=json.dumps(body), content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {token}")
    assert response.status_code == 201 and response.json()["stored"] == 2
    readings = list(TankReading.objects.filter(measurement__call=call).order_by("pk"))
    assert [r.tank for r in readings] == ["T-12", "T-14"] and all(r.side == "SHORE" for r in readings)
    assert readings[0].gsv_m3 == Decimal("8345.418") and "Enraf (automatic gauging)" in readings[0].note  # GOV × VCF, computed
    assert readings[0].state == "PENDING"  # it waits for the surveyor like any reading of the terminal
    # sent twice, kept once; an unknown call, a missing kind, another account: refused
    again = client.post("/api/v1/atg/", data=json.dumps({"readings": [body["readings"][0]]}), content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {token}")
    assert again.status_code == 201 and TankReading.objects.filter(measurement__call=call).count() == 2
    for bad in ({"readings": [{"call": "NOPE-1", "kind": "INITIAL", "tank": "T-1", "level_mm": 1}]},
                {"readings": [{"call": call.reference, "tank": "T-1", "level_mm": 1}]}, {"readings": []}):
        assert client.post("/api/v1/atg/", data=json.dumps(bad), content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {token}").status_code == 409  # a business refusal of the API
    person = Token.objects.create(user=world.users["TER"]).key
    assert client.post("/api/v1/atg/", data=json.dumps(body), content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {person}").status_code == 403


# ------------------------------------------------------------------------------------------------ mate's receipt before the bill of lading
@pytest.mark.django_db
def test_the_bill_of_lading_waits_for_the_mates_receipt_where_the_operation_calls_for_one(world):
    tanker = make_call(world)  # liquid bulk: no mate's receipt in the operation
    assert not any("mate's receipt" in en for _fr, en in holdpoints.evaluate(tanker, Transition.BL_ISSUE)[2])
    bulk = make_call(world)
    task = bulk.tasks.first()
    type(task).objects.filter(pk=task.pk).update(document_type_code="MATES_RECEIPT")  # an operation that calls for mate's receipts
    assert any("mate's receipt is not issued by the ship yet" in en for _fr, en in holdpoints.evaluate(bulk, Transition.BL_ISSUE)[2])
    # the lock is a setting of the port (EXG-M-09): turned off, the bill of lading no longer waits for the receipt —
    # the agreement on the quantity and the documentary instructions stay asked, they are not a setting
    world.port.mates_receipt_lock = False
    world.port.save(update_fields=["mates_receipt_lock"])
    bulk.refresh_from_db()
    reasons = [en for _fr, en in holdpoints.evaluate(bulk, Transition.BL_ISSUE)[2]]
    assert not any("mate's receipt" in en for en in reasons) and any("agreement on the quantity" in en for en in reasons)
    world.port.mates_receipt_lock = True
    world.port.save(update_fields=["mates_receipt_lock"])
    bulk.refresh_from_db()
    assert any("mate's receipt is not issued by the ship yet" in en for _fr, en in holdpoints.evaluate(bulk, Transition.BL_ISSUE)[2])
    from apps.registry.models import DocumentType

    if not DocumentType.objects.filter(port=world.port, code="MATES_RECEIPT").exists():
        DocumentType.objects.create(port=world.port, code="MATES_RECEIPT", label_fr="Reçu de bord", label_en="Mate's receipt", issuer_roles=["NAV"])
    doc_svc.upload_document(bulk, master(world, bulk), "MATES_RECEIPT", ContentFile(b"%PDF-1.4 mr", name="mr.pdf"))
    assert not any("mate's receipt" in en for _fr, en in holdpoints.evaluate(bulk, Transition.BL_ISSUE)[2])
