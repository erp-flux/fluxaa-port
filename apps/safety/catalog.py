"""The rubriques of an incident declaration, and the activities a port plans (FLX-CDC-002 v1.7, EXG-R-14, EXG-R-15).

The incident form is the union of the headings the maritime instruments ask for, so that one declaration can feed
any of the reports a port owes — the harbour master's, the flag State's, the coastal State's, the class society's, the
P&I club's, GISIS:

* SOLAS I/21 and the Casualty Investigation Code (resolution MSC.255(84)) — classification of the casualty, the
  facts, the consequences, the investigation;
* SOLAS V/31 (danger messages), V/20 (voyage data recorder), V/23 (pilot transfer);
* SOLAS II-2 (fire), III (life-saving, man overboard);
* MARPOL (Annexes I–VI) and its Protocol I (reports on incidents involving harmful substances), the OPRC Convention
  1990 (pollution response plans);
* the ISM Code §9 (reports and analysis of non-conformities, accidents and hazardous occurrences);
* SOLAS XI-2 and the ISPS Code (security incidents, ship and port facility), MSC.1/Circ.1333 (piracy and armed robbery);
* the Maritime Labour Convention 2006, regulation 4.3 (accidents at work), the International Health Regulations 2005
  (public-health events on board).

A field is ``(key, fr, en, type[, options])``; the types are text, textarea, number, integer, datetime, boolean,
select, multiselect. Categories carry the instruments they answer to; the headings that apply to a category are
those whose ``applies`` lists it (or ``*``). A security category does not go to the operational registry: its
declaration is filed in the security space (N4).
"""
from __future__ import annotations

from apps.core.models import pick

# ------------------------------------------------------------------------------------------------ severity
# the classification of the Casualty Investigation Code, plus the near miss the ISM Code asks to be reported
SEVERITIES = [
    ("NEAR_MISS", "Presque-accident / situation dangereuse", "Near miss / hazardous occurrence", "ISM 9"),
    ("MARINE_INCIDENT", "Incident maritime (aurait pu mettre en danger)", "Marine incident (endangered, or could have)", "MSC.255(84) §2"),
    ("LESS_SERIOUS", "Événement de mer peu grave", "Less serious marine casualty", "MSC.255(84) §2"),
    ("SERIOUS", "Événement de mer grave (échouement, abordage, incendie, pollution, avarie nécessitant un remorquage…)", "Serious marine casualty (grounding, collision, fire, pollution, breakdown needing towage…)", "MSC.255(84) §2"),
    ("VERY_SERIOUS", "Événement de mer très grave (perte du navire, perte de vie, pollution grave)", "Very serious marine casualty (loss of the ship, loss of life, severe pollution)", "MSC.255(84) §2"),
]

# ------------------------------------------------------------------------------------------------ categories
# (code, fr, en, domain, group, instruments, hours to tell the harbour master)
CATEGORIES = [
    ("COLLISION", "Abordage", "Collision", "OPS", "casualty", "SOLAS I/21 · COLREG · MSC.255(84)", 1),
    ("CONTACT", "Contact / heurt (quai, défenses, bouée, structure)", "Contact / allision (quay, fenders, buoy, structure)", "OPS", "casualty", "SOLAS I/21 · MSC.255(84)", 1),
    ("GROUNDING", "Échouement / touchage", "Grounding / touching the bottom", "OPS", "casualty", "SOLAS I/21 · MSC.255(84)", 1),
    ("FIRE", "Incendie / explosion", "Fire / explosion", "OPS", "casualty", "SOLAS II-2 · FSS Code · MSC.255(84)", 0),
    ("FLOODING", "Envahissement, gîte, chavirement, voie d'eau", "Flooding, list, capsize, hull breach", "OPS", "casualty", "SOLAS II-1 · MSC.255(84)", 1),
    ("MACHINERY", "Avarie de propulsion / de barre / black-out", "Propulsion / steering failure / blackout", "OPS", "casualty", "SOLAS II-1 · MSC.255(84)", 1),
    ("MOORING", "Rupture d'amarres / dérive le long du quai", "Mooring failure / breakout alongside", "OPS", "casualty", "OCIMF MEG4 · ISM 9", 1),
    ("POLLUTION", "Pollution / rejet / déversement", "Pollution / discharge / spill", "OPS", "pollution", "MARPOL Annexes I–VI · Protocol I · OPRC 1990", 0),
    ("DG_RELEASE", "Fuite ou libération de marchandises dangereuses / gaz / vapeurs", "Release of dangerous goods / gas / vapour", "OPS", "pollution", "SOLAS VII · IMDG Code · IBC / IGC Codes", 0),
    ("CARGO", "Avarie, perte ou contamination de la cargaison (conteneurs à la mer inclus)", "Cargo damage, loss or contamination (containers lost included)", "OPS", "cargo", "SOLAS VI · CSS Code · MSC.1/Circ.1679", 6),
    ("INJURY", "Accident du travail / blessure", "Accident at work / injury", "OPS", "persons", "MLC 2006 reg. 4.3 · ISM 9", 1),
    ("FATALITY", "Décès / disparu", "Fatality / missing person", "OPS", "persons", "SOLAS I/21 · MLC 2006 reg. 4.3 · MSC.255(84)", 0),
    ("MOB", "Homme à la mer / chute à l'eau", "Man overboard / fall into the water", "OPS", "persons", "SOLAS III · SAR Convention", 0),
    ("PILOT_TRANSFER", "Incident de transfert du pilote (échelle, plateforme)", "Pilot transfer incident (ladder, platform)", "OPS", "persons", "SOLAS V/23 · IMPA", 6),
    ("HEALTH", "Événement de santé publique à bord (maladie, décès suspect)", "Public-health event on board (illness, suspect death)", "OPS", "persons", "IHR 2005 · Maritime Declaration of Health", 1),
    ("EQUIPMENT", "Défaillance d'équipement (portique, bras, flexible, arrêt d'urgence, passerelle)", "Equipment failure (crane, loading arm, hose, ESD, gangway)", "OPS", "equipment", "ISM 10 · OCIMF MEG4 · ISGOTT", 6),
    ("NAV_HAZARD", "Danger pour la navigation (épave, objet flottant, feu éteint)", "Hazard to navigation (wreck, floating object, light out)", "OPS", "equipment", "SOLAS V/31 · SOLAS V/4", 1),
    ("NEAR_MISS", "Presque-accident / situation dangereuse", "Near miss / hazardous occurrence", "OPS", "other", "ISM 9", 24),
    ("OTHER_OPS", "Autre événement de sécurité ou d'environnement", "Other safety or environmental event", "OPS", "other", "ISM 9", 24),
    ("SEC_ACCESS", "Accès non autorisé / intrusion en zone d'accès restreint", "Unauthorised access / breach of a restricted area", "SEC", "security", "ISPS Code A/7, A/14 · SOLAS XI-2/8", 1),
    ("SEC_WEAPON", "Arme, explosif ou substance dangereuse découverts", "Weapon, explosive or dangerous substance found", "SEC", "security", "ISPS Code A/7, A/14 · SOLAS XI-2", 0),
    ("SEC_STOWAWAY", "Passager clandestin", "Stowaway", "SEC", "security", "FAL Convention · IMO Guidelines on stowaways (A.871(20))", 1),
    ("SEC_THREAT", "Menace (alerte à la bombe, menace reçue, comportement suspect)", "Threat (bomb warning, threat received, suspicious behaviour)", "SEC", "security", "ISPS Code A/7, A/14 · SOLAS XI-2", 0),
    ("SEC_PIRACY", "Piraterie / vol à main armée / abordage hostile", "Piracy / armed robbery / hostile boarding", "SEC", "security", "MSC.1/Circ.1333 · MSC.1/Circ.1334 · UNCLOS 101", 0),
    ("SEC_SSAS", "Alerte de sûreté du navire (SSAS) déclenchée", "Ship security alert (SSAS) activated", "SEC", "security", "SOLAS XI-2/6", 0),
    ("SEC_PLAN_BREACH", "Manquement au plan de sûreté (navire ou installation)", "Breach of the security plan (ship or facility)", "SEC", "security", "ISPS Code A/9, A/16 · SOLAS XI-2", 6),
    ("SEC_CYBER", "Incident cyber touchant un système du navire ou du port", "Cyber incident affecting a ship or port system", "SEC", "security", "MSC.428(98) · MSC-FAL.1/Circ.3", 6),
    ("SEC_CONTRABAND", "Contrebande, stupéfiants, trafic", "Contraband, drugs, smuggling", "SEC", "security", "ISPS Code · droit national / national law", 6),
    ("SEC_SURVEILLANCE", "Surveillance suspecte, drone, embarcation suspecte", "Suspicious surveillance, drone, suspicious craft", "SEC", "security", "ISPS Code · SOLAS XI-2", 1),
    ("SEC_SABOTAGE", "Sabotage, détournement, attaque", "Sabotage, hijack, attack", "SEC", "security", "ISPS Code · SOLAS XI-2 · SUA 1988", 0),
]
CATEGORY = {c[0]: c for c in CATEGORIES}
GROUPS = [("casualty", "Événements de mer", "Marine casualties"), ("pollution", "Pollution et matières dangereuses", "Pollution and dangerous goods"),
          ("persons", "Personnes et santé", "Persons and health"), ("cargo", "Cargaison", "Cargo"), ("equipment", "Équipements et navigation", "Equipment and navigation"),
          ("other", "Autres", "Other"), ("security", "Sûreté (ISPS) — déposé dans l'espace sûreté chiffré", "Security (ISPS) — filed in the encrypted security space")]


def category_label(code: str) -> str:
    c = CATEGORY.get(code)
    return pick(c[1], c[2]) if c else code


def is_security(code: str) -> bool:
    c = CATEGORY.get(code)
    return bool(c and c[3] == "SEC")


def notice_hours(code: str) -> int:
    c = CATEGORY.get(code)
    return c[6] if c else 24


# ------------------------------------------------------------------------------------------------ headings
YES_NO = [("YES", "Oui", "Yes"), ("NO", "Non", "No"), ("UNKNOWN", "Inconnu", "Unknown")]
ALL_OPS = "*"
CASUALTY = ["COLLISION", "CONTACT", "GROUNDING", "FIRE", "FLOODING", "MACHINERY", "MOORING"]
SHIP_EVENTS = [*CASUALTY, "POLLUTION", "DG_RELEASE", "CARGO", "MOB", "PILOT_TRANSFER", "INJURY", "FATALITY", "HEALTH", "NAV_HAZARD", "NEAR_MISS", "OTHER_OPS"]

# (section key, fr, en, applies, [fields]); a field is (key, fr, en, type, options)
SECTIONS = [
    ("conditions", "Conditions au moment de l'événement", "Conditions at the time", ALL_OPS, [
        ("light", "Lumière", "Light", "select", [("DAY", "Jour", "Day"), ("TWILIGHT", "Crépuscule", "Twilight"), ("NIGHT", "Nuit", "Night")]),
        ("wind_kn", "Vent (nœuds)", "Wind (knots)", "number", None), ("wind_dir", "Direction du vent", "Wind direction", "text", None),
        ("sea_state", "État de la mer", "Sea state", "select", [("CALM", "Calme (0–1)", "Calm (0–1)"), ("SLIGHT", "Belle (2–3)", "Slight (2–3)"), ("MODERATE", "Peu agitée à agitée (4–5)", "Moderate (4–5)"), ("ROUGH", "Forte ou plus (6+)", "Rough or worse (6+)")]),
        ("visibility_nm", "Visibilité (milles)", "Visibility (nm)", "number", None),
        ("tide", "Marée", "Tide", "select", [("LOW", "Basse mer", "Low water"), ("RISING", "Montante", "Rising"), ("HIGH", "Pleine mer", "High water"), ("FALLING", "Descendante", "Falling")]),
        ("current_kn", "Courant (nœuds)", "Current (knots)", "number", None),
    ]),
    ("ship", "Navire — situation d'exploitation", "Ship — operating situation", SHIP_EVENTS, [
        ("ship_status", "Situation du navire", "Ship's status", "select", [
            ("ANCHOR", "Au mouillage", "At anchor"), ("PILOTAGE", "En manœuvre / pilotage", "Manoeuvring / under pilotage"), ("UNDERWAY", "Route libre", "Underway"),
            ("ALONGSIDE_IDLE", "À quai, sans opération", "Alongside, no operation"), ("CARGO", "Opération commerciale", "Cargo operation"), ("BUNKER", "Soutage", "Bunkering"),
            ("STS", "Transfert de navire à navire", "Ship-to-ship transfer"), ("DOUBLE_BANK", "Accosté à couple", "Double-banked"), ("YARD", "Réparation / cale sèche", "Repair / dry dock")]),
        ("pilot_on_board", "Pilote à bord", "Pilot on board", "boolean", None), ("tugs", "Remorqueurs en assistance", "Tugs in attendance", "integer", None),
        ("master_conning", "Capitaine à la manœuvre", "Master conning", "boolean", None),
        ("persons_on_board", "Personnes à bord", "Persons on board", "integer", None),
        ("last_port", "Dernier port", "Last port", "text", None), ("next_port", "Prochain port", "Next port", "text", None),
        ("cargo_on_board", "Cargaison à bord (nature, quantité)", "Cargo on board (nature, quantity)", "text", None),
        ("draught_fwd", "Tirant d'eau avant (m)", "Draught forward (m)", "number", None), ("draught_aft", "Tirant d'eau arrière (m)", "Draught aft (m)", "number", None),
        ("class_society", "Société de classification", "Classification society", "text", None), ("pi_club", "Club P&I", "P&I club", "text", None),
        ("company_doc", "Compagnie (ISM, document de conformité)", "Company (ISM, document of compliance)", "text", None),
    ]),
    ("manoeuvre", "Contact, abordage, échouement, amarrage", "Contact, collision, grounding, mooring", ["COLLISION", "CONTACT", "GROUNDING", "MOORING"], [
        ("other_vessel", "Autre navire (nom, OMI)", "Other vessel (name, IMO)", "text", None),
        ("object_struck", "Objet heurté", "Object struck", "select", [("FENDER", "Défense", "Fender"), ("DOLPHIN", "Duc d'Albe", "Dolphin"), ("JETTY", "Quai / appontement", "Quay / jetty"), ("BUOY", "Bouée", "Buoy"), ("SHIP", "Navire", "Ship"), ("LOADING_ARM", "Bras de chargement", "Loading arm"), ("OTHER", "Autre", "Other")]),
        ("speed_kn", "Vitesse (nœuds)", "Speed (knots)", "number", None), ("heading", "Cap", "Heading", "text", None),
        ("ukc_m", "Pied de pilote estimé (m)", "Under-keel clearance estimated (m)", "number", None),
        ("lines_parted", "Amarres rompues (nombre)", "Mooring lines parted (number)", "integer", None),
        ("manifold_connected", "Flexibles / bras connectés au moment des faits", "Hoses / arms connected at the time", "boolean", None),
        ("esd_activated", "Arrêt d'urgence (ESD) déclenché", "Emergency shutdown (ESD) activated", "boolean", None),
        ("emergency_release", "Déconnexion d'urgence (ERS / PERC) utilisée", "Emergency release (ERS / PERC) used", "boolean", None),
    ]),
    ("fire", "Incendie / explosion", "Fire / explosion", ["FIRE"], [
        ("fire_location", "Lieu", "Location", "select", [("ENGINE", "Machine", "Engine room"), ("CARGO", "Zone de cargaison / pont", "Cargo area / deck"), ("ACCOM", "Emménagements", "Accommodation"), ("SHORE", "Terre / terminal", "Shore / terminal"), ("VEHICLE", "Véhicule / engin", "Vehicle / machine"), ("OTHER", "Autre", "Other")]),
        ("ignition_source", "Source d'inflammation présumée", "Suspected ignition source", "text", None),
        ("hot_work", "Travaux par points chauds en cours (permis)", "Hot work in progress (permit)", "boolean", None),
        ("fixed_system_used", "Installation fixe utilisée", "Fixed system used", "boolean", None), ("brigade_called", "Sapeurs-pompiers appelés", "Fire brigade called", "boolean", None),
        ("extinguished_at", "Éteint à", "Extinguished at", "datetime", None), ("reignition_risk", "Risque de reprise", "Risk of re-ignition", "boolean", None),
    ]),
    ("pollution", "Pollution et matières dangereuses", "Pollution and dangerous goods", ["POLLUTION", "DG_RELEASE", "FIRE", "COLLISION", "CONTACT", "GROUNDING", "FLOODING", "CARGO"], [
        ("marpol_annex", "Annexe MARPOL concernée", "MARPOL annex concerned", "select", [("I", "I — hydrocarbures", "I — oil"), ("II", "II — substances liquides nocives", "II — noxious liquid substances"), ("III", "III — colis dangereux", "III — packaged harmful substances"), ("IV", "IV — eaux usées", "IV — sewage"), ("V", "V — ordures", "V — garbage"), ("VI", "VI — émissions atmosphériques", "VI — air emissions"), ("NONE", "Aucune (hors MARPOL)", "None (outside MARPOL)")]),
        ("substance", "Substance (nom, numéro ONU, classe IMDG)", "Substance (name, UN number, IMDG class)", "text", None),
        ("quantity_estimated", "Quantité estimée", "Estimated quantity", "number", None),
        ("quantity_unit", "Unité", "Unit", "select", [("L", "litres", "litres"), ("M3", "m³", "m³"), ("T", "tonnes", "tonnes"), ("KG", "kg", "kg")]),
        ("pollution_source", "Origine", "Source", "select", [("CARGO_TANK", "Citerne de cargaison", "Cargo tank"), ("BUNKER", "Soute", "Bunker tank"), ("HOSE", "Flexible / bras", "Hose / arm"), ("MANIFOLD", "Manifold", "Manifold"), ("OVERFLOW", "Débordement", "Overflow"), ("BILGE", "Cale / slops", "Bilge / slops"), ("SHORE", "Installation à terre", "Shore installation"), ("UNKNOWN", "Inconnue", "Unknown")]),
        ("pollution_status", "Situation", "Status", "select", [("ONGOING", "En cours", "Ongoing"), ("STOPPED", "Arrêté", "Stopped"), ("CONTAINED", "Contenu", "Contained"), ("DISPERSING", "Dispersion en cours", "Dispersing")]),
        ("area_m2", "Surface touchée (m²)", "Area affected (m²)", "number", None), ("drift", "Dérive prévue (direction, vitesse)", "Expected drift (direction, speed)", "text", None),
        ("shoreline", "Littoral ou berges touchés", "Shoreline affected", "boolean", None), ("wildlife", "Faune, zone sensible touchée", "Wildlife, sensitive area affected", "boolean", None),
        ("containment", "Mesures de confinement et de récupération", "Containment and recovery measures", "textarea", None),
        ("tier", "Niveau de réponse (OPRC)", "Response tier (OPRC)", "select", [("TIER1", "Niveau 1 — local, sur site", "Tier 1 — local, on site"), ("TIER2", "Niveau 2 — régional", "Tier 2 — regional"), ("TIER3", "Niveau 3 — national / international", "Tier 3 — national / international")]),
        ("samples", "Échantillons prélevés", "Samples taken", "boolean", None), ("marpol_report", "Rapport de l'article 8 / Protocole I adressé à l'État côtier", "Protocol I report sent to the coastal State", "boolean", None),
    ]),
    ("cargo", "Cargaison et conteneurs", "Cargo and containers", ["CARGO", "DG_RELEASE", "FIRE", "COLLISION", "CONTACT"], [
        ("cargo_nature", "Nature de la cargaison", "Nature of the cargo", "text", None), ("cargo_lost", "Quantité endommagée ou perdue", "Quantity damaged or lost", "text", None),
        ("containers_lost", "Conteneurs perdus (nombre)", "Containers lost (number)", "integer", None), ("containers_dg", "dont marchandises dangereuses (nombre)", "of which dangerous goods (number)", "integer", None),
        ("lost_position", "Position de la perte", "Position of the loss", "text", None), ("stowage_plan_sent", "Plan d'arrimage / BAPLIE communiqué", "Stowage plan / BAPLIE sent", "boolean", None),
    ]),
    ("persons", "Personnes", "Persons", ["COLLISION", "CONTACT", "GROUNDING", "FIRE", "FLOODING", "MOORING", "POLLUTION", "DG_RELEASE", "CARGO", "INJURY", "FATALITY", "MOB", "PILOT_TRANSFER", "HEALTH", "EQUIPMENT", "OTHER_OPS"], [
        ("fatalities", "Morts", "Fatalities", "integer", None), ("missing", "Disparus", "Missing", "integer", None),
        ("injured_serious", "Blessés graves", "Seriously injured", "integer", None), ("injured_minor", "Blessés légers", "Slightly injured", "integer", None),
        ("evacuated", "Personnes évacuées", "Persons evacuated", "integer", None), ("medevac", "Évacuation sanitaire", "Medical evacuation", "boolean", None),
        ("persons_category", "Qui", "Who", "multiselect", [("CREW", "Équipage", "Crew"), ("PILOT", "Pilote", "Pilot"), ("PORT_STAFF", "Personnel du port", "Port staff"), ("TERMINAL", "Personnel du terminal", "Terminal staff"), ("CONTRACTOR", "Prestataire", "Contractor"), ("VISITOR", "Visiteur", "Visitor"), ("PASSENGER", "Passager", "Passenger")]),
        ("lost_time_days", "Jours d'arrêt de travail (estimés)", "Lost working days (estimated)", "integer", None),
        ("persons_note", "Nature des atteintes (sans nom : l'identité va aux autorités, hors plateforme)", "Nature of the harm (no names: identities go to the authorities, outside the platform)", "textarea", None),
    ]),
    ("health", "Santé publique", "Public health", ["HEALTH"], [
        ("persons_ill", "Personnes malades", "Persons ill", "integer", None), ("symptoms", "Signes", "Signs and symptoms", "textarea", None),
        ("ports_visited", "Ports visités dans les 30 jours", "Ports visited in the last 30 days", "text", None),
        ("quarantine", "Mise en quarantaine / isolement", "Quarantine / isolation", "boolean", None), ("mdh_filed", "Déclaration maritime de santé déposée", "Maritime Declaration of Health filed", "boolean", None),
    ]),
    ("equipment", "Équipement", "Equipment", ["EQUIPMENT", "PILOT_TRANSFER", "NAV_HAZARD", "MACHINERY"], [
        ("equipment_kind", "Équipement", "Equipment", "select", [("CRANE", "Grue / portique", "Crane / gantry"), ("ARM", "Bras de chargement", "Loading arm"), ("HOSE", "Flexible", "Hose"), ("ESD", "Arrêt d'urgence / liaison navire-terre", "ESD / ship-shore link"), ("FENDER", "Défense", "Fender"), ("WINCH", "Treuil / croc d'amarrage", "Winch / mooring hook"), ("GANGWAY", "Passerelle", "Gangway"), ("LADDER", "Échelle de pilote", "Pilot ladder"), ("LIGHT", "Feu / balise", "Light / beacon"), ("POWER", "Énergie / alimentation", "Power supply"), ("OTHER", "Autre", "Other")]),
        ("failure_mode", "Mode de défaillance", "Failure mode", "textarea", None), ("certificate_valid", "Certificat / contrôle périodique valide", "Certificate / periodic test valid", "select", YES_NO),
        ("equipment_out_of_service", "Mis hors service", "Taken out of service", "boolean", None),
    ]),
    ("damage", "Dommages", "Damage", ALL_OPS, [
        ("ship_damage", "Dommages au navire", "Damage to the ship", "select", [("NONE", "Aucun", "None"), ("MINOR", "Léger", "Minor"), ("SIGNIFICANT", "Important", "Significant"), ("MAJOR", "Majeur", "Major"), ("TOTAL_LOSS", "Perte totale", "Total loss")]),
        ("ship_damage_desc", "Description (navire)", "Description (ship)", "textarea", None),
        ("seaworthy", "Navire en état de naviguer", "Ship seaworthy", "select", YES_NO), ("towage_needed", "Remorquage / assistance nécessaire", "Towage / assistance needed", "boolean", None),
        ("port_damage_desc", "Dommages à l'installation portuaire (quai, défenses, équipements)", "Damage to the port facility (quay, fenders, equipment)", "textarea", None),
        ("third_party_damage", "Dommages aux tiers", "Third-party damage", "textarea", None),
        ("cost_estimate", "Coût estimé", "Estimated cost", "number", None), ("cost_currency", "Devise", "Currency", "text", None),
        ("class_notified", "Société de classification informée", "Classification society informed", "boolean", None), ("survey_required", "Visite exigée avant reprise", "Survey required before resuming", "boolean", None),
        ("operations_stopped_h", "Arrêt des opérations (heures)", "Operations stopped (hours)", "number", None),
    ]),
    ("response", "Intervention", "Response", ALL_OPS, [
        ("services_called", "Services appelés", "Services called", "multiselect", [("FIRE", "Sapeurs-pompiers", "Fire brigade"), ("AMBULANCE", "SAMU / ambulance", "Ambulance"), ("POLICE", "Police", "Police"), ("MRCC", "MRCC / garde-côtes / SAR", "MRCC / coast guard / SAR"), ("TUGS", "Remorqueurs", "Tugs"), ("OSRO", "Société de lutte antipollution", "Oil spill response organisation"), ("CLASS", "Société de classification", "Class society"), ("ENV", "Autorité de l'environnement", "Environment authority"), ("CUSTOMS", "Douane", "Customs"), ("OTHER", "Autre", "Other")]),
        ("plans_activated", "Plans activés", "Plans activated", "multiselect", [("SHIP_PLAN", "Plan d'urgence du navire", "Ship emergency plan"), ("SOPEP", "SOPEP / SMPEP", "SOPEP / SMPEP"), ("PORT_PLAN", "Plan d'urgence du port", "Port emergency plan"), ("OPRC", "Plan de lutte antipollution (OPRC)", "Oil pollution contingency plan (OPRC)"), ("MASS_CASUALTY", "Plan de secours à nombreuses victimes", "Mass casualty plan"), ("TERMINAL", "Plan d'urgence du terminal", "Terminal emergency plan")]),
        ("immediate_actions", "Mesures immédiates prises", "Immediate action taken", "textarea", None),
        ("situation_now", "Situation actuelle", "Present situation", "select", [("UNDER_CONTROL", "Maîtrisée", "Under control"), ("ONGOING", "En cours", "Ongoing"), ("ESCALATING", "S'aggrave", "Escalating")]),
        ("assistance_needed", "Assistance demandée à la capitainerie", "Assistance asked of the harbour master", "textarea", None),
    ]),
    ("notified", "Qui a été prévenu", "Who has been told", ALL_OPS, [
        ("notified", "Parties informées", "Parties informed", "multiselect", [("OWNER", "Armateur / compagnie (DPA)", "Owner / company (DPA)"), ("FLAG", "État du pavillon", "Flag State"), ("COASTAL", "État côtier / autorité maritime", "Coastal State / maritime authority"), ("CLASS", "Classification", "Class society"), ("PI", "Club P&I", "P&I club"), ("CHARTERER", "Affréteur", "Charterer"), ("TERMINAL", "Terminal", "Terminal"), ("PSC", "Contrôle par l'État du port", "Port State control"), ("INVESTIGATOR", "Organisme d'enquête sur les accidents", "Marine casualty investigator"), ("ENV", "Autorité de l'environnement", "Environment authority")]),
        ("first_notified_at", "Premier avis à la capitainerie (date et heure)", "First notice to the harbour master (date and time)", "datetime", None),
        ("dpa_name", "Personne désignée à terre (DPA) / contact compagnie", "Designated person ashore (DPA) / company contact", "text", None),
    ]),
    ("evidence", "Preuves à conserver", "Evidence to keep", ALL_OPS, [
        ("vdr_saved", "Enregistreur de données (VDR / S-VDR) sauvegardé — SOLAS V/20", "Voyage data recorder (VDR / S-VDR) saved — SOLAS V/20", "select", YES_NO),
        ("ais_saved", "Données AIS conservées", "AIS data kept", "boolean", None), ("cctv_saved", "Vidéosurveillance conservée", "CCTV kept", "boolean", None),
        ("logs_secured", "Journaux (bord, machine, cargaison, radio) conservés", "Logs (deck, engine, cargo, radio) secured", "boolean", None),
        ("statements", "Déclarations de témoins recueillies (nombre)", "Witness statements taken (number)", "integer", None),
        ("photos", "Photographies prises", "Photographs taken", "boolean", None), ("evidence_note", "Autres éléments conservés", "Other items kept", "textarea", None),
    ]),
    ("investigation", "Enquête et analyse (complétée par la capitainerie)", "Investigation and analysis (completed by the harbour master)", ALL_OPS, [
        ("investigation_kind", "Enquête", "Investigation", "select", [("NONE", "Aucune", "None"), ("INTERNAL", "Interne au port", "Port internal"), ("COMPANY", "Compagnie (ISM)", "Company (ISM)"), ("PORT_STATE", "État du port", "Port State"), ("FLAG_STATE", "État du pavillon", "Flag State"), ("CASUALTY_BODY", "Organisme d'enquête (Code MSC.255(84))", "Casualty investigation body (MSC.255(84))"), ("JOINT", "Conjointe", "Joint")]),
        ("investigation_lead", "Responsable de l'enquête", "Investigation lead", "text", None), ("investigation_ref", "Référence du rapport", "Report reference", "text", None),
        ("immediate_cause", "Cause immédiate", "Immediate cause", "textarea", None), ("root_cause", "Cause racine", "Root cause", "textarea", None),
        ("contributing", "Facteurs contributifs", "Contributing factors", "multiselect", [("FATIGUE", "Fatigue", "Fatigue"), ("COMMS", "Communication / langue", "Communication / language"), ("PROCEDURE", "Procédure absente ou non suivie", "Procedure missing or not followed"), ("MAINTENANCE", "Maintenance", "Maintenance"), ("TRAINING", "Formation / compétence", "Training / competence"), ("DESIGN", "Conception / ergonomie", "Design / ergonomics"), ("SUPERVISION", "Supervision / organisation", "Supervision / organisation"), ("WEATHER", "Conditions météo / mer", "Weather / sea"), ("EXTERNAL", "Facteur externe", "External factor")]),
        ("ism_nonconformity", "Non-conformité au code ISM (§9) relevée", "ISM Code non-conformity (§9) found", "boolean", None),
        ("plan_review_needed", "Plan d'urgence ou procédure à réviser", "Emergency plan or procedure to be revised", "boolean", None),
    ]),
    # ---- the security headings (SEC categories): filed in the security space, never in the registry
    ("security", "Sûreté — faits (ISPS)", "Security — the facts (ISPS)", ["SEC_*"], [
        ("security_level", "Niveau de sûreté en vigueur", "Security level in force", "select", [("1", "1", "1"), ("2", "2", "2"), ("3", "3", "3")]),
        ("side", "Côté concerné", "Side concerned", "select", [("SHIP", "Navire", "Ship"), ("FACILITY", "Installation portuaire", "Port facility"), ("INTERFACE", "Interface navire / installation", "Ship / facility interface"), ("TWO_SHIPS", "Deux navires (STS)", "Two ships (STS)")]),
        ("where_restricted", "Zone d'accès restreint concernée", "Restricted area concerned", "text", None),
        ("persons_count", "Personnes en cause (nombre)", "Persons involved (number)", "integer", None),
        ("persons_description", "Description des personnes (sans identité nominative superflue)", "Description of the persons", "textarea", None),
        ("weapons", "Armes, engins ou substances (nature, nombre)", "Weapons, devices or substances (kind, number)", "textarea", None),
        ("how_detected", "Comment découvert", "How it was detected", "text", None),
        ("threat_channel", "Canal de la menace", "Channel of the threat", "select", [("PHONE", "Téléphone", "Telephone"), ("RADIO", "Radio / VHF", "Radio / VHF"), ("EMAIL", "Courriel / message", "E-mail / message"), ("PERSON", "En personne", "In person"), ("OTHER", "Autre", "Other")]),
        ("ssas", "SSAS déclenché", "SSAS activated", "boolean", None), ("pfso_informed", "Agent de sûreté de l'installation (PFSO) informé", "PFSO informed", "boolean", None),
        ("sso_informed", "Agent de sûreté du navire (SSO) informé", "SSO informed", "boolean", None), ("cso_informed", "Agent de sûreté de la compagnie (CSO) informé", "CSO informed", "boolean", None),
        ("dos_in_force", "Déclaration de sûreté en vigueur", "Declaration of security in force", "boolean", None),
        ("authorities", "Autorités prévenues", "Authorities told", "multiselect", [("POLICE", "Police", "Police"), ("NAVY", "Marine / garde-côtes", "Navy / coast guard"), ("ADMIN", "Administration du pavillon", "Flag administration"), ("CONTRACTING_GOV", "Gouvernement contractant (autorité désignée)", "Contracting Government (designated authority)"), ("CUSTOMS", "Douane", "Customs"), ("INTEL", "Renseignement", "Intelligence")]),
        ("measures", "Mesures prises (relèvement du niveau, fouille, isolement, évacuation…)", "Measures taken (raised level, search, isolation, evacuation…)", "textarea", None),
        ("evidence_kept", "Éléments conservés (vidéo, registres, objets saisis)", "Evidence kept (video, logs, items seized)", "textarea", None),
        ("level_changed", "Niveau de sûreté relevé à la suite", "Security level raised afterwards", "boolean", None),
    ]),
    ("piracy", "Piraterie / vol à main armée", "Piracy / armed robbery", ["SEC_PIRACY", "SEC_SABOTAGE"], [
        ("position", "Position (latitude, longitude)", "Position (latitude, longitude)", "text", None), ("in_territorial_sea", "Dans les eaux territoriales / au port", "In territorial waters / in port", "select", [("PORT", "Au port", "In port"), ("TERRITORIAL", "Eaux territoriales", "Territorial sea"), ("HIGH_SEAS", "Haute mer", "High seas")]),
        ("attackers", "Assaillants (nombre, armes, embarcations)", "Attackers (number, weapons, craft)", "text", None),
        ("boarded", "Navire abordé", "Vessel boarded", "boolean", None), ("property_stolen", "Biens volés", "Property stolen", "textarea", None),
        ("crew_harmed", "Équipage blessé, pris en otage ou enlevé", "Crew injured, held hostage or kidnapped", "boolean", None), ("action_by_ship", "Mesures du navire (citadelle, manœuvre, appel)", "Ship's response (citadel, manoeuvre, call)", "textarea", None),
    ]),
]
SECTION = {s[0]: s for s in SECTIONS}


def sections_for(category: str) -> list[tuple]:
    """The headings that apply to a category, in the order of the form."""
    out = []
    security = is_security(category)
    for key, fr, en, applies, fields in SECTIONS:
        if applies == ALL_OPS:
            ok = not security or key in ("response", "evidence", "notified")
        elif applies == ["SEC_*"]:
            ok = security
        else:
            ok = category in applies
        if ok and not (security and key in ("conditions", "damage", "investigation") and False):
            out.append((key, pick(fr, en), fields))
    return out


def fields_for(category: str) -> list[dict]:
    """The flat list of fields (section, key, label, type, choices) of a category's form."""
    out = []
    for section, title, fields in sections_for(category):
        for key, fr, en, ftype, options in fields:
            out.append({"section": section, "section_title": title, "key": key, "label": pick(fr, en), "type": ftype,
                        "choices": [(o[0], pick(o[1], o[2])) for o in (options or [])]})
    return out


# ------------------------------------------------------------------------------------------------ activities
# (code, family, domain, fr, en, reference, interval_days, max_gap_days, hours, confidential, organiser_roles, invite_roles,
#  agenda [(fr, en)], criteria [(fr, en)])
EXERCISE_CRITERIA = [
    ("Alerte donnée et reçue dans les délais", "Alert given and received in time"), ("Chaîne de commandement claire, rôles tenus", "Chain of command clear, roles held"),
    ("Moyens engagés et utilisables", "Means deployed and usable"), ("Communications (VHF, téléphone, alerte) opérantes", "Communications (VHF, telephone, alarm) working"),
    ("Plan appliqué tel qu'écrit", "Plan applied as written"), ("Sécurité des participants maintenue", "Participants' safety kept"),
]
MEETING_AGENDA = [("Ouverture, quorum, approbation du dernier compte rendu", "Opening, quorum, approval of the last minutes"),
                  ("Suivi des actions décidées", "Follow-up of actions decided"), ("Incidents et presque-accidents depuis la dernière réunion", "Incidents and near misses since the last meeting"),
                  ("Points à l'ordre du jour", "Items on the agenda"), ("Décisions, actions, responsables, échéances", "Decisions, actions, owners, deadlines"), ("Date de la prochaine réunion", "Date of the next meeting")]
# The reference text of each kind of activity as an English reader finds it (1.9). The catalogue below carries the French
# one; where the two are the same (a code and its articles) the entry is left out.
REFERENCE_EN = {
    "EX_PFSP_DRILL": "ISPS Code B/18.5 — at least every three months",
    "EX_PFSP_FULL": "ISPS Code B/18.6 — at least once each calendar year, no more than 18 months between two",
    "EX_TABLETOP_SEC": "ISPS Code B/18.6 — tabletop exercise or seminar",
    "EX_OPRC": "OPRC 1990 art. 6 — exercise programme; port emergency plan",
    "EX_FIRE": "SOLAS II-2 (ship) · emergency plan of the port / of the terminal",
    "EX_EVAC": "Emergency plan of the port / of the terminal",
    "EX_MOB_SAR": "SOLAS III · SAR Convention",
    "EX_MEDICAL": "Port emergency plan · IHR 2005",
    "EX_HAZMAT": "Terminal emergency plan · ISGOTT · IMDG",
    "EX_STS_EMERG": "OCIMF STS Guide · port emergency plan",
    "EX_COMMS": "Emergency plan · SOLAS XI-2/6 (SSAS)",
    "TR_FIREFIGHT": "Emergency plan · SOLAS II-2",
    "TR_INDUCTION": "Port regulations · ISM",
    "AU_HSE": "ISM (principle) · port management plan",
    "IN_MOORING": "OCIMF MEG4 · maintenance programme",
    "IN_EMERGENCY_EQ": "Emergency plan · OPRC",
    "MT_HSE_COMMITTEE": "Port regulations · ISM (principle)",
    "MT_PORT_COMMUNITY": "FAL Convention (facilitation)",
    "MT_PREOP": "ISGOTT · OCIMF MEG4 · ship/shore safety checklist",
    "MT_DEBRIEF": "ISM 9 · Casualty Investigation Code MSC.255(84)",
    "MT_CRISIS": "Port emergency plan",
}
ACTIVITY_TYPES = [
    ("EX_PFSP_DRILL", "EXERCISE", "SECURITY", "Exercice de sûreté de l'installation portuaire", "Port facility security drill", "ISPS Code B/18.5 — au moins tous les trois mois", 90, 120, 2, True, ["SUR", "CAP", "APO"], ["SUR", "CAP", "TER"], [], EXERCISE_CRITERIA),
    ("EX_PFSP_FULL", "EXERCISE", "SECURITY", "Exercice de sûreté en vraie grandeur (installation et autorités)", "Full-scale security exercise (facility and authorities)", "ISPS Code B/18.6 — au moins une fois par année civile, 18 mois au plus entre deux", 365, 548, 6, True, ["SUR", "CAP", "APO"], ["SUR", "CAP", "APO", "TER", "SVC", "ADM"], [], EXERCISE_CRITERIA),
    ("EX_TABLETOP_SEC", "EXERCISE", "SECURITY", "Exercice sur table (sûreté)", "Tabletop exercise (security)", "ISPS Code B/18.6 — exercice sur table ou séminaire", 180, 270, 3, True, ["SUR", "CAP", "APO"], ["SUR", "CAP", "APO", "TER"], [], EXERCISE_CRITERIA),
    ("EX_OPRC", "EXERCISE", "POLLUTION", "Exercice de lutte contre la pollution (déploiement de barrages, récupération)", "Pollution response exercise (boom deployment, recovery)", "OPRC 1990 art. 6 — programme d'exercices ; plan d'urgence du port", 180, 365, 4, False, ["CAP", "APO", "TER"], ["CAP", "APO", "TER", "SVC", "PRE"], [], EXERCISE_CRITERIA),
    ("EX_FIRE", "EXERCISE", "FIRE", "Exercice incendie (quai, terminal, navire à quai)", "Fire exercise (quay, terminal, ship alongside)", "SOLAS II-2 (navire) · plan d'urgence du port / du terminal", 90, 180, 3, False, ["CAP", "TER", "APO"], ["CAP", "TER", "SVC"], [], EXERCISE_CRITERIA),
    ("EX_EVAC", "EXERCISE", "SAFETY", "Exercice d'évacuation et de rassemblement", "Evacuation and muster exercise", "Plan d'urgence du port / du terminal", 180, 365, 2, False, ["CAP", "TER", "APO"], ["CAP", "TER"], [], EXERCISE_CRITERIA),
    ("EX_MOB_SAR", "EXERCISE", "SAFETY", "Exercice homme à la mer / sauvetage", "Man-overboard / rescue exercise", "SOLAS III · Convention SAR", 180, 365, 3, False, ["CAP", "SVC", "APO"], ["CAP", "SVC"], [], EXERCISE_CRITERIA),
    ("EX_MEDICAL", "EXERCISE", "SAFETY", "Exercice médical et d'évacuation sanitaire", "Medical emergency and medevac exercise", "Plan d'urgence du port · RSI 2005", 365, 548, 3, False, ["CAP", "APO", "ADM"], ["CAP", "ADM", "TER"], [], EXERCISE_CRITERIA),
    ("EX_HAZMAT", "EXERCISE", "POLLUTION", "Exercice fuite de produit / matières dangereuses", "Product release / hazardous materials exercise", "Plan d'urgence du terminal · ISGOTT · IMDG", 180, 365, 3, False, ["TER", "CAP", "APO"], ["TER", "CAP", "SVC"], [], EXERCISE_CRITERIA),
    ("EX_STS_EMERG", "EXERCISE", "SAFETY", "Exercice d'urgence STS / accostage à couple (rupture d'amarres, déhalage d'urgence)", "STS / double-banking emergency exercise (mooring failure, emergency unberthing)", "OCIMF STS Guide · plan d'urgence du port", 365, 548, 4, False, ["CAP", "APO", "SVC"], ["CAP", "SVC", "TER", "PRE"], [], EXERCISE_CRITERIA),
    ("EX_COMMS", "EXERCISE", "SAFETY", "Test des communications d'urgence (VHF, alerte, SSAS d'essai)", "Emergency communications test (VHF, alarm, test SSAS)", "Plan d'urgence · SOLAS XI-2/6 (SSAS)", 30, 45, 1, False, ["CAP", "SUR"], ["CAP", "SUR", "SVC"], [], EXERCISE_CRITERIA),
    ("TR_SECURITY", "TRAINING", "SECURITY", "Formation sûreté du personnel de l'installation", "Security training of facility personnel", "ISPS Code A/18 · B/18.1–18.4", 365, 548, 4, True, ["SUR", "CAP"], ["SUR", "TER"], [], []),
    ("TR_FIREFIGHT", "TRAINING", "FIRE", "Formation lutte contre l'incendie", "Fire-fighting training", "Plan d'urgence · SOLAS II-2", 365, None, 4, False, ["CAP", "TER", "APO"], ["CAP", "TER", "SVC"], [], []),
    ("TR_SPILL", "TRAINING", "POLLUTION", "Formation à la lutte antipollution", "Pollution response training", "OPRC 1990 art. 6", 365, None, 4, False, ["CAP", "APO", "TER"], ["CAP", "TER", "SVC", "PRE"], [], []),
    ("TR_INDUCTION", "TRAINING", "SAFETY", "Accueil sécurité (nouveaux arrivants, prestataires)", "Safety induction (new staff, contractors)", "Règlement du port · ISM", None, None, 1, False, ["CAP", "TER", "APO"], ["TER", "PRE"], [], []),
    ("AU_PFSP", "AUDIT", "SECURITY", "Audit interne du plan de sûreté de l'installation (PFSP)", "Internal audit of the port facility security plan (PFSP)", "ISPS Code A/16 · B/16.", 365, 548, 6, True, ["SUR", "CAP"], ["SUR", "CAP"], [], []),
    ("AU_HSE", "AUDIT", "SAFETY", "Audit sécurité-environnement du port", "Port safety and environment audit", "ISM (principe) · plan de gestion du port", 365, 730, 8, False, ["CAP", "APO", "DIR"], ["CAP", "APO", "TER"], [], []),
    ("IN_MOORING", "INSPECTION", "SAFETY", "Inspection des postes d'amarrage, défenses et équipements de quai", "Inspection of berths, fenders and quay equipment", "OCIMF MEG4 · programme de maintenance", 90, 120, 3, False, ["CAP", "APO", "TER"], ["CAP", "TER"], [], []),
    ("IN_EMERGENCY_EQ", "INSPECTION", "SAFETY", "Inspection des équipements d'urgence (extincteurs, barrages, balises)", "Inspection of emergency equipment (extinguishers, booms, beacons)", "Plan d'urgence · OPRC", 30, 45, 2, False, ["CAP", "TER"], ["CAP", "TER"], [], []),
    ("MT_SECURITY_COMMITTEE", "MEETING", "SECURITY", "Comité de sûreté de l'installation portuaire", "Port facility security committee", "ISPS Code A/17 · B/16.", 90, 180, 2, True, ["SUR", "CAP", "APO"], ["SUR", "CAP", "APO", "TER", "ADM"], MEETING_AGENDA, []),
    ("MT_HSE_COMMITTEE", "MEETING", "SAFETY", "Comité sécurité, santé et environnement du port", "Port safety, health and environment committee", "Règlement du port · ISM (principe)", 90, 180, 2, False, ["CAP", "APO", "DIR"], ["CAP", "APO", "TER", "SVC", "ADM", "AGE"], MEETING_AGENDA, []),
    ("MT_PORT_COMMUNITY", "MEETING", "OTHER", "Réunion de la communauté portuaire", "Port community meeting", "Convention FAL (facilitation)", 90, None, 2, False, ["CAP", "APO", "DIR"], ["CAP", "APO", "AGE", "TER", "SVC", "ADM"], MEETING_AGENDA, []),
    ("MT_PREOP", "MEETING", "SAFETY", "Réunion de pré-opération / SIMOPS de l'escale", "Pre-operation / SIMOPS meeting of a call", "ISGOTT · OCIMF MEG4 · liste de contrôle navire-terre", None, None, 1, False, ["CAP", "TER", "SVC", "AGE"], ["CAP", "TER", "SVC", "AGE", "INS"], [
        ("Plan d'opération, séquence et débits", "Operation plan, sequence and rates"), ("Opérations simultanées (SIMOPS) et zones d'exclusion", "Simultaneous operations (SIMOPS) and exclusion zones"),
        ("Communications, arrêt d'urgence, signaux", "Communications, emergency shutdown, signals"), ("Conditions météo limites et critères d'arrêt", "Weather limits and stop criteria"), ("Plan d'urgence et rassemblement", "Emergency plan and muster")], []),
    ("MT_DEBRIEF", "MEETING", "SAFETY", "Retour d'expérience (après exercice ou incident)", "Debrief / lessons learned (after an exercise or incident)", "ISM 9 · Code d'enquête MSC.255(84)", None, None, 2, False, ["CAP", "APO", "SUR", "TER"], ["CAP", "APO", "TER", "SVC"], [
        ("Rappel des faits", "Account of the facts"), ("Ce qui a fonctionné", "What worked"), ("Ce qui n'a pas fonctionné et pourquoi", "What did not work and why"), ("Actions correctives et préventives", "Corrective and preventive actions")], []),
    ("MT_CRISIS", "MEETING", "OTHER", "Cellule de crise", "Crisis cell", "Plan d'urgence du port", None, None, 1, False, ["CAP", "APO", "SUR"], ["CAP", "APO", "SUR", "TER", "SVC"], [
        ("Situation", "Situation"), ("Moyens engagés et disponibles", "Means engaged and available"), ("Décisions et ordres", "Decisions and orders"), ("Communication aux parties et aux autorités", "Communication to the parties and the authorities"), ("Prochain point", "Next update")], []),
]
FAMILIES = [("EXERCISE", "Exercice", "Exercise"), ("TRAINING", "Formation", "Training"), ("AUDIT", "Audit", "Audit"), ("INSPECTION", "Inspection", "Inspection"), ("MEETING", "Réunion", "Meeting")]
DOMAINS = [("SAFETY", "Sécurité", "Safety"), ("SECURITY", "Sûreté (ISPS)", "Security (ISPS)"), ("POLLUTION", "Pollution", "Pollution"), ("FIRE", "Incendie", "Fire"), ("OTHER", "Autre", "Other")]
