"""Demonstration data of the functions added in 1.9: the tariff and a port account, the planning of the port, the
compliance of the vessels, the terminal's own checks and the parcels, the port safety register, the occasional
requests and a kept report. Everything is entered through the same services as the screens, by the demo users whose
role it is — so the demonstration shows what each role really does, and breaks here first if a rule changes."""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from django.utils import timezone

from apps.core.models import User
from apps.registry.models import PortCall, RequestStatus
from apps.registry.services import requests as req_svc
from apps.registry.services.context import actor_for_call, port_actor

# gross tonnage of the demo vessels (illustrative): the tariff computes the port dues from it
GROSS_TONNAGE = {"9999993": 29500, "9999981": 24800, "9999979": 58300, "9999967": 30100, "9311012": 32400, "9074743": 94500,
                 "9074755": 51900, "9074767": 8200, "9999955": 4300, "9999943": 29900}
TARIFF = [
    # code, section, FR, EN, basis, rate, minimum, number, cargo kinds, berth kinds
    ("PD-01", "PORT_DUES", "Droits de port sur le navire", "Port dues on the vessel", "GT", "0.120", None, None, [], []),
    ("PD-02", "PORT_DUES", "Droits de quai", "Berth dues", "LOA_H", "0.045", None, None, [], ["JETTY"]),
    ("PD-03", "PORT_DUES", "Droits de séjour en rade", "Anchorage dues", "GT_DAY", "0.008", None, None, [], []),
    ("PD-04", "PORT_DUES", "Droits de feux et balisage", "Light dues", "CALL", "180", None, None, [], []),
    # v1.10 — the validity fixed at the announcement is billed: the days reserved, and the days beyond them
    ("PD-05", "PORT_DUES", "Redevance d'annonce, par jour de validité", "Announcement fee, per day of validity", "VAL_DAY", "25", None, None, [], []),
    ("PD-06", "PORT_DUES", "Dépassement de la validité de l'annonce, par jour", "Overrun of the validity of the announcement, per day", "OVR_DAY", "150", None, None, [], []),
    ("PI-01", "PILOTAGE", "Pilotage, entrée et sortie", "Pilotage, in and out", "MOVE", "640", None, "2", [], []),
    ("TW-01", "TOWAGE", "Remorquage, par remorqueur et par mouvement", "Towage, per tug and per movement", "MOVE", "1850", None, "4", [], ["JETTY"]),
    ("MO-01", "MOORING", "Lamanage, amarrage et largage", "Mooring and unmooring", "MOVE", "310", None, "2", [], ["JETTY"]),
    ("CG-01", "CARGO", "Redevance marchandise, vrac liquide", "Cargo dues, liquid bulk", "TONNE", "0.35", None, None, ["LIQUID"], []),
    ("CG-02", "CARGO", "Redevance marchandise, vrac sec", "Cargo dues, dry bulk", "TONNE", "0.55", None, None, ["DRY"], []),
    ("CG-03", "CARGO", "Redevance marchandise, conteneurs (par mouvement)", "Cargo dues, containers (per move)", "UNIT", "42", None, "1", ["CONTAINER"], []),
    ("SE-01", "OTHER", "Redevance de sûreté (ISPS)", "Security fee (ISPS)", "CALL", "250", None, None, [], []),
    ("WA-01", "SUPPLIES", "Réception des déchets, forfait", "Waste reception, flat fee", "CALL", "420", None, None, [], []),
]


def load(port, orgs, vessels, calls: dict, L) -> list[str]:
    """*calls*: the demo calls by letter — A alongside in operation, B at anchor, E expected (dry bulk).
    Returns the lines printed at the end of the command."""
    from apps.compliance import services as compliance
    from apps.finance import services as finance
    from apps.finance.models import TariffItem
    from apps.planning import services as planning
    from apps.planning.models import MarineResource, Movement
    from apps.reporting import core as reports
    from apps.reporting import services as reporting
    from apps.safety import activities, incidents
    from apps.safety.models import ActivityType, PortActivity
    from apps.terminal import services as terminal

    now = timezone.now()
    today = timezone.localdate()
    notes: list[str] = []

    def user_of(key, role=None):
        qs = User.objects.filter(organization=orgs[key], is_active=True)
        return (qs.filter(roles__contains=[role]) if role else qs).first()

    def office(role):  # an actor of the port authority, signed in with its second factor
        return port_actor(user_of("authority", role)).with_strong_auth()

    def on(call, key, role=None):
        return actor_for_call(call, user=user_of(key, role), strong_auth=True)

    cap, apo = office("CAP"), office("APO")
    marine = port_actor(user_of("marine"))
    a, b, e = calls["A"], calls["B"], calls["E"]
    jetty = port.berths.filter(kind="JETTY").first()
    anchorage = port.berths.filter(kind="ANCHORAGE").first()
    sts_area = port.berths.filter(kind="STS_AREA").first()

    # ---------------------------------------------------------------------------------------- the port and its tariff
    for berth, limits in ((jetty, {"wind_kn": 30, "gust_kn": 40, "swell_m": 1.5, "current_kn": 2.5, "visibility_nm": 0.5}),
                          (sts_area, {"wind_kn": 25, "gust_kn": 35, "swell_m": 2.0, "visibility_nm": 1})):
        if berth is not None and not berth.weather_limits:
            berth.weather_limits = limits
            berth.save(update_fields=["weather_limits"])
    for vessel in vessels:
        if not vessel.gt and vessel.imo in GROSS_TONNAGE:
            vessel.gt = GROSS_TONNAGE[vessel.imo]
            vessel.save(update_fields=["gt"])
    for order, (code, section, fr, en, basis, rate, minimum, number, cargo, berths) in enumerate(TARIFF, start=1):
        TariffItem.objects.get_or_create(port=port, code=code, defaults={
            "section": section, "label_fr": fr, "label_en": en, "basis": basis, "rate": Decimal(rate), "minimum": Decimal(minimum) if minimum else None,
            "default_quantity": Decimal(number) if number else None, "cargo_kinds": cargo, "berth_kinds": berths, "order": order * 10,
            "reference": L("Port tariff 2026 (demo)", "Barème du port 2026 (démo)")})

    # ---------------------------------------------------------------------------------------- the port account of call A
    a.refresh_from_db()
    agent = on(a, "agency")
    account = finance.open_account(a, agent)  # the lines of the tariff are proposed from the facts of the call
    finance.add_line(account, agent, section="AGENCY", label=L("Agency fee", "Honoraires d'agence"), estimated="1800")
    finance.add_line(account, agent, section="CREW", label=L("Crew change, 2 on / 2 off (transport, visas)", "Relève d'équipage, 2 embarquants / 2 débarquants (transport, visas)"),
                     estimated="950", supplier=L("Crew logistics (demo)", "Logistique équipage (démo)"))
    finance.add_line(account, agent, section="SUPPLIES", label=L("Fresh water, 40 t", "Eau douce, 40 t"), estimated="360", supplier=orgs["water"].name)
    estimate = finance.totals(account)["estimated"]
    finance.send_estimate(account, agent, advance=(estimate * Decimal("0.8")).quantize(Decimal("1")))
    finance.record_advance(account, agent, amount=(estimate * Decimal("0.8")).quantize(Decimal("1")), received_on=today)

    # ---------------------------------------------------------------------------------------- planning: means, movements, closure
    def resource(kind, name, detail="", **extra):
        return planning.save_resource(marine, kind=kind, name=name, detail=detail, **extra)

    pilots = [resource("PILOT", n, L("Class 1, all berths", "1re classe, tous postes")) for n in ("A. Koroma", "K. Mensah")]
    pilots.append(resource("PILOT", "S. Adjovi", L("Class 2, up to 200 m", "2e classe, jusqu'à 200 m")))
    tugs = [resource("TUG", "Harmattan", "ASD — 60 t BP"), resource("TUG", "Mono", "ASD — 45 t BP")]
    resource("TUG", "Volta", L("Conventional — 30 t BP", "Conventionnel — 30 t TP"), unavailable_from=now - timedelta(days=2), unavailable_until=now + timedelta(days=5),
             unavailable_reason=L("Dry dock: propeller", "Cale sèche : hélice"))
    gang = resource("MOORING", L("Mooring gang 1", "Équipe de lamanage 1"), L("6 men, 1 boat", "6 hommes, 1 vedette"))
    launch = resource("LAUNCH", L("Pilot boat Atlantique", "Pilotine Atlantique"))
    zone = timezone.get_current_timezone()
    day_start = timezone.make_aware(datetime.combine(today, datetime.min.time()), zone)
    departure = planning.plan_movement(marine, a, kind="UNBERTHING", planned_at=a.etd or now + timedelta(hours=30), place_from=jetty.code,
                                       note=L("After hoses disconnected and documents on board", "Après débranchement des flexibles et documents à bord"))
    planning.update_movement(marine, departure, resource_ids=[pilots[0].pk, tugs[0].pk, tugs[1].pk, gang.pk], confirm=True)
    berthing_e = planning.plan_movement(marine, e, kind="BERTHING", planned_at=e.etb or now + timedelta(hours=48), place_from=anchorage.code if anchorage else "",
                                        place_to=jetty.code)
    planning.update_movement(marine, berthing_e, resource_ids=[pilots[1].pk, tugs[0].pk])  # planned, not confirmed yet
    planning.propose_movements(marine, day_start, day_start + timedelta(days=3))  # the rest, from the estimates of the calls
    # the coastal tanker arrives today and anchors in the roads: her pilot and the pilot boat are assigned and the movement
    # is confirmed. Her berthing stays a proposal — the jetty is held until the first call leaves, and the berth plan
    # shows the two bars overlapping: that is the question the planner has to settle
    today_arrival = Movement.objects.filter(port=port, kind="ARRIVAL", status="PLANNED", planned_at__gte=now, planned_at__lt=now + timedelta(hours=18)).first()
    if today_arrival is not None:
        planning.update_movement(marine, today_arrival, resource_ids=[pilots[2].pk, launch.pk], confirm=True)
    planning.close_berth(apo, berth_id=jetty.pk, starts_at=now + timedelta(days=9), ends_at=now + timedelta(days=9, hours=10), kind="MAINTENANCE",
                         reason=L("Replacement of two fender panels", "Remplacement de deux panneaux de défense"))
    assert MarineResource.objects.filter(port=port).count() >= 8

    # the two calls that left most recently were served by a pilot and two tugs in and out: the billing facts of the
    # month show them (a closed call receives nothing through the screens — the demonstration writes its past directly)
    for past in PortCall.objects.filter(port=port, status="CLOSED", atd__isnull=False, atb__isnull=False).order_by("-atd")[:2]:
        for kind, at, source, target in (("BERTHING", past.atb, anchorage.code if anchorage else "", past.berth.code if past.berth_id else jetty.code),
                                         ("UNBERTHING", past.atd, past.berth.code if past.berth_id else jetty.code, "")):
            Movement.objects.create(port=port, call=past, kind=kind, planned_at=at - timedelta(minutes=50), place_from=source, place_to=target,
                                    status="DONE", confirmed_at=at - timedelta(hours=6), confirmed_label=marine.label[:200], done_at=at,
                                    resource_ids=[pilots[0].pk, tugs[0].pk, tugs[1].pk, gang.pk], ordered_label=marine.label[:200],
                                    created_at=at - timedelta(hours=20))

    # ---------------------------------------------------------------------------------------- arrival requested, anchorage
    planning.request_arrival(cap, e, (e.eta or now + timedelta(hours=40)) + timedelta(hours=6),
                             L("Jetty occupied until the departure of MT ATLANTIC DEMO", "Poste occupé jusqu'au départ du MT ATLANTIC DEMO"))
    if anchorage is not None and anchorage.latitude is not None:
        # where MT GULF DEMO is heard by the AIS (see DEMO_POSITIONS), give or take a hundred metres
        planning.assign_anchorage(cap, b, latitude=float(anchorage.latitude) + 0.0048, longitude=float(anchorage.longitude) - 0.0062, radius_m=400,
                                  berth_id=anchorage.pk)

    # ---------------------------------------------------------------------------------------- weather, watch log
    planning.record_weather(port, values={"wind_kn": 14, "gust_kn": 19, "wind_dir_deg": 220, "swell_m": 0.6, "current_kn": 0.8, "visibility_nm": 8},
                            berth=jetty, source="demo", label=L("Jetty weather station (demo)", "Station météo de l'appontement (démo)"),
                            observed_at=now - timedelta(minutes=20))
    if sts_area is not None:
        # the swell is above the limit of the STS area: the board says so (no vessel is alongside there, nobody is alerted)
        planning.record_weather(port, values={"wind_kn": 21, "gust_kn": 27, "wind_dir_deg": 230, "swell_m": 2.3, "visibility_nm": 6}, berth=sts_area,
                                source="demo", label=L("STS support vessel (demo)", "Navire de soutien STS (démo)"), observed_at=now - timedelta(minutes=35))
    planning.log(cap, category="EVENT", call_reference=a.reference,
                 text=L("Discharge resumed after a shore tank change. No remark from the terminal.",
                        "Reprise du déchargement après changement de bac. Pas de remarque du terminal."))
    planning.log(cap, category="INFO", text=L("Tug Volta in dry dock until the end of the week: two tugs available.",
                                              "Remorqueur Volta en cale sèche jusqu'à la fin de la semaine : deux remorqueurs disponibles."))
    planning.log(cap, category="HANDOVER", text=L(
        "One vessel discharging at the jetty. MT GULF DEMO is heard at anchor in the roads with no arrival recorded: the agency has been reminded. "
        "Fender works planned next week.",
        "Un navire en déchargement à l'appontement. MT GULF DEMO est entendu au mouillage sans arrivée enregistrée : l'agence est relancée. "
        "Travaux de défenses prévus la semaine prochaine."))

    # ---------------------------------------------------------------------------------------- certificates, screening, inspection
    def cert(actor, vessel, kind, number, issued_by, issued, expires):
        compliance.record_certificate(actor, vessel, kind=kind, number=number, issued_by=issued_by, issued_on=today - timedelta(days=issued),
                                      expires_on=today + timedelta(days=expires))

    v_a, v_e = a.vessel, e.vessel
    for kind, number, by, issued, expires in (
            ("REGISTRY", "LBR-2012-4471", "Liberia Maritime Authority", 1400, 420), ("CLASS", "DNV-88213", "DNV", 900, 925),
            ("LOADLINE", "LL-88213", "DNV", 900, 925), ("SAFCON", "SC-88213", "DNV", 900, 925), ("SAFEQ", "SE-88213", "DNV", 500, 230),
            ("SAFRADIO", "SR-88213", "DNV", 300, 65), ("SMC", "SMC-5521", "DNV", 800, 1025), ("ISSC", "ISSC-5521", "Liberia Maritime Authority", 800, 1025),
            ("IOPP", "IOPP-88213", "DNV", 900, 925), ("PANDI", "COE-2026-0193", "West of England P&I", 270, 95),
            # the blue card runs out before the planned departure: said on the call, to the agency and the harbour master
            ("CLC", "CLC-2025-7781", "Liberia Maritime Authority", 365, 0)):
        cert(agent, v_a, kind, number, by, issued, expires)
    agent_e = on(e, "agency")
    for kind, number, by, issued, expires in (("REGISTRY", "PAN-2011-0932", "Panama Maritime Authority", 1500, 300), ("CLASS", "NK-447120", "ClassNK", 700, 1100),
                                              ("SMC", "SMC-9930", "ClassNK", 700, 1100), ("PANDI", "COE-2026-5512", "Gard", 250, 115)):
        cert(agent_e, v_e, kind, number, by, issued, expires)
    compliance.record_certificate(agent_e, v_e, kind="SAFRADIO", number="SR-447120", issued_by="ClassNK", issued_on=today - timedelta(days=370),
                                  expires_on=today - timedelta(days=5))  # expired: to renew before she berths
    compliance.watch_certificates(now)

    sanctions = compliance.create_list(cap, name=L("Sanctions list — extract (demo)", "Liste de sanctions — extrait (démo)"), kind="SANCTIONS",
                                       source=L("Fictitious entries for the demonstration", "Entrées fictives pour la démonstration"))
    kara = next((v for v in vessels if v.imo == "9999943"), None)
    rows = [{"imo": "9000015", "name": "MT PHANTOM DEMO", "company": "Shadow Shipping Ltd (demo)", "reason": L("Designated vessel", "Navire désigné"),
             "reference": "DEMO-2026-014", "listed_on": "2026-03-12"},
            {"imo": "9000027", "name": "MV NIGHT RUNNER DEMO", "company": "Dark Fleet Co (demo)", "reason": L("AIS manipulation", "Manipulation de l'AIS"),
             "reference": "DEMO-2026-031", "listed_on": "2026-06-02"}]
    if kara is not None:  # a namesake: the harbour master reviews the hit and sets it aside or confirms it
        rows.append({"name": kara.name, "company": "Kara Navigation SA (demo)", "reason": L("Same name as a designated vessel — to be checked", "Homonyme d'un navire désigné — à vérifier"),
                     "reference": "DEMO-2026-044", "listed_on": "2026-09-18"})
    compliance.add_entries(cap, sanctions, rows)
    not_received = compliance.create_list(port_actor(user_of("terminal")), name=L("Vessels not received at the oil terminal (demo)",
                                                                                 "Navires non reçus au terminal pétrolier (démo)"), kind="EXCLUSION", own=True)
    compliance.add_entries(port_actor(user_of("terminal")), not_received, [
        {"imo": "9000039", "name": "MT RUSTY DEMO", "reason": L("Manifold arrangement unsafe, 2025 inspection", "Collecteur non conforme, inspection de 2025"),
         "listed_on": "2025-10-07"}])
    compliance.record_inspection(cap, a, kind="PSC", authority=L("Port State Control (demo)", "Contrôle par l'État du port (démo)"), inspector="Insp. S. Bangura",
                                 outcome="DEFICIENCY", deficiencies=2, started_at=now - timedelta(hours=7), ended_at=now - timedelta(hours=5),
                                 findings=L("1. Emergency fire pump: pressure gauge unreadable. 2. Oil record book: two entries not signed by the master.",
                                            "1. Pompe incendie de secours : manomètre illisible. 2. Registre des hydrocarbures : deux inscriptions non signées par le capitaine."),
                                 actions=L("To be rectified before departure; no detention.", "À rectifier avant le départ ; pas de retenue."))

    # ---------------------------------------------------------------------------------------- the terminal: own checks, parcels
    ter = port_actor(user_of("terminal"))
    terminal.save_check(ter, text_en="Shore emergency shutdown tested with the vessel before the transfer", text_fr="Arrêt d'urgence terre essayé avec le navire avant le transfert",
                        side="BOTH")
    terminal.save_check(ter, text_en="Maximum pressure agreed at the shore manifold (bar)", text_fr="Pression maximale convenue au collecteur terre (bar)",
                        side="SHORE", is_value=True)
    terminal.save_check(ter, text_en="Jetty round: hoses, loading arms and drip trays checked", text_fr="Ronde du poste : flexibles, bras et égouttures contrôlés",
                        side="SHORE", repetitive=True)
    terminal.save_check(ter, text_en="Receiving tank gauged and lined up, valves sealed", text_fr="Bac de réception jaugé et aligné, vannes plombées", side="SHORE")
    terminal.save_parcel(agent, a, product="Gasoil 10 ppm", quantity="20000", unit="MT", shipper=L("Trader (demo)", "Négociant (démo)"),
                         consignee=orgs["terminal"].name, bl_number="DEMO-GO-01", bl_quantity="20000", stowage="1P 1S 2P 2S 3P 3S")
    terminal.save_parcel(agent, a, product="Gasoil 10 ppm", quantity="12000", unit="MT", shipper=L("Trader (demo)", "Négociant (démo)"),
                         consignee=orgs["receiver"].name, bl_number="DEMO-GO-02", bl_quantity="12000", stowage="4P 4S 5P 5S")

    # ---------------------------------------------------------------------------------------- occasional requests (EXG-M-07)
    hull = req_svc.create_request(a, agent, "UNDERWATER_WORKS", {
        "works": L("Hull and propeller inspection by divers before departure", "Inspection de la coque et de l'hélice par plongeurs avant le départ"),
        "contractor": L("Subsea Services (demo)", "Travaux sous-marins (démo)"), "divers": 3,
        "dive_plan": L("Two divers in the water, one standby, rescue boat alongside", "Deux plongeurs à l'eau, un en attente, vedette de secours le long du bord"),
        "window_from": (now + timedelta(hours=20)).isoformat(), "duration_h": 3, "isolation": True, "terminal_agreement": True})
    access = req_svc.create_request(a, agent, "ACCESS", {
        "persons": L("J. Kamara, radar technician, Radio Marine (demo), passport P0000000\nM. Sesay, assistant, Radio Marine (demo), ID card 000000",
                     "J. Kamara, technicien radar, Radio Marine (démo), passeport P0000000\nM. Sesay, assistant, Radio Marine (démo), carte d'identité 000000"),
        "purpose": L("Repair of the X-band radar", "Réparation du radar bande X"), "date_from": (now + timedelta(hours=2)).isoformat(),
        "date_to": (now + timedelta(hours=26)).isoformat(), "vehicles": L("Service van, registration DEMO-123", "Fourgon de service, immatriculation DEMO-123")})
    req_svc.decide_request(access, on(a, "security"), RequestStatus.APPROVED)

    # ---------------------------------------------------------------------------------------- port safety: incidents and activities
    kind, mooring = incidents.report(on(a, "terminal"), category="MOORING", severity="MARINE_INCIDENT", occurred_at=now - timedelta(minutes=50), call_id=a.pk,
                                     berth_id=jetty.pk, location=jetty.code,
                                     title=L("Aft spring line parted in a squall", "Rupture de la garde arrière dans un grain"),
                                     description=L("The aft spring parted during a squall (gusts 38 kn). Transfer stopped by the terminal, vessel held by the remaining "
                                                   "lines, second spring passed a quarter of an hour later. No injury, no spill.",
                                                   "La garde arrière a cassé pendant un grain (rafales 38 nd). Transfert arrêté par le terminal, navire tenu par les "
                                                   "autres amarres, seconde garde passée un quart d'heure plus tard. Pas de blessé, pas de déversement."))
    incidents.acknowledge(cap, mooring)
    incidents.add_action(cap, incident=mooring, description=L("Inspect and renew the mooring lines of the jetty; record their certificates",
                                                              "Inspecter et renouveler les amarres de l'appontement ; consigner leurs certificats"),
                         due_date=today + timedelta(days=10), owner_org_id=orgs["terminal"].pk)
    kind, sheen = incidents.report(on(a, "terminal"), category="POLLUTION", severity="NEAR_MISS", occurred_at=now - timedelta(days=18), berth_id=jetty.pk, location=jetty.code,
                                   vessel_label="MT HARMATTAN DEMO", title=L("Drip at a hose flange during disconnection", "Égoutture à une bride de flexible au débranchement"),
                                   description=L("About two litres fell in the drip tray; nothing reached the water. Flange gasket replaced.",
                                                 "Environ deux litres recueillis dans le bac d'égouttures ; rien n'a atteint l'eau. Joint de bride remplacé."))
    incidents.acknowledge(cap, sheen)
    action = incidents.add_action(cap, incident=sheen, description=L("Blank every hose before it is lifted; add the step to the disconnection procedure",
                                                                     "Obturer chaque flexible avant de le lever ; ajouter l'étape à la procédure de débranchement"),
                                  due_date=today + timedelta(days=2), owner_org_id=orgs["terminal"].pk, kind="PREVENTIVE")
    incidents.finish_action(port_actor(user_of("terminal")), action, note=L("Procedure TER-OPS-07 revised and briefed to the three shifts.",
                                                                           "Procédure TER-OPS-07 révisée et présentée aux trois équipes."))
    incidents.close(cap, sheen, root_cause=L("Hose lifted before it was drained and blanked.", "Flexible levé avant vidange et obturation."),
                    lessons=L("A near miss reported at once costs nothing; the same drip unreported becomes a spill the next time.",
                              "Un presque-accident déclaré tout de suite ne coûte rien ; la même égoutture tue, la fois suivante, devient un déversement."))
    activities.ensure_types(port)
    types = {t.code: t for t in ActivityType.objects.filter(port=port)}
    spill = activities.schedule(cap, type_id=types["EX_OPRC"].pk, title=L("Boom deployment at the jetty", "Déploiement du barrage à l'appontement"),
                                starts_at=now + timedelta(hours=1), location=jetty.code,
                                objectives=L("Deploy 200 m of boom around a vessel alongside in less than 45 minutes.",
                                             "Déployer 200 m de barrage autour d'un navire à poste en moins de 45 minutes."),
                                scenario=L("Hose rupture at the manifold, 2 m³ of gasoil in the water, ebb tide.",
                                           "Rupture de flexible au collecteur, 2 m³ de gasoil à l'eau, marée descendante."))
    activities.convene(cap, spill)
    # the exercise took place twelve days ago: the demonstration moves its date back, then records it as held
    held = now - timedelta(days=12)
    PortActivity.objects.filter(pk=spill.pk).update(starts_at=held, ends_at=held + timedelta(hours=2))
    spill.refresh_from_db()
    present = [{"org": orgs[key].name, "name": name, "present": came} for key, name, came in (
        ("authority", L("Harbour master officer", "Officier de port"), True), ("terminal", L("Shift supervisor", "Chef de quart"), True),
        ("marine", L("Work boat crew", "Équipage de l'embarcation de travail"), True), ("waste", L("Duty manager", "Responsable d'astreinte"), False))]
    activities.record_held(cap, spill, held_at=held, attendance=present,
                           summary=L("Boom in place in 52 minutes: 7 minutes over the objective.", "Barrage en place en 52 minutes : 7 minutes au-delà de l'objectif."),
                           minutes=L("Launch delayed by a flat battery on the work boat. Communication with the terminal control room good.",
                                     "Mise à l'eau retardée par une batterie à plat sur l'embarcation de travail. Bonne communication avec la salle de contrôle du terminal."),
                           scores={"0": 3, "1": 3, "2": 1, "3": 3, "4": 2, "5": 3})
    incidents.add_action(cap, activity=spill, description=L("Weekly start test of the work boat, recorded in the watch log", "Essai hebdomadaire de démarrage de l'embarcation de travail, consigné dans la main courante"),
                         due_date=today + timedelta(days=14), owner_org_id=orgs["authority"].pk, kind="CORRECTIVE")
    meeting = activities.schedule(cap, type_id=types["MT_PORT_COMMUNITY"].pk, title=L("Port community meeting — 4th quarter", "Réunion de la communauté portuaire — 4e trimestre"),
                                  starts_at=now + timedelta(days=6), location=L("Harbour master's office, meeting room", "Capitainerie, salle de réunion"))
    activities.convene(cap, meeting)
    activities.schedule(port_actor(user_of("security")).with_strong_auth(), type_id=types["EX_PFSP_DRILL"].pk,
                        title=L("Access control drill at the main gate", "Exercice de contrôle d'accès à l'entrée principale"), starts_at=now + timedelta(days=20))

    # ---------------------------------------------------------------------------------------- a kept report, a subscription
    params = reports.parse_params(port, {"day": today.isoformat()})
    reporting.archive(cap, reports.build("RPT_DAILY", cap, params), params)
    reporting.subscribe(user_of("authority", "DIR"), "RPT_ACTIVITY", frequency="MONTHLY", hour=6, params=reports.parse_params(port, {}))
    notes.append(f"1.9 — port account open on {a.reference}, requested arrival on {e.reference}, anchorage on {b.reference}; "
                 f"underwater works request {hull.reference} waits for the harbour master; one screening hit to review.")
    assert PortCall.objects.filter(pk=a.pk).exists()
    return notes
