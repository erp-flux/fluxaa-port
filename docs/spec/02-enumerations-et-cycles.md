# 2. Énumérations, statuts et cycles de vie
> Chapitre **généré** par `python manage.py generate_spec` à partir du code livré — ne pas modifier à la main : modifier le code (modèles, catalogue, formulaires, vues, API) puis régénérer.

Valeurs stockées en base (code) et libellés affichés (FR / EN). Les graphes de transitions sont ceux que les services refusent de contourner (`_set_status`, `REQUEST_TRANSITIONS`).

## 2.1 Application `core`

### `Role (apps/core/roles.py)`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `AGE` | AGE | Agence maritime / Shipping agency |
| `NAV` | NAV | Navire / capitaine / Vessel / master |
| `TER` | TER | Terminal / dépôt / Terminal / depot |
| `CAP` | CAP | Capitainerie / Harbour master |
| `APO` | APO | Autorité portuaire / Port authority |
| `SVC` | SVC | Services nautiques / Marine services |
| `ADM` | ADM | Douanes, immigration, santé / Customs, immigration, health |
| `SUR` | SUR | Sûreté et base navale / Security & naval base |
| `INS` | INS | Inspecteur et laboratoire / Surveyor & laboratory |
| `COM` | COM | Armateur / affréteur / Owner / charterer |
| `PRE` | PRE | Prestataire / Service provider |
| `DIR` | DIR | Direction du port / Port management |

### `Language`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `fr` | FR | Français |
| `en` | EN | English |

### `SecondFactor`
Which second factors the accounts of a port may use at sign-in and before a decision (v1.9)

| Code | Nom | Libellé FR / EN |
|---|---|---|
| `TOTP_OR_EMAIL` | TOTP_OR_EMAIL | Application d'authentification, ou code envoyé par courriel / Authenticator application, or a code sent by e-mail |
| `TOTP_ONLY` | TOTP_ONLY | Application d'authentification seulement / Authenticator application only |

### `Berth.Kind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `JETTY` | JETTY | Quai / appontement / Quay / jetty |
| `ANCHORAGE` | ANCHORAGE | Rade (mouillage) / Anchorage (roads) |
| `SPM` | SPM | Bouée au large (SPM / CBM) / Offshore buoy (SPM / CBM) |
| `STS_AREA` | STS_AREA | Zone STS au large / Offshore STS area |

## 2.2 Application `registry`

### `Confidentiality`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `N1` | N1 | N1 — Escale (toutes les parties) / N1 — Call (all parties) |
| `N2` | N2 | N2 — Restreint / N2 — Restricted |
| `N3` | N3 | N3 — Bilatéral / N3 — Bilateral |
| `N4` | N4 | N4 — Sûreté / N4 — Security |

### `Nature`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `F` | F | Fournir un document / Provide a document |
| `R` | R | Saisir des données / Enter data |
| `D` | D | Décider / Decide |
| `C` | C | Confirmer l'exécution / Confirm execution |
| `S` | S | Signer / contresigner / Sign / countersign |

### `Criticality`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `B` | BLOCKING | Bloquante / Blocking |
| `N` | NORMAL | Normale / Normal |

### `Anchor`
Deadline anchors. Every deadline is relative: no absolute date can be stored (EF-5.3)

| Code | Nom | Libellé FR / EN |
|---|---|---|
| `` | NONE | Sur événement (sans échéance) / Event-driven (no deadline) |
| `NOM` | NOM | Nomination |
| `ETA` | ETA | ETA |
| `ETB` | ETB | ETB |
| `ATB` | ATB | ATB |
| `T0` | T0 | T0 |
| `T1` | T1 | T1 |
| `ATD` | ATD | ATD |
| `NOR` | NOR | NOR |

### `TemplateKind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `BASE` | BASE | Socle commun (M0) / Common base (M0) |
| `OPERATION` | OPERATION | Modèle d'opération (M1–M8) / Operation model (M1–M8) |
| `MODULE` | MODULE | Module complémentaire (M9, MA1–MA3) / Additional module (M9, MA1–MA3) |

### `CallStatus`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `DRAFT` | DRAFT | Brouillon / Draft |
| `DECLARED` | DECLARED | Déclarée / Declared |
| `ACCEPTED` | ACCEPTED | Acceptée / Accepted |
| `PLANNED` | PLANNED | Planifiée / Planned |
| `APPROACHING` | APPROACHING | En approche / en rade / Approaching / at anchorage |
| `AT_BERTH` | AT_BERTH | À quai / Alongside |
| `IN_OPERATION` | IN_OPERATION | En opération / In operation |
| `OPS_COMPLETE` | OPS_COMPLETE | Opérations terminées / Operations completed |
| `SHIFTING` | SHIFTING | Déhalage dans le port / Shifting within the port |
| `DEPARTED` | DEPARTED | Navire parti / Departed |
| `CLOSED` | CLOSED | Clôturée / Closed |
| `ARCHIVED` | ARCHIVED | Archivée / Archived |
| `REJECTED` | REJECTED | Refusée / Rejected |
| `CANCELLED` | CANCELLED | Annulée / Cancelled |
| `EXPIRED` | EXPIRED | Obsolète (validité échue) / Obsolete (validity expired) |

### `Transition`
Transitions that the platform refuses while blocking tasks are not done (EF-11)

| Code | Nom | Libellé FR / EN |
|---|---|---|
| `DECLARE` | DECLARE | Déclarer l'escale / Declare the call |
| `GREEN_LIGHT` | GREEN_LIGHT | Donner le feu vert / Grant the green light |
| `BERTH_ASSIGN` | BERTH_ASSIGN | Attribuer un poste / Assign a berth |
| `MOVEMENT_AUTH` | MOVEMENT_AUTH | Délivrer l'autorisation de mouvement / Issue the movement authorization |
| `PILOT_BOARDING` | PILOT_BOARDING | Enregistrer le pilote à bord (arrivée) / Record pilot on board (arrival) |
| `BERTHING` | BERTHING | Enregistrer l'accostage (amarres à terre, amarrage terminé, navires à couple) / Record the berthing (lines ashore, all fast, vessels alongside) |
| `START_TRANSFER` | START_TRANSFER | Démarrer le transfert / Start the transfer |
| `DOUBLE_BANKING` | DOUBLE_BANKING | Autoriser l'accostage à couple / Authorize double banking |
| `HOT_WORK` | HOT_WORK | Autoriser les travaux par point chaud / Authorize hot work |
| `BL_ISSUE` | BL_ISSUE | Émettre le connaissement / Issue the bill of lading |
| `DEPARTURE_CLEARANCE` | DEPARTURE_CLEARANCE | Délivrer l'autorisation de départ / Issue the departure clearance |
| `PILOT_BOARDING_DEP` | PILOT_BOARDING_DEP | Enregistrer le pilote à bord (départ) / Record pilot on board (departure) |
| `DEPARTURE` | DEPARTURE | Enregistrer l'appareillage (dernière amarre, navire appareillé) / Record the departure (last line, vessel departed) |
| `CLOSE` | CLOSE | Clôturer l'escale / Close the call |

### `TaskStatus`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `PENDING` | PENDING | À faire / To do |
| `DONE` | DONE | Faite / Done |
| `NA` | NOT_APPLICABLE | Sans objet / Not applicable |

### `AlertLevel`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `NONE` | NONE | Dans les délais / On time |
| `REMINDER` | REMINDER | Rappel / Reminder |
| `LATE` | LATE | En retard / Late |
| `ESCALATED` | ESCALATED | Escaladée / Escalated |

### `CountersignState`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `PENDING` | PENDING | En attente de contresignature / Awaiting countersignature |
| `COUNTERSIGNED` | COUNTERSIGNED | Contresigné / Countersigned |
| `CONTESTED` | CONTESTED | Contesté / Contested |
| `TACIT` | TACIT | Contresignature tacite / Tacit countersignature |

### `EntrySource`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `ONLINE` | ONLINE | Saisie en ligne / Online entry |
| `OFFLINE` | OFFLINE | Saisie hors ligne (synchronisée) / Offline entry (synchronised) |
| `PAPER` | PAPER | Procédure papier (ressaisie) / Paper fallback (re-entered) |
| `AIS` | AIS | AIS |
| `SYSTEM` | SYSTEM | Système / System |

### `RequestStatus`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `CREATED` | CREATED | Créée / Created |
| `SUBMITTED` | SUBMITTED | Soumise / Submitted |
| `UNDER_REVIEW` | UNDER_REVIEW | En instruction / Under review |
| `APPROVED` | APPROVED | Approuvée / Approved |
| `APPROVED_COND` | APPROVED_WITH_CONDITIONS | Approuvée sous conditions / Approved with conditions |
| `REFUSED` | REFUSED | Refusée / Refused |
| `INFO_REQUIRED` | INFO_REQUIRED | Complément d'information demandé / Further information required |
| `SCHEDULED` | SCHEDULED | Programmée / Scheduled |
| `EXECUTED` | EXECUTED | Exécutée / Executed |
| `CLOSED` | CLOSED | Clôturée / Closed |
| `CANCELLED` | CANCELLED | Annulée / Cancelled |
| `EXPIRED` | EXPIRED | Expirée / Expired |

### `DocumentStatus`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `DRAFT` | DRAFT | Brouillon / Draft |
| `ISSUED` | ISSUED | Émis / Issued |
| `SIGNED` | SIGNED | Signé / Signed |
| `CANCELLED` | CANCELLED | Annulée / Cancelled |
| `REPLACED` | REPLACED | Remplacé / Replaced |

### `DisputeStatus`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `OPEN` | OPEN | Ouverte / Open |
| `ANSWERED` | ANSWERED | Répondue / Answered |
| `CLOSED_AGREED` | CLOSED_AGREED | Close — accord / Closed — agreement |
| `CLOSED_NOT_AGREED` | CLOSED_NOT_AGREED | Close — sans accord / Closed — no agreement |

### `MeasurementParty`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `SHIP` | SHIP | Bord / Ship |
| `SHORE` | SHORE | Terre / Shore |
| `SURVEYOR` | SURVEYOR | Inspecteur / Surveyor |

### `AlertKind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `REMINDER` | REMINDER | Rappel / Reminder |
| `LATE` | LATE | Tâche en retard / Late task |
| `ESCALATION` | ESCALATION | Escalade / Escalation |
| `HOLD_POINT` | HOLD_POINT | Refus de point d'arrêt / Hold point refusal |
| `QUANTITY` | QUANTITY | Écart bord/terre / Ship/shore discrepancy |
| `AIS` | AIS | Écart AIS / AIS divergence |
| `TACIT` | COUNTERSIGN_TACIT | Contresignature tacite / Tacit countersignature |
| `CONFLICT` | CONFLICT | Conflit de synchronisation / Synchronisation conflict |
| `EXPIRY` | EXPIRY | Autorisation expirée / Authorization expired |
| `ASSISTANT` | ASSISTANT | Signalée depuis la revue assistée / Raised from the assistant review |
| `BERTH` | BERTH | Poste : limites ou chevauchement / Berth: limits or overlap |
| `ANCHOR` | ANCHOR | Mouillage : position / Anchorage: position |
| `WEATHER` | WEATHER | Météo au-delà des limites du poste / Weather beyond the berth limits |
| `ARRIVAL` | ARRIVAL | Heure d'arrivée demandée / Requested time of arrival |
| `CERT` | CERTIFICATE | Certificat expirant avant le départ / Certificate expiring before the departure |
| `SCREEN` | SCREENING | Navire trouvé sur une liste de contrôle / Vessel found on a screening list |
| `DETENTION` | DETENTION | Retenue / Detention |
| `EMERGENCY` | EMERGENCY | Mouvement d'urgence ordonné par la capitainerie / Emergency movement ordered by the harbour master |

### `CargoKind`
What the vessel carries (FLX-CDC-002 v1.5, EXG-R-08): the platform is open to every cargo — the kind chooses the operation templates, the quantity units, the measurement methods and the safety checklist

| Code | Nom | Libellé FR / EN |
|---|---|---|
| `LIQUID` | LIQUID | Vrac liquide (pétrole, chimie, huiles végétales, gaz) / Liquid bulk (petroleum, chemicals, vegetable oils, gas) |
| `DRY` | DRY | Vrac sec (minerais, céréales, clinker, engrais, charbon…) / Dry bulk (minerals, grain, clinker, fertiliser, coal…) |
| `CONTAINER` | CONTAINER | Conteneurs / Containers |
| `GENERAL` | GENERAL | Marchandises diverses, colis, projets, ferrailles / General cargo, breakbulk, project cargo, scrap |
| `RORO` | RORO | Roulier : véhicules et engins / Ro-ro: vehicles and rolling equipment |
| `OTHER` | OTHER | Autre (passagers, navire d'État, pêche, recherche, sans cargaison) / Other (passengers, naval, fishing, research, no cargo) |

### `VesselKind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `TANKER_CRUDE` | TANKER_CRUDE | Pétrolier brut / Crude oil tanker |
| `TANKER_PRODUCT` | TANKER_PRODUCT | Pétrolier de produits / Product tanker |
| `TANKER_CHEM` | TANKER_CHEM | Chimiquier / Chemical tanker |
| `GAS` | GAS | Gazier (GPL / GNL) / Gas carrier (LPG / LNG) |
| `BULK` | BULK | Vraquier / Bulk carrier |
| `CONTAINER` | CONTAINER | Porte-conteneurs / Container ship |
| `GENERAL` | GENERAL | Cargo divers / polyvalent / General cargo / multipurpose |
| `RORO` | RORO | Roulier / transporteur de véhicules / Ro-ro / vehicle carrier |
| `REEFER` | REEFER | Navire frigorifique / Reefer |
| `PASSENGER` | PASSENGER | Passagers / croisière / Passenger / cruise |
| `OSV` | OSV | Ravitailleur / service offshore / Offshore supply / service |
| `TUG` | TUG | Remorqueur / barge / navire de servitude / Tug / barge / workboat |
| `NAVAL` | NAVAL | Navire de guerre / d'État / Naval / government vessel |
| `FISHING` | FISHING | Navire de pêche / Fishing vessel |
| `OTHER` | OTHER | Autre / Other |

### `StsRole`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `DONOR` | DONOR | Livre la cargaison (navire livreur) / Delivers the cargo (discharging vessel) |
| `RECEIVER` | RECEIVER | Reçoit la cargaison (navire receveur) / Receives the cargo (receiving vessel) |

### `DraughtCondition`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `ARRIVAL` | ARRIVAL | À l'arrivée / On arrival |
| `OPERATION` | OPERATION | Pendant l'opération (le plus fort) / During the operation (deepest) |
| `DEPARTURE` | DEPARTURE | Au départ / On departure |

### `DraughtSource`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `DECLARED` | DECLARED | Déclaré (agence, capitaine) / Declared (agency, master) |
| `SURVEY` | SURVEY | Draft survey (inspecteur) / Draft survey (surveyor) |
| `PILOT` | PILOT | Relevé par le pilote / Read by the pilot |
| `MEASURED` | MEASURED | Mesuré (port, terminal) / Measured (port, terminal) |

### `TemplateVersion.Status`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `DRAFT` | DRAFT | Brouillon / Draft |
| `PUBLISHED` | PUBLISHED | Publiée / Published |
| `RETIRED` | RETIRED | Retirée / Retired |

### `ReportAccess.Report`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `PUMPING_LOG` | PUMPING_LOG | Journal de pompage (relevés bord et terre, écart) / Pumping log (ship and shore readings, deviation) |
| `MEASUREMENTS` | MEASUREMENTS | Mesures et relevés de citernes validés / Measurements and validated tank readings |
| `SAFETY_CHECKLIST` | SAFETY_CHECKLIST | Liste de contrôle navire/terre (lecture) / Ship/shore safety checklist (reading) |
| `CALL_BOARD` | CALL_BOARD | Tableau des escales du port (attendues, à quai, parties) / Port call board (expected, alongside, departed) |
| `RPT_DAILY` | RPT_DAILY | Rapport — situation journalière du port / Report — daily situation of the port |
| `RPT_CALL` | RPT_CALL | Rapport — dossier d'escale / Report — call file |
| `RPT_ACTIVITY` | RPT_ACTIVITY | Rapport — activité du port / Report — port activity |
| `RPT_TERMINAL` | RPT_TERMINAL | Rapport — rapport du terminal / Report — terminal report |
| `RPT_SAFETY` | RPT_SAFETY | Rapport — sécurité du port / Report — port safety |
| `RPT_BENCH` | RPT_BENCH | Rapport — comparaison des durées d'escale / Report — comparison of call durations |
| `RPT_MOVES` | RPT_MOVES | Rapport — mouvements du jour / Report — movements of the day |
| `RPT_COMPLY` | RPT_COMPLY | Rapport — conformité des navires / Report — compliance of the vessels |
| `RPT_BILLING` | RPT_BILLING | Rapport — faits de facturation des escales / Report — billing facts of the calls |
| `PORT_PLAN` | PORT_PLAN | Planification — plan des postes, mouvements du jour, météo / Planning — berth plan, movements of the day, weather |
| `WATCH_LOG` | WATCH_LOG | Planification — main courante de la capitainerie / Planning — log of the harbour master's watch |

### `CallStage.Status`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `PLANNED` | PLANNED | Planifiée / Planned |
| `CURRENT` | CURRENT | En cours / Current |
| `DONE` | DONE | Faite / Done |
| `CANCELLED` | CANCELLED | Annulée / Cancelled |

### `CallParty.Access`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `FULL` | FULL | Accès complet (tous les onglets, agit dans son rôle) / Full access (every tab, acts within its role) |
| `PARTIAL` | PARTIAL | Accès partiel (les onglets listés, y agit) / Partial access (the tabs listed, acts within them) |
| `READ` | READ | Lecture seule (tous les onglets, aucun acte) / Reading only (every tab, no act) |

### `MasterAccessLink.Channel`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `EMAIL` | EMAIL | E-mail |
| `QR` | QR | QR code remis / QR code handed over |
| `PRINT` | PRINT | Imprimé / Printed |
| `SMS` | SMS | SMS |
| `OTHER` | OTHER | Autre / Other |

### `TaskSignature.Kind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `SIGNED` | SIGNED | Signé / Signed |
| `COUNTERSIGNED` | COUNTERSIGNED | Contresigné / Countersigned |
| `CONTESTED` | CONTESTED | Contesté / Contested |
| `TACIT` | TACIT | Contresignature tacite / Tacit countersignature |

### `AuthorizationEvent.Kind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `CANCELLED` | CANCELLED | Annulée / Cancelled |
| `VERIFIED` | VERIFIED | Vérifiée (code public) / Verified (public code) |

### `Measurement.Kind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `INITIAL` | INITIAL | Jaugeage initial / Initial gauging |
| `FINAL` | FINAL | Jaugeage final / Final gauging |
| `OBQ` | OBQ | Quantité à bord avant opération (OBQ) / On-board quantity (OBQ) |
| `ROB` | ROB | Reste à bord (ROB) / Remaining on board (ROB) |
| `BL` | BL | Chiffre du connaissement / Bill of lading figure |
| `DRAFT_I` | DRAFT_INITIAL | Draft survey — initial |
| `DRAFT_F` | DRAFT_FINAL | Draft survey — final |
| `SCALE` | SCALE | Pesée à terre / bascule / bande / Shore scale / weighbridge / belt scale |
| `TALLY` | TALLY | Pointage / comptage (unités, boîtes, EVP) / Tally / count (units, boxes, TEU) |
| `OTHER` | OTHER | Autre / Other |

### `TankReadingReview.State`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `PENDING` | PENDING | En attente de l'inspecteur / Awaiting the surveyor |
| `VALIDATED` | VALIDATED | Validé par l'inspecteur / Validated by the surveyor |
| `REJECTED` | REJECTED | Rejeté par l'inspecteur / Rejected by the surveyor |

### `PumpingLogSheet.Side`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `SHIP` | SHIP | Bord (livré / reçu à bord) / Ship (delivered / received on board) |
| `SHORE` | SHORE | Terre (reçu / livré par le terminal) / Shore (received / delivered by the terminal) |

### `SafetyChecklist.Status`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `OPEN` | OPEN | En cours de renseignement / Being completed |
| `SIGNED` | SIGNED | Signée par les deux parties / Signed by both sides |
| `CANCELLED` | CANCELLED | Annulée / Cancelled |

### `SafetyCheckAnswer.State`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `YES` | YES | Oui — vérifié / Yes — checked |
| `NO` | NO | Non / No |
| `NA` | NA | Sans objet / Not applicable |

### `DisputeEntry.Kind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `STATEMENT` | STATEMENT | Exposé / Statement |
| `RESPONSE` | RESPONSE | Réponse / Response |
| `CLOSURE` | CLOSURE | Clôture / Closure |

### `FormEntry.Status`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `DRAFT` | DRAFT | Brouillon / Draft |
| `SUBMITTED` | SUBMITTED | Soumise / Submitted |
| `DISCARDED` | DISCARDED | Abandonnée / Discarded |

## 2.4 Application `ai`

### `AssistantRun.Feature`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `EXTRACT` | EXTRACT | Extraction depuis un document / Extraction from a document |
| `REVIEW` | REVIEW | Revue de cohérence de l'escale / Consistency review of the call |
| `SUMMARY` | SUMMARY | Résumé d'un échange / Summary of an exchange |
| `REMARKS` | REMARKS | Projet de remarques pour le rapport des faits / Draft remarks for the statement of facts |
| `BRIEF` | BRIEF | Point du port / Brief of the port |
| `QUESTION` | QUESTION | Question sur le registre du port / Question on the registry of the port |
| `MYCALLS` | MYCALLS | Point sur ses escales / Brief of one's calls |
| `TRANSL` | TRANSL | Traduction d'un texte / Translation of a text |
| `DRAFT` | DRAFT | Premier jet (retour d'expérience, compte rendu) / Draft (incident review, minutes) |
| `COMMENT` | COMMENT | Commentaire d'un rapport / Commentary of a report |
| `INVOICE` | INVOICE | Lecture d'une facture / Reading of an invoice |
| `CLAUSE` | CLAUSE | Lecture de clauses de charte-partie / Reading of charter-party clauses |

### `AssistantRun.Status`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `OK` | OK | Terminée / Completed |
| `ERROR` | ERROR | Échouée / Failed |

### `ExtractionReview.Status`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `PROPOSED` | PROPOSED | En attente de validation / Awaiting validation |
| `APPLIED` | APPLIED | Validée / Validated |
| `DISMISSED` | DISMISSED | Écartée / Dismissed |

## 2.5 Application `secure`

### `SecureItem.Kind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `ARMED_GUARDS` | ARMED_GUARDS | Gardes armés / Armed guards |
| `ESCORT` | ESCORT | Escorte navale / Naval escort |
| `SECURITY_PLAN` | SECURITY_PLAN | Plan / déclaration de sûreté / Security plan / declaration |
| `INCIDENT` | INCIDENT | Incident de sûreté / Security incident |
| `DOS` | DOS | Déclaration de sûreté (ISPS) / Declaration of security (ISPS) |
| `OTHER` | OTHER | Autre question de sûreté / Other security matter |

### `SecureItem.Status`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `SUBMITTED` | SUBMITTED | Soumise / Submitted |
| `UNDER_REVIEW` | UNDER_REVIEW | En instruction / Under review |
| `APPROVED` | APPROVED | Approuvée / Approved |
| `APPROVED_COND` | APPROVED_COND | Approuvée sous conditions / Approved with conditions |
| `REFUSED` | REFUSED | Refusée / Refused |
| `EXECUTED` | EXECUTED | Exécutée / Executed |
| `CLOSED` | CLOSED | Clôturée / Closed |

## 2.6 Application `safety`

### `Incident.Status`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `REPORTED` | REPORTED | Déclaré / Reported |
| `ACKNOWLEDGED` | ACKNOWLEDGED | Pris en charge par la capitainerie / Taken over by the harbour master |
| `INVESTIGATING` | INVESTIGATING | En enquête / Under investigation |
| `ACTIONS` | ACTIONS | Actions correctives en cours / Corrective actions in progress |
| `CLOSED` | CLOSED | Clôturée / Closed |

### `IncidentEntry.Kind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `REPORT` | REPORT | Déclaration / Report |
| `UPDATE` | UPDATE | Complément / Complement |
| `STATUS` | STATUS | Changement d'état / Change of state |
| `NOTE` | NOTE | Note |
| `SEVERITY` | SEVERITY | Reclassement / Reclassification |
| `SHARED` | SHARED | Partagé / Shared |
| `CLOSURE` | CLOSURE | Clôture / Closure |

### `FollowUpAction.Status`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `OPEN` | OPEN | Ouverte / Open |
| `DONE` | DONE | Faite / Done |
| `CANCELLED` | CANCELLED | Annulée / Cancelled |

### `PortActivity.Status`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `DRAFT` | DRAFT | En préparation / In preparation |
| `CONVENED` | CONVENED | Convoquée / Convened |
| `HELD` | HELD | Tenue / Held |
| `CLOSED` | CLOSED | Clôturée / Closed |
| `POSTPONED` | POSTPONED | Reportée / Postponed |
| `CANCELLED` | CANCELLED | Annulée / Cancelled |

## 2.7 Application `reporting`

### `ReportSubscription.Frequency`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `DAILY` | DAILY | Chaque jour / Every day |
| `WEEKLY` | WEEKLY | Chaque semaine (le lundi) / Every week (Monday) |
| `MONTHLY` | MONTHLY | Chaque mois (le 1er) / Every month (the 1st) |

## 2.8 Application `finance`

### `Section`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `PORT_DUES` | PORT_DUES | Droits de port / Port dues |
| `PILOTAGE` | PILOTAGE | Pilotage |
| `TOWAGE` | TOWAGE | Remorquage / Towage |
| `MOORING` | MOORING | Lamanage / Mooring and unmooring |
| `CARGO` | CARGO | Marchandise et terminal / Cargo and terminal |
| `AGENCY` | AGENCY | Honoraires d'agence / Agency fee |
| `CREW` | CREW | Équipage et intendance / Crew and husbandry |
| `SUPPLIES` | SUPPLIES | Fournitures et services / Supplies and services |
| `OTHER` | OTHER | Autre / Other |

### `TariffItem.Basis`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `CALL` | CALL | Par escale (forfait) / Per call (flat) |
| `GT` | GT | Par unité de jauge brute (GT) / Per gross ton (GT) |
| `GT_DAY` | GT_DAY | Par unité de jauge brute et par jour au port / Per gross ton and per day in the port |
| `LOA_H` | LOA_HOUR | Par mètre de longueur hors tout et par heure à quai / Per metre of length overall and per hour alongside |
| `TONNE` | TONNE | Par tonne de marchandise / Per tonne of cargo |
| `HOUR` | HOUR | Par heure à quai / Per hour alongside |
| `MOVE` | MOVE | Par mouvement (nombre ci-dessous) / Per movement (number below) |
| `UNIT` | UNIT | Par unité (nombre ci-dessous) / Per unit (number below) |
| `VAL_DAY` | VALIDITY_DAY | Par jour de validité de l'annonce / Per day of validity of the announcement |
| `GT_VAL` | GT_VALIDITY_DAY | Par unité de jauge brute et par jour de validité de l'annonce / Per gross ton and per day of validity of the announcement |
| `OVR_DAY` | OVERRUN_DAY | Par jour au-delà de la validité de l'annonce / Per day beyond the validity of the announcement |

### `PortAccount.Status`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `DRAFT` | DRAFT | En préparation / In preparation |
| `PDA_SENT` | PDA_SENT | Prévisionnel envoyé / Estimate sent |
| `FDA_SENT` | FDA_SENT | Compte définitif envoyé / Final account sent |
| `QUERIED` | QUERIED | Contesté par le mandant / Queried by the principal |
| `APPROVED` | APPROVED | Approuvé par le mandant / Approved by the principal |

### `AccountEvent.Kind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `OPENED` | OPENED | Compte ouvert / Account opened |
| `PDA_SENT` | PDA_SENT | Prévisionnel envoyé au mandant / Estimate sent to the principal |
| `ADVANCE` | ADVANCE | Provision enregistrée / Advance recorded |
| `FDA_SENT` | FDA_SENT | Compte définitif envoyé au mandant / Final account sent to the principal |
| `QUERIED` | QUERIED | Contesté par le mandant / Queried by the principal |
| `APPROVED` | APPROVED | Approuvé par le mandant / Approved by the principal |

## 2.9 Application `planning`

### `BerthClosure.Kind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `MAINTENANCE` | MAINTENANCE | Maintenance |
| `WORKS` | WORKS | Travaux / Works |
| `DREDGING` | DREDGING | Dragage / Dredging |
| `WEATHER` | WEATHER | Météo / Weather |
| `OTHER` | OTHER | Autre / Other |

### `MarineResource.Kind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `PILOT` | PILOT | Pilote / Pilot |
| `TUG` | TUG | Remorqueur / Tug |
| `MOORING` | MOORING | Équipe de lamanage / Mooring gang |
| `LAUNCH` | LAUNCH | Pilotine / vedette / Pilot boat / launch |

### `Movement.Kind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `ARRIVAL` | ARRIVAL | Arrivée (en rade) / Arrival (to the roads) |
| `BERTHING` | BERTHING | Accostage / Berthing |
| `SHIFTING` | SHIFTING | Déhalage / Shifting |
| `UNBERTHING` | UNBERTHING | Appareillage du quai / Unberthing |
| `DEPARTURE` | DEPARTURE | Départ / Departure |

### `Movement.Status`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `PLANNED` | PLANNED | Planifiée / Planned |
| `CONFIRMED` | CONFIRMED | Confirmé par les services nautiques / Confirmed by the marine services |
| `DONE` | DONE | Faite / Done |
| `CANCELLED` | CANCELLED | Annulée / Cancelled |

### `WatchLogEntry.Category`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `EVENT` | EVENT | Événement / Event |
| `INSTRUCTION` | INSTRUCTION | Consigne / Instruction |
| `INFO` | INFORMATION | Information |
| `HANDOVER` | HANDOVER | Relève de quart / Handover of the watch |

## 2.10 Application `compliance`

### `WatchList.Kind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `SANCTIONS` | SANCTIONS | Liste de sanctions / Sanctions list |
| `EXCLUSION` | EXCLUSION | Navires non reçus (port ou terminal) / Vessels not received (port or terminal) |

### `ScreeningReview.Outcome`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `CLEARED` | CLEARED | Écarté (ce n'est pas ce navire) / Set aside (not this vessel) |
| `CONFIRMED` | CONFIRMED | Confirmé (ce navire figure sur la liste) / Confirmed (this vessel is on the list) |

### `Inspection.Kind`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `PSC` | PSC | Contrôle par l'État du port / Port state control |
| `FLAG` | FLAG | État du pavillon / Flag state |
| `CLASS` | CLASS | Société de classification / Classification society |
| `TERMINAL` | TERMINAL | Inspection de sécurité du terminal / Terminal safety inspection |
| `CUSTOMS` | CUSTOMS | Douane / Customs |
| `HEALTH` | HEALTH | Santé / Health |
| `OTHER` | OTHER | Autre / Other |

### `Inspection.Outcome`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `PENDING` | PENDING | En cours / In progress |
| `CLEAR` | CLEAR | Aucune déficience / No deficiency |
| `DEFICIENCY` | DEFICIENCIES | Déficiences à lever / Deficiencies to rectify |
| `DETENTION` | DETENTION | Retenue / Detention |

## 2.11 Application `terminal`

### `TerminalCheck.Side`
| Code | Nom | Libellé FR / EN |
|---|---|---|
| `SHIP` | SHIP | Le navire / The ship |
| `SHORE` | SHORE | Le terminal / The terminal |
| `BOTH` | BOTH | Les deux, conjointement / Both, jointly |

## 2.12 Cycle de vie d'une escale (`CALL_TRANSITIONS`)

| Depuis | Vers (autorisé) |
|---|---|
| `DRAFT` | `CANCELLED`, `DECLARED`, `EXPIRED` |
| `DECLARED` | `ACCEPTED`, `CANCELLED`, `EXPIRED`, `REJECTED` |
| `ACCEPTED` | `CANCELLED`, `EXPIRED`, `PLANNED` |
| `PLANNED` | `APPROACHING`, `CANCELLED`, `EXPIRED` |
| `APPROACHING` | `AT_BERTH`, `DEPARTED`, `EXPIRED`, `IN_OPERATION` |
| `AT_BERTH` | `DEPARTED`, `IN_OPERATION`, `SHIFTING` |
| `IN_OPERATION` | `OPS_COMPLETE`, `SHIFTING` |
| `OPS_COMPLETE` | `DEPARTED`, `SHIFTING` |
| `SHIFTING` | `AT_BERTH`, `DEPARTED`, `IN_OPERATION` |
| `DEPARTED` | `CLOSED` |
| `CLOSED` | `ARCHIVED` |
| `ARCHIVED` | — (terminal) |
| `REJECTED` | — (terminal) |
| `CANCELLED` | — (terminal) |
| `EXPIRED` | — (terminal) |

Chaîne opérationnelle le long de laquelle un jalon fait avancer l'escale (`OPERATIONAL_CHAIN`) : `PLANNED` → `APPROACHING` → `AT_BERTH` → `IN_OPERATION` → `OPS_COMPLETE` → `DEPARTED`.

Statuts « actifs » (`ACTIVE_STATUSES`, escales en cours) : `DECLARED`, `ACCEPTED`, `PLANNED`, `APPROACHING`, `AT_BERTH`, `IN_OPERATION`, `OPS_COMPLETE`, `SHIFTING`.

## 2.13 Cycle de vie d'une demande (`REQUEST_TRANSITIONS`)

| Depuis | Vers (autorisé) |
|---|---|
| `CREATED` | `CANCELLED`, `SUBMITTED` |
| `SUBMITTED` | `APPROVED`, `APPROVED_COND`, `CANCELLED`, `EXECUTED`, `INFO_REQUIRED`, `REFUSED`, `SCHEDULED`, `UNDER_REVIEW` |
| `UNDER_REVIEW` | `APPROVED`, `APPROVED_COND`, `CANCELLED`, `INFO_REQUIRED`, `REFUSED` |
| `INFO_REQUIRED` | `CANCELLED`, `SUBMITTED` |
| `APPROVED` | `CLOSED`, `EXECUTED`, `EXPIRED`, `SCHEDULED` |
| `APPROVED_COND` | `CLOSED`, `EXECUTED`, `EXPIRED`, `SCHEDULED` |
| `SCHEDULED` | `CANCELLED`, `EXECUTED`, `EXPIRED` |
| `EXECUTED` | `CLOSED` |
| `REFUSED` | `CLOSED` |
| `CLOSED` | — (terminal) |
| `CANCELLED` | — (terminal) |
| `EXPIRED` | `CLOSED` |
