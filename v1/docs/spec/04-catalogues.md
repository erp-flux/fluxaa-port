# 4. Catalogues de référence
> Chapitre **généré** par `python manage.py generate_spec` à partir du code livré — ne pas modifier à la main : modifier le code (modèles, catalogue, formulaires, vues, API) puis régénérer.

Contenu chargé dans chaque port par `bootstrap_ports` (`apps/registry/catalog.py`), puis modifiable par l'administrateur fonctionnel sans code (gabarits versionnés, types, causes, points d'arrêt). Les codes sont stables : ils sont cités par les points d'arrêt, les demandes et les documents.

## 4.1 Échéances relatives (`TIMING`)

| Code | Ancre | Décalage (min) | Libellé FR / EN |
|---|---|---|---|
| `NOM` | NOM | 0 | à la nomination / at nomination |
| `ETA-7j` | ETA | -10080 | ETA − 7 j / ETA − 7 d |
| `ETA-5j` | ETA | -7200 | ETA − 5 j / ETA − 5 d |
| `ETA-72h` | ETA | -4320 | ETA − 72 h / ETA − 72 h |
| `ETA-48h` | ETA | -2880 | ETA − 48 h / ETA − 48 h |
| `ETA-24h` | ETA | -1440 | ETA − 24 h / ETA − 24 h |
| `ETA-12h` | ETA | -720 | ETA − 12 h / ETA − 12 h |
| `ETA` | ETA | 0 | à l'arrivée / on arrival |
| `ETA+2h` | ETA | 120 | ETA + 2 h / ETA + 2 h |
| `ETA+4h` | ETA | 240 | ETA + 4 h / ETA + 4 h |
| `ETB-48h` | ETB | -2880 | ETB − 48 h / ETB − 48 h |
| `ETB-24h` | ETB | -1440 | ETB − 24 h / ETB − 24 h |
| `ETB-12h` | ETB | -720 | ETB − 12 h / ETB − 12 h |
| `ETB-6h` | ETB | -360 | ETB − 6 h / ETB − 6 h |
| `ETB-2h` | ETB | -120 | ETB − 2 h / ETB − 2 h |
| `ATB+2h` | ATB | 120 | ATB + 2 h / ATB + 2 h |
| `T0-5j` | T0 | -7200 | T0 − 5 j / T0 − 5 d |
| `T0-72h` | T0 | -4320 | T0 − 72 h / T0 − 72 h |
| `T0-48h` | T0 | -2880 | T0 − 48 h / T0 − 48 h |
| `T0-24h` | T0 | -1440 | T0 − 24 h / T0 − 24 h |
| `T0-6h` | T0 | -360 | T0 − 6 h / T0 − 6 h |
| `T0-2h` | T0 | -120 | T0 − 2 h / T0 − 2 h |
| `T0` | T0 | 0 | avant T0 / before T0 |
| `T1-1h` | T1 | -60 | T1 − 1 h / T1 − 1 h |
| `T1` | T1 | 0 | fin d'opération / end of operation |
| `T1+1h` | T1 | 60 | T1 + 1 h / T1 + 1 h |
| `T1+2h` | T1 | 120 | T1 + 2 h / T1 + 2 h |
| `T1+4h` | T1 | 240 | T1 + 4 h / T1 + 4 h |
| `T1+8h` | T1 | 480 | T1 + 8 h / T1 + 8 h |
| `T1+12h` | T1 | 720 | T1 + 12 h / T1 + 12 h |
| `T1+24h` | T1 | 1440 | T1 + 24 h / T1 + 24 h |
| `NOR+6h` | NOR | 360 | NOR + 6 h / NOR + 6 h |
| `ATD` | ATD | 0 | avant ATD / before ATD |
| `ATD-4h` | ATD | -240 | ATD − 4 h / ATD − 4 h |
| `ATD-2h` | ATD | -120 | ATD − 2 h / ATD − 2 h |
| `ATD+24h` | ATD | 1440 | ATD + 24 h / ATD + 24 h |
| `ATD+15j` | ATD | 21600 | ATD + 15 j / ATD + 15 d |
| `ATD+30j` | ATD | 43200 | ATD + 30 j / ATD + 30 d |
| `EVT` | — (événement) | 0 | événement / event |
| `CONT` | — (événement) | 0 | en continu / continuous |
| `NOW` | — (événement) | 0 | immédiat / immediate |
| `CP` | — (événement) | 0 | selon C/P / per C/P |
| `DAILY` | — (événement) | 0 | quotidien / daily |
| `PHASE` | — (événement) | 0 | par phase / per phase |
| `DUR` | — (événement) | 0 | pendant la configuration / throughout |
| `DELIV` | — (événement) | 0 | à la livraison / on delivery |

Ancres : NOM nomination (création de l'escale), ETA, ETB, ATB, T0, T1, NOR, ATD. Un décalage négatif précède l'ancre. Les échéances sont recalculées en cascade à chaque révision des heures.

## 4.2 Gabarits d'escale et tâches (`TEMPLATES`)

Natures : D décision · F fourniture (document) · S saisie (jalon ou mesure) · R réalisation · Cs contresignature ; criticité : B bloquante (point d'arrêt) · N normale. Les colonnes « demande », « jalons » et « document » relient la tâche à l'objet qui la fait automatiquement.

### `M0` — Socle commun / Common base

Nature : BASE · ordre 0 · zones : toutes zones · Instancié pour toute escale, quelle que soit l'opération.

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `M0:01` | Nomination et déclaration | AGE | R | à la nomination | B | N2 | Créer l'escale et inviter les parties prenantes / Create the call and invite the stakeholders | auto `call.created` | jamais sans objet | FLX-SPEC-001 règle 1 — l'agence crée l'escale |
| `M0:02` | Nomination et déclaration | AGE | F | ETA − 7 j | B | N2 | Fournir le jeu de données navire : Q88 ou VPQ pour un pétrolier, fiche de particularités et plans pour tout autre navire (grues, rampes, cales) / Provide the vessel dataset: Q88 or VPQ for a tanker, ship's particulars and plans for any other vessel (cranes, ramps, holds) | document `Q88` |  | PRO-MAR-001 §3.2 — dossier navire / OCIMF |
| `M0:03` | Nomination et déclaration | NAV + AGE | F | ETA − 72 h | B | N2 | Fournir les certificats statutaires et d'assurance — validité contrôlée à la date de départ prévue / Provide statutory and insurance certificates — validity checked against the planned departure date | document `CERTIFICATES` |  | SOLAS / MARPOL / CLC — certificats statutaires |
| `M0:04` | Nomination et déclaration | COM | F | ETA − 72 h | N | N2 | Fournir l'extrait de recap ou de charte-partie et les clauses d'escale / Provide the recap or charter-party extract and the port-call clauses | document `CP_RECAP` |  |  |
| `M0:05` | Nomination et déclaration | AGE | C | ETA − 72 h | B | N2 | Confirmer le contrôle des listes de sanctions (navire, armateur, affréteur, cargaison, origine) / Confirm the sanctions screening (vessel, owner, charterer, cargo, origin) |  |  | Obligations de sanctions / sanctions compliance |
| `M0:06` | Nomination et déclaration | TER | F | ETA − 7 j | B | N2 | Demander l'acceptation du navire (vetting) avec rapport SIRE/CDI, historique PSC, trois dernières cargaisons / Request vessel acceptance (vetting) with SIRE/CDI report, PSC history, last three cargoes | demande `VESSEL_ACCEPTANCE` (submit) |  | PRO-MAR-001 §3.2.2.1 — circuit de vetting |
| `M0:07` | Nomination et déclaration | CAP + APO | D | ETA − 5 j | B | N2 | Décider l'acceptation du navire, avec durée de validité et conditions — motif de refus en N3 / Decide vessel acceptance, with validity and conditions — refusal reason is N3 | demande `VESSEL_ACCEPTANCE` (decide) |  | PRO-MAR-001 §3.2.2.1 — acceptation du navire |
| `M0:08` | Nomination et déclaration | AGE | R | ETA − 72 h | B | N2 | Déclarer l'escale et solliciter le green light / Declare the call and request the green light | auto `call.declared` |  | Règlement d'exploitation du port — déclaration d'escale |
| `M0:09` | Nomination et déclaration | CAP | D | ETA − 48 h | B | N2 | Accorder le green light de la capitainerie / Grant the harbour master's green light | demande `GREEN_LIGHT` (decide) |  | PRO-MAR-001 — green light de la capitainerie |
| `M0:09b` | Nomination et déclaration | SUR | C | ETA − 24 h | B | N2 | Donner le feu vert de la base navale / sûreté à l'entrée du navire dans les eaux du port / Give the naval base / security green light for the vessel's entry into the port waters |  |  | Sûreté portuaire — contrôle d'accès des navires (ISPS, autorité navale) |
| `M0:09c` | Nomination et déclaration | TER | C | ETB − 6 h | B | N2 | Donner le feu vert du terminal : bacs ou aires, lignes ou moyens de manutention et personnel prêts / Give the terminal's green light: tanks or yards, lines or handling means and staff ready |  | zones JETTY/SPM | PRO-MAR-001 — mise à disposition du terminal |
| `M0:09d` | Nomination et déclaration | COM | C | ETB − 6 h | B | N2 | Donner le feu vert commercial : cargaison libérée, instruction d'opérer donnée au navire et au terminal / Give the commercial green light: cargo released, instruction to operate given to the vessel and the terminal |  |  | Charte-partie / contrat de vente — libération de la cargaison |
| `M0:10` | Nomination et déclaration | AGE | F | ETA − 72 h | B | N2 | Demander le poste et le créneau / Request the berth and the slot | demande `BERTH` (submit) |  | Règlement d'exploitation — attribution des postes |
| `M0:11` | Nomination et déclaration | APO | D | ETA − 24 h | B | N2 | Attribuer le poste et le créneau / Assign the berth and the slot | demande `BERTH` (decide) |  | PRO-MAR-001 — attribution du poste |
| `M0:12` | Nomination et déclaration | CAP + TER | F | ETA − 24 h | N | N2 | Publier les conditions limites d'exploitation du poste (vent, houle, courant, visibilité) / Publish the berth operating limits (wind, swell, current, visibility) | document `BERTH_LIMITS` | zones JETTY/SPM |  |
| `M0:13` | Nomination et déclaration | AGE | F | ETA − 24 h | B | N2 | Enregistrer la preuve de dépôt des formulaires FAL au guichet unique — le dépôt lui-même reste hors plateforme / Record proof of filing of the FAL forms with the single window — the filing itself stays outside the platform | document `FAL_PROOF` |  | Convention FAL |
| `M0:14` | Nomination et déclaration | NAV | F | ETA − 24 h | B | N2 | Transmettre la déclaration maritime de santé / Send the maritime declaration of health | document `MDH` |  | RSI 2005 — déclaration maritime de santé |
| `M0:15` | Nomination et déclaration | NAV | F | ETA − 72 h | B | N2 | Notifier les eaux de ballast : volumes, origine, méthode de conformité / Notify ballast water: volumes, origin, compliance method | document `BALLAST_NOTIFICATION` |  | Convention BWM |
| `M0:16` | Nomination et déclaration | AGE | F | ETA − 24 h | N | N2 | Notification préalable de remise de déchets / Advance notification of waste delivery | demande `WASTE_COLLECTION` (submit) |  |  |
| `M0:17` | Nomination et déclaration | SUR | R | ETA − 24 h | B | N2 | Communiquer le niveau de sûreté ISPS applicable / Communicate the applicable ISPS security level |  |  | Code ISPS |
| `M0:18` | Nomination et déclaration | SVC | C | ETB − 12 h | B | N2 | Réserver et confirmer pilote, remorqueurs, lamaneurs / Book and confirm pilot, tugs and mooring gang | demande `MARINE_SERVICES` (decide) | zones JETTY/SPM | Règlement de pilotage — pilotage obligatoire |
| `M0:19` | Nomination et déclaration | AGE | C | ETB − 12 h | N | N2 | Réserver surveyor, laboratoire et prestataires / Book surveyor, laboratory and providers |  |  |  |
| `M0:20` | Arrivée et mise à disposition | NAV | R | événement | B | N2 | Enregistrer l'arrivée à la limite du port — corroboration AIS / Record arrival at the port limit — AIS corroboration | jalons `ARRIVAL` |  | PRO-MAR-001 — arrivée |
| `M0:21` | Arrivée et mise à disposition | ADM | D | ETA + 2 h | B | N2 | Accorder la libre pratique / Grant free pratique | demande `FREE_PRATIQUE` (decide) |  | RSI 2005 — libre pratique |
| `M0:22` | Arrivée et mise à disposition | ADM | D | ETA + 4 h | B | N2 | Traiter les formalités douanières et d'immigration ; relever les scellés / Process customs and immigration formalities; check the seals | demande `CUSTOMS_IMMIGRATION` (decide) |  | Code des douanes / immigration |
| `M0:23` | Arrivée et mise à disposition | AGE | F | selon C/P | B | N1 | Remettre la NOR aux destinataires désignés par la charte-partie — visibilité N1 / Tender the NOR to the recipients named in the charter party — N1 visibility | jalons `NOR_TENDERED` |  | Charte-partie — remise de la NOR |
| `M0:24` | Arrivée et mise à disposition | TER + COM | S | NOR + 6 h | N | N2 | Accuser réception de la NOR / Acknowledge the NOR | jalons `NOR_TENDERED` | conjointe |  |
| `M0:25` | Arrivée et mise à disposition | CAP | D | ETB − 2 h | B | N2 | Délivrer l'autorisation de mouvement / Issue the movement authorization | demande `MOVEMENT` (decide) | zones JETTY/SPM | PRO-MAR-001 — autorisation de mouvement |
| `M0:26` | Accostage et interface navire/terre | SVC + NAV | R | événement | B | N2 | Enregistrer pilote à bord, première amarre, all fast, passerelle en place / Record pilot on board, first line, all fast, gangway in place | jalons `PILOT_ON_BOARD_ARR`, `FIRST_LINE`, `ALL_FAST`, `GANGWAY` | zones JETTY/SPM | PRO-MAR-001 — accostage |
| `M0:27` | Accostage et interface navire/terre | TER + NAV | S | ATB + 2 h | B | N2 | Tenir la réunion pré-transfert et signer le compte rendu / Hold the pre-transfer meeting and sign the minutes |  | conjointe, zones JETTY/SPM | ISGOTT — réunion pré-transfert |
| `M0:28` | Accostage et interface navire/terre | TER + NAV | S | avant T0 | B | N2 | Compléter et signer conjointement la liste de contrôle navire/terre / Complete and jointly sign the ship/shore safety checklist |  | conjointe, jamais sans objet, zones JETTY/SPM | ISGOTT chap. 26 — SSSCL ; Code BLU — liste de contrôle vrac sec |
| `M0:29` | Accostage et interface navire/terre | TER + NAV | R | avant T0 | B | N2 | Réaliser et consigner l'essai d'arrêt d'urgence / Perform and record the emergency shutdown test | jalons `ESD_TEST` | jamais sans objet, zones JETTY/SPM | ISGOTT — essai ESD |
| `M0:30` | Accostage et interface navire/terre | SUR + NAV | S | ATB + 2 h | N | N2 | Établir la déclaration de sûreté si requise / Establish the declaration of security if required |  | conjointe |  |
| `M0:31` | Accostage et interface navire/terre | TER | C | avant T0 | B | N2 | Confirmer la mise en sécurité du poste : dalots obturés, plateaux, kit antipollution, moyens incendie / Confirm berth safety: scuppers plugged, drip trays, spill kit, firefighting means |  | zones JETTY/SPM | ISGOTT / MARPOL — prévention de la pollution |
| `M0:31b` | Accostage et interface navire/terre | TER | C | avant T0 | B | N2 | Confirmer la mise en sécurité du poste : aires balisées, éclairage, moyens de levage contrôlés, moyens incendie, accès / Confirm berth safety: areas marked out, lighting, lifting gear checked, firefighting means, access |  | zones JETTY/SPM | Convention OIT n° 152 / Recueil BIT — sécurité et santé dans les ports |
| `M0:32` | Clôture et appareillage | PRE | F | avant ATD | B | N2 | Remettre les déchets et fournir le bordereau de réception / Deliver the waste and issue the waste receipt | jalons `WASTE_DELIVERED` |  | MARPOL — installations de réception |
| `M0:33` | Clôture et appareillage | ADM | D | ATD − 4 h | B | N2 | Traiter les formalités de sortie / Process outward formalities | demande `OUTWARD_FORMALITIES` (decide) |  | Code des douanes — formalités de sortie |
| `M0:34` | Clôture et appareillage | CAP | D | ATD − 2 h | B | N2 | Délivrer le congé de départ / Issue the departure clearance | demande `DEPARTURE_CLEARANCE` (decide) |  | PRO-MAR-001 — congé de départ |
| `M0:35` | Clôture et appareillage | SVC + NAV | R | événement | B | N2 | Enregistrer pilote à bord, dernière amarre larguée, appareillage / Record pilot on board, last line released, departure | jalons `PILOT_ON_BOARD_DEP`, `LAST_LINE`, `DEPARTED` | zones JETTY/SPM | PRO-MAR-001 — appareillage |
| `M0:35b` | Clôture et appareillage | NAV | R | événement | B | N2 | Enregistrer l'appareillage de la rade ou de la zone STS / Record departure from the roads or the STS area | jalons `DEPARTED` | zones ANCHORAGE/STS_AREA | PRO-MAR-001 — appareillage |
| `M0:36` | Clôture et appareillage | AGE + NAV/TER | F | ATD + 24 h | B | N2 | Produire le rapport des faits consolidé et le faire signer / Produce the consolidated statement of facts and have it signed | document `SOF` | jamais sans objet | PRO-MAR-001 — rapport des faits |
| `M0:37` | Clôture et appareillage | AGE | F | ATD + 24 h | N | N2 | Transmettre le time sheet / Send the time sheet | document `TIME_SHEET` |  |  |
| `M0:38` | Clôture et appareillage | AGE | F | ATD + 15 j | N | N2 | Transmettre le compte d'escale final avec justificatifs / Send the final port-call account with supporting documents | document `PORT_ACCOUNT` |  |  |
| `M0:39` | Clôture et appareillage | AGE + CAP | C | ATD + 30 j | B | N2 | Clôturer l'escale — refusé si contestation ouverte non tracée / Close the call — refused while a dispute is open |  | conjointe, jamais sans objet | FLX-CDC-001 EF-4.3 — clôture |

### `M1` — Déchargement (import) / Discharge (import)

Nature : OPERATION · ordre 1 · zones : JETTY, SPM · En complément de M0.

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `M1:1.01` |  | AGE | F | ETA − 7 j | B | N2 | Fournir l'autorisation d'importation du produit / Provide the product import authorization | document `IMPORT_AUTH` |  | Réglementation des importations pétrolières |
| `M1:1.02` |  | NAV | F | ETB − 24 h | B | N2 | Fournir le plan de déchargement et de ballastage / Provide the discharge and ballasting plan | document `DISCHARGE_PLAN` |  | ISGOTT — plan de cargaison |
| `M1:1.03` |  | TER | R | ETB − 12 h | B | N2 | Confirmer le creux disponible, l'alignement des bacs et la ligne dédiée / Confirm available ullage, tank line-up and dedicated line |  |  | PRO-MAR-001 — préparation terminal |
| `M1:1.04` |  | NAV | R | avant T0 | B | N2 | Confirmer la disponibilité du gaz inerte et la teneur en oxygène / Confirm inert gas availability and oxygen content |  |  | SOLAS II-2 / ISGOTT — gaz inerte |
| `M1:1.05` |  | INS + NAV/TER | R | avant T0 | B | N2 | Réaliser le jaugeage initial à bord — creux, températures, eau libre, densité / Perform initial gauging on board — ullages, temperatures, free water, density | jalons `INITIAL_GAUGING` |  | API MPMS — jaugeage |
| `M1:1.06` |  | TER + INS | R | avant T0 | B | N2 | Relever les jauges des bacs récepteurs ou les index compteurs / Read receiving tank gauges or meter totalisers |  |  | API MPMS — mesurage à terre |
| `M1:1.07` |  | INS | R | avant T0 | B | N2 | Prélever, sceller et étiqueter les échantillons / Draw, seal and label the samples |  |  | API MPMS 8 — échantillonnage |
| `M1:1.08` |  | INS | R | avant T0 | N | N2 | Calculer la quantité de départ et la comparer au connaissement / Compute the opening quantity and compare it with the bill of lading |  |  |  |
| `M1:1.09` |  | TER | R | événement | B | N2 | Enregistrer le raccordement des bras ou flexibles / Record connection of the arms or hoses | jalons `HOSES_CONNECTED` |  | ISGOTT — raccordement |
| `M1:1.10` |  | TER + NAV | R | événement | B | N2 | Enregistrer le démarrage et l'atteinte du débit de régime / Record start and full rate reached | jalons `TRANSFER_START`, `FULL_RATE` |  | PRO-MAR-001 — démarrage du transfert |
| `M1:1.11` |  | TER + NAV | R | en continu | B | N2 | Renseigner le journal de pompage — pression au collecteur, débit, température / Keep the pumping log — manifold pressure, rate, temperature |  | continue | ISGOTT — surveillance du transfert |
| `M1:1.12` |  | ANY | R | immédiat | B | N2 | Déclarer chaque interruption : début, fin et cause en liste fermée / Declare every interruption: start, end and cause from the closed list |  | continue | FLX-SPEC-001 §7 — événement 18 |
| `M1:1.13` |  | TER + NAV | R | événement | B | N2 | Enregistrer l'assèchement, la fin de transfert et la vidange des lignes / Record stripping, end of transfer and line draining | jalons `TOPPING_OFF`, `TRANSFER_END`, `LINES_DRAINED` |  | PRO-MAR-001 — fin de transfert |
| `M1:1.14` |  | INS | F | T1 + 2 h | B | N2 | Produire le certificat de citernes vides ou le constat contradictoire de ROB / Issue the empty-tanks certificate or the joint ROB statement | document `EMPTY_TANKS_CERT` |  | API MPMS — ROB |
| `M1:1.15` |  | INS + NAV/TER | R | T1 + 4 h | B | N2 | Réaliser le jaugeage final à bord et à terre / Perform final gauging on board and ashore | jalons `FINAL_GAUGING` |  | API MPMS — jaugeage final |
| `M1:1.16` |  | INS | F | T1 + 12 h | B | N2 | Produire les certificats de quantité et de qualité / Issue the quantity and quality certificates | document `QQ_CERT` |  | API MPMS / ASTM |
| `M1:1.17` |  | TER | F | T1 + 12 h | N | N2 | Émettre le bon de réception du terminal / Issue the terminal receipt | document `TERMINAL_RECEIPT` |  |  |
| `M1:1.18` |  | AGE | F | T1 + 24 h | B | N2 | Déposer la déclaration douanière de cargaison / File the customs cargo declaration | document `CARGO_DECLARATION` |  | Code des douanes |
| `M1:1.19` |  | ANY | F | T1 + 24 h | N | N2 | Émettre une lettre de protêt si l'écart bord/terre excède la tolérance / Issue a letter of protest if the ship/shore difference exceeds tolerance | document `PROTEST` |  |  |

### `M2` — Chargement (export) / Loading (export)

Nature : OPERATION · ordre 2 · zones : JETTY, SPM · En complément de M0.

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `M2:2.01` |  | AGE | F | ETA − 7 j | B | N2 | Fournir l'autorisation d'exportation du produit / Provide the product export authorization | document `EXPORT_AUTH` |  | Réglementation des exportations |
| `M2:2.02` |  | NAV | F | ETA − 72 h | B | N2 | Déclarer les trois dernières cargaisons / Declare the last three cargoes | document `LAST_CARGOES` |  | ISGOTT — compatibilité des cargaisons |
| `M2:2.03` |  | NAV | F | ETB − 24 h | B | N2 | Fournir le plan de chargement : séquence, stabilité, contraintes de structure, tirant d'eau / Provide the loading plan: sequence, stability, structural stresses, draft | document `LOADING_PLAN` |  | SOLAS / ISGOTT — plan de chargement |
| `M2:2.04` |  | INS + NAV/TER | F | avant T0 | B | N2 | Réaliser l'inspection contradictoire des citernes et délivrer le certificat de propreté / Carry out the joint tank inspection and issue the cleanliness certificate | document `CLEANLINESS_CERT` |  | API MPMS — inspection des citernes |
| `M2:2.05` |  | INS | R | avant T0 | B | N2 | Mesurer et consigner l'OBQ / Measure and record the OBQ | jalons `INITIAL_GAUGING` |  | API MPMS — OBQ |
| `M2:2.06` |  | NAV | R | avant T0 | B | N2 | Confirmer l'inertage, la teneur en oxygène et la pression positive / Confirm inerting, oxygen content and positive pressure |  |  | SOLAS II-2 — gaz inerte |
| `M2:2.07` |  | INS | F | avant T0 | B | N2 | Produire le certificat de qualité du produit à terre / Issue the shore product quality certificate | document `QUALITY_CERT` |  | ASTM — qualité produit |
| `M2:2.08` |  | TER + INS | R | avant T0 | B | N2 | Relever les jauges des bacs expéditeurs ou les index compteurs / Read shipping tank gauges or meter totalisers |  |  | API MPMS — mesurage à terre |
| `M2:2.09` |  | TER + NAV | S | avant T0 | B | N2 | Confirmer la compatibilité et l'essai du système de récupération des vapeurs — si le poste en est équipé / Confirm compatibility and test of the vapour recovery system — if the berth is so equipped |  | conjointe | ISGOTT — récupération des vapeurs |
| `M2:2.10` |  | TER + NAV | R | événement | B | N2 | Enregistrer le démarrage à débit réduit et la montée en régime / Record start at reduced rate and ramp-up to full rate | jalons `TRANSFER_START`, `FULL_RATE` |  | PRO-MAR-001 — démarrage du transfert |
| `M2:2.11` |  | TER + NAV | R | en continu | B | N2 | Renseigner le journal de pompage / Keep the pumping log |  | continue | ISGOTT — surveillance du transfert |
| `M2:2.12` |  | ANY | R | immédiat | B | N2 | Déclarer chaque interruption : début, fin et cause en liste fermée / Declare every interruption: start, end and cause from the closed list |  | continue | FLX-SPEC-001 §7 — événement 18 |
| `M2:2.13` |  | TER | C | T1 − 1 h | B | N2 | Émettre les préavis de topping-off convenus / Give the agreed topping-off notices |  |  | ISGOTT — topping-off |
| `M2:2.14` |  | INS + NAV/TER | R | T1 + 4 h | B | N2 | Réaliser le jaugeage final contradictoire / Perform the joint final gauging | jalons `FINAL_GAUGING` |  | API MPMS |
| `M2:2.15` |  | INS | F | T1 + 8 h | B | N2 | Produire le certificat de quantité / Issue the certificate of quantity | document `QQ_CERT` |  | API MPMS — certificat de quantité |
| `M2:2.16` |  | COM | F | T1 + 8 h | B | N2 | Fournir l'instruction documentaire écrite du mandant (connaissement, jeux originaux) / Provide the principal's written documentary instructions (bill of lading, original sets) | document `DOC_INSTRUCTIONS` | jamais sans objet | FLX-CDC-001 EF-7.4 — verrou du connaissement |
| `M2:2.17` |  | AGE | F | T1 + 24 h | B | N2 | Émettre le connaissement — verrou : impossible sans la tâche 2.16 et sans accord sur la quantité / Issue the bill of lading — lock: impossible without task 2.16 and an agreed quantity | document `BILL_OF_LADING` | jamais sans objet | FLX-CDC-001 EF-7.4 — verrou du connaissement |
| `M2:2.18` |  | AGE | F | T1 + 24 h | B | N2 | Déposer le manifeste et la déclaration d'exportation / File the manifest and the export declaration | document `EXPORT_MANIFEST` |  | Code des douanes |

### `M3` — Transbordement navire-navire (STS) / Ship-to-ship transfer (STS)

Nature : OPERATION · ordre 3 · zones : ANCHORAGE, STS_AREA · exige une escale reliée · Relie deux escales : chaque navire a la sienne, avec son capitaine. Le POAC est porté par le prestataire STS (rôle PRE).

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `M3:3.01` |  | AGE | F | T0 − 48 h | B | N2 | Notifier l'opération à l'État côtier — 48 heures / Notify the coastal State of the operation — 48 hours | document `STS_NOTIFICATION` |  | MARPOL Annexe I règle 42 |
| `M3:3.02` |  | NAV | F | T0 − 72 h | B | N2 | Fournir le plan d'opérations STS approuvé par l'État du pavillon / Provide the STS operations plan approved by the flag State | document `STS_PLAN` | par navire | MARPOL Annexe I règle 41 |
| `M3:3.03` |  | CAP | D | T0 − 48 h | B | N2 | Autoriser la zone et la fenêtre horaire / Authorize the area and the time window | demande `STS_ZONE` (decide) |  | Règlement de la rade |
| `M3:3.04` |  | AGE + COM | F | T0 − 72 h | B | N2 | Désigner le POAC : mandat écrit et justificatifs de qualification / Appoint the POAC: written mandate and qualification records | document `STS_DOC` |  | OCIMF STS Transfer Guide — POAC |
| `M3:3.05` |  | PRE | F | T0 − 72 h | B | N2 | Produire l'étude de compatibilité des deux navires / Produce the compatibility study of both vessels | document `STS_DOC` |  | OCIMF STS Transfer Guide |
| `M3:3.06` |  | NAV + PRE | S | T0 − 24 h | B | N2 | Signer le plan conjoint d'opération — deux capitaines et POAC / Sign the joint operation plan — both masters and the POAC |  | conjointe, par navire | OCIMF STS Transfer Guide |
| `M3:3.07` |  | PRE | F | T0 − 48 h | B | N2 | Fournir les certificats et essais des défenses primaires et secondaires / Provide certificates and tests of primary and secondary fenders | document `STS_DOC` |  | OCIMF — défenses |
| `M3:3.08` |  | PRE | F | T0 − 48 h | B | N2 | Fournir les certificats, essais en pression et continuité électrique des flexibles, et le coupleur de rupture / Provide hose certificates, pressure tests, electrical continuity and the breakaway coupling | document `STS_DOC` |  | OCIMF — flexibles |
| `M3:3.09` |  | COM | F | T0 − 72 h | B | N2 | Confirmer les couvertures d'assurance STS des deux navires et du prestataire / Confirm STS insurance cover of both vessels and the provider | document `INSURANCE` | par navire | Exigence d'assurance STS |
| `M3:3.10` |  | NAV + PRE | S | par phase | B | N2 | Compléter les listes de contrôle STS — avant opération, avant accostage, avant transfert, avant séparation / Complete the STS checklists — pre-operation, pre-mooring, pre-transfer, pre-unmooring |  | conjointe, par navire | OCIMF STS Transfer Guide — listes de contrôle |
| `M3:3.11` |  | PRE | C | T0 − 6 h | B | N2 | Confirmer la fenêtre météo, avec marge sur les critères d'accostage / Confirm the weather window, with margin on the mooring criteria |  |  | OCIMF — critères météo |
| `M3:3.12` |  | SUR | C | T0 − 24 h | B | N2 | Confirmer les mesures de sûreté renforcées en zone de mouillage / Confirm reinforced security measures in the anchorage area |  |  | Code ISPS — golfe de Guinée |
| `M3:3.13` |  | PRE + NAV | R | événement | B | N2 | Enregistrer les jalons d'accostage, de transfert et de séparation / Record the mooring, transfer and unmooring milestones | jalons `STS_ALONGSIDE`, `STS_TRANSFER_START`, `STS_TRANSFER_END`, `STS_SEPARATED` |  | PRO-MAR-001 — jalons STS |
| `M3:3.14` |  | INS + NAV | R | T1 + 4 h | B | N2 | Consigner contradictoirement les quantités transférées / Jointly record the quantities transferred | jalons `FINAL_GAUGING` |  | API MPMS |
| `M3:3.15` |  | AGE | C | T1 + 24 h | N | N2 | Confirmer la conservation des enregistrements STS (3 ans) / Confirm retention of STS records (3 years) |  |  |  |

### `M4` — Soutage / Bunkering

Nature : OPERATION · ordre 4 · zones : toutes zones · Peut se greffer sur M1 ou M2.

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `M4:4.01` |  | CAP + TER | D | T0 − 24 h | B | N2 | Autoriser le soutage et statuer sur sa compatibilité avec l'opération cargaison en cours / Authorize bunkering and rule on its compatibility with the ongoing cargo operation | demande `BUNKERING` (decide) |  | ISGOTT — opérations simultanées |
| `M4:4.02` |  | NAV + COM | F | T0 − 24 h | B | N2 | Confirmer la commande : grade, quantité, teneur en soufre, spécifications, point d'éclair, viscosité / Confirm the order: grade, quantity, sulphur content, specifications, flash point, viscosity | document `BUNKER_DOC` |  | MARPOL Annexe VI |
| `M4:4.03` |  | PRE | F | T0 − 48 h | B | N2 | Fournir l'agrément du soutier et la certification du moyen avitailleur / Provide the bunker supplier licence and the barge certification | document `BUNKER_DOC` |  | Agrément des fournisseurs de soutes |
| `M4:4.04` |  | PRE + NAV | S | T0 − 2 h | B | N2 | Contrôler les scellés et la vérification métrologique du système de comptage / Check the seals and the metrological verification of the metering system |  | conjointe | Métrologie légale |
| `M4:4.05` |  | PRE + NAV | S | avant T0 | B | N2 | Signer conjointement la liste de contrôle sécurité soutage / Jointly sign the bunkering safety checklist |  | conjointe | ISGOTT — liste soutage |
| `M4:4.06` |  | PRE + NAV | R | avant T0 | B | N2 | Effectuer le relevé initial contradictoire / Take the joint opening reading |  |  | Métrologie légale |
| `M4:4.07` |  | PRE + NAV | S | en continu | B | N2 | Prélever, sceller et signer l'échantillon MARPOL au point de réception / Draw, seal and sign the MARPOL sample at the receiving point |  | conjointe | MARPOL Annexe VI règle 18 |
| `M4:4.08` |  | PRE | F | T1 + 2 h | B | N2 | Effectuer le relevé final et émettre la note de livraison de soutes / Take the final reading and issue the bunker delivery note | document `BUNKER_DELIVERY_NOTE` |  | MARPOL Annexe VI — BDN |
| `M4:4.09` |  | NAV | F | T1 + 4 h | N | N2 | Émettre une lettre de protêt en cas d'écart, d'aération ou de non-conformité documentaire / Issue a letter of protest for a shortfall, aeration or documentary non-compliance | document `PROTEST` |  |  |

### `M5` — Déballastage et eaux de ballast / Deballasting and ballast water

Nature : OPERATION · ordre 5 · zones : toutes zones

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `M5:5.01` |  | NAV | F | ETA − 72 h | B | N2 | Fournir le certificat BWM, le plan de gestion approuvé et le registre à jour / Provide the BWM certificate, the approved management plan and the up-to-date record book | document `BALLAST_DOC` |  | Convention BWM |
| `M5:5.02` |  | NAV | R | ETA − 24 h | B | N2 | Déclarer l'état du système de traitement — opérationnel ou en dérogation / Declare the treatment system status — operational or under exemption |  |  | Convention BWM |
| `M5:5.03` |  | NAV | R | ETB − 12 h | B | N2 | Déclarer la nature du ballast par citerne — séparé, propre, souillé / Declare the ballast type per tank — segregated, clean, dirty |  |  | MARPOL Annexe I |
| `M5:5.04` |  | CAP + APO | D | ETB − 12 h | B | N2 | Autoriser le rejet dans les eaux du port, ou imposer la réception à terre / Authorize discharge into port waters, or require reception ashore | demande `BALLAST_DISCHARGE` (decide) |  | Convention BWM / MARPOL |
| `M5:5.05` |  | NAV | R | en continu | B | N2 | Confirmer le fonctionnement de l'ODME et la surveillance visuelle au point de rejet / Confirm ODME operation and visual monitoring at the discharge point |  | continue | MARPOL Annexe I — ODME |
| `M5:5.06` |  | NAV | R | fin d'opération | B | N2 | Consigner les volumes, dates, positions et méthode aux registres eaux de ballast et hydrocarbures / Record volumes, dates, positions and method in the ballast water and oil record books |  |  | MARPOL / BWM — registres |
| `M5:5.07` |  | PRE | F | T1 + 4 h | B | N2 | Fournir le bon de prise en charge en cas de remise à une installation agréée / Provide the reception receipt when delivered to an approved facility | document `WASTE_RECEIPT` |  | MARPOL — installations de réception |

### `M6` — Résidus, slops, dégazage et nettoyage / Residues, slops, gas-freeing and cleaning

Nature : OPERATION · ordre 6 · zones : JETTY, ANCHORAGE

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `M6:6.01` |  | NAV + AGE | F | ETA − 24 h | B | N2 | Notifier la nature et le volume des déchets à remettre / Notify the type and volume of waste to be delivered | document `WASTE_NOTIFICATION` |  | MARPOL — notification préalable |
| `M6:6.02` |  | PRE | F | ETA − 12 h | B | N2 | Confirmer l'agrément et la capacité disponible de l'installation de réception / Confirm the licence and available capacity of the reception facility | document `CLEANING_DOC` |  | MARPOL — installations de réception |
| `M6:6.03` |  | NAV + AGE | F | T0 − 72 h | B | N2 | Déposer la demande motivée de nettoyage ou de dégazage à quai — méthode, effluents, vapeurs, analyse de risque / File the reasoned request for cleaning or gas-freeing alongside — method, effluents, vapours, risk assessment | document `CLEANING_DOC` |  | ISGOTT — dégazage |
| `M6:6.04` |  | CAP + TER | D | T0 − 48 h | B | N2 | Autoriser le nettoyage ou le dégazage à quai — interdit par défaut / Authorize cleaning or gas-freeing alongside — forbidden by default | demande `GAS_FREEING` (decide) |  | Règlement d'exploitation — interdiction par défaut |
| `M6:6.05` |  | INS | F | avant T0 | B | N2 | Fournir le certificat de dégazage, avec durée de validité explicite / Provide the gas-free certificate, with explicit validity | document `GAS_FREE_CERT` |  | ISGOTT — gas-free |
| `M6:6.06` |  | NAV + TER | S | avant T0 | B | N2 | Émettre le permis d'entrée en espace confiné, nominatif et limité dans le temps / Issue the confined-space entry permit, nominative and time-limited |  | conjointe | ISGOTT / SOLAS — espaces confinés |
| `M6:6.07` |  | PRE | F | T1 + 4 h | B | N2 | Émettre le bordereau de réception des déchets / Issue the waste receipt | document `WASTE_RECEIPT` |  | MARPOL — bordereau |
| `M6:6.08` |  | NAV | R | T1 + 4 h | B | N2 | Reporter la remise aux registres MARPOL / Record the delivery in the MARPOL record books |  |  | MARPOL — registres |
| `M6:6.09` |  | AGE | F | T1 + 24 h | N | N2 | Signaler toute insuffisance de l'installation de réception / Report any inadequacy of the reception facility | document `OTHER` |  |  |

### `M7` — Maintenance, réparations et immobilisation / Maintenance, repairs and immobilisation

Nature : OPERATION · ordre 7 · zones : toutes zones

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `M7:7.01` |  | NAV + AGE | F | T0 − 5 j | B | N2 | Déposer la demande de travaux : nature, méthode, phasage, analyse de risque, plan d'urgence / File the works request: nature, method, phasing, risk assessment, emergency plan | document `WORKS_DOC` |  | ISGOTT — travaux |
| `M7:7.02` |  | PRE | F | T0 − 72 h | B | N2 | Fournir la qualification, les certificats et les assurances des intervenants extérieurs / Provide qualifications, certificates and insurance of contractors | document `WORKS_DOC` |  | Exigences d'accès des entreprises extérieures |
| `M7:7.03` |  | COM | F | T0 − 72 h | B | N2 | Fournir l'avis de la société de classification si la classe est concernée / Provide the classification society's opinion if class is affected | document `WORKS_DOC` |  | Règles de la société de classification |
| `M7:7.04` |  | CAP + TER | D | T0 − 48 h | B | N2 | Autoriser les travaux / Authorize the works | demande `HOT_WORK` (decide) |  | Règlement d'exploitation — travaux à quai |
| `M7:7.05` |  | INS | F | avant T0 | B | N2 | Fournir le certificat de dégazage couvrant l'espace concerné et les espaces adjacents / Provide the gas-free certificate covering the space concerned and adjacent spaces | document `GAS_FREE_CERT` |  | ISGOTT — point chaud |
| `M7:7.06` |  | NAV + TER | S | avant T0 | B | N2 | Émettre le permis de travail par point chaud — nominatif, limité dans le temps / Issue the hot-work permit — nominative, time-limited |  | conjointe | ISGOTT — permis de feu |
| `M7:7.07` |  | NAV + AGE | F | T0 − 48 h | B | N2 | Déposer la demande d'immobilisation des machines, avec durée exacte et remise en service garantie / File the engine immobilisation request, with exact duration and guaranteed return to service | document `WORKS_DOC` |  | Règlement d'exploitation — immobilisation |
| `M7:7.08` |  | CAP | D | T0 − 24 h | B | N2 | Autoriser l'immobilisation et fixer les moyens compensatoires — remorqueur, veille renforcée / Authorize the immobilisation and set compensating measures — tug, reinforced watch | demande `IMMOBILIZATION` (decide) |  | Règlement d'exploitation — immobilisation |
| `M7:7.09` |  | TER + PRE | C | T1 + 1 h | B | N2 | Confirmer la veille incendie dédiée, pendant les travaux et 60 minutes après / Confirm the dedicated fire watch, during the works and 60 minutes after |  |  | ISGOTT — veille incendie |
| `M7:7.10` |  | NAV | C | fin d'opération | B | N2 | Confirmer l'essai et la remise en service / Confirm the test and return to service |  |  | ISM — remise en service |
| `M7:7.11` |  | AGE | R | immédiat | B | N2 | Notifier la fin d'immobilisation à la capitainerie / Notify the harbour master of the end of immobilisation |  |  | Règlement d'exploitation |
| `M7:7.12` |  | NAV + COM | F | avant ATD | B | N2 | Mettre à jour les certificats affectés avant l'appareillage / Update the affected certificates before departure | document `CERTIFICATES` |  | SOLAS — validité des certificats |

### `M8` — Escale technique, relève, avitaillement et assistance / Technical call, crew change, provisions and assistance

Nature : OPERATION · ordre 8 · zones : toutes zones

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `M8:8.01` |  | AGE | F | ETA − 7 j | B | N2 | Fournir les documents des relevants et des débarquants : passeports, visas, brevets, certificats médicaux / Provide the documents of joining and leaving crew: passports, visas, certificates of competency, medicals | document `CREW_DOC` |  | Réglementation immigration / STCW |
| `M8:8.02` |  | ADM | D | ETA − 48 h | B | N2 | Autoriser la relève et délivrer les laissez-passer / Authorize the crew change and issue the passes | demande `CREW_CHANGE` (decide) |  | Réglementation immigration |
| `M8:8.03` |  | NAV | C | avant ATD | B | N2 | Confirmer le maintien de l'effectif minimal de sécurité et des brevets requis / Confirm minimum safe manning and required certificates are maintained |  |  | SOLAS V/14 — effectif |
| `M8:8.04` |  | AGE | F | ETA − 24 h | N | N2 | Déposer la demande d'accès des personnes et véhicules en zone portuaire / File the access request for persons and vehicles in the port area | document `OTHER` |  |  |
| `M8:8.05` |  | AGE | F | ETA − 24 h | N | N2 | Commander et dédouaner les provisions de bord ; respecter les scellés / Order and clear ship's provisions; respect the seals | document `OTHER` |  |  |
| `M8:8.06` |  | PRE | F | à la livraison | N | N2 | Fournir le contrôle de potabilité de l'eau douce livrée / Provide the potability test of the fresh water delivered | document `OTHER` |  |  |
| `M8:8.07` |  | NAV | F | immédiat | B | N3 | Déclarer tout événement particulier — blessé grave, décès, passager clandestin / Declare any particular event — serious injury, death, stowaway | document `OTHER` |  | SOLAS / FAL — événements à bord |

### `M9` — Accostage à couple (double banking) / Double banking

Nature : MODULE · ordre 9 · zones : JETTY · exige une escale reliée · Ne s'instancie jamais seul : il se greffe sur un modèle d'opération et relie deux escales. Le navire intérieur perd sa liberté d'appareillage : son accord ne peut être présumé.

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `M9:9.01` |  | AGE | F | T0 − 72 h | B | N2 | Déposer la demande d'accostage à couple : objet, durée, états de chargement prévisionnels / File the double-banking request: purpose, duration, expected loading conditions | demande `DOUBLE_BANKING` (submit) |  | PRO-MAR-001 §4.9 |
| `M9:9.02` |  | NAV | S | T0 − 72 h | B | N2 | Recueillir l'accord exprès du navire intérieur / Obtain the express consent of the inner vessel |  | conjointe, jamais sans objet | PRO-MAR-001 §4.9 — accord du navire intérieur |
| `M9:9.03` |  | TER | F | T0 − 72 h | B | N2 | Produire l'étude de compatibilité des deux navires / Produce the compatibility study of both vessels | document `DOUBLE_BANKING_DOC` |  | OCIMF |
| `M9:9.04` |  | TER + COM | F | T0 − 72 h | B | N2 | Produire l'analyse d'amarrage du système combiné, aux conditions extrêmes du poste / Produce the mooring analysis of the combined system at the berth's extreme conditions | document `DOUBLE_BANKING_DOC` | jamais sans objet | OCIMF MEG4 — analyse d'amarrage |
| `M9:9.05` |  | PRE | F | T0 − 48 h | B | N2 | Fournir le plan de défenses et les certificats — vérification physique attestée / Provide the fender plan and certificates — physical check attested | document `DOUBLE_BANKING_DOC` |  | OCIMF — défenses |
| `M9:9.06` |  | TER + CAP | S | T0 − 48 h | B | N2 | Valider la matrice des opérations simultanées / Validate the simultaneous operations matrix |  | conjointe, jamais sans objet | ISGOTT — SIMOPS |
| `M9:9.07` |  | NAV | S | T0 − 48 h | B | N2 | Produire le plan d'accès, de coupée et d'évacuation des deux équipages / Produce the access, gangway and evacuation plan for both crews |  | conjointe, par navire | ISGOTT — accès et évacuation |
| `M9:9.08` |  | TER + CAP | F | T0 − 48 h | B | N2 | Produire le plan de déhalage d'urgence : moyens, délais, responsabilités nominatives / Produce the emergency unmooring plan: means, delays, named responsibilities | document `DOUBLE_BANKING_DOC` | jamais sans objet | PRO-MAR-001 §4.9 — déhalage d'urgence |
| `M9:9.09` |  | SUR + NAV | S | T0 − 24 h | B | N2 | Établir les déclarations de sûreté navire/navire et navire/installation / Establish the ship/ship and ship/facility declarations of security |  | conjointe | Code ISPS |
| `M9:9.10` |  | COM | F | T0 − 72 h | B | N2 | Confirmer les couvertures d'assurance des deux navires pour la configuration / Confirm both vessels' insurance cover for the configuration | document `INSURANCE` | par navire | Exigence d'assurance |
| `M9:9.11` |  | CAP | F | T0 − 24 h | B | N2 | Publier les seuils météo spécifiques à la configuration — plus restrictifs qu'en configuration simple / Publish the configuration-specific weather limits — stricter than single berthing | document `BERTH_LIMITS` |  | PRO-MAR-001 §4.9 — seuils météo |
| `M9:9.12` |  | TER + NAV | S | T0 − 6 h | B | N2 | Signer le compte rendu de la réunion préalable à trois / Sign the minutes of the three-party preliminary meeting |  | conjointe | ISGOTT — réunion préalable |
| `M9:9.13` |  | CAP | C | pendant la configuration | N | N2 | Confirmer la coordination des mouvements avec le VTS pendant toute la configuration / Confirm movement coordination with VTS throughout the configuration |  |  |  |
| `M9:9.14` |  | NAV | S | fin d'opération | B | N2 | Compléter la liste de contrôle avant séparation / Complete the pre-separation checklist |  | conjointe, par navire | ISGOTT |
| `M9:9.15` |  | NAV + SVC | C | T1 + 1 h | B | N2 | Revérifier et consigner l'amarrage du navire intérieur après séparation / Re-check and record the inner vessel's mooring after separation |  |  | PRO-MAR-001 §4.9 — après séparation |

### `MA2` — Poste bouée / monobouée (SPM) / Buoy / single point mooring (SPM)

Nature : MODULE · ordre 11 · zones : SPM · Ajouté automatiquement pour une opération offshore sur bouée.

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `MA2:A2.01` |  | TER | F | ETB − 48 h | B | N2 | Fournir le rapport d'inspection de la bouée, des flexibles sous-marins et du système d'amarrage / Provide the inspection report of the buoy, subsea hoses and mooring system | document `SPM_DOC` |  | OCIMF — SPM |
| `MA2:A2.02` |  | CAP + TER | C | ETB − 6 h | B | N2 | Confirmer les conditions de houle et de courant dans les limites d'exploitation / Confirm swell and current within operating limits |  |  | Limites d'exploitation SPM |
| `MA2:A2.03` |  | SVC | C | avant T0 | B | N2 | Confirmer la disponibilité des moyens d'assistance et de largage d'urgence / Confirm availability of support craft and emergency release |  |  | OCIMF — SPM |
| `MA2:A2.04` |  | TER + NAV | R | événement | B | N2 | Enregistrer l'amarrage à la bouée et le raccordement du flexible / Record mooring to the buoy and hose connection | jalons `ALL_FAST`, `HOSES_CONNECTED` |  | PRO-MAR-001 — SPM |

### `MA3` — Séjour au mouillage / Stay at anchorage

Nature : MODULE · ordre 12 · zones : toutes zones · Ajouté automatiquement pour la rade et les zones STS ; à cocher pour un navire qui attend en rade avant d'accoster.

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `MA3:A3.01` |  | CAP | D | à l'arrivée | B | N2 | Assigner la position de mouillage / Assign the anchorage position | demande `ANCHORAGE_POSITION` (decide) |  | Règlement de la rade |
| `MA3:A3.02` |  | NAV | C | quotidien | B | N2 | Confirmer la veille radio et la veille anti-intrusion renforcée / Confirm radio watch and reinforced anti-intrusion watch |  |  | Code ISPS — golfe de Guinée |
| `MA3:A3.03` |  | NAV | C | quotidien | B | N2 | Confirmer qu'aucune opération non autorisée n'est conduite au mouillage / Confirm no unauthorized operation is conducted at anchorage |  |  | Règlement de la rade |
| `MA3:A3.04` |  | SUR + NAV | C | à l'arrivée | N | N2 | Confirmer le report de sûreté au centre régional compétent / Confirm the security report to the competent regional centre |  |  |  |

### `MB1` — Déchargement de vrac sec (import) / Dry bulk discharge (import)

Nature : OPERATION · ordre 21 · zones : JETTY · Minerais, céréales, clinker, engrais, charbon… En complément de M0 ; Code BLU, Code IMSBC, draft survey.

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `MB1:B1.01` |  | AGE | F | ETA − 7 j | B | N2 | Fournir le manifeste de cargaison et le connaissement / Provide the cargo manifest and the bill of lading | document `CARGO_MANIFEST` |  | Convention FAL / Code des douanes |
| `MB1:B1.02` |  | NAV | F | ETB − 24 h | B | N2 | Fournir le plan de déchargement : séquence des cales, déballastage, contraintes de structure, tirants d'eau / Provide the discharge plan: hold sequence, deballasting, structural limits, drafts | document `STOWAGE_PLAN` |  | Code BLU §3 — plan de déchargement convenu |
| `MB1:B1.03` |  | TER | R | ETB − 12 h | B | N2 | Confirmer la capacité de réception : aire ou magasin, moyens de manutention (grues, bennes, trémies, bande), cadence / Confirm the receiving capacity: yard or warehouse, handling means (cranes, grabs, hoppers, belt), rate |  |  | Code BLU — plan convenu entre le navire et le terminal |
| `MB1:B1.04` |  | NAV | R | ETB − 6 h | B | N2 | Confirmer l'état des cales : panneaux manœuvrables, éclairage, échelles, cargaison non déplacée, aération / Confirm the holds' condition: hatch covers operable, lighting, ladders, cargo not shifted, ventilation |  |  | Code BLU / Code IMSBC |
| `MB1:B1.05` |  | INS + NAV/TER | R | avant T0 | B | N2 | Réaliser le draft survey initial : tirants d'eau, densité de l'eau, ballast, consommables / Perform the initial draft survey: drafts, water density, ballast, consumables | jalons `DRAFT_SURVEY_INITIAL` |  | UNECE — code de procédures uniformes pour les draft surveys |
| `MB1:B1.06` |  | INS + NAV | R | avant T0 | B | N2 | Inspecter les cales et accepter la cargaison à la vue : état, humidité, contamination, réserves / Inspect the holds and accept the cargo as seen: condition, moisture, contamination, remarks | jalons `HOLDS_ACCEPTED` |  | Pratique d'inspection des cargaisons sèches |
| `MB1:B1.07` |  | TER | F | avant T0 | B | N2 | Enregistrer l'accord de déchargement navire/terminal : séquence, cadence, déballastage, arrêts, communication / Record the ship/terminal unloading agreement: sequence, rate, deballasting, stoppages, communication | document `BLU_AGREEMENT` |  | Code BLU, appendice 2 — plan de chargement / déchargement |
| `MB1:B1.08` |  | TER + NAV | R | événement | B | N2 | Enregistrer le début des opérations de déchargement / Record the start of the discharge operations | jalons `CARGO_OPS_START` |  | PRO-MAR-001 — démarrage des opérations |
| `MB1:B1.09` |  | TER + INS | R | en continu | B | N2 | Tenir le relevé des quantités déchargées par cale et par équipe : tonnage pesé ou compté, cadence / Keep the record of the quantities discharged per hold and per shift: weighed or counted tonnage, rate |  | continue | Code BLU — suivi du déchargement |
| `MB1:B1.10` |  | ANY | R | immédiat | B | N2 | Déclarer chaque interruption : début, fin et cause en liste fermée / Declare every interruption: start, end and cause from the closed list |  | continue | FLX-SPEC-001 §7 — événement 18 |
| `MB1:B1.11` |  | TER + NAV | R | événement | B | N2 | Enregistrer la fin du déchargement et le nettoyage des cales et des aires / Record the end of the discharge and the cleaning of the holds and the areas | jalons `CARGO_OPS_END` |  | PRO-MAR-001 — fin des opérations |
| `MB1:B1.12` |  | INS + NAV/TER | R | T1 + 4 h | B | N2 | Réaliser le draft survey final / Perform the final draft survey | jalons `DRAFT_SURVEY_FINAL` |  | UNECE — draft survey final |
| `MB1:B1.13` |  | INS | F | T1 + 12 h | B | N2 | Produire le rapport de draft survey et le constat de quantité déchargée / Issue the draft survey report and the discharged-quantity statement | document `DRAFT_SURVEY_REPORT` |  | UNECE — rapport de draft survey |
| `MB1:B1.14` |  | TER | F | T1 + 12 h | N | N2 | Émettre le rapport de réception (out-turn) et le relevé des pesées à terre / Issue the out-turn report and the shore weighing record | document `OUTTURN_REPORT` |  |  |
| `MB1:B1.15` |  | ANY | F | T1 + 24 h | N | N2 | Établir le constat de dommages ou de manquants s'il y a lieu (navire, cargaison, installations) / Establish the damage or shortage report if any (vessel, cargo, facilities) | document `CARGO_DAMAGE_REPORT` |  |  |
| `MB1:B1.16` |  | AGE | F | T1 + 24 h | B | N2 | Déposer la déclaration douanière de cargaison / File the customs cargo declaration | document `CARGO_DECLARATION` |  | Code des douanes |
| `MB1:B1.17` |  | ANY | F | T1 + 24 h | N | N2 | Émettre une lettre de protêt si l'écart bord/terre ou les réserves l'exigent / Issue a letter of protest if the ship/shore difference or the remarks call for it | document `PROTEST` |  |  |

### `MB2` — Chargement de vrac sec (export) / Dry bulk loading (export)

Nature : OPERATION · ordre 22 · zones : JETTY · Minerais, clinker, céréales, engrais… En complément de M0 ; Code BLU, Code IMSBC (TML, humidité), draft survey.

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `MB2:B2.01` |  | AGE | F | ETA − 7 j | B | N2 | Fournir la déclaration de cargaison du chargeur : nature, groupe IMSBC, teneur en humidité, TML, certificats / Provide the shipper's cargo declaration: nature, IMSBC group, moisture content, TML, certificates | document `CARGO_INFO_IMSBC` |  | Code IMSBC §4 — informations sur la cargaison |
| `MB2:B2.02` |  | AGE | F | ETA − 7 j | B | N2 | Fournir l'autorisation d'exportation et les documents du chargeur / Provide the export authorization and the shipper's documents | document `EXPORT_AUTH` |  | Réglementation des exportations |
| `MB2:B2.03` |  | NAV | F | ETB − 24 h | B | N2 | Fournir le plan de chargement : séquence, déballastage, contraintes de structure, tirant d'eau final / Provide the loading plan: sequence, deballasting, structural limits, final draft | document `STOWAGE_PLAN` |  | Code BLU §3 — plan de chargement convenu |
| `MB2:B2.04` |  | TER | R | ETB − 12 h | B | N2 | Confirmer le stock prêt, la chaîne de chargement (bande, chargeur, grues, bennes) et la cadence / Confirm the stock ready, the loading chain (belt, shiploader, cranes, grabs) and the rate |  |  | Code BLU — plan convenu |
| `MB2:B2.05` |  | INS + NAV/TER | R | ETB − 6 h | B | N2 | Inspecter les cales : propreté, sèches, étanches, prêtes à charger — certificat ou réserves / Inspect the holds: clean, dry, watertight, ready to load — certificate or remarks | jalons `HOLDS_ACCEPTED` |  | Pratique d'inspection des cales (hold inspection) |
| `MB2:B2.06` |  | INS + NAV/TER | R | avant T0 | B | N2 | Réaliser le draft survey initial / Perform the initial draft survey | jalons `DRAFT_SURVEY_INITIAL` |  | UNECE — draft survey |
| `MB2:B2.07` |  | TER | F | avant T0 | B | N2 | Enregistrer l'accord de chargement navire/terminal : séquence, cadence, déballastage, arrêts, nivellement / Record the ship/terminal loading agreement: sequence, rate, deballasting, stoppages, trimming | document `BLU_AGREEMENT` |  | Code BLU, appendice 2 |
| `MB2:B2.08` |  | TER + NAV | R | événement | B | N2 | Enregistrer le début du chargement / Record the start of loading | jalons `CARGO_OPS_START` |  | PRO-MAR-001 — démarrage des opérations |
| `MB2:B2.09` |  | TER + INS | R | en continu | B | N2 | Tenir le relevé des quantités chargées par cale : bascule, bande, pesée, cadence / Keep the record of the quantities loaded per hold: weighbridge, belt scale, weighing, rate |  | continue | Code BLU — suivi du chargement |
| `MB2:B2.10` |  | ANY | R | immédiat | B | N2 | Déclarer chaque interruption : début, fin et cause en liste fermée / Declare every interruption: start, end and cause from the closed list |  | continue | FLX-SPEC-001 §7 — événement 18 |
| `MB2:B2.11` |  | NAV | R | en continu | N | N2 | Suivre le déballastage, la stabilité et les contraintes de coque pendant le chargement / Monitor deballasting, stability and hull stresses during loading |  | continue | Code BLU — surveillance pendant le chargement |
| `MB2:B2.12` |  | TER + NAV | R | événement | B | N2 | Enregistrer la fin du chargement et le nivellement des cales / Record the end of loading and the trimming of the holds | jalons `CARGO_OPS_END` |  | PRO-MAR-001 — fin des opérations |
| `MB2:B2.13` |  | INS + NAV/TER | R | T1 + 4 h | B | N2 | Réaliser le draft survey final et établir la quantité chargée / Perform the final draft survey and establish the loaded quantity | jalons `DRAFT_SURVEY_FINAL` |  | UNECE — draft survey final |
| `MB2:B2.14` |  | INS | F | T1 + 12 h | B | N2 | Produire le rapport de draft survey / Issue the draft survey report | document `DRAFT_SURVEY_REPORT` |  | UNECE — rapport de draft survey |
| `MB2:B2.15` |  | NAV | F | T1 + 12 h | B | N2 | Émettre les reçus de bord (mate's receipts) avec les réserves éventuelles / Issue the mate's receipts with any remarks | document `MATES_RECEIPT` |  | Pratique maritime — reçu de bord avant connaissement |
| `MB2:B2.16` |  | COM | F | T1 + 12 h | B | N3 | Transmettre l'instruction documentaire écrite pour le connaissement / Send the written documentary instructions for the bill of lading | document `DOC_INSTRUCTIONS` |  | FLX-SPEC-001 — verrou du connaissement |
| `MB2:B2.17` |  | AGE | F | T1 + 24 h | B | N2 | Émettre le connaissement conformément aux reçus de bord et à l'instruction / Issue the bill of lading in accordance with the mate's receipts and the instructions | document `BILL_OF_LADING` |  | Règles de La Haye-Visby — connaissement |
| `MB2:B2.18` |  | AGE | F | T1 + 24 h | B | N2 | Déposer le manifeste et la déclaration d'exportation / File the export manifest and declaration | document `CARGO_DECLARATION` |  | Code des douanes |
| `MB2:B2.19` |  | ANY | F | T1 + 24 h | N | N2 | Émettre une lettre de protêt si l'écart bord/terre ou les réserves l'exigent / Issue a letter of protest if the ship/shore difference or the remarks call for it | document `PROTEST` |  |  |

### `MC1` — Opérations conteneurs (import, export, transbordement) / Container operations (import, export, transhipment)

Nature : OPERATION · ordre 23 · zones : JETTY · En complément de M0 ; plan de chargement (bay plan), marchandises dangereuses (Code IMDG), mouvements par équipe.

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `MC1:C1.01` |  | AGE | F | ETA − 48 h | B | N2 | Transmettre la liste de déchargement et le plan de chargement prévisionnel (bay plan, messages EDI) / Send the discharge list and the provisional loading plan (bay plan, EDI messages) | document `BAY_PLAN` |  | Pratique des terminaux à conteneurs — BAPLIE / COPRAR |
| `MC1:C1.02` |  | AGE | F | ETA − 24 h | B | N2 | Déclarer les marchandises dangereuses : liste, classes IMDG, positions, ségrégation / Declare the dangerous goods: list, IMDG classes, positions, segregation | document `DG_DECLARATION` |  | Code IMDG chap. 5.4 — déclaration de marchandises dangereuses |
| `MC1:C1.03` |  | AGE | F | ETA − 24 h | B | N2 | Fournir le manifeste de cargaison et les listes de conteneurs : import, export, transbordement, vides, reefers / Provide the cargo manifest and the container lists: import, export, transhipment, empties, reefers | document `CARGO_MANIFEST` |  | Convention FAL / Code des douanes |
| `MC1:C1.04` |  | TER | R | ETB − 12 h | B | N2 | Confirmer l'allocation des portiques ou grues, des équipes, des aires et la cadence (mouvements par heure) / Confirm the allocation of the gantries or cranes, the gangs, the yard and the rate (moves per hour) |  |  | Pratique des terminaux à conteneurs — planification du navire |
| `MC1:C1.05` |  | NAV | R | ETB − 6 h | B | N2 | Confirmer le plan de chargement final, la stabilité, le saisissage et les contraintes de pont / Confirm the final loading plan, stability, lashing and deck limits |  |  | SOLAS VI/5 et VII — manuel d'assujettissement de la cargaison |
| `MC1:C1.06` |  | TER + NAV | R | événement | B | N2 | Enregistrer le début des opérations (premier mouvement) / Record the start of the operations (first move) | jalons `CARGO_OPS_START` |  | PRO-MAR-001 — démarrage des opérations |
| `MC1:C1.07` |  | TER + NAV | R | en continu | B | N2 | Tenir le relevé des mouvements par équipe : déchargés, chargés, reefers branchés, DG, hors gabarit, restow / Keep the record of the moves per shift: discharged, loaded, reefers plugged, DG, out-of-gauge, restows |  | continue | Pratique des terminaux — rapport d'opération |
| `MC1:C1.08` |  | ANY | R | immédiat | B | N2 | Déclarer chaque interruption : début, fin et cause en liste fermée / Declare every interruption: start, end and cause from the closed list |  | continue | FLX-SPEC-001 §7 — événement 18 |
| `MC1:C1.09` |  | TER + NAV | R | événement | B | N2 | Enregistrer la fin des opérations (dernier mouvement) et la libération du poste / Record the end of the operations (last move) and the release of the berth | jalons `CARGO_OPS_END` |  | PRO-MAR-001 — fin des opérations |
| `MC1:C1.10` |  | NAV | F | T1 + 2 h | B | N2 | Confirmer le plan de chargement final tel qu'arrimé et le saisissage vérifié / Confirm the final loading plan as stowed and the lashing checked | document `BAY_PLAN` |  | SOLAS VI — plan de chargement final |
| `MC1:C1.11` |  | TER | F | T1 + 12 h | B | N2 | Émettre le rapport d'opération du terminal : mouvements, temps, incidents, conteneurs endommagés (EIR) / Issue the terminal operation report: moves, times, incidents, damaged containers (EIR) | document `OUTTURN_REPORT` |  | PRO-MAR-001 — point d'arrêt / hold point |
| `MC1:C1.12` |  | ANY | F | T1 + 24 h | N | N2 | Établir le constat de dommages ou de manquants s'il y a lieu (navire, cargaison, installations) / Establish the damage or shortage report if any (vessel, cargo, facilities) | document `CARGO_DAMAGE_REPORT` |  |  |
| `MC1:C1.13` |  | AGE | F | T1 + 24 h | B | N2 | Déposer la déclaration douanière de cargaison (manifestes import et export) / File the customs cargo declaration (import and export manifests) | document `CARGO_DECLARATION` |  | Code des douanes |

### `MG1` — Marchandises diverses, colis lourds et projets (import / export) / General cargo, breakbulk and project cargo (import / export)

Nature : OPERATION · ordre 24 · zones : JETTY · Sacs, palettes, colis, ferrailles, équipements, colis lourds… En complément de M0 ; pointage, réserves, reçus de bord.

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `MG1:G1.01` |  | AGE | F | ETA − 48 h | B | N2 | Fournir le manifeste de cargaison et la liste de colisage / Provide the cargo manifest and the packing list | document `CARGO_MANIFEST` |  | Convention FAL / Code des douanes |
| `MG1:G1.02` |  | AGE | F | ETA − 24 h | N | N2 | Déclarer les marchandises dangereuses s'il y a lieu / Declare the dangerous goods if any | document `DG_DECLARATION` |  | Code IMDG chap. 5.4 |
| `MG1:G1.03` |  | NAV | F | ETB − 24 h | B | N2 | Fournir le plan d'arrimage, la séquence de manutention et les contraintes : colis lourds, SWL des grues, calage / Provide the stowage plan, the handling sequence and the limits: heavy lifts, crane SWL, shoring | document `STOWAGE_PLAN` |  | Code CSS — assujettissement de la cargaison |
| `MG1:G1.04` |  | TER | R | ETB − 12 h | B | N2 | Confirmer les moyens de manutention (grues, SWL, élingues, chariots), les aires et les équipes / Confirm the handling means (cranes, SWL, slings, forklifts), the areas and the gangs |  |  | Convention OIT n° 152 — manutention portuaire |
| `MG1:G1.05` |  | INS + NAV/TER | R | avant T0 | B | N2 | Inspecter la cargaison avant manutention : état, marquage, emballage, réserves / Inspect the cargo before handling: condition, marking, packaging, remarks | jalons `HOLDS_ACCEPTED` |  | Pratique d'inspection des marchandises diverses |
| `MG1:G1.06` |  | TER + NAV | R | événement | B | N2 | Enregistrer le début des opérations de manutention / Record the start of the cargo operations | jalons `CARGO_OPS_START` |  | PRO-MAR-001 — démarrage des opérations |
| `MG1:G1.07` |  | TER + INS | R | en continu | B | N2 | Tenir le pointage (tally) des colis manutentionnés par cale, par équipe et par lot / Keep the tally of the packages handled per hold, per shift and per lot |  | continue | Pratique — pointage contradictoire |
| `MG1:G1.08` |  | ANY | R | immédiat | B | N2 | Déclarer chaque interruption : début, fin et cause en liste fermée / Declare every interruption: start, end and cause from the closed list |  | continue | FLX-SPEC-001 §7 — événement 18 |
| `MG1:G1.09` |  | TER + NAV | R | événement | B | N2 | Enregistrer la fin des opérations de manutention / Record the end of the cargo operations | jalons `CARGO_OPS_END` |  | PRO-MAR-001 — fin des opérations |
| `MG1:G1.10` |  | INS | F | T1 + 12 h | B | N2 | Produire le rapport de pointage et le constat de réception (out-turn) / Issue the tally report and the out-turn statement | document `TALLY_SHEET` |  | Pratique — rapport de pointage |
| `MG1:G1.11` |  | NAV | F | T1 + 12 h | N | N2 | Émettre les reçus de bord (mate's receipts) — export / Issue the mate's receipts — export | document `MATES_RECEIPT` |  | Pratique maritime — reçu de bord |
| `MG1:G1.12` |  | ANY | F | T1 + 24 h | N | N2 | Établir le constat de dommages ou de manquants s'il y a lieu (navire, cargaison, installations) / Establish the damage or shortage report if any (vessel, cargo, facilities) | document `CARGO_DAMAGE_REPORT` |  |  |
| `MG1:G1.13` |  | AGE | F | T1 + 24 h | B | N2 | Déposer la déclaration douanière de cargaison / File the customs cargo declaration | document `CARGO_DECLARATION` |  | Code des douanes |
| `MG1:G1.14` |  | ANY | F | T1 + 24 h | N | N2 | Émettre une lettre de protêt si l'écart bord/terre ou les réserves l'exigent / Issue a letter of protest if the ship/shore difference or the remarks call for it | document `PROTEST` |  |  |

### `MR1` — Roulier — véhicules et engins (ro-ro) / Ro-ro — vehicles and rolling equipment

Nature : OPERATION · ordre 25 · zones : JETTY · Véhicules neufs ou d'occasion, camions, engins, remorques… En complément de M0 ; plan de pont, pointage des unités, réserves.

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `MR1:R1.01` |  | AGE | F | ETA − 48 h | B | N2 | Fournir le manifeste et la liste des unités : châssis / VIN, type, poids, dimensions, destination / Provide the manifest and the list of units: chassis / VIN, type, weight, dimensions, destination | document `CARGO_MANIFEST` |  | Convention FAL / Code des douanes |
| `MR1:R1.02` |  | NAV | F | ETB − 24 h | B | N2 | Fournir le plan de pont et la séquence de débarquement ou d'embarquement par rampe / Provide the deck plan and the discharge or loading sequence over the ramp | document `STOWAGE_PLAN` |  | Code CSS — saisissage des véhicules |
| `MR1:R1.03` |  | TER | R | ETB − 12 h | B | N2 | Confirmer la rampe ou le linkspan, les aires de parc, les chauffeurs et la cadence / Confirm the ramp or linkspan, the parking areas, the drivers and the rate |  |  | Pratique des terminaux rouliers |
| `MR1:R1.04` |  | INS + NAV/TER | R | avant T0 | B | N2 | Inspecter l'état des unités avant mouvement et consigner les réserves : dommages, clés, carburant, kilométrage / Inspect the units before moving them and record the remarks: damage, keys, fuel, mileage | jalons `HOLDS_ACCEPTED` |  | Pratique — inspection contradictoire des véhicules |
| `MR1:R1.05` |  | TER + NAV | R | événement | B | N2 | Enregistrer le début des opérations / Record the start of the operations | jalons `CARGO_OPS_START` |  | PRO-MAR-001 — démarrage des opérations |
| `MR1:R1.06` |  | TER + INS | R | en continu | B | N2 | Tenir le pointage des unités par pont et par lot : débarquées, embarquées, en attente / Keep the tally of the units per deck and per lot: discharged, loaded, waiting |  | continue | Pratique — pointage des unités |
| `MR1:R1.07` |  | ANY | R | immédiat | B | N2 | Déclarer chaque interruption : début, fin et cause en liste fermée / Declare every interruption: start, end and cause from the closed list |  | continue | FLX-SPEC-001 §7 — événement 18 |
| `MR1:R1.08` |  | TER + NAV | R | événement | B | N2 | Enregistrer la fin des opérations / Record the end of the operations | jalons `CARGO_OPS_END` |  | PRO-MAR-001 — fin des opérations |
| `MR1:R1.09` |  | INS | F | T1 + 12 h | B | N2 | Produire le rapport d'inspection et de pointage des unités (out-turn) / Issue the inspection and tally report of the units (out-turn) | document `TALLY_SHEET` |  | Pratique — rapport de pointage |
| `MR1:R1.10` |  | ANY | F | T1 + 24 h | N | N2 | Établir le constat de dommages ou de manquants s'il y a lieu (navire, cargaison, installations) / Establish the damage or shortage report if any (vessel, cargo, facilities) | document `CARGO_DAMAGE_REPORT` |  |  |
| `MR1:R1.11` |  | AGE | F | T1 + 24 h | B | N2 | Déposer la déclaration douanière de cargaison / File the customs cargo declaration | document `CARGO_DECLARATION` |  | Code des douanes |
| `MR1:R1.12` |  | ANY | F | T1 + 24 h | N | N2 | Émettre une lettre de protêt si l'écart bord/terre ou les réserves l'exigent / Issue a letter of protest if the ship/shore difference or the remarks call for it | document `PROTEST` |  |  |

### `MX1` — Autre escale ou cargaison non listée / Any other call or cargo not listed

Nature : OPERATION · ordre 26 · zones : toutes zones · Passagers, navire d'État, pêche, recherche, cargaison hors catalogue, escale sans manutention… Le gabarit décrit l'opération et en suit les temps ; tout ce qui ne s'applique pas est marqué sans objet.

| Tâche | Section | Rôle (+ co-rôles) | Nat. | Échéance | Crit. | Conf. | Intitulé FR / EN | Objet lié | Particularités | Base |
|---|---|---|---|---|---|---|---|---|---|---|
| `MX1:X1.01` |  | AGE | F | ETA − 48 h | B | N2 | Décrire l'opération et fournir les documents de cargaison ou de séjour applicables : manifeste, listes, déclarations / Describe the operation and provide the applicable cargo or stay documents: manifest, lists, declarations | document `CARGO_MANIFEST` |  | Convention FAL — documents d'escale |
| `MX1:X1.02` |  | AGE | F | ETA − 24 h | N | N2 | Déclarer les marchandises dangereuses s'il y a lieu / Declare the dangerous goods if any | document `DG_DECLARATION` |  | Code IMDG chap. 5.4 |
| `MX1:X1.03` |  | TER | R | ETB − 12 h | B | N2 | Confirmer les moyens, les aires et le personnel pour l'opération décrite / Confirm the means, the areas and the staff for the operation described |  |  | PRO-MAR-001 — préparation de l'opération |
| `MX1:X1.04` |  | TER + NAV | R | événement | B | N2 | Enregistrer le début de l'opération / Record the start of the operation | jalons `CARGO_OPS_START` |  | PRO-MAR-001 — démarrage des opérations |
| `MX1:X1.05` |  | TER | R | en continu | N | N2 | Tenir le relevé de l'opération : quantités, unités, temps / Keep the record of the operation: quantities, units, times |  | continue |  |
| `MX1:X1.06` |  | ANY | R | immédiat | B | N2 | Déclarer chaque interruption : début, fin et cause en liste fermée / Declare every interruption: start, end and cause from the closed list |  | continue | FLX-SPEC-001 §7 — événement 18 |
| `MX1:X1.07` |  | TER + NAV | R | événement | B | N2 | Enregistrer la fin de l'opération / Record the end of the operation | jalons `CARGO_OPS_END` |  | PRO-MAR-001 — fin des opérations |
| `MX1:X1.08` |  | TER | F | T1 + 12 h | N | N2 | Émettre le rapport d'opération / Issue the operation report | document `OUTTURN_REPORT` |  |  |
| `MX1:X1.09` |  | AGE | F | T1 + 24 h | B | N2 | Déposer la déclaration douanière de cargaison / File the customs cargo declaration | document `CARGO_DECLARATION` |  | Code des douanes |

## 4.3 Points d'arrêt (`HOLD_POINTS`)

Chaque transition est refusée tant qu'une des tâches requises est « à faire » ou que l'autorisation issue d'une tâche de décision n'est pas en vigueur à l'heure du fait. Les tâches d'une autre étape de l'escale ne gardent pas la transition. Invariants non paramétrables en plus : voir chapitre 5.

| Transition | Tâches requises |
|---|---|
| `DECLARE` | `M0:02`, `M0:03`, `M0:05` |
| `GREEN_LIGHT` | `M0:06`, `M0:07` |
| `BERTH_ASSIGN` | `M0:06`, `M0:07`, `M0:09` |
| `MOVEMENT_AUTH` | `M0:21`, `M0:22`, `M5:5.04`, `M0:09b` |
| `PILOT_BOARDING` | `M0:25` |
| `BERTHING` | `M0:25`, `M3:3.03`, `MA2:A2.02`, `M0:09b` |
| `START_TRANSFER` | `M0:27`, `M0:28`, `M0:29`, `M0:31`, `M1:1.04`, `M1:1.05`, `M1:1.06`, `M1:1.07`, `M2:2.04`, `M2:2.05`, `M2:2.06`, `M2:2.07`, `M2:2.08`, `M2:2.09`, `M3:3.01`, `M3:3.02`, `M3:3.03`, `M3:3.04`, `M3:3.05`, `M3:3.06`, `M3:3.07`, `M3:3.08`, `M3:3.09`, `M3:3.10`, `M3:3.11`, `M4:4.01`, `M4:4.02`, `M4:4.03`, `M4:4.04`, `M4:4.05`, `M4:4.06`, `M0:09c`, `M0:09d`, `M0:31b`, `MB1:B1.04`, `MB1:B1.05`, `MB1:B1.06`, `MB1:B1.07`, `MB2:B2.05`, `MB2:B2.06`, `MB2:B2.07`, `MC1:C1.02`, `MC1:C1.05`, `MG1:G1.03`, `MG1:G1.05`, `MR1:R1.02`, `MR1:R1.04`, `MX1:X1.03` |
| `DOUBLE_BANKING` | `M9:9.02`, `M9:9.04`, `M9:9.06`, `M9:9.08` |
| `HOT_WORK` | `M7:7.04`, `M7:7.05`, `M7:7.06` |
| `BL_ISSUE` | `M2:2.16`, `MB2:B2.16` |
| `DEPARTURE_CLEARANCE` | `M0:32`, `M0:33`, `M7:7.12` |
| `PILOT_BOARDING_DEP` | `M0:34` |
| `DEPARTURE` | `M0:34` |
| `CLOSE` | `M0:36` |

## 4.4 Types de jalons (`MILESTONES`)

| N° | Code | Émetteur | Contresignataires | Contestataires | Libellé FR / EN | Effets et options |
|---|---|---|---|---|---|---|
| 1 | `ARRIVAL` | NAV | CAP | AGE, COM | Arrivée à la limite du port / Arrival at the port limit | sets_anchor=ATA ; sets_status=APPROACHING ; completes_tasks=['M0:20'] ; ais_corroboration=True |
| 2 | `ANCHORED` | NAV | CAP | COM | Mouillage / Anchored | repeatable=True |
| 2 | `ANCHOR_AWEIGH` | NAV | CAP | COM | Appareillage du mouillage / Anchor aweigh | repeatable=True |
| 3 | `NOR_TENDERED` | AGE | TER, COM | COM | NOR remise / NOR tendered | sets_anchor=NOR ; completes_tasks=['M0:23'] |
| 4 | `FREE_PRATIQUE` | ADM | — | — | Libre pratique accordée / Free pratique granted |  |
| 5 | `GREEN_LIGHT` | CAP | — | AGE | Feu vert / escale acceptée / Green light / call accepted |  |
| 6 | `BERTH_ASSIGNED` | APO | — | AGE, TER | Poste attribué / Berth assigned |  |
| 7 | `PILOT_ON_BOARD_ARR` | SVC | NAV | AGE | Pilote à bord (arrivée) / Pilot on board (arrival) | hold_point=PILOT_BOARDING ; completes_tasks=['M0:26'] |
| 8 | `FIRST_LINE` | SVC | TER | NAV | Première amarre à terre / First line ashore | hold_point=BERTHING ; completes_tasks=['M0:26'] |
| 9 | `ALL_FAST` | SVC | NAV, TER | AGE, COM | Amarrage terminé (all fast) / All fast | sets_anchor=ATB ; sets_status=AT_BERTH ; hold_point=BERTHING ; completes_tasks=['M0:26', 'MA2:A2.04'] |
| 10 | `GANGWAY` | NAV | TER | — | Passerelle en place / Gangway in place | completes_tasks=['M0:26'] |
| 11 | `SSSCL_SIGNED` | SYSTEM | — | — | Liste de contrôle navire/terre signée / Ship/shore safety checklist signed |  |
| 12 | `PRE_TRANSFER_MEETING` | SYSTEM | — | — | Réunion pré-transfert tenue / Pre-transfer meeting held |  |
| 13 | `ESD_TEST` | TER | NAV | — | Essai d'arrêt d'urgence concluant / Emergency shutdown test successful | completes_tasks=['M0:29'] |
| 14 | `INITIAL_GAUGING` | INS | NAV, TER | COM | Jaugeage initial terminé / Initial gauging completed | completes_tasks=['M1:1.05', 'M2:2.05'] |
| 15 | `HOSES_CONNECTED` | TER | NAV | — | Bras / flexibles raccordés / Arms / hoses connected | completes_tasks=['M1:1.09', 'MA2:A2.04'] |
| 16 | `TRANSFER_START` | TER | NAV | AGE, COM | Début du transfert / Start of transfer | sets_anchor=T0 ; sets_status=IN_OPERATION ; hold_point=START_TRANSFER ; completes_tasks=['M1:1.10', 'M2:2.10'] |
| 17 | `FULL_RATE` | TER | NAV | COM | Débit de régime atteint / Full rate reached | completes_tasks=['M1:1.10', 'M2:2.10'] |
| 18 | `INTERRUPTION_START` | ORIGIN | — | * | Interruption — début / Interruption — start | repeatable=True ; requires_cause=True |
| 18 | `INTERRUPTION_END` | ORIGIN | — | * | Interruption — fin / Interruption — end | repeatable=True |
| 19 | `TOPPING_OFF` | NAV | TER | — | Début topping-off / assèchement / Topping-off / stripping started | completes_tasks=['M1:1.13'] |
| 20 | `TRANSFER_END` | TER | NAV | AGE, COM | Fin du transfert / End of transfer | sets_anchor=T1 ; sets_status=OPS_COMPLETE ; completes_tasks=['M1:1.13'] |
| 21 | `LINES_DRAINED` | TER | NAV | — | Lignes vidangées / Lines drained | completes_tasks=['M1:1.13'] |
| 22 | `HOSES_DISCONNECTED` | TER | NAV | — | Bras / flexibles déconnectés / Arms / hoses disconnected |  |
| 23 | `FINAL_GAUGING` | INS | NAV, TER | COM | Jaugeage final terminé / Final gauging completed | completes_tasks=['M1:1.15', 'M2:2.14', 'M3:3.14'] |
| 24 | `WASTE_DELIVERED` | PRE | NAV | AGE | Déchets remis / bordereau émis / Waste delivered / receipt issued | completes_tasks=['M0:32'] |
| 25 | `DOCUMENTS_SIGNED` | AGE | NAV | COM | Documents signés / Documents signed |  |
| 26 | `DEPARTURE_CLEARANCE` | CAP | — | AGE | Congé de départ délivré / Departure clearance issued |  |
| 27 | `PILOT_ON_BOARD_DEP` | SVC | NAV | — | Pilote à bord (départ) / Pilot on board (departure) | hold_point=PILOT_BOARDING_DEP ; completes_tasks=['M0:35'] |
| 28 | `LAST_LINE` | SVC | NAV | AGE | Dernière amarre larguée / Last line released | hold_point=DEPARTURE ; completes_tasks=['M0:35'] |
| 29 | `DEPARTED` | NAV | CAP | — | Navire appareillé / Vessel departed | sets_anchor=ATD ; sets_status=DEPARTED ; hold_point=DEPARTURE ; completes_tasks=['M0:35', 'M0:35b'] ; ais_corroboration=True |
| 29 | `SHIFT_START` | SVC | NAV, TER | AGE | Déhalage — départ du poste ou de la zone / Shifting — leaving the berth or area | sets_status=SHIFTING ; hold_point=PILOT_BOARDING ; repeatable=True |
| 30 | `STS_ALONGSIDE` | PRE | NAV | AGE, COM | STS — navires à couple / STS — vessels alongside | sets_anchor=ATB ; sets_status=AT_BERTH ; hold_point=BERTHING ; completes_tasks=['M3:3.13'] |
| 31 | `STS_TRANSFER_START` | PRE | NAV | AGE, COM | STS — début du transfert / STS — start of transfer | sets_anchor=T0 ; sets_status=IN_OPERATION ; hold_point=START_TRANSFER ; completes_tasks=['M3:3.13'] |
| 32 | `STS_TRANSFER_END` | PRE | NAV | AGE, COM | STS — fin du transfert / STS — end of transfer | sets_anchor=T1 ; sets_status=OPS_COMPLETE ; completes_tasks=['M3:3.13'] |
| 33 | `STS_SEPARATED` | PRE | NAV | — | STS — séparation des navires / STS — vessels separated | completes_tasks=['M3:3.13'] |
| 14 | `HOLDS_ACCEPTED` | INS | NAV, TER | COM | Cales / cargaison inspectées et acceptées / Holds / cargo inspected and accepted | completes_tasks=['MB1:B1.06', 'MB2:B2.05', 'MG1:G1.05', 'MR1:R1.04'] |
| 14 | `DRAFT_SURVEY_INITIAL` | INS | NAV, TER | COM | Draft survey initial terminé / Initial draft survey completed | completes_tasks=['MB1:B1.05', 'MB2:B2.06'] |
| 16 | `CARGO_OPS_START` | TER | NAV | AGE, COM | Début des opérations de manutention / Start of cargo operations | sets_anchor=T0 ; sets_status=IN_OPERATION ; hold_point=START_TRANSFER ; completes_tasks=['MB1:B1.08', 'MB2:B2.08', 'MC1:C1.06', 'MG1:G1.06', 'MR1:R1.05', 'MX1:X1.04'] |
| 20 | `CARGO_OPS_END` | TER | NAV | AGE, COM | Fin des opérations de manutention / End of cargo operations | sets_anchor=T1 ; sets_status=OPS_COMPLETE ; completes_tasks=['MB1:B1.11', 'MB2:B2.12', 'MC1:C1.09', 'MG1:G1.09', 'MR1:R1.08', 'MX1:X1.07'] |
| 23 | `DRAFT_SURVEY_FINAL` | INS | NAV, TER | COM | Draft survey final terminé / Final draft survey completed | completes_tasks=['MB1:B1.12', 'MB2:B2.13'] |

## 4.5 Types de demande (`REQUEST_TYPES`) et leurs formulaires


### `VESSEL_ACCEPTANCE` — Acceptation de navire (vetting) / Vessel acceptance (vetting)

demandeurs : TER · décideurs : CAP, APO · exécutant : — · confidentialité : N2 · refusal_confidentiality : N3 · validity_hours : 720 · processing_minutes : 2880 · is_vetting : True · submit_completes : ['M0:06'] · decision_completes : ['M0:07'] · expected_documents : ['VETTING_REPORT', 'Q88']

Le dépôt adresse au port, par le canal officiel, le résultat de son vetting. Le port n'attribue pas de poste à un navire non accepté. / The depot sends the port, through the official channel, the result of its vetting. No berth for a vessel not accepted.

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `product` | text | oui | Produit / Product |  |
| `quantity` | number | non | Quantité / Quantity |  |
| `requested_berth` | text | non | Poste sollicité / Requested berth |  |
| `inspection` | textarea | oui | Rapport SIRE 2.0 / CDI — date et observations en cours / SIRE 2.0 / CDI report — date and open observations |  |
| `psc_history` | textarea | non | Historique PSC, détentions, incidents / PSC history, detentions, incidents |  |
| `last_cargoes` | textarea | oui | Trois dernières cargaisons / Last three cargoes |  |
| `vetting_result` | textarea | oui | Résultat du vetting interne et conditions proposées / Internal vetting result and proposed conditions |  |

### `GREEN_LIGHT` — Feu vert / Green light

demandeurs : AGE · décideurs : CAP · exécutant : — · confidentialité : N1 · validity_hours : 168 · processing_minutes : 720 · hold_point : GREEN_LIGHT · decision_completes : ['M0:09'] · approval_milestone : GREEN_LIGHT · approval_status : ACCEPTED · refusal_status : REJECTED

Sans champ de formulaire.

### `BERTH` — Attribution de poste et de créneau (autorisation d'accostage) / Berth and slot assignment (berthing authorization)

demandeurs : AGE · décideurs : APO · exécutant : — · confidentialité : N1 · validity_hours : 72 · processing_minutes : 720 · hold_point : BERTH_ASSIGN · assigns_berth : True · submit_completes : ['M0:10'] · decision_completes : ['M0:11'] · approval_milestone : BERTH_ASSIGNED · approval_status : PLANNED

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `window_from` | datetime | oui | Créneau souhaité — début / Requested window — from |  |
| `window_to` | datetime | non | Créneau souhaité — fin / Requested window — to |  |
| `arrival_draft` | number | oui | Tirant d'eau à l'arrivée (m) / Arrival draft (m) |  |
| `notes` | textarea | non | Observations / Remarks |  |

### `MOVEMENT` — Autorisation de mouvement / Movement authorization

demandeurs : AGE · décideurs : CAP · exécutant : — · confidentialité : N1 · validity_hours : 12 · processing_minutes : 120 · hold_point : MOVEMENT_AUTH · decision_completes : ['M0:25']

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `movement` | select | oui | Mouvement / Movement | `ARRIVAL` Entrée / accostage / Arrival / berthing; `SHIFT` Déhalage / Shifting; `DEPARTURE` Sortie / Departure |
| `requested_time` | datetime | oui | Heure souhaitée / Requested time |  |

### `MARINE_SERVICES` — Demande de pilote, remorqueurs et lamaneurs / Pilot, tugs and mooring request

demandeurs : AGE · décideurs : — (commande de service) · exécutant : SVC · confidentialité : N2 · validity_hours : 24 · processing_minutes : 360 · decision_completes : ['M0:18']

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `movement` | select | oui | Mouvement / Movement | `ARRIVAL` Entrée / accostage / Arrival / berthing; `SHIFT` Déhalage / Shifting; `DEPARTURE` Sortie / Departure |
| `requested_time` | datetime | oui | Heure de prise du pilote / Pilot boarding time |  |
| `tugs` | integer | non | Nombre de remorqueurs / Number of tugs |  |
| `mooring_gang` | boolean | non | Lamaneurs / Mooring gang |  |
| `notes` | textarea | non | Observations / Remarks |  |

### `FREE_PRATIQUE` — Libre pratique / Free pratique

demandeurs : AGE · décideurs : ADM · exécutant : — · confidentialité : N1 · validity_hours : 720 · processing_minutes : 120 · decision_completes : ['M0:21'] · approval_milestone : FREE_PRATIQUE · expected_documents : ['MDH']

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `crew` | integer | oui | Équipage à bord / Crew on board |  |
| `health_events` | textarea | non | Événements sanitaires à bord / Health events on board |  |

### `CUSTOMS_IMMIGRATION` — Formalités douanières et d'immigration (arrivée) / Customs and immigration formalities (arrival)

demandeurs : AGE · décideurs : ADM · exécutant : — · confidentialité : N2 · validity_hours : 720 · processing_minutes : 240 · decision_completes : ['M0:22']

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `crew_list` | boolean | oui | Liste d'équipage déposée au guichet unique / Crew list filed with the single window |  |
| `notes` | textarea | non | Observations / Remarks |  |

### `WASTE_COLLECTION` — Demande d'enlèvement des ordures et déchets / Garbage and waste collection request

demandeurs : AGE · décideurs : — (commande de service) · exécutant : PRE · confidentialité : N2 · validity_hours : 72 · processing_minutes : 720 · submit_completes : ['M0:16']

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `categories` | text | oui | Catégories MARPOL (I, IV, V, VI) / MARPOL categories (I, IV, V, VI) |  |
| `volume_m3` | number | oui | Volume estimé (m³) / Estimated volume (m³) |  |
| `requested_time` | datetime | non | Heure souhaitée / Requested time |  |

### `OUTWARD_FORMALITIES` — Formalités de sortie / Outward formalities

demandeurs : AGE · décideurs : ADM · exécutant : — · confidentialité : N2 · validity_hours : 48 · processing_minutes : 240 · decision_completes : ['M0:33']

Sans champ de formulaire.

### `DEPARTURE_CLEARANCE` — Congé de départ / Departure clearance

demandeurs : AGE · décideurs : CAP · exécutant : — · confidentialité : N1 · validity_hours : 24 · processing_minutes : 120 · hold_point : DEPARTURE_CLEARANCE · decision_completes : ['M0:34'] · approval_milestone : DEPARTURE_CLEARANCE

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `requested_time` | datetime | oui | Heure d'appareillage prévue / Planned departure time |  |

### `ANCHORAGE_POSITION` — Position de mouillage / Anchorage position

demandeurs : AGE · décideurs : CAP · exécutant : — · confidentialité : N1 · validity_hours : 360 · processing_minutes : 120 · decision_completes : ['MA3:A3.01']

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `eta_anchorage` | datetime | oui | Arrivée prévue en rade / Expected arrival at anchorage |  |

### `STS_ZONE` — Autorisation de zone et de fenêtre STS / STS area and window authorization

demandeurs : AGE · décideurs : CAP · exécutant : — · confidentialité : N1 · validity_hours : 72 · processing_minutes : 1440 · decision_completes : ['M3:3.03']

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `partner_vessel` | text | oui | Navire partenaire / Partner vessel |  |
| `window_from` | datetime | oui | Fenêtre — début / Window — from |  |
| `window_to` | datetime | oui | Fenêtre — fin / Window — to |  |
| `poac` | text | oui | POAC désigné / Appointed POAC |  |

### `BUNKERING` — Autorisation de soutage / Bunkering authorization

demandeurs : AGE · décideurs : CAP · exécutant : — · confidentialité : N2 · validity_hours : 24 · processing_minutes : 720 · decision_completes : ['M4:4.01']

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `grade` | text | oui | Grade / Grade |  |
| `quantity_mt` | number | oui | Quantité (t) / Quantity (t) |  |
| `supplier` | text | oui | Soutier / Supplier |  |
| `terminal_agreement` | boolean | non | Accord du terminal (SIMOPS) / Terminal agreement (SIMOPS) |  |

### `BALLAST_DISCHARGE` — Rejet d'eaux de ballast / Ballast water discharge

demandeurs : AGE · décideurs : CAP, APO · exécutant : — · confidentialité : N2 · validity_hours : 48 · processing_minutes : 720 · decision_completes : ['M5:5.04']

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `volume_m3` | number | oui | Volume (m³) / Volume (m³) |  |
| `method` | text | oui | Méthode de conformité / Compliance method |  |

### `GAS_FREEING` — Nettoyage / dégazage à quai / Cleaning / gas-freeing alongside

demandeurs : AGE · décideurs : CAP · exécutant : — · confidentialité : N2 · validity_hours : 24 · processing_minutes : 1440 · decision_completes : ['M6:6.04']

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `method` | textarea | oui | Méthode, effluents, vapeurs / Method, effluents, vapours |  |

### `HOT_WORK` — Autorisation de travaux (point chaud) / Works authorization (hot work)

demandeurs : AGE · décideurs : CAP · exécutant : — · confidentialité : N2 · validity_hours : 24 · processing_minutes : 1440 · hold_point : HOT_WORK · decision_completes : ['M7:7.04']

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `works` | textarea | oui | Nature et méthode des travaux / Nature and method of works |  |

### `IMMOBILIZATION` — Immobilisation des machines / Engine immobilisation

demandeurs : AGE · décideurs : CAP · exécutant : — · confidentialité : N2 · validity_hours : 72 · processing_minutes : 720 · decision_completes : ['M7:7.08']

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `duration_h` | number | oui | Durée (h) / Duration (h) |  |
| `return_to_service` | datetime | oui | Remise en service garantie / Guaranteed return to service |  |

### `CREW_CHANGE` — Relève d'équipage et laissez-passer / Crew change and passes

demandeurs : AGE · décideurs : ADM · exécutant : — · confidentialité : N2 · validity_hours : 72 · processing_minutes : 1440 · decision_completes : ['M8:8.02']

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `joining` | integer | oui | Relevants / Joining crew |  |
| `leaving` | integer | oui | Débarquants / Leaving crew |  |

### `DOUBLE_BANKING` — Accostage à couple / Double banking

demandeurs : AGE, TER · décideurs : CAP · exécutant : — · confidentialité : N1 · validity_hours : 72 · processing_minutes : 1440 · hold_point : DOUBLE_BANKING · submit_completes : ['M9:9.01']

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `purpose` | textarea | oui | Objet / Purpose |  |
| `duration_h` | number | oui | Durée (h) / Duration (h) |  |
| `inner_vessel` | text | oui | Navire intérieur / Inner vessel |  |

### `ANCHORAGE_EXTENSION` — Prolongation de séjour en rade ou changement de position de mouillage / Extension of stay in the roads or change of anchorage position

demandeurs : AGE · décideurs : CAP · exécutant : — · confidentialité : N1 · validity_hours : 360 · processing_minutes : 120

Le navire qui reste en rade au-delà de la durée accordée, ou qui doit changer de position, le demande à la capitainerie avant l'échéance. / A vessel that stays in the roads beyond the time granted, or must change position, asks the harbour master before the expiry.

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `reason` | textarea | oui | Motif / Reason |  |
| `duration_days` | number | oui | Durée demandée (jours) / Duration requested (days) |  |
| `new_position` | text | non | Nouvelle position souhaitée (le cas échéant) / New position wished (if any) |  |

### `ANCHORAGE_OPERATION` — Opération au mouillage (avitaillement, relève, déchets, visite par vedette) / Operation at anchorage (stores, crew change, waste, visit by launch)

demandeurs : AGE · décideurs : CAP · exécutant : — · confidentialité : N2 · validity_hours : 24 · processing_minutes : 360

Aucune opération n'est conduite au mouillage sans autorisation. Le soutage et le transbordement gardent leurs propres demandes. / No operation is carried out at anchorage without an authorization. Bunkering and ship-to-ship transfer keep their own requests.

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `operation` | select | oui | Opération / Operation | `STORES` Avitaillement par vedette / Stores by launch; `CREW` Relève d'équipage par vedette / Crew change by launch; `WASTE` Remise de déchets / Waste delivery; `VISIT` Visite à bord (inspecteur, technicien, autorité) / Visit on board (surveyor, technician, authority); `REPAIR` Petite réparation sans immobilisation / Minor repair without immobilisation; `OTHER` Autre / Other |
| `provider` | text | oui | Prestataire / Provider |  |
| `launch` | text | non | Vedette ou barge / Launch or barge |  |
| `requested_time` | datetime | oui | Heure prévue / Planned time |  |
| `duration_h` | number | non | Durée (h) / Duration (h) |  |
| `notes` | textarea | non | Observations / Remarks |  |

### `UNDERWATER_WORKS` — Travaux sous-marins (plongée, inspection ou nettoyage de coque, hélice) / Underwater works (diving, hull inspection or cleaning, propeller)

demandeurs : AGE · décideurs : CAP · exécutant : — · confidentialité : N2 · validity_hours : 24 · processing_minutes : 1440

Les plongeurs ne descendent qu'une fois les prises d'eau, l'hélice et les propulseurs isolés et consignés, et le terminal d'accord si le navire est à poste. / Divers go down only once the sea chests, the propeller and the thrusters are isolated and locked out, and the terminal has agreed if the vessel is alongside.

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `works` | textarea | oui | Nature des travaux / Nature of the works |  |
| `contractor` | text | oui | Entreprise de plongée agréée / Approved diving contractor |  |
| `divers` | integer | non | Nombre de plongeurs / Number of divers |  |
| `dive_plan` | textarea | oui | Plan de plongée et moyens de secours / Dive plan and rescue means |  |
| `window_from` | datetime | oui | Début prévu / Planned start |  |
| `duration_h` | number | oui | Durée (h) / Duration (h) |  |
| `isolation` | boolean | oui | Prises d'eau, hélice et propulseurs isolés et consignés / Sea chests, propeller and thrusters isolated and locked out |  |
| `terminal_agreement` | boolean | non | Accord du terminal (navire à poste) / Terminal agreement (vessel alongside) |  |

### `ENGINE_TRIALS` — Essais machine ou de propulsion au poste ou au mouillage / Engine or propulsion trials at the berth or at anchor

demandeurs : AGE · décideurs : CAP · exécutant : — · confidentialité : N2 · validity_hours : 24 · processing_minutes : 720

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `nature` | textarea | oui | Nature des essais / Nature of the trials |  |
| `requested_time` | datetime | oui | Heure prévue / Planned time |  |
| `duration_h` | number | oui | Durée (h) / Duration (h) |  |
| `reinforced_mooring` | boolean | non | Amarrage renforcé / Reinforced mooring |  |
| `standby_tug` | boolean | non | Remorqueur en attente / Tug standing by |  |
| `terminal_agreement` | boolean | non | Accord du terminal (navire à poste) / Terminal agreement (vessel alongside) |  |

### `ACCESS` — Accès des personnes et des véhicules en zone portuaire / Access of persons and vehicles to the port area

demandeurs : AGE · décideurs : SUR · exécutant : — · confidentialité : N3 · validity_hours : 72 · processing_minutes : 1440

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `persons` | textarea | oui | Liste nominative : nom, fonction, employeur, pièce d'identité et numéro / List of names: name, position, employer, identity paper and number |  |
| `purpose` | text | oui | Motif de l'accès / Purpose of the access |  |
| `date_from` | datetime | oui | Du / From |  |
| `date_to` | datetime | oui | Au / To |  |
| `vehicles` | textarea | non | Véhicules : type et immatriculation / Vehicles: kind and registration |  |

### `PROVISIONS` — Avitaillement : provisions, eau douce, pièces de rechange / Ship supply: provisions, fresh water, spare parts

demandeurs : AGE · décideurs : ADM · exécutant : — · confidentialité : N2 · validity_hours : 72 · processing_minutes : 1440

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `supplier` | text | oui | Fournisseur / Supplier |  |
| `goods` | textarea | oui | Nature et quantités / Goods and quantities |  |
| `delivery_time` | datetime | oui | Heure de livraison prévue / Planned delivery time |  |
| `means` | select | oui | Livraison / Delivery | `VEHICLE` Par véhicule, à quai / By vehicle, alongside; `LAUNCH` Par vedette, au mouillage / By launch, at anchorage |
| `bonded` | boolean | non | Marchandises sous douane (scellés à respecter) / Bonded goods (seals to be kept) |  |

### `MEDICAL_ASSISTANCE` — Assistance médicale ou évacuation sanitaire / Medical assistance or medical evacuation

demandeurs : AGE · décideurs : ADM · exécutant : — · confidentialité : N3 · validity_hours : 24 · processing_minutes : 30

Un blessé ou un malade à bord : la demande saisit l'autorité sanitaire, qui organise la visite ou l'évacuation. En cas de détresse, alertez d'abord par VHF ou par téléphone ; la demande en garde la trace. / An injured or sick person on board: the request reaches the health authority, which arranges the visit or the evacuation. In distress, raise the alarm by VHF or telephone first; the request keeps its trace.

| Clé | Type | Obligatoire | Libellé FR / EN | Options |
|---|---|---|---|---|
| `nature` | textarea | oui | Nature du problème (blessure, maladie, symptômes) / Nature of the problem (injury, illness, symptoms) |  |
| `person` | text | oui | Personne concernée : fonction à bord, âge / Person concerned: rank on board, age |  |
| `urgency` | select | oui | Urgence / Urgency | `IMMEDIATE` Immédiate — vie ou membre en danger / Immediate — life or limb at risk; `HOURS` Dans les heures qui viennent / Within the next hours; `PLANNED` Consultation à organiser / Consultation to arrange |
| `help` | select | oui | Aide demandée / Help requested | `VISIT` Visite d'un médecin à bord / Doctor's visit on board; `ASHORE` Consultation à terre / Consultation ashore; `EVACUATION` Évacuation sanitaire (ambulance au poste ou vedette au mouillage) / Medical evacuation (ambulance at the berth or launch at anchorage) |
| `contagious` | boolean | non | Maladie contagieuse suspectée (déclaration maritime de santé à mettre à jour) / Communicable disease suspected (maritime declaration of health to update) |  |
| `contact` | text | oui | Personne à joindre à bord ou à l'agence (nom, téléphone, VHF) / Person to reach on board or at the agency (name, telephone, VHF) |  |

## 4.6 Types de document (`DOCUMENT_TYPES`)

| Code | Libellé FR / EN | Émetteurs | Conf. | Signataires | Lecteurs (N2) | Généré | B/L | Conservation (ans) |
|---|---|---|---|---|---|---|---|---|
| `Q88` | Q88 / VPQ, plans, particularités du collecteur / Q88 / VPQ, plans, manifold particulars | AGE, NAV | N2 | — | TER, CAP, APO, SVC, INS |  |  | 10 |
| `CERTIFICATES` | Certificats statutaires et d'assurance / Statutory and insurance certificates | NAV, AGE | N2 | — | CAP, APO, ADM, TER |  |  | 10 |
| `CP_RECAP` | Recap / extrait de charte-partie et clauses d'escale / Recap / charter-party extract and call clauses | COM | N3 | — | AGE |  |  | 10 |
| `VETTING_REPORT` | Rapport SIRE / CDI et résultat du vetting / SIRE / CDI report and vetting result | TER | N2 | — | CAP, APO |  |  | 10 |
| `FAL_PROOF` | Preuve de dépôt FAL au guichet unique / Proof of FAL filing with the single window | AGE | N2 | — | ADM, CAP |  |  | 10 |
| `MDH` | Déclaration maritime de santé / Maritime declaration of health | NAV | N2 | — | ADM |  |  | 10 |
| `BALLAST_NOTIFICATION` | Notification eaux de ballast / Ballast water notification | NAV | N2 | — | CAP, APO |  |  | 10 |
| `BERTH_LIMITS` | Conditions limites d'exploitation du poste / Berth operating limits | CAP, TER | N1 | — | — |  |  | 10 |
| `NOR` | Notice de disponibilité (NOR) / Notice of readiness (NOR) | AGE, NAV | N1 | — | — |  |  | 10 |
| `SSSCL` | Liste de contrôle navire/terre (ISGOTT) / Ship/shore safety checklist (ISGOTT) | TER, NAV | N2 | — | INS |  |  | 10 |
| `PRE_TRANSFER_MINUTES` | Compte rendu de réunion pré-transfert / Pre-transfer meeting minutes | TER, NAV | N2 | — | — |  |  | 10 |
| `SECURITY_DECLARATION` | Déclaration de sûreté / Declaration of security | SUR, NAV | N2 | — | — |  |  | 10 |
| `WASTE_RECEIPT` | Bordereau de réception des déchets / Waste delivery receipt | PRE | N2 | — | APO, NAV |  |  | 10 |
| `SOF` | Rapport des faits / Statement of facts | AGE | N1 | NAV, TER | — | oui |  | 10 |
| `TIME_SHEET` | Time sheet / Time sheet | AGE, TER, NAV | N1 | — | — | oui |  | 10 |
| `PUMPING_LOG` | Journal de pompage (relevés bord et terre, écart) / Pumping log (ship and shore readings, deviation) | TER, NAV | N2 | — | NAV, TER, CAP, INS, COM, DIR | oui |  | 10 |
| `PORT_ACCOUNT` | Compte d'escale final / Final port-call account | AGE | N3 | — | COM |  |  | 10 |
| `LAYTIME_STATEMENT` | Décompte de staries proposé à l'autre partie / Laytime statement proposed to the other party | AGE, COM | N3 | — | — | oui |  | 10 |
| `IMPORT_AUTH` | Autorisation d'importation / Import authorization | AGE | N2 | — | ADM, TER |  |  | 10 |
| `EXPORT_AUTH` | Autorisation d'exportation / Export authorization | AGE | N2 | — | ADM, TER |  |  | 10 |
| `DISCHARGE_PLAN` | Plan de déchargement et de ballastage / Discharge and ballast plan | NAV | N2 | — | TER, INS |  |  | 10 |
| `LOADING_PLAN` | Plan de chargement / Loading plan | NAV | N2 | — | TER, INS |  |  | 10 |
| `LAST_CARGOES` | Trois dernières cargaisons / Last three cargoes | NAV | N2 | — | TER, INS |  |  | 10 |
| `EMPTY_TANKS_CERT` | Certificat de citernes vides / constat de ROB / Empty tanks certificate / ROB statement | INS | N2 | — | NAV, TER |  |  | 10 |
| `CLEANLINESS_CERT` | Certificat de propreté des citernes / Tank cleanliness certificate | INS | N2 | NAV, TER | — |  |  | 10 |
| `QQ_CERT` | Certificat de quantité et de qualité / Quantity and quality certificate | INS | N2 | — | NAV, TER |  |  | 10 |
| `QUALITY_CERT` | Certificat de qualité (laboratoire) / Quality certificate (laboratory) | INS | N2 | — | NAV, TER, COM, CAP, APO, DIR |  |  | 10 |
| `TERMINAL_RECEIPT` | Bon de réception du terminal / Terminal receipt | TER | N2 | — | INS |  |  | 10 |
| `CARGO_DECLARATION` | Déclaration douanière de cargaison / Customs cargo declaration | AGE | N2 | — | ADM |  |  | 10 |
| `PROTEST` | Lettre de protêt / Letter of protest | AGE, NAV, TER, INS, PRE | N2 | — | NAV, TER, INS |  |  | 10 |
| `DOC_INSTRUCTIONS` | Instruction documentaire écrite du mandant / Principal's written documentary instructions | COM | N3 | — | AGE |  |  | 10 |
| `BILL_OF_LADING` | Connaissement / Bill of lading | AGE | N2 | — | NAV, TER |  | oui | 10 |
| `EXPORT_MANIFEST` | Manifeste et déclaration d'exportation / Manifest and export declaration | AGE | N2 | — | ADM |  |  | 10 |
| `STS_NOTIFICATION` | Notification STS à l'État côtier / STS notification to the coastal State | AGE | N2 | — | SUR |  |  | 10 |
| `STS_PLAN` | Plan d'opérations STS / STS operations plan | NAV | N2 | — | PRE |  |  | 10 |
| `STS_DOC` | Dossier STS (POAC, compatibilité, défenses, flexibles) / STS file (POAC, compatibility, fenders, hoses) | AGE, PRE, NAV, COM | N2 | — | NAV, PRE |  |  | 10 |
| `INSURANCE` | Attestation d'assurance / Insurance certificate | COM, AGE | N2 | — | NAV, PRE |  |  | 10 |
| `BUNKER_DOC` | Dossier de soutage / Bunkering file | NAV, PRE | N2 | — | NAV, PRE |  |  | 10 |
| `BUNKER_DELIVERY_NOTE` | Note de livraison de soutes / Bunker delivery note | PRE | N3 | — | NAV |  |  | 10 |
| `BALLAST_DOC` | Certificat BWM et plan de gestion / BWM certificate and management plan | NAV | N2 | — | — |  |  | 10 |
| `WASTE_NOTIFICATION` | Notification des déchets à remettre / Notification of waste to deliver | NAV, AGE | N2 | — | PRE, APO |  |  | 10 |
| `CLEANING_DOC` | Dossier nettoyage / dégazage / Cleaning / gas-freeing file | NAV, AGE, PRE | N2 | — | TER |  |  | 10 |
| `GAS_FREE_CERT` | Certificat de dégazage / Gas-free certificate | INS | N2 | — | NAV, TER |  |  | 10 |
| `WORKS_DOC` | Dossier de travaux / Works file | NAV, AGE, PRE, COM | N2 | — | TER |  |  | 10 |
| `CREW_DOC` | Documents d'équipage / Crew documents | AGE | N2 | — | ADM |  |  | 10 |
| `DOUBLE_BANKING_DOC` | Dossier d'accostage à couple / Double-banking file | TER, PRE, COM, CAP | N2 | — | NAV |  |  | 10 |
| `SPM_DOC` | Rapport d'inspection SPM / SPM inspection report | TER | N2 | — | SVC |  |  | 10 |
| `PHOTO` | Photo terrain / Field photo | AGE, NAV, TER, INS, SVC, PRE, CAP, APO, ADM, SUR, COM | N2 | — | — |  |  | 10 |
| `ULLAGE_REPORT` | Rapport de jaugeage (ullage / sondage, API MPMS ch. 17) / Ullage / sounding report (API MPMS ch. 17) | INS, NAV, TER | N2 | — | NAV, TER, INS, COM |  |  | 10 |
| `HOSE_RECORD` | Relevé de connexion et de déconnexion des flexibles / bras / Hose / loading arm connection and disconnection record | TER, NAV | N2 | — | INS |  |  | 10 |
| `PILOT_CARD` | Fiche pilote et échange d'informations capitaine-pilote (IMO A.960) / Pilot card and master-pilot exchange (IMO A.960) | NAV, SVC | N2 | — | CAP |  |  | 10 |
| `FAL_FORMS` | Formulaires FAL de l'OMI (déclaration générale, équipage, provisions, effets, marchandises dangereuses) / IMO FAL forms (general declaration, crew, stores, effects, dangerous goods) | AGE, NAV | N2 | — | ADM, CAP, SUR |  |  | 10 |
| `STS_CHECKLISTS` | Listes de contrôle STS (OCIMF Ship to Ship Transfer Guide) / STS checklists (OCIMF Ship to Ship Transfer Guide) | PRE, NAV | N2 | — | CAP, AGE |  |  | 10 |
| `AUTHORIZATION` | Acte d'autorisation (décision sur une demande, code de vérification) / Authorization act (decision on a request, verification code) | CAP, APO, ADM, SUR | N1 | — | — | oui |  | 10 |
| `ARRIVAL_NOTICE` | Avis d'arrivée (préavis 72 / 48 / 24 h) / Arrival notice (72 / 48 / 24 h pre-arrival notification) | AGE | N1 | — | — |  |  | 10 |
| `SANCTIONS_CHECK` | Attestation de contrôle des listes de sanctions / Sanctions screening attestation | AGE | N2 | — | CAP, APO, COM |  |  | 10 |
| `ACCESS_LIST` | Liste d'accès en zone portuaire (personnes, véhicules) / Port area access list (persons, vehicles) | AGE, SUR | N2 | — | SUR, TER, CAP |  |  | 10 |
| `PRE_ARRIVAL_SECURITY` | Information de sûreté avant l'arrivée (ISPS) / Pre-arrival security information (ISPS) | NAV, AGE | N2 | — | SUR, CAP |  |  | 10 |
| `INERT_GAS_DECLARATION` | Déclaration d'inertage et de teneur en oxygène / Inert gas and oxygen content declaration | NAV | N2 | — | TER, INS, CAP |  |  | 10 |
| `HOT_WORK_PERMIT` | Permis de travail par point chaud / Hot work permit | NAV | N2 | — | TER, CAP, PRE |  |  | 10 |
| `ENCLOSED_SPACE_PERMIT` | Permis d'entrée en espace clos / Enclosed space entry permit | NAV | N2 | — | TER, CAP, PRE |  |  | 10 |
| `INCIDENT_REPORT` | Déclaration d'événement (blessé, décès, passager clandestin, pollution, avarie) / Declaration of an event (injury, death, stowaway, pollution, damage) | NAV, AGE, TER, SVC, INS, PRE | N2 | — | CAP, APO, ADM, SUR |  |  | 10 |
| `MOVEMENT_ORDER` | Ordre de mouvement — confirmation des services nautiques / Movement order — marine services confirmation | SVC | N1 | — | — |  |  | 10 |
| `SERVICE_NOTE` | Bon de prestation de service / Service delivery note | SVC, PRE | N2 | — | AGE, NAV, COM |  |  | 10 |
| `BERTH_READINESS` | Attestation de mise en sécurité du poste / Berth readiness and safety attestation | TER | N2 | — | CAP, NAV, SVC |  |  | 10 |
| `SHORE_TANK_REPORT` | Relevé des bacs et compteurs à terre / Shore tank and meter measurement report | TER | N2 | — | INS, NAV, COM |  |  | 10 |
| `SAMPLING_RECORD` | Procès-verbal d'échantillonnage / Sampling record | INS | N2 | — | NAV, TER, COM |  |  | 10 |
| `BUNKER_CHECKLIST` | Liste de contrôle sécurité soutage / Bunkering safety checklist | PRE, NAV | N2 | — | CAP, AGE |  |  | 10 |
| `LOI` | Lettre de garantie (livraison sans connaissement original) / Letter of indemnity (delivery without original bill of lading) | COM | N3 | — | AGE |  |  | 10 |
| `OTHER` | Autre document / Other document | AGE, NAV, TER, INS, ADM, SUR, PRE, CAP, APO, SVC, COM, DIR | N2 | — | — |  |  | 10 |
| `CARGO_MANIFEST` | Manifeste de cargaison et listes (colisage, conteneurs, unités) / Cargo manifest and lists (packing, containers, units) | AGE, NAV | N2 | — | TER, ADM, CAP, APO, INS |  |  | 10 |
| `STOWAGE_PLAN` | Plan d'arrimage / de chargement ou de déchargement (cales, ponts, séquence) / Stowage / loading or discharge plan (holds, decks, sequence) | NAV, AGE | N2 | — | TER, INS, CAP |  |  | 10 |
| `BAY_PLAN` | Plan de chargement conteneurs (bay plan, listes EDI) / Container bay plan (EDI lists) | AGE, NAV | N2 | — | TER, INS |  |  | 10 |
| `DG_DECLARATION` | Déclaration de marchandises dangereuses (Code IMDG, FAL 7) / Dangerous goods declaration (IMDG Code, FAL 7) | AGE, NAV | N2 | — | TER, CAP, APO, SUR, ADM, SVC |  |  | 10 |
| `CARGO_INFO_IMSBC` | Déclaration de cargaison du chargeur (Code IMSBC : groupe, humidité, TML) / Shipper's cargo declaration (IMSBC Code: group, moisture, TML) | AGE, COM | N2 | — | NAV, TER, INS, CAP |  |  | 10 |
| `BLU_AGREEMENT` | Accord de chargement / déchargement navire-terminal (Code BLU) / Ship/terminal loading / unloading agreement (BLU Code) | TER, NAV | N2 | NAV, TER | INS, CAP |  |  | 10 |
| `DRAFT_SURVEY_REPORT` | Rapport de draft survey / Draft survey report | INS | N2 | — | NAV, TER, COM |  |  | 10 |
| `HOLD_INSPECTION` | Rapport d'inspection des cales / de la cargaison / Hold / cargo inspection report | INS, TER | N2 | — | NAV, TER, COM |  |  | 10 |
| `TALLY_SHEET` | Feuille de pointage et constat de réception (out-turn) / Tally sheet and out-turn statement | TER, INS | N2 | NAV, TER | INS, COM |  |  | 10 |
| `MATES_RECEIPT` | Reçu de bord (mate's receipt) / Mate's receipt | NAV | N2 | — | AGE, TER, COM |  |  | 10 |
| `OUTTURN_REPORT` | Rapport d'opération / de réception du terminal (out-turn, mouvements, pesées) / Terminal operation / out-turn report (moves, weighings) | TER | N2 | — | INS, NAV, COM |  |  | 10 |
| `CARGO_DAMAGE_REPORT` | Constat de dommages ou de manquants / Damage or shortage report | INS, TER, NAV, AGE | N2 | NAV, TER | INS, COM, CAP |  |  | 10 |
| `BLU_CHECKLIST` | Liste de contrôle navire/terre — vrac sec (Code BLU) / Ship/shore safety checklist — dry bulk (BLU Code) | TER, NAV | N2 | — | INS |  |  | 10 |
| `CARGO_SAFETY_CHECKLIST` | Liste de contrôle sécurité des opérations de manutention (conteneurs, divers, roulier) / Cargo operations safety checklist (containers, general cargo, ro-ro) | TER, NAV | N2 | — | INS |  |  | 10 |
| `PAEC` | Échange d'informations avant l'arrivée navire-terminal (ISGOTT 22.2) / Pre-arrival ship/terminal exchange of information (ISGOTT 22.2) | NAV, AGE, TER | N2 | — | TER, CAP, SVC, INS | oui |  | 10 |
| `VETTING_CHECKLIST` | Grille de vetting du navire au regard des limites du poste / Vessel vetting checklist against the berth limits | TER, CAP | N2 | — | CAP, APO, COM | oui |  | 10 |
| `CARGO_HANDLING_PLAN` | Plan de manutention de la cargaison (terminal) / Cargo handling plan (terminal) | TER | N2 | NAV, TER | INS, CAP | oui |  | 10 |
| `BERTH_OCCUPATION` | Plan d'occupation des postes / conférence de placement / Berth occupation plan / placement conference | CAP, APO | N1 | — | — | oui |  | 10 |

## 4.7 Causes d'interruption (`CAUSES`, liste fermée)

| Code | Imputation | Libellé FR / EN |
|---|---|---|
| `SHORE_TANK_SWITCH` | SHORE | Changement de bac à terre / Shore tank switch |
| `SHORE_ULLAGE` | SHORE | Creux insuffisant à terre / Insufficient shore ullage |
| `SHORE_PUMP` | SHORE | Panne de pompe ou de ligne à terre / Shore pump or line failure |
| `SHORE_POWER` | SHORE | Coupure électrique terminal / Terminal power failure |
| `SHORE_LAB` | SHORE | Attente d'analyse laboratoire terre / Waiting for shore laboratory |
| `SHIP_PUMP` | SHIP | Panne de pompe ou d'équipement bord / Ship pump or equipment failure |
| `SHIP_BALLAST` | SHIP | Ballastage / déballastage du navire / Ship ballasting / deballasting |
| `SHIP_INERT_GAS` | SHIP | Gaz inerte ou O₂ hors limites / Inert gas or O₂ out of limits |
| `SHIP_STRIPPING` | SHIP | Assèchement / changement de citerne bord / Stripping / ship tank change |
| `SHIP_REQUEST` | SHIP | Arrêt demandé par le bord / Stop requested by the ship |
| `SURVEYOR` | THIRD | Attente surveyor / jaugeage intermédiaire / Waiting for surveyor / intermediate gauging |
| `CUSTOMS` | THIRD | Blocage douanier / Customs hold |
| `AUTHORITY_ORDER` | THIRD | Ordre de la capitainerie / Harbour master's order |
| `SECURITY_ALERT` | THIRD | Alerte de sûreté / Security alert |
| `WEATHER_LIMITS` | WEATHER | Dépassement des limites météo (vent, houle, courant) / Weather limits exceeded (wind, swell, current) |
| `LIGHTNING` | WEATHER | Orage / risque de foudre / Thunderstorm / lightning risk |
| `OTHER` | — (à préciser) | Autre — motif obligatoire / Other — reason mandatory |

## 4.8 Ports pilotes et postes (`PORTS`)


### `SLFNA` — Freetown (SL, Africa/Freetown, langue en)

Cadre de la carte AIS : lat 8.350000 → 8.580000, lon -13.550000 → -13.120000 (indicatif, à valider par la capitainerie).

| Code | Zone | Nom FR / EN | Latitude | Longitude | Rayon (m) |
|---|---|---|---|---|---|
| `KISSY-JETTY` | JETTY | Appontement pétrolier de Kissy / Kissy oil jetty | 8.480000 | -13.195000 | — |
| `FNA-ANCH` | ANCHORAGE | Rade de Freetown — mouillage pétroliers / Freetown roads — tanker anchorage | 8.500000 | -13.260000 | 1500 |
| `FNA-STS` | STS_AREA | Zone STS au large de Freetown / Freetown offshore STS area | 8.400000 | -13.450000 | 2500 |

### `TGLFW` — Lomé (TG, Africa/Lome, langue fr)

Cadre de la carte AIS : lat 5.950000 → 6.160000, lon 1.180000 → 1.420000 (indicatif, à valider par la capitainerie).

| Code | Zone | Nom FR / EN | Latitude | Longitude | Rayon (m) |
|---|---|---|---|---|---|
| `LFW-APP` | JETTY | Appontement pétrolier de Lomé / Lomé oil jetty | 6.128000 | 1.287000 | — |
| `LFW-RADE` | ANCHORAGE | Rade de Lomé — mouillage / Lomé roads — anchorage | 6.080000 | 1.300000 | 1500 |
| `LFW-STS` | STS_AREA | Zone STS au large de Lomé / Lomé offshore STS area | 6.000000 | 1.350000 | 2500 |

## 4.10 Sécurité du port (`apps/safety/catalog.py`, 1.7)

Catégories, gravités et rubriques de la déclaration d'incident ; types d'activité (exercices, formations, audits, inspections, réunions) installés dans chaque port au premier usage — leurs fréquences sont des valeurs de départ que le port ajuste. Une catégorie de sûreté (`SEC`) est déposée dans l'espace sûreté chiffré (N4).

### 4.10.1 Gravités (`SEVERITIES`)

| Code | Libellé FR / EN | Référence |
|---|---|---|
| `NEAR_MISS` | Presque-accident / situation dangereuse / Near miss / hazardous occurrence | ISM 9 |
| `MARINE_INCIDENT` | Incident maritime (aurait pu mettre en danger) / Marine incident (endangered, or could have) | MSC.255(84) §2 |
| `LESS_SERIOUS` | Événement de mer peu grave / Less serious marine casualty | MSC.255(84) §2 |
| `SERIOUS` | Événement de mer grave (échouement, abordage, incendie, pollution, avarie nécessitant un remorquage…) / Serious marine casualty (grounding, collision, fire, pollution, breakdown needing towage…) | MSC.255(84) §2 |
| `VERY_SERIOUS` | Événement de mer très grave (perte du navire, perte de vie, pollution grave) / Very serious marine casualty (loss of the ship, loss of life, severe pollution) | MSC.255(84) §2 |

### 4.10.2 Catégories d'incident (`CATEGORIES`, 30)

| Code | Libellé FR / EN | Domaine | Groupe | Textes | Avis à la capitainerie (h) |
|---|---|---|---|---|---|
| `COLLISION` | Abordage / Collision | exploitation | Événements de mer | SOLAS I/21 · COLREG · MSC.255(84) | 1 |
| `CONTACT` | Contact / heurt (quai, défenses, bouée, structure) / Contact / allision (quay, fenders, buoy, structure) | exploitation | Événements de mer | SOLAS I/21 · MSC.255(84) | 1 |
| `GROUNDING` | Échouement / touchage / Grounding / touching the bottom | exploitation | Événements de mer | SOLAS I/21 · MSC.255(84) | 1 |
| `FIRE` | Incendie / explosion / Fire / explosion | exploitation | Événements de mer | SOLAS II-2 · FSS Code · MSC.255(84) | 0 |
| `FLOODING` | Envahissement, gîte, chavirement, voie d'eau / Flooding, list, capsize, hull breach | exploitation | Événements de mer | SOLAS II-1 · MSC.255(84) | 1 |
| `MACHINERY` | Avarie de propulsion / de barre / black-out / Propulsion / steering failure / blackout | exploitation | Événements de mer | SOLAS II-1 · MSC.255(84) | 1 |
| `MOORING` | Rupture d'amarres / dérive le long du quai / Mooring failure / breakout alongside | exploitation | Événements de mer | OCIMF MEG4 · ISM 9 | 1 |
| `POLLUTION` | Pollution / rejet / déversement / Pollution / discharge / spill | exploitation | Pollution et matières dangereuses | MARPOL Annexes I–VI · Protocol I · OPRC 1990 | 0 |
| `DG_RELEASE` | Fuite ou libération de marchandises dangereuses / gaz / vapeurs / Release of dangerous goods / gas / vapour | exploitation | Pollution et matières dangereuses | SOLAS VII · IMDG Code · IBC / IGC Codes | 0 |
| `CARGO` | Avarie, perte ou contamination de la cargaison (conteneurs à la mer inclus) / Cargo damage, loss or contamination (containers lost included) | exploitation | Cargaison | SOLAS VI · CSS Code · MSC.1/Circ.1679 | 6 |
| `INJURY` | Accident du travail / blessure / Accident at work / injury | exploitation | Personnes et santé | MLC 2006 reg. 4.3 · ISM 9 | 1 |
| `FATALITY` | Décès / disparu / Fatality / missing person | exploitation | Personnes et santé | SOLAS I/21 · MLC 2006 reg. 4.3 · MSC.255(84) | 0 |
| `MOB` | Homme à la mer / chute à l'eau / Man overboard / fall into the water | exploitation | Personnes et santé | SOLAS III · SAR Convention | 0 |
| `PILOT_TRANSFER` | Incident de transfert du pilote (échelle, plateforme) / Pilot transfer incident (ladder, platform) | exploitation | Personnes et santé | SOLAS V/23 · IMPA | 6 |
| `HEALTH` | Événement de santé publique à bord (maladie, décès suspect) / Public-health event on board (illness, suspect death) | exploitation | Personnes et santé | IHR 2005 · Maritime Declaration of Health | 1 |
| `EQUIPMENT` | Défaillance d'équipement (portique, bras, flexible, arrêt d'urgence, passerelle) / Equipment failure (crane, loading arm, hose, ESD, gangway) | exploitation | Équipements et navigation | ISM 10 · OCIMF MEG4 · ISGOTT | 6 |
| `NAV_HAZARD` | Danger pour la navigation (épave, objet flottant, feu éteint) / Hazard to navigation (wreck, floating object, light out) | exploitation | Équipements et navigation | SOLAS V/31 · SOLAS V/4 | 1 |
| `NEAR_MISS` | Presque-accident / situation dangereuse / Near miss / hazardous occurrence | exploitation | Autres | ISM 9 | 24 |
| `OTHER_OPS` | Autre événement de sécurité ou d'environnement / Other safety or environmental event | exploitation | Autres | ISM 9 | 24 |
| `SEC_ACCESS` | Accès non autorisé / intrusion en zone d'accès restreint / Unauthorised access / breach of a restricted area | sûreté (N4) | Sûreté (ISPS) — déposé dans l'espace sûreté chiffré | ISPS Code A/7, A/14 · SOLAS XI-2/8 | 1 |
| `SEC_WEAPON` | Arme, explosif ou substance dangereuse découverts / Weapon, explosive or dangerous substance found | sûreté (N4) | Sûreté (ISPS) — déposé dans l'espace sûreté chiffré | ISPS Code A/7, A/14 · SOLAS XI-2 | 0 |
| `SEC_STOWAWAY` | Passager clandestin / Stowaway | sûreté (N4) | Sûreté (ISPS) — déposé dans l'espace sûreté chiffré | FAL Convention · IMO Guidelines on stowaways (A.871(20)) | 1 |
| `SEC_THREAT` | Menace (alerte à la bombe, menace reçue, comportement suspect) / Threat (bomb warning, threat received, suspicious behaviour) | sûreté (N4) | Sûreté (ISPS) — déposé dans l'espace sûreté chiffré | ISPS Code A/7, A/14 · SOLAS XI-2 | 0 |
| `SEC_PIRACY` | Piraterie / vol à main armée / abordage hostile / Piracy / armed robbery / hostile boarding | sûreté (N4) | Sûreté (ISPS) — déposé dans l'espace sûreté chiffré | MSC.1/Circ.1333 · MSC.1/Circ.1334 · UNCLOS 101 | 0 |
| `SEC_SSAS` | Alerte de sûreté du navire (SSAS) déclenchée / Ship security alert (SSAS) activated | sûreté (N4) | Sûreté (ISPS) — déposé dans l'espace sûreté chiffré | SOLAS XI-2/6 | 0 |
| `SEC_PLAN_BREACH` | Manquement au plan de sûreté (navire ou installation) / Breach of the security plan (ship or facility) | sûreté (N4) | Sûreté (ISPS) — déposé dans l'espace sûreté chiffré | ISPS Code A/9, A/16 · SOLAS XI-2 | 6 |
| `SEC_CYBER` | Incident cyber touchant un système du navire ou du port / Cyber incident affecting a ship or port system | sûreté (N4) | Sûreté (ISPS) — déposé dans l'espace sûreté chiffré | MSC.428(98) · MSC-FAL.1/Circ.3 | 6 |
| `SEC_CONTRABAND` | Contrebande, stupéfiants, trafic / Contraband, drugs, smuggling | sûreté (N4) | Sûreté (ISPS) — déposé dans l'espace sûreté chiffré | ISPS Code · droit national / national law | 6 |
| `SEC_SURVEILLANCE` | Surveillance suspecte, drone, embarcation suspecte / Suspicious surveillance, drone, suspicious craft | sûreté (N4) | Sûreté (ISPS) — déposé dans l'espace sûreté chiffré | ISPS Code · SOLAS XI-2 | 1 |
| `SEC_SABOTAGE` | Sabotage, détournement, attaque / Sabotage, hijack, attack | sûreté (N4) | Sûreté (ISPS) — déposé dans l'espace sûreté chiffré | ISPS Code · SOLAS XI-2 · SUA 1988 | 0 |

### 4.10.3 Rubriques (`SECTIONS`)

Une rubrique s'applique aux catégories qu'elle nomme (`*` : toutes les catégories d'exploitation ; pour une catégorie de sûreté, seules les rubriques d'intervention, de preuves et d'avis parmi celles-là, plus celles qui la nomment). Types : text, textarea, number, integer, datetime, boolean, select, multiselect ; un champ s'envoie `f_<clé>` depuis l'écran, `<clé>` dans `details` par l'API.

#### `conditions` — Conditions au moment de l'événement / Conditions at the time

S'applique à : toutes les catégories d'exploitation

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `light` | Lumière / Light | select | `DAY` Jour; `TWILIGHT` Crépuscule; `NIGHT` Nuit |
| `wind_kn` | Vent (nœuds) / Wind (knots) | number | — |
| `wind_dir` | Direction du vent / Wind direction | text | — |
| `sea_state` | État de la mer / Sea state | select | `CALM` Calme (0–1); `SLIGHT` Belle (2–3); `MODERATE` Peu agitée à agitée (4–5); `ROUGH` Forte ou plus (6+) |
| `visibility_nm` | Visibilité (milles) / Visibility (nm) | number | — |
| `tide` | Marée / Tide | select | `LOW` Basse mer; `RISING` Montante; `HIGH` Pleine mer; `FALLING` Descendante |
| `current_kn` | Courant (nœuds) / Current (knots) | number | — |

#### `ship` — Navire — situation d'exploitation / Ship — operating situation

S'applique à : `COLLISION`, `CONTACT`, `GROUNDING`, `FIRE`, `FLOODING`, `MACHINERY`, `MOORING`, `POLLUTION`, `DG_RELEASE`, `CARGO`, `MOB`, `PILOT_TRANSFER`, `INJURY`, `FATALITY`, `HEALTH`, `NAV_HAZARD`, `NEAR_MISS`, `OTHER_OPS`

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `ship_status` | Situation du navire / Ship's status | select | `ANCHOR` Au mouillage; `PILOTAGE` En manœuvre / pilotage; `UNDERWAY` Route libre; `ALONGSIDE_IDLE` À quai, sans opération; `CARGO` Opération commerciale; `BUNKER` Soutage; `STS` Transfert de navire à navire; `DOUBLE_BANK` Accosté à couple; `YARD` Réparation / cale sèche |
| `pilot_on_board` | Pilote à bord / Pilot on board | boolean | — |
| `tugs` | Remorqueurs en assistance / Tugs in attendance | integer | — |
| `master_conning` | Capitaine à la manœuvre / Master conning | boolean | — |
| `persons_on_board` | Personnes à bord / Persons on board | integer | — |
| `last_port` | Dernier port / Last port | text | — |
| `next_port` | Prochain port / Next port | text | — |
| `cargo_on_board` | Cargaison à bord (nature, quantité) / Cargo on board (nature, quantity) | text | — |
| `draught_fwd` | Tirant d'eau avant (m) / Draught forward (m) | number | — |
| `draught_aft` | Tirant d'eau arrière (m) / Draught aft (m) | number | — |
| `class_society` | Société de classification / Classification society | text | — |
| `pi_club` | Club P&I / P&I club | text | — |
| `company_doc` | Compagnie (ISM, document de conformité) / Company (ISM, document of compliance) | text | — |

#### `manoeuvre` — Contact, abordage, échouement, amarrage / Contact, collision, grounding, mooring

S'applique à : `COLLISION`, `CONTACT`, `GROUNDING`, `MOORING`

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `other_vessel` | Autre navire (nom, OMI) / Other vessel (name, IMO) | text | — |
| `object_struck` | Objet heurté / Object struck | select | `FENDER` Défense; `DOLPHIN` Duc d'Albe; `JETTY` Quai / appontement; `BUOY` Bouée; `SHIP` Navire; `LOADING_ARM` Bras de chargement; `OTHER` Autre |
| `speed_kn` | Vitesse (nœuds) / Speed (knots) | number | — |
| `heading` | Cap / Heading | text | — |
| `ukc_m` | Pied de pilote estimé (m) / Under-keel clearance estimated (m) | number | — |
| `lines_parted` | Amarres rompues (nombre) / Mooring lines parted (number) | integer | — |
| `manifold_connected` | Flexibles / bras connectés au moment des faits / Hoses / arms connected at the time | boolean | — |
| `esd_activated` | Arrêt d'urgence (ESD) déclenché / Emergency shutdown (ESD) activated | boolean | — |
| `emergency_release` | Déconnexion d'urgence (ERS / PERC) utilisée / Emergency release (ERS / PERC) used | boolean | — |

#### `fire` — Incendie / explosion / Fire / explosion

S'applique à : `FIRE`

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `fire_location` | Lieu / Location | select | `ENGINE` Machine; `CARGO` Zone de cargaison / pont; `ACCOM` Emménagements; `SHORE` Terre / terminal; `VEHICLE` Véhicule / engin; `OTHER` Autre |
| `ignition_source` | Source d'inflammation présumée / Suspected ignition source | text | — |
| `hot_work` | Travaux par points chauds en cours (permis) / Hot work in progress (permit) | boolean | — |
| `fixed_system_used` | Installation fixe utilisée / Fixed system used | boolean | — |
| `brigade_called` | Sapeurs-pompiers appelés / Fire brigade called | boolean | — |
| `extinguished_at` | Éteint à / Extinguished at | datetime | — |
| `reignition_risk` | Risque de reprise / Risk of re-ignition | boolean | — |

#### `pollution` — Pollution et matières dangereuses / Pollution and dangerous goods

S'applique à : `POLLUTION`, `DG_RELEASE`, `FIRE`, `COLLISION`, `CONTACT`, `GROUNDING`, `FLOODING`, `CARGO`

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `marpol_annex` | Annexe MARPOL concernée / MARPOL annex concerned | select | `I` I — hydrocarbures; `II` II — substances liquides nocives; `III` III — colis dangereux; `IV` IV — eaux usées; `V` V — ordures; `VI` VI — émissions atmosphériques; `NONE` Aucune (hors MARPOL) |
| `substance` | Substance (nom, numéro ONU, classe IMDG) / Substance (name, UN number, IMDG class) | text | — |
| `quantity_estimated` | Quantité estimée / Estimated quantity | number | — |
| `quantity_unit` | Unité / Unit | select | `L` litres; `M3` m³; `T` tonnes; `KG` kg |
| `pollution_source` | Origine / Source | select | `CARGO_TANK` Citerne de cargaison; `BUNKER` Soute; `HOSE` Flexible / bras; `MANIFOLD` Manifold; `OVERFLOW` Débordement; `BILGE` Cale / slops; `SHORE` Installation à terre; `UNKNOWN` Inconnue |
| `pollution_status` | Situation / Status | select | `ONGOING` En cours; `STOPPED` Arrêté; `CONTAINED` Contenu; `DISPERSING` Dispersion en cours |
| `area_m2` | Surface touchée (m²) / Area affected (m²) | number | — |
| `drift` | Dérive prévue (direction, vitesse) / Expected drift (direction, speed) | text | — |
| `shoreline` | Littoral ou berges touchés / Shoreline affected | boolean | — |
| `wildlife` | Faune, zone sensible touchée / Wildlife, sensitive area affected | boolean | — |
| `containment` | Mesures de confinement et de récupération / Containment and recovery measures | textarea | — |
| `tier` | Niveau de réponse (OPRC) / Response tier (OPRC) | select | `TIER1` Niveau 1 — local, sur site; `TIER2` Niveau 2 — régional; `TIER3` Niveau 3 — national / international |
| `samples` | Échantillons prélevés / Samples taken | boolean | — |
| `marpol_report` | Rapport de l'article 8 / Protocole I adressé à l'État côtier / Protocol I report sent to the coastal State | boolean | — |

#### `cargo` — Cargaison et conteneurs / Cargo and containers

S'applique à : `CARGO`, `DG_RELEASE`, `FIRE`, `COLLISION`, `CONTACT`

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `cargo_nature` | Nature de la cargaison / Nature of the cargo | text | — |
| `cargo_lost` | Quantité endommagée ou perdue / Quantity damaged or lost | text | — |
| `containers_lost` | Conteneurs perdus (nombre) / Containers lost (number) | integer | — |
| `containers_dg` | dont marchandises dangereuses (nombre) / of which dangerous goods (number) | integer | — |
| `lost_position` | Position de la perte / Position of the loss | text | — |
| `stowage_plan_sent` | Plan d'arrimage / BAPLIE communiqué / Stowage plan / BAPLIE sent | boolean | — |

#### `persons` — Personnes / Persons

S'applique à : `COLLISION`, `CONTACT`, `GROUNDING`, `FIRE`, `FLOODING`, `MOORING`, `POLLUTION`, `DG_RELEASE`, `CARGO`, `INJURY`, `FATALITY`, `MOB`, `PILOT_TRANSFER`, `HEALTH`, `EQUIPMENT`, `OTHER_OPS`

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `fatalities` | Morts / Fatalities | integer | — |
| `missing` | Disparus / Missing | integer | — |
| `injured_serious` | Blessés graves / Seriously injured | integer | — |
| `injured_minor` | Blessés légers / Slightly injured | integer | — |
| `evacuated` | Personnes évacuées / Persons evacuated | integer | — |
| `medevac` | Évacuation sanitaire / Medical evacuation | boolean | — |
| `persons_category` | Qui / Who | multiselect | `CREW` Équipage; `PILOT` Pilote; `PORT_STAFF` Personnel du port; `TERMINAL` Personnel du terminal; `CONTRACTOR` Prestataire; `VISITOR` Visiteur; `PASSENGER` Passager |
| `lost_time_days` | Jours d'arrêt de travail (estimés) / Lost working days (estimated) | integer | — |
| `persons_note` | Nature des atteintes (sans nom : l'identité va aux autorités, hors plateforme) / Nature of the harm (no names: identities go to the authorities, outside the platform) | textarea | — |

#### `health` — Santé publique / Public health

S'applique à : `HEALTH`

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `persons_ill` | Personnes malades / Persons ill | integer | — |
| `symptoms` | Signes / Signs and symptoms | textarea | — |
| `ports_visited` | Ports visités dans les 30 jours / Ports visited in the last 30 days | text | — |
| `quarantine` | Mise en quarantaine / isolement / Quarantine / isolation | boolean | — |
| `mdh_filed` | Déclaration maritime de santé déposée / Maritime Declaration of Health filed | boolean | — |

#### `equipment` — Équipement / Equipment

S'applique à : `EQUIPMENT`, `PILOT_TRANSFER`, `NAV_HAZARD`, `MACHINERY`

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `equipment_kind` | Équipement / Equipment | select | `CRANE` Grue / portique; `ARM` Bras de chargement; `HOSE` Flexible; `ESD` Arrêt d'urgence / liaison navire-terre; `FENDER` Défense; `WINCH` Treuil / croc d'amarrage; `GANGWAY` Passerelle; `LADDER` Échelle de pilote; `LIGHT` Feu / balise; `POWER` Énergie / alimentation; `OTHER` Autre |
| `failure_mode` | Mode de défaillance / Failure mode | textarea | — |
| `certificate_valid` | Certificat / contrôle périodique valide / Certificate / periodic test valid | select | `YES` Oui; `NO` Non; `UNKNOWN` Inconnu |
| `equipment_out_of_service` | Mis hors service / Taken out of service | boolean | — |

#### `damage` — Dommages / Damage

S'applique à : toutes les catégories d'exploitation

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `ship_damage` | Dommages au navire / Damage to the ship | select | `NONE` Aucun; `MINOR` Léger; `SIGNIFICANT` Important; `MAJOR` Majeur; `TOTAL_LOSS` Perte totale |
| `ship_damage_desc` | Description (navire) / Description (ship) | textarea | — |
| `seaworthy` | Navire en état de naviguer / Ship seaworthy | select | `YES` Oui; `NO` Non; `UNKNOWN` Inconnu |
| `towage_needed` | Remorquage / assistance nécessaire / Towage / assistance needed | boolean | — |
| `port_damage_desc` | Dommages à l'installation portuaire (quai, défenses, équipements) / Damage to the port facility (quay, fenders, equipment) | textarea | — |
| `third_party_damage` | Dommages aux tiers / Third-party damage | textarea | — |
| `cost_estimate` | Coût estimé / Estimated cost | number | — |
| `cost_currency` | Devise / Currency | text | — |
| `class_notified` | Société de classification informée / Classification society informed | boolean | — |
| `survey_required` | Visite exigée avant reprise / Survey required before resuming | boolean | — |
| `operations_stopped_h` | Arrêt des opérations (heures) / Operations stopped (hours) | number | — |

#### `response` — Intervention / Response

S'applique à : toutes les catégories d'exploitation

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `services_called` | Services appelés / Services called | multiselect | `FIRE` Sapeurs-pompiers; `AMBULANCE` SAMU / ambulance; `POLICE` Police; `MRCC` MRCC / garde-côtes / SAR; `TUGS` Remorqueurs; `OSRO` Société de lutte antipollution; `CLASS` Société de classification; `ENV` Autorité de l'environnement; `CUSTOMS` Douane; `OTHER` Autre |
| `plans_activated` | Plans activés / Plans activated | multiselect | `SHIP_PLAN` Plan d'urgence du navire; `SOPEP` SOPEP / SMPEP; `PORT_PLAN` Plan d'urgence du port; `OPRC` Plan de lutte antipollution (OPRC); `MASS_CASUALTY` Plan de secours à nombreuses victimes; `TERMINAL` Plan d'urgence du terminal |
| `immediate_actions` | Mesures immédiates prises / Immediate action taken | textarea | — |
| `situation_now` | Situation actuelle / Present situation | select | `UNDER_CONTROL` Maîtrisée; `ONGOING` En cours; `ESCALATING` S'aggrave |
| `assistance_needed` | Assistance demandée à la capitainerie / Assistance asked of the harbour master | textarea | — |

#### `notified` — Qui a été prévenu / Who has been told

S'applique à : toutes les catégories d'exploitation

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `notified` | Parties informées / Parties informed | multiselect | `OWNER` Armateur / compagnie (DPA); `FLAG` État du pavillon; `COASTAL` État côtier / autorité maritime; `CLASS` Classification; `PI` Club P&I; `CHARTERER` Affréteur; `TERMINAL` Terminal; `PSC` Contrôle par l'État du port; `INVESTIGATOR` Organisme d'enquête sur les accidents; `ENV` Autorité de l'environnement |
| `first_notified_at` | Premier avis à la capitainerie (date et heure) / First notice to the harbour master (date and time) | datetime | — |
| `dpa_name` | Personne désignée à terre (DPA) / contact compagnie / Designated person ashore (DPA) / company contact | text | — |

#### `evidence` — Preuves à conserver / Evidence to keep

S'applique à : toutes les catégories d'exploitation

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `vdr_saved` | Enregistreur de données (VDR / S-VDR) sauvegardé — SOLAS V/20 / Voyage data recorder (VDR / S-VDR) saved — SOLAS V/20 | select | `YES` Oui; `NO` Non; `UNKNOWN` Inconnu |
| `ais_saved` | Données AIS conservées / AIS data kept | boolean | — |
| `cctv_saved` | Vidéosurveillance conservée / CCTV kept | boolean | — |
| `logs_secured` | Journaux (bord, machine, cargaison, radio) conservés / Logs (deck, engine, cargo, radio) secured | boolean | — |
| `statements` | Déclarations de témoins recueillies (nombre) / Witness statements taken (number) | integer | — |
| `photos` | Photographies prises / Photographs taken | boolean | — |
| `evidence_note` | Autres éléments conservés / Other items kept | textarea | — |

#### `investigation` — Enquête et analyse (complétée par la capitainerie) / Investigation and analysis (completed by the harbour master)

S'applique à : toutes les catégories d'exploitation

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `investigation_kind` | Enquête / Investigation | select | `NONE` Aucune; `INTERNAL` Interne au port; `COMPANY` Compagnie (ISM); `PORT_STATE` État du port; `FLAG_STATE` État du pavillon; `CASUALTY_BODY` Organisme d'enquête (Code MSC.255(84)); `JOINT` Conjointe |
| `investigation_lead` | Responsable de l'enquête / Investigation lead | text | — |
| `investigation_ref` | Référence du rapport / Report reference | text | — |
| `immediate_cause` | Cause immédiate / Immediate cause | textarea | — |
| `root_cause` | Cause racine / Root cause | textarea | — |
| `contributing` | Facteurs contributifs / Contributing factors | multiselect | `FATIGUE` Fatigue; `COMMS` Communication / langue; `PROCEDURE` Procédure absente ou non suivie; `MAINTENANCE` Maintenance; `TRAINING` Formation / compétence; `DESIGN` Conception / ergonomie; `SUPERVISION` Supervision / organisation; `WEATHER` Conditions météo / mer; `EXTERNAL` Facteur externe |
| `ism_nonconformity` | Non-conformité au code ISM (§9) relevée / ISM Code non-conformity (§9) found | boolean | — |
| `plan_review_needed` | Plan d'urgence ou procédure à réviser / Emergency plan or procedure to be revised | boolean | — |

#### `security` — Sûreté — faits (ISPS) / Security — the facts (ISPS)

S'applique à : `SEC_*`

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `security_level` | Niveau de sûreté en vigueur / Security level in force | select | `1` 1; `2` 2; `3` 3 |
| `side` | Côté concerné / Side concerned | select | `SHIP` Navire; `FACILITY` Installation portuaire; `INTERFACE` Interface navire / installation; `TWO_SHIPS` Deux navires (STS) |
| `where_restricted` | Zone d'accès restreint concernée / Restricted area concerned | text | — |
| `persons_count` | Personnes en cause (nombre) / Persons involved (number) | integer | — |
| `persons_description` | Description des personnes (sans identité nominative superflue) / Description of the persons | textarea | — |
| `weapons` | Armes, engins ou substances (nature, nombre) / Weapons, devices or substances (kind, number) | textarea | — |
| `how_detected` | Comment découvert / How it was detected | text | — |
| `threat_channel` | Canal de la menace / Channel of the threat | select | `PHONE` Téléphone; `RADIO` Radio / VHF; `EMAIL` Courriel / message; `PERSON` En personne; `OTHER` Autre |
| `ssas` | SSAS déclenché / SSAS activated | boolean | — |
| `pfso_informed` | Agent de sûreté de l'installation (PFSO) informé / PFSO informed | boolean | — |
| `sso_informed` | Agent de sûreté du navire (SSO) informé / SSO informed | boolean | — |
| `cso_informed` | Agent de sûreté de la compagnie (CSO) informé / CSO informed | boolean | — |
| `dos_in_force` | Déclaration de sûreté en vigueur / Declaration of security in force | boolean | — |
| `authorities` | Autorités prévenues / Authorities told | multiselect | `POLICE` Police; `NAVY` Marine / garde-côtes; `ADMIN` Administration du pavillon; `CONTRACTING_GOV` Gouvernement contractant (autorité désignée); `CUSTOMS` Douane; `INTEL` Renseignement |
| `measures` | Mesures prises (relèvement du niveau, fouille, isolement, évacuation…) / Measures taken (raised level, search, isolation, evacuation…) | textarea | — |
| `evidence_kept` | Éléments conservés (vidéo, registres, objets saisis) / Evidence kept (video, logs, items seized) | textarea | — |
| `level_changed` | Niveau de sûreté relevé à la suite / Security level raised afterwards | boolean | — |

#### `piracy` — Piraterie / vol à main armée / Piracy / armed robbery

S'applique à : `SEC_PIRACY`, `SEC_SABOTAGE`

| Clé | Libellé FR / EN | Type | Choix |
|---|---|---|---|
| `position` | Position (latitude, longitude) / Position (latitude, longitude) | text | — |
| `in_territorial_sea` | Dans les eaux territoriales / au port / In territorial waters / in port | select | `PORT` Au port; `TERRITORIAL` Eaux territoriales; `HIGH_SEAS` Haute mer |
| `attackers` | Assaillants (nombre, armes, embarcations) / Attackers (number, weapons, craft) | text | — |
| `boarded` | Navire abordé / Vessel boarded | boolean | — |
| `property_stolen` | Biens volés / Property stolen | textarea | — |
| `crew_harmed` | Équipage blessé, pris en otage ou enlevé / Crew injured, held hostage or kidnapped | boolean | — |
| `action_by_ship` | Mesures du navire (citadelle, manœuvre, appel) / Ship's response (citadel, manoeuvre, call) | textarea | — |

### 4.10.4 Types d'activité (`ACTIVITY_TYPES`, 25)

Intervalle et écart maximal en jours (vide : pas de cycle) ; durée en heures ; un type confidentiel réserve le scénario et l'évaluation à l'organisateur, à la sûreté, à la capitainerie et à l'autorité portuaire.

| Code | Famille | Domaine | Libellé FR / EN | Référence FR / EN | Intervalle | Écart max. | Durée | Confid. | Organisateurs | Invités | Ordre du jour | Critères |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `EX_PFSP_DRILL` | Exercice | Sûreté (ISPS) | Exercice de sûreté de l'installation portuaire / Port facility security drill | ISPS Code B/18.5 — au moins tous les trois mois / ISPS Code B/18.5 — at least every three months | 90 | 120 | 2 | oui | SUR, CAP, APO | SUR, CAP, TER | 0 | 6 |
| `EX_PFSP_FULL` | Exercice | Sûreté (ISPS) | Exercice de sûreté en vraie grandeur (installation et autorités) / Full-scale security exercise (facility and authorities) | ISPS Code B/18.6 — au moins une fois par année civile, 18 mois au plus entre deux / ISPS Code B/18.6 — at least once each calendar year, no more than 18 months between two | 365 | 548 | 6 | oui | SUR, CAP, APO | SUR, CAP, APO, TER, SVC, ADM | 0 | 6 |
| `EX_TABLETOP_SEC` | Exercice | Sûreté (ISPS) | Exercice sur table (sûreté) / Tabletop exercise (security) | ISPS Code B/18.6 — exercice sur table ou séminaire / ISPS Code B/18.6 — tabletop exercise or seminar | 180 | 270 | 3 | oui | SUR, CAP, APO | SUR, CAP, APO, TER | 0 | 6 |
| `EX_OPRC` | Exercice | Pollution | Exercice de lutte contre la pollution (déploiement de barrages, récupération) / Pollution response exercise (boom deployment, recovery) | OPRC 1990 art. 6 — programme d'exercices ; plan d'urgence du port / OPRC 1990 art. 6 — exercise programme; port emergency plan | 180 | 365 | 4 |  | CAP, APO, TER | CAP, APO, TER, SVC, PRE | 0 | 6 |
| `EX_FIRE` | Exercice | Incendie | Exercice incendie (quai, terminal, navire à quai) / Fire exercise (quay, terminal, ship alongside) | SOLAS II-2 (navire) · plan d'urgence du port / du terminal / SOLAS II-2 (ship) · emergency plan of the port / of the terminal | 90 | 180 | 3 |  | CAP, TER, APO | CAP, TER, SVC | 0 | 6 |
| `EX_EVAC` | Exercice | Sécurité | Exercice d'évacuation et de rassemblement / Evacuation and muster exercise | Plan d'urgence du port / du terminal / Emergency plan of the port / of the terminal | 180 | 365 | 2 |  | CAP, TER, APO | CAP, TER | 0 | 6 |
| `EX_MOB_SAR` | Exercice | Sécurité | Exercice homme à la mer / sauvetage / Man-overboard / rescue exercise | SOLAS III · Convention SAR / SOLAS III · SAR Convention | 180 | 365 | 3 |  | CAP, SVC, APO | CAP, SVC | 0 | 6 |
| `EX_MEDICAL` | Exercice | Sécurité | Exercice médical et d'évacuation sanitaire / Medical emergency and medevac exercise | Plan d'urgence du port · RSI 2005 / Port emergency plan · IHR 2005 | 365 | 548 | 3 |  | CAP, APO, ADM | CAP, ADM, TER | 0 | 6 |
| `EX_HAZMAT` | Exercice | Pollution | Exercice fuite de produit / matières dangereuses / Product release / hazardous materials exercise | Plan d'urgence du terminal · ISGOTT · IMDG / Terminal emergency plan · ISGOTT · IMDG | 180 | 365 | 3 |  | TER, CAP, APO | TER, CAP, SVC | 0 | 6 |
| `EX_STS_EMERG` | Exercice | Sécurité | Exercice d'urgence STS / accostage à couple (rupture d'amarres, déhalage d'urgence) / STS / double-banking emergency exercise (mooring failure, emergency unberthing) | OCIMF STS Guide · plan d'urgence du port / OCIMF STS Guide · port emergency plan | 365 | 548 | 4 |  | CAP, APO, SVC | CAP, SVC, TER, PRE | 0 | 6 |
| `EX_COMMS` | Exercice | Sécurité | Test des communications d'urgence (VHF, alerte, SSAS d'essai) / Emergency communications test (VHF, alarm, test SSAS) | Plan d'urgence · SOLAS XI-2/6 (SSAS) / Emergency plan · SOLAS XI-2/6 (SSAS) | 30 | 45 | 1 |  | CAP, SUR | CAP, SUR, SVC | 0 | 6 |
| `TR_SECURITY` | Formation | Sûreté (ISPS) | Formation sûreté du personnel de l'installation / Security training of facility personnel | ISPS Code A/18 · B/18.1–18.4 | 365 | 548 | 4 | oui | SUR, CAP | SUR, TER | 0 | 0 |
| `TR_FIREFIGHT` | Formation | Incendie | Formation lutte contre l'incendie / Fire-fighting training | Plan d'urgence · SOLAS II-2 / Emergency plan · SOLAS II-2 | 365 | — | 4 |  | CAP, TER, APO | CAP, TER, SVC | 0 | 0 |
| `TR_SPILL` | Formation | Pollution | Formation à la lutte antipollution / Pollution response training | OPRC 1990 art. 6 | 365 | — | 4 |  | CAP, APO, TER | CAP, TER, SVC, PRE | 0 | 0 |
| `TR_INDUCTION` | Formation | Sécurité | Accueil sécurité (nouveaux arrivants, prestataires) / Safety induction (new staff, contractors) | Règlement du port · ISM / Port regulations · ISM | — | — | 1 |  | CAP, TER, APO | TER, PRE | 0 | 0 |
| `AU_PFSP` | Audit | Sûreté (ISPS) | Audit interne du plan de sûreté de l'installation (PFSP) / Internal audit of the port facility security plan (PFSP) | ISPS Code A/16 · B/16. | 365 | 548 | 6 | oui | SUR, CAP | SUR, CAP | 0 | 0 |
| `AU_HSE` | Audit | Sécurité | Audit sécurité-environnement du port / Port safety and environment audit | ISM (principe) · plan de gestion du port / ISM (principle) · port management plan | 365 | 730 | 8 |  | CAP, APO, DIR | CAP, APO, TER | 0 | 0 |
| `IN_MOORING` | Inspection | Sécurité | Inspection des postes d'amarrage, défenses et équipements de quai / Inspection of berths, fenders and quay equipment | OCIMF MEG4 · programme de maintenance / OCIMF MEG4 · maintenance programme | 90 | 120 | 3 |  | CAP, APO, TER | CAP, TER | 0 | 0 |
| `IN_EMERGENCY_EQ` | Inspection | Sécurité | Inspection des équipements d'urgence (extincteurs, barrages, balises) / Inspection of emergency equipment (extinguishers, booms, beacons) | Plan d'urgence · OPRC / Emergency plan · OPRC | 30 | 45 | 2 |  | CAP, TER | CAP, TER | 0 | 0 |
| `MT_SECURITY_COMMITTEE` | Réunion | Sûreté (ISPS) | Comité de sûreté de l'installation portuaire / Port facility security committee | ISPS Code A/17 · B/16. | 90 | 180 | 2 | oui | SUR, CAP, APO | SUR, CAP, APO, TER, ADM | 6 | 0 |
| `MT_HSE_COMMITTEE` | Réunion | Sécurité | Comité sécurité, santé et environnement du port / Port safety, health and environment committee | Règlement du port · ISM (principe) / Port regulations · ISM (principle) | 90 | 180 | 2 |  | CAP, APO, DIR | CAP, APO, TER, SVC, ADM, AGE | 6 | 0 |
| `MT_PORT_COMMUNITY` | Réunion | Autre | Réunion de la communauté portuaire / Port community meeting | Convention FAL (facilitation) / FAL Convention (facilitation) | 90 | — | 2 |  | CAP, APO, DIR | CAP, APO, AGE, TER, SVC, ADM | 6 | 0 |
| `MT_PREOP` | Réunion | Sécurité | Réunion de pré-opération / SIMOPS de l'escale / Pre-operation / SIMOPS meeting of a call | ISGOTT · OCIMF MEG4 · liste de contrôle navire-terre / ISGOTT · OCIMF MEG4 · ship/shore safety checklist | — | — | 1 |  | CAP, TER, SVC, AGE | CAP, TER, SVC, AGE, INS | 5 | 0 |
| `MT_DEBRIEF` | Réunion | Sécurité | Retour d'expérience (après exercice ou incident) / Debrief / lessons learned (after an exercise or incident) | ISM 9 · Code d'enquête MSC.255(84) / ISM 9 · Casualty Investigation Code MSC.255(84) | — | — | 2 |  | CAP, APO, SUR, TER | CAP, APO, TER, SVC | 4 | 0 |
| `MT_CRISIS` | Réunion | Autre | Cellule de crise / Crisis cell | Plan d'urgence du port / Port emergency plan | — | — | 1 |  | CAP, APO, SUR | CAP, APO, SUR, TER, SVC | 5 | 0 |

## 4.11 Rapports, conformité et planification (1.9)

Ce que la version 1.9 tient dans le code plutôt qu'en base : les rapports du centre, les natures de certificat, les grandeurs météo, les délais des règles. Les sections du barème, les natures d'inspection, de mouvement, de liste et les états d'un compte d'escale sont des énumérations (chapitre 2).

### 4.11.1 Rapports du centre (`reporting.core.CATALOGUE`, 9)

Chaque rapport se déclare par un `Spec` (code, adresse, titre, objet, choix offerts, fonction de calcul, fréquence proposée à l'abonnement). Le code est aussi la clé de `ReportAccess` : les lecteurs par défaut sont ceux que `bootstrap_ports` installe, le port les change ensuite sans code.

| Code | Adresse | Titre FR / EN | Objet | Choix offerts | Envoi proposé | Lecteurs par défaut |
|---|---|---|---|---|---|---|
| `RPT_DAILY` | `/rapports/situation/` | Situation journalière du port / Daily situation of the port | Les navires à quai, en rade, attendus et partis ; les demandes en attente de décision, les tâches bloquantes en retard, les incidents ouverts. | poste, agence, cargaison | Chaque jour | AGE, TER, CAP, APO, SVC, ADM, SUR, INS, COM, PRE, DIR |
| `RPT_CALL` | `/rapports/escale/` | Dossier d'escale / Call file | Une escale de l'annonce au départ : temps, parties, tâches, jalons, demandes, documents, arrêts, quantités. | escale | — (à la demande) | AGE, TER, CAP, APO, SVC, ADM, SUR, INS, COM, PRE, DIR |
| `RPT_ACTIVITY` | `/rapports/activite/` | Activité du port / Port activity | Escales, tonnages, attente en rade, durées, interruptions, décisions et tâches sur une période. | période, poste, terminal, agence, cargaison | Chaque mois (le 1er) | CAP, APO, DIR, TER, AGE |
| `RPT_TERMINAL` | `/rapports/terminal/` | Rapport du terminal / Terminal report | Les escales aux postes : chiffres bord, terre et inspecteur, écart, durées de transfert, cadences, arrêts par cause. | période, poste, terminal, agence, cargaison | Chaque mois (le 1er) | TER, CAP, APO, DIR |
| `RPT_SAFETY` | `/rapports/securite/` | Sécurité du port / Port safety | Incidents par catégorie et gravité, actions de suivi, exercices et réunions, respect des cycles. | période | Chaque mois (le 1er) | CAP, APO, DIR, SUR, TER, AGE |
| `RPT_BENCH` | `/rapports/durees/` | Comparaison des durées d'escale / Comparison of call durations | Attente, temps à quai, transfert net et cadence, poste par poste et terminal par terminal. | période, poste, terminal, cargaison | Chaque mois (le 1er) | CAP, APO, DIR, TER, AGE |
| `RPT_BILLING` | `/rapports/facturation/` | Faits de facturation des escales / Billing facts of the calls | Par escale partie sur la période : navire, temps, cargaison, mouvements faits et moyens nautiques, services exécutés, droits de port calculés au barème. Le même contenu est servi aux logiciels de facturation par l'API. | période, poste, terminal, agence, cargaison | Chaque mois (le 1er) | CAP, APO, DIR, AGE, COM |
| `RPT_MOVES` | `/rapports/mouvements/` | Mouvements du jour / Movements of the day | Arrivées, accostages, déhalages et départs d'une journée, avec les pilotes, remorqueurs et équipes affectés. | jour | Chaque jour | AGE, TER, CAP, APO, SVC, ADM, SUR, INS, COM, PRE, DIR |
| `RPT_COMPLY` | `/rapports/conformite/` | Conformité des navires / Compliance of the vessels | Certificats à renouveler, inspections à bord et retenues, résultats des contrôles de listes. | période, agence | Chaque mois (le 1er) | CAP, APO, SUR, DIR, ADM |

### 4.11.2 Autres lectures réglées par port (`DEFAULT_REPORT_READERS`)

| Code | Ce qu'il ouvre FR / EN | Lecteurs par défaut |
|---|---|---|
| `PUMPING_LOG` | Journal de pompage (relevés bord et terre, écart) / Pumping log (ship and shore readings, deviation) | NAV, TER, CAP, INS, COM, DIR, AGE |
| `MEASUREMENTS` | Mesures et relevés de citernes validés / Measurements and validated tank readings | NAV, TER, CAP, INS, COM, DIR, AGE |
| `SAFETY_CHECKLIST` | Liste de contrôle navire/terre (lecture) / Ship/shore safety checklist (reading) | NAV, TER, CAP, APO, INS, AGE, SUR, DIR |
| `CALL_BOARD` | Tableau des escales du port (attendues, à quai, parties) / Port call board (expected, alongside, departed) | AGE, TER, CAP, APO, SVC, ADM, SUR, INS, COM, PRE, DIR |
| `PORT_PLAN` | Planification — plan des postes, mouvements du jour, météo / Planning — berth plan, movements of the day, weather | AGE, TER, CAP, APO, SVC, ADM, SUR, INS, COM, PRE, DIR |
| `WATCH_LOG` | Planification — main courante de la capitainerie / Planning — log of the harbour master's watch | CAP, APO, DIR |

### 4.11.3 Natures de certificat (`compliance.models.CERTIFICATE_KINDS`, 20)

| Code | Libellé FR / EN |
|---|---|
| `REGISTRY` | Acte de francisation / certificat d'immatriculation / Certificate of registry |
| `CLASS` | Certificat de classification / Certificate of class |
| `LOADLINE` | Certificat international de franc-bord / International load line certificate |
| `SAFCON` | Certificat de sécurité de construction / Safety construction certificate |
| `SAFEQ` | Certificat de sécurité du matériel d'armement / Safety equipment certificate |
| `SAFRADIO` | Certificat de sécurité radioélectrique / Safety radio certificate |
| `SMC` | Certificat de gestion de la sécurité (ISM) / Safety management certificate (ISM) |
| `DOC` | Document de conformité (ISM) / Document of compliance (ISM) |
| `ISSC` | Certificat international de sûreté du navire (ISPS) / International ship security certificate (ISPS) |
| `IOPP` | Certificat international de prévention de la pollution par les hydrocarbures (IOPP) / International oil pollution prevention certificate |
| `IAPP` | Certificat international de prévention de la pollution de l'atmosphère (IAPP) / International air pollution prevention certificate |
| `ISPP` | Certificat international de prévention de la pollution par les eaux usées (ISPP) / International sewage pollution prevention certificate |
| `BWM` | Certificat de gestion des eaux de ballast / Ballast water management certificate |
| `CLC` | Certificat de responsabilité civile (CLC, pollution par hydrocarbures) / Civil liability certificate (CLC, oil pollution) |
| `BUNKERS` | Certificat de la convention Hydrocarbures de soute / Bunkers convention certificate |
| `PANDI` | Certificat d'entrée P&I / P&I certificate of entry |
| `MLC` | Certificat de travail maritime / Maritime labour certificate |
| `COF` | Certificat d'aptitude (chimiques, gaz) / Certificate of fitness (chemicals, gas) |
| `TONNAGE` | Certificat international de jaugeage / International tonnage certificate |
| `OTHER` | Autre certificat / Other certificate |

Un certificat nommé par l'assistant à la lecture d'un document est rangé sous sa nature par les mots de `compliance.services.KIND_WORDS`, sous `OTHER` à défaut.

### 4.11.4 Limites d'un poste et grandeurs météo

Limites de gabarit comparées aux caractéristiques du navire à l'attribution d'un poste (`planning.services.LIMITS`) :

| Champ du navire | Champ du poste | Grandeur FR / EN |
|---|---|---|
| `Vessel.loa_m` | `Berth.max_loa_m` | longueur hors tout (m) / length overall (m) |
| `Vessel.beam_m` | `Berth.max_beam_m` | largeur (m) / beam (m) |
| `Vessel.draft_m` | `Berth.max_draft_m` | tirant d'eau (m) / draught (m) |
| `Vessel.dwt` | `Berth.max_dwt` | port en lourd (t) / deadweight (t) |
| `Vessel.displacement_t` | `Berth.max_displacement_t` | déplacement (t) / displacement (t) |
| `Vessel.air_draft_m` | `Berth.max_air_draft_m` | tirant d'air (m) / air draught (m) |

Grandeurs d'un relevé météo (`planning.services.WEATHER_KEYS`), comparées aux limites que le port a fixées au poste dans `Berth.weather_limits` (mêmes clés) : la visibilité est un plancher, les autres des plafonds ; les rafales se lisent contre leur propre limite, à défaut contre celle du vent.

| Clé | Grandeur FR / EN |
|---|---|
| `wind_kn` | vent (nd) / wind (kn) |
| `gust_kn` | rafales (nd) / gusts (kn) |
| `swell_m` | houle (m) / swell (m) |
| `current_kn` | courant (nd) / current (kn) |
| `visibility_nm` | visibilité (NM) / visibility (NM) |

### 4.11.5 Seuils et délais fixés dans le code

| Constante | Valeur | Ce qu'elle règle |
|---|---|---|
| `core.mfa.EMAIL_CODE_MINUTES` | 10 min | durée de validité d'un code envoyé par courriel |
| `core.mfa.EMAIL_RESEND_SECONDS` | 60 s | délai minimal entre deux envois d'un code au même compte |
| `core.throttle.LIMITS["mfa"]` | 5 en 15 min | codes faux tolérés par compte (application et courriel confondus) ; au-delà, tout code est refusé jusqu'à la fin de la fenêtre |
| `core.throttle.LIMITS["mfa-email-send"]` | 6 en 60 min | codes envoyés par courriel à un même compte |
| `core.throttle.LIMITS["login-account-ip"]` | 10 en 15 min | échecs de mot de passe d'un compte depuis une adresse |
| `planning.services.AIS_FRESH` | 2 h | âge maximal de la position AIS qui sert à calculer une heure d'arrivée |
| `planning.services.RESOURCE_GAP` | 90 min | écart en deçà duquel un même pilote, remorqueur ou équipe sur deux mouvements est signalé |
| `planning.services.EMERGENCY_HOURS` | 12 h | durée pendant laquelle un ordre d'urgence tient lieu d'autorisation de mouvement |
| `planning.services.REGULARISE_WITHIN_HOURS` | 24 h | délai au-delà duquel un ordre d'urgence sans compte rendu est rappelé à la capitainerie et à la direction ; âge maximal d'un ordre saisi après coup |
| `compliance.services.SOON_DAYS` | 30 jours | un certificat qui expire dans ce délai est dit « à renouveler » |

### 4.11.6 Étapes du planificateur (`registry.services.scheduler.tick`)

Jouées dans cet ordre à chaque passage de `run_scheduler` (60 s par défaut), chacune dans sa transaction : une étape qui échoue est journalisée et n'arrête pas les suivantes.

| Étape | Fonction | Ce qu'elle fait |
|---|---|---|
| `tacit` | `apply_tacit_countersignatures` | Qualified silence (EF-3.4, S4): after the port delay, missing countersignatures become TACIT. Never assimilated to an agreement; shown as such on every document produced |
| `alerts` | `evaluate_all` | — |
| `expired` | `expire_authorizations` | Approved requests whose authorization has expired become Expired; requester and agency are alerted |
| `validity` | `watch_validity` | Every call announced for a period: reminded to the agency and the harbour master 72 h and 24 h before the period runs out; made obsolete when it runs out before the vessel is alongside; signalled daily when it is overrun by a vessel already alongside or working |
| `digests` | `send_daily_digests` | One e-mail per user summarising the notifications not yet sent by e-mail |
| `webhooks` | `deliver_webhooks` | Publish N1 journal events to third-party systems (single window / PCS), signed with HMAC |
| `ais_purge` | `_purge_ais_positions` | AIS reports past the port's retention (telemetry, not registry acts): once an hour is enough |
| `safety` | `_safety_tick` | — |
| `security_level` | `_security_level_tick` | — |
| `reports` | `_reports_tick` | Reports sent on a schedule (v1.9): computed for their reader, kept, announced by a link |
| `anchorages` | `_anchorage_tick` | Vessels at anchor heard outside the circle they were given (v1.9) |
| `certificates` | `_certificate_tick` | Certificates expired or expiring before the departure of a call under way (v1.9): once an hour is enough |
| `emergencies` | `_emergency_tick` | Emergency movements left without their written account after a day (v1.9): recalled once |
