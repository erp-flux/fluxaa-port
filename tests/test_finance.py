"""Money around a call (v1.9): the port's tariff and the pro forma of port dues; the port account an agency keeps for
its principal — private to the two —; the laytime simulator, private to one organisation."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection, transaction
from django.utils import timezone

from apps.core.models import Organization, User
from apps.finance import laytime, services
from apps.finance.models import AccountEvent, AccountLine, LaytimeScenario, PortAccount, TariffItem
from apps.registry.models import JournalEntry, Notification, PortCall
from apps.registry.services.errors import PermissionRefused, RuleViolation

from .conftest import act
from .test_ai import ai_on, provider  # noqa: F401  (fixtures)
from .test_stats import past_calls
from .test_web import login

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def tariff(world):
    port = world.port
    rows = [
        ("PD-01", "PORT_DUES", "Port dues", "GT", "0.12", None, None, [], []),
        ("PD-02", "PORT_DUES", "Berth dues", "LOA_H", "0.05", None, None, [], ["JETTY"]),
        ("PD-03", "CARGO", "Cargo dues, liquid bulk", "TONNE", "0.40", None, None, ["LIQUID"], []),
        ("PD-04", "CARGO", "Cargo dues, containers", "TONNE", "9.99", None, None, ["CONTAINER"], []),
        ("PI-01", "PILOTAGE", "Pilotage, in and out", "MOVE", "650", None, "2", [], []),
        ("LT-01", "PORT_DUES", "Light dues", "CALL", "35", "150", None, [], []),
        ("SEC-1", "PORT_DUES", "Security fee per day", "GT_DAY", "0.01", None, None, [], []),
    ]
    for order, (code, section, label, basis, rate, minimum, number, cargo, berths) in enumerate(rows):
        TariffItem.objects.create(port=port, code=code, section=section, label_fr=label, label_en=label, basis=basis, rate=Decimal(rate),
                                  minimum=Decimal(minimum) if minimum else None, default_quantity=Decimal(number) if number else None,
                                  cargo_kinds=cargo, berth_kinds=berths, order=order)
    world.vessel.gt, world.vessel.loa_m = 29500, Decimal("183.00")
    world.vessel.save()


def other_agency(world):
    org = Organization.objects.create(port=world.port, name="Other Agency", allowed_roles=["AGE"], email="other@org.test")
    return User.objects.create_user(email="age2@test.local", password="pw-test-123456", full_name="User AGE2", organization=org, roles=["AGE"])


# ------------------------------------------------------------------------------------------------ tariff and pro forma
@pytest.mark.django_db
def test_port_dues_are_computed_from_the_tariff_and_the_facts_of_the_call(world, client):
    tariff(world)
    first, second = past_calls(world)  # first: arrived, 30 h alongside, 40 h in the port, 30 000 t
    data = services.proforma(first)
    amounts = {row["item"].code: row["amount"] for row in data["lines"]}
    assert amounts == {
        "PD-01": Decimal("3540.00"),                     # 29 500 GT × 0.12
        "PD-02": Decimal("274.50"),                      # 183 m × 30 h × 0.05
        "PD-03": Decimal("12000.00"),                    # 30 000 t × 0.40 — the container line does not apply
        "PI-01": Decimal("1300.00"),                     # 2 movements × 650
        "LT-01": Decimal("150.00"),                      # flat 35, minimum charge 150
        "SEC-1": Decimal("590.00"),                      # 29 500 GT × 2 days × 0.01
    }
    assert data["total"] == sum(amounts.values()) and data["currency"] == "USD" and not data["estimated"] and not data["missing"]
    assert next(r for r in data["lines"] if r["item"].code == "LT-01")["minimum_applied"]
    # a call not arrived yet is computed from its estimates, and says so
    assert services.proforma(second)["estimated"]
    # what the vessel's file lacks is named, not guessed
    world.vessel.gt = None
    world.vessel.save()
    lacking = services.proforma(PortCall.objects.get(pk=first.pk))
    assert {m["item"].code for m in lacking["missing"]} == {"PD-01", "SEC-1"} and "PD-01" not in {r["item"].code for r in lacking["lines"]}
    # the paper: read by the agency, the principal and the port; not by the terminal; taken as a PDF
    login(client, world, "AGE")
    html = client.get(f"/escales/{first.pk}/proforma/").content.decode()
    assert "Pro forma of port dues" in html and "It is not an invoice" in html and "Charges not computed" in html
    # the basis of a charge per movement is read as on the tariff: “number below” belongs to the administrator's form
    assert "<td>Per movement</td>" in html and "number below" not in html
    assert next(r for r in data["lines"] if r["item"].code == "PI-01")["basis"] == "Per movement"
    assert client.get(f"/escales/{first.pk}/proforma/?format=pdf").content.startswith(b"%PDF")
    assert "Port dues" in client.get(f"/escales/{first.pk}/").content.decode()
    client.logout()
    login(client, world, "TER")
    assert client.get(f"/escales/{first.pk}/proforma/").status_code == 404
    page = client.get("/finances/bareme/")  # the tariff itself is public to the port community
    assert page.status_code == 200 and "Cargo dues, liquid bulk" in page.content.decode()


# ------------------------------------------------------------------------------------------------ the port account
@pytest.mark.django_db
def test_the_port_account_goes_from_estimate_to_final_account_approved_by_the_principal(world, client):
    tariff(world)
    first, _second = past_calls(world)
    PortCall.objects.filter(pk=first.pk).update(status="DEPARTED")  # the account is settled after the ship left
    first.refresh_from_db()
    agent, principal = act(world, first, "AGE"), act(world, first, "COM")
    assert services.account_side(agent, first) == "AGENT" and services.account_side(principal, first) == "PRINCIPAL"
    assert services.account_side(act(world, first, "CAP"), first) == ""  # the port does not read a port account
    with pytest.raises(PermissionRefused):
        services.open_account(first, principal)
    account = services.open_account(first, agent)
    assert account.currency == "USD" and account.lines.count() == 6 and services.totals(account)["estimated"] == Decimal("17854.50")
    fee = services.add_line(account, agent, section="AGENCY", label="Agency fee", estimated="2 500,00")
    towage = services.add_line(account, agent, section="TOWAGE", label="Towage in and out", estimated="4000")
    assert fee.estimated == Decimal("2500.00")
    with pytest.raises(RuleViolation):
        services.add_line(account, agent, section="OTHER", label="Nothing")  # neither an amount nor a voucher
    with pytest.raises(RuleViolation):
        services.send_final(account, agent)  # no final amount yet
    services.send_estimate(account, agent, advance="20000")
    account.refresh_from_db()
    assert account.status == "PDA_SENT" and account.advance_requested == Decimal("20000.00")
    assert Notification.objects.filter(user=world.users["COM"], dedupe_key=f"account:{account.pk}:pda").exists()
    # the estimate sent is frozen; what comes later carries a final amount only
    with pytest.raises(RuleViolation):
        services.update_line(fee, agent, estimated="3000")
    with pytest.raises(RuleViolation):
        services.add_line(account, agent, section="OTHER", label="Forgotten in the estimate", estimated="100")
    with pytest.raises(RuleViolation):
        services.withdraw_line(towage, agent)
    services.record_advance(account, agent, amount="20000", received_on=timezone.localdate())
    for line in account.lines.all():
        services.update_line(line, agent, final=str(line.estimated))
    services.update_line(towage, agent, final="4180,50", supplier="Lome Towage SA", invoice_number="LT-2026-0457",
                         voucher=SimpleUploadedFile("towage.pdf", PDF, content_type="application/pdf"))
    extra = services.add_line(account, agent, section="SUPPLIES", label="Fresh water", final="320")
    towage.refresh_from_db()
    assert towage.voucher_type == "application/pdf" and len(towage.voucher_sha256) == 64 and towage.variance == Decimal("180.50")
    services.send_final(account, agent)
    account.refresh_from_db()
    t = services.totals(account)
    assert account.status == "FDA_SENT" and t["final"] == Decimal("24855.00") and t["variance"] == Decimal("500.50")
    assert t["balance"] == Decimal("4855.00") and t["vouchers"] == 1 and t["variance_pct"] == 2.1
    with pytest.raises(RuleViolation):
        services.update_line(extra, agent, final="300")  # with the principal: not changed under their eyes
    # the principal queries, the agency corrects and sends again, the principal approves
    with pytest.raises(PermissionRefused):
        services.approve(account, agent)
    with pytest.raises(RuleViolation):
        services.query(account, principal, " ")
    services.query(account, principal, "Fresh water: no voucher attached.")
    account.refresh_from_db()
    assert account.status == "QUERIED" and Notification.objects.filter(user=world.users["AGE"], dedupe_key__startswith=f"account:{account.pk}:query").exists()
    services.update_line(extra, agent, final="300", voucher=SimpleUploadedFile("water.pdf", PDF, content_type="application/pdf"))
    services.send_final(account, agent)
    services.approve(account, principal)
    account.refresh_from_db()
    assert account.status == "APPROVED" and account.approved_by_label.startswith("User COM")
    with pytest.raises(RuleViolation):
        services.update_line(extra, agent, final="1")
    with pytest.raises(RuleViolation):
        services.record_advance(account, agent, amount="1")
    kinds = list(AccountEvent.objects.filter(account=account).values_list("kind", flat=True))
    assert kinds == ["OPENED", "PDA_SENT", "ADVANCE", "FDA_SENT", "QUERIED", "FDA_SENT", "APPROVED"]
    # the advance in the trail of the account: an amount written as the language writes it, not “20000.00 USD”
    login(client, world, "COM")
    trail = client.get(f"/escales/{first.pk}/compte/").content.decode().split("Trail of the account")[1]
    assert "20,000.00 USD" in trail and "20000.00 USD" not in trail
    client.logout()
    assert AccountEvent.objects.filter(account=account, kind="APPROVED").get().totals["final"] == "24835.00"
    # nothing of an account is deleted, by the application or in the database
    if connection.vendor == "postgresql":
        with pytest.raises(Exception), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM finance_accountline WHERE id = %s", [extra.pk])


@pytest.mark.django_db
def test_the_port_account_is_private_to_the_agency_and_its_principal(world, client):
    tariff(world)
    first, _second = past_calls(world)
    PortCall.objects.filter(pk=first.pk).update(status="DEPARTED")
    first.refresh_from_db()
    url = f"/escales/{first.pk}/compte/"
    login(client, world, "AGE")
    assert "Open the account of this call" in client.get(url).content.decode()
    assert client.post(url, {"do": "open", "currency": "usd"}).status_code == 302
    account = PortAccount.objects.get(call=first)
    response = client.post(url, {"do": "add", "section": "TOWAGE", "label": "Towage", "final": "4180.50",
                                 "voucher": SimpleUploadedFile("towage.pdf", PDF, content_type="application/pdf")})
    assert response.status_code == 302
    line = AccountLine.objects.get(account=account, label="Towage")
    html = client.get(url).content.decode()
    assert "Towage" in html and "Send the estimate to the principal" in html and "towage.pdf" in html
    assert client.get(f"{url}piece/{line.pk}/").status_code == 200
    assert client.get("/finances/").status_code == 200 and first.reference in client.get("/finances/").content.decode()
    client.logout()
    # the principal reads nothing before the estimate is sent — then the estimate only, then the final account
    login(client, world, "COM")
    assert client.get(url).status_code == 404
    services.send_estimate(account, act(world, first, "AGE"))
    html = client.get(url).content.decode()
    assert "Port dues" in html and "4,180" not in html and "4180" not in html and "towage.pdf" not in html and "Approve the final account" not in html
    assert client.get(f"{url}piece/{line.pk}/").status_code == 404 and client.get(f"{url}?paper=fda").status_code == 404
    assert client.get(f"{url}?paper=pda&format=pdf").content.startswith(b"%PDF")
    for item in account.lines.filter(final__isnull=True):
        services.update_line(item, act(world, first, "AGE"), final=str(item.estimated))
    services.send_final(account, act(world, first, "AGE"))
    html = client.get(url).content.decode()
    assert "4,180.50" in html and "towage.pdf" in html and "Approve the final account" in html  # amounts are grouped as the language writes them (1.9)
    assert client.get(f"{url}piece/{line.pk}/").status_code == 200
    assert "Final accounts waiting for your approval" in client.get("/finances/").content.decode()
    assert client.post(url, {"do": "send_final"}, follow=True).status_code == 200 and PortAccount.objects.get(pk=account.pk).status == "FDA_SENT"
    assert client.post(url, {"do": "approve"}).status_code == 302 and PortAccount.objects.get(pk=account.pk).status == "APPROVED"
    paper = client.get(f"{url}?paper=fda").content.decode()
    assert "Final port account (FDA)" in paper and "Approved by User COM" in paper and "private to the two of them" in paper
    client.logout()
    # neither the port, nor the terminal, nor another agency
    for role in ("CAP", "DIR", "TER"):
        login(client, world, role)
        assert client.get(url).status_code == 404 and client.get(f"{url}piece/{line.pk}/").status_code == 404
        assert "Port account" not in client.get(f"/escales/{first.pk}/").content.decode()
        client.logout()
    client.force_login(other_agency(world))
    assert client.get(url).status_code == 404


# ------------------------------------------------------------------------------------------------ laytime
def laytime_call(world):
    first, _second = past_calls(world)  # a stop of 1.5 h attributable to the shore, 20 h after the ETA
    eta = first.eta
    PortCall.objects.filter(pk=first.pk).update(nor_at=eta + timedelta(hours=1), atb=eta + timedelta(hours=10), t0=eta + timedelta(hours=12),
                                                t1=eta + timedelta(hours=52), atd=eta + timedelta(hours=56), status="DEPARTED")
    first.refresh_from_db()
    return first


@pytest.mark.django_db
def test_laytime_is_counted_on_the_times_of_the_registry(world):
    call = laytime_call(world)
    params = {**laytime.DEFAULTS, "allowed_hours": "36", "demurrage_per_day": "18000", "despatch_per_day": "9000"}
    result = laytime.compute(call, params)
    # starts 6 h after the notice of readiness (ETA + 7 h), ends at the end of the transfer (ETA + 52 h): 45 h, the shore stop counts
    assert result["start"] == call.eta + timedelta(hours=7) and result["gross_hours"] == 45.0 and result["excluded_hours"] == 0
    assert result["used_hours"] == 45.0 and result["balance_hours"] == -9.0 and result["on_demurrage"]
    assert result["demurrage"] == 6750.0 and result["despatch"] is None  # 9 h ÷ 24 × 18 000
    # the charter-party excludes shore stops and counts from all fast: 42 h − 1.5 h
    other = laytime.compute(call, {**params, "start_rule": "ALL_FAST", "count_SHORE": False})
    assert other["used_hours"] == 40.5 and other["excluded_hours"] == 1.5 and [s["counts"] for s in other["stops"]] == [False]
    # laytime given as a quantity and a rate; despatch when time is saved
    saved = laytime.compute(call, {**params, "allowed_hours": "", "quantity": "30000", "rate_per_day": "12000"})
    assert saved["allowed_hours"] == 60.0 and saved["balance_hours"] == 15.0 and saved["despatch"] == 5625.0 and saved["demurrage"] is None
    # the transfer starts before the end of the notice time: laytime starts then
    PortCall.objects.filter(pk=call.pk).update(t0=call.eta + timedelta(hours=3))
    sooner = laytime.compute(PortCall.objects.get(pk=call.pk), params)
    assert sooner["start"] == call.eta + timedelta(hours=3) and "sooner" in sooner["how_start"]
    for bad in ({**params, "allowed_hours": ""}, {**params, "allowed_hours": "abc"}, {**params, "demurrage_per_day": "-5"}):
        with pytest.raises(RuleViolation):
            laytime.compute(call, bad)


@pytest.mark.django_db
def test_a_laytime_simulation_is_private_to_the_organisation_that_runs_it(world, client):
    call = laytime_call(world)
    url = f"/escales/{call.pk}/staries/"
    login(client, world, "COM")
    assert "Laytime simulator" in client.get(url).content.decode()
    form = {"do": "save", "name": "CP clause 7", "allowed_hours": "36", "notice_hours": "6", "start_rule": "NOR_NOTICE", "demurrage_per_day": "18000",
            "currency": "usd", "counts": "1", "count_SHORE": "1", "count_WEATHER": "1", "count_THIRD": "1", "count_": "1"}
    assert client.post(url, form).status_code == 302
    scenario = LaytimeScenario.objects.get()
    assert scenario.organization == world.orgs.owner and scenario.result["on_demurrage"] and scenario.params["currency"] == "USD"
    html = client.get(url).content.decode()
    assert "CP clause 7" in html and "on demurrage" in html and "6" in html
    paper = client.get(f"{url}?paper=1").content.decode()
    assert "Laytime statement — simulation" in paper and "binds nobody" in paper and "Private to Test Owner" in paper
    assert client.get(f"{url}?paper=1&format=pdf").content.startswith(b"%PDF")
    client.logout()
    # the agency runs its own; it does not read the owner's
    login(client, world, "AGE")
    html = client.get(url).content.decode()
    assert "Laytime simulator" in html and "CP clause 7" not in html
    client.logout()
    # no trace of it in the call for anyone, and no simulator for the port or the terminal
    for role in ("CAP", "TER"):
        login(client, world, role)
        assert client.get(url).status_code == 404 and "Laytime" not in client.get(f"/escales/{call.pk}/").content.decode()
        client.logout()
    assert not JournalEntry.objects.filter(call=call, action__icontains="laytime").exists()  # never a record of the call


# ------------------------------------------------------------------------------------------------ with the assistant
@pytest.mark.django_db
def test_the_assistant_reads_a_voucher_and_clauses_as_proposals(client, ai_on, provider):  # noqa: F811
    world = ai_on
    call = laytime_call(world)
    agent = act(world, call, "AGE")
    account = services.open_account(call, agent)
    line = services.add_line(account, agent, section="TOWAGE", label="Towage", voucher=SimpleUploadedFile("towage.pdf", PDF, content_type="application/pdf"))
    assert line.final is None
    url = f"/escales/{call.pk}/compte/"
    login(client, world, "AGE")
    assert client.post(url, {"do": "read", "line": line.pk}).status_code == 302
    sent = provider.requests[-1]
    assert sent["messages"][0]["content"][0]["type"] == "document" and "invoice" in sent["system"]
    html = client.get(url).content.decode()
    assert "Lome Towage SA" in html and "4180.50" in html and "TOTAL DUE USD 4,180.50" in html
    line.refresh_from_db()
    assert line.final is None and line.supplier == ""  # a proposal: the agent saves the line
    with pytest.raises(PermissionRefused):
        from apps.ai import services as ai

        ai.read_invoice(line, act(world, call, "COM"))
    client.logout()
    # the clauses of a charter-party fill the simulator of the one who pasted them
    login(client, world, "COM")
    clauses = "Laytime allowed: 36 running hours SHINC. Demurrage USD 18,500 per day pro rata. Time lost by bad weather not to count."
    assert client.post(f"/escales/{call.pk}/staries/", {"do": "clauses", "clauses": clauses}).status_code == 302
    assert provider.requests[-1]["messages"][0]["content"] == [{"type": "text", "text": clauses}]
    html = client.get(f"/escales/{call.pk}/staries/").content.decode()
    assert 'name="allowed_hours" inputmode="decimal" value="36"' in html and 'value="18500"' in html
    assert "Laytime allowed: 36 running hours SHINC" in html and 'name="count_WEATHER" value="1" >' in html


@pytest.mark.django_db
def test_the_tariff_is_read_in_words_and_its_figures_as_the_language_writes_them(world, client):
    """The page of the tariff showed the codes of the catalogue (LIQUID, JETTY), “number below” — the wording of the
    administrator's form — and rates padded to four decimals; a large rate was written 1.25e+06."""
    from django.utils import translation

    tariff(world)
    login(client, world, "AGE")
    html = client.get("/finances/bareme/").content.decode()
    assert "Per movement — 2 for an ordinary call" in html and "number below" not in html
    assert "Liquid bulk" in html and "Containers" in html and "every cargo · Quay / jetty" in html
    assert ">LIQUID<" not in html and "JETTY" not in html.split('id="tariff-list"')[1]
    assert '<td class="num">0.12</td>' in html and "0.1200" not in html and '<td class="num">150.00</td>' in html
    for value, english, french in ((Decimal("1250000.0000"), "1,250,000", "1\xa0250\xa0000"), (Decimal("0.1200"), "0.12", "0,12"), (Decimal("0.0080"), "0.008", "0,008"),
                                   (Decimal("42.00"), "42", "42"), (41.83, "41.83", "41,83")):
        with translation.override("en"):
            assert services.short(value) == english
        with translation.override("fr"):
            assert services.short(value) == french


# ------------------------------------------------------------------------------------------------ the validity in the bill
@pytest.mark.django_db
def test_the_validity_fixed_at_the_announcement_is_a_basis_of_the_bill(world, client):
    """The number of days fixed when the call is announced (EXG-R-02) is billed by the tariff lines that ask for it
    (v1.10): the days reserved are due whether the call closes before their end or not, and the days begun beyond
    them are charged apart. The pro forma, the billing facts and the API carry them."""
    tariff(world)
    for order, (code, label, basis, rate) in enumerate([("AN-01", "Announcement fee", "VAL_DAY", "25"), ("AN-02", "Reservation dues", "GT_VAL", "0.001"),
                                                        ("AN-03", "Overrun of the validity", "OVR_DAY", "150")], start=90):
        TariffItem.objects.create(port=world.port, code=code, section="PORT_DUES", label_fr=label, label_en=label, basis=basis, rate=Decimal(rate), order=order)
    first, _second = past_calls(world)  # departed 40 h after its arrival, weeks before the end of its validity
    days = first.validity_days
    assert days == world.port.default_validity_days and first.valid_until is not None
    data = services.proforma(first)
    amounts = {row["item"].code: row["amount"] for row in data["lines"]}
    assert amounts["AN-01"] == Decimal(25 * days) and amounts["AN-02"] == Decimal("29.50") * days
    # closed within its validity: the days reserved are due all the same; nothing is due beyond them, and nothing is "missing"
    assert "AN-03" not in amounts and "AN-03" not in {m["item"].code for m in data["missing"]}
    assert next(r for r in data["lines"] if r["item"].code == "AN-01")["reading"] == f"{days} day(s) of validity"
    assert data["quantities"]["validity_days"] == days and data["quantities"]["overrun_days"] == 0
    # the same call 30 h beyond its validity: two days begun are due
    PortCall.objects.filter(pk=first.pk).update(valid_until=first.atd - timedelta(hours=30))
    late = PortCall.objects.get(pk=first.pk)
    assert late.billing_basis()["overrun_hours"] == 30.0
    overrun = next(r for r in services.proforma(late)["lines"] if r["item"].code == "AN-03")
    assert overrun["amount"] == Decimal("300.00") and overrun["reading"] == "2 day(s) beyond the validity" and overrun["basis"] == "Per day beyond the validity of the announcement"
    assert next(r for r in services.proforma(late)["lines"] if r["item"].code == "AN-01")["amount"] == Decimal(25 * days)  # the days reserved, unchanged
    # the pro forma and the tariff say it in words
    login(client, world, "AGE")
    html = client.get(f"/escales/{first.pk}/proforma/").content.decode()
    assert "Validity of the announcement (days)" in html and "Beyond the validity (days)" in html and "2 day(s) beyond the validity" in html
    assert "Per day of validity of the announcement" in client.get("/finances/bareme/").content.decode()
    client.logout()


@pytest.mark.django_db
def test_the_billing_facts_carry_the_validity_and_what_ran_beyond_it(world, client):
    from rest_framework.authtoken.models import Token

    from apps.registry.services.context import port_actor
    from apps.reporting import core as reports

    from .test_backlog19 import departed_call

    call = departed_call(world)
    PortCall.objects.filter(pk=call.pk).update(valid_until=call.atd - timedelta(hours=12))
    call.refresh_from_db()
    params = reports.parse_params(world.port, {"from": (timezone.localdate() - timedelta(days=30)).isoformat(), "to": timezone.localdate().isoformat()})
    report = reports.build("RPT_BILLING", port_actor(world.users["CAP"]), params)
    table = report["sections"][1]
    row = dict(zip([str(c["label"]) for c in table["columns"]], table["rows"][0]))
    assert row["Validity of the announcement (days)"] == call.validity_days and row["Beyond the validity (h)"] == 12.0 and row["Valid until"]
    figures = {k["label"]: k["value"] for k in report["sections"][0]["kpis"]}
    assert figures["Days of validity announced, total"] == call.validity_days and figures["Calls beyond their validity"] == 1
    assert any("The validity is the number of days fixed when the call was announced" in str(n) for n in report["sections"][-1]["paragraphs"])
    token, _created = Token.objects.get_or_create(user=world.users["DIR"])
    item = client.get("/api/v1/billing-facts/", HTTP_AUTHORIZATION=f"Bearer {token.key}").json()["calls"][0]
    assert item["validity_days"] == call.validity_days and item["overrun_hours"] == 12.0 and item["closed_within_validity"] is False
    assert item["valid_until"].endswith("Z") and item["valid_from"].endswith("Z")
