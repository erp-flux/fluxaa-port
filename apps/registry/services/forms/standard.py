"""The fourteen reference forms of the ship/shore interface, the formalities and the services: NOR, time sheet,
ISGOTT ship/shore safety checklist, pre-transfer agreement, ullage report, hose record, letter of protest, FAL
forms, declaration of security, maritime declaration of health, advance waste notification, STS checklists, pilot
card, bunker delivery note. Pre-filled from the registry, completed and signed on paper, filed back as versions."""
from __future__ import annotations

from decimal import Decimal

from ...labels import stop_side_paper
from ...models import PortCall
from ..reports import interruptions, time_sheet
from . import calc
from .core import (
    YES_NO,
    Col,
    F,
    Form,
    _m,
    _mt,
    _operation,
    _party,
    _register,
    _where,
    checklist,
    dt,
    fields,
    table,
    text,
)

# ------------------------------------------------------------------------------------------------ lists (v1.10)
# What the on-line form offers in a list: (code kept, French, English). A closed list is a choice; an open one only
# suggests — the person writes what the list does not hold.
SIDES = [("SHIP", "navire", "ship"), ("SHORE", "terre", "shore"), ("THIRD", "tiers", "third party"), ("WEATHER", "météo", "weather")]
NOR_ANSWERS = [("ACCEPTED", "acceptée", "accepted"), ("RESERVE", "acceptée sous réserve", "accepted under reserve"),
               ("REJECTED", "refusée", "rejected"), ("RECEIVED", "reçue, sans acceptation", "received, not accepted")]
GAUGING_KINDS = [("INITIAL", "jaugeage initial", "initial gauging"), ("FINAL", "jaugeage final", "final gauging"),
                 ("OBQ", "OBQ — quantité à bord avant chargement", "OBQ — on-board quantity before loading"),
                 ("ROB", "ROB — reste à bord après déchargement", "ROB — remaining on board after discharge")]
GAUGING_METHODS = [("UTI", "ruban UTI (creux, température, interface)", "UTI tape (ullage, temperature, interface)"),
                   ("TAPE", "ruban de jauge et pâte à eau", "gauging tape and water-finding paste"),
                   ("RADAR", "jaugeur radar du navire", "ship's radar gauges"), ("ATG", "téléjaugeage du bac (ATG)", "automatic tank gauging (ATG)"),
                   ("METER", "compteur", "flow meter")]
# The tables of the volume correction factor the gauging reports may compute with (ASTM D1250-80 / API MPMS 11.1):
# nothing is computed until the issuer names the table — a crude oil is not corrected like a gas oil.
VCF_TABLES = [("54B", "table 54B — produits raffinés (essences, kérosènes, gazoles, fiouls)", "table 54B — refined products (gasolines, kerosenes, gas oils, fuel oils)"),
              ("54A", "table 54A — pétroles bruts", "table 54A — crude oils")]
CONNECTION_TYPES = [("HOSE", "flexibles", "hoses"), ("ARM", "bras de chargement", "loading arms"), ("BOTH", "flexibles et bras", "hoses and arms")]
ACTIVITIES = [(str(code), fr, en) for code, (fr, en) in enumerate([
    ("Libre pratique accordée", "Free pratique granted"), ("Formalités douane et immigration", "Customs and immigration formalities"),
    ("Attente de poste", "Waiting for berth"), ("Attente de marée", "Waiting for tide"), ("Attente pilote / remorqueurs", "Waiting for pilot / tugs"),
    ("Inspection des citernes / cales", "Tank / hold inspection"), ("Jaugeage initial", "Initial gauging"), ("Échantillonnage", "Sampling"),
    ("Attente des résultats d'analyse", "Awaiting analysis results"), ("Jaugeage final", "Final gauging"),
    ("Ballastage / déballastage", "Ballasting / deballasting"), ("Assèchement / stripping", "Stripping"), ("Soufflage des lignes", "Line blowing"),
    ("Changement de poste (shifting)", "Shifting"), ("Soutage", "Bunkering"), ("Avitaillement / relève d'équipage", "Stores / crew change"),
    ("Mauvais temps", "Bad weather"), ("Calcul et signature des documents", "Documents calculation and signature"),
])]
PROTEST_SUBJECTS = [(str(code), fr, en) for code, (fr, en) in enumerate([
    ("Retard à l'accostage — attente de poste", "Berthing delay — waiting for berth"),
    ("Arrêt des opérations", "Stoppage of the operations"), ("Débit de pompage insuffisant", "Slow pumping rate"),
    ("Écart de quantité bord / terre", "Ship / shore quantity difference"), ("Manquant au déchargement", "Short outturn"),
    ("Qualité hors spécification", "Off-specification quality"), ("Eau libre constatée", "Free water found"),
    ("Refus de signer ou signature sous réserve", "Refusal to sign or signature under reserve"),
    ("Documents non remis à bord", "Documents not delivered on board"), ("Pression au collecteur limitée", "Restricted manifold pressure"),
    ("Avarie ou dommage constaté", "Damage observed"), ("Retard au départ", "Delay on departure"),
])]


def _minutes(delta) -> int:
    return int(round(delta.total_seconds() / 60))


def _hours_of(minutes: int) -> Decimal:
    return Decimal(minutes) / Decimal(60)


def _cause_choices(call: PortCall) -> list:
    from ...models import InterruptionCause

    return [(c.code, c.label_fr, c.label_en) for c in InterruptionCause.objects.filter(port=call.port, is_active=True).order_by("order", "code")]


def build_nor(call: PortCall) -> list[dict]:
    arrival = _m(call, "ARRIVAL")
    nor = _m(call, "NOR_TENDERED")
    loading = any(code in call.template_codes for code in ("M2", "MB2"))
    op = _operation(call)
    op_fr, op_en = ("chargement", "loading") if loading else ("déchargement", "discharge")
    return [
        fields(("Navire et escale", "Vessel and call"), [
            F("Navire", "Vessel", f"{call.vessel.name} — IMO {call.vessel.imo}", source="Vessel.name, Vessel.imo"),
            F("Pavillon", "Flag", call.vessel.flag or None, source="Vessel.flag"),
            F("Voyage", "Voyage", call.voyage_number or None, source="PortCall.voyage_number"),
            F("Port", "Port", f"{call.port.name} ({call.port.code})", source="Port.name, Port.code"),
            F("Poste / zone", "Berth / area", _where(call), source="PortCall.berth ou CallStage.berth_kind de l'étape en cours"),
            F("Produit", "Product", call.product or None, source="PortCall.product"),
            F("Quantité nominée", "Nominated quantity", f"{call.quantity} {call.quantity_unit}" if call.quantity else None, source="PortCall.quantity, PortCall.quantity_unit"),
            F("Opération", "Operation", op, source="PortCall.template_codes (M2 = chargement, sinon déchargement)"),
        ]),
        fields(("Heures", "Times"), [
            F("Arrivée à la limite du port (ATA)", "Arrival at the port limit (ATA)", dt(arrival.declared_at) if arrival else dt(call.ata), source="jalon ARRIVAL.declared_at, sinon PortCall.ata"),
            F("Mouillage", "Anchored", _mt(call, "ANCHORED"), source="jalon ANCHORED.declared_at"),
            F("NOR remise le", "NOR tendered on", dt(nor.declared_at) if nor else dt(call.nor_at), source="jalon NOR_TENDERED.declared_at, sinon PortCall.nor_at"),
            F("Remise par", "Tendered by", nor.emitter_label if nor else None, source="jalon NOR_TENDERED.emitter_label"),
            F("Destinataires", "Addressed to", ", ".join(filter(None, [_party(call, "TER"), _party(call, "COM")])) or None, wide=True, source="CallParty TER et COM actives (Organization.name)"),
        ]),
        text(("Déclaration", "Statement"), name="statement", paragraphs=[
            ("Je soussigné, capitaine du navire ci-dessus, vous informe que le navire est arrivé au port et se trouve, à tous égards, "
             "prêt à commencer les opérations de " + op_fr + " conformément aux termes de la charte-partie.",
             "I, the undersigned master of the above vessel, hereby give notice that the vessel has arrived at the port and is in "
             "all respects ready to commence " + op_en + " in accordance with the terms of the charter-party."),
            ("Le temps de planche court conformément à la charte-partie. Heure de réception et observations du destinataire ci-dessous.",
             "Laytime counts in accordance with the charter-party. Time of receipt and the recipient's remarks below."),
        ]),
        fields(("Accusé de réception", "Acknowledgement of receipt"), [
            F("Reçue le (date, heure)", "Received on (date, time)", kind="datetime"),
            F("Acceptée / acceptée sous réserve", "Accepted / accepted under reserve", kind="choice", choices=NOR_ANSWERS),
            F("Observations", "Remarks", wide=True),
        ]),
    ]


def _h(delta) -> str | None:
    """Hours and minutes of a duration, as the time sheets write them (h:mm)."""
    if delta is None:
        return None
    minutes = int(round(delta.total_seconds() / 60))
    return f"{minutes // 60}:{minutes % 60:02d}"


def _party_kind(call: PortCall, role: str, kinds: tuple[str, ...]) -> str | None:
    """The organisation holding *role* whose kind is one of *kinds* (the trader, the supercargo…), else none."""
    for party in call.parties.filter(role=role, revoked_at__isnull=True).select_related("organization"):
        if party.organization.kind in kinds:
            return party.organization.name
    return None


def _products(call: PortCall) -> list[str]:
    seen = []
    for name in [m.product for m in call.measurements.all()] + [call.product]:
        if name and name not in seen:
            seen.append(name)
    return seen[:3] or [""]


def _figure(call: PortCall, product: str, kind: str, party: str):
    for m in call.measurements.filter(kind=kind).order_by("-created_at"):
        if product and m.product and m.product != product:
            continue
        value = m.current_values().get(party)
        if value is not None:
            return value.value, m.unit
    return None, None


def build_time_sheet(call: PortCall) -> list[dict]:
    """The vessel time sheet of the demurrage analysis, in the structure of the terminal time sheets (FLX-CDC-002
    v1.4, EXG-Q-02): general information, standard activities from/to/elapsed, non-standard activities and
    stoppages with the delay counted and its attribution, quantities and performance per product, time summary,
    exclusions and remarks, four signatures. Every time comes from the contradictory registry."""
    sheet = time_sheet(call)
    nor = _m(call, "NOR_TENDERED")
    nor_received = None
    if nor is not None:
        received = nor.signatures.filter(role="TER", state="COUNTERSIGNED").order_by("at").first()
        nor_received = dt(received.at) if received else None
    arrival = _m(call, "ARRIVAL")
    products = _products(call)
    general = fields(("A · Informations générales", "A · General information"), [
        F("Navire", "Vessel", call.vessel.name, source="Vessel.name"), F("Pavillon", "Flag", call.vessel.flag or None, source="Vessel.flag"),
        F("Numéro OMI", "IMO number", call.vessel.imo, source="Vessel.imo"), F("Poste", "Berth", _where(call), source="PortCall.berth ou CallStage.berth_kind"),
        F("Fin de traversée (E.O.S.P.)", "E.O. sea passage", dt(arrival.declared_at) if arrival else dt(call.ata), source="jalon ARRIVAL.declared_at, sinon PortCall.ata"),
        F("NOR remise", "N.O.R. tendered", dt(nor.declared_at) if nor else dt(call.nor_at), source="jalon NOR_TENDERED.declared_at"),
        F("NOR reçue", "N.O.R. received", nor_received, source="contresignature TER du jalon NOR_TENDERED (MilestoneSignature.at)"),
        F("Négociant (trader)", "Trader", _party_kind(call, "COM", ("TRADER", "CHARTERER", "SHIPPER", "RECEIVER")) or _party(call, "COM"), source="CallParty COM (kind TRADER / CHARTERER / SHIPPER / RECEIVER)"),
        F("Agent", "Agent", str(call.agency), source="PortCall.agency"), F("Inspecteur", "Surveyor", _party(call, "INS"), source="CallParty INS active"),
        F("Subrécargue", "Supercargo", _party_kind(call, "COM", ("SUPERCARGO", "SUPERINTENDENT")), source="CallParty COM (kind SUPERCARGO / SUPERINTENDENT)"),
        F("Déplacement (t)", "Displacement (t)", kind="number"), F("Tirant d'eau à l'arrivée (m)", "Draft — arrival (m)", kind="number"),
        F("Tirant d'eau au départ (m)", "Draft — departure (m)", kind="number"),
        F("Produit 1", "Product 1", products[0] or None, source="Measurement.product, sinon PortCall.product"),
        F("Produit 2", "Product 2", products[1] if len(products) > 1 else None, source="Measurement.product"),
        F("Produit 3", "Product 3", products[2] if len(products) > 2 else None, source="Measurement.product"),
        F("Opération", "Operation", _operation(call), source="PortCall.template_codes"),
        F("Port en lourd (t)", "Deadweight (t)", str(call.vessel.dwt) if call.vessel.dwt else None, source="Vessel.dwt"),
        F("Temps de pompage prévu (h)", "Planned pump time (h)", str(call.planned_pump_hours) if call.planned_pump_hours is not None else None, source="PortCall.planned_pump_hours"),
        F("Référence du lot", "Batch reference", call.batch_reference or None, source="PortCall.batch_reference"),
    ])
    activities = [
        ("Pilote à bord (arrivée)", "Pilot on board (arrival)", "PILOT_ON_BOARD_ARR", "FIRST_LINE"),
        ("Mouillage", "Anchored", "ANCHORED", "ANCHOR_AWEIGH"),
        ("Amarrage", "Mooring", "FIRST_LINE", "ALL_FAST"),
        ("Réunion de sécurité navire / terre", "Ship / shore safety meeting", "PRE_TRANSFER_MEETING", "SSSCL_SIGNED"),
        ("Raccordement des bras ou flexibles", "Arm or hose connection", "ESD_TEST", "HOSES_CONNECTED"),
        ("Chargement / déchargement / manutention", "Loading / unloading / cargo operations", ("TRANSFER_START", "STS_TRANSFER_START", "CARGO_OPS_START"), ("TRANSFER_END", "STS_TRANSFER_END", "CARGO_OPS_END")),
        ("Débranchement", "Disconnecting", "LINES_DRAINED", "HOSES_DISCONNECTED"),
        ("Documents à bord et signés", "Documents on board and signed", "DOCUMENTS_SIGNED", None),
        ("Pilote à bord (départ)", "Pilot on board (departure)", "PILOT_ON_BOARD_DEP", "LAST_LINE"),
        ("Désamarrage", "Unmooring", "LAST_LINE", "DEPARTED"),
    ]
    rows = []
    for n, (fr, en, start_codes, end_codes) in enumerate(activities, start=1):
        start_m = next((m for code in (start_codes if isinstance(start_codes, tuple) else (start_codes,)) if (m := _m(call, code))), None)
        end_m = next((m for code in (end_codes if isinstance(end_codes, tuple) else (end_codes,)) if (m := _m(call, code))), None) if end_codes else None
        elapsed = _h(end_m.declared_at - start_m.declared_at) if start_m and end_m and end_m.declared_at >= start_m.declared_at else None
        remarks = []
        for m in (start_m, end_m):
            if m is not None:
                states = ", ".join(f"{sg.role}: {sg.get_state_display()}" for sg in m.signatures.all())
                remarks.append(f"{m.type.code} {m.emitter_label}" + (f" — {states}" if states else ""))
        rows.append([str(n), dt(start_m.declared_at) if start_m else None, dt(end_m.declared_at) if end_m else None, elapsed,
                     f"{fr} / {en}", " ; ".join(remarks) or None])
    all_fast, last_line = _m(call, "ALL_FAST") or _m(call, "STS_ALONGSIDE"), _m(call, "LAST_LINE") or _m(call, "STS_SEPARATED")
    alongside = (last_line.declared_at - all_fast.declared_at) if all_fast and last_line else None
    stops = interruptions(call)
    stop_rows = []
    # the totals of the registry, counted like the document counts them (v1.10): on the hours and minutes printed
    # in the rows — the computations of the on-line form then find the same figures, to the minute
    counted_minutes = shore_minutes = 0
    for n, row in enumerate(stops, start=1):
        duration = (row["end"].declared_at - row["start"].declared_at) if row["end"] else None
        counted = _h(duration) if duration is not None and row["established"] else None
        if duration is not None and row["established"]:
            counted_minutes += _minutes(duration)
            if row["attribution"] == "SHORE":
                shore_minutes += _minutes(duration)
        description = (f"{row['cause'].label_fr} / {row['cause'].label_en}" if row["cause"] else "—")
        if row["start"].cause_reason:
            description += f" — {row['start'].cause_reason}"
        description += f" ({row['start'].emitter_label}" + ("" if row["established"] else " ; contestée ou tacite / contested or tacit") + ")"
        stop_rows.append([str(n), dt(row["start"].declared_at), dt(row["end"].declared_at) if row["end"] else None, _h(duration),
                          counted, stop_side_paper(row["attribution"]), description])
    counted_total, counted_shore = _hours_of(counted_minutes), _hours_of(shore_minutes)
    t0, t1 = call.t0, call.t1
    gross = (t1.replace(second=0, microsecond=0) - t0.replace(second=0, microsecond=0)) if t0 and t1 else None
    net_h = (_hours_of(_minutes(gross)) - counted_total) if gross is not None else None
    from ..measurements import pumping_summary

    pumping = pumping_summary(call)
    pressure = pumping["SHORE"]["average_pressure_bar"] or pumping["SHIP"]["average_pressure_bar"]
    perf_rows = []
    for product in products:
        bl, unit = _figure(call, product, "BL", "SHIP")
        if bl is None:
            bl, unit = _figure(call, product, "BL", "SHORE")
        ship, unit_s = _figure(call, product, "FINAL", "SHIP")
        shore, unit_t = _figure(call, product, "FINAL", "SHORE")
        quantity = shore if shore is not None else ship
        average = (quantity / net_h).quantize(Decimal("0.1")) if quantity is not None and net_h and net_h > 0 else None
        required = (quantity / call.planned_pump_hours).quantize(Decimal("0.1")) if quantity is not None and call.planned_pump_hours else None
        perf_rows.append([product or "—", f"{bl} {unit}" if bl is not None else None, f"{ship} {unit_s}" if ship is not None else None,
                          f"{shore} {unit_t}" if shore is not None else None,
                          f"{average} {unit_t or unit_s or ''}/h".strip() if average is not None else None,
                          f"{required} {unit_t or unit_s or ''}/h".strip() if required is not None else None,
                          f"{pressure} bar" if pressure is not None else None])
    return [
        general,
        table(("B · Activités standard", "B · Standard activities"),
              [Col("N°", "No.", name="n", kind="number", decimals=0, calc="add(ifblank(prev.n, 0), 1)", always=True),
               Col("Du", "From", name="start", kind="datetime"), Col("Au", "To", name="end", kind="datetime"),
               Col("Durée", "Elapsed", name="elapsed", kind="duration", calc="elapsed(start, end)"),
               Col("Opération", "Operation", kind="choice", open=True, choices=ACTIVITIES), ("Observations", "Comments / remarks")],
              rows, name="activities", model=False, footer=[["", None, None, _h(alongside), "Temps total à quai / Total time alongside", "ALL_FAST → LAST_LINE"]],
              source="jalons du registre (declared_at, emitter_label) et contresignatures ; durée = au − du, calculée pour les lignes ajoutées",
              note=("Les activités standard viennent du registre. Une activité ajoutée par l'émetteur (inspection, échantillonnage, attente…) prend la suite, numérotée et sa durée calculée ; elle est marquée sur le document comme absente du registre.",
                    "The standard activities come from the registry. An activity added by the issuer (inspection, sampling, waiting…) follows them, numbered and its duration computed; the document marks it as absent from the registry.")),
        table(("C · Activités non standard et arrêts", "C · Non-standard activities and stoppages"),
              [Col("N°", "No.", name="n", kind="number", decimals=0, calc="add(ifblank(prev.n, 0), 1)", always=True),
               Col("Du", "From", name="start", kind="datetime"), Col("Au", "To", name="end", kind="datetime"),
               Col("Durée", "Elapsed", name="elapsed", kind="duration", calc="elapsed(start, end)", total="sum"),
               Col("Retard compté", "Delay counted", name="counted", kind="duration", total="sum"),
               Col("Imputable à", "Attributable to", name="side", kind="choice", choices=SIDES),
               Col("Description", "Description", kind="choice", open=True, choices=_cause_choices(call))],
              stop_rows, blank_rows=2, name="stops", order_by="start", fed=True, model=False,
              source="reports.interruptions : jalons INTERRUPTION_START/END, InterruptionCause.attributable_to ; retard compté = durée des interruptions à cause établie contradictoirement ; durée et totaux calculés",
              note=("Le retard compté est pré-rempli pour les interruptions dont la cause est établie contradictoirement ; une interruption contestée ou tacite est laissée à l'appréciation des signataires. Les lignes suivent l'ordre des heures ; la durée et les totaux sont calculés.",
                    "The delay counted is pre-filled for the stoppages whose cause is established contradictorily; a contested or tacit stoppage is left to the signatories. The rows follow the order of the times; the duration and the totals are computed.")),
        table(("D · Quantités et performance", "D · Quantities and performance"),
              [("Produit", "Product"), ("Quantité B/L", "B/L quantity"), ("Quantité bord", "Ship quantity"), ("Quantité terre", "Shore quantity"),
               ("Débit moyen", "Average rate"), ("Débit requis", "Required rate"), ("Pression moyenne", "Average pressure")],
              perf_rows, source="Measurement BL / FINAL (valeurs bord et terre), débit moyen = quantité terre ÷ temps net, débit requis = quantité ÷ temps de pompage prévu, pression = journal de pompage"),
        fields(("E · Récapitulatif des temps", "E · Time summary"), [
            F("Début de l'opération", "Operation started", dt(t0), source="PortCall.t0", name="t0", kind="datetime"),
            F("Fin de l'opération", "Operation completed", dt(t1), source="PortCall.t1", name="t1", kind="datetime"),
            F("Temps total à quai", "Total time alongside", _h(alongside), source="ALL_FAST → LAST_LINE"),
            F("Total des retards comptés (h)", "Total delays counted (h)", calc.fmt(counted_total, "number", 2), source="section C : somme des retards comptés",
              name="counted", kind="number", decimals=2, calc="ifblank(hours(sum(stops.counted)), 0)"),
            F("dont imputables à terre (h)", "of which attributable to shore (h)", calc.fmt(counted_shore, "number", 2), source="section C : retards comptés imputables à terre",
              kind="number", decimals=2, calc="ifblank(hours(sumif(stops.counted, stops.side, 'SHORE')), 0)"),
            F("Temps net d'opération (h)", "Total net operating time (h)", calc.fmt(net_h, "number", 2) if net_h is not None else None, source="(fin − début de l'opération) − retards comptés",
              kind="number", decimals=2, calc="sub(hours(elapsed(t0, t1)), counted)"),
            F("Temps de pompage prévu (h)", "Planned pump time (h)", str(call.planned_pump_hours) if call.planned_pump_hours is not None else None, source="PortCall.planned_pump_hours"),
            F("Attente en rade", "Waiting at anchorage", f"{sheet['waiting_h']:.2f} h" if sheet.get("waiting_h") is not None else None, source="reports.time_sheet : ATB − ATA"),
            F("Validité de l'annonce (facturation)", "Validity of the announcement (billing)",
              f"{call.validity_days} j — du {call.created_at:%d/%m/%Y} au {call.valid_until:%d/%m/%Y %H:%M} UTC" if call.valid_until else None,
              source="PortCall.validity_days, created_at, valid_until"),
            F("Dépassement de la validité (h)", "Overrun of the validity (h)", str(call.billing_basis()["overrun_hours"]) if call.billing_basis()["overrun_hours"] else None, source="PortCall.billing_basis()"),
            F("Temps de planche utilisé — selon charte-partie", "Laytime used — per charter-party"),
        ], note=("Le décompte du temps de planche et des surestaries suit la charte-partie et les BIMCO Laytime Definitions for Charter Parties 2013 ; la plateforme fournit les heures contradictoires, jamais le décompte.",
                 "Laytime and demurrage follow the charter-party and the BIMCO Laytime Definitions for Charter Parties 2013; the platform supplies the contradictory times, never the count.")),
        fields(("F · Exclusions, commentaires et remarques", "F · Exclusions, comments and remarks"), [
            F("Ce time sheet n'inclut pas", "This time sheet does not include", wide=True), F("Commentaires et remarques", "Comments and remarks", wide=True),
        ]),
    ]


def _sheet_fields(sheet, shore: bool) -> list:
    """The header of a pumping sheet — the registry's when *sheet* is one, else places to type. The fields of the
    shore sheet are named: the rows a person adds to the log are computed with its calibration, as the terminal
    logs do (v1.10) — moved = (dip − dip before) ÷ 1000 × m³ per metre, tonnes = m³ × density × VCF."""
    def value(attribute):
        v = getattr(sheet, attribute, None) if sheet is not None else None
        return str(v) if v is not None else None

    def name(n):
        return n if shore else ""

    tons_per_metre = sheet.tons_per_metre if sheet is not None else None
    return [
        F("Citerne / bac", "Tank", (sheet.tank or None) if sheet is not None else None, source="PumpingLogSheet.tank"),
        F("Produit", "Product", (sheet.product or None) if sheet is not None else None, source="PumpingLogSheet.product"),
        F("Niveau de départ (mm)", "Start dip (mm)", value("start_level_mm"), source="PumpingLogSheet.start_level_mm", name=name("start_dip"), kind="number"),
        F("Niveau d'arrêt prévu (mm)", "Expected stop dip (mm)", value("expected_stop_level_mm"), source="PumpingLogSheet.expected_stop_level_mm", kind="number"),
        F("Quantité par mètre (m³/m)", "Quantity per metre (m³/m)", value("m3_per_metre"), source="PumpingLogSheet.m3_per_metre", name=name("m3_per_m"), kind="number"),
        F("Densité (t/m³)", "Density (t/m³)", value("density"), source="PumpingLogSheet.density", name=name("density"), kind="number"),
        F("VCF", "VCF", value("vcf"), source="PumpingLogSheet.vcf", name=name("vcf"), kind="number"),
        F("Tonnes par mètre", "Tons per metre", f"{tons_per_metre:.3f}" if tons_per_metre is not None else None, source="m³/m × densité × VCF",
          kind="number", decimals=3, calc="mul(m3_per_m, density, ifblank(vcf, 1))" if shore else ""),
        F("Quantité prévue (m³)", "Planned quantity (m³)", value("planned_quantity_m3"), source="PumpingLogSheet.planned_quantity_m3", name=name("planned_m3"), kind="number"),
        F("Quantité prévue (t)", "Planned quantity (t)", value("planned_quantity_mt"), source="PumpingLogSheet.planned_quantity_mt, sinon m³ × densité × VCF",
          name=name("planned_t"), kind="number", decimals=3, free=True, calc="mul(planned_m3, density, ifblank(vcf, 1))" if shore else ""),
        F("Débit / pression attendus", "Expected rate / pressure",
          (" / ".join(f"{v} {u}" for v, u in ((sheet.expected_rate_m3h, "m³/h"), (sheet.expected_pressure_bar, "bar")) if v is not None) or None) if sheet is not None else None,
          source="PumpingLogSheet.expected_rate_m3h, expected_pressure_bar"),
        F("Début / fin estimés", "Estimated start / completion",
          (" → ".join(dt(v) for v in (sheet.estimated_start, sheet.estimated_completion) if v) or None) if sheet is not None else None,
          source="PumpingLogSheet.estimated_start, estimated_completion"),
        F("Niveau d'arrêt réel (mm) / volume final (m³)", "Actual stop dip (mm) / final volume (m³)",
          (" / ".join(str(v) for v in (sheet.actual_stop_level_mm, sheet.final_volume_m3) if v is not None) or None) if sheet is not None else None,
          source="PumpingLogSheet.actual_stop_level_mm, final_volume_m3"),
        F("Ouverte par", "Opened by", sheet.opened_label if sheet is not None else None, source="PumpingLogSheet.opened_label"),
    ]


def build_pumping_log(call: PortCall) -> list[dict]:
    """The pumping log of the call as the terminal logs print it (EXG-Q-01): one header per sheet (ship, shore),
    the hourly readings of both sides beside each other, the deviation in m³ and in %, the completion."""
    from ..measurements import compare_sides, pumping_summary

    sections = []
    summary = pumping_summary(call)
    for side, fr, en in (("SHORE", "Terre — bac récepteur / livreur", "Shore — receiving / delivering tank"), ("SHIP", "Bord — citernes", "Ship — cargo tanks")):
        sheets = summary[side]["sheets"]
        for sheet in sheets:
            sections.append(fields((f"Feuille {fr}", f"Sheet {en}"), _sheet_fields(sheet, side == "SHORE")))
        if side == "SHORE" and not sheets:
            # no sheet of the shore in the registry: its header is typed on the document, and computes the rows added
            sections.append(fields((f"Feuille {fr}", f"Sheet {en}"), _sheet_fields(None, True),
                                   note=("Aucune feuille terre n'est ouverte au registre : le bac, son niveau de départ, son barème (m³ par mètre), la densité et le VCF se saisissent ici, et les lignes ajoutées au journal sont calculées avec eux.",
                                         "No shore sheet is open in the registry: the tank, its start dip, its calibration (m³ per metre), the density and the VCF are typed here, and the rows added to the log are computed with them.")))
    rows = []
    for row in compare_sides(call):
        shore, ship = row["shore"], row["ship"]
        rows.append([
            row["at"],  # a moment: printed dd/mm hh:mm as before, read by the computations of the rows added (v1.10)
            str(shore.manifold_pressure_bar) if shore is not None and shore.manifold_pressure_bar is not None else None,
            str(shore.level_mm) if shore is not None and shore.level_mm is not None else None,
            str(shore.hourly_m3) if shore is not None and shore.hourly_m3 is not None else None,
            str(shore.cumulative_m3) if shore is not None and shore.cumulative_m3 is not None else None,
            str(shore.cumulative_mt) if shore is not None and shore.cumulative_mt is not None else None,
            str(shore.flow_rate_m3h) if shore is not None and shore.flow_rate_m3h is not None else None,
            str(ship.hourly_m3) if ship is not None and ship.hourly_m3 is not None else None,
            str(ship.cumulative_m3) if ship is not None and ship.cumulative_m3 is not None else None,
            str(row["hourly_deviation"]) if row["hourly_deviation"] is not None else None,
            (f"{row['hourly_pct']:+.3f} %" if row["hourly_pct"] is not None else None),
            (f"{row['cumulative_pct']:+.3f} %" if row["cumulative_pct"] is not None else None) + (" !" if row["exceeds"] else "") if row["cumulative_pct"] is not None or row["exceeds"] else None,
            " ; ".join(x.note for x in (shore, ship) if x is not None and x.note) or None,
        ])
    tolerance = call.port.quantity_tolerance_pct
    sections.append(table(("Relevés horaires — bord et terre", "Hourly readings — ship and shore"), [
        Col("Heure", "Time", name="at", kind="datetime", short=True),
        Col("Pression terre (bar)", "Shore pressure (bar)", name="shore_p", kind="number", total="avg", decimals=2),
        Col("Niveau terre (mm)", "Shore dip (mm)", name="shore_dip", kind="number"),
        # what the shore moved since its reading before: from the dip and the calibration of the tank when both are
        # known (the first reading against the start dip of the sheet), else from the cumulated quantities
        Col("Reçu / livré terre (m³)", "Shore moved (m³)", name="shore_moved", kind="number", decimals=3, free=True,
            calc="ifblank(mul(div(abs(sub(shore_dip, ifblank(above.shore_dip, start_dip))), 1000), m3_per_m), sub(shore_cum, above.shore_cum))"),
        Col("Cumul terre (m³)", "Shore cumulated (m³)", name="shore_cum", kind="number", decimals=3, total="last", free=True,
            calc="add(ifblank(above.shore_cum, 0), shore_moved)"),
        Col("Cumul terre (t)", "Shore cumulated (t)", name="shore_cum_t", kind="number", decimals=3, total="last", free=True,
            calc="mul(shore_cum, density, ifblank(vcf, 1))"),
        Col("Débit terre (m³/h)", "Shore rate (m³/h)", name="shore_rate", kind="number", decimals=2, total="avg", free=True,
            calc="div(shore_moved, hours(elapsed(above.shore_cum.at, at)))"),
        Col("Livré / reçu bord (m³)", "Ship moved (m³)", name="ship_moved", kind="number", decimals=3, free=True,
            calc="sub(ship_cum, above.ship_cum)"),
        Col("Cumul bord (m³)", "Ship cumulated (m³)", name="ship_cum", kind="number", decimals=3, total="last", free=True,
            calc="add(ifblank(above.ship_cum, 0), ship_moved)"),
        Col("Écart (m³)", "Deviation (m³)", name="dev", kind="number", decimals=3,
            calc="sub(ifsame(above.shore_cum.at, above.ship_cum.at, shore_moved), ship_moved)"),
        Col("Écart horaire (%)", "Hourly deviation (%)", kind="number", decimals=3, signed=True, suffix=" %", alert=tolerance,
            calc="pct(ifsame(above.shore_cum.at, above.ship_cum.at, shore_moved), ship_moved)"),
        Col("Écart cumulé (%)", "Cumulated deviation (%)", kind="number", decimals=3, signed=True, suffix=" %", alert=tolerance,
            calc="pct(shore_cum, ship_cum)"),
        ("Observations", "Remarks")],
        rows, blank_rows=2 if not rows else 0, name="readings", order_by="at", fed=True, model=False,
        source="PumpingLogEntry des deux côtés appariés par heure (measurements.compare_sides) ; écart = terre − bord ; sur les lignes ajoutées : quantité terre = (niveau − niveau précédent) ÷ 1000 × m³ par mètre de la feuille terre, sinon cumul − cumul du relevé précédent du même bord ; cumul = cumul précédent + quantité ; tonnes = m³ × densité × VCF ; débit = quantité ÷ temps écoulé depuis ce relevé ; écart horaire non calculé quand les deux bords ont pris leur relevé précédent sur des lignes différentes, écart cumulé toujours",
        note=(f"Arrêter le transfert pour investigation si l'écart dépasse {tolerance} % (pratique des terminaux, tolérance du port) ; la plateforme signale (!), ne tranche pas. Sur une ligne ajoutée, saisir l'heure et le niveau du bac — ou les cumuls : la quantité reçue ou livrée, le cumul en m³ et en tonnes et le débit sont calculés avec le barème, la densité et le VCF de la feuille terre, depuis le relevé précédent du même bord ; une valeur saisie l'emporte. L'écart horaire ne compare pas des quantités de périodes différentes : quand les deux bords n'ont pas pris ensemble leur relevé précédent — après un relevé manqué —, il reste vide, et l'écart cumulé seul est comparé.",
              f"Stop the transfer for investigation if the deviation exceeds {tolerance}% (terminal practice, the port's tolerance); the platform flags (!), never decides. On an added row, type the time and the dip of the tank — or the cumulated quantities: the quantity received or delivered, the cumulated m³ and tonnes and the rate are computed with the calibration, the density and the VCF of the shore sheet, since the previous reading of the same side; a typed value wins. The hourly deviation does not compare quantities of different periods: when the two sides did not take their previous readings together — after a skipped reading — it stays empty, and the cumulated deviation alone is compared.")))

    def figure(value):
        return calc.fmt(value, "number", 3) if value is not None else None

    sections.append(fields(("Totaux", "Totals"), [
        F("Cumul terre (m³)", "Shore cumulated (m³)", figure(summary["SHORE"]["cumulative_m3"]), source="dernier relevé terre (registre et lignes ajoutées)",
          name="shore_total", kind="number", decimals=3, calc="last(readings.shore_cum)"),
        F("Cumul terre (t)", "Shore cumulated (t)", figure(summary["SHORE"]["cumulative_mt"]), source="dernier relevé terre",
          name="shore_total_t", kind="number", decimals=3, calc="last(readings.shore_cum_t)"),
        F("Cumul bord (m³)", "Ship cumulated (m³)", figure(summary["SHIP"]["cumulative_m3"]), source="dernier relevé bord (registre et lignes ajoutées)",
          name="ship_total", kind="number", decimals=3, calc="last(readings.ship_cum)"),
        # the cumulated quantities of the two sides are set against each other at a reading both took: the last one
        # of the shore alone, an hour after the last of the ship, would show the hour's pumping as a deviation
        F("Écart cumulé terre − bord (m³)", "Cumulated deviation shore − ship (m³)", source="cumul terre − cumul bord, au dernier relevé pris par les deux bords",
          kind="number", decimals=3, calc="sub(lastwhere(readings.shore_cum, readings.ship_cum), lastwhere(readings.ship_cum, readings.shore_cum))"),
        F("Écart cumulé (%)", "Cumulated deviation (%)", source="(cumul terre − cumul bord) ÷ cumul bord, au dernier relevé pris par les deux bords", kind="number", decimals=3,
          calc="pct(lastwhere(readings.shore_cum, readings.ship_cum), lastwhere(readings.ship_cum, readings.shore_cum))"),
        F("Écart cumulé relevé à", "Cumulated deviation read at", source="heure du dernier relevé pris par les deux bords", kind="datetime",
          calc="lastwhere(readings.at, readings.shore_cum, readings.ship_cum)"),
        F("Reste à transférer (m³)", "Remaining to transfer (m³)", source="quantité prévue de la feuille terre − cumul terre",
          name="remaining_m3", kind="number", decimals=3, calc="sub(planned_m3, shore_total)"),
        F("Reste à transférer (t)", "Remaining to transfer (t)", source="quantité prévue (t) − cumul terre (t)",
          kind="number", decimals=3, calc="sub(planned_t, shore_total_t)"),
        F("Durée du pompage relevé", "Duration of the pumping logged", source="dernier relevé − premier relevé", kind="duration",
          calc="elapsed(first(readings.at), last(readings.at))"),
        # the averages of the shore are those of the rows of the document — the registry's and the rows added —, as the
        # foot of their columns: one figure for one quantity on the document
        F("Débit moyen terre (m³/h)", "Average shore rate (m³/h)", source="moyenne des débits terre des relevés (registre et lignes ajoutées)",
          name="shore_rate_avg", kind="number", decimals=2, calc="avg(readings.shore_rate)"),
        F("Fin estimée au débit moyen", "Estimated completion at the average rate", source="dernier relevé terre + reste à transférer ÷ débit moyen terre",
          kind="datetime", calc="after(lastwhere(readings.at, readings.shore_cum), div(remaining_m3, shore_rate_avg))"),
        F("Pression moyenne terre (bar)", "Average shore pressure (bar)", source="moyenne des pressions terre des relevés (registre et lignes ajoutées)",
          kind="number", decimals=2, calc="avg(readings.shore_p)"),
        # the ship's pressure and rate have no column in this log: the averages of its readings in the registry
        F("Pression moyenne bord (bar)", "Average ship pressure (bar)", str(summary["SHIP"]["average_pressure_bar"]) if summary["SHIP"]["average_pressure_bar"] is not None else None,
          source="moyenne des relevés bord du registre"),
        F("Débit moyen bord (m³/h)", "Average ship rate (m³/h)", str(summary["SHIP"]["average_rate_m3h"]) if summary["SHIP"]["average_rate_m3h"] is not None else None,
          source="moyenne des relevés bord du registre"),
    ], note=("L'écart cumulé compare les cumuls du dernier relevé que les deux bords ont pris à la même heure — pas le dernier de chacun : un relevé de la terre seule, une heure après celui du bord, ferait passer l'heure pompée pour un écart. Les moyennes de la terre sont celles des lignes du document, relevés du registre et lignes ajoutées ; celles du bord, qui n'a pas de colonne de pression ni de débit ici, viennent du registre. Le reste à transférer et la fin estimée supposent la quantité prévue de la feuille terre ; la fin estimée prolonge le débit moyen des relevés — une estimation, jamais un engagement.",
             "The cumulated deviation compares the cumulated quantities of the last reading both sides took at the same hour — not the last of each: a reading of the shore alone, an hour after the ship's, would show the hour pumped as a deviation. The averages of the shore are those of the rows of the document, readings of the registry and rows added; those of the ship, which has no column for pressure or rate here, come from the registry. The remaining quantity and the estimated completion need the planned quantity of the shore sheet; the estimated completion extends the average rate of the readings — an estimate, never a commitment.")))
    return sections


MARK = {"YES": "✔", "NO": "✘", "NA": "n/a", "": "—"}


def build_ssscl(call: PortCall, standard: str = "SSSCL") -> list[dict]:
    """The safety checklist of the call — ISGOTT for liquid bulk, BLU Code for dry bulk, the cargo operations
    list for the others (v1.5) — pre-filled with the ticks, values and remarks of the on-line checklist of the
    call when there is one (EXG-Q-10), blank boxes otherwise."""
    from ... import checklists
    from ..checklist import current

    record = current(call)
    if record is not None and record.standard != standard:
        record = None  # a list of another standard (the call changed kind): blank boxes
    answers = record.current_answers() if record is not None else {}
    sections = [
        fields(("Identification", "Identification"), [
            F("Navire", "Vessel", f"{call.vessel.name} — IMO {call.vessel.imo}", source="Vessel.name, Vessel.imo"), F("Poste", "Berth", _where(call), source="PortCall.berth ou CallStage.berth_kind de l'étape en cours"),
            F("Produit", "Product", call.product or None, source="PortCall.product"), F("Opération", "Operation", _operation(call), source="PortCall.template_codes"),
            F("Date et heure d'arrivée au poste (ATB)", "Date and time of berthing (ATB)", dt(call.atb), source="PortCall.atb"),
            F("Terminal", "Terminal", _party(call, "TER"), source="CallParty TER active (Organization.name)"),
            F("Liste de contrôle en ligne", "On-line checklist", (f"v{record.version} — {record.get_status_display()}" + (f", signée le {dt(record.signed_at)}" if record.signed_at else "")) if record else None, source="SafetyChecklist.version, status, signed_at"),
            F("Intervalle des vérifications répétées (h)", "Interval of the repetitive checks (h)", str(record.repeat_interval_h) if record and record.repeat_interval_h is not None else None, source="SafetyChecklist.repeat_interval_h"),
        ]),
    ]
    items = record.items if record is not None else checklists.catalogue(standard)
    columns = {"SHIP": [("Navire", "Ship")], "SHORE": [("Terre", "Shore")], "BOTH": [("Navire", "Ship"), ("Terre", "Shore")]}
    for part, fr, en in checklists.parts(standard):
        part_items = [i for i in items if i["part"] == part]
        if not part_items:
            continue
        if all(i["kind"] == "value" for i in part_items):
            sections.append(fields((fr, en), [
                F(i["fr"], i["en"], next((answers[(i["code"], s)].value for s in ("SHIP", "SHORE") if (i["code"], s) in answers and answers[(i["code"], s)].value), None),
                  wide=len(i["fr"]) > 40, source=f"SafetyCheckAnswer.value (point {i['code']})") for i in part_items]))
            continue
        side = part_items[0]["side"]
        rows = []
        for i in part_items:
            marks, remarks = [], []
            for s in checklists.sides_of(i):
                a = answers.get((i["code"], s))
                marks.append(MARK.get(a.state, "—") if a is not None and record is not None else "☐")
                if a is not None and a.remark:
                    remarks.append(f"{'navire' if s == 'SHIP' else 'terre'} : {a.remark}")
            label_fr = f"{i['code']} — {i['fr']}" + (" (R)" if i.get("repetitive") else "")
            rows.append({"fr": label_fr, "en": i["en"], "marks": marks, "remark": " ; ".join(remarks)})
        sections.append(checklist((fr, en), rows, columns=columns[side],
                                  note=(("(R) : point répété pendant les opérations à l'intervalle convenu", "(R): repeated during the operations at the agreed interval") if any(i.get("repetitive") for i in part_items) else None)))
    if record is not None:
        reps = list(record.answers.filter(repetition__gte=1).order_by("answered_at"))
        if reps:
            sections.append(table(("Vérifications répétées enregistrées", "Repetitive checks recorded"),
                                  [("Heure (UTC)", "Time (UTC)"), ("Point", "Item"), ("Côté", "Side"), ("Réponse", "Answer"), ("Par", "By"), ("Remarque", "Remark")],
                                  [[dt(a.answered_at), a.item_code, "navire / ship" if a.side == "SHIP" else "terre / shore", MARK.get(a.state, "—"), a.author_label, a.remark or None] for a in reps],
                                  source="SafetyCheckAnswer (repetition ≥ 1)"))
        signatures = list(record.signatures.order_by("signed_at"))
        if signatures:
            sections.append(table(("Signatures électroniques", "Electronic signatures"),
                                  [("Côté", "Side"), ("Signataire", "Signed by"), ("Heure (UTC)", "Time (UTC)"), ("Sceau", "Seal")],
                                  [["navire / ship" if sg.side == "SHIP" else "terre / shore", sg.signer_label, dt(sg.signed_at), sg.seal[:16] + "…"] for sg in signatures],
                                  source="SafetyChecklistSignature"))
    sections.append(text(("Déclaration", "Declaration"), [
        ("Nous, soussignés, avons vérifié ensemble, point par point, les éléments de cette liste, et nous nous sommes assurés que les réponses sont, à notre connaissance, exactes. Nous avons convenu de répéter les vérifications marquées (R) à l'intervalle indiqué.",
         "We, the undersigned, have checked the items of this list together, item by item, and have satisfied ourselves that the answers are, to the best of our knowledge, correct. We have agreed to repeat the checks marked (R) at the stated interval."),
    ], note=(f"Les parties suivent la structure de : {checklists.basis(standard)[0]} ; les points sont formulés par la plateforme, le terminal applique l'édition dont il dispose.",
             f"The parts follow the structure of: {checklists.basis(standard)[1]}; the items are worded by the platform, the terminal applies its own edition.")))
    return sections


def build_blu_checklist(call: PortCall) -> list[dict]:
    return build_ssscl(call, "BLU")


def build_cargo_checklist(call: PortCall) -> list[dict]:
    return build_ssscl(call, "CARGO")


def build_pre_transfer(call: PortCall) -> list[dict]:
    return [
        fields(("Réunion", "Meeting"), [
            F("Navire", "Vessel", f"{call.vessel.name} — IMO {call.vessel.imo}", source="Vessel.name, Vessel.imo"), F("Terminal", "Terminal", _party(call, "TER"), source="CallParty TER active (Organization.name)"),
            F("Poste", "Berth", _where(call), source="PortCall.berth ou CallStage.berth_kind de l'étape en cours"), F("Date et heure", "Date and time"),
            F("Produit", "Product", call.product or None, source="PortCall.product"), F("Quantité", "Quantity", f"{call.quantity} {call.quantity_unit}" if call.quantity else None, source="PortCall.quantity, PortCall.quantity_unit"),
            F("Participants (nom, fonction)", "Attendees (name, capacity)", wide=True),
        ]),
        fields(("Paramètres de transfert convenus", "Agreed transfer parameters"), [
            F("Débit initial (m³/h)", "Initial rate (m³/h)"), F("Débit maximal (m³/h)", "Maximum rate (m³/h)"),
            F("Débit de fin / topping-off (m³/h)", "Topping-off rate (m³/h)"), F("Pression maximale au collecteur (bar)", "Maximum manifold pressure (bar)"),
            F("Température maximale (°C)", "Maximum temperature (°C)"), F("Nombre de lignes / bras", "Number of lines / arms"),
            F("Séquence des citernes bord", "Ship tank sequence", wide=True), F("Séquence des bacs terre", "Shore tank sequence", wide=True),
            F("Ballastage / déballastage simultané", "Simultaneous ballast operations"), F("Échantillonnage (points, moments)", "Sampling (points, times)"),
        ]),
        fields(("Communication et urgence", "Communication and emergency"), [
            F("Canal VHF principal / de secours", "Primary / backup VHF channel"), F("Signal d'arrêt d'urgence", "Emergency stop signal"),
            F("Temps de fermeture des vannes (s)", "Valve closure time (s)"), F("Procédure ESD testée à (heure)", "ESD tested at (time)", _mt(call, "ESD_TEST"), source="jalon ESD_TEST.declared_at"),
            F("Limites d'arrêt : vent (nd), houle (m), foudre, visibilité", "Stop limits: wind (kn), swell (m), lightning, visibility", wide=True),
            F("Personnes de permanence (navire / terminal)", "Persons on duty (ship / terminal)", wide=True),
        ]),
        text(("Accord", "Agreement"), [
            ("Les parties conviennent des paramètres ci-dessus. Toute modification en cours de transfert est convenue entre les responsables de permanence et consignée au registre (jalon ou échange).",
             "The parties agree on the parameters above. Any change during the transfer is agreed between the persons on duty and recorded in the registry (milestone or exchange)."),
        ]),
    ]


TANK_COLUMNS = [("Citerne", "Tank"), ("Creux / innage (m)", "Ullage / innage (m)"), ("Température (°C)", "Temperature (°C)"),
                ("Eau libre (m)", "Free water (m)"), ("Eau libre (m³)", "Free water (m³)"), ("Densité @15 °C / API", "Density @15 °C / API"),
                ("TOV (m³)", "TOV (m³)"), ("GOV (m³)", "GOV (m³)"), ("VCF", "VCF"), ("GSV (m³)", "GSV (m³)"), ("Masse (t)", "Mass (t)")]


def _tank_columns() -> list:
    """The columns of a table of tanks (v1.10), computed as the gauging reports of the surveyors compute them (API
    MPMS ch. 12) when they are not typed: GOV = TOV − free water, VCF from the table the issuer named (54A, 54B) with
    the temperature and the density at 15 °C of the tank, GSV = GOV × VCF, mass = GSV × density; the totals at the
    foot."""
    kinds = {
        1: {"kind": "number"}, 2: {"kind": "number", "name": "temp"}, 3: {"kind": "number"},
        4: {"kind": "number", "name": "water", "decimals": 3, "total": "sum"},
        5: {"kind": "number", "name": "density"},
        6: {"kind": "number", "name": "tov", "decimals": 3, "total": "sum"},
        7: {"kind": "number", "name": "gov", "decimals": 3, "total": "sum", "free": True, "calc": "sub(tov, ifblank(water, 0))"},
        8: {"kind": "number", "name": "vcf", "decimals": 4, "free": True, "calc": "vcf(vcf_table, density, temp)"},
        9: {"kind": "number", "name": "gsv", "decimals": 3, "total": "sum", "free": True, "calc": "mul(gov, vcf)"},
        10: {"kind": "number", "name": "weight", "decimals": 3, "total": "sum", "free": True, "calc": "mul(gsv, tm3(density))"},
    }
    return [Col(fr, en, **kinds.get(i, {})) for i, (fr, en) in enumerate(TANK_COLUMNS)]


def _metres(mm):
    return calc.fmt(mm / Decimal(1000), "number", 3) if mm is not None else None


def build_ullage(call: PortCall) -> list[dict]:
    from ...models import TankReadingReview
    from ..measurements import current_readings

    measures = []
    registry_tables = []
    for m in call.measurements.all().order_by("created_at"):
        values = m.current_values()
        measures.append([m.get_kind_display(), m.product or call.product or "—", m.unit,
                         *[f"{values[p].value}" + (f" @ {values[p].temperature_c} °C" if values[p].temperature_c is not None else "")
                           + (f", d {values[p].density}" if values[p].density is not None else "") if p in values else None
                           for p in ("SHIP", "SHORE", "SURVEYOR")]])
        # the tanks read in the registry and validated by the surveyor (v1.10): one table per gauging and per side
        for side, fr, en in (("SHIP", "bord", "ship"), ("SHORE", "terre", "shore")):
            validated = [r for r in current_readings(m, side) if r.state == TankReadingReview.State.VALIDATED]
            if not validated:
                continue
            rows = [[r.tank, _metres(r.level_mm), str(r.temperature_c) if r.temperature_c is not None else None, _metres(r.free_water_mm),
                     str(r.tov_m3 - r.gov_m3) if r.tov_m3 is not None and r.gov_m3 is not None and r.tov_m3 >= r.gov_m3 else None,
                     str(r.density) if r.density is not None else None, str(r.tov_m3) if r.tov_m3 is not None else None,
                     str(r.gov_m3) if r.gov_m3 is not None else None, str(r.vcf) if r.vcf is not None else None,
                     str(r.gsv_m3) if r.gsv_m3 is not None else None, str(r.weight_mt) if r.weight_mt is not None else None] for r in validated]
            product = f" — {m.product}" if m.product else ""
            registry_tables.append(table(
                (f"Citernes {fr} relevées au registre — {m.get_kind_display()}{product}", f"{en.capitalize()} tanks read in the registry — {m.get_kind_display()}{product}"),
                _tank_columns(), rows, addable=False, source="TankReading validées par l'inspecteur (measurements.current_readings) ; eau libre (m³) = TOV − GOV du registre ; totaux calculés",
                note=("Relevés saisis au registre par le bord ou le terminal et validés par l'inspecteur ; une citerne s'ajoute au registre, pas ici.",
                      "Readings entered in the registry by the ship or the terminal and validated by the surveyor; a tank is added in the registry, not here.")))
    return [
        fields(("Jaugeage", "Gauging"), [
            F("Navire", "Vessel", f"{call.vessel.name} — IMO {call.vessel.imo}", source="Vessel.name, Vessel.imo"), F("Poste", "Berth", _where(call), source="PortCall.berth ou CallStage.berth_kind de l'étape en cours"),
            F("Produit", "Product", call.product or None, source="PortCall.product"), F("Nature", "Kind", kind="choice", choices=GAUGING_KINDS),
            F("Date et heure du jaugeage", "Date and time of gauging", kind="datetime"),
            F("Méthode (ruban UTI, radar, ATG…)", "Method (UTI tape, radar, ATG…)", kind="choice", open=True, choices=GAUGING_METHODS),
            F("Table de correction du volume (VCF)", "Volume correction table (VCF)", kind="choice", choices=VCF_TABLES, name="vcf_table"),
            F("Tirant d'eau AV / AR (m)", "Draft fwd / aft (m)"), F("Gîte / assiette", "List / trim"),
            F("Inspecteur", "Surveyor", _party(call, "INS"), source="CallParty INS active (Organization.name)"), F("Facteur d'expérience navire (VEF)", "Vessel experience factor (VEF)", kind="number"),
        ]),
        table(("Citernes", "Tanks"), _tank_columns(), [], blank_rows=14, name="tanks", fed=False,
              source="saisie de l'émetteur ; GOV = TOV − eau libre, VCF de la table choisie (54A ou 54B, ASTM D1250-80) avec la température et la densité à 15 °C, GSV = GOV × VCF et masse = GSV × densité, calculés quand ils ne sont pas saisis ; totaux calculés",
              note=("Calculs selon API MPMS ch. 11 et 12 : quand ils ne sont pas saisis, le GOV est le TOV moins l'eau libre, le VCF est celui de la table choisie plus haut (54B produits raffinés, 54A pétroles bruts — ASTM D1250-80, densité prise à 0,5 kg/m³ près, température à 0,05 °C près, quatre décimales), le GSV est le GOV × VCF et la masse le GSV × densité (t/m³, dans le vide). Une valeur saisie l'emporte toujours ; sans table choisie, aucun VCF n'est supposé. Les totaux et leurs conversions sont reportés ci-dessous.",
                    "Calculations under API MPMS ch. 11 and 12: when they are not typed, the GOV is the TOV less the free water, the VCF is that of the table chosen above (54B refined products, 54A crude oils — ASTM D1250-80, density taken to 0.5 kg/m³, temperature to 0.05 °C, four decimals), the GSV is GOV × VCF and the mass GSV × density (t/m³, in vacuum). A typed value always wins; with no table chosen, no VCF is supposed. The totals and their conversions are carried below.")),
        *registry_tables,
        table(("Quantités enregistrées au registre", "Quantities recorded in the registry"),
              [("Mesure", "Measurement"), ("Produit", "Product"), ("Unité", "Unit"), ("Bord", "Ship"), ("Terre", "Shore"), ("Inspecteur", "Surveyor")],
              measures, blank_rows=1, source="Measurement (kind, product, unit) et MeasurementValue courante par partie (value, temperature_c, density)"),
        fields(("Totaux", "Totals"), [
            F("TOV total (m³)", "Total TOV (m³)", kind="number", decimals=3, calc="sum(tanks.tov)", free=True, source="somme des citernes saisies"),
            F("Eau libre totale (m³)", "Total free water (m³)", kind="number", decimals=3, calc="sum(tanks.water)", free=True, source="somme des citernes saisies"),
            F("GOV total (m³)", "Total GOV (m³)", kind="number", decimals=3, calc="sum(tanks.gov)", free=True, source="somme des citernes saisies"),
            F("GSV total (m³ @15 °C)", "Total GSV (m³ @15 °C)", name="gsv_total", kind="number", decimals=3, calc="sum(tanks.gsv)", free=True, source="somme des citernes saisies"),
            F("Masse totale (t, dans le vide)", "Total mass (t, in vacuum)", name="mass", kind="number", decimals=3, calc="sum(tanks.weight)", free=True,
              source="somme des masses des citernes : GSV × densité à 15 °C"),
            F("Poids total (t, dans l'air)", "Total weight (t, in air)", name="air", kind="number", decimals=3, calc="sub(mass, mul(0.0011, gsv_total))", free=True,
              source="table 56, méthode courte : GSV × (densité − 0,0011), soit masse − 0,0011 × GSV total"),
            F("Tonnes longues", "Long tons", kind="number", decimals=3, calc="mul(air, 0.984206)", free=True, source="poids dans l'air × 0,984206"),
            F("Facteur m³ @15 °C → barils US @60 °F (table 52)", "Factor m³ @15 °C → US barrels @60 °F (table 52)", name="t52", kind="number", decimals=3, calc="6.293", free=True,
              source="6,293 par défaut ; une autre valeur se saisit"),
            F("Barils US @60 °F", "US barrels @60 °F", kind="number", decimals=0, calc="mul(gsv_total, t52)", free=True, source="GSV total × facteur de la table 52"),
            F("Écart bord/terre (%)", "Ship/shore difference (%)", kind="number"), F("Observations", "Remarks", wide=True),
        ], note=("La masse est dans le vide (GSV × densité à 15 °C) ; le poids dans l'air en est déduit par la méthode courte de la table 56 (densité − 0,0011). Le facteur de la table 52 dépend du produit : 6,293 est proposé, la valeur du certificat se saisit.",
                 "The mass is in vacuum (GSV × density at 15 °C); the weight in air is derived from it by the short method of table 56 (density − 0.0011). The factor of table 52 depends on the product: 6.293 is offered, the figure of the certificate is typed.")),
    ]


def build_hose_record(call: PortCall) -> list[dict]:
    rows = []
    con, dis = _m(call, "HOSES_CONNECTED"), _m(call, "HOSES_DISCONNECTED")
    rows.append(["1", None, None, None, dt(con.declared_at) if con else None, dt(dis.declared_at) if dis else None, None])
    return [
        fields(("Raccordement", "Connection"), [
            F("Navire", "Vessel", f"{call.vessel.name} — IMO {call.vessel.imo}", source="Vessel.name, Vessel.imo"), F("Poste", "Berth", _where(call), source="PortCall.berth ou CallStage.berth_kind de l'étape en cours"),
            F("Produit", "Product", call.product or None, source="PortCall.product"), F("Terminal", "Terminal", _party(call, "TER"), source="CallParty TER active (Organization.name)"),
            F("Type de raccordement", "Type of connection", kind="choice", choices=CONNECTION_TYPES), F("Réduction au collecteur", "Manifold reducer"),
        ]),
        table(("Lignes", "Lines"), [("N°", "No."), ("Identifiant flexible / bras", "Hose / arm id"), Col("Diamètre (po)", "Size (in)", kind="number"),
                                     ("Dernier essai de pression (date, bar)", "Last pressure test (date, bar)"),
                                     Col("Connecté le", "Connected at", name="on", kind="datetime"), Col("Déconnecté le", "Disconnected at", name="off", kind="datetime"),
                                     Col("Vidangé / purgé", "Drained / purged", kind="choice", choices=YES_NO)], rows, blank_rows=5,
              source="jalons HOSES_CONNECTED et HOSES_DISCONNECTED (declared_at) pour la ligne 1"),
        fields(("Contrôles", "Checks"), [
            F("Joints et boulonnage vérifiés", "Gaskets and bolting checked"), F("Mise à la masse / joint isolant", "Bonding / insulating flange"),
            F("Essai d'étanchéité en pression (bar, durée)", "Leak test under pressure (bar, duration)"), F("Supports et rayon de courbure conformes", "Supports and bend radius compliant"),
            F("Observations", "Remarks", wide=True),
        ]),
    ]


def _role_pair(role: str) -> tuple[str, str]:
    from django.utils import translation

    from apps.core.roles import role_label

    with translation.override("fr"):
        fr = str(role_label(role))
    with translation.override("en"):
        en = str(role_label(role))
    return fr, en


def _party_choices(call: PortCall) -> list:
    """The parties of the call a letter may be addressed to — they are asked to acknowledge it on line — and the
    master, who answers through the access the agency gives him: (ROLE:organisation, French, English)."""
    out, roles = [], set()
    for party in call.parties.filter(revoked_at__isnull=True).select_related("organization").order_by("role", "organization__name"):
        fr, en = _role_pair(party.role)
        out.append((f"{party.role}:{party.organization_id}", f"{party.organization.name} — {fr}", f"{party.organization.name} — {en}"))
        roles.add(party.role)
    if "NAV" not in roles:
        out.append(("NAV:0", f"Capitaine du {call.vessel.name}", f"Master of {call.vessel.name}"))
    return out


def build_protest(call: PortCall) -> list[dict]:
    """The letter of protest (v1.10): the recipient is chosen among the parties of the call — it acknowledges on
    line, under reserve if it wishes —, the subject is picked or written, the facts are listed with their times and
    their reference in the registry, and the statement and the reservations are the issuer's to rewrite or complete."""
    return [
        fields(("Expéditeur et destinataire", "From and to"), [
            F("De (organisation, rôle, nom)", "From (organisation, role, name)", wide=True),
            F("Destinataire — partie de l'escale", "Recipient — party of the call", kind="choice", choices=_party_choices(call), name="recipient",
              source="CallParty actives de l'escale ; le destinataire choisi est appelé à accuser réception en ligne"),
            F("Autre destinataire ou copie à (organisation, rôle)", "Other recipient or copy to (organisation, role)"),
            F("Navire", "Vessel", f"{call.vessel.name} — IMO {call.vessel.imo}", source="Vessel.name, Vessel.imo"), F("Escale", "Call", call.reference, source="PortCall.reference"),
            F("Poste", "Berth", _where(call), source="PortCall.berth ou CallStage.berth_kind de l'étape en cours"), F("Date", "Date", kind="date"),
            F("Objet", "Subject", wide=True, kind="choice", open=True, choices=PROTEST_SUBJECTS, name="subject"),
        ]),
        text(("Protestation", "Protest"), name="protest", paragraphs=[
            ("Je soussigné proteste par la présente contre les faits suivants, constatés lors de l'escale référencée, et me réserve, au nom de mes mandants, tous droits de recours pour les pertes, retards et dommages qui en résulteraient.",
             "I, the undersigned, hereby protest against the following facts, observed during the referenced call, and reserve, on behalf of my principals, all rights of recourse for any loss, delay or damage arising therefrom."),
        ]),
        table(("Faits constatés", "Facts observed"),
              [Col("Date et heure", "Date and time", name="at", kind="datetime"), Col("Fait constaté", "Fact observed", name="fact"),
               Col("Référence au registre (jalon, mesure, document)", "Registry reference (milestone, measurement, document)", name="ref")],
              [], blank_rows=3, name="facts", order_by="at", model=False,
              note=("Un fait par ligne, dans l'ordre des heures. Les versions prêtes du formulaire reprennent les faits du registre : attente, arrêts, écarts de quantité, débit.",
                    "One fact per row, in the order of the times. The ready-made versions of the form take the facts from the registry: waiting, stoppages, quantity differences, rate.")),
        text(("Réserves", "Reservations"), name="reservations", paragraphs=[
            ("La présente lettre ne constitue ni une reconnaissance de responsabilité ni une renonciation à un droit.",
             "This letter is neither an admission of liability nor a waiver of any right."),
        ]),
        fields(("Réception", "Receipt"), [F("Reçue le (date, heure)", "Received on (date, time)", kind="datetime"), F("Par (nom, fonction)", "By (name, capacity)"),
                                           F("Observations du destinataire (« reçu sous réserve »…)", "Recipient's remarks (“received under protest”…)", wide=True)],
               note=("Le destinataire choisi parmi les parties de l'escale signe en ligne : sa signature vaut accusé de réception, et il peut l'assortir d'une réserve.",
                     "The recipient chosen among the parties of the call signs on line: its signature is the acknowledgement of receipt, and it may add a reservation to it.")),
    ]


def _protest_signers(call: PortCall, values: dict, issuer_role: str) -> list:
    """Who signs a letter of protest: its issuer, and the party it is addressed to (v1.10; until then the agency and
    the terminal, whoever wrote to whom). A recipient outside the call, or of the issuer's own role, signs on paper."""
    from . import fill

    chosen = fill.named_value(call, "PROTEST", values, "recipient")
    role = (chosen or "").split(":")[0]
    block = [(issuer_role or "AGE", ("Expéditeur", "Issuer"))]
    block.append((role if role and role != block[0][0] else "", ("Destinataire — reçu", "Recipient — received")))
    return block


def _subject(index: int) -> str:
    _code, fr, en = PROTEST_SUBJECTS[index]
    return f"{fr} / {en}"


def _preset_delay(call: PortCall) -> dict:
    """Waiting for the berth: the arrival, the notice of readiness and the berthing of the registry, and the time lost."""
    arrival, nor, fast = _m(call, "ARRIVAL"), _m(call, "NOR_TENDERED"), _m(call, "ALL_FAST")
    facts = [{"at": m.declared_at, "fact": f"{fr} / {en}", "ref": f"jalon / milestone {m.type.code}"}
             for m, fr, en in ((arrival, "Arrivée à la limite du port", "Arrival at the port limit"), (nor, "Notice de disponibilité remise", "Notice of readiness tendered"),
                               (fast, "Navire amarré", "Vessel all fast")) if m is not None]
    added = []
    if nor is not None and fast is not None and fast.declared_at >= nor.declared_at:
        waited = calc.hm(fast.declared_at - nor.declared_at)
        added.append((f"Le navire a remis sa notice de disponibilité le {dt(nor.declared_at)} et n'a été amarré que le {dt(fast.declared_at)}, soit une attente de {waited} (h:mm) qui ne lui est pas imputable.",
                      f"The vessel tendered her notice of readiness on {dt(nor.declared_at)} and was only all fast on {dt(fast.declared_at)}, a wait of {waited} (h:mm) not attributable to her."))
    return {"subject": _subject(0), "facts": facts, "protest[+]": added}


def _preset_stoppages(call: PortCall) -> dict:
    """The stoppages of the registry, one fact per stoppage, with its cause and its duration."""
    facts, total = [], 0
    for row in interruptions(call):
        cause = f"{row['cause'].label_fr} / {row['cause'].label_en}" if row["cause"] else "cause non précisée / cause not stated"
        elapsed = (row["end"].declared_at - row["start"].declared_at) if row["end"] else None
        total += _minutes(elapsed) if elapsed is not None else 0
        facts.append({"at": row["start"].declared_at,
                      "fact": f"Arrêt des opérations / Stoppage: {cause}" + (f" — durée / elapsed {_h(elapsed)}" if elapsed is not None else " — en cours / ongoing"),
                      "ref": "jalon / milestone INTERRUPTION_START" + ("" if row["established"] else " (contesté ou tacite / contested or tacit)")})
    added = []
    if facts:
        hours = f"{total // 60}:{total % 60:02d}"
        added.append((f"Les opérations ont été interrompues {len(facts)} fois, pour une durée totale de {hours} (h:mm), selon les jalons du registre de l'escale.",
                      f"The operations were stopped {len(facts)} time(s), for a total of {hours} (h:mm), as recorded in the milestones of the call's registry."))
    return {"subject": _subject(1), "facts": facts, "protest[+]": added}


def _preset_quantity(call: PortCall) -> dict:
    """The ship / shore differences of the registry, one fact per measurement that shows one."""
    facts = []
    for m in call.measurements.all().order_by("created_at"):
        values = m.current_values()
        if "SHIP" not in values or "SHORE" not in values:
            continue
        ship, shore = values["SHIP"].value, values["SHORE"].value
        difference = shore - ship
        pct = f" ({(difference / ship * 100):+.3f} %)" if ship else ""
        facts.append({"at": m.created_at,
                      "fact": f"{m.get_kind_display()} — {m.product or call.product or '—'} : bord / ship {ship} {m.unit}, terre / shore {shore} {m.unit} ; écart terre − bord / shore − ship difference {difference:+} {m.unit}{pct}",
                      "ref": f"mesure / measurement {m.kind}"})
    return {"subject": _subject(3), "facts": facts}


def _preset_rate(call: PortCall) -> dict:
    """The pumping rate of the log against the rate expected on the sheet."""
    from ..measurements import pumping_summary

    summary = pumping_summary(call)
    facts = []
    for side, fr, en in (("SHORE", "terre", "shore"), ("SHIP", "bord", "ship")):
        average = summary[side]["average_rate_m3h"]
        if average is None:
            continue
        expected = next((sh.expected_rate_m3h for sh in summary[side]["sheets"] if sh.expected_rate_m3h is not None), None)
        fact = f"Débit moyen relevé côté {fr} / average rate logged, {en} side: {average} m³/h"
        if expected is not None:
            fact += f" — débit attendu / expected rate {expected} m³/h"
        last = summary[side].get("last")
        facts.append({"at": last.declared_at if last is not None else None, "fact": fact, "ref": "journal de pompage / pumping log"})
    return {"subject": _subject(2), "facts": facts}


PROTEST_PRESETS = (
    ("DELAY", ("Attente de poste et retard", "Waiting for berth and delay"), _preset_delay),
    ("STOPPAGES", ("Arrêts des opérations (faits du registre)", "Stoppages of the operations (facts of the registry)"), _preset_stoppages),
    ("QUANTITY", ("Écart de quantité bord / terre (mesures du registre)", "Ship / shore quantity difference (measurements of the registry)"), _preset_quantity),
    ("RATE", ("Débit de pompage insuffisant (journal de pompage)", "Slow pumping rate (pumping log)"), _preset_rate),
)


def build_fal(call: PortCall) -> list[dict]:
    v = call.vessel
    return [
        fields(("FAL 1 — Déclaration générale", "FAL form 1 — General declaration"), [
            F("Nom et type du navire", "Name and type of ship", f"{v.name} — {v.vessel_type or '—'}", source="Vessel.name, Vessel.vessel_type"), F("Numéro OMI", "IMO number", v.imo, source="Vessel.imo"),
            F("Indicatif d'appel", "Call sign", v.call_sign or None, source="Vessel.call_sign"), F("Numéro du voyage", "Voyage number", call.voyage_number or None, source="PortCall.voyage_number"),
            F("Port d'arrivée / de départ", "Port of arrival / departure", f"{call.port.name} ({call.port.code})", source="Port.name, Port.code"),
            F("Date et heure d'arrivée / de départ", "Date and time of arrival / departure", dt(call.ata) or dt(call.eta), source="PortCall.ata, sinon PortCall.eta"),
            F("Pavillon", "Flag State of ship", v.flag or None, source="Vessel.flag"), F("Nom du capitaine", "Name of master"),
            F("Dernier port d'escale / prochain port", "Last port of call / next port of call", " / ".join(filter(None, [call.last_port, call.next_port])) or None, source="PortCall.last_port, PortCall.next_port"),
            F("Certificat d'immatriculation (port, date, numéro)", "Certificate of registry (port, date, number)"),
            F("Jauge brute / nette", "Gross / net tonnage"), F("Position du navire dans le port", "Position of the ship in the port", _where(call), source="PortCall.berth ou zone de l'étape en cours"),
            F("Brève description du voyage", "Brief particulars of voyage", wide=True),
            F("Brève description de la cargaison", "Brief description of the cargo", f"{call.product} — {call.quantity} {call.quantity_unit}" if call.product else None, wide=True, source="PortCall.product, quantity, quantity_unit"),
            F("Nombre de membres d'équipage / passagers", "Number of crew / passengers"), F("Observations", "Remarks", wide=True),
            F("Agent du navire (nom, coordonnées)", "Ship's agent (name, contact details)", str(call.agency), wide=True, source="PortCall.agency (Organization.name)"),
        ], note=("Documents joints : FAL 2 déclaration de cargaison, FAL 3 provisions de bord, FAL 4 effets de l'équipage, FAL 5 liste d'équipage, FAL 6 liste des passagers, FAL 7 marchandises dangereuses, déclaration maritime de santé.",
                 "Attached documents: FAL 2 cargo declaration, FAL 3 ship's stores, FAL 4 crew's effects, FAL 5 crew list, FAL 6 passenger list, FAL 7 dangerous goods manifest, maritime declaration of health.")),
        table(("FAL 5 — Liste d'équipage", "FAL form 5 — Crew list"), [("N°", "No."), ("Nom de famille", "Family name"), ("Prénoms", "Given names"),
                                                                         ("Fonction", "Rank or rating"), ("Nationalité", "Nationality"),
                                                                         ("Date et lieu de naissance", "Date and place of birth"),
                                                                         ("Pièce d'identité (nature, numéro)", "Identity document (nature, number)")],
              [], blank_rows=12,
              note=("Les formulaires FAL sont déposés au guichet unique de l'État ; la plateforme les prépare et conserve la preuve du dépôt (document « preuve de dépôt FAL »), elle ne les transmet pas (règle d'or : aucune formalité FAL reproduite).",
                    "FAL forms are filed with the State's single window; the platform prepares them and keeps the proof of filing (document “proof of FAL filing”), it does not transmit them (golden rule: no FAL formality reproduced).")),
    ]


def build_dos(call: PortCall) -> list[dict]:
    v = call.vessel
    activities = [
        ("Exécution de toutes les tâches liées à la sûreté", "Ensuring the performance of all security duties"),
        ("Surveillance des zones d'accès restreint", "Monitoring restricted areas to ensure that only authorized personnel have access"),
        ("Contrôle de l'accès à l'installation portuaire", "Controlling access to the port facility"),
        ("Contrôle de l'accès au navire", "Controlling access to the ship"),
        ("Surveillance de l'installation portuaire, y compris les zones d'accostage et les abords du navire", "Monitoring of the port facility, including berthing areas and areas surrounding the ship"),
        ("Surveillance du navire, y compris les zones d'accostage et les abords du navire", "Monitoring of the ship, including berthing areas and areas surrounding the ship"),
        ("Manutention de la cargaison", "Handling of cargo"),
        ("Livraison des provisions de bord", "Delivery of ship's stores"),
        ("Manutention des bagages non accompagnés", "Handling unaccompanied baggage"),
        ("Contrôle de l'embarquement des personnes et de leurs effets", "Controlling the embarkation of persons and their effects"),
        ("Disponibilité des systèmes de communication de sûreté entre le navire et l'installation portuaire", "Ensuring that security communication is readily available between the ship and port facility"),
    ]
    return [
        fields(("Parties", "Parties"), [
            F("Nom du navire", "Name of ship", v.name, source="Vessel.name"), F("Port d'immatriculation", "Port of registry"), F("Numéro OMI", "IMO number", v.imo, source="Vessel.imo"),
            F("Installation portuaire", "Name of port facility", f"{call.port.name} — {_where(call)}", source="Port.name, poste ou zone de l'étape en cours"),
            F("Validité : du / au", "Valid from / to"), F("Activités couvertes", "Activities covered", call.product or None, source="PortCall.product"),
            F("Niveau de sûreté du navire", "Security level for the ship"), F("Niveau de sûreté de l'installation", "Security level for the port facility"),
        ]),
        checklist(("Responsabilités convenues (ISPS, partie B, appendice 1)", "Agreed responsibilities (ISPS Code, part B, appendix 1)"), activities,
                  columns=[("Installation", "Port facility"), ("Navire", "Ship")],
                  note=("Les signataires certifient que les mesures et dispositions de sûreté de l'installation portuaire et du navire pendant les activités spécifiées satisfont aux dispositions du chapitre XI-2 et de la partie A du Code ISPS, et seront appliquées conformément aux dispositions déjà prévues dans leur plan approuvé ou aux arrangements spécifiques convenus et annexés.",
                        "The signatories certify that security measures and arrangements for both the port facility and the ship during the specified activities meet the provisions of chapter XI-2 and part A of the ISPS Code that will be implemented in accordance with the provisions already stipulated in their approved plan or the specific arrangements agreed to and set out in the attached annex.")),
        fields(("Contacts de sûreté (24 h)", "Security contacts (24 h)"), [
            F("Agent de sûreté de l'installation (PFSO)", "Port facility security officer (PFSO)", wide=True),
            F("Agent de sûreté du navire (SSO)", "Ship security officer (SSO)", wide=True),
        ]),
    ]


def build_mdh(call: PortCall) -> list[dict]:
    v = call.vessel
    questions = [
        ("Une personne est-elle décédée à bord pendant le voyage, autrement que par accident ?", "Has any person died on board during the voyage otherwise than as a result of accident?"),
        ("Y a-t-il à bord, ou y a-t-il eu pendant le voyage international, un cas de maladie dont vous soupçonnez qu'elle est de nature infectieuse ?", "Is there on board or has there been during the international voyage any case of disease which you suspect to be of an infectious nature?"),
        ("Le nombre total de passagers malades pendant le voyage a-t-il été supérieur à la normale ?", "Has the total number of ill passengers during the voyage been greater than normal/expected?"),
        ("Y a-t-il actuellement des malades à bord ?", "Is there any ill person on board now?"),
        ("Un médecin a-t-il été consulté ?", "Was a medical practitioner consulted?"),
        ("Avez-vous connaissance d'une situation à bord susceptible d'entraîner une infection ou la propagation d'une maladie ?", "Are you aware of any condition on board which may lead to infection or spread of disease?"),
        ("Une mesure sanitaire (quarantaine, isolement, désinfection, décontamination) a-t-elle été appliquée à bord ?", "Has any sanitary measure (quarantine, isolation, disinfection or decontamination) been applied on board?"),
        ("Des passagers clandestins ont-ils été trouvés à bord ?", "Have any stowaways been found on board?"),
        ("Y a-t-il un animal malade à bord ?", "Is there a sick animal or pet on board?"),
    ]
    return [
        fields(("Navire", "Ship"), [
            F("Nom du navire", "Name of ship", v.name, source="Vessel.name"), F("Numéro OMI", "IMO number", v.imo, source="Vessel.imo"), F("Pavillon", "Flag", v.flag or None, source="Vessel.flag"),
            F("Port d'arrivée", "Port of arrival", call.port.name, source="Port.name"), F("Date", "Date", dt(call.ata) or dt(call.eta), source="PortCall.ata, sinon PortCall.eta"),
            F("Venant de / allant à", "From / to", " / ".join(filter(None, [call.last_port, call.next_port])) or None, source="PortCall.last_port, PortCall.next_port"),
            F("Nom du capitaine", "Master's name"), F("Jauge brute", "Gross tonnage"),
            F("Certificat de contrôle sanitaire / d'exemption valide (lieu, date)", "Valid sanitation control / exemption certificate (place, date)", wide=True),
            F("Nombre de membres d'équipage / de passagers", "Number of crew / passengers"),
            F("Ports d'escale depuis le début du voyage, avec dates", "Ports of call since the start of the voyage, with dates", wide=True),
        ]),
        checklist(("Questions sanitaires (répondre oui ou non)", "Health questions (answer yes or no)"), questions,
                  columns=[("Oui", "Yes"), ("Non", "No")]),
        text(("Déclaration", "Declaration"), [
            ("Je déclare par la présente que les renseignements et réponses contenus dans cette déclaration de santé (y compris le tableau en annexe) sont, à ma connaissance, exacts et conformes à la vérité.",
             "I hereby declare that the particulars and answers to the questions given in this Declaration of Health (including the schedule) are true and correct to the best of my knowledge and belief."),
        ], note=("Modèle de l'annexe 8 du Règlement sanitaire international (2005) de l'OMS. En cas de réponse « oui », joindre le tableau des cas.",
                 "Model of annex 8 of the WHO International Health Regulations (2005). If any answer is “yes”, attach the schedule of cases.")),
    ]


def build_waste(call: PortCall) -> list[dict]:
    v = call.vessel
    categories = [
        ("Annexe I — eaux de cale huileuses", "Annex I — oily bilge water"), ("Annexe I — résidus d'hydrocarbures (boues)", "Annex I — oily residues (sludge)"),
        ("Annexe I — eaux de lavage de citernes huileuses", "Annex I — oily tank washings"), ("Annexe I — eau de ballast sale", "Annex I — dirty ballast water"),
        ("Annexe II — résidus et mélanges de substances liquides nocives", "Annex II — NLS residues and mixtures"),
        ("Annexe IV — eaux usées", "Annex IV — sewage"),
        ("Annexe V — plastiques", "Annex V — plastics"), ("Annexe V — déchets alimentaires", "Annex V — food wastes"),
        ("Annexe V — déchets domestiques", "Annex V — domestic wastes"), ("Annexe V — huile de cuisson", "Annex V — cooking oil"),
        ("Annexe V — cendres d'incinérateur", "Annex V — incinerator ashes"), ("Annexe V — déchets d'exploitation", "Annex V — operational wastes"),
        ("Annexe V — résidus de cargaison (HME / non HME)", "Annex V — cargo residues (HME / non-HME)"), ("Annexe V — déchets électroniques", "Annex V — e-waste"),
        ("Annexe VI — substances appauvrissant l'ozone", "Annex VI — ozone-depleting substances"), ("Annexe VI — résidus d'épuration des gaz", "Annex VI — exhaust gas cleaning residues"),
    ]
    return [
        fields(("Navire et escale", "Ship and call"), [
            F("Nom du navire", "Name of ship", v.name, source="Vessel.name"), F("Numéro OMI", "IMO number", v.imo, source="Vessel.imo"), F("Pavillon", "Flag State", v.flag or None, source="Vessel.flag"),
            F("Heure d'arrivée prévue", "Estimated time of arrival", dt(call.eta), source="PortCall.eta"), F("Heure de départ prévue", "Estimated time of departure", dt(call.etd), source="PortCall.etd"),
            F("Dernier port d'escale / prochain port", "Last port of call / next port", " / ".join(filter(None, [call.last_port, call.next_port])) or None, source="PortCall.last_port, PortCall.next_port"),
            F("Dernier port et date de dépôt des déchets", "Last port and date of waste delivery"), F("Agent", "Agent", str(call.agency), source="PortCall.agency (Organization.name)"),
            F("Dépôt", "Delivering", kind="choice", choices=[("ALL", "tout", "all"), ("SOME", "une partie", "some"), ("NONE", "aucun", "none")]),
        ]),
        table(("Type et quantité de déchets", "Type and amount of waste"),
              [("Type", "Type"), ("À déposer (m³)", "To be delivered (m³)"), ("Capacité de stockage max. (m³)", "Max. storage capacity (m³)"),
               ("Quantité conservée à bord (m³)", "Amount retained on board (m³)"), ("Port de dépôt du reste", "Port of delivery of remaining waste"),
               ("Quantité estimée produite d'ici le prochain port (m³)", "Estimated amount generated before next port (m³)")],
              [[f"{fr} / {en}", None, None, None, None, None] for fr, en in categories],
              note=("Modèle de l'appendice 1 de la circulaire OMI MEPC.1/Circ.834/Rev.1 ; à transmettre au moins 24 h avant l'arrivée au prestataire et à l'autorité portuaire.",
                    "Model of appendix 1 of IMO circular MEPC.1/Circ.834/Rev.1; to be sent at least 24 h before arrival to the provider and the port authority.")),
        text(("Confirmation", "Confirmation"), [
            ("Je confirme que les renseignements ci-dessus sont exacts et qu'il existe à bord une capacité de stockage suffisante pour conserver tous les déchets produits entre la notification et le prochain port où ils seront déposés.",
             "I confirm that the above details are accurate and correct and that there is sufficient dedicated capacity on board to store all waste generated between notification and the next port at which waste will be delivered."),
        ]),
    ]


def build_sts(call: PortCall) -> list[dict]:
    partner = call.linked_call
    return [
        fields(("Opération STS", "STS operation"), [
            F("Navire (ce dossier)", "Vessel (this file)", f"{call.vessel.name} — IMO {call.vessel.imo}", source="Vessel.name, Vessel.imo"),
            F("Navire partenaire", "Partner vessel", f"{partner.vessel.name} — IMO {partner.vessel.imo} ({partner.reference})" if partner else None, source="PortCall.linked_call → Vessel.name, imo, PortCall.reference"),
            F("Zone STS", "STS area", _where(call), source="PortCall.berth ou zone de l'étape en cours"), F("Produit / quantité", "Product / quantity", f"{call.product or '—'} — {call.quantity or '—'} {call.quantity_unit}", source="PortCall.product, quantity, quantity_unit"),
            F("Prestataire STS / POAC", "STS provider / POAC", _party(call, "PRE"), source="CallParty PRE active (Organization.name)"), F("Mouillage ou en route", "At anchor or under way"),
            F("Limites météo convenues (vent, houle)", "Agreed weather limits (wind, swell)"), F("Défenses et flexibles (type, certificats)", "Fenders and hoses (type, certificates)", wide=True),
        ]),
        checklist(("Liste 1 — Avant l'opération (compatibilité, plan, notifications)", "Checklist 1 — Before operations (compatibility, plan, notifications)"), [
            ("Compatibilité des navires vérifiée (dimensions, francs-bords, collecteurs, amarrage)", "Vessel compatibility verified (dimensions, freeboards, manifolds, mooring)"),
            ("Plan d'opération STS (JPO) établi, approuvé et à bord des deux navires", "STS operations plan (JPO) prepared, approved and on board both vessels"),
            ("Notification à l'État côtier et à la capitainerie faite dans les délais", "Coastal State and harbour master notified in time"),
            ("Zone, mouillage ou route convenus ; limites météo et critères d'abandon convenus", "Area, anchorage or route agreed; weather limits and abort criteria agreed"),
        ], columns=[("Navire", "Ship"), ("POAC", "POAC")]),
        checklist(("Liste 2 — Avant la mise à couple", "Checklist 2 — Before run-in and mooring"), [
            ("Défenses primaires et secondaires en place et gonflées ; remorques de secours prêtes", "Primary and secondary fenders rigged and inflated; emergency towing-off pennants ready"),
            ("Communication entre navires et avec le POAC établie et testée", "Ship-to-ship and POAC communication established and tested"),
            ("Équipages briefés ; postes d'amarrage armés ; éclairage de nuit prêt", "Crews briefed; mooring stations manned; night lighting ready"),
            ("Ballast et assiette adaptés ; francs-bords compatibles", "Ballast and trim suitable; freeboards compatible"),
        ], columns=[("Navire", "Ship"), ("POAC", "POAC")]),
        checklist(("Liste 3 — Avant le transfert", "Checklist 3 — Before cargo transfer"), [
            ("Flexibles raccordés, supportés, testés ; collecteurs étanches", "Hoses connected, supported, tested; manifolds tight"),
            ("Débits, pression, séquence des citernes et procédure d'arrêt d'urgence convenus", "Rates, pressure, tank sequence and emergency stop procedure agreed"),
            ("Veille et communication continues ; moyens antipollution prêts", "Continuous watch and communication; pollution response equipment ready"),
            ("Gaz inerte, dégagements de citernes et sources d'ignition contrôlés", "Inert gas, tank venting and ignition sources under control"),
        ], columns=[("Navire", "Ship"), ("POAC", "POAC")]),
        checklist(("Liste 5 — Après le transfert", "Checklist 5 — After transfer"), [
            ("Flexibles vidangés, purgés et déconnectés ; collecteurs obturés", "Hoses drained, purged and disconnected; manifolds blanked"),
            ("Quantités constatées et documents échangés", "Quantities agreed and documents exchanged"),
            ("Amarres larguées dans l'ordre convenu ; défenses récupérées", "Moorings released in the agreed order; fenders recovered"),
        ], columns=[("Navire", "Ship"), ("POAC", "POAC")],
            note=("Structure des listes de contrôle du Ship to Ship Transfer Guide for Petroleum, Chemicals and Liquefied Gases (OCIMF/ICS/CDI/SIGTTO, 2013) ; le prestataire STS applique l'édition sous licence dont il dispose.",
                  "Structure of the checklists of the Ship to Ship Transfer Guide for Petroleum, Chemicals and Liquefied Gases (OCIMF/ICS/CDI/SIGTTO, 2013); the STS provider applies its licensed edition.")),
    ]


def build_pilot_card(call: PortCall) -> list[dict]:
    v = call.vessel
    return [
        fields(("Navire", "Ship's particulars"), [
            F("Nom du navire", "Ship's name", v.name, source="Vessel.name"), F("Indicatif", "Call sign", v.call_sign or None, source="Vessel.call_sign"), F("Date", "Date", dt(call.ata) or dt(call.eta), source="PortCall.ata, sinon PortCall.eta"),
            F("Déplacement (t)", "Displacement (t)"), F("Port en lourd (t)", "Deadweight (t)", str(v.dwt) if v.dwt else None, source="Vessel.dwt"),
            F("Année de construction", "Year built", str(v.built_year) if v.built_year else None, source="Vessel.built_year"),
            F("Longueur hors tout (m)", "Length overall (m)", str(v.loa_m) if v.loa_m else None, source="Vessel.loa_m"), F("Largeur (m)", "Breadth (m)", str(v.beam_m) if v.beam_m else None, source="Vessel.beam_m"),
            F("Tirant d'eau AV / AR (m)", "Draft fwd / aft (m)"), F("Tirant d'air (m)", "Air draft (m)"),
            F("Type d'ancre ; chaîne (maillons)", "Anchor type; chain (shackles)"), F("Propulseur d'étrave / arrière (kW)", "Bow / stern thruster (kW)"),
        ]),
        table(("Propulsion et vitesses de manœuvre", "Propulsion and manoeuvring speeds"),
              [("Allure", "Order"), ("Tours/min", "RPM"), ("Vitesse chargé (nd)", "Speed loaded (kn)"), ("Vitesse lège (nd)", "Speed ballast (kn)")],
              [["Avant toute / Full ahead", None, None, None], ["Avant demi / Half ahead", None, None, None], ["Avant lente / Slow ahead", None, None, None],
               ["Avant très lente / Dead slow ahead", None, None, None], ["Arrière très lente / Dead slow astern", None, None, None],
               ["Arrière lente / Slow astern", None, None, None], ["Arrière demi / Half astern", None, None, None], ["Arrière toute / Full astern", None, None, None]]),
        fields(("Appareil à gouverner et équipements", "Steering and equipment"), [
            F("Type de machine ; puissance maximale (kW)", "Engine type; maximum power (kW)"), F("Hélice (pas fixe / variable, sens de rotation)", "Propeller (fixed / CPP, direction of rotation)"),
            F("Angle maximal de barre ; temps bâbord-tribord (s)", "Maximum rudder angle; hard-over to hard-over time (s)"), F("Délai machine : arrêt → arrière toute (s)", "Engine: stop to full astern (s)"),
            F("Équipements vérifiés : ancres, indicateur de barre, gyrocompas, radars, VHF, loch, écho-sondeur, AIS, corne", "Equipment checked: anchors, rudder indicator, gyro, radars, VHF, speed log, echo sounder, AIS, whistle", wide=True),
            F("Particularités de manœuvre", "Manoeuvring peculiarities", wide=True),
        ], note=("Modèle de la fiche pilote de l'annexe 2 de la résolution OMI A.960(23) ; l'échange d'informations capitaine-pilote se fait à l'embarquement.",
                 "Model of the pilot card of annex 2 to IMO resolution A.960(23); the master-pilot exchange takes place on boarding.")),
    ]


def build_bdn(call: PortCall) -> list[dict]:
    v = call.vessel
    return [
        fields(("Livraison de soutes", "Bunker delivery"), [
            F("Nom et numéro OMI du navire receveur", "Name and IMO number of receiving ship", f"{v.name} — IMO {v.imo}", source="Vessel.name, Vessel.imo"),
            F("Port", "Port", call.port.name, source="Port.name"), F("Date de début de la livraison", "Date of commencement of delivery"),
            F("Fournisseur (nom, adresse, téléphone)", "Supplier (name, address, telephone)", _party(call, "PRE"), wide=True, source="CallParty PRE active (Organization.name)"),
            F("Produit(s)", "Product name(s)"), F("Quantité (tonnes métriques)", "Quantity (metric tons)"),
            F("Masse volumique à 15 °C (kg/m³)", "Density at 15 °C (kg/m³)"), F("Teneur en soufre (% m/m)", "Sulphur content (% m/m)"),
            F("Échantillon MARPOL (numéro du scellé)", "MARPOL sample (seal number)"),
        ]),
        text(("Déclaration du fournisseur", "Supplier's declaration"), [
            ("Le fournisseur déclare que le fioul livré est conforme à la règle 18.3 de l'annexe VI de MARPOL et que sa teneur en soufre ne dépasse pas la limite applicable (règle 14.1 ou 14.4) ou, pour un navire équipé d'un système équivalent, la valeur indiquée ci-dessus.",
             "The supplier declares that the fuel oil supplied is in conformity with regulation 18.3 of MARPOL Annex VI and that its sulphur content does not exceed the applicable limit (regulation 14.1 or 14.4) or, for a ship fitted with an equivalent arrangement, the value stated above."),
        ], note=("Modèle de l'appendice V de l'annexe VI de MARPOL ; conservé à bord trois ans.",
                 "Model of appendix V to MARPOL Annex VI; kept on board for three years.")),
    ]




_register(Form("NOR", "NOR", ("Notice de disponibilité", "Notice of readiness"),
               ("Pratique des chartes-parties — BIMCO Laytime Definitions for Charter Parties 2013", "Charter-party practice — BIMCO Laytime Definitions for Charter Parties 2013"),
               frozenset({"AGE", "NAV"}), [("NAV", ("Capitaine", "Master")), ("TER", ("Terminal — réception", "Terminal — receipt")), ("COM", ("Affréteur / réceptionnaire", "Charterer / receiver"))],
               build_nor,
               family="NAV", answers=("M0:23",), purpose=("La notice de disponibilité remise par le capitaine aux destinataires de la charte-partie ; l'accusé de réception du terminal et de l'affréteur.", "The master's notice of readiness to the charter-party recipients; the terminal's and charterer's acknowledgement.")))
_register(Form("TIME_SHEET", "TIME_SHEET", ("Time sheet", "Time sheet"),
               ("Structure des time sheets des terminaux (analyse des surestaries) — BIMCO Laytime Definitions for Charter Parties 2013", "Structure of the terminal vessel time sheets (demurrage analysis) — BIMCO Laytime Definitions for Charter Parties 2013"),
               frozenset({"AGE", "TER", "NAV"}), [("NAV", ("Pour le navire", "For ship")), ("INS", ("Pour l'inspecteur", "For surveyor")), ("AGE", ("Pour l'agent", "For agent")), ("TER", ("Pour le terminal", "For shore"))],
               build_time_sheet, landscape=True, registry_entry=("milestone",),
               family="AGE", answers=("M0:37",), purpose=("Le time sheet de l'escale lu par toutes les parties : activités standard, arrêts et retards comptés, quantités et performance, récapitulatif des temps.", "The call's time sheet read by every party: standard activities, stoppages and delays counted, quantities and performance, time summary.")))
_register(Form("PUMPING_LOG", "PUMPING_LOG", ("Journal de pompage", "Pumping log"),
               ("Structure des journaux de pompage des terminaux ; ISGOTT, 6e édition (surveillance du transfert)", "Structure of the terminal pumping logs; ISGOTT, 6th edition (monitoring of the transfer)"),
               frozenset({"TER", "NAV"}), [("TER", ("Pour le terminal", "For shore")), ("NAV", ("Pour le navire", "For ship")), ("INS", ("Pour l'inspecteur", "For surveyor"))],
               build_pumping_log, landscape=True, registry_entry=("pumping",),
               family="TER", cargo_kinds=frozenset({"LIQUID"}), answers=("M1:1.11", "M2:2.11"), purpose=("Le journal de pompage tenu par le navire et par le terminal, relevé par relevé, avec l'écart terre − bord et le seuil d'arrêt pour investigation.", "The pumping log kept by the ship and by the terminal, reading by reading, with the shore − ship deviation and the stop-for-investigation threshold.")))
_register(Form("SSSCL", "SSSCL", ("Liste de contrôle navire / terre", "Ship/shore safety checklist"),
               ("Structure de l'ISGOTT, 6e édition (OCIMF / ICS / IAPH), chapitre 25", "Structure of ISGOTT, 6th edition (OCIMF / ICS / IAPH), chapter 25"),
               frozenset({"TER", "NAV"}), [("NAV", ("Pour le navire", "For the ship")), ("TER", ("Pour le terminal", "For the terminal"))], build_ssscl,
               family="TER", answers=("M0:28",), cargo_kinds=frozenset({"LIQUID"}),
               purpose=("La liste de contrôle navire/terre signée conjointement avant le transfert et répétée pendant.", "The ship/shore safety checklist signed jointly before the transfer and repeated during it.")))
_register(Form("BLU_CHECKLIST", "BLU_CHECKLIST", ("Liste de contrôle navire / terre — vrac sec", "Ship/shore safety checklist — dry bulk"),
               ("Code BLU de l'OMI (résolution A.862(20)), appendice 3 ; Code IMSBC", "IMO BLU Code (resolution A.862(20)), appendix 3; IMSBC Code"),
               frozenset({"TER", "NAV"}), [("NAV", ("Pour le navire", "For the ship")), ("TER", ("Pour le terminal", "For the terminal"))], build_blu_checklist,
               family="TER", answers=("M0:28",), cargo_kinds=frozenset({"DRY"}),
               purpose=("La liste de contrôle navire/terre du Code BLU, signée avant le chargement ou le déchargement d'un vraquier et répétée pendant.", "The BLU Code ship/shore safety checklist, signed before loading or unloading a bulk carrier and repeated during it.")))
_register(Form("CARGO_SAFETY_CHECKLIST", "CARGO_SAFETY_CHECKLIST", ("Liste de contrôle sécurité des opérations de manutention", "Cargo operations safety checklist"),
               ("Recueil de directives pratiques du BIT « Sécurité et santé dans les ports » ; pratique des terminaux à conteneurs, divers et rouliers", "ILO code of practice “Safety and health in ports”; container, general cargo and ro-ro terminal practice"),
               frozenset({"TER", "NAV"}), [("NAV", ("Pour le navire", "For the ship")), ("TER", ("Pour le terminal", "For the terminal"))], build_cargo_checklist,
               family="TER", answers=("M0:28",), cargo_kinds=frozenset({"CONTAINER", "GENERAL", "RORO", "OTHER"}),
               purpose=("La liste de contrôle de sécurité des opérations de manutention, signée par le navire et le terminal avant les opérations et répétée pendant.", "The cargo operations safety checklist, signed by the ship and the terminal before the operations and repeated during them.")))
_register(Form("PRE_TRANSFER", "PRE_TRANSFER_MINUTES", ("Accord de transfert — réunion pré-transfert", "Transfer agreement — pre-transfer meeting"),
               ("ISGOTT, 6e édition, réunion pré-transfert et accords écrits", "ISGOTT, 6th edition, pre-transfer meeting and written agreements"),
               frozenset({"TER", "NAV"}), [("TER", ("Terminal", "Terminal")), ("NAV", ("Navire", "Ship")), ("INS", ("Inspecteur", "Surveyor"))], build_pre_transfer,
               family="TER", cargo_kinds=frozenset({"LIQUID"}), answers=("M0:27",), purpose=("Le compte rendu de la réunion pré-transfert : paramètres, communication, urgence, accord écrit.", "The minutes of the pre-transfer meeting: parameters, communication, emergency, written agreement.")))
_register(Form("ULLAGE", "ULLAGE_REPORT", ("Rapport de jaugeage", "Ullage / sounding report"),
               ("API MPMS chapitre 17.1 et 17.2 (inspection des cargaisons maritimes) ; EI HM 28 ; tables ASTM D1250", "API MPMS chapters 17.1 and 17.2 (marine cargo inspection); EI HM 28; ASTM D1250 tables"),
               frozenset({"INS", "NAV", "TER"}), [("INS", ("Inspecteur", "Surveyor")), ("NAV", ("Officier de quart / chef de cargaison", "Chief officer")), ("TER", ("Terminal", "Terminal"))], build_ullage, landscape=True, registry_entry=("tank",),
               family="INS", cargo_kinds=frozenset({"LIQUID"}), answers=("M1:1.05", "M1:1.15", "M2:2.05", "M2:2.14", "M3:3.14"), purpose=("Le relevé de jaugeage des citernes, avec les quantités bord, terre et inspecteur du registre.", "The tank gauging report, with the ship, shore and surveyor quantities of the registry.")))
_register(Form("HOSES", "HOSE_RECORD", ("Relevé de connexion et de déconnexion", "Hose / arm connection and disconnection record"),
               ("ISGOTT, 6e édition (flexibles et bras de chargement) ; OCIMF Guide to Manufacturing and Purchasing Hoses for Offshore Moorings", "ISGOTT, 6th edition (hoses and loading arms); OCIMF hose guidelines"),
               frozenset({"TER", "NAV"}), [("TER", ("Terminal", "Terminal")), ("NAV", ("Navire", "Ship"))], build_hose_record,
               family="TER", cargo_kinds=frozenset({"LIQUID"}), answers=("M1:1.09", "M1:1.13", "MA2:A2.04"), purpose=("Le relevé des connexions et déconnexions des flexibles ou bras, avec les essais.", "The record of hose or arm connections and disconnections, with the tests.")))
_register(Form("PROTEST", "PROTEST", ("Lettre de protestation", "Letter of protest"),
               ("Usage maritime — réserve de droits, sans reconnaissance de responsabilité", "Maritime practice — reservation of rights without admission of liability"),
               frozenset({"AGE", "NAV", "TER", "INS", "PRE"}), [("AGE", ("Expéditeur", "Issuer")), ("", ("Destinataire — reçu", "Recipient — received"))], build_protest,
               presets=PROTEST_PRESETS, signers_from=_protest_signers,
               family="AGE", answers=("M1:1.19", "M4:4.09", "MB1:B1.17", "MB2:B2.19", "MG1:G1.14", "MR1:R1.12"), purpose=("La lettre de protestation d'une partie, avec réserve de droits et accusé de réception.", "A party's letter of protest, with reservation of rights and acknowledgement.")))
_register(Form("FAL", "FAL_FORMS", ("Formulaires FAL — déclaration générale et liste d'équipage", "FAL forms — general declaration and crew list"),
               ("Convention FAL de l'OMI, formulaires 1 et 5 (modèles 2024)", "IMO FAL Convention, forms 1 and 5 (2024 models)"),
               frozenset({"AGE", "NAV"}), [("NAV", ("Capitaine ou agent autorisé", "Master or authorized agent"))], build_fal,
               family="AGE", answers=("M0:13",), purpose=("La déclaration générale et la liste d'équipage des formulaires FAL de l'OMI.", "The general declaration and crew list of the IMO FAL forms.")))
_register(Form("DOS", "SECURITY_DECLARATION", ("Déclaration de sûreté", "Declaration of security"),
               ("Code ISPS, partie B, appendice 1 (modèle de déclaration de sûreté)", "ISPS Code, part B, appendix 1 (model declaration of security)"),
               frozenset({"SUR", "NAV"}), [("SUR", ("Agent de sûreté de l'installation portuaire (PFSO)", "Port facility security officer (PFSO)")), ("NAV", ("Agent de sûreté du navire (SSO) / capitaine", "Ship security officer (SSO) / master"))],
               build_dos, confidentiality_note=("Niveaux de sûreté et arrangements à remplir à la main : ils ne sont pas enregistrés dans le registre de l'escale.",
                                                "Security levels and arrangements are completed by hand: they are not stored in the call's registry."),
               family="SUR", answers=("M0:30", "M9:9.09"), purpose=("La déclaration de sûreté entre le navire et l'installation portuaire (code ISPS).", "The declaration of security between the ship and the port facility (ISPS Code).")))
_register(Form("MDH", "MDH", ("Déclaration maritime de santé", "Maritime declaration of health"),
               ("Règlement sanitaire international (2005) de l'OMS, annexe 8", "WHO International Health Regulations (2005), annex 8"),
               frozenset({"NAV"}), [("NAV", ("Capitaine", "Master")), ("NAV", ("Médecin de bord (le cas échéant)", "Ship's surgeon (if any)"))], build_mdh,
               family="NAV", answers=("M0:14",), purpose=("La déclaration maritime de santé du capitaine à l'autorité sanitaire.", "The master's maritime declaration of health to the health authority.")))
_register(Form("WASTE", "WASTE_NOTIFICATION", ("Notification préalable de dépôt des déchets", "Advance notification form for waste delivery"),
               ("Circulaire OMI MEPC.1/Circ.834/Rev.1, appendice 1 (MARPOL, installations de réception portuaires)", "IMO circular MEPC.1/Circ.834/Rev.1, appendix 1 (MARPOL port reception facilities)"),
               frozenset({"NAV", "AGE"}), [("NAV", ("Capitaine", "Master")), ("PRE", ("Prestataire — reçu", "Provider — received"))], build_waste,
               family="NAV", answers=("M0:16", "M6:6.01"), purpose=("La notification préalable des déchets à déposer (MARPOL, installations de réception).", "The advance notification of waste to be delivered (MARPOL port reception facilities).")))
_register(Form("STS", "STS_CHECKLISTS", ("Listes de contrôle STS", "STS checklists"),
               ("Structure du Ship to Ship Transfer Guide for Petroleum, Chemicals and Liquefied Gases (OCIMF / ICS / CDI / SIGTTO, 2013)", "Structure of the Ship to Ship Transfer Guide for Petroleum, Chemicals and Liquefied Gases (OCIMF / ICS / CDI / SIGTTO, 2013)"),
               frozenset({"PRE", "NAV"}), [("PRE", ("POAC", "POAC")), ("NAV", ("Capitaine", "Master"))], build_sts,
               family="PRE", templates=frozenset({"M3"}), needs_link=True, answers=("M3:3.10",), purpose=("Les listes de contrôle de l'opération STS, avant l'opération, la mise à couple, le transfert et après.", "The STS checklists before the operation, run-in, transfer and after.")))
_register(Form("PILOT_CARD", "PILOT_CARD", ("Fiche pilote", "Pilot card"),
               ("Résolution OMI A.960(23), annexe 2", "IMO resolution A.960(23), annex 2"),
               frozenset({"NAV", "SVC"}), [("NAV", ("Capitaine", "Master")), ("SVC", ("Pilote", "Pilot"))], build_pilot_card,
               family="NAV", answers=("M0:18", "M0:26"), purpose=("La fiche pilote remise au pilote à l'embarquement (échange capitaine-pilote).", "The pilot card handed to the pilot on boarding (master-pilot exchange).")))
_register(Form("BDN", "BUNKER_DELIVERY_NOTE", ("Note de livraison de soutes", "Bunker delivery note"),
               ("MARPOL, annexe VI, appendice V", "MARPOL Annex VI, appendix V"),
               frozenset({"PRE"}), [("PRE", ("Représentant du fournisseur", "Supplier's representative")), ("NAV", ("Chef mécanicien", "Chief engineer"))], build_bdn,
               family="PRE", templates=frozenset({"M4"}), answers=("M4:4.08",), purpose=("La note de livraison de soutes du fournisseur (MARPOL annexe VI).", "The supplier's bunker delivery note (MARPOL Annex VI).")))
