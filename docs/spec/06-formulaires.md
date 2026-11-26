# 6. Formulaires standards — structure et champs
> Chapitre **généré** par `python manage.py generate_spec` à partir du code livré — ne pas modifier à la main : modifier le code (modèles, catalogue, formulaires, vues, API) puis régénérer.

Les 101 formulaires sont générés par le paquet `services/forms/` (un module par partie émettrice : `standard`, `authority`, `agency`, `ship`, `terminal`, `surveyor`, `services`, `provider`, `owner`) dans **une structure unique** (`templates/registry/reports/form.html`) : bandeau d'en-tête, corps en sections, bloc de signatures, pied scellé. Chaque partie émet depuis la plateforme les documents que l'escale lui demande (tâches « fournir un document » et décisions sur les demandes), et la plateforme les archive. Pour chaque champ : libellé FR / EN et **source** de préremplissage (champ du modèle, jalon ou calcul) ; un champ sans source est complété à la main sur le papier. Les listes de contrôle ont une case par colonne (partie) et une colonne « remarques » ; la section `qr` dessine le code de vérification publique d'une autorisation.

Depuis la 1.10, l'émetteur d'un formulaire **le fait sien** en le remplissant en ligne, dans ce que le port permet à son rôle (`FormPolicy` : par formulaire et par rôle, tout est permis sans règle) : il réécrit, retire ou ajoute les paragraphes d'une déclaration, d'un mandat ou d'une réserve ; ajoute des lignes aux tableaux (événements du time sheet, relevés du journal de pompage, citernes d'un jaugeage), des contrôles ou des essais aux listes, des rubriques aux sections de champs ; corrige une valeur donnée par le registre. Rien de cela ne modifie le registre : le document déposé marque les lignes ajoutées (« ＋ … absente du registre »), la rédaction propre à l'émetteur (trait en marge) et les valeurs corrigées (« registre : … »), et le journal en garde le décompte. Chaque emplacement a un **type de saisie** (texte, date et heure à l'heure du port imprimée en UTC, date, heure, nombre, durée h:mm, liste fermée ou liste ouverte de suggestions) et peut être **calculé** par le serveur (`services/forms/calc.py` : durée écoulée, quantité depuis le relevé précédent — par le niveau du bac et son barème, ou par les cumuls —, débit, écart, facteur de correction du volume des tables 54A et 54B, masse et poids, total, moyenne, dernière valeur, fin estimée) — les colonnes ci-dessous donnent le type, la liste et l'expression, qui nomme les emplacements par le nom noté entre parenthèses (`prev.` : la ligne précédente ; `above.colonne` : la ligne la plus proche au-dessus où cette colonne est remplie, et `above.colonne.autre` une autre colonne de cette même ligne — le relevé précédent du même bord ; un nom qui n'est pas une colonne du tableau est un champ nommé du formulaire — le barème du bac, la table choisie ; `tableau.colonne` : toutes les lignes d'un tableau). Un calcul « saisie possible » cède à ce que l'émetteur tape. L'organisation garde ses rédactions comme **modèles** (`FormTemplate`), le port peut en publier, et certains formulaires offrent des **versions prêtes** alimentées par les faits du registre.

## 6.1 Structure commune (toutes les feuilles)

| Zone | Contenu | Source |
|---|---|---|
| Bandeau | Port (nom, code) · titre FR / EN · standard de référence · n° `CODE-RÉFÉRENCE-nn` · date et heure de génération (UTC) | Port, Form.title, Form.standard, nombre de documents du type déjà déposés + 1, `timezone.now()` |
| Méta | Navire (nom, OMI, pavillon) · escale (référence, voyage) · zone ou poste (+ étape si l'escale en a plusieurs) · arrivée (ATA ou ETA) | Vessel, PortCall, CallStage en cours, PortCall.ata / eta |
| Corps | Sections `fields` (champs), `table` (colonnes, lignes préremplies, lignes vierges), `checklist` (points, colonnes à cocher, remarques), `text` (paragraphes FR / EN) ; note facultative par section | fonction `build_<code>(call)` du formulaire |
| Signatures | Une colonne par rôle signataire : libellé du standard FR / EN, rôle FLUXAA, « nom, date, heure » ; un signataire sans rôle signe sur le papier ; le bloc peut dépendre de la saisie (destinataire d'une lettre de protestation choisi parmi les parties) ; un signataire peut signer « sous réserve » (réserve scellée avec sa signature) | Form.signers, Form.signers_from, DocumentSignature.reservation |
| Contenu de l'émetteur (1.10) | Lignes ajoutées (marque ＋), paragraphes propres (trait en marge), contrôles et rubriques ajoutés (marque ＋), valeurs du registre corrigées (« registre : … »), valeurs calculées (colonnes nommées sous le tableau) ; au pied : « Contenu adapté par l'émetteur : … » et le modèle utilisé | FormEntry.values, services/forms/fill.py (apply_values, said), FormPolicy |
| Pied scellé | Généré par (acteur) · dernière écriture du journal (n° et empreinte SHA-256) · nombre de signatures électroniques enregistrées · n° du formulaire | JournalEntry (seq, hash), MilestoneSignature.count |
| Impression | A4 portrait (paysage pour le time sheet et le rapport de jaugeage), marges 10 mm, sections insécables | Form.landscape |

## 6.2 Catalogue par partie émettrice

| Code | Type de document | Titre FR / EN — objet | Standard | Émis par | Signé par | Répond à | Offert si |
|---|---|---|---|---|---|---|---|
| **AGE** | **Agence maritime** (17) |  |  |  |  |  |  |
| `TIME_SHEET` | `TIME_SHEET` | Time sheet / Time sheet — Le time sheet de l'escale lu par toutes les parties : activités standard, arrêts et retards comptés, quantités et performance, récapitulatif des temps. | Structure des time sheets des terminaux (analyse des surestaries) — BIMCO Laytime Definitions for Charter Parties 2013 | AGE, NAV, TER | NAV (Pour le navire), INS (Pour l'inspecteur), AGE (Pour l'agent), TER (Pour le terminal) | `M0:37` | toujours |
| `PROTEST` | `PROTEST` | Lettre de protestation / Letter of protest — La lettre de protestation d'une partie, avec réserve de droits et accusé de réception. | Usage maritime — réserve de droits, sans reconnaissance de responsabilité | AGE, INS, NAV, PRE, TER | AGE (Expéditeur),  (Destinataire — reçu) | `M1:1.19`, `M4:4.09`, `MB1:B1.17`, `MB2:B2.19`, `MG1:G1.14`, `MR1:R1.12` | toujours |
| `FAL` | `FAL_FORMS` | Formulaires FAL — déclaration générale et liste d'équipage / FAL forms — general declaration and crew list — La déclaration générale et la liste d'équipage des formulaires FAL de l'OMI. | Convention FAL de l'OMI, formulaires 1 et 5 (modèles 2024) | AGE, NAV | NAV (Capitaine ou agent autorisé) | `M0:13` | toujours |
| `ARRIVAL_NOTICE` | `ARRIVAL_NOTICE` | Avis d'arrivée (préavis 72 / 48 / 24 h) / Arrival notice (72 / 48 / 24 h pre-arrival notification) — Le préavis d'arrivée de l'agence : navire, heures prévues, opérations, services et formalités sollicités. | Pratique portuaire — règlement d'exploitation du port ; Convention FAL (notification préalable) | AGE | AGE (Agence maritime), CAP (Capitainerie — reçu) | `M0:01`, `M0:08` | toujours |
| `SANCTIONS_CHECK` | `SANCTIONS_CHECK` | Attestation de contrôle des listes de sanctions / Sanctions screening attestation — L'attestation par laquelle l'agence confirme le contrôle des listes de sanctions du navire, de ses intérêts et de la cargaison. | OFAC Sanctions Advisory for the Maritime Industry (2020) ; guides BIMCO / ICS de conformité aux sanctions | AGE | AGE (Agence — responsable conformité) | `M0:05` | toujours |
| `STS_NOTIFICATION` | `STS_NOTIFICATION` | Notification d'opération STS à l'État côtier / STS operation notification to the coastal State — La notification préalable (48 h) de l'opération STS à l'État côtier : navires, lieu, date, produit, quantité, POAC. | MARPOL annexe I, chapitre 8, règle 42 (notification 48 h) ; OCIMF Ship to Ship Transfer Guide | AGE | AGE (Agence, pour le capitaine), CAP (Autorité — reçu) | `M3:3.01` | gabarit M3 ou escale reliée |
| `POAC_DESIGNATION` | `STS_DOC` | Désignation du POAC — mandat écrit / POAC designation — written mandate — Le mandat écrit désignant le POAC de l'opération STS, avec ses qualifications. | OCIMF Ship to Ship Transfer Guide (2013) ; MARPOL annexe I, règle 41 | AGE | AGE (Agence), PRE (POAC — accepte le mandat), NAV (Capitaine) | `M3:3.04` | gabarit M3 ou escale reliée |
| `CARGO_DECLARATION` | `CARGO_DECLARATION` | Déclaration de cargaison (FAL 2) — arrivée / Cargo declaration (FAL 2) — arrival — La déclaration douanière de la cargaison déchargée (FAL 2), pré-remplie du produit et de la quantité de l'escale. | Convention FAL de l'OMI, formulaire 2 | AGE | AGE (Agent autorisé), ADM (Douanes — visa) | `M1:1.18`, `MB1:B1.16`, `MC1:C1.13`, `MG1:G1.13`, `MR1:R1.11`, `MX1:X1.09` | gabarit M1 ou MB1 ou MC1 ou MG1 ou MR1 ou MX1 |
| `EXPORT_MANIFEST` | `EXPORT_MANIFEST` | Manifeste et déclaration de cargaison (FAL 2) — départ / Outward manifest and cargo declaration (FAL 2) — departure — Le manifeste de sortie et la déclaration d'exportation de la cargaison chargée (FAL 2). | Convention FAL de l'OMI, formulaire 2 (départ) | AGE | AGE (Agent autorisé), ADM (Douanes — visa) | `M2:2.18`, `MB2:B2.18` | gabarit M2 ou MB2 |
| `FAL_STORES` | `FAL_FORMS` | Provisions de bord et effets de l'équipage (FAL 3 et 4) / Ship's stores and crew's effects (FAL 3 and 4) — Les déclarations des provisions de bord et des effets de l'équipage (FAL 3 et 4) remises aux douanes. | Convention FAL de l'OMI, formulaires 3 et 4 | AGE, NAV | NAV (Capitaine), ADM (Douanes — visa) | `M0:13`, `M8:8.05` | toujours |
| `CREW_CHANGE_LIST` | `CREW_DOC` | Liste de relève d'équipage / Crew change list — La liste des embarquants et débarquants avec leurs documents, déposée pour la relève d'équipage. | Convention FAL de l'OMI (relèves d'équipage) ; Convention STCW ; pratique de l'immigration | AGE | AGE (Agence), NAV (Capitaine), ADM (Immigration — visa) | `M8:8.01` | gabarit M8 |
| `BILL_OF_LADING` | `BILL_OF_LADING` | Connaissement — données d'émission / Bill of lading — issuing data — Les données d'émission du connaissement, pré-remplies de la quantité convenue ; l'émission reste verrouillée par le point d'arrêt BL_ISSUE. | Pratique du commerce des hydrocarbures (connaissement de charte-partie, type CONGENBILL / BIMCO) ; Règles de La Haye-Visby | AGE | AGE (Agent, pour le capitaine), NAV (Capitaine) | `M2:2.17`, `MB2:B2.17` | gabarit M2 ou MB2 |
| `PORT_ACCOUNT` | `PORT_ACCOUNT` | Compte d'escale final (FDA) / Final disbursement account (FDA) — Le compte d'escale final transmis au mandant avec ses justificatifs. | Pratique de l'agence maritime (FONASBA — Standard Disbursement Account) | AGE | AGE (Agence), COM (Mandant — reçu) | `M0:38` | toujours |
| `CARGO_MANIFEST` | `CARGO_MANIFEST` | Manifeste de cargaison / Cargo manifest — Le manifeste de cargaison et ses listes : connaissements, marques, colis ou unités, poids, chargeur et destinataire. | Convention FAL de l'OMI, formulaire 2 (déclaration de cargaison) | AGE, NAV | NAV (Capitaine ou agent autorisé) | `MB1:B1.01`, `MC1:C1.03`, `MG1:G1.01`, `MR1:R1.01`, `MX1:X1.01` | toujours |
| `DG_DECLARATION` | `DG_DECLARATION` | Déclaration de marchandises dangereuses / Dangerous goods declaration — La déclaration des marchandises dangereuses à bord : positions, n° ONU, classes, emballages, polluants marins. | Code IMDG, chapitre 5.4 ; Convention FAL, formulaire 7 | AGE, NAV | AGE (Chargeur / agent), NAV (Capitaine) | `MC1:C1.02`, `MG1:G1.02`, `MX1:X1.02` | toujours |
| `BAY_PLAN` | `BAY_PLAN` | Plan de chargement conteneurs (bay plan) / Container bay plan — Les listes et plans échangés pour les opérations conteneurs et le plan final tel qu'arrimé. | Pratique des terminaux à conteneurs — messages BAPLIE / COPRAR ; SOLAS VI (VGM) | AGE, NAV | NAV (Capitaine / chef officier), TER (Planificateur du terminal) | `MC1:C1.01`, `MC1:C1.10` | gabarit MC1 |
| `CARGO_INFO_IMSBC` | `CARGO_INFO_IMSBC` | Déclaration de cargaison du chargeur (Code IMSBC) / Shipper's cargo declaration (IMSBC Code) — L'information du chargeur sur la cargaison en vrac : groupe, humidité, TML, risques, certificats. | Code IMSBC, section 4 — information sur la cargaison | AGE, COM | COM (Chargeur), NAV (Capitaine) | `MB2:B2.01` | gabarit MB2 |
| **NAV** | **Navire / capitaine** (15) |  |  |  |  |  |  |
| `NOR` | `NOR` | Notice de disponibilité / Notice of readiness — La notice de disponibilité remise par le capitaine aux destinataires de la charte-partie ; l'accusé de réception du terminal et de l'affréteur. | Pratique des chartes-parties — BIMCO Laytime Definitions for Charter Parties 2013 | AGE, NAV | NAV (Capitaine), TER (Terminal — réception), COM (Affréteur / réceptionnaire) | `M0:23` | toujours |
| `MDH` | `MDH` | Déclaration maritime de santé / Maritime declaration of health — La déclaration maritime de santé du capitaine à l'autorité sanitaire. | Règlement sanitaire international (2005) de l'OMS, annexe 8 | NAV | NAV (Capitaine), NAV (Médecin de bord (le cas échéant)) | `M0:14` | toujours |
| `WASTE` | `WASTE_NOTIFICATION` | Notification préalable de dépôt des déchets / Advance notification form for waste delivery — La notification préalable des déchets à déposer (MARPOL, installations de réception). | Circulaire OMI MEPC.1/Circ.834/Rev.1, appendice 1 (MARPOL, installations de réception portuaires) | AGE, NAV | NAV (Capitaine), PRE (Prestataire — reçu) | `M0:16`, `M6:6.01` | toujours |
| `PILOT_CARD` | `PILOT_CARD` | Fiche pilote / Pilot card — La fiche pilote remise au pilote à l'embarquement (échange capitaine-pilote). | Résolution OMI A.960(23), annexe 2 | NAV, SVC | NAV (Capitaine), SVC (Pilote) | `M0:18`, `M0:26` | toujours |
| `BALLAST_NOTIFICATION` | `BALLAST_NOTIFICATION` | Notification des eaux de ballast (BWRF) / Ballast water reporting form (BWRF) — La notification des eaux de ballast à bord : volumes, origine, méthode de conformité, rejets prévus. | Convention BWM 2004 ; résolution OMI A.868(20), appendice 2 (Ballast Water Reporting Form) | NAV | NAV (Officier responsable des eaux de ballast), CAP (Autorité — reçu) | `M0:15`, `M5:5.02`, `M5:5.03` | toujours |
| `DISCHARGE_PLAN` | `DISCHARGE_PLAN` | Plan de déchargement et de ballastage / Discharge and ballast plan — Le plan de déchargement et de ballastage remis au terminal avant la réunion pré-transfert. | ISGOTT, 6e édition, chapitre 22 | NAV | NAV (Chef de la cargaison / capitaine), TER (Terminal — accord) | `M1:1.02` | gabarit M1 |
| `LOADING_PLAN` | `LOADING_PLAN` | Plan de chargement / Loading plan — Le plan de chargement : séquence, stabilité, contraintes de structure, tirant d'eau. | ISGOTT, 6e édition, chapitre 22 | NAV | NAV (Chef de la cargaison / capitaine), TER (Terminal — accord) | `M2:2.03` | gabarit M2 |
| `LAST_CARGOES` | `LAST_CARGOES` | Déclaration des trois dernières cargaisons / Last three cargoes declaration — La déclaration des trois dernières cargaisons par citerne et du nettoyage effectué, avant chargement. | Pratique des terminaux et du vetting (Q88, ISGOTT ch. 22.4) | NAV | NAV (Capitaine), TER (Terminal — reçu) | `M2:2.02` | gabarit M2 |
| `INERT_GAS_DECLARATION` | `INERT_GAS_DECLARATION` | Déclaration d'inertage et de teneur en oxygène / Inert gas and oxygen content declaration — La déclaration de l'état du gaz inerte et de la teneur en oxygène des citernes avant le transfert. | SOLAS II-2 règle 16.3 ; code FSS chapitre 15 ; ISGOTT 6e édition, chapitre 7 | NAV | NAV (Chef de la cargaison / capitaine), TER (Terminal — reçu) | `M1:1.04`, `M2:2.06` | gabarit M1 ou M2 ou M3 ou escale reliée |
| `HOT_WORK_PERMIT` | `HOT_WORK_PERMIT` | Permis de travail par point chaud / Hot work permit — Le permis nominatif et limité dans le temps délivré par le capitaine pour les travaux par point chaud. | ISGOTT 6e édition, chapitre 9 (modèle de permis de travail par point chaud) | NAV | NAV (Capitaine — délivre), NAV (Responsable des travaux), TER (Terminal — informé) | `M7:7.06` | gabarit M7 |
| `ENCLOSED_SPACE_PERMIT` | `ENCLOSED_SPACE_PERMIT` | Permis d'entrée en espace clos / Enclosed space entry permit — Le permis nominatif et limité dans le temps délivré par le capitaine pour l'entrée dans un espace clos. | Résolution OMI A.1050(27) ; ISGOTT 6e édition, chapitre 10 | NAV | NAV (Capitaine — délivre), NAV (Responsable de l'entrée) | `M6:6.06` | gabarit M6 ou M7 |
| `INCIDENT_REPORT` | `INCIDENT_REPORT` | Déclaration d'événement à bord ou au poste / Declaration of an event on board or at the berth — La déclaration à la capitainerie de tout événement particulier : blessé, décès, passager clandestin, pollution, avarie. | Pratique portuaire (déclaration d'événement de mer) ; code IGS ; Convention FAL (passagers clandestins) | AGE, INS, NAV, PRE, SVC, TER | NAV (Capitaine ou déclarant), CAP (Capitainerie — reçu) | `M8:8.07` | toujours |
| `PAEC` | `PAEC` | Échange d'informations avant l'arrivée (PAEC) / Pre-arrival exchange of information (PAEC) — Les informations que le navire et le terminal échangent 72 h avant l'arrivée, point par point, avec les confirmations d'ETA et les documents attendus. | ISGOTT, 6e édition, 22.2 — échange d'informations navire / terminal avant l'arrivée | AGE, NAV, TER | NAV (Capitaine), TER (Terminal) | `M0:02` | toujours |
| `STOWAGE_PLAN` | `STOWAGE_PLAN` | Plan d'arrimage / de chargement ou de déchargement / Stowage / loading or discharge plan — Le plan par cale, baie ou pont : cargaison, quantités, séquence, cadence, ballastage, contraintes et accords. | Code BLU §3 (vrac) ; Code CSS et manuel d'assujettissement (divers, roulier) | AGE, NAV | NAV (Capitaine / chef officier), TER (Terminal) | `MB1:B1.02`, `MB2:B2.03`, `MG1:G1.03`, `MR1:R1.02` | gabarit MB1 ou MB2 ou MG1 ou MR1 |
| `MATES_RECEIPT` | `MATES_RECEIPT` | Reçu de bord (mate's receipt) / Mate's receipt — Le reçu de bord de la cargaison chargée, avec les réserves du bord, avant l'émission du connaissement. | Pratique maritime — reçu de bord, préalable au connaissement | NAV | NAV (Chef officier / capitaine), AGE (Agent / chargeur) | `MB2:B2.15`, `MG1:G1.11` | gabarit MB2 ou MG1 |
| **TER** | **Terminal / dépôt** (16) |  |  |  |  |  |  |
| `PUMPING_LOG` | `PUMPING_LOG` | Journal de pompage / Pumping log — Le journal de pompage tenu par le navire et par le terminal, relevé par relevé, avec l'écart terre − bord et le seuil d'arrêt pour investigation. | Structure des journaux de pompage des terminaux ; ISGOTT, 6e édition (surveillance du transfert) | NAV, TER | TER (Pour le terminal), NAV (Pour le navire), INS (Pour l'inspecteur) | `M1:1.11`, `M2:2.11` | toujours |
| `SSSCL` | `SSSCL` | Liste de contrôle navire / terre / Ship/shore safety checklist — La liste de contrôle navire/terre signée conjointement avant le transfert et répétée pendant. | Structure de l'ISGOTT, 6e édition (OCIMF / ICS / IAPH), chapitre 25 | NAV, TER | NAV (Pour le navire), TER (Pour le terminal) | `M0:28` | toujours |
| `BLU_CHECKLIST` | `BLU_CHECKLIST` | Liste de contrôle navire / terre — vrac sec / Ship/shore safety checklist — dry bulk — La liste de contrôle navire/terre du Code BLU, signée avant le chargement ou le déchargement d'un vraquier et répétée pendant. | Code BLU de l'OMI (résolution A.862(20)), appendice 3 ; Code IMSBC | NAV, TER | NAV (Pour le navire), TER (Pour le terminal) | `M0:28` | toujours |
| `CARGO_SAFETY_CHECKLIST` | `CARGO_SAFETY_CHECKLIST` | Liste de contrôle sécurité des opérations de manutention / Cargo operations safety checklist — La liste de contrôle de sécurité des opérations de manutention, signée par le navire et le terminal avant les opérations et répétée pendant. | Recueil de directives pratiques du BIT « Sécurité et santé dans les ports » ; pratique des terminaux à conteneurs, divers et rouliers | NAV, TER | NAV (Pour le navire), TER (Pour le terminal) | `M0:28` | toujours |
| `PRE_TRANSFER` | `PRE_TRANSFER_MINUTES` | Accord de transfert — réunion pré-transfert / Transfer agreement — pre-transfer meeting — Le compte rendu de la réunion pré-transfert : paramètres, communication, urgence, accord écrit. | ISGOTT, 6e édition, réunion pré-transfert et accords écrits | NAV, TER | TER (Terminal), NAV (Navire), INS (Inspecteur) | `M0:27` | toujours |
| `HOSES` | `HOSE_RECORD` | Relevé de connexion et de déconnexion / Hose / arm connection and disconnection record — Le relevé des connexions et déconnexions des flexibles ou bras, avec les essais. | ISGOTT, 6e édition (flexibles et bras de chargement) ; OCIMF Guide to Manufacturing and Purchasing Hoses for Offshore Moorings | NAV, TER | TER (Terminal), NAV (Navire) | `M1:1.09`, `M1:1.13`, `MA2:A2.04` | toujours |
| `VETTING_REQUEST` | `VETTING_REPORT` | Demande d'acceptation du navire — synthèse du vetting / Vessel acceptance request — vetting summary — La synthèse du vetting interne du terminal jointe à la demande d'acceptation du navire. | OCIMF SIRE 2.0 / CDI ; TMSA ; politique de vetting du terminal | TER | TER (Terminal — responsable vetting), CAP (Autorité — reçu) | `M0:06` | toujours |
| `BERTH_READINESS` | `BERTH_READINESS` | Attestation de mise en sécurité du poste / Berth readiness and safety attestation — L'attestation du terminal que le poste est prêt et mis en sécurité avant l'accostage. | ISGOTT 6e édition, chapitres 15–16 ; règlement d'exploitation du terminal | TER | TER (Responsable du poste), CAP (Capitainerie — informée) | `M0:31`, `M1:1.03` | toujours |
| `SHORE_TANK_REPORT` | `SHORE_TANK_REPORT` | Relevé des bacs et compteurs à terre / Shore tank and meter measurement report — Le relevé des bacs récepteurs ou expéditeurs et des compteurs, avant et après le transfert. | API MPMS chapitres 3, 7 et 12 ; EI HM ; ASTM D1250 | TER | TER (Terminal), INS (Inspecteur — témoin) | `M1:1.06`, `M2:2.08` | gabarit M1 ou M2 |
| `TERMINAL_RECEIPT` | `TERMINAL_RECEIPT` | Bon de réception du terminal / Terminal receipt — Le bon par lequel le terminal reconnaît la quantité reçue dans ses bacs. | Pratique des terminaux (outturn / discharge certificate) ; API MPMS chapitre 17 | TER | TER (Terminal), NAV (Capitaine), INS (Inspecteur) | `M1:1.17` | gabarit M1 |
| `SPM_INSPECTION` | `SPM_DOC` | Rapport d'inspection de la bouée (SPM) / SPM buoy inspection report — Le rapport d'inspection de la bouée, des flexibles et du système d'amarrage avant l'escale. | OCIMF SMOG ; OCIMF GMPHOM (flexibles) | TER | TER (Exploitant de la bouée), CAP (Capitainerie — reçu) | `MA2:A2.01` | gabarit MA2 |
| `DOUBLE_BANKING_STUDY` | `DOUBLE_BANKING_DOC` | Dossier d'accostage à couple — compatibilité, amarrage, déhalage d'urgence / Double banking file — compatibility, mooring, emergency unberthing — L'étude de compatibilité, l'analyse d'amarrage, la matrice des opérations simultanées et le plan de déhalage d'urgence de l'accostage à couple. | OCIMF MEG4 ; OCIMF Ship to Ship Transfer Guide ; ISGOTT 6e édition, chapitre 23 | TER | TER (Terminal), NAV (Capitaine — ce navire), NAV (Capitaine — navire partenaire), CAP (Capitainerie) | `M9:9.03`, `M9:9.04`, `M9:9.06`, `M9:9.08` | gabarit M9 ou escale reliée |
| `VETTING_CHECKLIST` | `VETTING_CHECKLIST` | Grille de vetting du navire / Vessel vetting checklist — La grille de vetting : chaque limite du poste au regard des données du navire, le statut Y / N / K / Z et l'avis, les éléments documentaires. | Grilles de vetting des terminaux ; questionnaire OCIMF Q88 / VPQ ; limites du poste paramétrées | CAP, TER | TER (Terminal), CAP (Capitainerie) | `M0:06`, `REQ:VESSEL_ACCEPTANCE` | toujours |
| `CARGO_HANDLING_PLAN` | `CARGO_HANDLING_PLAN` | Plan de manutention de la cargaison / Cargo handling plan — Le plan de manutention du terminal : lots et citernes du bord, bacs à terre, déplacement de ligne, alignement et scellés, comparaison des instruments, permanences, données des bacs. | Plans de manutention des terminaux pétroliers ; ISGOTT, 6e édition (plan de transfert, alignement, scellés) | TER | TER (Préparé par — terminal), NAV (Pris connaissance — navire) | `M1:1.03`, `M2:2.03` | toujours |
| `OUTTURN_REPORT` | `OUTTURN_REPORT` | Rapport d'opération du terminal (out-turn) / Terminal operation report (out-turn) — Le rapport d'opération du terminal : relevé par équipe, arrêts, quantités pesées ou pointées, unités endommagées. | Rapports d'opération des terminaux ; pesées et pointages | TER | TER (Terminal), NAV (Navire) | `MB1:B1.14`, `MC1:C1.11`, `MX1:X1.08` | gabarit MB1 ou MB2 ou MC1 ou MG1 ou MR1 ou MX1 |
| `BLU_AGREEMENT` | `BLU_AGREEMENT` | Accord de chargement / déchargement navire-terminal (Code BLU) / Ship/terminal loading / unloading agreement (BLU Code) — Le plan de chargement ou de déchargement convenu entre le vraquier et le terminal : passes, cadences, déballastage, arrêts. | Code BLU de l'OMI, §3 et appendice 2 — plan de chargement ou de déchargement | NAV, TER | NAV (Capitaine), TER (Représentant du terminal) | `MB1:B1.07`, `MB2:B2.07` | gabarit MB1 ou MB2 |
| **CAP** | **Capitainerie** (17) |  |  |  |  |  |  |
| `AUTH_VESSEL_ACCEPTANCE` | `AUTHORIZATION` | Autorisation — Acceptation de navire (vetting) / Authorization — Vessel acceptance (vetting) — L'acte écrit de la décision « Acceptation de navire (vetting) » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | APO, CAP | CAP (Autorité — décision), APO (Autorité — décision), AGE (Agence — réception) | `REQ:VESSEL_ACCEPTANCE`, `M0:07` | toujours |
| `AUTH_GREEN_LIGHT` | `AUTHORIZATION` | Autorisation — Feu vert / Authorization — Green light — L'acte écrit de la décision « Feu vert » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | CAP | CAP (Autorité — décision), AGE (Agence — réception) | `REQ:GREEN_LIGHT`, `M0:09` | toujours |
| `AUTH_MOVEMENT` | `AUTHORIZATION` | Autorisation — Autorisation de mouvement / Authorization — Movement authorization — L'acte écrit de la décision « Autorisation de mouvement » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | CAP | CAP (Autorité — décision), AGE (Agence — réception), NAV (Capitaine — pris connaissance) | `REQ:MOVEMENT`, `M0:25` | toujours |
| `AUTH_DEPARTURE_CLEARANCE` | `AUTHORIZATION` | Autorisation — Congé de départ / Authorization — Departure clearance — L'acte écrit de la décision « Congé de départ » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | CAP | CAP (Autorité — décision), AGE (Agence — réception), NAV (Capitaine — pris connaissance) | `REQ:DEPARTURE_CLEARANCE`, `M0:34` | toujours |
| `AUTH_ANCHORAGE_POSITION` | `AUTHORIZATION` | Autorisation — Position de mouillage / Authorization — Anchorage position — L'acte écrit de la décision « Position de mouillage » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | CAP | CAP (Autorité — décision), AGE (Agence — réception), NAV (Capitaine — pris connaissance) | `REQ:ANCHORAGE_POSITION`, `MA3:A3.01` | gabarit MA3 |
| `AUTH_STS_ZONE` | `AUTHORIZATION` | Autorisation — Autorisation de zone et de fenêtre STS / Authorization — STS area and window authorization — L'acte écrit de la décision « Autorisation de zone et de fenêtre STS » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | CAP | CAP (Autorité — décision), AGE (Agence — réception), NAV (Capitaine — pris connaissance) | `REQ:STS_ZONE`, `M3:3.03` | gabarit M3 ou escale reliée |
| `AUTH_BUNKERING` | `AUTHORIZATION` | Autorisation — Autorisation de soutage / Authorization — Bunkering authorization — L'acte écrit de la décision « Autorisation de soutage » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | CAP | CAP (Autorité — décision), AGE (Agence — réception), NAV (Capitaine — pris connaissance) | `REQ:BUNKERING`, `M4:4.01` | gabarit M4 |
| `AUTH_BALLAST_DISCHARGE` | `AUTHORIZATION` | Autorisation — Rejet d'eaux de ballast / Authorization — Ballast water discharge — L'acte écrit de la décision « Rejet d'eaux de ballast » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | APO, CAP | CAP (Autorité — décision), APO (Autorité — décision), AGE (Agence — réception), NAV (Capitaine — pris connaissance) | `REQ:BALLAST_DISCHARGE`, `M5:5.04` | gabarit M5 |
| `AUTH_GAS_FREEING` | `AUTHORIZATION` | Autorisation — Nettoyage / dégazage à quai / Authorization — Cleaning / gas-freeing alongside — L'acte écrit de la décision « Nettoyage / dégazage à quai » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | CAP | CAP (Autorité — décision), AGE (Agence — réception), NAV (Capitaine — pris connaissance) | `REQ:GAS_FREEING`, `M6:6.04` | gabarit M6 |
| `AUTH_HOT_WORK` | `AUTHORIZATION` | Autorisation — Autorisation de travaux (point chaud) / Authorization — Works authorization (hot work) — L'acte écrit de la décision « Autorisation de travaux (point chaud) » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | CAP | CAP (Autorité — décision), AGE (Agence — réception), NAV (Capitaine — pris connaissance) | `REQ:HOT_WORK`, `M7:7.04` | gabarit M7 |
| `AUTH_IMMOBILIZATION` | `AUTHORIZATION` | Autorisation — Immobilisation des machines / Authorization — Engine immobilisation — L'acte écrit de la décision « Immobilisation des machines » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | CAP | CAP (Autorité — décision), AGE (Agence — réception), NAV (Capitaine — pris connaissance) | `REQ:IMMOBILIZATION`, `M7:7.08` | gabarit M7 |
| `AUTH_DOUBLE_BANKING` | `AUTHORIZATION` | Autorisation — Accostage à couple / Authorization — Double banking — L'acte écrit de la décision « Accostage à couple » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | CAP | CAP (Autorité — décision), AGE (Agence — réception), NAV (Capitaine — pris connaissance) | `REQ:DOUBLE_BANKING`, `M9:9.01` | gabarit M9 ou escale reliée |
| `AUTH_ANCHORAGE_EXTENSION` | `AUTHORIZATION` | Autorisation — Prolongation de séjour en rade ou changement de position de mouillage / Authorization — Extension of stay in the roads or change of anchorage position — L'acte écrit de la décision « Prolongation de séjour en rade ou changement de position de mouillage » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | CAP | CAP (Autorité — décision), AGE (Agence — réception), NAV (Capitaine — pris connaissance) | `REQ:ANCHORAGE_EXTENSION` | une fois une demande `ANCHORAGE_EXTENSION` déposée sur l'escale |
| `AUTH_ANCHORAGE_OPERATION` | `AUTHORIZATION` | Autorisation — Opération au mouillage (avitaillement, relève, déchets, visite par vedette) / Authorization — Operation at anchorage (stores, crew change, waste, visit by launch) — L'acte écrit de la décision « Opération au mouillage (avitaillement, relève, déchets, visite par vedette) » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | CAP | CAP (Autorité — décision), AGE (Agence — réception), NAV (Capitaine — pris connaissance) | `REQ:ANCHORAGE_OPERATION` | une fois une demande `ANCHORAGE_OPERATION` déposée sur l'escale |
| `AUTH_UNDERWATER_WORKS` | `AUTHORIZATION` | Autorisation — Travaux sous-marins (plongée, inspection ou nettoyage de coque, hélice) / Authorization — Underwater works (diving, hull inspection or cleaning, propeller) — L'acte écrit de la décision « Travaux sous-marins (plongée, inspection ou nettoyage de coque, hélice) » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | CAP | CAP (Autorité — décision), AGE (Agence — réception), NAV (Capitaine — pris connaissance) | `REQ:UNDERWATER_WORKS` | une fois une demande `UNDERWATER_WORKS` déposée sur l'escale |
| `AUTH_ENGINE_TRIALS` | `AUTHORIZATION` | Autorisation — Essais machine ou de propulsion au poste ou au mouillage / Authorization — Engine or propulsion trials at the berth or at anchor — L'acte écrit de la décision « Essais machine ou de propulsion au poste ou au mouillage » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | CAP | CAP (Autorité — décision), AGE (Agence — réception), NAV (Capitaine — pris connaissance) | `REQ:ENGINE_TRIALS` | une fois une demande `ENGINE_TRIALS` déposée sur l'escale |
| `BERTH_LIMITS` | `BERTH_LIMITS` | Conditions limites d'exploitation du poste / Berth operating limits — Les conditions limites (vent, houle, courant, visibilité, marée) publiées par la capitainerie pour le poste de l'escale. | Pratique portuaire — ISGOTT 6e édition (limites du poste), PIANC (critères d'accostage), règlement d'exploitation du port | CAP, TER | CAP (Capitainerie), TER (Terminal), NAV (Capitaine — pris connaissance) | `M0:12`, `M9:9.11` | toujours |
| **APO** | **Autorité portuaire** (1) |  |  |  |  |  |  |
| `AUTH_BERTH` | `AUTHORIZATION` | Autorisation — Attribution de poste et de créneau (autorisation d'accostage) / Authorization — Berth and slot assignment (berthing authorization) — L'acte écrit de la décision « Attribution de poste et de créneau (autorisation d'accostage) » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | APO | APO (Autorité — décision), AGE (Agence — réception) | `REQ:BERTH`, `M0:10`, `M0:11` | toujours |
| **ADM** | **Douanes, immigration, santé** (6) |  |  |  |  |  |  |
| `AUTH_FREE_PRATIQUE` | `AUTHORIZATION` | Autorisation — Libre pratique / Authorization — Free pratique — L'acte écrit de la décision « Libre pratique » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | ADM | ADM (Autorité — décision), AGE (Agence — réception) | `REQ:FREE_PRATIQUE`, `M0:21` | toujours |
| `AUTH_CUSTOMS_IMMIGRATION` | `AUTHORIZATION` | Autorisation — Formalités douanières et d'immigration (arrivée) / Authorization — Customs and immigration formalities (arrival) — L'acte écrit de la décision « Formalités douanières et d'immigration (arrivée) » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | ADM | ADM (Autorité — décision), AGE (Agence — réception) | `REQ:CUSTOMS_IMMIGRATION`, `M0:22` | toujours |
| `AUTH_OUTWARD_FORMALITIES` | `AUTHORIZATION` | Autorisation — Formalités de sortie / Authorization — Outward formalities — L'acte écrit de la décision « Formalités de sortie » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | ADM | ADM (Autorité — décision), AGE (Agence — réception) | `REQ:OUTWARD_FORMALITIES`, `M0:33` | toujours |
| `AUTH_CREW_CHANGE` | `AUTHORIZATION` | Autorisation — Relève d'équipage et laissez-passer / Authorization — Crew change and passes — L'acte écrit de la décision « Relève d'équipage et laissez-passer » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | ADM | ADM (Autorité — décision), AGE (Agence — réception) | `REQ:CREW_CHANGE`, `M8:8.02` | gabarit M8 |
| `AUTH_PROVISIONS` | `AUTHORIZATION` | Autorisation — Avitaillement : provisions, eau douce, pièces de rechange / Authorization — Ship supply: provisions, fresh water, spare parts — L'acte écrit de la décision « Avitaillement : provisions, eau douce, pièces de rechange » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | ADM | ADM (Autorité — décision), AGE (Agence — réception) | `REQ:PROVISIONS` | une fois une demande `PROVISIONS` déposée sur l'escale |
| `AUTH_MEDICAL_ASSISTANCE` | `AUTHORIZATION` | Autorisation — Assistance médicale ou évacuation sanitaire / Authorization — Medical assistance or medical evacuation — L'acte écrit de la décision « Assistance médicale ou évacuation sanitaire » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | ADM | ADM (Autorité — décision), AGE (Agence — réception) | `REQ:MEDICAL_ASSISTANCE` | une fois une demande `MEDICAL_ASSISTANCE` déposée sur l'escale |
| **SUR** | **Sûreté** (4) |  |  |  |  |  |  |
| `DOS` | `SECURITY_DECLARATION` | Déclaration de sûreté / Declaration of security — La déclaration de sûreté entre le navire et l'installation portuaire (code ISPS). | Code ISPS, partie B, appendice 1 (modèle de déclaration de sûreté) | NAV, SUR | SUR (Agent de sûreté de l'installation portuaire (PFSO)), NAV (Agent de sûreté du navire (SSO) / capitaine) | `M0:30`, `M9:9.09` | toujours |
| `AUTH_ACCESS` | `AUTHORIZATION` | Autorisation — Accès des personnes et des véhicules en zone portuaire / Authorization — Access of persons and vehicles to the port area — L'acte écrit de la décision « Accès des personnes et des véhicules en zone portuaire » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification. | Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique | SUR | SUR (Autorité — décision), AGE (Agence — réception) | `REQ:ACCESS` | une fois une demande `ACCESS` déposée sur l'escale |
| `ACCESS_LIST` | `ACCESS_LIST` | Demande et autorisation d'accès en zone portuaire / Port area access request and authorization — La liste nominative des personnes et véhicules dont l'accès à la zone portuaire est demandé par l'agence et accordé par la sûreté. | Code ISPS (contrôle d'accès à l'installation portuaire) ; règlement de sûreté du port | AGE, SUR | AGE (Agence — demande), SUR (Autorité de sûreté — décision) | `M8:8.04` | gabarit M7 ou M8 |
| `PRE_ARRIVAL_SECURITY` | `PRE_ARRIVAL_SECURITY` | Information de sûreté avant l'arrivée / Pre-arrival security information — Les renseignements de sûreté que le navire communique avant l'arrivée : certificat ISSC, niveau de sûreté, dix dernières escales, opérations navire-navire. | SOLAS XI-2 règle 9.2.1 ; circulaire OMI MSC.1/Circ.1305 ; Convention FAL (formulaire d'information de sûreté) | AGE, NAV | NAV (Capitaine ou agent de sûreté du navire (SSO)), SUR (Autorité de sûreté — reçu) | `M0:17` | toujours |
| **SVC** | **Services nautiques** (2) |  |  |  |  |  |  |
| `MOVEMENT_ORDER` | `MOVEMENT_ORDER` | Ordre de mouvement — confirmation des services nautiques / Movement order — marine services confirmation — La confirmation des services nautiques réservés (pilote, remorqueurs, lamaneurs) et l'ordre de mouvement. | Résolution OMI A.960(23) ; règlement des services nautiques du port | SVC | SVC (Services nautiques), NAV (Capitaine — reçu), CAP (Capitainerie — informée) | `REQ:MARINE_SERVICES`, `M0:18` | toujours |
| `SERVICE_NOTE` | `SERVICE_NOTE` | Bon de prestation de service / Service delivery note — Le bon de prestation signé par le capitaine pour chaque service rendu (pilotage, remorquage, lamanage, eau, provisions, vedette). | Pratique portuaire (bon de pilotage, de remorquage, de lamanage, de livraison) ; FONASBA (compte d'escale) | PRE, SVC | SVC (Prestataire), NAV (Capitaine — reçu), AGE (Agence — visa) | `REQ:MARINE_SERVICES`, `REQ:WASTE_COLLECTION`, `M8:8.06`, `MA2:A2.03` | toujours |
| **INS** | **Inspecteur et laboratoire** (11) |  |  |  |  |  |  |
| `ULLAGE` | `ULLAGE_REPORT` | Rapport de jaugeage / Ullage / sounding report — Le relevé de jaugeage des citernes, avec les quantités bord, terre et inspecteur du registre. | API MPMS chapitre 17.1 et 17.2 (inspection des cargaisons maritimes) ; EI HM 28 ; tables ASTM D1250 | INS, NAV, TER | INS (Inspecteur), NAV (Officier de quart / chef de cargaison), TER (Terminal) | `M1:1.05`, `M1:1.15`, `M2:2.05`, `M2:2.14`, `M3:3.14` | toujours |
| `SAMPLING_RECORD` | `SAMPLING_RECORD` | Procès-verbal d'échantillonnage / Sampling record — Le procès-verbal des échantillons prélevés, scellés et distribués. | API MPMS chapitre 8 ; ISO 3170 / 3171 ; EI HM 23 | INS | INS (Inspecteur), NAV (Navire — témoin), TER (Terminal — témoin) | `M1:1.07` | gabarit M1 ou M2 ou M3 ou escale reliée |
| `QUANTITY_CERT` | `QQ_CERT` | Certificat de quantité / Certificate of quantity — Le certificat de quantité de l'inspecteur, établi sur les jaugeages bord et terre du registre. | API MPMS chapitres 11, 12 et 17 ; EI HM 28 / 50 ; ASTM D1250 | INS | INS (Inspecteur) | `M1:1.08`, `M1:1.16`, `M2:2.15`, `M3:3.14` | gabarit M1 ou M2 ou M3 ou escale reliée |
| `QUALITY_CERT` | `QUALITY_CERT` | Certificat de qualité — rapport d'analyse / Certificate of quality — analysis report — Le rapport d'analyse du laboratoire et sa conclusion de conformité à la spécification. | ISO/IEC 17025 (rapport d'essai) ; méthodes ISO / ASTM / EN | INS | INS (Laboratoire) | `M1:1.16`, `M2:2.07` | gabarit M1 ou M2 ou M3 ou M4 ou escale reliée |
| `CLEANLINESS_CERT` | `CLEANLINESS_CERT` | Certificat de propreté des citernes / Tank cleanliness certificate — Le certificat de propreté des citernes délivré après l'inspection contradictoire, avant chargement. | Pratique de l'inspection des cargaisons ; ISGOTT 6e édition, chapitre 22.4 | INS | INS (Inspecteur), NAV (Chef de la cargaison), TER (Terminal) | `M2:2.04` | gabarit M2 |
| `EMPTY_TANKS_CERT` | `EMPTY_TANKS_CERT` | Certificat de citernes vides — constat de ROB / Empty tanks certificate — ROB statement — Le constat contradictoire des quantités restant à bord après déchargement. | API MPMS chapitre 17.1 et 17.4 ; pratique de l'inspection des cargaisons | INS | INS (Inspecteur), NAV (Chef de la cargaison), TER (Terminal) | `M1:1.14` | gabarit M1 ou M3 ou escale reliée |
| `GAS_FREE_CERT` | `GAS_FREE_CERT` | Certificat de dégazage / Gas-free certificate — Le certificat de dégazage des espaces contrôlés, avec sa durée de validité explicite. | ISGOTT 6e édition, chapitres 9–10 ; NFPA 306 ; résolution OMI A.1050(27) | INS | INS (Inspecteur / chimiste maritime), NAV (Capitaine — reçu) | `M6:6.05`, `M7:7.05` | gabarit M6 ou M7 |
| `DRAFT_SURVEY` | `DRAFT_SURVEY_REPORT` | Rapport de draft survey / Draft survey report — Le rapport de draft survey : tirants d'eau, déplacements, déductions, quantité par différence, avec les valeurs bord, terre et inspecteur. | Code de procédures uniformes pour les draft surveys (CEE-ONU) ; pratique des inspecteurs | INS | INS (Inspecteur), NAV (Capitaine / chef officier), TER (Terminal) | `MB1:B1.13`, `MB2:B2.14` | gabarit MB1 ou MB2 |
| `HOLD_INSPECTION` | `HOLD_INSPECTION` | Rapport d'inspection des cales / de la cargaison / Hold / cargo inspection report — L'inspection des cales ou de la cargaison avant les opérations : propreté, étanchéité, réserves, acceptation. | Pratique des inspecteurs de cargaisons sèches ; Code BLU ; Code IMSBC | INS, TER | INS (Inspecteur), NAV (Capitaine), TER (Terminal) | `MB1:B1.06`, `MB2:B2.05`, `MG1:G1.05`, `MR1:R1.04` | gabarit MB1 ou MB2 ou MG1 ou MR1 |
| `TALLY_SHEET` | `TALLY_SHEET` | Feuille de pointage et constat de réception / Tally sheet and out-turn statement — Le pointage des colis ou unités par le navire et par la terre, les écarts, les dommages, le constat de réception contre le manifeste. | Pratique du pointage contradictoire ; constat de réception (out-turn) | INS, TER | TER (Terminal), NAV (Navire), INS (Inspecteur) | `MG1:G1.07`, `MG1:G1.10`, `MR1:R1.06`, `MR1:R1.09` | gabarit MC1 ou MG1 ou MR1 |
| `CARGO_DAMAGE` | `CARGO_DAMAGE_REPORT` | Constat de dommages ou de manquants / Damage or shortage report — Le constat contradictoire de dommages ou de manquants, avec réserve de droits. | Usage maritime — constat contradictoire, réserve de droits | AGE, INS, NAV, TER | INS (Inspecteur), NAV (Navire), TER (Terminal) | `MB1:B1.15`, `MC1:C1.12`, `MG1:G1.12`, `MR1:R1.10` | toujours |
| **COM** | **Armateur / affréteur** (4) |  |  |  |  |  |  |
| `CP_RECAP` | `CP_RECAP` | Nomination et extrait de charte-partie / Nomination and charter-party recap — L'extrait de recap ou de charte-partie et les clauses d'escale que le mandant communique à l'agence. | Pratique de l'affrètement pétrolier (ASBATANKVOY, SHELLVOY, BPVOY) ; BIMCO | COM | COM (Mandant), AGE (Agence — reçu) | `M0:04` | toujours |
| `DOC_INSTRUCTIONS` | `DOC_INSTRUCTIONS` | Instruction documentaire du mandant (connaissement) / Principal's documentary instructions (bill of lading) — L'instruction écrite du mandant pour l'émission du connaissement et des documents de cargaison. | Pratique du commerce des hydrocarbures ; Règles de La Haye-Visby | COM | COM (Mandant), AGE (Agence — reçu) | `M2:2.16`, `MB2:B2.16` | gabarit M2 ou MB2 |
| `INSURANCE` | `INSURANCE` | Confirmation des couvertures d'assurance / Insurance cover confirmation — La confirmation des couvertures d'assurance des navires et du prestataire pour l'opération STS ou à couple. | Pratique du P&I et de l'assurance maritime ; OCIMF Ship to Ship Transfer Guide (assurances) | COM | COM (Mandant), AGE (Agence — reçu) | `M3:3.09`, `M9:9.10` | gabarit M3 ou M9 ou escale reliée |
| `LOI` | `LOI` | Lettre de garantie — livraison sans connaissement original / Letter of indemnity — delivery without original bill of lading — La lettre de garantie remise à l'armateur pour une livraison sans présentation du connaissement original. | Formules types du Groupe international des clubs P&I (LOI A / B) | COM | COM (Mandant (réceptionnaire / affréteur)), COM (Banque — contresignature (le cas échéant)), AGE (Agence — reçu pour l'armateur) | — | gabarit M1 ou M3 ou escale reliée |
| **PRE** | **Prestataires** (8) |  |  |  |  |  |  |
| `STS` | `STS_CHECKLISTS` | Listes de contrôle STS / STS checklists — Les listes de contrôle de l'opération STS, avant l'opération, la mise à couple, le transfert et après. | Structure du Ship to Ship Transfer Guide for Petroleum, Chemicals and Liquefied Gases (OCIMF / ICS / CDI / SIGTTO, 2013) | NAV, PRE | PRE (POAC), NAV (Capitaine) | `M3:3.10` | gabarit M3 ou escale reliée |
| `BDN` | `BUNKER_DELIVERY_NOTE` | Note de livraison de soutes / Bunker delivery note — La note de livraison de soutes du fournisseur (MARPOL annexe VI). | MARPOL, annexe VI, appendice V | PRE | PRE (Représentant du fournisseur), NAV (Chef mécanicien) | `M4:4.08` | gabarit M4 |
| `WASTE_RECEIPT` | `WASTE_RECEIPT` | Bordereau de réception des déchets / Waste delivery receipt — Le bordereau par lequel l'installation de réception atteste les déchets reçus du navire. | Circulaire OMI MEPC.1/Circ.834/Rev.1, appendice 3 (MARPOL) | PRE | PRE (Installation de réception), NAV (Capitaine) | `REQ:WASTE_COLLECTION`, `M0:32`, `M5:5.07`, `M6:6.07` | toujours |
| `BUNKER_CHECKLIST` | `BUNKER_CHECKLIST` | Liste de contrôle sécurité soutage / Bunkering safety checklist — La liste de contrôle signée conjointement avant le soutage, avec l'agrément de l'avitailleur et les scellés du comptage. | ISGOTT 6e édition, chapitre 25.5 ; ISO 13739 ; MEPC.1/Circ.875/Add.1 | NAV, PRE | PRE (Avitailleur), NAV (Chef mécanicien) | `M4:4.03`, `M4:4.04`, `M4:4.05` | gabarit M4 |
| `STS_COMPATIBILITY` | `STS_DOC` | Étude de compatibilité STS des deux navires / STS compatibility study of the two vessels — L'étude de compatibilité des deux navires et le plan d'opération du prestataire STS. | OCIMF Ship to Ship Transfer Guide (2013), chapitres 2, 4, 5 et 6 | PRE | PRE (Prestataire STS / POAC), NAV (Capitaine — ce navire), NAV (Capitaine — navire partenaire) | `M3:3.05`, `M3:3.11` | gabarit M3 ou escale reliée |
| `STS_EQUIPMENT` | `STS_DOC` | Attestation des défenses et flexibles STS / STS fenders and hoses attestation — L'attestation des certificats et essais des défenses et des flexibles mis en œuvre. | OCIMF Ship to Ship Transfer Guide (2013) ; ISO 17357 ; OCIMF GMPHOM 2009 | PRE | PRE (Prestataire STS), NAV (Capitaine — reçu) | `M3:3.07`, `M3:3.08`, `M9:9.05` | gabarit M3 ou M9 ou escale reliée |
| `RECEPTION_FACILITY` | `CLEANING_DOC` | Attestation d'agrément et de capacité de l'installation de réception / Reception facility licence and capacity attestation — L'attestation d'agrément et de capacité disponible de l'installation de réception pour l'escale. | MARPOL ; circulaire OMI MEPC.1/Circ.834/Rev.1 | PRE | PRE (Installation de réception), AGE (Agence — reçu) | `M6:6.02` | gabarit M5 ou M6 |
| `WORKS_CREW` | `WORKS_DOC` | Dossier des intervenants extérieurs — qualifications, certificats, assurances / Outside contractors' file — qualifications, certificates, insurance — Le dossier des intervenants extérieurs : qualifications, certificats et assurances avant les travaux. | Code IGS ; ISGOTT 6e édition, chapitre 9 ; règlement du port (entreprises extérieures) | PRE | PRE (Entreprise intervenante), NAV (Capitaine — reçu) | `M7:7.02` | gabarit M7 |

`REQ:<type>` = la décision sur ce type de demande ; `Mx:n` = la tâche du gabarit. Les actes d'autorisation (`AUTH_*`) sont engendrés par le catalogue des types de demande à rôles décideurs.

## 6.3 `NOR` — Notice de disponibilité / Notice of readiness

Partie émettrice : NAV — Navire / capitaine. Standard : Pratique des chartes-parties — BIMCO Laytime Definitions for Charter Parties 2013 / Charter-party practice — BIMCO Laytime Definitions for Charter Parties 2013. Rôles émetteurs : AGE, NAV. Type de document : `NOR`. Répond à : `M0:23`. Offert : toujours. Orientation : portrait. Objet : La notice de disponibilité remise par le capitaine aux destinataires de la charte-partie ; l'accusé de réception du terminal et de l'affréteur.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / Flag | Vessel.flag | texte | demi |
| Voyage / Voyage | PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Produit / Product | PortCall.product | texte | demi |
| Quantité nominée / Nominated quantity | PortCall.quantity, PortCall.quantity_unit | texte | demi |
| Opération / Operation | PortCall.template_codes (M2 = chargement, sinon déchargement) | texte | demi |

**Section (champs) — Heures / Times**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Arrivée à la limite du port (ATA) / Arrival at the port limit (ATA) | jalon ARRIVAL.declared_at, sinon PortCall.ata | texte | demi |
| Mouillage / Anchored | jalon ANCHORED.declared_at | texte | demi |
| NOR remise le / NOR tendered on | jalon NOR_TENDERED.declared_at, sinon PortCall.nor_at | texte | demi |
| Remise par / Tendered by | jalon NOR_TENDERED.emitter_label | texte | demi |
| Destinataires / Addressed to | CallParty TER et COM actives (Organization.name) | texte | pleine |

**Section (texte) — Déclaration / Statement**

> Je soussigné, capitaine du navire ci-dessus, vous informe que le navire est arrivé au port et se trouve, à tous égards, prêt à commencer les opérations de déchargement conformément aux termes de la charte-partie.
>
> *I, the undersigned master of the above vessel, hereby give notice that the vessel has arrived at the port and is in all respects ready to commence discharge in accordance with the terms of the charter-party.*

> Le temps de planche court conformément à la charte-partie. Heure de réception et observations du destinataire ci-dessous.
>
> *Laytime counts in accordance with the charter-party. Time of receipt and the recipient's remarks below.*


**Section (champs) — Accusé de réception / Acknowledgement of receipt**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Reçue le (date, heure) / Received on (date, time) | — (à compléter sur le papier) | date et heure | demi |
| Acceptée / acceptée sous réserve / Accepted / accepted under reserve | — (à compléter sur le papier) | liste : acceptée · acceptée sous réserve · refusée · reçue, sans acceptation | demi |
| Observations / Remarks | — (à compléter sur le papier) | texte | pleine |

**Signatures** : NAV — Capitaine / Master · TER — Terminal — réception / Terminal — receipt · COM — Affréteur / réceptionnaire / Charterer / receiver

## 6.4 `TIME_SHEET` — Time sheet / Time sheet

Partie émettrice : AGE — Agence maritime. Standard : Structure des time sheets des terminaux (analyse des surestaries) — BIMCO Laytime Definitions for Charter Parties 2013 / Structure of the terminal vessel time sheets (demurrage analysis) — BIMCO Laytime Definitions for Charter Parties 2013. Rôles émetteurs : AGE, NAV, TER. Type de document : `TIME_SHEET`. Répond à : `M0:37`. Offert : toujours. Orientation : paysage. Objet : Le time sheet de l'escale lu par toutes les parties : activités standard, arrêts et retards comptés, quantités et performance, récapitulatif des temps.

Saisie au registre depuis la page du formulaire : un événement (jalon).

**Section (champs) — A · Informations générales / A · General information**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name | texte | demi |
| Pavillon / Flag | Vessel.flag | texte | demi |
| Numéro OMI / IMO number | Vessel.imo | texte | demi |
| Poste / Berth | PortCall.berth ou CallStage.berth_kind | texte | demi |
| Fin de traversée (E.O.S.P.) / E.O. sea passage | jalon ARRIVAL.declared_at, sinon PortCall.ata | texte | demi |
| NOR remise / N.O.R. tendered | jalon NOR_TENDERED.declared_at | texte | demi |
| NOR reçue / N.O.R. received | contresignature TER du jalon NOR_TENDERED (MilestoneSignature.at) | texte | demi |
| Négociant (trader) / Trader | CallParty COM (kind TRADER / CHARTERER / SHIPPER / RECEIVER) | texte | demi |
| Agent / Agent | PortCall.agency | texte | demi |
| Inspecteur / Surveyor | CallParty INS active | texte | demi |
| Subrécargue / Supercargo | CallParty COM (kind SUPERCARGO / SUPERINTENDENT) | texte | demi |
| Déplacement (t) / Displacement (t) | — (à compléter sur le papier) | nombre | demi |
| Tirant d'eau à l'arrivée (m) / Draft — arrival (m) | — (à compléter sur le papier) | nombre | demi |
| Tirant d'eau au départ (m) / Draft — departure (m) | — (à compléter sur le papier) | nombre | demi |
| Produit 1 / Product 1 | Measurement.product, sinon PortCall.product | texte | demi |
| Produit 2 / Product 2 | Measurement.product | texte | demi |
| Produit 3 / Product 3 | Measurement.product | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |
| Port en lourd (t) / Deadweight (t) | Vessel.dwt | texte | demi |
| Temps de pompage prévu (h) / Planned pump time (h) | PortCall.planned_pump_hours | texte | demi |
| Référence du lot / Batch reference | PortCall.batch_reference | texte | demi |

**Section (tableau `activities`) — B · Activités standard / B · Standard activities**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| N° / No. (`n`) | nombre — calcul `add(ifblank(prev.n, 0), 1)` (toutes les lignes) | — |
| Du / From (`start`) | date et heure | — |
| Au / To (`end`) | date et heure | — |
| Durée / Elapsed (`elapsed`) | durée h:mm — calcul `elapsed(start, end)` | — |
| Opération / Operation | liste ouverte (18 suggestions) | — |
| Observations / Comments / remarks | texte | — |

Lignes préremplies : jalons du registre (declared_at, emitter_label) et contresignatures ; durée = au − du, calculée pour les lignes ajoutées ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre) ; pied fixe : Temps total à quai / Total time alongside · ALL_FAST → LAST_LINE.

Note de section : Les activités standard viennent du registre. Une activité ajoutée par l'émetteur (inspection, échantillonnage, attente…) prend la suite, numérotée et sa durée calculée ; elle est marquée sur le document comme absente du registre. / The standard activities come from the registry. An activity added by the issuer (inspection, sampling, waiting…) follows them, numbered and its duration computed; the document marks it as absent from the registry.

**Section (tableau `stops`) — C · Activités non standard et arrêts / C · Non-standard activities and stoppages**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| N° / No. (`n`) | nombre — calcul `add(ifblank(prev.n, 0), 1)` (toutes les lignes) | — |
| Du / From (`start`) | date et heure | — |
| Au / To (`end`) | date et heure | — |
| Durée / Elapsed (`elapsed`) | durée h:mm — calcul `elapsed(start, end)` | total |
| Retard compté / Delay counted (`counted`) | durée h:mm | total |
| Imputable à / Attributable to (`side`) | liste : navire · terre · tiers · météo | — |
| Description / Description | liste ouverte (17 suggestions) | — |

Lignes préremplies : reports.interruptions : jalons INTERRUPTION_START/END, InterruptionCause.attributable_to ; retard compté = durée des interruptions à cause établie contradictoirement ; durée et totaux calculés ; lignes vierges ajoutées : 2 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre) ; ordre d'impression : colonne « Du ».

Note de section : Le retard compté est pré-rempli pour les interruptions dont la cause est établie contradictoirement ; une interruption contestée ou tacite est laissée à l'appréciation des signataires. Les lignes suivent l'ordre des heures ; la durée et les totaux sont calculés. / The delay counted is pre-filled for the stoppages whose cause is established contradictorily; a contested or tacit stoppage is left to the signatories. The rows follow the order of the times; the duration and the totals are computed.

**Section (tableau) — D · Quantités et performance / D · Quantities and performance**

Colonnes : Produit / Product · Quantité B/L / B/L quantity · Quantité bord / Ship quantity · Quantité terre / Shore quantity · Débit moyen / Average rate · Débit requis / Required rate · Pression moyenne / Average pressure.

Lignes préremplies : Measurement BL / FINAL (valeurs bord et terre), débit moyen = quantité terre ÷ temps net, débit requis = quantité ÷ temps de pompage prévu, pression = journal de pompage ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — E · Récapitulatif des temps / E · Time summary**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Début de l'opération / Operation started (`t0`) | PortCall.t0 | date et heure | demi |
| Fin de l'opération / Operation completed (`t1`) | PortCall.t1 | date et heure | demi |
| Temps total à quai / Total time alongside | ALL_FAST → LAST_LINE | texte | demi |
| Total des retards comptés (h) / Total delays counted (h) (`counted`) | section C : somme des retards comptés | nombre — calcul `ifblank(hours(sum(stops.counted)), 0)` | demi |
| dont imputables à terre (h) / of which attributable to shore (h) | section C : retards comptés imputables à terre | nombre — calcul `ifblank(hours(sumif(stops.counted, stops.side, 'SHORE')), 0)` | demi |
| Temps net d'opération (h) / Total net operating time (h) | (fin − début de l'opération) − retards comptés | nombre — calcul `sub(hours(elapsed(t0, t1)), counted)` | demi |
| Temps de pompage prévu (h) / Planned pump time (h) | PortCall.planned_pump_hours | texte | demi |
| Attente en rade / Waiting at anchorage | reports.time_sheet : ATB − ATA | texte | demi |
| Validité de l'annonce (facturation) / Validity of the announcement (billing) | PortCall.validity_days, created_at, valid_until | texte | demi |
| Dépassement de la validité (h) / Overrun of the validity (h) | PortCall.billing_basis() | texte | demi |
| Temps de planche utilisé — selon charte-partie / Laytime used — per charter-party | — (à compléter sur le papier) | texte | demi |

Note de section : Le décompte du temps de planche et des surestaries suit la charte-partie et les BIMCO Laytime Definitions for Charter Parties 2013 ; la plateforme fournit les heures contradictoires, jamais le décompte. / Laytime and demurrage follow the charter-party and the BIMCO Laytime Definitions for Charter Parties 2013; the platform supplies the contradictory times, never the count.

**Section (champs) — F · Exclusions, commentaires et remarques / F · Exclusions, comments and remarks**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Ce time sheet n'inclut pas / This time sheet does not include | — (à compléter sur le papier) | texte | pleine |
| Commentaires et remarques / Comments and remarks | — (à compléter sur le papier) | texte | pleine |

**Signatures** : NAV — Pour le navire / For ship · INS — Pour l'inspecteur / For surveyor · AGE — Pour l'agent / For agent · TER — Pour le terminal / For shore

## 6.5 `PUMPING_LOG` — Journal de pompage / Pumping log

Partie émettrice : TER — Terminal / dépôt. Standard : Structure des journaux de pompage des terminaux ; ISGOTT, 6e édition (surveillance du transfert) / Structure of the terminal pumping logs; ISGOTT, 6th edition (monitoring of the transfer). Rôles émetteurs : NAV, TER. Type de document : `PUMPING_LOG`. Répond à : `M1:1.11`, `M2:2.11`. Offert : toujours. Orientation : paysage. Objet : Le journal de pompage tenu par le navire et par le terminal, relevé par relevé, avec l'écart terre − bord et le seuil d'arrêt pour investigation.

Saisie au registre depuis la page du formulaire : un relevé de pompage.

**Section (champs) — Feuille Terre — bac récepteur / livreur / Sheet Shore — receiving / delivering tank**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Citerne / bac / Tank | PumpingLogSheet.tank | texte | demi |
| Produit / Product | PumpingLogSheet.product | texte | demi |
| Niveau de départ (mm) / Start dip (mm) (`start_dip`) | PumpingLogSheet.start_level_mm | nombre | demi |
| Niveau d'arrêt prévu (mm) / Expected stop dip (mm) | PumpingLogSheet.expected_stop_level_mm | nombre | demi |
| Quantité par mètre (m³/m) / Quantity per metre (m³/m) (`m3_per_m`) | PumpingLogSheet.m3_per_metre | nombre | demi |
| Densité (t/m³) / Density (t/m³) (`density`) | PumpingLogSheet.density | nombre | demi |
| VCF / VCF (`vcf`) | PumpingLogSheet.vcf | nombre | demi |
| Tonnes par mètre / Tons per metre | m³/m × densité × VCF | nombre — calcul `mul(m3_per_m, density, ifblank(vcf, 1))` | demi |
| Quantité prévue (m³) / Planned quantity (m³) (`planned_m3`) | PumpingLogSheet.planned_quantity_m3 | nombre | demi |
| Quantité prévue (t) / Planned quantity (t) (`planned_t`) | PumpingLogSheet.planned_quantity_mt, sinon m³ × densité × VCF | nombre — calcul `mul(planned_m3, density, ifblank(vcf, 1))` (saisie possible) | demi |
| Débit / pression attendus / Expected rate / pressure | PumpingLogSheet.expected_rate_m3h, expected_pressure_bar | texte | demi |
| Début / fin estimés / Estimated start / completion | PumpingLogSheet.estimated_start, estimated_completion | texte | demi |
| Niveau d'arrêt réel (mm) / volume final (m³) / Actual stop dip (mm) / final volume (m³) | PumpingLogSheet.actual_stop_level_mm, final_volume_m3 | texte | demi |
| Ouverte par / Opened by | PumpingLogSheet.opened_label | texte | demi |

**Section (champs) — Feuille Bord — citernes / Sheet Ship — cargo tanks**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Citerne / bac / Tank | PumpingLogSheet.tank | texte | demi |
| Produit / Product | PumpingLogSheet.product | texte | demi |
| Niveau de départ (mm) / Start dip (mm) | PumpingLogSheet.start_level_mm | nombre | demi |
| Niveau d'arrêt prévu (mm) / Expected stop dip (mm) | PumpingLogSheet.expected_stop_level_mm | nombre | demi |
| Quantité par mètre (m³/m) / Quantity per metre (m³/m) | PumpingLogSheet.m3_per_metre | nombre | demi |
| Densité (t/m³) / Density (t/m³) | PumpingLogSheet.density | nombre | demi |
| VCF / VCF | PumpingLogSheet.vcf | nombre | demi |
| Tonnes par mètre / Tons per metre | m³/m × densité × VCF | nombre | demi |
| Quantité prévue (m³) / Planned quantity (m³) | PumpingLogSheet.planned_quantity_m3 | nombre | demi |
| Quantité prévue (t) / Planned quantity (t) | PumpingLogSheet.planned_quantity_mt, sinon m³ × densité × VCF | nombre | demi |
| Débit / pression attendus / Expected rate / pressure | PumpingLogSheet.expected_rate_m3h, expected_pressure_bar | texte | demi |
| Début / fin estimés / Estimated start / completion | PumpingLogSheet.estimated_start, estimated_completion | texte | demi |
| Niveau d'arrêt réel (mm) / volume final (m³) / Actual stop dip (mm) / final volume (m³) | PumpingLogSheet.actual_stop_level_mm, final_volume_m3 | texte | demi |
| Ouverte par / Opened by | PumpingLogSheet.opened_label | texte | demi |

**Section (tableau `readings`) — Relevés horaires — bord et terre / Hourly readings — ship and shore**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Heure / Time (`at`) | date et heure (jj/mm hh:mm) | — |
| Pression terre (bar) / Shore pressure (bar) (`shore_p`) | nombre | moyenne |
| Niveau terre (mm) / Shore dip (mm) (`shore_dip`) | nombre | — |
| Reçu / livré terre (m³) / Shore moved (m³) (`shore_moved`) | nombre — calcul `ifblank(mul(div(abs(sub(shore_dip, ifblank(above.shore_dip, start_dip))), 1000), m3_per_m), sub(shore_cum, above.shore_cum))` (saisie possible) | — |
| Cumul terre (m³) / Shore cumulated (m³) (`shore_cum`) | nombre — calcul `add(ifblank(above.shore_cum, 0), shore_moved)` (saisie possible) | dernière valeur |
| Cumul terre (t) / Shore cumulated (t) (`shore_cum_t`) | nombre — calcul `mul(shore_cum, density, ifblank(vcf, 1))` (saisie possible) | dernière valeur |
| Débit terre (m³/h) / Shore rate (m³/h) (`shore_rate`) | nombre — calcul `div(shore_moved, hours(elapsed(above.shore_cum.at, at)))` (saisie possible) | moyenne |
| Livré / reçu bord (m³) / Ship moved (m³) (`ship_moved`) | nombre — calcul `sub(ship_cum, above.ship_cum)` (saisie possible) | — |
| Cumul bord (m³) / Ship cumulated (m³) (`ship_cum`) | nombre — calcul `add(ifblank(above.ship_cum, 0), ship_moved)` (saisie possible) | dernière valeur |
| Écart (m³) / Deviation (m³) (`dev`) | nombre — calcul `sub(ifsame(above.shore_cum.at, above.ship_cum.at, shore_moved), ship_moved)` | — |
| Écart horaire (%) / Hourly deviation (%) | nombre — calcul `pct(ifsame(above.shore_cum.at, above.ship_cum.at, shore_moved), ship_moved)` | — |
| Écart cumulé (%) / Cumulated deviation (%) | nombre — calcul `pct(shore_cum, ship_cum)` | — |
| Observations / Remarks | texte | — |

Lignes préremplies : PumpingLogEntry des deux côtés appariés par heure (measurements.compare_sides) ; écart = terre − bord ; sur les lignes ajoutées : quantité terre = (niveau − niveau précédent) ÷ 1000 × m³ par mètre de la feuille terre, sinon cumul − cumul du relevé précédent du même bord ; cumul = cumul précédent + quantité ; tonnes = m³ × densité × VCF ; débit = quantité ÷ temps écoulé depuis ce relevé ; écart horaire non calculé quand les deux bords ont pris leur relevé précédent sur des lignes différentes, écart cumulé toujours ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre) ; ordre d'impression : colonne « Heure ».

Note de section : Arrêter le transfert pour investigation si l'écart dépasse 0.300 % (pratique des terminaux, tolérance du port) ; la plateforme signale (!), ne tranche pas. Sur une ligne ajoutée, saisir l'heure et le niveau du bac — ou les cumuls : la quantité reçue ou livrée, le cumul en m³ et en tonnes et le débit sont calculés avec le barème, la densité et le VCF de la feuille terre, depuis le relevé précédent du même bord ; une valeur saisie l'emporte. L'écart horaire ne compare pas des quantités de périodes différentes : quand les deux bords n'ont pas pris ensemble leur relevé précédent — après un relevé manqué —, il reste vide, et l'écart cumulé seul est comparé. / Stop the transfer for investigation if the deviation exceeds 0.300% (terminal practice, the port's tolerance); the platform flags (!), never decides. On an added row, type the time and the dip of the tank — or the cumulated quantities: the quantity received or delivered, the cumulated m³ and tonnes and the rate are computed with the calibration, the density and the VCF of the shore sheet, since the previous reading of the same side; a typed value wins. The hourly deviation does not compare quantities of different periods: when the two sides did not take their previous readings together — after a skipped reading — it stays empty, and the cumulated deviation alone is compared.

**Section (champs) — Totaux / Totals**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Cumul terre (m³) / Shore cumulated (m³) (`shore_total`) | dernier relevé terre (registre et lignes ajoutées) | nombre — calcul `last(readings.shore_cum)` | demi |
| Cumul terre (t) / Shore cumulated (t) (`shore_total_t`) | dernier relevé terre | nombre — calcul `last(readings.shore_cum_t)` | demi |
| Cumul bord (m³) / Ship cumulated (m³) (`ship_total`) | dernier relevé bord (registre et lignes ajoutées) | nombre — calcul `last(readings.ship_cum)` | demi |
| Écart cumulé terre − bord (m³) / Cumulated deviation shore − ship (m³) | cumul terre − cumul bord, au dernier relevé pris par les deux bords | nombre — calcul `sub(lastwhere(readings.shore_cum, readings.ship_cum), lastwhere(readings.ship_cum, readings.shore_cum))` | demi |
| Écart cumulé (%) / Cumulated deviation (%) | (cumul terre − cumul bord) ÷ cumul bord, au dernier relevé pris par les deux bords | nombre — calcul `pct(lastwhere(readings.shore_cum, readings.ship_cum), lastwhere(readings.ship_cum, readings.shore_cum))` | demi |
| Écart cumulé relevé à / Cumulated deviation read at | heure du dernier relevé pris par les deux bords | date et heure — calcul `lastwhere(readings.at, readings.shore_cum, readings.ship_cum)` | demi |
| Reste à transférer (m³) / Remaining to transfer (m³) (`remaining_m3`) | quantité prévue de la feuille terre − cumul terre | nombre — calcul `sub(planned_m3, shore_total)` | demi |
| Reste à transférer (t) / Remaining to transfer (t) | quantité prévue (t) − cumul terre (t) | nombre — calcul `sub(planned_t, shore_total_t)` | demi |
| Durée du pompage relevé / Duration of the pumping logged | dernier relevé − premier relevé | durée h:mm — calcul `elapsed(first(readings.at), last(readings.at))` | demi |
| Débit moyen terre (m³/h) / Average shore rate (m³/h) (`shore_rate_avg`) | moyenne des débits terre des relevés (registre et lignes ajoutées) | nombre — calcul `avg(readings.shore_rate)` | demi |
| Fin estimée au débit moyen / Estimated completion at the average rate | dernier relevé terre + reste à transférer ÷ débit moyen terre | date et heure — calcul `after(lastwhere(readings.at, readings.shore_cum), div(remaining_m3, shore_rate_avg))` | demi |
| Pression moyenne terre (bar) / Average shore pressure (bar) | moyenne des pressions terre des relevés (registre et lignes ajoutées) | nombre — calcul `avg(readings.shore_p)` | demi |
| Pression moyenne bord (bar) / Average ship pressure (bar) | moyenne des relevés bord du registre | texte | demi |
| Débit moyen bord (m³/h) / Average ship rate (m³/h) | moyenne des relevés bord du registre | texte | demi |

Note de section : L'écart cumulé compare les cumuls du dernier relevé que les deux bords ont pris à la même heure — pas le dernier de chacun : un relevé de la terre seule, une heure après celui du bord, ferait passer l'heure pompée pour un écart. Les moyennes de la terre sont celles des lignes du document, relevés du registre et lignes ajoutées ; celles du bord, qui n'a pas de colonne de pression ni de débit ici, viennent du registre. Le reste à transférer et la fin estimée supposent la quantité prévue de la feuille terre ; la fin estimée prolonge le débit moyen des relevés — une estimation, jamais un engagement. / The cumulated deviation compares the cumulated quantities of the last reading both sides took at the same hour — not the last of each: a reading of the shore alone, an hour after the ship's, would show the hour pumped as a deviation. The averages of the shore are those of the rows of the document, readings of the registry and rows added; those of the ship, which has no column for pressure or rate here, come from the registry. The remaining quantity and the estimated completion need the planned quantity of the shore sheet; the estimated completion extends the average rate of the readings — an estimate, never a commitment.

**Signatures** : TER — Pour le terminal / For shore · NAV — Pour le navire / For ship · INS — Pour l'inspecteur / For surveyor

## 6.6 `SSSCL` — Liste de contrôle navire / terre / Ship/shore safety checklist

Partie émettrice : TER — Terminal / dépôt. Standard : Structure de l'ISGOTT, 6e édition (OCIMF / ICS / IAPH), chapitre 25 / Structure of ISGOTT, 6th edition (OCIMF / ICS / IAPH), chapter 25. Rôles émetteurs : NAV, TER. Type de document : `SSSCL`. Répond à : `M0:28`. Offert : toujours. Orientation : portrait. Objet : La liste de contrôle navire/terre signée conjointement avant le transfert et répétée pendant.

**Section (champs) — Identification / Identification**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Poste / Berth | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Produit / Product | PortCall.product | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |
| Date et heure d'arrivée au poste (ATB) / Date and time of berthing (ATB) | PortCall.atb | texte | demi |
| Terminal / Terminal | CallParty TER active (Organization.name) | texte | demi |
| Liste de contrôle en ligne / On-line checklist | SafetyChecklist.version, status, signed_at | texte | demi |
| Intervalle des vérifications répétées (h) / Interval of the repetitive checks (h) | SafetyChecklist.repeat_interval_h | texte | demi |

**Section (liste de contrôle) — Partie 1A — Navire : vérifications avant l'arrivée / Part 1A — Tanker: checks pre-arrival**

Colonnes à cocher : Navire / Ship ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| 1A.1 — Système de gaz inerte en service ; teneur en oxygène des citernes à cargaison inférieure à 8 % en volume / Inert gas system in service; cargo tank oxygen content below 8% by volume |
| 1A.2 — Pression positive des citernes maintenue ; dispositifs de pression / dépression et de dégagement vérifiés / Positive tank pressure maintained; pressure/vacuum and venting devices checked |
| 1A.3 — Plan de chargement ou de déchargement et de ballastage établi, à bord, et transmis au terminal / Loading or discharge and ballast plan prepared, on board and sent to the terminal |
| 1A.4 — Équipage informé des limites du poste (vent, houle, courant, tirant d'eau) et des conditions d'arrêt / Crew briefed on the berth limits (wind, swell, current, draft) and on the stop conditions |
| 1A.5 — Dispositifs d'amarrage, treuils et remorques de secours vérifiés et prêts / Mooring equipment, winches and emergency towing-off pennants checked and ready |

**Section (liste de contrôle) — Partie 1B — Terminal : vérifications avant l'arrivée / Part 1B — Terminal: checks pre-arrival**

Colonnes à cocher : Terre / Shore ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| 1B.1 — Poste, défenses, bras ou flexibles, dispositifs d'accès et éclairage prêts et contrôlés / Berth, fenders, arms or hoses, means of access and lighting ready and checked |
| 1B.2 — Bacs, lignes et vannes alignés conformément au plan ; creux ou disponibilité du produit vérifiés / Shore tanks, lines and valves lined up per plan; ullage or product availability checked |
| 1B.3 — Prévisions météo et marée compatibles avec les limites du poste pendant la durée prévue de l'opération / Weather and tide forecasts within the berth limits for the planned duration of the operation |
| 1B.4 — Personnel de permanence désigné, informé, joignable ; moyens de communication essayés / Duty personnel assigned, briefed and reachable; communication means tested |

**Section (liste de contrôle) — Partie 2 — Navire : vérifications après l'amarrage / Part 2 — Tanker: checks after mooring**

Colonnes à cocher : Navire / Ship ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| 2.1 — Amarres tenues et surveillées ; treuils en frein ; remorques de secours en place aux deux extrémités (R) / Moorings tended and monitored; winches on brakes; emergency towing-off pennants rigged fore and aft |
| 2.2 — Moyen d'accès sûr, éclairé et surveillé ; filet de sécurité en place (R) / Safe, lit and watched means of access; safety net rigged |
| 2.3 — Dalots et évacuations obturés ; plateaux de rétention du collecteur vides et en place (R) / Scuppers and drains plugged; manifold drip trays empty and in place |
| 2.4 — Ouvertures de citernes fermées ; dégagement des citernes conforme au plan convenu (R) / Tank openings closed; tank venting as agreed in the plan |
| 2.5 — Portes et hublots des emménagements fermés ; ventilation en surpression ou conforme (R) / Accommodation doors and ports closed; ventilation on positive pressure or as required |
| 2.6 — Matériel incendie prêt et paré ; manches pressurisées et lances disposées au collecteur (R) / Fire-fighting equipment ready for immediate use; pressurised hoses and nozzles laid at the manifold |
| 2.7 — Moyens antipollution et plan d'urgence prêts ; sources d'ignition contrôlées, interdiction de fumer affichée (R) / Spill response equipment and emergency plan ready; ignition sources controlled, no-smoking notices posted |
| 2.8 — Pompes à cargaison, vannes du collecteur et système de mesure des citernes vérifiés ; collecteurs non utilisés obturés / Cargo pumps, manifold valves and tank gauging system checked; unused manifolds blanked |
| 2.9 — Veille suffisante et effectif à bord pendant toute la durée de l'opération (R) / Adequate watch and crew on board throughout the operation |
| 2.10 — Moyens de propulsion, barre et machine disponibles pour un appareillage d'urgence selon l'accord / Propulsion, steering and engines available for emergency departure as agreed |

Note de section : (R) : point répété pendant les opérations à l'intervalle convenu / (R): repeated during the operations at the agreed interval

**Section (liste de contrôle) — Partie 3 — Terminal : vérifications après l'amarrage / Part 3 — Terminal: checks after mooring**

Colonnes à cocher : Terre / Shore ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| 3.1 — Défenses en place et en bon état ; crochets à échappement et moyens d'amarrage du quai opérationnels / Fenders in place and in good order; quick-release hooks and berth mooring means operational |
| 3.2 — Bras ou flexibles adaptés au collecteur, supportés, dans leur enveloppe de mouvement ; joints et boulonnage vérifiés / Arms or hoses suited to the manifold, supported, within their operating envelope; gaskets and bolting checked |
| 3.3 — Joint isolant ou câble de mise à la masse conforme à la procédure convenue / Insulating flange or bonding cable per the agreed procedure |
| 3.4 — Matériel incendie et antipollution du terminal prêt ; accès des secours dégagé (R) / Terminal fire-fighting and spill response equipment ready; emergency access clear |
| 3.5 — Dispositif d'arrêt d'urgence (ESD) du terminal armé ; temps de fermeture des vannes connu / Terminal emergency shutdown (ESD) armed; valve closure time known |
| 3.6 — Accès au quai contrôlé ; sources d'ignition et véhicules non autorisés exclus de la zone (R) / Berth access controlled; ignition sources and unauthorised vehicles kept out of the area |
| 3.7 — Éclairage du poste et des cheminements suffisant pour l'opération de nuit (R) / Berth and walkway lighting sufficient for night operations |

Note de section : (R) : point répété pendant les opérations à l'intervalle convenu / (R): repeated during the operations at the agreed interval

**Section (liste de contrôle) — Partie 4 — Navire et terminal : vérifications avant le transfert / Part 4 — Tanker and terminal: pre-transfer checks**

Colonnes à cocher : Navire / Ship · Terre / Shore ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| 4.1 — Système de communication principal et de secours convenu et essayé ; langue de travail convenue (R) / Primary and backup communication system agreed and tested; working language agreed |
| 4.2 — Signaux et procédure d'arrêt d'urgence convenus ; essai d'arrêt d'urgence consigné / Emergency stop signals and procedure agreed; emergency shutdown test recorded |
| 4.3 — Collecteurs, flexibles ou bras raccordés, étanches, et vérifiés sous pression avant le démarrage / Manifolds, hoses or arms connected, tight and pressure-checked before starting |
| 4.4 — Alignement des vannes bord et terre vérifié de part et d'autre ; lignes non utilisées isolées / Ship and shore valve line-up checked on both sides; unused lines isolated |
| 4.5 — Débits de démarrage, de régime et de fin, pression maximale et séquence de citernes convenus (partie 5A) / Start, full and topping-off rates, maximum pressure and tank sequence agreed (part 5A) |
| 4.6 — Surveillance convenue des citernes et des bacs ; jaugeage et échantillonnage convenus avec l'inspecteur / Agreed monitoring of tanks and shore tanks; gauging and sampling agreed with the surveyor |
| 4.7 — Conditions météo et limites d'interruption convenues ; procédure de déconnexion d'urgence connue des deux côtés (R) / Weather conditions and stop limits agreed; emergency disconnection procedure known on both sides |
| 4.8 — Personnes responsables de permanence désignées des deux côtés, noms et moyens de contact échangés (R) / Responsible persons on duty named on both sides, names and contact means exchanged |

Note de section : (R) : point répété pendant les opérations à l'intervalle convenu / (R): repeated during the operations at the agreed interval

**Section (champs) — Partie 5A — Accords écrits de la réunion pré-transfert / Part 5A — Written agreements of the pre-transfer conference**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Débit initial / maximal / de fin (m³/h) / Initial / maximum / topping-off rate (m³/h) | SafetyCheckAnswer.value (point 5A.1) | texte | demi |
| Pression maximale au collecteur (bar) / Maximum manifold pressure (bar) | SafetyCheckAnswer.value (point 5A.2) | texte | demi |
| Température maximale du produit (°C) / Maximum product temperature (°C) | SafetyCheckAnswer.value (point 5A.3) | texte | demi |
| Temps de fermeture des vannes bord / terre (s) / Ship / shore valve closure time (s) | SafetyCheckAnswer.value (point 5A.4) | texte | pleine |
| Séquence des citernes et des bacs ; échantillonnage et jaugeage / Tank and shore tank sequence; sampling and gauging | SafetyCheckAnswer.value (point 5A.5) | texte | pleine |
| Limites d'interruption : vent (nd), houle (m), foudre, visibilité / Stop limits: wind (kn), swell (m), lightning, visibility | SafetyCheckAnswer.value (point 5A.6) | texte | pleine |
| Canal VHF principal / de secours ; langue / Primary / backup VHF channel; language | SafetyCheckAnswer.value (point 5A.7) | texte | pleine |
| Intervalle des vérifications répétées (h) / Interval of the repetitive checks (h) | SafetyCheckAnswer.value (point 5A.8) | texte | pleine |

**Section (liste de contrôle) — Partie 6 — Vérifications répétées pendant et après le transfert / Part 6 — Repetitive checks during and after the transfer**

Colonnes à cocher : Navire / Ship · Terre / Shore ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| 6.1 — Amarres, flexibles ou bras, pression au collecteur et débit vérifiés dans les limites convenues (R) / Moorings, hoses or arms, manifold pressure and rate checked within the agreed limits |
| 6.2 — Communication et veille maintenues des deux côtés ; conditions météo dans les limites (R) / Communication and watch maintained on both sides; weather within limits |
| 6.3 — Ballastage conforme au plan ; tirant d'eau, assiette, gîte et francs-bords surveillés (R) / Ballast per plan; draft, trim, list and freeboard monitored |
| 6.4 — Bacs et lignes à terre surveillés ; changement de bac annoncé au navire avant exécution (R) / Shore tanks and lines monitored; shore tank switch announced to the ship before it is made |
| 6.5 — Après transfert : lignes vidangées, collecteurs obturés, quantités constatées contradictoirement / After transfer: lines drained, manifolds blanked, quantities agreed jointly |

Note de section : (R) : point répété pendant les opérations à l'intervalle convenu / (R): repeated during the operations at the agreed interval

**Section (tableau) — Signatures électroniques / Electronic signatures**

Colonnes : Côté / Side · Signataire / Signed by · Heure (UTC) / Time (UTC) · Sceau / Seal.

Lignes préremplies : SafetyChecklistSignature ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (texte) — Déclaration / Declaration**

> Nous, soussignés, avons vérifié ensemble, point par point, les éléments de cette liste, et nous nous sommes assurés que les réponses sont, à notre connaissance, exactes. Nous avons convenu de répéter les vérifications marquées (R) à l'intervalle indiqué.
>
> *We, the undersigned, have checked the items of this list together, item by item, and have satisfied ourselves that the answers are, to the best of our knowledge, correct. We have agreed to repeat the checks marked (R) at the stated interval.*


Note de section : Les parties suivent la structure de : Structure de l'ISGOTT, 6e édition, chapitre 25 ; les points sont formulés par la plateforme, le terminal applique l'édition dont il dispose. / The parts follow the structure of: Structure of ISGOTT, 6th edition, chapter 25; the items are worded by the platform, the terminal applies its own edition.

**Signatures** : NAV — Pour le navire / For the ship · TER — Pour le terminal / For the terminal

## 6.7 `BLU_CHECKLIST` — Liste de contrôle navire / terre — vrac sec / Ship/shore safety checklist — dry bulk

Partie émettrice : TER — Terminal / dépôt. Standard : Code BLU de l'OMI (résolution A.862(20)), appendice 3 ; Code IMSBC / IMO BLU Code (resolution A.862(20)), appendix 3; IMSBC Code. Rôles émetteurs : NAV, TER. Type de document : `BLU_CHECKLIST`. Répond à : `M0:28`. Offert : toujours. Orientation : portrait. Objet : La liste de contrôle navire/terre du Code BLU, signée avant le chargement ou le déchargement d'un vraquier et répétée pendant.

**Section (champs) — Identification / Identification**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Poste / Berth | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Produit / Product | PortCall.product | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |
| Date et heure d'arrivée au poste (ATB) / Date and time of berthing (ATB) | PortCall.atb | texte | demi |
| Terminal / Terminal | CallParty TER active (Organization.name) | texte | demi |
| Liste de contrôle en ligne / On-line checklist | SafetyChecklist.version, status, signed_at | texte | demi |
| Intervalle des vérifications répétées (h) / Interval of the repetitive checks (h) | SafetyChecklist.repeat_interval_h | texte | demi |

**Section (liste de contrôle) — Partie 1 — Navire : vérifications avant les opérations / Part 1 — Ship: checks before the operations**

Colonnes à cocher : Navire / Ship ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| 1.1 — Tirant d'eau et tirant d'air du navire compatibles avec le poste et la profondeur disponible / Draft and air draft of the ship within the berth's depth and clearance |
| 1.2 — Amarres tenues et adaptées aux conditions locales ; surveillance prévue pendant l'opération (R) / Moorings holding and suited to the local conditions; watch planned during the operations |
| 1.3 — Plan de chargement ou de déchargement établi, calculé pour la stabilité et les contraintes, remis au terminal / Loading or unloading plan prepared, checked for stability and stresses, handed to the terminal |
| 1.4 — Cales inspectées, prêtes et acceptées ; panneaux manœuvrables ; cales interdites identifiées / Holds inspected, ready and accepted; hatch covers operable; holds not to be worked identified |
| 1.5 — Déballastage ou ballastage planifié au rythme de la cadence convenue ; pompes et vannes essayées / Deballasting or ballasting planned at the agreed rate; pumps and valves tested |
| 1.6 — Déclaration de cargaison du chargeur reçue (Code IMSBC) : groupe, humidité, TML, dangers / Shipper's cargo declaration received (IMSBC Code): group, moisture, TML, hazards |

Note de section : (R) : point répété pendant les opérations à l'intervalle convenu / (R): repeated during the operations at the agreed interval

**Section (liste de contrôle) — Partie 2 — Terminal : vérifications avant les opérations / Part 2 — Terminal: checks before the operations**

Colonnes à cocher : Terre / Shore ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| 2.1 — Profondeur au poste et dégagements des moyens de manutention vérifiés pour le navire annoncé / Depth at the berth and clearances of the handling equipment checked for the vessel announced |
| 2.2 — Moyens de manutention (grues, bennes, trémies, bande, chargeur) contrôlés ; cadence annoncée réalisable / Handling equipment (cranes, grabs, hoppers, belt, shiploader) checked; the announced rate is achievable |
| 2.3 — Aires ou magasins de réception, ou stock à charger, disponibles pour la quantité prévue / Receiving areas or warehouses, or the stock to load, available for the planned quantity |
| 2.4 — Prévisions météo compatibles avec l'opération (vent, pluie pour les cargaisons sensibles, houle) (R) / Weather forecast compatible with the operations (wind, rain for sensitive cargoes, swell) |
| 2.5 — Personnel de permanence désigné et joignable ; moyens de communication navire-terminal essayés / Duty personnel assigned and reachable; ship/terminal communication means tested |

Note de section : (R) : point répété pendant les opérations à l'intervalle convenu / (R): repeated during the operations at the agreed interval

**Section (liste de contrôle) — Partie 3 — Navire et terminal : plan convenu et accords écrits / Part 3 — Ship and terminal: agreed plan and written agreements**

Colonnes à cocher : Navire / Ship · Terre / Shore ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| 3.1 — Séquence de chargement ou de déchargement convenue (cales, quantités par passe, cadence par étape) / Agreed loading or unloading sequence (holds, quantities per pour, rate per step) |
| 3.2 — Cadence maximale et quantité par passe convenues ; signal et délai d'arrêt convenus / Agreed maximum rate and quantity per pour; stop signal and stop time agreed |
| 3.3 — Moyens de communication convenus (canal VHF, téléphone) et langue de travail / Agreed communication means (VHF channel, telephone) and working language |
| 3.4 — Procédure d'urgence convenue : arrêt des opérations, incendie, chute de personne, pollution, mauvais temps / Agreed emergency procedure: stop of the operations, fire, man overboard, pollution, bad weather |
| 3.5 — Accès au navire sûr (passerelle, filet, éclairage) ; zones interdites pendant la manutention signalées (R) / Safe access to the ship (gangway, net, lighting); areas closed during handling marked |
| 3.6 — Nivellement (trimming) convenu ; moyens prévus ; limites de hauteur de chute de la cargaison / Trimming agreed; means provided; limits to the drop height of the cargo |
| 3.7 — Pesée ou comptage convenus : bascule, bande, draft survey ; rapprochement des quantités par cale / Weighing or counting agreed: weighbridge, belt scale, draft survey; reconciliation of the quantities per hold |

Note de section : (R) : point répété pendant les opérations à l'intervalle convenu / (R): repeated during the operations at the agreed interval

**Section (liste de contrôle) — Partie 4 — Vérifications répétées pendant les opérations / Part 4 — Repetitive checks during the operations**

Colonnes à cocher : Navire / Ship ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| 4.1 — Contraintes de coque et stabilité suivies à chaque étape ; déballastage conforme au plan (R) / Hull stresses and stability followed at every step; deballasting as planned |
| 4.2 — Cadence et séquence respectées ; changement de cale annoncé au navire avant exécution (R) / Rate and sequence respected; change of hold announced to the ship before it is made |
| 4.3 — Dommages au navire ou aux installations (chocs de benne, panneaux, hiloires) signalés aussitôt (R) / Damage to the ship or to the facilities (grab strikes, hatch covers, coamings) reported at once |
| 4.4 — Poussières, déversements et résidus maîtrisés ; cales et pont nettoyés avant fermeture (R) / Dust, spillages and residues under control; holds and deck cleaned before closing |

Note de section : (R) : point répété pendant les opérations à l'intervalle convenu / (R): repeated during the operations at the agreed interval

**Section (texte) — Déclaration / Declaration**

> Nous, soussignés, avons vérifié ensemble, point par point, les éléments de cette liste, et nous nous sommes assurés que les réponses sont, à notre connaissance, exactes. Nous avons convenu de répéter les vérifications marquées (R) à l'intervalle indiqué.
>
> *We, the undersigned, have checked the items of this list together, item by item, and have satisfied ourselves that the answers are, to the best of our knowledge, correct. We have agreed to repeat the checks marked (R) at the stated interval.*


Note de section : Les parties suivent la structure de : Code BLU de l'OMI (résolution A.862(20)), appendice 3 ; les points sont formulés par la plateforme, le terminal applique l'édition dont il dispose. / The parts follow the structure of: IMO BLU Code (resolution A.862(20)), appendix 3; the items are worded by the platform, the terminal applies its own edition.

**Signatures** : NAV — Pour le navire / For the ship · TER — Pour le terminal / For the terminal

## 6.8 `CARGO_SAFETY_CHECKLIST` — Liste de contrôle sécurité des opérations de manutention / Cargo operations safety checklist

Partie émettrice : TER — Terminal / dépôt. Standard : Recueil de directives pratiques du BIT « Sécurité et santé dans les ports » ; pratique des terminaux à conteneurs, divers et rouliers / ILO code of practice “Safety and health in ports”; container, general cargo and ro-ro terminal practice. Rôles émetteurs : NAV, TER. Type de document : `CARGO_SAFETY_CHECKLIST`. Répond à : `M0:28`. Offert : toujours. Orientation : portrait. Objet : La liste de contrôle de sécurité des opérations de manutention, signée par le navire et le terminal avant les opérations et répétée pendant.

**Section (champs) — Identification / Identification**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Poste / Berth | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Produit / Product | PortCall.product | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |
| Date et heure d'arrivée au poste (ATB) / Date and time of berthing (ATB) | PortCall.atb | texte | demi |
| Terminal / Terminal | CallParty TER active (Organization.name) | texte | demi |
| Liste de contrôle en ligne / On-line checklist | SafetyChecklist.version, status, signed_at | texte | demi |
| Intervalle des vérifications répétées (h) / Interval of the repetitive checks (h) | SafetyChecklist.repeat_interval_h | texte | demi |

**Section (liste de contrôle) — Partie A — Navire : vérifications avant les opérations / Part A — Ship: checks before the operations**

Colonnes à cocher : Navire / Ship ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| A.1 — Amarres tenues et surveillées ; passerelle ou coupée sûre, filet de sécurité, éclairage de nuit (R) / Moorings holding and watched; gangway or accommodation ladder safe, safety net, lighting at night |
| A.2 — Plan de chargement ou de déchargement, stabilité et saisissage établis et remis au terminal / Loading or discharge plan, stability and lashing prepared and handed to the terminal |
| A.3 — Engins de levage du bord (grues, mâts de charge) certifiés, SWL affichée, essais récents / Ship's lifting gear (cranes, derricks) certified, SWL marked, recent tests |
| A.4 — Panneaux, rampes et portes manœuvrables ; cales, ponts et garages éclairés et ventilés / Hatch covers, ramps and doors operable; holds, decks and garages lit and ventilated |
| A.5 — Marchandises dangereuses déclarées, ségrégées et signalées ; fiches de données disponibles / Dangerous goods declared, segregated and marked; safety data sheets available |

Note de section : (R) : point répété pendant les opérations à l'intervalle convenu / (R): repeated during the operations at the agreed interval

**Section (liste de contrôle) — Partie B — Terminal : vérifications avant les opérations / Part B — Terminal: checks before the operations**

Colonnes à cocher : Terre / Shore ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| B.1 — Moyens de manutention (portiques, grues mobiles, chariots, tracteurs) contrôlés ; SWL compatible avec les colis / Handling equipment (gantries, mobile cranes, forklifts, tractors) checked; SWL compatible with the cargo |
| B.2 — Aires de dépôt, de parc ou de transit disponibles et balisées ; circulation organisée / Storage, parking or transit areas available and marked out; traffic organised |
| B.3 — Équipes désignées, briefées, équipées (EPI) ; personnel d'encadrement joignable / Gangs assigned, briefed and equipped (PPE); supervisors reachable |
| B.4 — Prévisions météo compatibles (vent pour les portiques et les colis volumineux, pluie pour les cargaisons sensibles) (R) / Weather forecast compatible (wind for the gantries and bulky cargo, rain for sensitive cargoes) |
| B.5 — Moyens incendie, premiers secours et accès des secours vérifiés ; alarme et point de rassemblement connus / Firefighting means, first aid and emergency access checked; alarm and muster point known |

Note de section : (R) : point répété pendant les opérations à l'intervalle convenu / (R): repeated during the operations at the agreed interval

**Section (liste de contrôle) — Partie C — Navire et terminal : accords de la réunion préopérationnelle / Part C — Ship and terminal: agreements of the pre-operational meeting**

Colonnes à cocher : Navire / Ship · Terre / Shore ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| C.1 — Séquence des opérations convenue (cales ou baies, ponts, lots) et cadence prévue / Agreed sequence of the operations (holds or bays, decks, lots) and planned rate |
| C.2 — Moyens de communication convenus (VHF, téléphone), langue de travail, signaleurs désignés / Agreed communication means (VHF, telephone), working language, signalmen designated |
| C.3 — Procédure d'urgence convenue : arrêt des opérations, incendie, blessé, chute de colis, pollution / Agreed emergency procedure: stop of the operations, fire, injury, dropped load, pollution |
| C.4 — Zones de manutention interdites au personnel non concerné ; cheminements piétons séparés des engins (R) / Handling areas closed to unconcerned staff; pedestrian routes separated from the vehicles |
| C.5 — Travaux à chaud, fumeurs, espaces clos : interdits ou sous permis pendant les opérations / Hot work, smoking, enclosed spaces: forbidden or under permit during the operations |
| C.6 — Pointage contradictoire convenu : qui compte, où, comment les réserves et dommages sont consignés / Joint tally agreed: who counts, where, how remarks and damage are recorded |

Note de section : (R) : point répété pendant les opérations à l'intervalle convenu / (R): repeated during the operations at the agreed interval

**Section (liste de contrôle) — Partie D — Vérifications répétées pendant les opérations / Part D — Repetitive checks during the operations**

Colonnes à cocher : Navire / Ship ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| D.1 — Stabilité et saisissage suivis ; ballast ajusté ; gîte et assiette maîtrisées (R) / Stability and lashing followed; ballast adjusted; list and trim under control |
| D.2 — Cadence et séquence respectées ; incidents, dommages et conteneurs ou colis endommagés consignés (R) / Rate and sequence respected; incidents, damage and damaged containers or packages recorded |
| D.3 — Accès, éclairage et amarres vérifiés à chaque relève d'équipe (R) / Access, lighting and moorings checked at every change of shift |
| D.4 — Marchandises dangereuses et reefers surveillés (branchement, température, fuites) (R) / Dangerous goods and reefers monitored (connection, temperature, leaks) |

Note de section : (R) : point répété pendant les opérations à l'intervalle convenu / (R): repeated during the operations at the agreed interval

**Section (texte) — Déclaration / Declaration**

> Nous, soussignés, avons vérifié ensemble, point par point, les éléments de cette liste, et nous nous sommes assurés que les réponses sont, à notre connaissance, exactes. Nous avons convenu de répéter les vérifications marquées (R) à l'intervalle indiqué.
>
> *We, the undersigned, have checked the items of this list together, item by item, and have satisfied ourselves that the answers are, to the best of our knowledge, correct. We have agreed to repeat the checks marked (R) at the stated interval.*


Note de section : Les parties suivent la structure de : Recueil de directives pratiques du BIT « Sécurité et santé dans les ports » ; pratique des terminaux ; les points sont formulés par la plateforme, le terminal applique l'édition dont il dispose. / The parts follow the structure of: ILO code of practice “Safety and health in ports”; terminal practice; the items are worded by the platform, the terminal applies its own edition.

**Signatures** : NAV — Pour le navire / For the ship · TER — Pour le terminal / For the terminal

## 6.9 `PRE_TRANSFER` — Accord de transfert — réunion pré-transfert / Transfer agreement — pre-transfer meeting

Partie émettrice : TER — Terminal / dépôt. Standard : ISGOTT, 6e édition, réunion pré-transfert et accords écrits / ISGOTT, 6th edition, pre-transfer meeting and written agreements. Rôles émetteurs : NAV, TER. Type de document : `PRE_TRANSFER_MINUTES`. Répond à : `M0:27`. Offert : toujours. Orientation : portrait. Objet : Le compte rendu de la réunion pré-transfert : paramètres, communication, urgence, accord écrit.

**Section (champs) — Réunion / Meeting**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Terminal / Terminal | CallParty TER active (Organization.name) | texte | demi |
| Poste / Berth | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Date et heure / Date and time | — (à compléter sur le papier) | texte | demi |
| Produit / Product | PortCall.product | texte | demi |
| Quantité / Quantity | PortCall.quantity, PortCall.quantity_unit | texte | demi |
| Participants (nom, fonction) / Attendees (name, capacity) | — (à compléter sur le papier) | texte | pleine |

**Section (champs) — Paramètres de transfert convenus / Agreed transfer parameters**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Débit initial (m³/h) / Initial rate (m³/h) | — (à compléter sur le papier) | texte | demi |
| Débit maximal (m³/h) / Maximum rate (m³/h) | — (à compléter sur le papier) | texte | demi |
| Débit de fin / topping-off (m³/h) / Topping-off rate (m³/h) | — (à compléter sur le papier) | texte | demi |
| Pression maximale au collecteur (bar) / Maximum manifold pressure (bar) | — (à compléter sur le papier) | texte | demi |
| Température maximale (°C) / Maximum temperature (°C) | — (à compléter sur le papier) | texte | demi |
| Nombre de lignes / bras / Number of lines / arms | — (à compléter sur le papier) | texte | demi |
| Séquence des citernes bord / Ship tank sequence | — (à compléter sur le papier) | texte | pleine |
| Séquence des bacs terre / Shore tank sequence | — (à compléter sur le papier) | texte | pleine |
| Ballastage / déballastage simultané / Simultaneous ballast operations | — (à compléter sur le papier) | texte | demi |
| Échantillonnage (points, moments) / Sampling (points, times) | — (à compléter sur le papier) | texte | demi |

**Section (champs) — Communication et urgence / Communication and emergency**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Canal VHF principal / de secours / Primary / backup VHF channel | — (à compléter sur le papier) | texte | demi |
| Signal d'arrêt d'urgence / Emergency stop signal | — (à compléter sur le papier) | texte | demi |
| Temps de fermeture des vannes (s) / Valve closure time (s) | — (à compléter sur le papier) | texte | demi |
| Procédure ESD testée à (heure) / ESD tested at (time) | jalon ESD_TEST.declared_at | texte | demi |
| Limites d'arrêt : vent (nd), houle (m), foudre, visibilité / Stop limits: wind (kn), swell (m), lightning, visibility | — (à compléter sur le papier) | texte | pleine |
| Personnes de permanence (navire / terminal) / Persons on duty (ship / terminal) | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Accord / Agreement**

> Les parties conviennent des paramètres ci-dessus. Toute modification en cours de transfert est convenue entre les responsables de permanence et consignée au registre (jalon ou échange).
>
> *The parties agree on the parameters above. Any change during the transfer is agreed between the persons on duty and recorded in the registry (milestone or exchange).*


**Signatures** : TER — Terminal / Terminal · NAV — Navire / Ship · INS — Inspecteur / Surveyor

## 6.10 `ULLAGE` — Rapport de jaugeage / Ullage / sounding report

Partie émettrice : INS — Inspecteur et laboratoire. Standard : API MPMS chapitre 17.1 et 17.2 (inspection des cargaisons maritimes) ; EI HM 28 ; tables ASTM D1250 / API MPMS chapters 17.1 and 17.2 (marine cargo inspection); EI HM 28; ASTM D1250 tables. Rôles émetteurs : INS, NAV, TER. Type de document : `ULLAGE_REPORT`. Répond à : `M1:1.05`, `M1:1.15`, `M2:2.05`, `M2:2.14`, `M3:3.14`. Offert : toujours. Orientation : paysage. Objet : Le relevé de jaugeage des citernes, avec les quantités bord, terre et inspecteur du registre.

Saisie au registre depuis la page du formulaire : une citerne jaugée.

**Section (champs) — Jaugeage / Gauging**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Poste / Berth | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Produit / Product | PortCall.product | texte | demi |
| Nature / Kind | — (à compléter sur le papier) | liste : jaugeage initial · jaugeage final · OBQ — quantité à bord avant chargement · ROB — reste à bord après déchargement | demi |
| Date et heure du jaugeage / Date and time of gauging | — (à compléter sur le papier) | date et heure | demi |
| Méthode (ruban UTI, radar, ATG…) / Method (UTI tape, radar, ATG…) | — (à compléter sur le papier) | liste ouverte (5 suggestions) | demi |
| Table de correction du volume (VCF) / Volume correction table (VCF) (`vcf_table`) | — (à compléter sur le papier) | liste : table 54B — produits raffinés (essences, kérosènes, gazoles, fiouls) · table 54A — pétroles bruts | demi |
| Tirant d'eau AV / AR (m) / Draft fwd / aft (m) | — (à compléter sur le papier) | texte | demi |
| Gîte / assiette / List / trim | — (à compléter sur le papier) | texte | demi |
| Inspecteur / Surveyor | CallParty INS active (Organization.name) | texte | demi |
| Facteur d'expérience navire (VEF) / Vessel experience factor (VEF) | — (à compléter sur le papier) | nombre | demi |

**Section (tableau `tanks`) — Citernes / Tanks**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Citerne / Tank | texte | — |
| Creux / innage (m) / Ullage / innage (m) | nombre | — |
| Température (°C) / Temperature (°C) (`temp`) | nombre | — |
| Eau libre (m) / Free water (m) | nombre | — |
| Eau libre (m³) / Free water (m³) (`water`) | nombre | total |
| Densité @15 °C / API / Density @15 °C / API (`density`) | nombre | — |
| TOV (m³) / TOV (m³) (`tov`) | nombre | total |
| GOV (m³) / GOV (m³) (`gov`) | nombre — calcul `sub(tov, ifblank(water, 0))` (saisie possible) | total |
| VCF / VCF (`vcf`) | nombre — calcul `vcf(vcf_table, density, temp)` (saisie possible) | — |
| GSV (m³) / GSV (m³) (`gsv`) | nombre — calcul `mul(gov, vcf)` (saisie possible) | total |
| Masse (t) / Mass (t) (`weight`) | nombre — calcul `mul(gsv, tm3(density))` (saisie possible) | total |

Lignes préremplies : saisie de l'émetteur ; GOV = TOV − eau libre, VCF de la table choisie (54A ou 54B, ASTM D1250-80) avec la température et la densité à 15 °C, GSV = GOV × VCF et masse = GSV × densité, calculés quand ils ne sont pas saisis ; totaux calculés ; lignes vierges ajoutées : 14 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

Note de section : Calculs selon API MPMS ch. 11 et 12 : quand ils ne sont pas saisis, le GOV est le TOV moins l'eau libre, le VCF est celui de la table choisie plus haut (54B produits raffinés, 54A pétroles bruts — ASTM D1250-80, densité prise à 0,5 kg/m³ près, température à 0,05 °C près, quatre décimales), le GSV est le GOV × VCF et la masse le GSV × densité (t/m³, dans le vide). Une valeur saisie l'emporte toujours ; sans table choisie, aucun VCF n'est supposé. Les totaux et leurs conversions sont reportés ci-dessous. / Calculations under API MPMS ch. 11 and 12: when they are not typed, the GOV is the TOV less the free water, the VCF is that of the table chosen above (54B refined products, 54A crude oils — ASTM D1250-80, density taken to 0.5 kg/m³, temperature to 0.05 °C, four decimals), the GSV is GOV × VCF and the mass GSV × density (t/m³, in vacuum). A typed value always wins; with no table chosen, no VCF is supposed. The totals and their conversions are carried below.

**Section (tableau) — Citernes bord relevées au registre — Jaugeage initial — Gasoil 10 ppm / Ship tanks read in the registry — Jaugeage initial — Gasoil 10 ppm**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Citerne / Tank | texte | — |
| Creux / innage (m) / Ullage / innage (m) | nombre | — |
| Température (°C) / Temperature (°C) (`temp`) | nombre | — |
| Eau libre (m) / Free water (m) | nombre | — |
| Eau libre (m³) / Free water (m³) (`water`) | nombre | total |
| Densité @15 °C / API / Density @15 °C / API (`density`) | nombre | — |
| TOV (m³) / TOV (m³) (`tov`) | nombre | total |
| GOV (m³) / GOV (m³) (`gov`) | nombre — calcul `sub(tov, ifblank(water, 0))` (saisie possible) | total |
| VCF / VCF (`vcf`) | nombre — calcul `vcf(vcf_table, density, temp)` (saisie possible) | — |
| GSV (m³) / GSV (m³) (`gsv`) | nombre — calcul `mul(gov, vcf)` (saisie possible) | total |
| Masse (t) / Mass (t) (`weight`) | nombre — calcul `mul(gsv, tm3(density))` (saisie possible) | total |

Lignes préremplies : TankReading validées par l'inspecteur (measurements.current_readings) ; eau libre (m³) = TOV − GOV du registre ; totaux calculés ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : non.

Note de section : Relevés saisis au registre par le bord ou le terminal et validés par l'inspecteur ; une citerne s'ajoute au registre, pas ici. / Readings entered in the registry by the ship or the terminal and validated by the surveyor; a tank is added in the registry, not here.

**Section (tableau) — Citernes terre relevées au registre — Jaugeage initial — Gasoil 10 ppm / Shore tanks read in the registry — Jaugeage initial — Gasoil 10 ppm**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Citerne / Tank | texte | — |
| Creux / innage (m) / Ullage / innage (m) | nombre | — |
| Température (°C) / Temperature (°C) (`temp`) | nombre | — |
| Eau libre (m) / Free water (m) | nombre | — |
| Eau libre (m³) / Free water (m³) (`water`) | nombre | total |
| Densité @15 °C / API / Density @15 °C / API (`density`) | nombre | — |
| TOV (m³) / TOV (m³) (`tov`) | nombre | total |
| GOV (m³) / GOV (m³) (`gov`) | nombre — calcul `sub(tov, ifblank(water, 0))` (saisie possible) | total |
| VCF / VCF (`vcf`) | nombre — calcul `vcf(vcf_table, density, temp)` (saisie possible) | — |
| GSV (m³) / GSV (m³) (`gsv`) | nombre — calcul `mul(gov, vcf)` (saisie possible) | total |
| Masse (t) / Mass (t) (`weight`) | nombre — calcul `mul(gsv, tm3(density))` (saisie possible) | total |

Lignes préremplies : TankReading validées par l'inspecteur (measurements.current_readings) ; eau libre (m³) = TOV − GOV du registre ; totaux calculés ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : non.

Note de section : Relevés saisis au registre par le bord ou le terminal et validés par l'inspecteur ; une citerne s'ajoute au registre, pas ici. / Readings entered in the registry by the ship or the terminal and validated by the surveyor; a tank is added in the registry, not here.

**Section (tableau) — Quantités enregistrées au registre / Quantities recorded in the registry**

Colonnes : Mesure / Measurement · Produit / Product · Unité / Unit · Bord / Ship · Terre / Shore · Inspecteur / Surveyor.

Lignes préremplies : Measurement (kind, product, unit) et MeasurementValue courante par partie (value, temperature_c, density) ; lignes vierges ajoutées : 1 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Totaux / Totals**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| TOV total (m³) / Total TOV (m³) | somme des citernes saisies | nombre — calcul `sum(tanks.tov)` (saisie possible) | demi |
| Eau libre totale (m³) / Total free water (m³) | somme des citernes saisies | nombre — calcul `sum(tanks.water)` (saisie possible) | demi |
| GOV total (m³) / Total GOV (m³) | somme des citernes saisies | nombre — calcul `sum(tanks.gov)` (saisie possible) | demi |
| GSV total (m³ @15 °C) / Total GSV (m³ @15 °C) (`gsv_total`) | somme des citernes saisies | nombre — calcul `sum(tanks.gsv)` (saisie possible) | demi |
| Masse totale (t, dans le vide) / Total mass (t, in vacuum) (`mass`) | somme des masses des citernes : GSV × densité à 15 °C | nombre — calcul `sum(tanks.weight)` (saisie possible) | demi |
| Poids total (t, dans l'air) / Total weight (t, in air) (`air`) | table 56, méthode courte : GSV × (densité − 0,0011), soit masse − 0,0011 × GSV total | nombre — calcul `sub(mass, mul(0.0011, gsv_total))` (saisie possible) | demi |
| Tonnes longues / Long tons | poids dans l'air × 0,984206 | nombre — calcul `mul(air, 0.984206)` (saisie possible) | demi |
| Facteur m³ @15 °C → barils US @60 °F (table 52) / Factor m³ @15 °C → US barrels @60 °F (table 52) (`t52`) | 6,293 par défaut ; une autre valeur se saisit | nombre — calcul `6.293` (saisie possible) | demi |
| Barils US @60 °F / US barrels @60 °F | GSV total × facteur de la table 52 | nombre — calcul `mul(gsv_total, t52)` (saisie possible) | demi |
| Écart bord/terre (%) / Ship/shore difference (%) | — (à compléter sur le papier) | nombre | demi |
| Observations / Remarks | — (à compléter sur le papier) | texte | pleine |

Note de section : La masse est dans le vide (GSV × densité à 15 °C) ; le poids dans l'air en est déduit par la méthode courte de la table 56 (densité − 0,0011). Le facteur de la table 52 dépend du produit : 6,293 est proposé, la valeur du certificat se saisit. / The mass is in vacuum (GSV × density at 15 °C); the weight in air is derived from it by the short method of table 56 (density − 0.0011). The factor of table 52 depends on the product: 6.293 is offered, the figure of the certificate is typed.

**Signatures** : INS — Inspecteur / Surveyor · NAV — Officier de quart / chef de cargaison / Chief officer · TER — Terminal / Terminal

## 6.11 `HOSES` — Relevé de connexion et de déconnexion / Hose / arm connection and disconnection record

Partie émettrice : TER — Terminal / dépôt. Standard : ISGOTT, 6e édition (flexibles et bras de chargement) ; OCIMF Guide to Manufacturing and Purchasing Hoses for Offshore Moorings / ISGOTT, 6th edition (hoses and loading arms); OCIMF hose guidelines. Rôles émetteurs : NAV, TER. Type de document : `HOSE_RECORD`. Répond à : `M1:1.09`, `M1:1.13`, `MA2:A2.04`. Offert : toujours. Orientation : portrait. Objet : Le relevé des connexions et déconnexions des flexibles ou bras, avec les essais.

**Section (champs) — Raccordement / Connection**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Poste / Berth | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Produit / Product | PortCall.product | texte | demi |
| Terminal / Terminal | CallParty TER active (Organization.name) | texte | demi |
| Type de raccordement / Type of connection | — (à compléter sur le papier) | liste : flexibles · bras de chargement · flexibles et bras | demi |
| Réduction au collecteur / Manifold reducer | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Lignes / Lines**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| N° / No. | texte | — |
| Identifiant flexible / bras / Hose / arm id | texte | — |
| Diamètre (po) / Size (in) | nombre | — |
| Dernier essai de pression (date, bar) / Last pressure test (date, bar) | texte | — |
| Connecté le / Connected at (`on`) | date et heure | — |
| Déconnecté le / Disconnected at (`off`) | date et heure | — |
| Vidangé / purgé / Drained / purged | liste : oui · non · sans objet | — |

Lignes préremplies : jalons HOSES_CONNECTED et HOSES_DISCONNECTED (declared_at) pour la ligne 1 ; lignes vierges ajoutées : 5 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Contrôles / Checks**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Joints et boulonnage vérifiés / Gaskets and bolting checked | — (à compléter sur le papier) | texte | demi |
| Mise à la masse / joint isolant / Bonding / insulating flange | — (à compléter sur le papier) | texte | demi |
| Essai d'étanchéité en pression (bar, durée) / Leak test under pressure (bar, duration) | — (à compléter sur le papier) | texte | demi |
| Supports et rayon de courbure conformes / Supports and bend radius compliant | — (à compléter sur le papier) | texte | demi |
| Observations / Remarks | — (à compléter sur le papier) | texte | pleine |

**Signatures** : TER — Terminal / Terminal · NAV — Navire / Ship

## 6.12 `PROTEST` — Lettre de protestation / Letter of protest

Partie émettrice : AGE — Agence maritime. Standard : Usage maritime — réserve de droits, sans reconnaissance de responsabilité / Maritime practice — reservation of rights without admission of liability. Rôles émetteurs : AGE, INS, NAV, PRE, TER. Type de document : `PROTEST`. Répond à : `M1:1.19`, `M4:4.09`, `MB1:B1.17`, `MB2:B2.19`, `MG1:G1.14`, `MR1:R1.12`. Offert : toujours. Orientation : portrait. Objet : La lettre de protestation d'une partie, avec réserve de droits et accusé de réception.

Versions prêtes (faits du registre) : Attente de poste et retard / Waiting for berth and delay · Arrêts des opérations (faits du registre) / Stoppages of the operations (facts of the registry) · Écart de quantité bord / terre (mesures du registre) / Ship / shore quantity difference (measurements of the registry) · Débit de pompage insuffisant (journal de pompage) / Slow pumping rate (pumping log).

**Section (champs) — Expéditeur et destinataire / From and to**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| De (organisation, rôle, nom) / From (organisation, role, name) | — (à compléter sur le papier) | texte | pleine |
| Destinataire — partie de l'escale / Recipient — party of the call (`recipient`) | CallParty actives de l'escale ; le destinataire choisi est appelé à accuser réception en ligne | liste : Douanes, immigration et santé (démo) — Douanes, immigration, santé · Agence maritime (démo) — Agence maritime · Autorité portuaire (démo) — Autorité portuaire · Autorité portuaire (démo) — Capitainerie · Armateur / affréteur (démo) — Armateur / affréteur … (15) | demi |
| Autre destinataire ou copie à (organisation, rôle) / Other recipient or copy to (organisation, role) | — (à compléter sur le papier) | texte | demi |
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Escale / Call | PortCall.reference | texte | demi |
| Poste / Berth | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Date / Date | — (à compléter sur le papier) | date | demi |
| Objet / Subject (`subject`) | — (à compléter sur le papier) | liste ouverte (12 suggestions) | pleine |

**Section (texte) — Protestation / Protest**

> Je soussigné proteste par la présente contre les faits suivants, constatés lors de l'escale référencée, et me réserve, au nom de mes mandants, tous droits de recours pour les pertes, retards et dommages qui en résulteraient.
>
> *I, the undersigned, hereby protest against the following facts, observed during the referenced call, and reserve, on behalf of my principals, all rights of recourse for any loss, delay or damage arising therefrom.*


**Section (tableau `facts`) — Faits constatés / Facts observed**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Date et heure / Date and time (`at`) | date et heure | — |
| Fait constaté / Fact observed (`fact`) | texte | — |
| Référence au registre (jalon, mesure, document) / Registry reference (milestone, measurement, document) (`ref`) | texte | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 3 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre) ; ordre d'impression : colonne « Date et heure ».

Note de section : Un fait par ligne, dans l'ordre des heures. Les versions prêtes du formulaire reprennent les faits du registre : attente, arrêts, écarts de quantité, débit. / One fact per row, in the order of the times. The ready-made versions of the form take the facts from the registry: waiting, stoppages, quantity differences, rate.

**Section (texte) — Réserves / Reservations**

> La présente lettre ne constitue ni une reconnaissance de responsabilité ni une renonciation à un droit.
>
> *This letter is neither an admission of liability nor a waiver of any right.*


**Section (champs) — Réception / Receipt**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Reçue le (date, heure) / Received on (date, time) | — (à compléter sur le papier) | date et heure | demi |
| Par (nom, fonction) / By (name, capacity) | — (à compléter sur le papier) | texte | demi |
| Observations du destinataire (« reçu sous réserve »…) / Recipient's remarks (“received under protest”…) | — (à compléter sur le papier) | texte | pleine |

Note de section : Le destinataire choisi parmi les parties de l'escale signe en ligne : sa signature vaut accusé de réception, et il peut l'assortir d'une réserve. / The recipient chosen among the parties of the call signs on line: its signature is the acknowledgement of receipt, and it may add a reservation to it.

**Signatures** : AGE — Expéditeur / Issuer · sur papier — Destinataire — reçu / Recipient — received (le bloc suit la saisie : l'émetteur, puis le destinataire choisi)

## 6.13 `FAL` — Formulaires FAL — déclaration générale et liste d'équipage / FAL forms — general declaration and crew list

Partie émettrice : AGE — Agence maritime. Standard : Convention FAL de l'OMI, formulaires 1 et 5 (modèles 2024) / IMO FAL Convention, forms 1 and 5 (2024 models). Rôles émetteurs : AGE, NAV. Type de document : `FAL_FORMS`. Répond à : `M0:13`. Offert : toujours. Orientation : portrait. Objet : La déclaration générale et la liste d'équipage des formulaires FAL de l'OMI.

**Section (champs) — FAL 1 — Déclaration générale / FAL form 1 — General declaration**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nom et type du navire / Name and type of ship | Vessel.name, Vessel.vessel_type | texte | demi |
| Numéro OMI / IMO number | Vessel.imo | texte | demi |
| Indicatif d'appel / Call sign | Vessel.call_sign | texte | demi |
| Numéro du voyage / Voyage number | PortCall.voyage_number | texte | demi |
| Port d'arrivée / de départ / Port of arrival / departure | Port.name, Port.code | texte | demi |
| Date et heure d'arrivée / de départ / Date and time of arrival / departure | PortCall.ata, sinon PortCall.eta | texte | demi |
| Pavillon / Flag State of ship | Vessel.flag | texte | demi |
| Nom du capitaine / Name of master | — (à compléter sur le papier) | texte | demi |
| Dernier port d'escale / prochain port / Last port of call / next port of call | PortCall.last_port, PortCall.next_port | texte | demi |
| Certificat d'immatriculation (port, date, numéro) / Certificate of registry (port, date, number) | — (à compléter sur le papier) | texte | demi |
| Jauge brute / nette / Gross / net tonnage | — (à compléter sur le papier) | texte | demi |
| Position du navire dans le port / Position of the ship in the port | PortCall.berth ou zone de l'étape en cours | texte | demi |
| Brève description du voyage / Brief particulars of voyage | — (à compléter sur le papier) | texte | pleine |
| Brève description de la cargaison / Brief description of the cargo | PortCall.product, quantity, quantity_unit | texte | pleine |
| Nombre de membres d'équipage / passagers / Number of crew / passengers | — (à compléter sur le papier) | texte | demi |
| Observations / Remarks | — (à compléter sur le papier) | texte | pleine |
| Agent du navire (nom, coordonnées) / Ship's agent (name, contact details) | PortCall.agency (Organization.name) | texte | pleine |

Note de section : Documents joints : FAL 2 déclaration de cargaison, FAL 3 provisions de bord, FAL 4 effets de l'équipage, FAL 5 liste d'équipage, FAL 6 liste des passagers, FAL 7 marchandises dangereuses, déclaration maritime de santé. / Attached documents: FAL 2 cargo declaration, FAL 3 ship's stores, FAL 4 crew's effects, FAL 5 crew list, FAL 6 passenger list, FAL 7 dangerous goods manifest, maritime declaration of health.

**Section (tableau) — FAL 5 — Liste d'équipage / FAL form 5 — Crew list**

Colonnes : N° / No. · Nom de famille / Family name · Prénoms / Given names · Fonction / Rank or rating · Nationalité / Nationality · Date et lieu de naissance / Date and place of birth · Pièce d'identité (nature, numéro) / Identity document (nature, number).

Lignes préremplies : aucune ; lignes vierges ajoutées : 12 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

Note de section : Les formulaires FAL sont déposés au guichet unique de l'État ; la plateforme les prépare et conserve la preuve du dépôt (document « preuve de dépôt FAL »), elle ne les transmet pas (règle d'or : aucune formalité FAL reproduite). / FAL forms are filed with the State's single window; the platform prepares them and keeps the proof of filing (document “proof of FAL filing”), it does not transmit them (golden rule: no FAL formality reproduced).

**Signatures** : NAV — Capitaine ou agent autorisé / Master or authorized agent

## 6.14 `DOS` — Déclaration de sûreté / Declaration of security

Partie émettrice : SUR — Sûreté. Standard : Code ISPS, partie B, appendice 1 (modèle de déclaration de sûreté) / ISPS Code, part B, appendix 1 (model declaration of security). Rôles émetteurs : NAV, SUR. Type de document : `SECURITY_DECLARATION`. Répond à : `M0:30`, `M9:9.09`. Offert : toujours. Orientation : portrait. Objet : La déclaration de sûreté entre le navire et l'installation portuaire (code ISPS). Note : Niveaux de sûreté et arrangements à remplir à la main : ils ne sont pas enregistrés dans le registre de l'escale.

**Section (champs) — Parties / Parties**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nom du navire / Name of ship | Vessel.name | texte | demi |
| Port d'immatriculation / Port of registry | — (à compléter sur le papier) | texte | demi |
| Numéro OMI / IMO number | Vessel.imo | texte | demi |
| Installation portuaire / Name of port facility | Port.name, poste ou zone de l'étape en cours | texte | demi |
| Validité : du / au / Valid from / to | — (à compléter sur le papier) | texte | demi |
| Activités couvertes / Activities covered | PortCall.product | texte | demi |
| Niveau de sûreté du navire / Security level for the ship | — (à compléter sur le papier) | texte | demi |
| Niveau de sûreté de l'installation / Security level for the port facility | — (à compléter sur le papier) | texte | demi |

**Section (liste de contrôle) — Responsabilités convenues (ISPS, partie B, appendice 1) / Agreed responsibilities (ISPS Code, part B, appendix 1)**

Colonnes à cocher : Installation / Port facility · Navire / Ship ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| Exécution de toutes les tâches liées à la sûreté / Ensuring the performance of all security duties |
| Surveillance des zones d'accès restreint / Monitoring restricted areas to ensure that only authorized personnel have access |
| Contrôle de l'accès à l'installation portuaire / Controlling access to the port facility |
| Contrôle de l'accès au navire / Controlling access to the ship |
| Surveillance de l'installation portuaire, y compris les zones d'accostage et les abords du navire / Monitoring of the port facility, including berthing areas and areas surrounding the ship |
| Surveillance du navire, y compris les zones d'accostage et les abords du navire / Monitoring of the ship, including berthing areas and areas surrounding the ship |
| Manutention de la cargaison / Handling of cargo |
| Livraison des provisions de bord / Delivery of ship's stores |
| Manutention des bagages non accompagnés / Handling unaccompanied baggage |
| Contrôle de l'embarquement des personnes et de leurs effets / Controlling the embarkation of persons and their effects |
| Disponibilité des systèmes de communication de sûreté entre le navire et l'installation portuaire / Ensuring that security communication is readily available between the ship and port facility |

Note de section : Les signataires certifient que les mesures et dispositions de sûreté de l'installation portuaire et du navire pendant les activités spécifiées satisfont aux dispositions du chapitre XI-2 et de la partie A du Code ISPS, et seront appliquées conformément aux dispositions déjà prévues dans leur plan approuvé ou aux arrangements spécifiques convenus et annexés. / The signatories certify that security measures and arrangements for both the port facility and the ship during the specified activities meet the provisions of chapter XI-2 and part A of the ISPS Code that will be implemented in accordance with the provisions already stipulated in their approved plan or the specific arrangements agreed to and set out in the attached annex.

**Section (champs) — Contacts de sûreté (24 h) / Security contacts (24 h)**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Agent de sûreté de l'installation (PFSO) / Port facility security officer (PFSO) | — (à compléter sur le papier) | texte | pleine |
| Agent de sûreté du navire (SSO) / Ship security officer (SSO) | — (à compléter sur le papier) | texte | pleine |

**Signatures** : SUR — Agent de sûreté de l'installation portuaire (PFSO) / Port facility security officer (PFSO) · NAV — Agent de sûreté du navire (SSO) / capitaine / Ship security officer (SSO) / master

## 6.15 `MDH` — Déclaration maritime de santé / Maritime declaration of health

Partie émettrice : NAV — Navire / capitaine. Standard : Règlement sanitaire international (2005) de l'OMS, annexe 8 / WHO International Health Regulations (2005), annex 8. Rôles émetteurs : NAV. Type de document : `MDH`. Répond à : `M0:14`. Offert : toujours. Orientation : portrait. Objet : La déclaration maritime de santé du capitaine à l'autorité sanitaire.

**Section (champs) — Navire / Ship**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nom du navire / Name of ship | Vessel.name | texte | demi |
| Numéro OMI / IMO number | Vessel.imo | texte | demi |
| Pavillon / Flag | Vessel.flag | texte | demi |
| Port d'arrivée / Port of arrival | Port.name | texte | demi |
| Date / Date | PortCall.ata, sinon PortCall.eta | texte | demi |
| Venant de / allant à / From / to | PortCall.last_port, PortCall.next_port | texte | demi |
| Nom du capitaine / Master's name | — (à compléter sur le papier) | texte | demi |
| Jauge brute / Gross tonnage | — (à compléter sur le papier) | texte | demi |
| Certificat de contrôle sanitaire / d'exemption valide (lieu, date) / Valid sanitation control / exemption certificate (place, date) | — (à compléter sur le papier) | texte | pleine |
| Nombre de membres d'équipage / de passagers / Number of crew / passengers | — (à compléter sur le papier) | texte | demi |
| Ports d'escale depuis le début du voyage, avec dates / Ports of call since the start of the voyage, with dates | — (à compléter sur le papier) | texte | pleine |

**Section (liste de contrôle) — Questions sanitaires (répondre oui ou non) / Health questions (answer yes or no)**

Colonnes à cocher : Oui / Yes · Non / No ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| Une personne est-elle décédée à bord pendant le voyage, autrement que par accident ? / Has any person died on board during the voyage otherwise than as a result of accident? |
| Y a-t-il à bord, ou y a-t-il eu pendant le voyage international, un cas de maladie dont vous soupçonnez qu'elle est de nature infectieuse ? / Is there on board or has there been during the international voyage any case of disease which you suspect to be of an infectious nature? |
| Le nombre total de passagers malades pendant le voyage a-t-il été supérieur à la normale ? / Has the total number of ill passengers during the voyage been greater than normal/expected? |
| Y a-t-il actuellement des malades à bord ? / Is there any ill person on board now? |
| Un médecin a-t-il été consulté ? / Was a medical practitioner consulted? |
| Avez-vous connaissance d'une situation à bord susceptible d'entraîner une infection ou la propagation d'une maladie ? / Are you aware of any condition on board which may lead to infection or spread of disease? |
| Une mesure sanitaire (quarantaine, isolement, désinfection, décontamination) a-t-elle été appliquée à bord ? / Has any sanitary measure (quarantine, isolation, disinfection or decontamination) been applied on board? |
| Des passagers clandestins ont-ils été trouvés à bord ? / Have any stowaways been found on board? |
| Y a-t-il un animal malade à bord ? / Is there a sick animal or pet on board? |

**Section (texte) — Déclaration / Declaration**

> Je déclare par la présente que les renseignements et réponses contenus dans cette déclaration de santé (y compris le tableau en annexe) sont, à ma connaissance, exacts et conformes à la vérité.
>
> *I hereby declare that the particulars and answers to the questions given in this Declaration of Health (including the schedule) are true and correct to the best of my knowledge and belief.*


Note de section : Modèle de l'annexe 8 du Règlement sanitaire international (2005) de l'OMS. En cas de réponse « oui », joindre le tableau des cas. / Model of annex 8 of the WHO International Health Regulations (2005). If any answer is “yes”, attach the schedule of cases.

**Signatures** : NAV — Capitaine / Master · NAV — Médecin de bord (le cas échéant) / Ship's surgeon (if any)

## 6.16 `WASTE` — Notification préalable de dépôt des déchets / Advance notification form for waste delivery

Partie émettrice : NAV — Navire / capitaine. Standard : Circulaire OMI MEPC.1/Circ.834/Rev.1, appendice 1 (MARPOL, installations de réception portuaires) / IMO circular MEPC.1/Circ.834/Rev.1, appendix 1 (MARPOL port reception facilities). Rôles émetteurs : AGE, NAV. Type de document : `WASTE_NOTIFICATION`. Répond à : `M0:16`, `M6:6.01`. Offert : toujours. Orientation : portrait. Objet : La notification préalable des déchets à déposer (MARPOL, installations de réception).

**Section (champs) — Navire et escale / Ship and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nom du navire / Name of ship | Vessel.name | texte | demi |
| Numéro OMI / IMO number | Vessel.imo | texte | demi |
| Pavillon / Flag State | Vessel.flag | texte | demi |
| Heure d'arrivée prévue / Estimated time of arrival | PortCall.eta | texte | demi |
| Heure de départ prévue / Estimated time of departure | PortCall.etd | texte | demi |
| Dernier port d'escale / prochain port / Last port of call / next port | PortCall.last_port, PortCall.next_port | texte | demi |
| Dernier port et date de dépôt des déchets / Last port and date of waste delivery | — (à compléter sur le papier) | texte | demi |
| Agent / Agent | PortCall.agency (Organization.name) | texte | demi |
| Dépôt / Delivering | — (à compléter sur le papier) | liste : tout · une partie · aucun | demi |

**Section (tableau) — Type et quantité de déchets / Type and amount of waste**

Colonnes : Type / Type · À déposer (m³) / To be delivered (m³) · Capacité de stockage max. (m³) / Max. storage capacity (m³) · Quantité conservée à bord (m³) / Amount retained on board (m³) · Port de dépôt du reste / Port of delivery of remaining waste · Quantité estimée produite d'ici le prochain port (m³) / Estimated amount generated before next port (m³).

Lignes préremplies : aucune ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

Note de section : Modèle de l'appendice 1 de la circulaire OMI MEPC.1/Circ.834/Rev.1 ; à transmettre au moins 24 h avant l'arrivée au prestataire et à l'autorité portuaire. / Model of appendix 1 of IMO circular MEPC.1/Circ.834/Rev.1; to be sent at least 24 h before arrival to the provider and the port authority.

**Section (texte) — Confirmation / Confirmation**

> Je confirme que les renseignements ci-dessus sont exacts et qu'il existe à bord une capacité de stockage suffisante pour conserver tous les déchets produits entre la notification et le prochain port où ils seront déposés.
>
> *I confirm that the above details are accurate and correct and that there is sufficient dedicated capacity on board to store all waste generated between notification and the next port at which waste will be delivered.*


**Signatures** : NAV — Capitaine / Master · PRE — Prestataire — reçu / Provider — received

## 6.17 `STS` — Listes de contrôle STS / STS checklists

Partie émettrice : PRE — Prestataires. Standard : Structure du Ship to Ship Transfer Guide for Petroleum, Chemicals and Liquefied Gases (OCIMF / ICS / CDI / SIGTTO, 2013) / Structure of the Ship to Ship Transfer Guide for Petroleum, Chemicals and Liquefied Gases (OCIMF / ICS / CDI / SIGTTO, 2013). Rôles émetteurs : NAV, PRE. Type de document : `STS_CHECKLISTS`. Répond à : `M3:3.10`. Offert : gabarit M3 ou escale reliée. Orientation : portrait. Objet : Les listes de contrôle de l'opération STS, avant l'opération, la mise à couple, le transfert et après.

**Section (champs) — Opération STS / STS operation**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire (ce dossier) / Vessel (this file) | Vessel.name, Vessel.imo | texte | demi |
| Navire partenaire / Partner vessel | PortCall.linked_call → Vessel.name, imo, PortCall.reference | texte | demi |
| Zone STS / STS area | PortCall.berth ou zone de l'étape en cours | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |
| Prestataire STS / POAC / STS provider / POAC | CallParty PRE active (Organization.name) | texte | demi |
| Mouillage ou en route / At anchor or under way | — (à compléter sur le papier) | texte | demi |
| Limites météo convenues (vent, houle) / Agreed weather limits (wind, swell) | — (à compléter sur le papier) | texte | demi |
| Défenses et flexibles (type, certificats) / Fenders and hoses (type, certificates) | — (à compléter sur le papier) | texte | pleine |

**Section (liste de contrôle) — Liste 1 — Avant l'opération (compatibilité, plan, notifications) / Checklist 1 — Before operations (compatibility, plan, notifications)**

Colonnes à cocher : Navire / Ship · POAC / POAC ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| Compatibilité des navires vérifiée (dimensions, francs-bords, collecteurs, amarrage) / Vessel compatibility verified (dimensions, freeboards, manifolds, mooring) |
| Plan d'opération STS (JPO) établi, approuvé et à bord des deux navires / STS operations plan (JPO) prepared, approved and on board both vessels |
| Notification à l'État côtier et à la capitainerie faite dans les délais / Coastal State and harbour master notified in time |
| Zone, mouillage ou route convenus ; limites météo et critères d'abandon convenus / Area, anchorage or route agreed; weather limits and abort criteria agreed |

**Section (liste de contrôle) — Liste 2 — Avant la mise à couple / Checklist 2 — Before run-in and mooring**

Colonnes à cocher : Navire / Ship · POAC / POAC ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| Défenses primaires et secondaires en place et gonflées ; remorques de secours prêtes / Primary and secondary fenders rigged and inflated; emergency towing-off pennants ready |
| Communication entre navires et avec le POAC établie et testée / Ship-to-ship and POAC communication established and tested |
| Équipages briefés ; postes d'amarrage armés ; éclairage de nuit prêt / Crews briefed; mooring stations manned; night lighting ready |
| Ballast et assiette adaptés ; francs-bords compatibles / Ballast and trim suitable; freeboards compatible |

**Section (liste de contrôle) — Liste 3 — Avant le transfert / Checklist 3 — Before cargo transfer**

Colonnes à cocher : Navire / Ship · POAC / POAC ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| Flexibles raccordés, supportés, testés ; collecteurs étanches / Hoses connected, supported, tested; manifolds tight |
| Débits, pression, séquence des citernes et procédure d'arrêt d'urgence convenus / Rates, pressure, tank sequence and emergency stop procedure agreed |
| Veille et communication continues ; moyens antipollution prêts / Continuous watch and communication; pollution response equipment ready |
| Gaz inerte, dégagements de citernes et sources d'ignition contrôlés / Inert gas, tank venting and ignition sources under control |

**Section (liste de contrôle) — Liste 5 — Après le transfert / Checklist 5 — After transfer**

Colonnes à cocher : Navire / Ship · POAC / POAC ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| Flexibles vidangés, purgés et déconnectés ; collecteurs obturés / Hoses drained, purged and disconnected; manifolds blanked |
| Quantités constatées et documents échangés / Quantities agreed and documents exchanged |
| Amarres larguées dans l'ordre convenu ; défenses récupérées / Moorings released in the agreed order; fenders recovered |

Note de section : Structure des listes de contrôle du Ship to Ship Transfer Guide for Petroleum, Chemicals and Liquefied Gases (OCIMF/ICS/CDI/SIGTTO, 2013) ; le prestataire STS applique l'édition sous licence dont il dispose. / Structure of the checklists of the Ship to Ship Transfer Guide for Petroleum, Chemicals and Liquefied Gases (OCIMF/ICS/CDI/SIGTTO, 2013); the STS provider applies its licensed edition.

**Signatures** : PRE — POAC / POAC · NAV — Capitaine / Master

## 6.18 `PILOT_CARD` — Fiche pilote / Pilot card

Partie émettrice : NAV — Navire / capitaine. Standard : Résolution OMI A.960(23), annexe 2 / IMO resolution A.960(23), annex 2. Rôles émetteurs : NAV, SVC. Type de document : `PILOT_CARD`. Répond à : `M0:18`, `M0:26`. Offert : toujours. Orientation : portrait. Objet : La fiche pilote remise au pilote à l'embarquement (échange capitaine-pilote).

**Section (champs) — Navire / Ship's particulars**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nom du navire / Ship's name | Vessel.name | texte | demi |
| Indicatif / Call sign | Vessel.call_sign | texte | demi |
| Date / Date | PortCall.ata, sinon PortCall.eta | texte | demi |
| Déplacement (t) / Displacement (t) | — (à compléter sur le papier) | texte | demi |
| Port en lourd (t) / Deadweight (t) | Vessel.dwt | texte | demi |
| Année de construction / Year built | Vessel.built_year | texte | demi |
| Longueur hors tout (m) / Length overall (m) | Vessel.loa_m | texte | demi |
| Largeur (m) / Breadth (m) | Vessel.beam_m | texte | demi |
| Tirant d'eau AV / AR (m) / Draft fwd / aft (m) | — (à compléter sur le papier) | texte | demi |
| Tirant d'air (m) / Air draft (m) | — (à compléter sur le papier) | texte | demi |
| Type d'ancre ; chaîne (maillons) / Anchor type; chain (shackles) | — (à compléter sur le papier) | texte | demi |
| Propulseur d'étrave / arrière (kW) / Bow / stern thruster (kW) | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Propulsion et vitesses de manœuvre / Propulsion and manoeuvring speeds**

Colonnes : Allure / Order · Tours/min / RPM · Vitesse chargé (nd) / Speed loaded (kn) · Vitesse lège (nd) / Speed ballast (kn).

Lignes préremplies : aucune ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Appareil à gouverner et équipements / Steering and equipment**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Type de machine ; puissance maximale (kW) / Engine type; maximum power (kW) | — (à compléter sur le papier) | texte | demi |
| Hélice (pas fixe / variable, sens de rotation) / Propeller (fixed / CPP, direction of rotation) | — (à compléter sur le papier) | texte | demi |
| Angle maximal de barre ; temps bâbord-tribord (s) / Maximum rudder angle; hard-over to hard-over time (s) | — (à compléter sur le papier) | texte | demi |
| Délai machine : arrêt → arrière toute (s) / Engine: stop to full astern (s) | — (à compléter sur le papier) | texte | demi |
| Équipements vérifiés : ancres, indicateur de barre, gyrocompas, radars, VHF, loch, écho-sondeur, AIS, corne / Equipment checked: anchors, rudder indicator, gyro, radars, VHF, speed log, echo sounder, AIS, whistle | — (à compléter sur le papier) | texte | pleine |
| Particularités de manœuvre / Manoeuvring peculiarities | — (à compléter sur le papier) | texte | pleine |

Note de section : Modèle de la fiche pilote de l'annexe 2 de la résolution OMI A.960(23) ; l'échange d'informations capitaine-pilote se fait à l'embarquement. / Model of the pilot card of annex 2 to IMO resolution A.960(23); the master-pilot exchange takes place on boarding.

**Signatures** : NAV — Capitaine / Master · SVC — Pilote / Pilot

## 6.19 `BDN` — Note de livraison de soutes / Bunker delivery note

Partie émettrice : PRE — Prestataires. Standard : MARPOL, annexe VI, appendice V / MARPOL Annex VI, appendix V. Rôles émetteurs : PRE. Type de document : `BUNKER_DELIVERY_NOTE`. Répond à : `M4:4.08`. Offert : gabarit M4. Orientation : portrait. Objet : La note de livraison de soutes du fournisseur (MARPOL annexe VI).

**Section (champs) — Livraison de soutes / Bunker delivery**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nom et numéro OMI du navire receveur / Name and IMO number of receiving ship | Vessel.name, Vessel.imo | texte | demi |
| Port / Port | Port.name | texte | demi |
| Date de début de la livraison / Date of commencement of delivery | — (à compléter sur le papier) | texte | demi |
| Fournisseur (nom, adresse, téléphone) / Supplier (name, address, telephone) | CallParty PRE active (Organization.name) | texte | pleine |
| Produit(s) / Product name(s) | — (à compléter sur le papier) | texte | demi |
| Quantité (tonnes métriques) / Quantity (metric tons) | — (à compléter sur le papier) | texte | demi |
| Masse volumique à 15 °C (kg/m³) / Density at 15 °C (kg/m³) | — (à compléter sur le papier) | texte | demi |
| Teneur en soufre (% m/m) / Sulphur content (% m/m) | — (à compléter sur le papier) | texte | demi |
| Échantillon MARPOL (numéro du scellé) / MARPOL sample (seal number) | — (à compléter sur le papier) | texte | demi |

**Section (texte) — Déclaration du fournisseur / Supplier's declaration**

> Le fournisseur déclare que le fioul livré est conforme à la règle 18.3 de l'annexe VI de MARPOL et que sa teneur en soufre ne dépasse pas la limite applicable (règle 14.1 ou 14.4) ou, pour un navire équipé d'un système équivalent, la valeur indiquée ci-dessus.
>
> *The supplier declares that the fuel oil supplied is in conformity with regulation 18.3 of MARPOL Annex VI and that its sulphur content does not exceed the applicable limit (regulation 14.1 or 14.4) or, for a ship fitted with an equivalent arrangement, the value stated above.*


Note de section : Modèle de l'appendice V de l'annexe VI de MARPOL ; conservé à bord trois ans. / Model of appendix V to MARPOL Annex VI; kept on board for three years.

**Signatures** : PRE — Représentant du fournisseur / Supplier's representative · NAV — Chef mécanicien / Chief engineer

## 6.20 `AUTH_VESSEL_ACCEPTANCE` — Autorisation — Acceptation de navire (vetting) / Authorization — Vessel acceptance (vetting)

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : APO, CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:VESSEL_ACCEPTANCE`, `M0:07`. Offert : toujours. Orientation : portrait. Objet : L'acte écrit de la décision « Acceptation de navire (vetting) » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |
| Produit / Produit | ServiceRequest.data[product] | texte | demi |
| Rapport SIRE 2.0 / CDI — date et observations en cours / Rapport SIRE 2.0 / CDI — date et observations en cours | ServiceRequest.data[inspection] | texte | demi |
| Trois dernières cargaisons / Trois dernières cargaisons | ServiceRequest.data[last_cargoes] | texte | demi |
| Résultat du vetting interne et conditions proposées / Résultat du vetting interne et conditions proposées | ServiceRequest.data[vetting_result] | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Acceptation du navire / Vessel acceptance**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Rapport SIRE / CDI pris en compte (date) / SIRE / CDI report considered (date) | — (à compléter sur le papier) | texte | demi |
| Validité de l'acceptation / Validity of the acceptance | — (à compléter sur le papier) | texte | demi |
| Conditions d'exploitation imposées / Operating conditions imposed | — (à compléter sur le papier) | texte | pleine |

**Section (code de vérification) — Vérification publique / Public verification**

QR de l'adresse publique de vérification (`/verifier/<code>/`) ; légende : Code RK6PMHEA9P — existence et validité vérifiables sans accès au dossier de l'escale.

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · APO — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt

## 6.21 `AUTH_GREEN_LIGHT` — Autorisation — Feu vert / Authorization — Green light

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:GREEN_LIGHT`, `M0:09`. Offert : toujours. Orientation : portrait. Objet : L'acte écrit de la décision « Feu vert » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Feu vert / Green light**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Données navire et certificats vérifiés par / Vessel data and certificates checked by | — (à compléter sur le papier) | texte | demi |
| Contrôle des listes de sanctions confirmé le / Sanctions screening confirmed on | — (à compléter sur le papier) | texte | demi |

**Section (code de vérification) — Vérification publique / Public verification**

QR de l'adresse publique de vérification (`/verifier/<code>/`) ; légende : Code WJUJ22T28T — existence et validité vérifiables sans accès au dossier de l'escale.

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt

## 6.22 `AUTH_BERTH` — Autorisation — Attribution de poste et de créneau (autorisation d'accostage) / Authorization — Berth and slot assignment (berthing authorization)

Partie émettrice : APO — Autorité portuaire. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : APO. Type de document : `AUTHORIZATION`. Répond à : `REQ:BERTH`, `M0:10`, `M0:11`. Offert : toujours. Orientation : portrait. Objet : L'acte écrit de la décision « Attribution de poste et de créneau (autorisation d'accostage) » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |
| Créneau souhaité — début / Créneau souhaité — début | ServiceRequest.data[window_from] | texte | demi |
| Tirant d'eau à l'arrivée (m) / Tirant d'eau à l'arrivée (m) | ServiceRequest.data[arrival_draft] | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Poste attribué / Berth assigned | Authorization.berth | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Attribution de poste et de créneau / Berth and slot assignment**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Poste ou zone attribué / Berth or area assigned | Authorization.berth | texte | demi |
| Créneau attribué (de / à) / Slot assigned (from / to) | — (à compléter sur le papier) | texte | demi |
| Tirant d'eau maximal admis (m) / Maximum draft admitted (m) | — (à compléter sur le papier) | texte | demi |
| Conditions d'accostage / Berthing conditions | — (à compléter sur le papier) | texte | pleine |

**Section (code de vérification) — Vérification publique / Public verification**

QR de l'adresse publique de vérification (`/verifier/<code>/`) ; légende : Code NHNTZ65AHW — existence et validité vérifiables sans accès au dossier de l'escale.

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : APO — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt

## 6.23 `AUTH_MOVEMENT` — Autorisation — Autorisation de mouvement / Authorization — Movement authorization

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:MOVEMENT`, `M0:25`. Offert : toujours. Orientation : portrait. Objet : L'acte écrit de la décision « Autorisation de mouvement » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |
| Mouvement / Mouvement | ServiceRequest.data[movement] | texte | demi |
| Heure souhaitée / Heure souhaitée | ServiceRequest.data[requested_time] | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Autorisation de mouvement / Movement authorization**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Mouvement (de / à) / Movement (from / to) | — (à compléter sur le papier) | texte | demi |
| Heure autorisée / Authorized time | — (à compléter sur le papier) | texte | demi |
| Pilote / Pilot | — (à compléter sur le papier) | texte | demi |
| Remorqueurs / Tugs | — (à compléter sur le papier) | texte | demi |
| Lamaneurs / Mooring gang | — (à compléter sur le papier) | texte | demi |
| Conditions (visibilité, vent, marée) / Conditions (visibility, wind, tide) | — (à compléter sur le papier) | texte | pleine |

**Section (code de vérification) — Vérification publique / Public verification**

QR de l'adresse publique de vérification (`/verifier/<code>/`) ; légende : Code RTAWJVS8TD — existence et validité vérifiables sans accès au dossier de l'escale.

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.24 `AUTH_FREE_PRATIQUE` — Autorisation — Libre pratique / Authorization — Free pratique

Partie émettrice : ADM — Douanes, immigration, santé. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : ADM. Type de document : `AUTHORIZATION`. Répond à : `REQ:FREE_PRATIQUE`, `M0:21`. Offert : toujours. Orientation : portrait. Objet : L'acte écrit de la décision « Libre pratique » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |
| Équipage à bord / Équipage à bord | ServiceRequest.data[crew] | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Libre pratique / Free pratique**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Déclaration maritime de santé reçue le / Maritime declaration of health received on | — (à compléter sur le papier) | texte | demi |
| Inspection sanitaire / Health inspection | — (à compléter sur le papier) | liste : non requise · réalisée | demi |
| Certificat de contrôle sanitaire du navire (validité) / Ship sanitation certificate (validity) | — (à compléter sur le papier) | texte | demi |
| Mesures sanitaires prescrites / Health measures prescribed | — (à compléter sur le papier) | texte | pleine |

Note de section : Règlement sanitaire international (2005), articles 27 et 28 : la libre pratique est accordée sur la base de la déclaration maritime de santé, sauf inspection. / International Health Regulations (2005), articles 27 and 28: free pratique is granted on the maritime declaration of health unless an inspection is required.

**Section (code de vérification) — Vérification publique / Public verification**

QR de l'adresse publique de vérification (`/verifier/<code>/`) ; légende : Code GK8X5DHKRX — existence et validité vérifiables sans accès au dossier de l'escale.

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : ADM — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt

## 6.25 `AUTH_CUSTOMS_IMMIGRATION` — Autorisation — Formalités douanières et d'immigration (arrivée) / Authorization — Customs and immigration formalities (arrival)

Partie émettrice : ADM — Douanes, immigration, santé. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : ADM. Type de document : `AUTHORIZATION`. Répond à : `REQ:CUSTOMS_IMMIGRATION`, `M0:22`. Offert : toujours. Orientation : portrait. Objet : L'acte écrit de la décision « Formalités douanières et d'immigration (arrivée) » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |
| Liste d'équipage déposée au guichet unique / Liste d'équipage déposée au guichet unique | ServiceRequest.data[crew_list] | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Formalités douanières et d'immigration — arrivée / Customs and immigration formalities — arrival**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Déclaration générale (FAL 1) reçue le / General declaration (FAL 1) received on | — (à compléter sur le papier) | texte | demi |
| Liste d'équipage (FAL 5) visée / Crew list (FAL 5) endorsed | — (à compléter sur le papier) | texte | demi |
| Provisions de bord (FAL 3) et effets (FAL 4) contrôlés / Ship's stores (FAL 3) and crew's effects (FAL 4) checked | — (à compléter sur le papier) | texte | demi |
| Laissez-passer à terre délivrés (nombre) / Shore passes issued (number) | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Scellés relevés et apposés / Seals removed and applied**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Local / magasin / Store / compartment | texte | — |
| N° de scellé / Seal number | texte | — |
| Apposé ☐ / relevé ☐ / Applied ☐ / removed ☐ | liste : apposé · relevé | — |
| Heure / Time | texte | — |
| Agent / Officer | texte | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 5 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (code de vérification) — Vérification publique / Public verification**

QR de l'adresse publique de vérification (`/verifier/<code>/`) ; légende : Code H2N2FFH7M4 — existence et validité vérifiables sans accès au dossier de l'escale.

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : ADM — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt

## 6.26 `AUTH_OUTWARD_FORMALITIES` — Autorisation — Formalités de sortie / Authorization — Outward formalities

Partie émettrice : ADM — Douanes, immigration, santé. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : ADM. Type de document : `AUTHORIZATION`. Répond à : `REQ:OUTWARD_FORMALITIES`, `M0:33`. Offert : toujours. Orientation : portrait. Objet : L'acte écrit de la décision « Formalités de sortie » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Formalités de sortie / Outward formalities**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Prochain port / Next port | — (à compléter sur le papier) | texte | demi |
| Déclaration de sortie n° / Outward declaration no. | — (à compléter sur le papier) | texte | demi |
| Manifeste de sortie / cargaison déclarée / Outward manifest / cargo declared | — (à compléter sur le papier) | texte | demi |
| Scellés contrôlés à la sortie / Seals checked on departure | — (à compléter sur le papier) | texte | demi |
| Observations / Remarks | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : ADM — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt

## 6.27 `AUTH_DEPARTURE_CLEARANCE` — Autorisation — Congé de départ / Authorization — Departure clearance

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:DEPARTURE_CLEARANCE`, `M0:34`. Offert : toujours. Orientation : portrait. Objet : L'acte écrit de la décision « Congé de départ » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Congé de départ / Departure clearance**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Formalités de sortie accomplies le / Outward formalities completed on | — (à compléter sur le papier) | texte | demi |
| Déchets remis — bordereau n° / Waste delivered — receipt no. | — (à compléter sur le papier) | texte | demi |
| Redevances et frais portuaires / Port dues and charges | — (à compléter sur le papier) | texte | demi |
| Heure d'appareillage autorisée / Authorized time of departure | — (à compléter sur le papier) | texte | demi |
| Prochain port / Next port | — (à compléter sur le papier) | texte | demi |
| Conditions / Conditions | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.28 `AUTH_ANCHORAGE_POSITION` — Autorisation — Position de mouillage / Authorization — Anchorage position

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:ANCHORAGE_POSITION`, `MA3:A3.01`. Offert : gabarit MA3. Orientation : portrait. Objet : L'acte écrit de la décision « Position de mouillage » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Position de mouillage / Anchorage position**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Zone de mouillage / Anchorage area | — (à compléter sur le papier) | texte | demi |
| Position (latitude, longitude) / Position (latitude, longitude) | — (à compléter sur le papier) | texte | demi |
| Rayon d'évitage (m) / Swinging radius (m) | — (à compléter sur le papier) | texte | demi |
| Veille VHF (canal) / VHF watch (channel) | — (à compléter sur le papier) | texte | demi |
| Durée autorisée / Authorized duration | — (à compléter sur le papier) | texte | demi |
| Consignes / Instructions | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.29 `AUTH_STS_ZONE` — Autorisation — Autorisation de zone et de fenêtre STS / Authorization — STS area and window authorization

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:STS_ZONE`, `M3:3.03`. Offert : gabarit M3 ou escale reliée. Orientation : portrait. Objet : L'acte écrit de la décision « Autorisation de zone et de fenêtre STS » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Navire partenaire / Partner vessel | PortCall.linked_call | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Autorisation de zone et de fenêtre STS / STS area and window authorization**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Zone STS / STS area | — (à compléter sur le papier) | texte | demi |
| Fenêtre autorisée (de / à) / Authorized window (from / to) | — (à compléter sur le papier) | texte | demi |
| Navire partenaire / Partner vessel | — (à compléter sur le papier) | texte | demi |
| Prestataire STS / POAC / STS provider / POAC | — (à compléter sur le papier) | texte | demi |
| Limites météo (vent, houle) / Weather limits (wind, swell) | — (à compléter sur le papier) | texte | demi |
| Conditions / Conditions | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.30 `AUTH_BUNKERING` — Autorisation — Autorisation de soutage / Authorization — Bunkering authorization

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:BUNKERING`, `M4:4.01`. Offert : gabarit M4. Orientation : portrait. Objet : L'acte écrit de la décision « Autorisation de soutage » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Autorisation de soutage / Bunkering authorization**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Avitailleur / Bunker supplier | — (à compléter sur le papier) | texte | demi |
| Moyen (barge, camion, pipeline) / Means (barge, truck, pipeline) | — (à compléter sur le papier) | texte | demi |
| Produit et quantité / Product and quantity | — (à compléter sur le papier) | texte | demi |
| Compatibilité avec l'opération cargaison en cours / Compatibility with the cargo operation under way | — (à compléter sur le papier) | texte | pleine |
| Conditions / Conditions | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.31 `AUTH_BALLAST_DISCHARGE` — Autorisation — Rejet d'eaux de ballast / Authorization — Ballast water discharge

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : APO, CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:BALLAST_DISCHARGE`, `M5:5.04`. Offert : gabarit M5. Orientation : portrait. Objet : L'acte écrit de la décision « Rejet d'eaux de ballast » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Rejet d'eaux de ballast / Ballast water discharge**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Volume autorisé (m³) / Authorized volume (m³) | — (à compléter sur le papier) | texte | demi |
| Méthode de conformité (D-1 / D-2) / Compliance method (D-1 / D-2) | — (à compléter sur le papier) | texte | demi |
| Lieu de rejet / Place of discharge | — (à compléter sur le papier) | texte | demi |
| Réception à terre imposée / Reception ashore required | — (à compléter sur le papier) | liste : oui · non · sans objet | demi |
| Conditions / Conditions | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · APO — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.32 `AUTH_GAS_FREEING` — Autorisation — Nettoyage / dégazage à quai / Authorization — Cleaning / gas-freeing alongside

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:GAS_FREEING`, `M6:6.04`. Offert : gabarit M6. Orientation : portrait. Objet : L'acte écrit de la décision « Nettoyage / dégazage à quai » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Nettoyage / dégazage à quai / Tank cleaning / gas-freeing alongside**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Citernes concernées / Tanks concerned | — (à compléter sur le papier) | texte | demi |
| Méthode / Method | — (à compléter sur le papier) | texte | demi |
| Période autorisée / Authorized period | — (à compléter sur le papier) | texte | demi |
| Effluents et vapeurs : destination / Effluents and vapours: destination | — (à compléter sur le papier) | texte | demi |
| Mesures imposées / Measures imposed | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.33 `AUTH_HOT_WORK` — Autorisation — Autorisation de travaux (point chaud) / Authorization — Works authorization (hot work)

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:HOT_WORK`, `M7:7.04`. Offert : gabarit M7. Orientation : portrait. Objet : L'acte écrit de la décision « Autorisation de travaux (point chaud) » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Autorisation de travaux (point chaud) / Hot work authorization**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Lieu et nature des travaux / Place and nature of the works | — (à compléter sur le papier) | texte | demi |
| Période autorisée / Authorized period | — (à compléter sur le papier) | texte | demi |
| Certificat de dégazage n° / validité / Gas-free certificate no. / validity | — (à compléter sur le papier) | texte | demi |
| Veille incendie et moyens imposés / Fire watch and means imposed | — (à compléter sur le papier) | texte | pleine |
| Conditions / Conditions | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.34 `AUTH_IMMOBILIZATION` — Autorisation — Immobilisation des machines / Authorization — Engine immobilisation

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:IMMOBILIZATION`, `M7:7.08`. Offert : gabarit M7. Orientation : portrait. Objet : L'acte écrit de la décision « Immobilisation des machines » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Immobilisation des machines / Immobilization of the machinery**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Période d'immobilisation (de / à) / Immobilization period (from / to) | — (à compléter sur le papier) | texte | demi |
| Moyens compensatoires (remorqueur en attente, veille renforcée) / Compensating means (tug on standby, reinforced watch) | — (à compléter sur le papier) | texte | pleine |
| Remise en service garantie le / Guaranteed return to service on | — (à compléter sur le papier) | texte | demi |
| Conditions / Conditions | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.35 `AUTH_CREW_CHANGE` — Autorisation — Relève d'équipage et laissez-passer / Authorization — Crew change and passes

Partie émettrice : ADM — Douanes, immigration, santé. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : ADM. Type de document : `AUTHORIZATION`. Répond à : `REQ:CREW_CHANGE`, `M8:8.02`. Offert : gabarit M8. Orientation : portrait. Objet : L'acte écrit de la décision « Relève d'équipage et laissez-passer » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Relève d'équipage et laissez-passer / Crew change and shore passes**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Documents contrôlés (passeports, visas, brevets, certificats médicaux) / Documents checked (passports, visas, certificates, medical) | — (à compléter sur le papier) | texte | pleine |
| Effectif minimal de sécurité maintenu / Minimum safe manning maintained | — (à compléter sur le papier) | liste : oui · non · sans objet | demi |

**Section (tableau) — Laissez-passer délivrés / Passes issued**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Nom / Name | texte | — |
| Fonction / Rank | texte | — |
| Passeport / Passport | texte | — |
| Embarque ☐ / débarque ☐ / Joining ☐ / leaving ☐ | liste : embarque · débarque | — |
| N° de laissez-passer / Pass number | texte | — |
| Validité / Validity | texte | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 6 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : ADM — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt

## 6.36 `AUTH_DOUBLE_BANKING` — Autorisation — Accostage à couple / Authorization — Double banking

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:DOUBLE_BANKING`, `M9:9.01`. Offert : gabarit M9 ou escale reliée. Orientation : portrait. Objet : L'acte écrit de la décision « Accostage à couple » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Navire partenaire / Partner vessel | PortCall.linked_call | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Accostage à couple / Double banking**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire intérieur / navire extérieur / Inner vessel / outer vessel | — (à compléter sur le papier) | texte | demi |
| Durée autorisée / Authorized duration | — (à compléter sur le papier) | texte | demi |
| États de chargement admis / Loading conditions admitted | — (à compléter sur le papier) | texte | demi |
| Seuils météo / Weather thresholds | — (à compléter sur le papier) | texte | demi |
| Conditions / Conditions | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.37 `AUTH_ANCHORAGE_EXTENSION` — Autorisation — Prolongation de séjour en rade ou changement de position de mouillage / Authorization — Extension of stay in the roads or change of anchorage position

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:ANCHORAGE_EXTENSION`. Offert : une fois une demande `ANCHORAGE_EXTENSION` déposée sur l'escale. Orientation : portrait. Objet : L'acte écrit de la décision « Prolongation de séjour en rade ou changement de position de mouillage » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Objet / Subject**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.38 `AUTH_ANCHORAGE_OPERATION` — Autorisation — Opération au mouillage (avitaillement, relève, déchets, visite par vedette) / Authorization — Operation at anchorage (stores, crew change, waste, visit by launch)

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:ANCHORAGE_OPERATION`. Offert : une fois une demande `ANCHORAGE_OPERATION` déposée sur l'escale. Orientation : portrait. Objet : L'acte écrit de la décision « Opération au mouillage (avitaillement, relève, déchets, visite par vedette) » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Objet / Subject**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.39 `AUTH_UNDERWATER_WORKS` — Autorisation — Travaux sous-marins (plongée, inspection ou nettoyage de coque, hélice) / Authorization — Underwater works (diving, hull inspection or cleaning, propeller)

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:UNDERWATER_WORKS`. Offert : une fois une demande `UNDERWATER_WORKS` déposée sur l'escale. Orientation : portrait. Objet : L'acte écrit de la décision « Travaux sous-marins (plongée, inspection ou nettoyage de coque, hélice) » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |
| Nature des travaux / Nature des travaux | ServiceRequest.data[works] | texte | pleine |
| Entreprise de plongée agréée / Entreprise de plongée agréée | ServiceRequest.data[contractor] | texte | demi |
| Nombre de plongeurs / Nombre de plongeurs | ServiceRequest.data[divers] | texte | demi |
| Plan de plongée et moyens de secours / Plan de plongée et moyens de secours | ServiceRequest.data[dive_plan] | texte | pleine |
| Début prévu / Début prévu | ServiceRequest.data[window_from] | texte | demi |
| Durée (h) / Durée (h) | ServiceRequest.data[duration_h] | texte | demi |
| Prises d'eau, hélice et propulseurs isolés et consignés / Prises d'eau, hélice et propulseurs isolés et consignés | ServiceRequest.data[isolation] | texte | demi |
| Accord du terminal (navire à poste) / Accord du terminal (navire à poste) | ServiceRequest.data[terminal_agreement] | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Objet / Subject**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.40 `AUTH_ENGINE_TRIALS` — Autorisation — Essais machine ou de propulsion au poste ou au mouillage / Authorization — Engine or propulsion trials at the berth or at anchor

Partie émettrice : CAP — Capitainerie. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : CAP. Type de document : `AUTHORIZATION`. Répond à : `REQ:ENGINE_TRIALS`. Offert : une fois une demande `ENGINE_TRIALS` déposée sur l'escale. Orientation : portrait. Objet : L'acte écrit de la décision « Essais machine ou de propulsion au poste ou au mouillage » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Objet / Subject**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : CAP — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.41 `AUTH_ACCESS` — Autorisation — Accès des personnes et des véhicules en zone portuaire / Authorization — Access of persons and vehicles to the port area

Partie émettrice : SUR — Sûreté. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : SUR. Type de document : `AUTHORIZATION`. Répond à : `REQ:ACCESS`. Offert : une fois une demande `ACCESS` déposée sur l'escale. Orientation : portrait. Objet : L'acte écrit de la décision « Accès des personnes et des véhicules en zone portuaire » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |
| Liste nominative : nom, fonction, employeur, pièce d'identité et numéro / Liste nominative : nom, fonction, employeur, pièce d'identité et numéro | ServiceRequest.data[persons] | texte | pleine |
| Motif de l'accès / Motif de l'accès | ServiceRequest.data[purpose] | texte | demi |
| Du / Du | ServiceRequest.data[date_from] | texte | demi |
| Au / Au | ServiceRequest.data[date_to] | texte | demi |
| Véhicules : type et immatriculation / Véhicules : type et immatriculation | ServiceRequest.data[vehicles] | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Objet / Subject**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|

**Section (code de vérification) — Vérification publique / Public verification**

QR de l'adresse publique de vérification (`/verifier/<code>/`) ; légende : Code GXUA4EPZYA — existence et validité vérifiables sans accès au dossier de l'escale.

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : SUR — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt

## 6.42 `AUTH_PROVISIONS` — Autorisation — Avitaillement : provisions, eau douce, pièces de rechange / Authorization — Ship supply: provisions, fresh water, spare parts

Partie émettrice : ADM — Douanes, immigration, santé. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : ADM. Type de document : `AUTHORIZATION`. Répond à : `REQ:PROVISIONS`. Offert : une fois une demande `PROVISIONS` déposée sur l'escale. Orientation : portrait. Objet : L'acte écrit de la décision « Avitaillement : provisions, eau douce, pièces de rechange » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Objet / Subject**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : ADM — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt

## 6.43 `AUTH_MEDICAL_ASSISTANCE` — Autorisation — Assistance médicale ou évacuation sanitaire / Authorization — Medical assistance or medical evacuation

Partie émettrice : ADM — Douanes, immigration, santé. Standard : Acte écrit de la décision du port sur la demande (FLX-SPEC-002, EF-2.5) ; code de vérification publique / Written act of the port's decision on the request (FLX-SPEC-002, EF-2.5); public verification code. Rôles émetteurs : ADM. Type de document : `AUTHORIZATION`. Répond à : `REQ:MEDICAL_ASSISTANCE`. Offert : une fois une demande `MEDICAL_ASSISTANCE` déposée sur l'escale. Orientation : portrait. Objet : L'acte écrit de la décision « Assistance médicale ou évacuation sanitaire » : la demande telle que déposée, la décision, sa validité, ses conditions et son code de vérification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity, quantity_unit | texte | demi |

**Section (champs) — Demande telle que déposée / Request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Demande / Request | ServiceRequest.reference | texte | demi |
| Demandeur / Requester | ServiceRequest.requester_org, requester_role | texte | demi |
| Déposée le / Submitted on | ServiceRequest.submitted_at | texte | demi |
| Prestataire désigné / Provider named | ServiceRequest.provider_org | texte | demi |

Note de section : Les valeurs ci-dessus sont celles saisies par le demandeur dans le registre ; elles ne sont pas modifiées par la décision. / The values above are those entered by the requester in the registry; the decision does not alter them.

**Section (champs) — Décision / Decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Décision / Decision | ServiceRequest.decision | texte | demi |
| Prise par / Taken by | ServiceRequest.decision_org, decision_role | texte | demi |
| Le / On | ServiceRequest.decided_at | texte | demi |
| Numéro de l'autorisation / Authorization number | Authorization.number | texte | demi |
| Effective du / Effective from | Authorization.valid_from | texte | demi |
| Expire le / Expires on | Authorization.valid_until | texte | demi |
| Portée / Scope | Authorization.scope | texte | pleine |
| Conditions / Conditions | Authorization.conditions | texte | pleine |

**Section (champs) — Objet / Subject**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|

**Section (texte) — Mentions / Notes**

> La présente décision est prise au vu de la demande ci-dessus et des pièces du dossier de l'escale ; elle est enregistrée au journal chaîné du port. L'autorisation cesse de plein droit à sa date d'expiration ou en cas d'annulation, qui est notifiée au demandeur.
>
> *This decision is taken on the request above and the documents of the call file; it is recorded in the port's chained journal. The authorization lapses at its expiry or on cancellation, which is notified to the requester.*

> Un refus ou une demande d'information est motivé par écrit ; le motif est réservé au demandeur, à l'armateur et au service instructeur lorsque le type de demande le prévoit.
>
> *A refusal or a request for information is reasoned in writing; the reason is restricted to the requester, the owner and the instructing service where the request type so provides.*


**Signatures** : ADM — Autorité — décision / Authority — decision · AGE — Agence — réception / Agency — receipt

## 6.44 `BERTH_LIMITS` — Conditions limites d'exploitation du poste / Berth operating limits

Partie émettrice : CAP — Capitainerie. Standard : Pratique portuaire — ISGOTT 6e édition (limites du poste), PIANC (critères d'accostage), règlement d'exploitation du port / Port practice — ISGOTT 6th edition (berth limits), PIANC (berthing criteria), port operating regulations. Rôles émetteurs : CAP, TER. Type de document : `BERTH_LIMITS`. Répond à : `M0:12`, `M9:9.11`. Offert : toujours. Orientation : portrait. Objet : Les conditions limites (vent, houle, courant, visibilité, marée) publiées par la capitainerie pour le poste de l'escale.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Terminal / Terminal | CallParty TER active | texte | demi |
| Type de poste / Kind of berth | Berth.kind | texte | demi |

**Section (champs) — Caractéristiques du poste / Berth particulars**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Longueur utile / tirant d'eau maximal (m) / Usable length / maximum draft (m) | — (à compléter sur le papier) | texte | demi |
| Déplacement / DWT maximal (t) / Maximum displacement / DWT (t) | — (à compléter sur le papier) | texte | demi |
| Longueur hors tout maximale / minimale (m) / Maximum / minimum length overall (m) | — (à compléter sur le papier) | texte | demi |
| Hauteur du collecteur admise (m) / Manifold height admitted (m) | — (à compléter sur le papier) | texte | demi |
| Défenses (type, énergie) / Fenders (type, energy) | — (à compléter sur le papier) | texte | demi |
| Bras / flexibles (nombre, diamètre, enveloppe) / Arms / hoses (number, diameter, envelope) | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Limites d'exploitation / Operating limits**

Colonnes : Paramètre / Parameter · Accostage / Berthing · Séjour à quai / Stay alongside · Transfert / Transfer · Déhalage / appareillage / Unberthing.

Lignes préremplies : aucune ; lignes vierges ajoutées : 2 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

Note de section : Au-delà d'une limite, l'opération concernée est suspendue et la capitainerie en est informée ; les limites sont rappelées au navire avant l'accostage (liste de contrôle, partie 1). / Beyond a limit the operation concerned is suspended and the harbour master informed; the limits are recalled to the ship before berthing (checklist, part 1).

**Section (champs) — Mesures et veille / Measures and watch**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Station météo de référence / Reference weather station | — (à compléter sur le papier) | texte | demi |
| Fréquence de relevé pendant le séjour / Reading interval during the stay | — (à compléter sur le papier) | texte | demi |
| Remorqueur en attente requis à partir de / Tug on standby required from | — (à compléter sur le papier) | texte | demi |
| Moyens de largage d'urgence / Emergency release means | — (à compléter sur le papier) | texte | demi |
| Publié le / valable jusqu'au / Published on / valid until | — (à compléter sur le papier) | texte | demi |

**Signatures** : CAP — Capitainerie / Harbour master · TER — Terminal / Terminal · NAV — Capitaine — pris connaissance / Master — acknowledged

## 6.45 `ACCESS_LIST` — Demande et autorisation d'accès en zone portuaire / Port area access request and authorization

Partie émettrice : SUR — Sûreté. Standard : Code ISPS (contrôle d'accès à l'installation portuaire) ; règlement de sûreté du port / ISPS Code (port facility access control); port security regulations. Rôles émetteurs : AGE, SUR. Type de document : `ACCESS_LIST`. Répond à : `M8:8.04`. Offert : gabarit M7 ou M8. Orientation : portrait. Objet : La liste nominative des personnes et véhicules dont l'accès à la zone portuaire est demandé par l'agence et accordé par la sûreté.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Terminal / installation portuaire / Terminal / port facility | CallParty TER active | texte | demi |
| Période d'accès demandée (de / à) / Access period requested (from / to) | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Personnes / Persons**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Nom et prénom / Full name | texte | — |
| Organisation / fonction / Organisation / capacity | texte | — |
| Pièce d'identité n° / Identity document no. | texte | — |
| Motif / Purpose | texte | — |
| Date et heures / Date and hours | texte | — |
| Autorisé ☐ / refusé ☐ / Granted ☐ / refused ☐ | liste : autorisé · refusé | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 8 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Véhicules et matériel / Vehicles and equipment**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Immatriculation / type / Registration / type | texte | — |
| Conducteur / Driver | texte | — |
| Chargement / Load | texte | — |
| Date et heures / Date and hours | texte | — |
| Autorisé ☐ / refusé ☐ / Granted ☐ / refused ☐ | liste : autorisé · refusé | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 4 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Décision de l'autorité de sûreté / Security authority's decision**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Niveau de sûreté en vigueur / Security level in force | — (à compléter sur le papier) | texte | demi |
| Badges délivrés (numéros) / Badges issued (numbers) | — (à compléter sur le papier) | texte | demi |
| Conditions (escorte, zones, horaires) / Conditions (escort, areas, hours) | — (à compléter sur le papier) | texte | pleine |
| Décision prise le / par / Decision taken on / by | — (à compléter sur le papier) | texte | demi |

Note de section : Code ISPS, partie A §16 et partie B §16.10–16.17 : contrôle de l'accès à l'installation portuaire ; la liste est conservée avec le dossier de l'escale et n'y figure aucune donnée du domaine sûreté N4. / ISPS Code, part A §16 and part B §16.10–16.17: access control to the port facility; the list is kept with the call file and holds no N4 security data.

**Signatures** : AGE — Agence — demande / Agency — request · SUR — Autorité de sûreté — décision / Security authority — decision

## 6.46 `PRE_ARRIVAL_SECURITY` — Information de sûreté avant l'arrivée / Pre-arrival security information

Partie émettrice : SUR — Sûreté. Standard : SOLAS XI-2 règle 9.2.1 ; circulaire OMI MSC.1/Circ.1305 ; Convention FAL (formulaire d'information de sûreté) / SOLAS XI-2 regulation 9.2.1; IMO circular MSC.1/Circ.1305; FAL Convention (security information form). Rôles émetteurs : AGE, NAV. Type de document : `PRE_ARRIVAL_SECURITY`. Répond à : `M0:17`. Offert : toujours. Orientation : portrait. Objet : Les renseignements de sûreté que le navire communique avant l'arrivée : certificat ISSC, niveau de sûreté, dix dernières escales, opérations navire-navire.

**Section (champs) — Navire / Ship**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nom / numéro OMI / Name / IMO number | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / port d'immatriculation / Flag / port of registry | Vessel.flag | texte | demi |
| Indicatif / MMSI / Call sign / MMSI | Vessel.call_sign | texte | demi |
| Jauge brute / Gross tonnage | — (à compléter sur le papier) | texte | demi |
| Compagnie (exploitant) et n° OMI de compagnie / Company (operator) and company IMO number | — (à compléter sur le papier) | texte | demi |
| Agent de sûreté de la compagnie (CSO) — contact / Company security officer (CSO) — contact | — (à compléter sur le papier) | texte | demi |
| Certificat international de sûreté (ISSC) : délivré par, validité / International ship security certificate (ISSC): issued by, validity | — (à compléter sur le papier) | texte | pleine |
| Port d'arrivée / poste / Port of arrival / berth | Port.name, poste | texte | demi |
| ETA / ETA | PortCall.eta | texte | demi |
| Niveau de sûreté actuel du navire / Current security level of the ship | — (à compléter sur le papier) | texte | demi |
| Nombre de personnes à bord / Number of persons on board | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Dix dernières escales (ordre chronologique) / Last ten ports of call (chronological order)**

Colonnes : Port, pays / Port, country · Installation portuaire / Port facility · Arrivée / Arrival · Départ / Departure · Niveau de sûreté / Security level · Mesures spéciales ou additionnelles / Special or additional measures.

Lignes préremplies : aucune ; lignes vierges ajoutées : 10 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Opérations navire-navire pendant la période / Ship-to-ship activities during the period**

Colonnes : Lieu / Location · Date / Date · Navire / unité / Ship / unit · Nature de l'opération / Nature of activity · Mesures de sûreté appliquées / Security measures applied.

Lignes préremplies : aucune ; lignes vierges ajoutées : 3 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (texte) — Déclaration / Declaration**

> Je certifie que les renseignements ci-dessus sont exacts et complets ; un plan de sûreté approuvé est en vigueur à bord et les procédures de sûreté ont été maintenues pendant la période indiquée.
>
> *I certify that the above information is true and complete; an approved ship security plan is in force on board and security procedures were maintained throughout the stated period.*


Note de section : Jeu de données normalisé de l'information de sûreté avant l'arrivée — SOLAS XI-2 règle 9.2.1 et circulaire OMI MSC.1/Circ.1305 ; formulaire FAL « pre-arrival security information ». / Standard data set of the pre-arrival security information — SOLAS XI-2 regulation 9.2.1 and IMO circular MSC.1/Circ.1305; FAL pre-arrival security information form.

**Signatures** : NAV — Capitaine ou agent de sûreté du navire (SSO) / Master or ship security officer (SSO) · SUR — Autorité de sûreté — reçu / Security authority — received

## 6.47 `ARRIVAL_NOTICE` — Avis d'arrivée (préavis 72 / 48 / 24 h) / Arrival notice (72 / 48 / 24 h pre-arrival notification)

Partie émettrice : AGE — Agence maritime. Standard : Pratique portuaire — règlement d'exploitation du port ; Convention FAL (notification préalable) / Port practice — port operating regulations; FAL Convention (advance notification). Rôles émetteurs : AGE. Type de document : `ARRIVAL_NOTICE`. Répond à : `M0:01`, `M0:08`. Offert : toujours. Orientation : portrait. Objet : Le préavis d'arrivée de l'agence : navire, heures prévues, opérations, services et formalités sollicités.

**Section (champs) — Navire / Vessel**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nom / numéro OMI / Name / IMO number | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, vessel_type | texte | demi |
| Indicatif / MMSI / Call sign / MMSI | Vessel.call_sign | texte | demi |
| Port en lourd (t) / Deadweight (t) | Vessel.dwt | texte | demi |
| Longueur hors tout / largeur (m) / Length overall / breadth (m) | Vessel.loa_m, beam_m | texte | demi |
| Tirant d'eau à l'arrivée AV / AR (m) / Arrival draft fwd / aft (m) | — (à compléter sur le papier) | texte | demi |
| Armateur / gestionnaire / Owner / manager | CallParty COM actives | texte | demi |
| Agent consignataire / Shipping agent | PortCall.agency | texte | demi |

**Section (champs) — Escale / Call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Référence / Reference | PortCall.reference | texte | demi |
| Voyage / Voyage | PortCall.voyage_number | texte | demi |
| ETA limite du port / ETA port limits | PortCall.eta | texte | demi |
| ETB / ETB | PortCall.etb | texte | demi |
| ETD / ETD | PortCall.etd | texte | demi |
| Dernier port / prochain port / Last port / next port | PortCall.last_port, next_port | texte | demi |
| Zone sollicitée / poste / Area requested / berth | PortCall.requested_berth_kind, berth | texte | demi |
| Opérations / Operations | CallStage.operations | texte | demi |
| Opération principale / Main operation | PortCall.template_codes | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity | texte | demi |
| Terminal / réceptionnaire / Terminal / receiver | CallParty TER actives | texte | demi |
| Inspecteur / Surveyor | CallParty INS actives | texte | demi |

**Section (liste de contrôle) — Services et formalités sollicités / Services and formalities requested**

Colonnes à cocher : Oui / Yes · Non / No ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| Pilotage, remorquage, lamanage à l'arrivée / Pilot, tugs, mooring gang on arrival |
| Libre pratique et formalités d'arrivée / Free pratique and arrival formalities |
| Soutage / Bunkering |
| Eau douce / provisions / relève d'équipage / Fresh water / provisions / crew change |
| Dépôt de déchets (notification préalable jointe) / Waste delivery (advance notification attached) |
| Travaux / immobilisation / Repairs / immobilization |

**Section (champs) — Pré-arrivée / Pre-arrival**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Jeu de données navire (Q88 / VPQ) transmis le / Vessel dataset (Q88 / VPQ) sent on | — (à compléter sur le papier) | texte | demi |
| Certificats statutaires valides au départ prévu / Statutory certificates valid at planned departure | — (à compléter sur le papier) | liste : oui · non · sans objet | demi |
| Contrôle des listes de sanctions (date, résultat) / Sanctions screening (date, result) | — (à compléter sur le papier) | texte | demi |
| Dernière cargaison / état des citernes / Last cargo / tank condition | — (à compléter sur le papier) | texte | demi |
| Marchandises dangereuses en colis à bord / Packaged dangerous goods on board | — (à compléter sur le papier) | texte | demi |
| Observations / Remarks | — (à compléter sur le papier) | texte | pleine |

Note de section : Avis d'arrivée transmis à la capitainerie, à l'autorité portuaire, aux services nautiques et au terminal au moins 72 h, puis 48 h et 24 h avant l'arrivée (ou dès le départ du port précédent si le voyage est plus court). / Arrival notice sent to the harbour master, the port authority, the marine services and the terminal at least 72 h, then 48 h and 24 h before arrival (or on departure from the previous port when the voyage is shorter).

**Signatures** : AGE — Agence maritime / Shipping agency · CAP — Capitainerie — reçu / Harbour master — received

## 6.48 `SANCTIONS_CHECK` — Attestation de contrôle des listes de sanctions / Sanctions screening attestation

Partie émettrice : AGE — Agence maritime. Standard : OFAC Sanctions Advisory for the Maritime Industry (2020) ; guides BIMCO / ICS de conformité aux sanctions / OFAC Sanctions Advisory for the Maritime Industry (2020); BIMCO / ICS sanctions compliance guidance. Rôles émetteurs : AGE. Type de document : `SANCTIONS_CHECK`. Répond à : `M0:05`. Offert : toujours. Orientation : portrait. Objet : L'attestation par laquelle l'agence confirme le contrôle des listes de sanctions du navire, de ses intérêts et de la cargaison.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / origine / destination / Product / origin / destination | PortCall.product, last_port, next_port | texte | demi |

**Section (tableau) — Parties et objets contrôlés / Parties and items screened**

Colonnes : Objet du contrôle / Item screened · Nom / identifiant / Name / identifier · Résultat (aucune correspondance / correspondance / levée) / Result (no match / match / cleared) · Date / Date.

Lignes préremplies : Vessel, CallParty COM et TER, PortCall.product ; lignes vierges ajoutées : 1 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Listes et outils consultés / Lists and tools consulted**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Listes de sanctions (ONU, UE, OFAC, OFSI, autres) / Sanctions lists (UN, EU, OFAC, OFSI, others) | — (à compléter sur le papier) | texte | pleine |
| Outil ou prestataire de filtrage, version / Screening tool or provider, version | — (à compléter sur le papier) | texte | demi |
| Pavillon et historique de changement de nom / pavillon / Flag and name / flag change history | — (à compléter sur le papier) | texte | demi |
| Signalements AIS (coupures, falsifications) examinés / AIS reporting gaps and spoofing reviewed | — (à compléter sur le papier) | texte | demi |
| Conclusion / Conclusion | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Attestation / Attestation**

> L'agence atteste avoir effectué le contrôle ci-dessus à la date indiquée et n'avoir relevé aucune correspondance non levée ; toute correspondance est signalée à la capitainerie avant la déclaration de l'escale.
>
> *The agency attests that it carried out the screening above on the stated date and found no uncleared match; any match is reported to the harbour master before the call is declared.*


Note de section : Bonnes pratiques de conformité aux sanctions du transport maritime (OFAC Sanctions Advisory for the Maritime Industry, 2020 ; guides BIMCO / ICS) ; le contrôle se renouvelle avant chaque opération si les parties changent. / Maritime sanctions compliance good practice (OFAC Sanctions Advisory for the Maritime Industry, 2020; BIMCO / ICS guidance); the screening is renewed before each operation if the parties change.

**Signatures** : AGE — Agence — responsable conformité / Agency — compliance officer

## 6.49 `STS_NOTIFICATION` — Notification d'opération STS à l'État côtier / STS operation notification to the coastal State

Partie émettrice : AGE — Agence maritime. Standard : MARPOL annexe I, chapitre 8, règle 42 (notification 48 h) ; OCIMF Ship to Ship Transfer Guide / MARPOL Annex I, chapter 8, regulation 42 (48 h notification); OCIMF Ship to Ship Transfer Guide. Rôles émetteurs : AGE. Type de document : `STS_NOTIFICATION`. Répond à : `M3:3.01`. Offert : gabarit M3 ou escale reliée. Orientation : portrait. Objet : La notification préalable (48 h) de l'opération STS à l'État côtier : navires, lieu, date, produit, quantité, POAC.

**Section (champs) — Opération STS notifiée / STS operation notified**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire (ce dossier) / Vessel (this file) | Vessel.name, imo | texte | demi |
| Pavillon / indicatif / Flag / call sign | Vessel.flag, call_sign | texte | demi |
| Navire partenaire / Partner vessel | PortCall.linked_call | texte | demi |
| Pavillon / indicatif du partenaire / Partner's flag / call sign | linked_call.vessel | texte | demi |
| Date et heure prévues de début / Planned start date and time | PortCall.ets | texte | demi |
| Durée prévue / Planned duration | — (à compléter sur le papier) | texte | demi |
| Lieu (zone STS, position) / Location (STS area, position) | poste ou zone de l'étape | texte | demi |
| Hydrocarbure (type) et quantité / Oil (type) and quantity | PortCall.product, quantity | texte | demi |
| Prestataire STS / POAC / STS service provider / POAC | CallParty PRE active | texte | demi |
| Autorité notifiée (État côtier, capitainerie) / Authority notified (coastal State, harbour master) | Port.name | texte | demi |

**Section (liste de contrôle) — Confirmations / Confirmations**

Colonnes à cocher : Oui / Yes · Non / No ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| Plan d'opérations STS approuvé par l'État du pavillon à bord (MARPOL annexe I, règle 41) / STS operations plan approved by the flag State on board (MARPOL Annex I, regulation 41) |
| Les deux navires sont des pétroliers de 150 jauge brute et plus au sens de la règle 40 / Both ships are oil tankers of 150 gross tonnage and above within the meaning of regulation 40 |
| Notification faite au moins 48 h avant l'opération (règle 42) / Notification given at least 48 h before the operation (regulation 42) |
| Les enregistrements de l'opération seront conservés à bord trois ans / Records of the operation will be kept on board for three years |

**Section (texte) — Notification / Notification**

> Conformément à la règle 42 de l'annexe I de MARPOL, l'agence notifie à l'État côtier, au nom du capitaine, l'opération de transbordement ci-dessus ; toute modification des éléments notifiés est communiquée sans délai.
>
> *In accordance with regulation 42 of MARPOL Annex I, the agency notifies the coastal State, on behalf of the master, of the above transfer operation; any change to the notified particulars is communicated without delay.*


**Signatures** : AGE — Agence, pour le capitaine / Agency, for the master · CAP — Autorité — reçu / Authority — received

## 6.50 `POAC_DESIGNATION` — Désignation du POAC — mandat écrit / POAC designation — written mandate

Partie émettrice : AGE — Agence maritime. Standard : OCIMF Ship to Ship Transfer Guide (2013) ; MARPOL annexe I, règle 41 / OCIMF Ship to Ship Transfer Guide (2013); MARPOL Annex I, regulation 41. Rôles émetteurs : AGE. Type de document : `STS_DOC`. Répond à : `M3:3.04`. Offert : gabarit M3 ou escale reliée. Orientation : portrait. Objet : Le mandat écrit désignant le POAC de l'opération STS, avec ses qualifications.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Navire partenaire / Partner vessel | PortCall.linked_call | texte | demi |
| Prestataire STS / STS service provider | CallParty PRE active | texte | demi |

**Section (champs) — Personne responsable de l'opération (POAC) / Person in overall advisory control (POAC)**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nom et prénom / Full name | — (à compléter sur le papier) | texte | demi |
| Employeur / Employer | — (à compléter sur le papier) | texte | demi |
| Brevet de capitaine / qualification / Master's licence / qualification | — (à compléter sur le papier) | texte | demi |
| Expérience STS (nombre d'opérations, types de navires) / STS experience (number of operations, ship types) | — (à compléter sur le papier) | texte | pleine |
| Formation STS suivie (organisme, date) / STS training completed (body, date) | — (à compléter sur le papier) | texte | demi |
| Contact (VHF, téléphone) / Contact (VHF, telephone) | — (à compléter sur le papier) | texte | demi |

**Section (texte) — Mandat / Mandate**

> L'agence, au nom des parties à l'opération, désigne la personne ci-dessus comme POAC de l'opération de transbordement. Le POAC conseille les deux capitaines sur l'approche, l'amarrage, le transfert et la séparation ; la responsabilité de la sécurité de chaque navire reste à son capitaine.
>
> *The agency, on behalf of the parties to the operation, appoints the person above as POAC of the transfer operation. The POAC advises both masters on approach, mooring, transfer and unmooring; the safety of each ship remains the responsibility of its master.*

> Les justificatifs de qualification sont joints au dossier STS de l'escale.
>
> *The qualification documents are attached to the STS file of the call.*


Note de section : OCIMF Ship to Ship Transfer Guide for Petroleum, Chemicals and Liquefied Gases (2013), chapitre 1.5 et 3 ; MARPOL annexe I, règle 41. / OCIMF Ship to Ship Transfer Guide for Petroleum, Chemicals and Liquefied Gases (2013), chapters 1.5 and 3; MARPOL Annex I, regulation 41.

**Signatures** : AGE — Agence / Agency · PRE — POAC — accepte le mandat / POAC — accepts the mandate · NAV — Capitaine / Master

## 6.51 `CARGO_DECLARATION` — Déclaration de cargaison (FAL 2) — arrivée / Cargo declaration (FAL 2) — arrival

Partie émettrice : AGE — Agence maritime. Standard : Convention FAL de l'OMI, formulaire 2 / IMO FAL Convention, form 2. Rôles émetteurs : AGE. Type de document : `CARGO_DECLARATION`. Répond à : `M1:1.18`, `MB1:B1.16`, `MC1:C1.13`, `MG1:G1.13`, `MR1:R1.11`, `MX1:X1.09`. Offert : gabarit M1 ou MB1 ou MC1 ou MG1 ou MR1 ou MX1. Orientation : portrait. Objet : La déclaration douanière de la cargaison déchargée (FAL 2), pré-remplie du produit et de la quantité de l'escale.

**Section (champs) — Navire et escale / Ship and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Mouvement / Movement | — (à compléter sur le papier) | liste : arrivée · départ | demi |
| Nom et type du navire / Name and type of ship | Vessel.name, vessel_type | texte | demi |
| Numéro OMI / IMO number | Vessel.imo | texte | demi |
| Indicatif / Call sign | Vessel.call_sign | texte | demi |
| Pavillon / Flag State of ship | Vessel.flag | texte | demi |
| Nom du capitaine / Name of master | — (à compléter sur le papier) | texte | demi |
| Port d'arrivée / de départ / Port of arrival / departure | Port.name | texte | demi |
| Date d'arrivée / de départ / Date of arrival / departure | PortCall.ata, eta | texte | demi |
| Dernier port / prochain port / Last port / next port | PortCall.last_port, next_port | texte | demi |
| Agent / Agent | PortCall.agency | texte | demi |

**Section (tableau) — Cargaison / Cargo**

Colonnes : N° de connaissement / B/L number · Description des marchandises (produit, grade) / Description of goods (product, grade) · Quantité (masse / volume) / Quantity (mass / volume) · Port de chargement / Port of loading · Port de déchargement / Port of discharge · Marques, observations / Marks, remarks.

Lignes préremplies : PortCall.product, quantity, last_port, next_port ; lignes vierges ajoutées : 3 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Compléments / Additional particulars**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Cargaison restant à bord (transit) / Cargo remaining on board (in transit) | — (à compléter sur le papier) | texte | demi |
| Date de fin des opérations / Date of completion of cargo operations | jalon TRANSFER_END | texte | demi |
| Déclaration douanière / manifeste n° / Customs declaration / manifest number | — (à compléter sur le papier) | texte | demi |
| Régime douanier / Customs procedure | — (à compléter sur le papier) | texte | demi |

Note de section : Modèle de la déclaration de cargaison, formulaire FAL 2 de l'OMI (Convention FAL, annexe, section 2) ; vrac liquide : une ligne par produit et par connaissement. / Model of the cargo declaration, IMO FAL form 2 (FAL Convention, annex, section 2); liquid bulk: one line per product and per bill of lading.

**Section (texte) — Déclaration / Declaration**

> Le capitaine (ou l'agent autorisé) certifie l'exactitude de la présente déclaration.
>
> *The master (or authorized agent) certifies this declaration to be correct.*


**Signatures** : AGE — Agent autorisé / Authorized agent · ADM — Douanes — visa / Customs — endorsement

## 6.52 `EXPORT_MANIFEST` — Manifeste et déclaration de cargaison (FAL 2) — départ / Outward manifest and cargo declaration (FAL 2) — departure

Partie émettrice : AGE — Agence maritime. Standard : Convention FAL de l'OMI, formulaire 2 (départ) / IMO FAL Convention, form 2 (departure). Rôles émetteurs : AGE. Type de document : `EXPORT_MANIFEST`. Répond à : `M2:2.18`, `MB2:B2.18`. Offert : gabarit M2 ou MB2. Orientation : portrait. Objet : Le manifeste de sortie et la déclaration d'exportation de la cargaison chargée (FAL 2).

**Section (champs) — Navire et escale / Ship and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Mouvement / Movement | — (à compléter sur le papier) | liste : arrivée · départ | demi |
| Nom et type du navire / Name and type of ship | Vessel.name, vessel_type | texte | demi |
| Numéro OMI / IMO number | Vessel.imo | texte | demi |
| Indicatif / Call sign | Vessel.call_sign | texte | demi |
| Pavillon / Flag State of ship | Vessel.flag | texte | demi |
| Nom du capitaine / Name of master | — (à compléter sur le papier) | texte | demi |
| Port d'arrivée / de départ / Port of arrival / departure | Port.name | texte | demi |
| Date d'arrivée / de départ / Date of arrival / departure | PortCall.ata, eta | texte | demi |
| Dernier port / prochain port / Last port / next port | PortCall.last_port, next_port | texte | demi |
| Agent / Agent | PortCall.agency | texte | demi |

**Section (tableau) — Cargaison / Cargo**

Colonnes : N° de connaissement / B/L number · Description des marchandises (produit, grade) / Description of goods (product, grade) · Quantité (masse / volume) / Quantity (mass / volume) · Port de chargement / Port of loading · Port de déchargement / Port of discharge · Marques, observations / Marks, remarks.

Lignes préremplies : PortCall.product, quantity, last_port, next_port ; lignes vierges ajoutées : 3 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Compléments / Additional particulars**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Cargaison restant à bord (transit) / Cargo remaining on board (in transit) | — (à compléter sur le papier) | texte | demi |
| Date de fin des opérations / Date of completion of cargo operations | jalon TRANSFER_END | texte | demi |
| Déclaration douanière / manifeste n° / Customs declaration / manifest number | — (à compléter sur le papier) | texte | demi |
| Régime douanier / Customs procedure | — (à compléter sur le papier) | texte | demi |

Note de section : Modèle de la déclaration de cargaison, formulaire FAL 2 de l'OMI (Convention FAL, annexe, section 2) ; vrac liquide : une ligne par produit et par connaissement. / Model of the cargo declaration, IMO FAL form 2 (FAL Convention, annex, section 2); liquid bulk: one line per product and per bill of lading.

**Section (texte) — Déclaration / Declaration**

> Le capitaine (ou l'agent autorisé) certifie l'exactitude de la présente déclaration.
>
> *The master (or authorized agent) certifies this declaration to be correct.*


**Signatures** : AGE — Agent autorisé / Authorized agent · ADM — Douanes — visa / Customs — endorsement

## 6.53 `FAL_STORES` — Provisions de bord et effets de l'équipage (FAL 3 et 4) / Ship's stores and crew's effects (FAL 3 and 4)

Partie émettrice : AGE — Agence maritime. Standard : Convention FAL de l'OMI, formulaires 3 et 4 / IMO FAL Convention, forms 3 and 4. Rôles émetteurs : AGE, NAV. Type de document : `FAL_FORMS`. Répond à : `M0:13`, `M8:8.05`. Offert : toujours. Orientation : portrait. Objet : Les déclarations des provisions de bord et des effets de l'équipage (FAL 3 et 4) remises aux douanes.

**Section (champs) — Navire et escale / Ship and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Mouvement / Movement | — (à compléter sur le papier) | liste : arrivée · départ | demi |
| Nom et type du navire / Name and type of ship | Vessel.name, vessel_type | texte | demi |
| Numéro OMI / IMO number | Vessel.imo | texte | demi |
| Indicatif / Call sign | Vessel.call_sign | texte | demi |
| Pavillon / Flag State of ship | Vessel.flag | texte | demi |
| Nom du capitaine / Name of master | — (à compléter sur le papier) | texte | demi |
| Port d'arrivée / de départ / Port of arrival / departure | Port.name | texte | demi |
| Date d'arrivée / de départ / Date of arrival / departure | PortCall.ata, eta | texte | demi |
| Dernier port / prochain port / Last port / next port | PortCall.last_port, next_port | texte | demi |
| Agent / Agent | PortCall.agency | texte | demi |

**Section (tableau) — Provisions de bord (FAL 3) / Ship's stores (FAL 3)**

Colonnes : Article / Name of article · Quantité / Quantity · Emplacement à bord / Location on board · Usage officiel / Official use.

Lignes préremplies : aucune ; lignes vierges ajoutées : 3 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Effets de l'équipage (FAL 4) / Crew's effects (FAL 4)**

Colonnes : N° / No. · Nom de famille, prénoms / Family name, given names · Fonction / Rank or rating · Effets soumis à droits ou à restriction / Effects liable to duty or restriction · Signature / Signature.

Lignes préremplies : aucune ; lignes vierges ajoutées : 8 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (texte) — Déclaration / Declaration**

> Le capitaine certifie que les provisions de bord et les effets déclarés ci-dessus sont exacts ; les provisions sous scellés sont tenues à la disposition des douanes.
>
> *The master certifies that the ship's stores and effects declared above are correct; bonded stores are kept at the disposal of customs.*


Note de section : Modèles des formulaires FAL 3 (provisions de bord) et FAL 4 (effets de l'équipage) de l'OMI. / Models of IMO FAL forms 3 (ship's stores) and 4 (crew's effects).

**Signatures** : NAV — Capitaine / Master · ADM — Douanes — visa / Customs — endorsement

## 6.54 `CREW_CHANGE_LIST` — Liste de relève d'équipage / Crew change list

Partie émettrice : AGE — Agence maritime. Standard : Convention FAL de l'OMI (relèves d'équipage) ; Convention STCW ; pratique de l'immigration / IMO FAL Convention (crew changes); STCW Convention; immigration practice. Rôles émetteurs : AGE. Type de document : `CREW_DOC`. Répond à : `M8:8.01`. Offert : gabarit M8. Orientation : portrait. Objet : La liste des embarquants et débarquants avec leurs documents, déposée pour la relève d'équipage.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Date de relève prévue / Planned crew change date | — (à compléter sur le papier) | texte | demi |
| Effectif minimal de sécurité (document n°) / Minimum safe manning (document no.) | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Embarquants / Joiners**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Nom et prénoms / Full name | texte | — |
| Fonction / Rank | texte | — |
| Nationalité / Nationality | texte | — |
| Passeport n° / validité / Passport no. / validity | texte | — |
| Visa / lettre de garantie / Visa / guarantee letter | texte | — |
| Brevet (STCW) n° / Certificate (STCW) no. | texte | — |
| Certificat médical valide ☐ / Valid medical certificate ☐ | liste : oui · non · sans objet | — |
| Vol / arrivée / Flight / arrival | texte | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 6 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Débarquants / Leavers**

Colonnes : Nom et prénoms / Full name · Fonction / Rank · Nationalité / Nationality · Passeport n° / validité / Passport no. / validity · Visa / transit / Visa / transit · Vol / départ / Flight / departure · Rapatriement organisé par / Repatriation arranged by.

Lignes préremplies : aucune ; lignes vierges ajoutées : 6 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Accompagnement / Arrangements**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Hébergement et transport / Accommodation and transport | — (à compléter sur le papier) | texte | demi |
| Laissez-passer demandés (nombre) / Passes requested (number) | — (à compléter sur le papier) | texte | demi |
| Agence de manning / armateur / Manning agency / owner | CallParty COM actives | texte | demi |
| Observations / Remarks | — (à compléter sur le papier) | texte | pleine |

Note de section : Documents contrôlés par l'immigration (passeports, visas), l'autorité maritime (brevets STCW, effectif minimal) et la santé (certificats médicaux) ; Convention FAL, section 3 (relèves d'équipage). / Documents checked by immigration (passports, visas), the maritime authority (STCW certificates, safe manning) and health (medical certificates); FAL Convention, section 3 (crew changes).

**Signatures** : AGE — Agence / Agency · NAV — Capitaine / Master · ADM — Immigration — visa / Immigration — endorsement

## 6.55 `BILL_OF_LADING` — Connaissement — données d'émission / Bill of lading — issuing data

Partie émettrice : AGE — Agence maritime. Standard : Pratique du commerce des hydrocarbures (connaissement de charte-partie, type CONGENBILL / BIMCO) ; Règles de La Haye-Visby / Oil trade practice (charter-party bill of lading, CONGENBILL / BIMCO type); Hague-Visby Rules. Rôles émetteurs : AGE. Type de document : `BILL_OF_LADING`. Répond à : `M2:2.17`, `MB2:B2.17`. Offert : gabarit M2 ou MB2. Orientation : portrait. Objet : Les données d'émission du connaissement, pré-remplies de la quantité convenue ; l'émission reste verrouillée par le point d'arrêt BL_ISSUE.

**Section (champs) — Parties / Parties**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Expéditeur (shipper) / Shipper | — (à compléter sur le papier) | texte | pleine |
| Destinataire (consignee) — à l'ordre de / Consignee — to the order of | — (à compléter sur le papier) | texte | pleine |
| Notifier (notify party) / Notify party | — (à compléter sur le papier) | texte | pleine |
| Armateur / transporteur / Carrier | CallParty COM actives | texte | demi |

**Section (champs) — Navire et voyage / Vessel and voyage**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, imo | texte | demi |
| Pavillon / Flag | Vessel.flag | texte | demi |
| Port de chargement / Port of loading | Port.name ou PortCall.last_port | texte | demi |
| Port de déchargement / Port of discharge | PortCall.next_port ou Port.name | texte | demi |
| Date d'embarquement (shipped on board) / Shipped on board date | PortCall.t1 (fin de transfert) | texte | demi |
| Voyage / Voyage | PortCall.voyage_number | texte | demi |

**Section (tableau) — Marchandises / Goods**

Colonnes : Description (produit, grade, spécification) / Description (product, grade, specification) · Quantité (masse) / Quantity (mass) · Volume à 15 °C / 60 °F / Volume at 15 °C / 60 °F · Densité à 15 °C / API / Density at 15 °C / API · Température / Temperature · Base du chiffre (bord / terre / inspecteur) / Basis of figure (ship / shore / surveyor).

Lignes préremplies : PortCall.product, quantity ; Measurement BL (valeurs bord, terre, inspecteur) ; lignes vierges ajoutées : 1 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Conditions / Terms**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Fret (payé d'avance / à destination) / Freight (prepaid / collect) | — (à compléter sur le papier) | texte | demi |
| Nombre d'originaux / Number of originals | — (à compléter sur le papier) | texte | demi |
| Charte-partie de référence (date) / Charter-party referred to (date) | — (à compléter sur le papier) | texte | demi |
| Clauses (poids inconnu, said to contain…) / Clauses (weight unknown, said to contain…) | — (à compléter sur le papier) | texte | pleine |
| Lieu et date d'émission / Place and date of issue | Port.name | texte | demi |
| Signé par (capitaine / agent pour le capitaine) / Signed by (master / agent for the master) | — (à compléter sur le papier) | texte | demi |

Note de section : Le connaissement est émis sur l'instruction documentaire écrite du mandant (tâche M2:2.16) et après accord sur la quantité : la plateforme refuse l'émission tant que le point d'arrêt BL_ISSUE n'est pas levé ; aucun rôle ne lève ce verrou. / The bill of lading is issued on the principal's written documentary instructions (task M2:2.16) and after agreement on the quantity: the platform refuses the issue until the BL_ISSUE hold point is cleared; no role lifts this lock.

**Signatures** : AGE — Agent, pour le capitaine / Agent, for the master · NAV — Capitaine / Master

## 6.56 `PORT_ACCOUNT` — Compte d'escale final (FDA) / Final disbursement account (FDA)

Partie émettrice : AGE — Agence maritime. Standard : Pratique de l'agence maritime (FONASBA — Standard Disbursement Account) / Shipping agency practice (FONASBA — Standard Disbursement Account). Rôles émetteurs : AGE. Type de document : `PORT_ACCOUNT`. Répond à : `M0:38`. Offert : toujours. Orientation : portrait. Objet : Le compte d'escale final transmis au mandant avec ses justificatifs.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Mandant (armateur / affréteur) / Principal (owner / charterer) | CallParty COM actives | texte | demi |
| Arrivée / départ / Arrival / departure | PortCall.ata, atd | texte | demi |

**Section (tableau) — Relevé des prestations / Statement of services**

Colonnes : Poste / Item · Prestataire / référence / Provider / reference · Base (durée, quantité) / Basis (duration, quantity) · Montant / Amount · Devise / Currency · Justificatif joint n° / Supporting document no..

Lignes préremplies : aucune ; lignes vierges ajoutées : 2 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Totaux / Totals**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Total des débours / Total disbursements | — (à compléter sur le papier) | texte | demi |
| Avance de fonds reçue / Advance received | — (à compléter sur le papier) | texte | demi |
| Solde dû / à rembourser / Balance due / refundable | — (à compléter sur le papier) | texte | demi |
| Coordonnées bancaires de l'agence / Agency bank details | — (à compléter sur le papier) | texte | pleine |

Note de section : Compte d'escale final (FDA) établi sur les justificatifs des prestataires et les durées du registre ; chaque justificatif est déposé comme document de l'escale (confidentialité N3 : mandant, agence). / Final disbursement account (FDA) built on the providers' supporting documents and the registry's durations; each supporting document is filed as a document of the call (N3: principal, agency).

**Signatures** : AGE — Agence / Agency · COM — Mandant — reçu / Principal — received

## 6.57 `BALLAST_NOTIFICATION` — Notification des eaux de ballast (BWRF) / Ballast water reporting form (BWRF)

Partie émettrice : NAV — Navire / capitaine. Standard : Convention BWM 2004 ; résolution OMI A.868(20), appendice 2 (Ballast Water Reporting Form) / BWM Convention 2004; IMO resolution A.868(20), appendix 2 (Ballast Water Reporting Form). Rôles émetteurs : NAV. Type de document : `BALLAST_NOTIFICATION`. Répond à : `M0:15`, `M5:5.02`, `M5:5.03`. Offert : toujours. Orientation : portrait. Objet : La notification des eaux de ballast à bord : volumes, origine, méthode de conformité, rejets prévus.

**Section (champs) — Navire / Vessel information**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nom / numéro OMI / Name / IMO number | Vessel.name, imo | texte | demi |
| Pavillon / Flag | Vessel.flag | texte | demi |
| Armateur / gestionnaire / Owner / manager | CallParty COM actives | texte | demi |
| Type / Type | Vessel.vessel_type | texte | demi |
| Jauge brute / port en lourd (t) / Gross tonnage / deadweight (t) | Vessel.dwt | texte | demi |
| Agent / Agent | PortCall.agency | texte | demi |
| Port d'arrivée / date / Arrival port / date | Port.name, PortCall.ata/eta | texte | demi |
| Dernier port / prochain port / Last port / next port | PortCall.last_port, next_port | texte | demi |
| Capacité totale de ballast (m³) / Total ballast water capacity (m³) | — (à compléter sur le papier) | texte | demi |
| Volume total de ballast à bord (m³) / Total ballast water on board (m³) | — (à compléter sur le papier) | texte | demi |
| Nombre de citernes de ballast / Total number of ballast tanks | — (à compléter sur le papier) | texte | demi |
| Citernes à rejeter dans le port (nombre) / Tanks to be discharged in port (number) | — (à compléter sur le papier) | texte | demi |

**Section (champs) — Gestion des eaux de ballast / Ballast water management**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Plan de gestion des eaux de ballast / Ballast water management plan | — (à compléter sur le papier) | liste : à bord et appliqué · à bord, non appliqué · absent | demi |
| Méthode de conformité / Compliance method | — (à compléter sur le papier) | liste ouverte (2 suggestions) | demi |
| Système de traitement (type, approbation) / Treatment system (type, approval) | — (à compléter sur le papier) | texte | pleine |
| État du système de traitement / Status of the treatment system | — (à compléter sur le papier) | liste : opérationnel · en dérogation | demi |
| Certificat international de gestion des eaux de ballast (validité) / International ballast water management certificate (validity) | — (à compléter sur le papier) | texte | demi |
| Registre des eaux de ballast à jour / Ballast water record book up to date | — (à compléter sur le papier) | liste : oui · non · sans objet | demi |

**Section (tableau) — Historique des eaux de ballast par citerne / Ballast water history per tank**

Colonnes : Citerne / cale / Tank / hold · Origine : date, port ou position, volume (m³), temp. (°C) / Source: date, port or position, volume (m³), temp. (°C) · Échange / traitement : date, position, volume (m³), méthode / Exchange / treatment: date, position, volume (m³), method · Rejet prévu : date, port ou position, volume (m³) / Intended discharge: date, port or position, volume (m³) · Nature (séparé, propre, souillé) / Nature (segregated, clean, dirty).

Lignes préremplies : aucune ; lignes vierges ajoutées : 8 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (texte) — Déclaration / Declaration**

> Le responsable de la gestion des eaux de ballast certifie que les renseignements ci-dessus sont exacts et que le registre des eaux de ballast en fait foi.
>
> *The responsible officer certifies that the above information is correct and that the ballast water record book bears it out.*


Note de section : Modèle du Ballast Water Reporting Form (résolution OMI A.868(20), appendice 2) adapté à la Convention BWM 2004 (règles B-4, D-1, D-2) ; à transmettre avant l'arrivée. / Model of the Ballast Water Reporting Form (IMO resolution A.868(20), appendix 2) adapted to the BWM Convention 2004 (regulations B-4, D-1, D-2); to be sent before arrival.

**Signatures** : NAV — Officier responsable des eaux de ballast / Responsible ballast water officer · CAP — Autorité — reçu / Authority — received

## 6.58 `DISCHARGE_PLAN` — Plan de déchargement et de ballastage / Discharge and ballast plan

Partie émettrice : NAV — Navire / capitaine. Standard : ISGOTT, 6e édition, chapitre 22 / ISGOTT, 6th edition, chapter 22. Rôles émetteurs : NAV. Type de document : `DISCHARGE_PLAN`. Répond à : `M1:1.02`. Offert : gabarit M1. Orientation : portrait. Objet : Le plan de déchargement et de ballastage remis au terminal avant la réunion pré-transfert.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Terminal / Terminal | CallParty TER active | texte | demi |
| Produit / quantité nominée / Product / nominated quantity | PortCall.product, quantity | texte | demi |

**Section (champs) — Paramètres du plan / Plan parameters**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Débit initial / maximal / de fin (m³/h) / Initial / maximum / topping-off rate (m³/h) | — (à compléter sur le papier) | texte | demi |
| Pression maximale au collecteur (bar) / Maximum manifold pressure (bar) | — (à compléter sur le papier) | texte | demi |
| Nombre de lignes et de pompes / Number of lines and pumps | — (à compléter sur le papier) | texte | demi |
| Température du produit (°C) / densité / Product temperature (°C) / density | — (à compléter sur le papier) | texte | demi |
| Tirant d'eau et assiette : début / fin (m) / Draft and trim: start / end (m) | — (à compléter sur le papier) | texte | demi |
| Stabilité (GM) et contraintes de structure (SF, BM) vérifiées / Stability (GM) and structural limits (SF, BM) checked | — (à compléter sur le papier) | liste : oui · non · sans objet | demi |
| Gaz inerte : O₂ (%) et pression des citernes / Inert gas: O₂ (%) and tank pressure | — (à compléter sur le papier) | texte | demi |
| Durée prévue (h) / Planned duration (h) | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Séquence de déchargement des citernes / Tank discharge sequence**

Colonnes : Ordre / Order · Citerne / Tank · Produit / Product · Quantité (m³ / t) / Quantity (m³ / t) · Creux final (m) / Final ullage (m) · Débit (m³/h) / Rate (m³/h) · Début / fin prévus / Planned start / end · Observations / Remarks.

Lignes préremplies : aucune ; lignes vierges ajoutées : 10 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Séquence de ballastage / déballastage simultané / Simultaneous ballasting / deballasting sequence**

Colonnes : Ordre / Order · Citerne de ballast / Ballast tank · Opération / Operation · Volume (m³) / Volume (m³) · Début / fin / Start / end · Observations / Remarks.

Lignes préremplies : aucune ; lignes vierges ajoutées : 5 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (texte) — Accord / Agreement**

> Le plan est établi par le chef de la cargaison sous l'autorité du capitaine et discuté avec le terminal à la réunion pré-transfert ; toute modification en cours d'opération est convenue entre les responsables de permanence et consignée.
>
> *The plan is prepared by the chief officer under the master's authority and discussed with the terminal at the pre-transfer meeting; any change during the operation is agreed between the persons on duty and recorded.*


Note de section : ISGOTT, 6e édition, chapitre 22 (plans de chargement et de déchargement) et 25 (réunion pré-transfert). / ISGOTT, 6th edition, chapter 22 (loading and discharge plans) and 25 (pre-transfer meeting).

**Signatures** : NAV — Chef de la cargaison / capitaine / Chief officer / master · TER — Terminal — accord / Terminal — agreed

## 6.59 `LOADING_PLAN` — Plan de chargement / Loading plan

Partie émettrice : NAV — Navire / capitaine. Standard : ISGOTT, 6e édition, chapitre 22 / ISGOTT, 6th edition, chapter 22. Rôles émetteurs : NAV. Type de document : `LOADING_PLAN`. Répond à : `M2:2.03`. Offert : gabarit M2. Orientation : portrait. Objet : Le plan de chargement : séquence, stabilité, contraintes de structure, tirant d'eau.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Terminal / Terminal | CallParty TER active | texte | demi |
| Produit / quantité nominée / Product / nominated quantity | PortCall.product, quantity | texte | demi |

**Section (champs) — Paramètres du plan / Plan parameters**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Débit initial / maximal / de fin (m³/h) / Initial / maximum / topping-off rate (m³/h) | — (à compléter sur le papier) | texte | demi |
| Pression maximale au collecteur (bar) / Maximum manifold pressure (bar) | — (à compléter sur le papier) | texte | demi |
| Nombre de lignes et de pompes / Number of lines and pumps | — (à compléter sur le papier) | texte | demi |
| Température du produit (°C) / densité / Product temperature (°C) / density | — (à compléter sur le papier) | texte | demi |
| Tirant d'eau et assiette : début / fin (m) / Draft and trim: start / end (m) | — (à compléter sur le papier) | texte | demi |
| Stabilité (GM) et contraintes de structure (SF, BM) vérifiées / Stability (GM) and structural limits (SF, BM) checked | — (à compléter sur le papier) | liste : oui · non · sans objet | demi |
| Gaz inerte : O₂ (%) et pression des citernes / Inert gas: O₂ (%) and tank pressure | — (à compléter sur le papier) | texte | demi |
| Durée prévue (h) / Planned duration (h) | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Séquence de chargement des citernes / Tank loading sequence**

Colonnes : Ordre / Order · Citerne / Tank · Produit / Product · Quantité (m³ / t) / Quantity (m³ / t) · Creux final (m) / Final ullage (m) · Débit (m³/h) / Rate (m³/h) · Début / fin prévus / Planned start / end · Observations / Remarks.

Lignes préremplies : aucune ; lignes vierges ajoutées : 10 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Séquence de ballastage / déballastage simultané / Simultaneous ballasting / deballasting sequence**

Colonnes : Ordre / Order · Citerne de ballast / Ballast tank · Opération / Operation · Volume (m³) / Volume (m³) · Début / fin / Start / end · Observations / Remarks.

Lignes préremplies : aucune ; lignes vierges ajoutées : 5 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (texte) — Accord / Agreement**

> Le plan est établi par le chef de la cargaison sous l'autorité du capitaine et discuté avec le terminal à la réunion pré-transfert ; toute modification en cours d'opération est convenue entre les responsables de permanence et consignée.
>
> *The plan is prepared by the chief officer under the master's authority and discussed with the terminal at the pre-transfer meeting; any change during the operation is agreed between the persons on duty and recorded.*


Note de section : ISGOTT, 6e édition, chapitre 22 (plans de chargement et de déchargement) et 25 (réunion pré-transfert). / ISGOTT, 6th edition, chapter 22 (loading and discharge plans) and 25 (pre-transfer meeting).

**Signatures** : NAV — Chef de la cargaison / capitaine / Chief officer / master · TER — Terminal — accord / Terminal — agreed

## 6.60 `LAST_CARGOES` — Déclaration des trois dernières cargaisons / Last three cargoes declaration

Partie émettrice : NAV — Navire / capitaine. Standard : Pratique des terminaux et du vetting (Q88, ISGOTT ch. 22.4) / Terminal and vetting practice (Q88, ISGOTT ch. 22.4). Rôles émetteurs : NAV. Type de document : `LAST_CARGOES`. Répond à : `M2:2.02`. Offert : gabarit M2. Orientation : portrait. Objet : La déclaration des trois dernières cargaisons par citerne et du nettoyage effectué, avant chargement.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit à charger / Product to be loaded | PortCall.product | texte | demi |
| Terminal / Terminal | CallParty TER active | texte | demi |

**Section (tableau) — Trois dernières cargaisons par citerne / Last three cargoes per tank**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Citerne / Tank | texte | — |
| Dernière cargaison (produit, port, date) / Last cargo (product, port, date) | texte | — |
| Avant-dernière / Second last | texte | — |
| Antépénultième / Third last | texte | — |
| Nettoyage effectué (méthode, date) / Cleaning carried out (method, date) | texte | — |
| État : inerté ☐ dégazé ☐ / Condition: inerted ☐ gas-free ☐ | liste : inerté · dégazé | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 12 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Lignes et pompes / Lines and pumps**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Dernier produit dans les lignes et pompes / Last product in lines and pumps | — (à compléter sur le papier) | texte | demi |
| Lignes purgées / rincées (méthode) / Lines drained / flushed (method) | — (à compléter sur le papier) | texte | demi |
| Revêtement des citernes / Tank coating | — (à compléter sur le papier) | texte | demi |
| Ségrégation prévue pour la cargaison / Segregation planned for the cargo | — (à compléter sur le papier) | texte | demi |

**Section (texte) — Déclaration / Declaration**

> Le capitaine déclare que les citernes désignées pour le chargement ont contenu les cargaisons ci-dessus et sont dans l'état indiqué ; l'inspection contradictoire des citernes et le certificat de propreté restent du ressort de l'inspecteur.
>
> *The master declares that the tanks nominated for loading carried the cargoes above and are in the stated condition; the joint tank inspection and the cleanliness certificate remain the surveyor's.*


Note de section : Exigence usuelle des terminaux et du vetting (questionnaire Q88 § cargo history ; ISGOTT ch. 22.4) : compatibilité du produit avec les cargaisons précédentes et le revêtement. / Usual terminal and vetting requirement (Q88 cargo history; ISGOTT ch. 22.4): compatibility of the product with the previous cargoes and the coating.

**Signatures** : NAV — Capitaine / Master · TER — Terminal — reçu / Terminal — received

## 6.61 `INERT_GAS_DECLARATION` — Déclaration d'inertage et de teneur en oxygène / Inert gas and oxygen content declaration

Partie émettrice : NAV — Navire / capitaine. Standard : SOLAS II-2 règle 16.3 ; code FSS chapitre 15 ; ISGOTT 6e édition, chapitre 7 / SOLAS II-2 regulation 16.3; FSS Code chapter 15; ISGOTT 6th edition, chapter 7. Rôles émetteurs : NAV. Type de document : `INERT_GAS_DECLARATION`. Répond à : `M1:1.04`, `M2:2.06`. Offert : gabarit M1 ou M2 ou M3 ou escale reliée. Orientation : portrait. Objet : La déclaration de l'état du gaz inerte et de la teneur en oxygène des citernes avant le transfert.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |
| Terminal / Terminal | CallParty TER active | texte | demi |

**Section (champs) — Système de gaz inerte / Inert gas system**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Type (gaz de combustion, générateur, azote) / Type (flue gas, generator, nitrogen) | — (à compléter sur le papier) | texte | demi |
| État du système de gaz inerte / Status of the inert gas system | — (à compléter sur le papier) | liste : en service · hors service | demi |
| Depuis / Since | — (à compléter sur le papier) | texte | demi |
| Teneur en O₂ du gaz délivré (%) / O₂ content of the gas delivered (%) | — (à compléter sur le papier) | texte | demi |
| Pression de dégagement / dépression (mbar) / P/V valve setting (mbar) | — (à compléter sur le papier) | texte | demi |
| Analyseurs d'oxygène étalonnés le / Oxygen analysers calibrated on | — (à compléter sur le papier) | texte | demi |
| Heure du relevé / Time of readings | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Relevé par citerne / Readings per tank**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Citerne / Tank | texte | — |
| O₂ (%) / O₂ (%) | texte | — |
| Pression (mbar) / Pressure (mbar) | texte | — |
| Teneur en hydrocarbures (% LEL / vol.) / Hydrocarbon content (% LEL / vol.) | texte | — |
| Inertée ☐ / Inerted ☐ | liste : oui · non · sans objet | — |
| Observations / Remarks | texte | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 12 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (texte) — Déclaration / Declaration**

> Le capitaine déclare que les citernes à cargaison sont inertées, que leur teneur en oxygène ne dépasse pas 8 % en volume et qu'une pression positive est maintenue ; en cas d'indisponibilité du système, aucune opération cargaison n'est entreprise sans l'accord écrit du terminal et de la capitainerie.
>
> *The master declares that the cargo tanks are inerted, that their oxygen content does not exceed 8 % by volume and that a positive pressure is maintained; should the system be unavailable, no cargo operation is undertaken without the written agreement of the terminal and the harbour master.*


Note de section : SOLAS II-2 règle 16.3 et FSS code ch. 15 (gaz inerte) ; ISGOTT 6e édition, chapitre 7 et liste de contrôle navire/terre, partie 1A. / SOLAS II-2 regulation 16.3 and FSS Code ch. 15 (inert gas); ISGOTT 6th edition, chapter 7 and ship/shore safety checklist, part 1A.

**Signatures** : NAV — Chef de la cargaison / capitaine / Chief officer / master · TER — Terminal — reçu / Terminal — received

## 6.62 `HOT_WORK_PERMIT` — Permis de travail par point chaud / Hot work permit

Partie émettrice : NAV — Navire / capitaine. Standard : ISGOTT 6e édition, chapitre 9 (modèle de permis de travail par point chaud) / ISGOTT 6th edition, chapter 9 (model hot work permit). Rôles émetteurs : NAV. Type de document : `HOT_WORK_PERMIT`. Répond à : `M7:7.06`. Offert : gabarit M7. Orientation : portrait. Objet : Le permis nominatif et limité dans le temps délivré par le capitaine pour les travaux par point chaud.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Autorisation de la capitainerie n° / Harbour master's authorization no. | Authorization HOT_WORK | texte | demi |
| Terminal informé / Terminal informed | CallParty TER active | texte | demi |

**Section (champs) — Travaux / Work**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Lieu exact (espace, pont, compartiment) / Exact location (space, deck, compartment) | — (à compléter sur le papier) | texte | pleine |
| Nature des travaux et outillage / Nature of the work and tools | — (à compléter sur le papier) | texte | pleine |
| Personnes autorisées (noms, fonctions) / Persons authorized (names, capacities) | — (à compléter sur le papier) | texte | pleine |
| Entreprise extérieure / Outside contractor | CallParty PRE active | texte | demi |
| Validité du permis : de / à (12 h maximum) / Permit validity: from / to (12 h maximum) | — (à compléter sur le papier) | texte | demi |
| Certificat de dégazage n° / validité / Gas-free certificate no. / validity | — (à compléter sur le papier) | texte | demi |

**Section (liste de contrôle) — Précautions / Precautions**

Colonnes à cocher : Fait / Done · S.O. / N/A ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| Espace et espaces adjacents dégazés ; atmosphère contrôlée : O₂ 20,9 %, hydrocarbures < 1 % LEL, toxiques dans les limites / Space and adjacent spaces gas-free; atmosphere tested: O₂ 20.9 %, hydrocarbons < 1 % LEL, toxics within limits |
| Citernes et lignes adjacentes isolées, obturées ou inertées ; résidus enlevés / Adjacent tanks and lines isolated, blanked or inerted; residues removed |
| Aucune opération cargaison, ballast, soutage ou dégazage simultanée / No simultaneous cargo, ballast, bunkering or gas-freeing operation |
| Veille incendie désignée, extincteurs et manche en pression sur place ; pendant les travaux et 60 min après / Fire watch designated, extinguishers and charged hose at hand; during the work and 60 min after |
| Équipement de travail contrôlé (câbles, bouteilles, détendeurs) ; mise à la terre / Work equipment checked (cables, cylinders, regulators); earthing |
| Communication avec la passerelle / salle de contrôle ; arrêt immédiat sur alarme / Communication with the bridge / control room; immediate stop on alarm |

**Section (tableau) — Mesures d'atmosphère répétées / Repeated atmosphere tests**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Heure / Time (`at`) | date et heure (jj/mm hh:mm) | — |
| Lieu / Location | texte | — |
| O₂ (%) / O₂ (%) | nombre | — |
| LEL (%) / LEL (%) | nombre | — |
| H₂S / CO (ppm) / H₂S / CO (ppm) | texte | — |
| Testé par / Tested by | texte | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 4 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre) ; ordre d'impression : colonne « Heure ».

**Section (texte) — Permis / Permit**

> Le capitaine délivre le présent permis, nominatif et limité dans le temps, aux conditions ci-dessus ; il est suspendu dès qu'une condition cesse d'être remplie. Il est délivré après l'autorisation écrite de la capitainerie et porté à la connaissance du terminal.
>
> *The master issues this permit, nominative and time-limited, on the conditions above; it is suspended as soon as a condition ceases to be met. It is issued after the harbour master's written authorization and brought to the terminal's attention.*


Note de section : ISGOTT 6e édition, chapitre 9 (travaux par point chaud) et modèle de permis ; code IGS/ISM de la compagnie. / ISGOTT 6th edition, chapter 9 (hot work) and model permit; the company's safety management system.

**Signatures** : NAV — Capitaine — délivre / Master — issues · NAV — Responsable des travaux / Person in charge of the work · TER — Terminal — informé / Terminal — informed

## 6.63 `ENCLOSED_SPACE_PERMIT` — Permis d'entrée en espace clos / Enclosed space entry permit

Partie émettrice : NAV — Navire / capitaine. Standard : Résolution OMI A.1050(27) ; ISGOTT 6e édition, chapitre 10 / IMO resolution A.1050(27); ISGOTT 6th edition, chapter 10. Rôles émetteurs : NAV. Type de document : `ENCLOSED_SPACE_PERMIT`. Répond à : `M6:6.06`. Offert : gabarit M6 ou M7. Orientation : portrait. Objet : Le permis nominatif et limité dans le temps délivré par le capitaine pour l'entrée dans un espace clos.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Terminal informé / Terminal informed | CallParty TER active | texte | demi |
| Permis n° / validité (de / à) / Permit no. / validity (from / to) | — (à compléter sur le papier) | texte | demi |

**Section (champs) — Espace et travaux / Space and work**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Espace à visiter / Space to be entered | — (à compléter sur le papier) | texte | demi |
| Motif de l'entrée / Reason for entry | — (à compléter sur le papier) | texte | demi |
| Personnes autorisées à entrer / Persons authorized to enter | — (à compléter sur le papier) | texte | pleine |
| Surveillant à l'extérieur / Attendant outside | — (à compléter sur le papier) | texte | demi |
| Équipement de sauvetage prêt (ARI, harnais, treuil) / Rescue equipment ready (SCBA, harness, hoist) | — (à compléter sur le papier) | texte | pleine |

**Section (liste de contrôle) — Préparation / Preparation**

Colonnes à cocher : Fait / Done · S.O. / N/A ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| Espace ventilé, isolé (vannes, lignes, électricité) et éclairé / Space ventilated, isolated (valves, lines, electricity) and lit |
| Atmosphère mesurée à plusieurs niveaux : O₂ 20,9 %, hydrocarbures < 1 % LEL, toxiques dans les limites / Atmosphere tested at several levels: O₂ 20.9 %, hydrocarbons < 1 % LEL, toxics within limits |
| Ventilation continue et mesures répétées convenues ; détecteur personnel porté / Continuous ventilation and repeat tests agreed; personal detector worn |
| Communication convenue (radio, signaux) ; passerelle informée / Communication agreed (radio, signals); bridge informed |

**Section (tableau) — Mesures d'atmosphère / Atmosphere tests**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Heure / Time (`at`) | date et heure (jj/mm hh:mm) | — |
| Niveau / Level | texte | — |
| O₂ (%) / O₂ (%) | nombre | — |
| LEL (%) / LEL (%) | nombre | — |
| H₂S / CO / autre (ppm) / H₂S / CO / other (ppm) | texte | — |
| Testé par / Tested by | texte | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 4 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre) ; ordre d'impression : colonne « Heure ».

**Section (texte) — Permis / Permit**

> Le capitaine autorise l'entrée aux conditions ci-dessus ; le permis est nominatif, limité dans le temps et annulé dès qu'une condition change. Personne n'entre pour secourir sans équipement respiratoire.
>
> *The master authorizes the entry on the conditions above; the permit is nominative, time-limited and cancelled as soon as a condition changes. No one enters to rescue without breathing apparatus.*


Note de section : Résolution OMI A.1050(27) — recommandations révisées sur l'entrée dans les espaces clos à bord ; ISGOTT 6e édition, chapitre 10. / IMO resolution A.1050(27) — revised recommendations for entering enclosed spaces aboard ships; ISGOTT 6th edition, chapter 10.

**Signatures** : NAV — Capitaine — délivre / Master — issues · NAV — Responsable de l'entrée / Person in charge of the entry

## 6.64 `INCIDENT_REPORT` — Déclaration d'événement à bord ou au poste / Declaration of an event on board or at the berth

Partie émettrice : NAV — Navire / capitaine. Standard : Pratique portuaire (déclaration d'événement de mer) ; code IGS ; Convention FAL (passagers clandestins) / Port practice (declaration of a marine event); ISM Code; FAL Convention (stowaways). Rôles émetteurs : AGE, INS, NAV, PRE, SVC, TER. Type de document : `INCIDENT_REPORT`. Répond à : `M8:8.07`. Offert : toujours. Orientation : portrait. Objet : La déclaration à la capitainerie de tout événement particulier : blessé, décès, passager clandestin, pollution, avarie.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Déclaré par (nom, fonction) / Declared by (name, capacity) | — (à compléter sur le papier) | texte | demi |
| Date et heure de l'événement / Date and time of the event | — (à compléter sur le papier) | texte | demi |

**Section (champs) — Événement / Event**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nature / Nature | — (à compléter sur le papier) | liste ouverte (6 suggestions) | pleine |
| Lieu (à bord, à quai, en rade) / Place (on board, alongside, in the roads) | poste ou zone de l'étape | texte | demi |
| Personnes concernées (nombre, nationalité) / Persons involved (number, nationality) | — (à compléter sur le papier) | texte | demi |
| Circonstances / Circumstances | — (à compléter sur le papier) | texte | pleine |
| Mesures prises à bord / Measures taken on board | — (à compléter sur le papier) | texte | pleine |
| Secours et autorités alertés (heure) / Rescue services and authorities alerted (time) | — (à compléter sur le papier) | texte | pleine |
| Conséquences sur l'opération / Consequences for the operation | — (à compléter sur le papier) | texte | demi |

**Section (champs) — Suites / Follow-up**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Rapport de mer / déclaration d'accident déposé (référence) / Sea protest / accident report filed (reference) | — (à compléter sur le papier) | texte | demi |
| Assureur / P&I informé / Insurer / P&I informed | — (à compléter sur le papier) | liste : oui · non · sans objet | demi |
| Enquête demandée par / Investigation requested by | — (à compléter sur le papier) | texte | demi |
| Pièces jointes (photos, témoignages) / Attachments (photos, statements) | — (à compléter sur le papier) | texte | demi |

Note de section : La déclaration est faite sans délai à la capitainerie, qui la transmet aux services compétents (santé, police, environnement) ; elle ne préjuge pas des responsabilités. / The declaration is made without delay to the harbour master, who passes it to the competent services (health, police, environment); it prejudges no liability.

**Signatures** : NAV — Capitaine ou déclarant / Master or declarant · CAP — Capitainerie — reçu / Harbour master — received

## 6.65 `VETTING_REQUEST` — Demande d'acceptation du navire — synthèse du vetting / Vessel acceptance request — vetting summary

Partie émettrice : TER — Terminal / dépôt. Standard : OCIMF SIRE 2.0 / CDI ; TMSA ; politique de vetting du terminal / OCIMF SIRE 2.0 / CDI; TMSA; the terminal's vetting policy. Rôles émetteurs : TER. Type de document : `VETTING_REPORT`. Répond à : `M0:06`. Offert : toujours. Orientation : portrait. Objet : La synthèse du vetting interne du terminal jointe à la demande d'acceptation du navire.

**Section (champs) — Navire proposé / Vessel proposed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nom / numéro OMI / Name / IMO number | Vessel.name, imo | texte | demi |
| Pavillon / type / année / Flag / type / year | Vessel.flag, vessel_type, built_year | texte | demi |
| Port en lourd (t) / LOA (m) / largeur (m) / Deadweight (t) / LOA (m) / beam (m) | Vessel.dwt, loa_m, beam_m | texte | demi |
| Armateur / gestionnaire / Owner / manager | CallParty COM actives | texte | demi |
| Société de classification / classe / Classification society / class | — (à compléter sur le papier) | texte | demi |
| Produit / quantité / Product / quantity | ServiceRequest.data, PortCall | texte | demi |
| Poste sollicité / Requested berth | ServiceRequest.data[requested_berth] | texte | demi |

**Section (champs) — Éléments du vetting / Vetting elements**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Rapport SIRE 2.0 / CDI — date, inspecteur, observations ouvertes / SIRE 2.0 / CDI report — date, inspector, open observations | ServiceRequest.data[inspection] | texte | pleine |
| Historique PSC (détentions, déficiences) — 36 mois / PSC history (detentions, deficiencies) — 36 months | ServiceRequest.data[psc_history] | texte | pleine |
| Trois dernières cargaisons / Last three cargoes | ServiceRequest.data[last_cargoes] | texte | pleine |
| Incidents, avaries, pollution — 5 ans / Incidents, casualties, pollution — 5 years | — (à compléter sur le papier) | texte | pleine |
| Âge, changements de pavillon ou de gestionnaire / Age, flag or manager changes | — (à compléter sur le papier) | texte | demi |
| Compatibilité avec le poste (dimensions, collecteur, défenses, tirant d'eau) / Compatibility with the berth (dimensions, manifold, fenders, draft) | — (à compléter sur le papier) | texte | pleine |
| Résultat du vetting interne et conditions proposées / Internal vetting result and proposed conditions | ServiceRequest.data[vetting_result] | texte | pleine |

**Section (texte) — Demande / Request**

> Le terminal demande à l'autorité portuaire l'acceptation du navire ci-dessus pour l'opération indiquée, au vu de son vetting interne dont le résultat est joint ; aucun poste n'est attribué à un navire non accepté.
>
> *The terminal requests the port authority to accept the vessel above for the stated operation, on the basis of its internal vetting whose result is attached; no berth is assigned to a vessel not accepted.*


Note de section : OCIMF SIRE 2.0 / CDI ; Tanker Management and Self Assessment (TMSA) ; politique de vetting du terminal. / OCIMF SIRE 2.0 / CDI; Tanker Management and Self Assessment (TMSA); the terminal's vetting policy.

**Signatures** : TER — Terminal — responsable vetting / Terminal — vetting officer · CAP — Autorité — reçu / Authority — received

## 6.66 `BERTH_READINESS` — Attestation de mise en sécurité du poste / Berth readiness and safety attestation

Partie émettrice : TER — Terminal / dépôt. Standard : ISGOTT 6e édition, chapitres 15–16 ; règlement d'exploitation du terminal / ISGOTT 6th edition, chapters 15–16; terminal operating regulations. Rôles émetteurs : TER. Type de document : `BERTH_READINESS`. Répond à : `M0:31`, `M1:1.03`. Offert : toujours. Orientation : portrait. Objet : L'attestation du terminal que le poste est prêt et mis en sécurité avant l'accostage.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| ETB / ATB / ETB / ATB | PortCall.atb, etb | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |

**Section (liste de contrôle) — Poste / Berth**

Colonnes à cocher : Fait / Done · S.O. / N/A ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| Poste libre, dégagé, éclairé ; défenses contrôlées / Berth free, clear, lit; fenders checked |
| Bras ou flexibles disponibles, contrôlés, à l'essai en date ; réducteurs adaptés au collecteur / Arms or hoses available, checked, tests in date; reducers fitted to the manifold |
| Bacs, lignes et vannes alignés ; creux disponible ou produit prêt / Tanks, lines and valves lined up; ullage available or product ready |
| Dalots et plateaux de rétention du quai obturés / vidés / Quay scuppers and drip trays plugged / emptied |
| Kit antipollution, barrage flottant et moyens de récupération disponibles / Spill kit, boom and recovery means available |
| Moyens incendie du poste prêts (lances, mousse, canons, hydrants en pression) / Berth fire-fighting means ready (hoses, foam, monitors, hydrants charged) |
| Dispositif d'arrêt d'urgence (ESD) armé et testé / Emergency shutdown (ESD) armed and tested |
| Accès et passerelle, éclairage, zone de sûreté et contrôle d'accès en place / Access and gangway, lighting, security zone and access control in place |
| Communication avec le navire convenue (VHF, téléphone) ; personnel de permanence désigné / Communication with the ship agreed (VHF, telephone); duty personnel assigned |
| Prévisions météo et marée compatibles avec les limites du poste / Weather and tide forecasts within the berth limits |

**Section (champs) — Attestation / Attestation**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Poste mis en sécurité le (date, heure) / Berth made safe on (date, time) | — (à compléter sur le papier) | texte | demi |
| Responsable du poste / Berth supervisor | — (à compléter sur le papier) | texte | demi |
| Réserves / Reservations | — (à compléter sur le papier) | texte | pleine |

Note de section : ISGOTT 6e édition, chapitre 15 et 16 (préparation du poste) et liste de contrôle navire/terre, partie 1B et 3 ; règlement d'exploitation du terminal. / ISGOTT 6th edition, chapters 15 and 16 (berth preparation) and ship/shore safety checklist, parts 1B and 3; terminal operating regulations.

**Signatures** : TER — Responsable du poste / Berth supervisor · CAP — Capitainerie — informée / Harbour master — informed

## 6.67 `SHORE_TANK_REPORT` — Relevé des bacs et compteurs à terre / Shore tank and meter measurement report

Partie émettrice : TER — Terminal / dépôt. Standard : API MPMS chapitres 3, 7 et 12 ; EI HM ; ASTM D1250 / API MPMS chapters 3, 7 and 12; EI HM; ASTM D1250. Rôles émetteurs : TER. Type de document : `SHORE_TANK_REPORT`. Répond à : `M1:1.06`, `M2:2.08`. Offert : gabarit M1 ou M2. Orientation : portrait. Objet : Le relevé des bacs récepteurs ou expéditeurs et des compteurs, avant et après le transfert.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / Product | PortCall.product | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |

**Section (champs) — Relevé / Measurement**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nature / Kind | — (à compléter sur le papier) | liste : avant transfert · après transfert | demi |
| Date et heure / Date and time | — (à compléter sur le papier) | date et heure | demi |
| Méthode / Method | — (à compléter sur le papier) | liste : jaugeage manuel · téléjaugeage (ATG) · compteurs | demi |
| Table de correction du volume (VCF) / Volume correction table (VCF) (`vcf_table`) | — (à compléter sur le papier) | liste : table 54B — produits raffinés (essences, kérosènes, gazoles, fiouls) · table 54A — pétroles bruts | demi |
| Tables de bac (date d'étalonnage) / Tank tables (calibration date) | — (à compléter sur le papier) | texte | demi |
| Inspecteur présent / Surveyor present | CallParty INS active | texte | demi |
| Opérateur terminal / Terminal operator | — (à compléter sur le papier) | texte | demi |

**Section (tableau `tanks`) — Bacs / Tanks**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Bac / Tank | texte | — |
| Niveau (mm) / Level (mm) | nombre | — |
| Eau libre (mm) / Free water (mm) | nombre | — |
| Temp. (°C) / Temp. (°C) (`temp`) | nombre | — |
| Densité à 15 °C / Density at 15 °C (`density`) | nombre | — |
| Volume brut (m³) / Gross volume (m³) (`gov`) | nombre | total |
| VCF / VCF (`vcf`) | nombre — calcul `vcf(vcf_table, density, temp)` (saisie possible) | — |
| Volume à 15 °C (m³) / Volume at 15 °C (m³) (`v15`) | nombre — calcul `mul(gov, vcf)` (saisie possible) | total |
| Masse (t) / Mass (t) (`mass`) | nombre — calcul `mul(v15, tm3(density))` (saisie possible) | total |

Lignes préremplies : saisie du terminal ; VCF de la table choisie (54A ou 54B, ASTM D1250-80) avec la température et la densité à 15 °C, volume à 15 °C = volume brut × VCF et masse = volume à 15 °C × densité, calculés quand ils ne sont pas saisis ; totaux calculés ; lignes vierges ajoutées : 8 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

Note de section : Quand ils ne sont pas saisis : le VCF est celui de la table choisie plus haut, avec la température et la densité à 15 °C du bac ; le volume à 15 °C et la masse (dans le vide) en découlent. Une valeur saisie l'emporte ; sans table choisie, aucun VCF n'est supposé. / When they are not typed: the VCF is that of the table chosen above, with the temperature and the density at 15 °C of the tank; the volume at 15 °C and the mass (in vacuum) follow. A typed value wins; with no table chosen, no VCF is supposed.

**Section (tableau `meters`) — Compteurs (le cas échéant) / Meters (if any)**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Compteur / Meter | texte | — |
| Index début / Opening reading (`opening`) | nombre | — |
| Index fin / Closing reading (`closing`) | nombre | — |
| Facteur / Meter factor (`factor`) | nombre | — |
| Volume (m³) / Volume (m³) (`volume`) | nombre — calcul `mul(sub(closing, opening), ifblank(factor, 1))` (saisie possible) | total |
| Étalonnage (date) / Calibration (date) | date | — |

Lignes préremplies : saisie du terminal ; volume = (index fin − index début) × facteur, calculé quand il n'est pas saisi ; lignes vierges ajoutées : 3 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Totaux / Totals**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Total bacs à 15 °C (m³) / Total tanks at 15 °C (m³) (`v15_total`) | somme des bacs | nombre — calcul `sum(tanks.v15)` (saisie possible) | demi |
| Masse totale des bacs (t) / Total mass of the tanks (t) (`mass_total`) | somme des bacs — masse dans le vide | nombre — calcul `sum(tanks.mass)` (saisie possible) | demi |
| Poids total des bacs (t, dans l'air) / Total weight of the tanks (t, in air) | table 56, méthode courte : masse − 0,0011 × volume à 15 °C | nombre — calcul `sub(mass_total, mul(0.0011, v15_total))` (saisie possible) | demi |
| Total compteurs (m³) / Total meters (m³) | somme des compteurs | nombre — calcul `sum(meters.volume)` (saisie possible) | demi |
| Lignes / Lines | — (à compléter sur le papier) | liste : pleines · vides | demi |
| Volume des lignes (m³) / Volume of the lines (m³) | — (à compléter sur le papier) | nombre | demi |
| Quantité terre retenue (unité) / Shore figure retained (unit) | — (à compléter sur le papier) | texte | demi |
| Observations / Remarks | — (à compléter sur le papier) | texte | pleine |

Note de section : API MPMS chapitres 3 (jaugeage), 7 (température), 12 (calculs) ; EI HM ; tables ASTM D1250. La quantité terre est saisie dans le registre (onglet Mesures) et comparée à la quantité bord. / API MPMS chapters 3 (gauging), 7 (temperature), 12 (calculations); EI HM; ASTM D1250 tables. The shore figure is entered in the registry (Quantities tab) and compared with the ship figure.

**Signatures** : TER — Terminal / Terminal · INS — Inspecteur — témoin / Surveyor — witness

## 6.68 `TERMINAL_RECEIPT` — Bon de réception du terminal / Terminal receipt

Partie émettrice : TER — Terminal / dépôt. Standard : Pratique des terminaux (outturn / discharge certificate) ; API MPMS chapitre 17 / Terminal practice (outturn / discharge certificate); API MPMS chapter 17. Rôles émetteurs : TER. Type de document : `TERMINAL_RECEIPT`. Répond à : `M1:1.17`. Offert : gabarit M1. Orientation : portrait. Objet : Le bon par lequel le terminal reconnaît la quantité reçue dans ses bacs.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / quantité nominée / Product / nominated quantity | PortCall.product, quantity | texte | demi |
| Début / fin du transfert / Transfer start / end | jalons TRANSFER_START, TRANSFER_END | texte | demi |

**Section (tableau) — Quantités du registre / Registry quantities**

Colonnes : Mesure / Measurement · Produit / Product · Unité / Unit · Bord / Ship · Terre / Shore · Inspecteur / Surveyor.

Lignes préremplies : Measurement et MeasurementValue (valeurs courantes par partie) ; lignes vierges ajoutées : 1 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Réception / Receipt**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Quantité reçue dans les bacs (unité, base de calcul) / Quantity received into tanks (unit, basis) | — (à compléter sur le papier) | texte | demi |
| Bacs récepteurs / Receiving tanks | — (à compléter sur le papier) | texte | demi |
| Température moyenne (°C) / densité à 15 °C / Average temperature (°C) / density at 15 °C | — (à compléter sur le papier) | texte | demi |
| Eau libre et sédiments (BS&W) / Free water and sediment (BS&W) | — (à compléter sur le papier) | texte | demi |
| Écart bord/terre (quantité, %) / Ship/shore difference (quantity, %) | — (à compléter sur le papier) | texte | demi |
| Écart au regard de la tolérance / Difference against the tolerance | — (à compléter sur le papier) | liste : dans la tolérance · hors tolérance — lettre de protestation | demi |
| Observations / Remarks | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Bon de réception / Receipt**

> Le terminal certifie avoir reçu du navire ci-dessus la quantité indiquée, relevée contradictoirement en présence de l'inspecteur ; le présent bon ne vaut pas accord sur les quantités qui font l'objet d'une contestation ouverte.
>
> *The terminal certifies that it received from the vessel above the stated quantity, measured jointly in the presence of the surveyor; this receipt is no agreement on quantities under an open dispute.*


**Signatures** : TER — Terminal / Terminal · NAV — Capitaine / Master · INS — Inspecteur / Surveyor

## 6.69 `SPM_INSPECTION` — Rapport d'inspection de la bouée (SPM) / SPM buoy inspection report

Partie émettrice : TER — Terminal / dépôt. Standard : OCIMF SMOG ; OCIMF GMPHOM (flexibles) / OCIMF SMOG; OCIMF GMPHOM (hoses). Rôles émetteurs : TER. Type de document : `SPM_DOC`. Répond à : `MA2:A2.01`. Offert : gabarit MA2. Orientation : portrait. Objet : Le rapport d'inspection de la bouée, des flexibles et du système d'amarrage avant l'escale.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Bouée / poste / Buoy / berth | PortCall.berth | texte | demi |
| Dernière inspection complète (date, organisme) / Last full inspection (date, body) | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Inspection avant l'escale / Pre-call inspection**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Élément / Item | texte | — |
| Contrôle effectué (méthode, date) / Check carried out (method, date) | texte | — |
| État : conforme ☐ réserve ☐ / Condition: compliant ☐ reservation ☐ | liste : conforme · réserve | — |
| Observations / Remarks | texte | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 2 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Conclusion / Conclusion**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Aptitude de la bouée à recevoir le navire / Fitness of the buoy to receive the vessel | — (à compléter sur le papier) | liste : apte · apte sous réserve · inapte | demi |
| Limites d'exploitation rappelées (houle, vent, courant) / Operating limits recalled (swell, wind, current) | — (à compléter sur le papier) | texte | demi |
| Inspecté par (nom, fonction) / Inspected by (name, capacity) | — (à compléter sur le papier) | texte | demi |
| Date et heure / Date and time | — (à compléter sur le papier) | texte | demi |

Note de section : OCIMF — Single Point Mooring Maintenance and Operations Guide (SMOG) et Guide to Purchasing, Manufacturing and Testing of Loading and Discharge Hoses for Offshore Moorings (GMPHOM). / OCIMF — Single Point Mooring Maintenance and Operations Guide (SMOG) and Guide to Purchasing, Manufacturing and Testing of Loading and Discharge Hoses for Offshore Moorings (GMPHOM).

**Signatures** : TER — Exploitant de la bouée / Buoy operator · CAP — Capitainerie — reçu / Harbour master — received

## 6.70 `DOUBLE_BANKING_STUDY` — Dossier d'accostage à couple — compatibilité, amarrage, déhalage d'urgence / Double banking file — compatibility, mooring, emergency unberthing

Partie émettrice : TER — Terminal / dépôt. Standard : OCIMF MEG4 ; OCIMF Ship to Ship Transfer Guide ; ISGOTT 6e édition, chapitre 23 / OCIMF MEG4; OCIMF Ship to Ship Transfer Guide; ISGOTT 6th edition, chapter 23. Rôles émetteurs : TER. Type de document : `DOUBLE_BANKING_DOC`. Répond à : `M9:9.03`, `M9:9.04`, `M9:9.06`, `M9:9.08`. Offert : gabarit M9 ou escale reliée. Orientation : portrait. Objet : L'étude de compatibilité, l'analyse d'amarrage, la matrice des opérations simultanées et le plan de déhalage d'urgence de l'accostage à couple.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Navire partenaire / Partner vessel | PortCall.linked_call | texte | demi |
| Configuration : ce navire / Configuration: this vessel | PortCall.link_kind | liste : intérieur · extérieur | demi |

**Section (tableau) — Compatibilité des deux navires / Compatibility of the two vessels**

Colonnes : Caractéristique / Particular · Ce navire / This vessel · Navire partenaire / Partner vessel · Compatible ☐ / réserve / Compatible ☐ / reservation.

Lignes préremplies : Vessel (ce navire et partenaire) : loa_m, beam_m, dwt ; lignes vierges ajoutées : 1 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Analyse d'amarrage du système combiné / Mooring analysis of the combined system**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Conditions extrêmes retenues (vent, houle, courant) / Extreme conditions considered (wind, swell, current) | — (à compléter sur le papier) | texte | pleine |
| Charges maximales dans les amarres et les défenses / Maximum loads in lines and fenders | — (à compléter sur le papier) | texte | demi |
| Méthode / logiciel et référence de l'étude / Method / software and study reference | — (à compléter sur le papier) | texte | demi |
| Seuils météo de la configuration (plus restrictifs) / Weather thresholds of the configuration (more restrictive) | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Matrice des opérations simultanées / Simultaneous operations matrix**

Colonnes : Opération / Operation · Navire intérieur / Inner vessel · Navire extérieur / Outer vessel · Autorisée ☐ / interdite ☐ / conditions / Allowed ☐ / prohibited ☐ / conditions.

Lignes préremplies : aucune ; lignes vierges ajoutées : 1 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Plan de déhalage d'urgence / Emergency unberthing plan**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Scénarios déclencheurs / Triggering scenarios | — (à compléter sur le papier) | texte | pleine |
| Moyens (remorqueurs, pilote, lamaneurs) et délais de mise en œuvre / Means (tugs, pilot, mooring gang) and lead times | — (à compléter sur le papier) | texte | pleine |
| Responsabilités nominatives (terminal, navires, capitainerie) / Named responsibilities (terminal, vessels, harbour master) | — (à compléter sur le papier) | texte | pleine |
| Ordre de largage et séquence / Release order and sequence | — (à compléter sur le papier) | texte | pleine |
| Plan d'accès, de coupée et d'évacuation des deux équipages / Access, gangway and evacuation plan of both crews | — (à compléter sur le papier) | texte | pleine |

Note de section : OCIMF Mooring Equipment Guidelines (MEG4) ; OCIMF Ship to Ship Transfer Guide (amarrage à couple) ; ISGOTT 6e édition, chapitre 23. / OCIMF Mooring Equipment Guidelines (MEG4); OCIMF Ship to Ship Transfer Guide (alongside mooring); ISGOTT 6th edition, chapter 23.

**Signatures** : TER — Terminal / Terminal · NAV — Capitaine — ce navire / Master — this vessel · NAV — Capitaine — navire partenaire / Master — partner vessel · CAP — Capitainerie / Harbour master

## 6.71 `SAMPLING_RECORD` — Procès-verbal d'échantillonnage / Sampling record

Partie émettrice : INS — Inspecteur et laboratoire. Standard : API MPMS chapitre 8 ; ISO 3170 / 3171 ; EI HM 23 / API MPMS chapter 8; ISO 3170 / 3171; EI HM 23. Rôles émetteurs : INS. Type de document : `SAMPLING_RECORD`. Répond à : `M1:1.07`. Offert : gabarit M1 ou M2 ou M3 ou escale reliée. Orientation : portrait. Objet : Le procès-verbal des échantillons prélevés, scellés et distribués.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / Product | PortCall.product | texte | demi |
| Inspecteur / Surveyor | CallParty INS active | texte | demi |

**Section (tableau `samples`) — Échantillons prélevés / Samples drawn**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| N° / No. (`n`) | nombre — calcul `add(ifblank(prev.n, 0), 1)` (toutes les lignes) | — |
| Point (citerne, bac, ligne, collecteur) / Point (tank, shore tank, line, manifold) | texte | — |
| Type (haut / milieu / bas / composite / continu) / Type (upper / middle / lower / composite / running) | liste ouverte (10 suggestions) | — |
| Heure / Time | date et heure (jj/mm hh:mm) | — |
| Volume / flacon / Volume / container | texte | — |
| N° de scellé / Seal number | texte | — |
| Destination (laboratoire, bord, terminal, rétention) / Distribution (laboratory, ship, terminal, retained) | liste ouverte (6 suggestions) | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 12 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Conditions de prélèvement / Sampling conditions**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Méthode (manuelle, automatique en ligne) / Method (manual, automatic in-line) | — (à compléter sur le papier) | texte | demi |
| Appareillage (préleveur, bouteille, flacons) / Equipment (sampler, bottle, containers) | — (à compléter sur le papier) | texte | demi |
| Température du produit (°C) / Product temperature (°C) | — (à compléter sur le papier) | texte | demi |
| Témoins (bord, terminal) / Witnesses (ship, terminal) | — (à compléter sur le papier) | texte | demi |
| Durée de conservation des échantillons de rétention / Retention period of retained samples | — (à compléter sur le papier) | texte | demi |
| Observations / Remarks | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Procès-verbal / Record**

> Les échantillons ci-dessus ont été prélevés, scellés et étiquetés contradictoirement ; leur distribution est consignée. L'échantillon MARPOL du soutage, le cas échéant, fait l'objet du bordereau du fournisseur.
>
> *The samples above were drawn, sealed and labelled jointly; their distribution is recorded. The MARPOL bunker sample, if any, is covered by the supplier's note.*


Note de section : API MPMS chapitre 8.1 (échantillonnage manuel) et 8.2 (automatique) ; ISO 3170 / 3171 ; EI HM 23. / API MPMS chapter 8.1 (manual sampling) and 8.2 (automatic); ISO 3170 / 3171; EI HM 23.

**Signatures** : INS — Inspecteur / Surveyor · NAV — Navire — témoin / Ship — witness · TER — Terminal — témoin / Terminal — witness

## 6.72 `QUANTITY_CERT` — Certificat de quantité / Certificate of quantity

Partie émettrice : INS — Inspecteur et laboratoire. Standard : API MPMS chapitres 11, 12 et 17 ; EI HM 28 / 50 ; ASTM D1250 / API MPMS chapters 11, 12 and 17; EI HM 28 / 50; ASTM D1250. Rôles émetteurs : INS. Type de document : `QQ_CERT`. Répond à : `M1:1.08`, `M1:1.16`, `M2:2.15`, `M3:3.14`. Offert : gabarit M1 ou M2 ou M3 ou escale reliée. Orientation : portrait. Objet : Le certificat de quantité de l'inspecteur, établi sur les jaugeages bord et terre du registre.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / Product | PortCall.product | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |

**Section (tableau) — Quantités du registre / Registry quantities**

Colonnes : Mesure / Measurement · Produit / Product · Unité / Unit · Bord / Ship · Terre / Shore · Inspecteur / Surveyor.

Lignes préremplies : Measurement et MeasurementValue (valeurs courantes par partie) ; lignes vierges ajoutées : 1 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Détermination de la quantité / Quantity determination**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Jaugeage initial bord (date, heure) / Initial ship gauging (date, time) | jalon TRANSFER_START | texte | demi |
| Jaugeage final bord (date, heure) / Final ship gauging (date, time) | jalon TRANSFER_END | texte | demi |
| Quantité bord (TCV / GSV / masse) avec VEF / Ship figure (TCV / GSV / mass) with VEF | — (à compléter sur le papier) | texte | demi |
| Facteur d'expérience navire (VEF) appliqué / Vessel experience factor (VEF) applied | — (à compléter sur le papier) | texte | demi |
| Quantité terre (bacs / compteurs) / Shore figure (tanks / meters) | — (à compléter sur le papier) | texte | demi |
| Eau libre, sédiments, OBQ / ROB / Free water, sediment, OBQ / ROB | — (à compléter sur le papier) | texte | demi |
| Densité à 15 °C / API et table de conversion / Density at 15 °C / API and conversion table | — (à compléter sur le papier) | texte | demi |
| Quantité certifiée (unité) / Certified quantity (unit) | — (à compléter sur le papier) | texte | demi |
| Écart bord/terre (quantité, %) et tolérance du port / Ship/shore difference (quantity, %) and port tolerance | — (à compléter sur le papier) | texte | demi |
| Observations / Remarks | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Certificat / Certificate**

> L'inspecteur certifie que la quantité ci-dessus a été déterminée contradictoirement selon les méthodes indiquées ; la plateforme ne désigne pas de valeur de référence, chaque partie conservant sa propre mesure au registre.
>
> *The surveyor certifies that the quantity above was determined jointly by the stated methods; the platform designates no reference value, each party keeping its own measurement in the registry.*


Note de section : API MPMS chapitre 17.1 (inspection des cargaisons maritimes), 11 et 12 (calculs) ; EI HM 28 / HM 50 ; tables ASTM D1250. / API MPMS chapter 17.1 (marine cargo inspection), 11 and 12 (calculations); EI HM 28 / HM 50; ASTM D1250 tables.

**Signatures** : INS — Inspecteur / Surveyor

## 6.73 `QUALITY_CERT` — Certificat de qualité — rapport d'analyse / Certificate of quality — analysis report

Partie émettrice : INS — Inspecteur et laboratoire. Standard : ISO/IEC 17025 (rapport d'essai) ; méthodes ISO / ASTM / EN / ISO/IEC 17025 (test report); ISO / ASTM / EN methods. Rôles émetteurs : INS. Type de document : `QUALITY_CERT`. Répond à : `M1:1.16`, `M2:2.07`. Offert : gabarit M1 ou M2 ou M3 ou M4 ou escale reliée. Orientation : portrait. Objet : Le rapport d'analyse du laboratoire et sa conclusion de conformité à la spécification.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit / grade / Product / grade | PortCall.product | texte | demi |
| Laboratoire / Laboratory | CallParty INS active | texte | demi |

**Section (champs) — Échantillon analysé / Sample analysed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Échantillon n° / scellé n° / Sample no. / seal no. | — (à compléter sur le papier) | texte | demi |
| Point et date de prélèvement / Sampling point and date | — (à compléter sur le papier) | texte | demi |
| Reçu au laboratoire le / Received at the laboratory on | — (à compléter sur le papier) | date et heure | demi |
| Spécification de référence (norme, contrat) / Reference specification (standard, contract) | — (à compléter sur le papier) | texte | demi |

**Section (tableau `tests`) — Résultats d'analyse / Analysis results**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Caractéristique / Property | texte | — |
| Méthode / Method | liste ouverte (31 suggestions) | — |
| Minimum / Minimum (`low`) | texte | — |
| Maximum / Maximum (`high`) | texte | — |
| Résultat / Result (`result`) | texte | — |
| Conformité / Conformity (`verdict`) | liste : conforme · hors limites — calcul `within(result, low, high)` (saisie possible) | — |

Lignes préremplies : essais du laboratoire ; conformité = résultat compris entre le minimum et le maximum saisis, quand ce sont des nombres — le laboratoire peut la saisir lui-même ; lignes vierges ajoutées : 2 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

Note de section : Le laboratoire ajoute ses propres essais (lignes), choisit ou écrit la méthode, saisit les limites de la spécification et le résultat. La conformité est calculée quand les limites et le résultat sont des nombres ; ce que le laboratoire saisit l'emporte. / The laboratory adds its own tests (rows), picks or writes the method, types the limits of the specification and the result. Conformity is computed when the limits and the result are numbers; what the laboratory types wins.

**Section (champs) — Conclusion / Conclusion**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Conclusion / Conclusion | — (à compléter sur le papier) | liste : conforme à la spécification · non conforme à la spécification | demi |
| Essais hors limites (nombre) / Tests outside limits (number) | tableau des résultats | nombre — calcul `ifblank(countif(tests.verdict, 'OFF'), 0)` | demi |
| Caractéristiques hors spécification, réserves / Properties out of specification, reservations | — (à compléter sur le papier) | texte | pleine |
| Analyste / responsable du laboratoire / Analyst / laboratory manager | — (à compléter sur le papier) | texte | demi |
| Date du rapport / Date of report | — (à compléter sur le papier) | date | demi |

Note de section : Rapport d'essai selon ISO/IEC 17025 ; méthodes ISO / ASTM / EN citées par caractéristique ; les spécifications sont celles du contrat ou de la norme nationale du produit. / Test report under ISO/IEC 17025; ISO / ASTM / EN methods cited per property; specifications are those of the contract or of the national product standard.

**Signatures** : INS — Laboratoire / Laboratory

## 6.74 `CLEANLINESS_CERT` — Certificat de propreté des citernes / Tank cleanliness certificate

Partie émettrice : INS — Inspecteur et laboratoire. Standard : Pratique de l'inspection des cargaisons ; ISGOTT 6e édition, chapitre 22.4 / Cargo inspection practice; ISGOTT 6th edition, chapter 22.4. Rôles émetteurs : INS. Type de document : `CLEANLINESS_CERT`. Répond à : `M2:2.04`. Offert : gabarit M2. Orientation : portrait. Objet : Le certificat de propreté des citernes délivré après l'inspection contradictoire, avant chargement.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit à charger / Product to be loaded | PortCall.product | texte | demi |
| Inspection le (date, heure) / Inspection on (date, time) | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Inspection des citernes / Tank inspection**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Citerne / Tank | texte | — |
| Dernière cargaison / Last cargo | texte | — |
| Méthode d'inspection (visuelle, wall-wash, mesure) / Inspection method (visual, wall-wash, measurement) | texte | — |
| Résultat / Result | texte | — |
| Acceptée ☐ refusée ☐ / Accepted ☐ rejected ☐ | liste : acceptée · refusée | — |
| Observations / Remarks | texte | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 12 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Lignes, pompes, collecteur / Lines, pumps, manifold**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Lignes et pompes inspectées / purgées / Lines and pumps inspected / drained | — (à compléter sur le papier) | texte | demi |
| Collecteur et réducteurs / Manifold and reducers | — (à compléter sur le papier) | texte | demi |
| Atmosphère des citernes lors de l'inspection (O₂, LEL) / Tank atmosphere during inspection (O₂, LEL) | — (à compléter sur le papier) | texte | demi |
| Réserves / Reservations | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Certificat / Certificate**

> L'inspecteur certifie que les citernes ci-dessus ont été inspectées contradictoirement et jugées aptes à recevoir le produit indiqué, sous les réserves mentionnées. Le certificat ne couvre que l'état constaté à l'heure de l'inspection.
>
> *The surveyor certifies that the tanks above were inspected jointly and found fit to receive the stated product, subject to the reservations noted. The certificate covers only the condition found at the time of inspection.*


Note de section : Pratique de l'inspection des cargaisons (tank cleanliness / dry certificate) ; ISGOTT 6e édition, chapitre 22.4 ; normes de propreté du produit (contrat, terminal). / Cargo inspection practice (tank cleanliness / dry certificate); ISGOTT 6th edition, chapter 22.4; product cleanliness standards (contract, terminal).

**Signatures** : INS — Inspecteur / Surveyor · NAV — Chef de la cargaison / Chief officer · TER — Terminal / Terminal

## 6.75 `EMPTY_TANKS_CERT` — Certificat de citernes vides — constat de ROB / Empty tanks certificate — ROB statement

Partie émettrice : INS — Inspecteur et laboratoire. Standard : API MPMS chapitre 17.1 et 17.4 ; pratique de l'inspection des cargaisons / API MPMS chapter 17.1 and 17.4; cargo inspection practice. Rôles émetteurs : INS. Type de document : `EMPTY_TANKS_CERT`. Répond à : `M1:1.14`. Offert : gabarit M1 ou M3 ou escale reliée. Orientation : portrait. Objet : Le constat contradictoire des quantités restant à bord après déchargement.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Produit déchargé / Product discharged | PortCall.product | texte | demi |
| Fin du déchargement / Completion of discharge | jalon TRANSFER_END | texte | demi |

**Section (tableau `rob`) — Reste à bord par citerne (ROB) / Remaining on board per tank (ROB)**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Citerne / Tank | texte | — |
| Sondage (mm) / Sounding (mm) | nombre | — |
| Liquide (m³) / Liquid (m³) (`liquid`) | nombre | total |
| Non liquide (m³) / Non-liquid (m³) (`solid`) | nombre | total |
| Pompable ☐ / non pompable ☐ / Pumpable ☐ / non-pumpable ☐ | liste : pompable · non pompable | — |
| Observations / Remarks | texte | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 12 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Totaux et conditions / Totals and conditions**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| ROB total liquide / non liquide (m³) / Total ROB liquid / non-liquid (m³) | — (à compléter sur le papier) | texte | demi |
| OBQ à l'arrivée (m³) pour comparaison / OBQ on arrival (m³) for comparison | — (à compléter sur le papier) | texte | demi |
| Assiette et gîte lors du sondage / Trim and list at sounding | — (à compléter sur le papier) | texte | demi |
| Lignes et pompes vidangées / Lines and pumps drained | — (à compléter sur le papier) | liste : oui · non · sans objet | demi |
| Contenu estimé des lignes et pompes (m³) / Estimated content of lines and pumps (m³) | — (à compléter sur le papier) | nombre | demi |
| Citernes vides au sens du contrat / Tanks empty within the meaning of the contract | — (à compléter sur le papier) | liste : oui · non · sans objet | demi |
| Seuil du contrat / Contract threshold | — (à compléter sur le papier) | texte | demi |
| Réserves (navire, terminal) / Reservations (ship, terminal) | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Constat / Statement**

> Le présent constat, établi contradictoirement, consigne les quantités restant à bord après déchargement ; il sert de base au calcul de la quantité livrée et à toute réclamation de ROB.
>
> *This joint statement records the quantities remaining on board after discharge; it is the basis of the delivered quantity calculation and of any ROB claim.*


Note de section : API MPMS chapitre 17.1 et 17.4 (OBQ / ROB) ; pratique de l'inspection des cargaisons (dry tank / empty tank certificate). / API MPMS chapter 17.1 and 17.4 (OBQ / ROB); cargo inspection practice (dry tank / empty tank certificate).

**Signatures** : INS — Inspecteur / Surveyor · NAV — Chef de la cargaison / Chief officer · TER — Terminal / Terminal

## 6.76 `GAS_FREE_CERT` — Certificat de dégazage / Gas-free certificate

Partie émettrice : INS — Inspecteur et laboratoire. Standard : ISGOTT 6e édition, chapitres 9–10 ; NFPA 306 ; résolution OMI A.1050(27) / ISGOTT 6th edition, chapters 9–10; NFPA 306; IMO resolution A.1050(27). Rôles émetteurs : INS. Type de document : `GAS_FREE_CERT`. Répond à : `M6:6.05`, `M7:7.05`. Offert : gabarit M6 ou M7. Orientation : portrait. Objet : Le certificat de dégazage des espaces contrôlés, avec sa durée de validité explicite.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Objet / Purpose | — (à compléter sur le papier) | liste ouverte (4 suggestions) | demi |
| Certificat n° / validité (de / à) / Certificate no. / validity (from / to) | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Espaces contrôlés / Spaces tested**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Espace / Space | texte | — |
| Heure / Time | date et heure (jj/mm hh:mm) | — |
| O₂ (% vol.) / O₂ (% vol.) | nombre | — |
| Hydrocarbures (% LEL) / Hydrocarbons (% LEL) | nombre | — |
| H₂S (ppm) / H₂S (ppm) | nombre | — |
| Benzène / autres toxiques (ppm) / Benzene / other toxics (ppm) | texte | — |
| Conclusion / Conclusion | texte | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 10 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Conditions / Conditions**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Appareils de mesure (type, n° de série, étalonnage) / Instruments (type, serial no., calibration) | — (à compléter sur le papier) | texte | pleine |
| Ventilation à maintenir / Ventilation to be maintained | — (à compléter sur le papier) | liste : oui · non · sans objet | demi |
| Nouvelles mesures toutes les (h) / New tests every (h) | — (à compléter sur le papier) | nombre | demi |
| Espaces adjacents couverts par le certificat / Adjacent spaces covered by the certificate | — (à compléter sur le papier) | texte | pleine |
| Restrictions / Restrictions | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Certificat / Certificate**

> L'inspecteur (chimiste maritime) certifie que les espaces ci-dessus, aux heures indiquées, sont : sûrs pour l'entrée ☐ / sûrs pour les travaux par point chaud ☐ / non sûrs ☐, aux conditions mentionnées. Le certificat cesse de valoir à l'expiration indiquée ou dès que les conditions changent.
>
> *The surveyor (marine chemist) certifies that the spaces above, at the stated times, are: safe for entry ☐ / safe for hot work ☐ / not safe ☐, on the conditions noted. The certificate lapses at the stated expiry or as soon as conditions change.*


Note de section : ISGOTT 6e édition, chapitres 9 et 10 ; NFPA 306 (Standard for the Control of Gas Hazards on Vessels) ; résolution OMI A.1050(27). / ISGOTT 6th edition, chapters 9 and 10; NFPA 306 (Standard for the Control of Gas Hazards on Vessels); IMO resolution A.1050(27).

**Signatures** : INS — Inspecteur / chimiste maritime / Surveyor / marine chemist · NAV — Capitaine — reçu / Master — received

## 6.77 `MOVEMENT_ORDER` — Ordre de mouvement — confirmation des services nautiques / Movement order — marine services confirmation

Partie émettrice : SVC — Services nautiques. Standard : Résolution OMI A.960(23) ; règlement des services nautiques du port / IMO resolution A.960(23); port marine services regulations. Rôles émetteurs : SVC. Type de document : `MOVEMENT_ORDER`. Répond à : `REQ:MARINE_SERVICES`, `M0:18`. Offert : toujours. Orientation : portrait. Objet : La confirmation des services nautiques réservés (pilote, remorqueurs, lamaneurs) et l'ordre de mouvement.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Autorisation de mouvement n° / validité / Movement authorization no. / validity | Authorization MOVEMENT | texte | demi |
| Demande de services n° / Service request no. | ServiceRequest MARINE_SERVICES | texte | demi |

**Section (champs) — Demande de services telle que déposée / Service request as filed**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Services demandés / Services requested | — (à compléter sur le papier) | texte | pleine |

**Section (champs) — Mouvement ordonné / Movement ordered**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nature / Kind | — (à compléter sur le papier) | liste : entrée · accostage · déhalage · sortie | demi |
| De / à / From / to | poste ou zone de l'étape | texte | demi |
| Heure prévue d'embarquement du pilote / Planned pilot boarding time | — (à compléter sur le papier) | texte | demi |
| Point d'embarquement du pilote / Pilot boarding point | — (à compléter sur le papier) | texte | demi |
| Pilote désigné / Pilot assigned | — (à compléter sur le papier) | texte | demi |
| Remorqueurs (noms, puissance, nombre) / Tugs (names, bollard pull, number) | — (à compléter sur le papier) | texte | demi |
| Lamaneurs (équipe, vedette) / Mooring gang (team, launch) | — (à compléter sur le papier) | texte | demi |
| Canal VHS de travail / Working VHF channel | — (à compléter sur le papier) | texte | demi |
| Tirant d'eau annoncé AV / AR (m) / Declared draft fwd / aft (m) | — (à compléter sur le papier) | texte | demi |
| Conditions (marée, courant, vent, visibilité) / Conditions (tide, current, wind, visibility) | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Ordre / Order**

> Les services nautiques confirment la réservation ci-dessus et ordonnent le mouvement aux conditions indiquées, sous couvert de l'autorisation de mouvement en vigueur. Le capitaine conserve la conduite et la responsabilité du navire ; le pilote le conseille.
>
> *The marine services confirm the booking above and order the movement on the stated conditions, under the movement authorization in force. The master keeps the conduct and the responsibility of the ship; the pilot advises.*


Note de section : Résolution OMI A.960(23) (pilotage) ; règlement des services nautiques du port. / IMO resolution A.960(23) (pilotage); port marine services regulations.

**Signatures** : SVC — Services nautiques / Marine services · NAV — Capitaine — reçu / Master — received · CAP — Capitainerie — informée / Harbour master — informed

## 6.78 `SERVICE_NOTE` — Bon de prestation de service / Service delivery note

Partie émettrice : SVC — Services nautiques. Standard : Pratique portuaire (bon de pilotage, de remorquage, de lamanage, de livraison) ; FONASBA (compte d'escale) / Port practice (pilotage, towage, mooring, delivery vouchers); FONASBA (disbursement account). Rôles émetteurs : PRE, SVC. Type de document : `SERVICE_NOTE`. Répond à : `REQ:MARINE_SERVICES`, `REQ:WASTE_COLLECTION`, `M8:8.06`, `MA2:A2.03`. Offert : toujours. Orientation : portrait. Objet : Le bon de prestation signé par le capitaine pour chaque service rendu (pilotage, remorquage, lamanage, eau, provisions, vedette).

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Prestataire / Provider | CallParty SVC ou PRE active | texte | demi |
| Commande / demande n° / Order / request no. | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Prestation / Service**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Service / Service | texte | — |
| Moyens (noms, nombre) / Means (names, number) | texte | — |
| Début / Start (`start`) | date et heure | — |
| Fin / End (`end`) | date et heure | — |
| Durée / quantité / Duration / quantity | texte — calcul `elapsed(start, end)` (saisie possible) | — |
| Observations / Remarks | texte | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 2 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Heures du registre / Registry times**

Colonnes : Événement / Event · Heure (UTC) / Time (UTC).

Lignes préremplies : jalons PILOT_ON_BOARD_ARR, FIRST_LINE, ALL_FAST, PILOT_ON_BOARD_DEP, LAST_LINE, DEPARTED ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Constat / Acknowledgement**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Prestation exécutée / Service performed | — (à compléter sur le papier) | liste : conformément à la commande · avec réserves | demi |
| Réserves (retard, attente, dommage) / Reservations (delay, waiting, damage) | — (à compléter sur le papier) | texte | pleine |
| Certificats joints (potabilité, étalonnage, agrément) / Certificates attached (potability, calibration, licence) | — (à compléter sur le papier) | texte | pleine |
| Représentant du prestataire (nom) / Provider's representative (name) | — (à compléter sur le papier) | texte | demi |

Note de section : Bon de prestation signé par le capitaine (ou l'agent) et le prestataire ; base de facturation du compte d'escale. Les heures de pilotage, d'amarrage et d'appareillage viennent du registre contradictoire. / Service note signed by the master (or the agent) and the provider; basis of the disbursement account. Pilotage, mooring and departure times come from the contradictory registry.

**Signatures** : SVC — Prestataire / Provider · NAV — Capitaine — reçu / Master — received · AGE — Agence — visa / Agency — endorsement

## 6.79 `WASTE_RECEIPT` — Bordereau de réception des déchets / Waste delivery receipt

Partie émettrice : PRE — Prestataires. Standard : Circulaire OMI MEPC.1/Circ.834/Rev.1, appendice 3 (MARPOL) / IMO circular MEPC.1/Circ.834/Rev.1, appendix 3 (MARPOL). Rôles émetteurs : PRE. Type de document : `WASTE_RECEIPT`. Répond à : `REQ:WASTE_COLLECTION`, `M0:32`, `M5:5.07`, `M6:6.07`. Offert : toujours. Orientation : portrait. Objet : Le bordereau par lequel l'installation de réception atteste les déchets reçus du navire.

**Section (champs) — Installation de réception / Reception facility**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nom et adresse de l'installation / du prestataire / Name and address of the facility / provider | CallParty PRE active | texte | pleine |
| Agrément (numéro, autorité, validité) / Licence (number, authority, validity) | — (à compléter sur le papier) | texte | demi |
| Moyen de collecte (camion, barge, conteneur) / Collection means (truck, barge, container) | — (à compléter sur le papier) | texte | demi |
| Port / Port | Port.name | texte | demi |
| Date et heure de la réception / Date and time of delivery | — (à compléter sur le papier) | texte | demi |

**Section (champs) — Navire / Ship**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nom / numéro OMI / Name / IMO number | Vessel.name, imo | texte | demi |
| Pavillon / Flag State | Vessel.flag | texte | demi |
| Jauge brute / Gross tonnage | — (à compléter sur le papier) | texte | demi |
| Armateur / exploitant / Owner / operator | — (à compléter sur le papier) | texte | demi |
| Agent / Agent | PortCall.agency | texte | demi |
| Notification préalable n° / date / Advance notification no. / date | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Déchets reçus / Waste delivered**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Type / Type | texte | — |
| Quantité reçue (m³) / Amount delivered (m³) (`amount`) | nombre | total |
| Observations (conteneurs, teneur en eau…) / Remarks (containers, water content…) | texte | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 1 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (texte) — Attestation / Attestation**

> L'installation de réception atteste avoir reçu du navire ci-dessus les quantités indiquées, qui seront traitées conformément à la réglementation applicable ; le capitaine en reporte la remise aux registres MARPOL du bord.
>
> *The reception facility attests that it received from the ship above the stated amounts, which will be handled in accordance with the applicable regulations; the master records the delivery in the ship's MARPOL record books.*


Note de section : Modèle du bordereau de réception des déchets, appendice 3 de la circulaire OMI MEPC.1/Circ.834/Rev.1 (installations de réception portuaires). / Model of the waste delivery receipt, appendix 3 of IMO circular MEPC.1/Circ.834/Rev.1 (port reception facilities).

**Signatures** : PRE — Installation de réception / Reception facility · NAV — Capitaine / Master

## 6.80 `BUNKER_CHECKLIST` — Liste de contrôle sécurité soutage / Bunkering safety checklist

Partie émettrice : PRE — Prestataires. Standard : ISGOTT 6e édition, chapitre 25.5 ; ISO 13739 ; MEPC.1/Circ.875/Add.1 / ISGOTT 6th edition, chapter 25.5; ISO 13739; MEPC.1/Circ.875/Add.1. Rôles émetteurs : NAV, PRE. Type de document : `BUNKER_CHECKLIST`. Répond à : `M4:4.03`, `M4:4.04`, `M4:4.05`. Offert : gabarit M4. Orientation : portrait. Objet : La liste de contrôle signée conjointement avant le soutage, avec l'agrément de l'avitailleur et les scellés du comptage.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Avitailleur / moyen (barge, camion) / Supplier / means (barge, truck) | CallParty PRE active | texte | demi |
| Autorisation de soutage n° / Bunkering authorization no. | Authorization BUNKERING | texte | demi |

**Section (champs) — Commande / Order**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Produit (grade) / quantité commandée (t) / Product (grade) / quantity ordered (t) | — (à compléter sur le papier) | texte | demi |
| Teneur en soufre max. (% m/m) / viscosité / point d'éclair / Max. sulphur (% m/m) / viscosity / flash point | — (à compléter sur le papier) | texte | demi |
| Débit maximal convenu (m³/h) / pression maximale (bar) / Agreed maximum rate (m³/h) / maximum pressure (bar) | — (à compléter sur le papier) | texte | demi |
| Citernes receveuses et séquence / Receiving tanks and sequence | — (à compléter sur le papier) | texte | demi |
| Agrément du soutier (n°, validité) / certification du moyen / Bunker supplier licence (no., validity) / barge certification | — (à compléter sur le papier) | texte | pleine |
| Système de comptage : scellés et vérification métrologique (date) / Metering system: seals and metrological verification (date) | — (à compléter sur le papier) | texte | pleine |

**Section (liste de contrôle) — Avant le soutage / Before bunkering**

Colonnes à cocher : Navire / Ship · Avitailleur / Supplier ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| Communication établie (VHF, signaux) ; procédure d'arrêt d'urgence convenue / Communication established (VHF, signals); emergency stop procedure agreed |
| Amarrage de la barge sûr ; défenses en place ; flexible supporté, certifié, à l'essai en date / Barge safely moored; fenders in place; hose supported, certified, test in date |
| Dalots obturés ; plateaux de rétention vides ; kit antipollution prêt des deux côtés / Scuppers plugged; drip trays empty; spill kit ready on both sides |
| Jaugeage initial contradictoire effectué ; compteurs relevés / Joint initial gauging done; meters read |
| Compatibilité avec l'opération cargaison en cours confirmée ; interdiction de fumer, sources d'ignition contrôlées / Compatibility with the cargo operation under way confirmed; no smoking, ignition sources controlled |
| Veille continue désignée (navire et avitailleur) ; manche incendie en pression / Continuous watch designated (ship and supplier); fire hose charged |

**Section (liste de contrôle) — Pendant et après / During and after**

Colonnes à cocher : Navire / Ship · Avitailleur / Supplier ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| Débit et pression dans les limites ; niveaux des citernes surveillés ; topping-off annoncé / Rate and pressure within limits; tank levels monitored; topping-off announced |
| Échantillon MARPOL prélevé en continu au point de réception, scellé et signé / MARPOL sample drawn continuously at the receiving point, sealed and signed |
| Jaugeage final contradictoire ; flexible purgé et déconnecté ; note de livraison signée / Joint final gauging; hose drained and disconnected; delivery note signed |

Note de section : ISGOTT 6e édition, chapitre 25.5 (liste de contrôle soutage) ; IMO MEPC.1/Circ.875/Add.1 (bonnes pratiques d'achat et de livraison de fioul) ; ISO 13739. / ISGOTT 6th edition, chapter 25.5 (bunkering checklist); IMO MEPC.1/Circ.875/Add.1 (fuel oil purchase and delivery good practice); ISO 13739.

**Signatures** : PRE — Avitailleur / Supplier · NAV — Chef mécanicien / Chief engineer

## 6.81 `STS_COMPATIBILITY` — Étude de compatibilité STS des deux navires / STS compatibility study of the two vessels

Partie émettrice : PRE — Prestataires. Standard : OCIMF Ship to Ship Transfer Guide (2013), chapitres 2, 4, 5 et 6 / OCIMF Ship to Ship Transfer Guide (2013), chapters 2, 4, 5 and 6. Rôles émetteurs : PRE. Type de document : `STS_DOC`. Répond à : `M3:3.05`, `M3:3.11`. Offert : gabarit M3 ou escale reliée. Orientation : portrait. Objet : L'étude de compatibilité des deux navires et le plan d'opération du prestataire STS.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Navire partenaire / Partner vessel | PortCall.linked_call | texte | demi |
| Prestataire STS / POAC / STS provider / POAC | CallParty PRE active | texte | demi |

**Section (tableau) — Caractéristiques comparées / Compared particulars**

Colonnes : Caractéristique / Particular · Ce navire / This vessel · Navire partenaire / Partner vessel · Compatible ☐ / mesure / Compatible ☐ / measure.

Lignes préremplies : Vessel (ce navire et partenaire) : loa_m, beam_m, dwt ; lignes vierges ajoutées : 1 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Plan d'opération / Operations plan**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Zone, mouillage ou en route ; navire manœuvrant / navire constant / Area, at anchor or under way; manoeuvring / constant heading ship | — (à compléter sur le papier) | texte | demi |
| Limites météo et critères d'abandon / Weather limits and abort criteria | — (à compléter sur le papier) | texte | demi |
| Défenses : type, taille, nombre, pression, certificats / Fenders: type, size, number, pressure, certificates | — (à compléter sur le papier) | texte | pleine |
| Flexibles : nombre, diamètre, longueur, pression d'essai, continuité, coupleur de rupture / Hoses: number, diameter, length, test pressure, continuity, breakaway coupling | — (à compléter sur le papier) | texte | pleine |
| Débits, pression, séquence ; communications / Rates, pressure, sequence; communications | — (à compléter sur le papier) | texte | demi |
| Conclusion / Conclusion | — (à compléter sur le papier) | liste : compatibles · compatibles sous conditions · incompatibles | demi |

Note de section : OCIMF Ship to Ship Transfer Guide for Petroleum, Chemicals and Liquefied Gases (2013), chapitres 2 (compatibilité), 4 (défenses), 5 (flexibles) et 6 (amarrage). / OCIMF Ship to Ship Transfer Guide for Petroleum, Chemicals and Liquefied Gases (2013), chapters 2 (compatibility), 4 (fenders), 5 (hoses) and 6 (mooring).

**Signatures** : PRE — Prestataire STS / POAC / STS provider / POAC · NAV — Capitaine — ce navire / Master — this vessel · NAV — Capitaine — navire partenaire / Master — partner vessel

## 6.82 `STS_EQUIPMENT` — Attestation des défenses et flexibles STS / STS fenders and hoses attestation

Partie émettrice : PRE — Prestataires. Standard : OCIMF Ship to Ship Transfer Guide (2013) ; ISO 17357 ; OCIMF GMPHOM 2009 / OCIMF Ship to Ship Transfer Guide (2013); ISO 17357; OCIMF GMPHOM 2009. Rôles émetteurs : PRE. Type de document : `STS_DOC`. Répond à : `M3:3.07`, `M3:3.08`, `M9:9.05`. Offert : gabarit M3 ou M9 ou escale reliée. Orientation : portrait. Objet : L'attestation des certificats et essais des défenses et des flexibles mis en œuvre.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Navire partenaire / Partner vessel | PortCall.linked_call | texte | demi |
| Prestataire STS / STS provider | CallParty PRE active | texte | demi |

**Section (tableau) — Défenses primaires et secondaires / Primary and secondary fenders**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Défense (n°, type) / Fender (no., type) | texte | — |
| Dimensions / énergie / Size / energy | texte | — |
| Pression de service (bar) / Working pressure (bar) | texte | — |
| Certificat (n°, organisme, date) / Certificate (no., body, date) | texte | — |
| Dernier essai / inspection / Last test / inspection | texte | — |
| Vérification physique ☐ / Physical check ☐ | liste : oui · non · sans objet | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 6 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Flexibles de transfert / Transfer hoses**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Flexible (n°) / Hose (no.) | texte | — |
| Diamètre / longueur / Diameter / length | texte | — |
| Pression d'essai (bar) / date / Test pressure (bar) / date | texte | — |
| Continuité électrique (date) / Electrical continuity (date) | texte | — |
| Certificat (n°) / Certificate (no.) | texte | — |
| Coupleur de rupture ☐ / Breakaway coupling ☐ | liste : oui · non · sans objet | — |

Lignes préremplies : aucune ; lignes vierges ajoutées : 6 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Autres équipements / Other equipment**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Aussières, manilles, bouées de défense / Hawsers, shackles, fender buoys | — (à compléter sur le papier) | texte | demi |
| Vedettes, remorqueurs d'assistance / Launches, assisting tugs | — (à compléter sur le papier) | texte | demi |
| Moyens antipollution déployables / Deployable pollution response means | — (à compléter sur le papier) | texte | demi |
| Vérifié par (nom, date) / Checked by (name, date) | — (à compléter sur le papier) | texte | demi |

Note de section : OCIMF Ship to Ship Transfer Guide (2013), chapitres 4 et 5 ; ISO 17357 (défenses pneumatiques) ; OCIMF GMPHOM 2009 (flexibles). / OCIMF Ship to Ship Transfer Guide (2013), chapters 4 and 5; ISO 17357 (pneumatic fenders); OCIMF GMPHOM 2009 (hoses).

**Signatures** : PRE — Prestataire STS / STS provider · NAV — Capitaine — reçu / Master — received

## 6.83 `RECEPTION_FACILITY` — Attestation d'agrément et de capacité de l'installation de réception / Reception facility licence and capacity attestation

Partie émettrice : PRE — Prestataires. Standard : MARPOL ; circulaire OMI MEPC.1/Circ.834/Rev.1 / MARPOL; IMO circular MEPC.1/Circ.834/Rev.1. Rôles émetteurs : PRE. Type de document : `CLEANING_DOC`. Répond à : `M6:6.02`. Offert : gabarit M5 ou M6. Orientation : portrait. Objet : L'attestation d'agrément et de capacité disponible de l'installation de réception pour l'escale.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Installation / prestataire / Facility / provider | CallParty PRE active | texte | demi |
| Opération demandée / Operation requested | — (à compléter sur le papier) | texte | demi |

**Section (champs) — Agrément et capacité / Licence and capacity**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Agrément (numéro, autorité, validité) / Licence (number, authority, validity) | — (à compléter sur le papier) | texte | demi |
| Types de déchets ou de résidus acceptés / Kinds of waste or residues accepted | — (à compléter sur le papier) | texte | pleine |
| Capacité disponible aux dates de l'escale (m³) / Capacity available on the call dates (m³) | — (à compléter sur le papier) | texte | demi |
| Moyens (barge, camions, bacs de réception, traitement) / Means (barge, trucks, reception tanks, treatment) | — (à compléter sur le papier) | texte | pleine |
| Délai de mise à disposition / Lead time | — (à compléter sur le papier) | texte | demi |
| Conditions (horaires, accès, tarif de référence) / Conditions (hours, access, reference tariff) | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Attestation / Attestation**

> Le prestataire atteste disposer de l'agrément et de la capacité ci-dessus pour recevoir les déchets, résidus ou effluents de l'escale, et s'engage à délivrer un bordereau de réception pour chaque remise.
>
> *The provider attests that it holds the licence and the capacity above to receive the call's waste, residues or effluents, and undertakes to issue a receipt for each delivery.*


Note de section : MARPOL (installations de réception adéquates) ; circulaire OMI MEPC.1/Circ.834/Rev.1 ; agrément de l'autorité environnementale. / MARPOL (adequate reception facilities); IMO circular MEPC.1/Circ.834/Rev.1; environmental authority licence.

**Signatures** : PRE — Installation de réception / Reception facility · AGE — Agence — reçu / Agency — received

## 6.84 `WORKS_CREW` — Dossier des intervenants extérieurs — qualifications, certificats, assurances / Outside contractors' file — qualifications, certificates, insurance

Partie émettrice : PRE — Prestataires. Standard : Code IGS ; ISGOTT 6e édition, chapitre 9 ; règlement du port (entreprises extérieures) / ISM Code; ISGOTT 6th edition, chapter 9; port regulations (outside contractors). Rôles émetteurs : PRE. Type de document : `WORKS_DOC`. Répond à : `M7:7.02`. Offert : gabarit M7. Orientation : portrait. Objet : Le dossier des intervenants extérieurs : qualifications, certificats et assurances avant les travaux.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Entreprise intervenante / Contractor | CallParty PRE active | texte | demi |
| Travaux (nature, lieu, période) / Works (nature, place, period) | — (à compléter sur le papier) | texte | pleine |

**Section (tableau) — Intervenants / Personnel**

Colonnes : Nom et prénom / Full name · Fonction / Capacity · Qualification / habilitation (n°, validité) / Qualification / authorization (no., validity) · Formation sécurité (ISGOTT, espace clos, point chaud) / Safety training (ISGOTT, enclosed space, hot work) · Pièce d'identité / Identity document.

Lignes préremplies : aucune ; lignes vierges ajoutées : 8 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Entreprise / Company**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Assurance responsabilité civile (assureur, police, validité) / Liability insurance (insurer, policy, validity) | — (à compléter sur le papier) | texte | pleine |
| Certifications (ISO 9001 / 45001, agrément chantier) / Certifications (ISO 9001 / 45001, yard licence) | — (à compléter sur le papier) | texte | demi |
| Matériel apporté à bord (liste, contrôles) / Equipment brought on board (list, checks) | — (à compléter sur le papier) | texte | pleine |
| Responsable des travaux à bord (contact) / Person in charge of the works on board (contact) | — (à compléter sur le papier) | texte | demi |

Note de section : Pièces exigées avant les travaux à bord ou à quai : qualification des intervenants, certificats, assurances ; le permis de travail reste délivré par le capitaine. / Documents required before works on board or at the quay: personnel qualifications, certificates, insurance; the work permit remains issued by the master.

**Signatures** : PRE — Entreprise intervenante / Contractor · NAV — Capitaine — reçu / Master — received

## 6.85 `CP_RECAP` — Nomination et extrait de charte-partie / Nomination and charter-party recap

Partie émettrice : COM — Armateur / affréteur. Standard : Pratique de l'affrètement pétrolier (ASBATANKVOY, SHELLVOY, BPVOY) ; BIMCO / Tanker chartering practice (ASBATANKVOY, SHELLVOY, BPVOY); BIMCO. Rôles émetteurs : COM. Type de document : `CP_RECAP`. Répond à : `M0:04`. Offert : toujours. Orientation : portrait. Objet : L'extrait de recap ou de charte-partie et les clauses d'escale que le mandant communique à l'agence.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Mandant (armateur / affréteur) / Principal (owner / charterer) | CallParty COM actives | texte | demi |
| Opération / quantité / Operation / quantity | PortCall.template_codes, quantity | texte | demi |

**Section (champs) — Charte-partie / Charter-party**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Type et date de la charte-partie (voyage, à temps) / Type and date of the charter-party (voyage, time) | — (à compléter sur le papier) | texte | demi |
| Affréteur / armateur disposant / Charterer / disponent owner | — (à compléter sur le papier) | texte | demi |
| Laycan (de / à) / Laycan (from / to) | — (à compléter sur le papier) | texte | demi |
| Ports de chargement et de déchargement / Loading and discharge ports | — (à compléter sur le papier) | texte | demi |
| Cargaison (produit, quantité, tolérance) / Cargo (product, quantity, tolerance) | — (à compléter sur le papier) | texte | pleine |
| Débit de pompage garanti / pression / Guaranteed pumping rate / pressure | — (à compléter sur le papier) | texte | demi |
| Temps de planche (heures) ; NOR : délai et conditions / Laytime (hours); NOR: notice time and conditions | — (à compléter sur le papier) | texte | pleine |
| Surestaries (taux) / dispatch / Demurrage (rate) / despatch | — (à compléter sur le papier) | texte | demi |
| Clauses d'escale (agents, frais, douane, heures exclues) / Port-call clauses (agents, costs, customs, excepted periods) | — (à compléter sur le papier) | texte | pleine |

**Section (champs) — Nomination / Nomination**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire nommé et accepté le / Vessel nominated and accepted on | — (à compléter sur le papier) | texte | demi |
| Terminal / réceptionnaire / Terminal / receiver | CallParty TER actives | texte | demi |
| Inspecteur désigné / Surveyor appointed | CallParty INS active | texte | demi |
| Agent nommé par / Agent appointed by | PortCall.agency | texte | demi |
| Instructions particulières (échantillonnage, documents, scellés) / Special instructions (sampling, documents, seals) | — (à compléter sur le papier) | texte | pleine |

Note de section : Extrait communiqué à l'agence pour l'escale ; les clauses non reproduites restent celles de la charte-partie signée (BIMCO / ASBATANKVOY / SHELLVOY ou autre formule). / Extract provided to the agency for the call; clauses not reproduced remain those of the signed charter-party (BIMCO / ASBATANKVOY / SHELLVOY or other form).

**Signatures** : COM — Mandant / Principal · AGE — Agence — reçu / Agency — received

## 6.86 `DOC_INSTRUCTIONS` — Instruction documentaire du mandant (connaissement) / Principal's documentary instructions (bill of lading)

Partie émettrice : COM — Armateur / affréteur. Standard : Pratique du commerce des hydrocarbures ; Règles de La Haye-Visby / Oil trade practice; Hague-Visby Rules. Rôles émetteurs : COM. Type de document : `DOC_INSTRUCTIONS`. Répond à : `M2:2.16`, `MB2:B2.16`. Offert : gabarit M2 ou MB2. Orientation : portrait. Objet : L'instruction écrite du mandant pour l'émission du connaissement et des documents de cargaison.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Mandant / Principal | CallParty COM actives | texte | demi |
| Produit / quantité / Product / quantity | PortCall.product, quantity | texte | demi |

**Section (champs) — Connaissement / Bill of lading**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Expéditeur (shipper) / Shipper | — (à compléter sur le papier) | texte | pleine |
| Destinataire (consignee) — à l'ordre de / Consignee — to the order of | — (à compléter sur le papier) | texte | pleine |
| Notifier / Notify party | — (à compléter sur le papier) | texte | pleine |
| Nombre d'originaux et de copies / Number of originals and copies | — (à compléter sur le papier) | texte | demi |
| Base du chiffre / Basis of figure | — (à compléter sur le papier) | liste : terre · bord · inspecteur | demi |
| Description des marchandises (libellé exact) / Description of goods (exact wording) | — (à compléter sur le papier) | texte | pleine |
| Port de déchargement / destination / Port of discharge / destination | — (à compléter sur le papier) | texte | demi |
| Mentions de fret ; clauses à insérer / Freight terms; clauses to insert | — (à compléter sur le papier) | texte | pleine |
| Remise des originaux à (personne, adresse) / Originals to be delivered to (person, address) | — (à compléter sur le papier) | texte | pleine |

**Section (champs) — Autres documents demandés / Other documents requested**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Certificats de quantité et de qualité (destinataires) / Certificates of quantity and quality (recipients) | — (à compléter sur le papier) | texte | demi |
| Certificat d'origine, facture, liste de colisage / Certificate of origin, invoice, packing list | — (à compléter sur le papier) | texte | demi |
| Reçu du capitaine (mate's receipt), time sheet, rapport des faits / Mate's receipt, time sheet, statement of facts | — (à compléter sur le papier) | texte | demi |
| Lettre de protestation à émettre si / Letter of protest to be issued if | — (à compléter sur le papier) | texte | demi |

**Section (texte) — Instruction / Instruction**

> Le mandant donne à l'agence l'instruction écrite d'émettre, pour le compte du capitaine, le connaissement selon les mentions ci-dessus. L'émission n'intervient qu'après accord sur la quantité ; toute divergence est signalée au mandant avant signature.
>
> *The principal instructs the agency in writing to issue, for the master, the bill of lading with the particulars above. The issue takes place only after agreement on the quantity; any discrepancy is reported to the principal before signature.*


Note de section : FLX-CDC-001 EF-7.4 — verrou du connaissement : l'instruction documentaire écrite (tâche M2:2.16) est l'une des conditions du point d'arrêt BL_ISSUE. / FLX-CDC-001 EF-7.4 — bill of lading lock: the written documentary instruction (task M2:2.16) is one of the conditions of the BL_ISSUE hold point.

**Signatures** : COM — Mandant / Principal · AGE — Agence — reçu / Agency — received

## 6.87 `INSURANCE` — Confirmation des couvertures d'assurance / Insurance cover confirmation

Partie émettrice : COM — Armateur / affréteur. Standard : Pratique du P&I et de l'assurance maritime ; OCIMF Ship to Ship Transfer Guide (assurances) / P&I and marine insurance practice; OCIMF Ship to Ship Transfer Guide (insurance). Rôles émetteurs : COM. Type de document : `INSURANCE`. Répond à : `M3:3.09`, `M9:9.10`. Offert : gabarit M3 ou M9 ou escale reliée. Orientation : portrait. Objet : La confirmation des couvertures d'assurance des navires et du prestataire pour l'opération STS ou à couple.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Navire partenaire / Partner vessel | PortCall.linked_call | texte | demi |
| Prestataire STS / terminal / STS provider / terminal | CallParty PRE ou TER | texte | demi |

**Section (tableau) — Couvertures / Covers**

Colonnes : Assuré / Insured · Nature (P&I, corps et machines, RC prestataire, pollution) / Kind (P&I, hull and machinery, provider's liability, pollution) · Assureur / club / Insurer / club · Police / certificat n° / Policy / certificate no. · Validité / Validity · Plafond / Limit.

Lignes préremplies : Vessel, PortCall.linked_call, CallParty PRE ; lignes vierges ajoutées : 2 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Confirmation / Confirmation**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Opération couverte / Operation covered | — (à compléter sur le papier) | liste ouverte (2 suggestions) | demi |
| Clauses particulières (STS clause, knock-for-knock) / Special clauses (STS clause, knock-for-knock) | — (à compléter sur le papier) | texte | pleine |
| Certificat CLC / Bunkers / assurance pollution (n°, validité) / CLC / Bunkers / pollution insurance certificate (no., validity) | — (à compléter sur le papier) | texte | pleine |
| Confirmé par (nom, fonction) / Confirmed by (name, capacity) | — (à compléter sur le papier) | texte | demi |

Note de section : Les attestations des assureurs sont jointes au dossier ; la confirmation du mandant ne se substitue pas aux certificats d'assurance statutaires du navire (CLC 1992, Convention Bunkers 2001). / The insurers' certificates are attached to the file; the principal's confirmation does not replace the ship's statutory insurance certificates (CLC 1992, Bunkers Convention 2001).

**Signatures** : COM — Mandant / Principal · AGE — Agence — reçu / Agency — received

## 6.88 `LOI` — Lettre de garantie — livraison sans connaissement original / Letter of indemnity — delivery without original bill of lading

Partie émettrice : COM — Armateur / affréteur. Standard : Formules types du Groupe international des clubs P&I (LOI A / B) / International Group of P&I Clubs standard forms (LOI A / B). Rôles émetteurs : COM. Type de document : `LOI`. Répond à : —. Offert : gabarit M1 ou M3 ou escale reliée. Orientation : portrait. Objet : La lettre de garantie remise à l'armateur pour une livraison sans présentation du connaissement original.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Destinataire (armateur / capitaine) / Addressee (owner / master) | — (à compléter sur le papier) | texte | pleine |
| Date / Date | — (à compléter sur le papier) | texte | demi |

**Section (champs) — Cargaison et livraison demandée / Cargo and delivery requested**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Cargaison (produit, quantité) / Cargo (product, quantity) | PortCall.product, quantity | texte | demi |
| Connaissement(s) n° / date / port de chargement / Bill(s) of lading no. / date / port of loading | — (à compléter sur le papier) | texte | pleine |
| Livrer à (réceptionnaire) / Deliver to (receiver) | CallParty TER actives | texte | demi |
| Lieu de livraison / Place of delivery | Port.name | texte | demi |
| Motif / Reason | — (à compléter sur le papier) | liste : originaux non parvenus · port autre que celui du connaissement | demi |

**Section (texte) — Engagement / Undertaking**

> En contrepartie de la livraison de la cargaison sans présentation des connaissements originaux, le soussigné s'engage à indemniser l'armateur, le capitaine et leurs assureurs de toute responsabilité, perte, dommage ou dépense résultant de cette livraison, à fournir les fonds nécessaires à la défense de toute action, à procurer la mainlevée de toute saisie du navire et à remettre les originaux dès réception.
>
> *In consideration of delivering the cargo without production of the original bills of lading, the undersigned undertakes to indemnify the owner, the master and their insurers against any liability, loss, damage or expense arising from such delivery, to provide funds for the defence of any claim, to secure the release of the vessel from any arrest and to surrender the originals as soon as received.*

> Le présent engagement est régi par le droit désigné au contrat et prend fin à la remise des originaux.
>
> *This undertaking is governed by the law designated in the contract and ends on surrender of the originals.*


Note de section : Structure des lettres de garantie types du Groupe international des clubs P&I (formules A / B, livraison sans connaissement, livraison dans un port autre) ; à signer par le mandant et, le cas échéant, contresigner par une banque. / Structure of the International Group of P&I Clubs standard letters of indemnity (forms A / B, delivery without bill of lading, delivery at another port); signed by the principal and, where required, countersigned by a bank.

**Signatures** : COM — Mandant (réceptionnaire / affréteur) / Principal (receiver / charterer) · COM — Banque — contresignature (le cas échéant) / Bank — countersignature (if required) · AGE — Agence — reçu pour l'armateur / Agency — received for the owner

## 6.89 `PAEC` — Échange d'informations avant l'arrivée (PAEC) / Pre-arrival exchange of information (PAEC)

Partie émettrice : NAV — Navire / capitaine. Standard : ISGOTT, 6e édition, 22.2 — échange d'informations navire / terminal avant l'arrivée / ISGOTT, 6th edition, 22.2 — pre-arrival ship / terminal exchange of information. Rôles émetteurs : AGE, NAV, TER. Type de document : `PAEC`. Répond à : `M0:02`. Offert : toujours. Orientation : portrait. Objet : Les informations que le navire et le terminal échangent 72 h avant l'arrivée, point par point, avec les confirmations d'ETA et les documents attendus.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |
| Cargaison / quantité / Cargo / quantity | PortCall.product, quantity | texte | demi |

**Section (texte) — Objet / Purpose**

> Au moins 72 heures avant l'arrivée, ou dès le départ du dernier port, le navire communique au terminal les informations ci-dessous (ISGOTT 22.2) ; le terminal communique les siennes. L'ETA est confirmée à 72, 48, 36 et 24 heures de la station de pilotage.
>
> *At least 72 hours before arrival, or after departure from the last port, the ship gives the terminal the information below (ISGOTT 22.2); the terminal gives its own. The ETA is confirmed 72, 48, 36 and 24 hours before the pilot station.*


**Section (tableau) — Informations échangées / Information exchanged**

Colonnes : Réf. / Ref. · Information / Information · Demandé au navire — réponse / Requested from ship — answer · Demandé au terminal — réponse / Requested from shore — answer.

Lignes préremplies : Vessel (nom, indicatif, pavillon, LOA, largeur, tirant d'eau, déplacement, hauteur de collecteur, SWL grue), PortCall (ETA, produit, quantité, poste), CallParty TER ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Confirmations de l'ETA / ETA confirmations**

Colonnes : Préavis / Notice · Échéance (UTC) / Due (UTC) · ETA confirmée / ETA confirmed · Par / canal / By / channel.

Lignes préremplies : PortCall.eta − 72 / 48 / 36 / 24 h ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Documents attendus après le départ du dernier port / Documents expected after departure from the last port**

Colonnes : Document / Document · Reçu / Received · Référence / version / Reference / version.

Lignes préremplies : Document.type.code (BILL_OF_LADING, QUALITY_CERT, QQ_CERT, CARGO_MANIFEST) ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Signatures** : NAV — Capitaine / Master · TER — Terminal / Terminal

## 6.90 `VETTING_CHECKLIST` — Grille de vetting du navire / Vessel vetting checklist

Partie émettrice : TER — Terminal / dépôt. Standard : Grilles de vetting des terminaux ; questionnaire OCIMF Q88 / VPQ ; limites du poste paramétrées / Terminal vetting grids; OCIMF Q88 / VPQ questionnaire; parametrised berth limits. Rôles émetteurs : CAP, TER. Type de document : `VETTING_CHECKLIST`. Répond à : `M0:06`, `REQ:VESSEL_ACCEPTANCE`. Offert : toujours. Orientation : portrait. Objet : La grille de vetting : chaque limite du poste au regard des données du navire, le statut Y / N / K / Z et l'avis, les éléments documentaires.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Poste / type / Berth / type | PortCall.berth ou requested_berth | texte | demi |
| Cargaison / Cargo | PortCall.product | texte | demi |
| N° de vetting / Vetting no. | ServiceRequest VESSEL_ACCEPTANCE.reference | texte | demi |
| Type de navire / Kind of vessel | Vessel.vessel_kind, vessel_type | texte | demi |
| Année de construction / Year built | Vessel.built_year | texte | demi |

**Section (tableau) — Limites du poste et données du navire / Berth limits and vessel data**

Colonnes : Q88 / Q88 · Critère / Item · Limite / Limit · Navire / Vessel data · Statut / Status · Règle / Rule.

Lignes préremplies : Berth.max_loa_m, max_draft_m, max_beam_m, max_displacement_t, max_dwt, max_manifold_height_m, max_air_draft_m, max_vessel_age_years, min_crane_swl_t ; Vessel.loa_m, draft_m, beam_m, displacement_t, dwt, manifold_height_m, air_draft_m, built_year, crane_swl_t ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

Note de section : Y : dans la limite · N : hors limite obligatoire · K : vigilance · Z : non évalué (limite ou donnée absente). / Y: within the limit · N: outside a compulsory limit · K: caution · Z: not assessed (limit or data missing).

**Section (liste de contrôle) — Éléments documentaires / Documentary items**

Colonnes à cocher : Conforme / Compliant · Observation / Remark ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| 1.9 — Type de coque (double coque pour un pétrolier) / 1.9 — Hull type (double hull for a tanker) |
| — Rapport d'inspection OCIMF SIRE / CDI disponible / — OCIMF SIRE / CDI inspection report available |
| 2.0 — Certificats statutaires valides à la date de départ prévue — fournis / provided / 2.0 — Statutory certificates valid at the planned departure date |
| 1.16 — Dernière mise en cale sèche ≤ 5 ans (sinon dérogation de classe) / 1.16 — Last dry dock ≤ 5 years (otherwise class derogation) |
| 3.4 — Langue de communication : anglais / 3.4 — Communication language: English |
| 8.34 — Conformité MARPOL / 8.34 — Complies with MARPOL |
| 5.23 — Alarmes de niveau haut installées et essayées / 5.23 — High level alarms fitted and tested |
| 5.30 — Conformité aux recommandations OCIMF (collecteurs, amarrage) / 5.30 — Complies with the OCIMF recommendations (manifolds, mooring) |
| 8.9 — Assurance P&I pollution en vigueur / 8.9 — P&I pollution liability in force |
| 8.12 — Dernier contrôle par l'État du port : date et lieu / 8.12 — Last port State control: date and place |
| 8.14 — Aucun événement de pollution, échouement, incident grave non déclaré / 8.14 — No undeclared pollution, grounding or serious incident |
| 8.15 — Trois dernières cargaisons compatibles / 8.15 — Last three cargoes compatible |
| — Cadence de pompage historique acceptable / — Historical pumping rate acceptable |
| — Accepté par le mandant / l'armateur de l'installation / — Accepted by the principal / terminal owner |
| — Accepté par l'autorité portuaire / — Accepted by the port authority |

**Section (champs) — Avis / Verdict**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Résultat de la grille / Grid result | calcul : statuts de la table des limites | texte | pleine |
| Décision d'acceptation (registre) / Acceptance decision (registry) | ServiceRequest VESSEL_ACCEPTANCE.decision, decided_at | texte | demi |
| Conditions / Conditions | ServiceRequest.decision_conditions | texte | pleine |
| Commentaires et remarques / Comments and remarks | — (à compléter sur le papier) | texte | pleine |

**Signatures** : TER — Terminal / Terminal · CAP — Capitainerie / Harbour master

## 6.91 `CARGO_HANDLING_PLAN` — Plan de manutention de la cargaison / Cargo handling plan

Partie émettrice : TER — Terminal / dépôt. Standard : Plans de manutention des terminaux pétroliers ; ISGOTT, 6e édition (plan de transfert, alignement, scellés) / Oil terminal cargo handling plans; ISGOTT, 6th edition (transfer plan, line-up, seals). Rôles émetteurs : TER. Type de document : `CARGO_HANDLING_PLAN`. Répond à : `M1:1.03`, `M2:2.03`. Offert : toujours. Orientation : paysage. Objet : Le plan de manutention du terminal : lots et citernes du bord, bacs à terre, déplacement de ligne, alignement et scellés, comparaison des instruments, permanences, données des bacs.

**Section (champs) — 1 · Informations générales / 1 · General information**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel | texte | demi |
| Port / poste / Port / berth | Port, PortCall.berth | texte | demi |
| Cargaison / Cargo | PortCall.product | texte | demi |
| Quantité (MT vac.) / Quantity (MT vac) | PortCall.quantity | texte | demi |
| Tirant d'eau à l'arrivée (m) / Arrival draft (m) | Vessel.draft_m | texte | demi |
| Tirant d'eau au départ (m) / Departure draft (m) | — (à compléter sur le papier) | texte | demi |
| Densité / température / Density / temperature | PumpingLogSheet.density | texte | demi |
| Agent / Agent | PortCall.agency | texte | demi |
| Inspecteur / Surveyor | CallParty INS | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |
| Date du plan / Date of the plan | PortCall.etb | texte | demi |

**Section (tableau) — 2 · Opérations de cargaison — côté navire (par lot) / 2 · Cargo operations — ship side (per parcel)**

Colonnes : N° / No. · Élément / Item · Lot 1 / Parcel 1 · Lot 2 / Parcel 2 · Lot 3 / Parcel 3.

Lignes préremplies : PortCall.quantity, PumpingLogSheet (SHIP).tank ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Déplacement de ligne / Line displacement**

Colonnes : N° / No. · Élément / Item · Lot 1 / Parcel 1 · Lot 2 / Parcel 2.

Lignes préremplies : aucune ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Côté terre — bacs récepteurs ou émetteurs / Shore side — receiving or delivering tanks**

Colonnes : Produit / Product · Quantité (MT vac.) / Quantity (MT vac) · Bac / Tank · Creux (mm) / Ullage (mm) · Densité / temp. / Density / temp. · Bac de départ / Starting tank · Débit initial (m³/h) / Start rate (m³/h) · Débit max (m³/h) / Max rate (m³/h) · Pression max (bar) / Max pressure (bar).

Lignes préremplies : PumpingLogSheet (SHORE) : tank, product, planned_quantity_mt, start_level_mm, density, expected_rate_m3h, expected_pressure_bar ; lignes vierges ajoutées : 1 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — 3 · Alignement — scellés et vannes / 3 · Line-up — seals and valves**

Colonnes : N° / No. · N° de scellé / Seal number · Emplacement de la vanne / Valve location · Ouverte / Opened · Fermée / Closed · Observations / Comments.

Lignes préremplies : aucune ; lignes vierges ajoutées : 12 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — 4 · Comparaison des équipements de mesure / 4 · Measurement equipment comparison**

Colonnes : Équipement / Equipment · N° de série / Serial number · Moyenne avant / Average before · Moyenne après / Average after.

Lignes préremplies : aucune ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — 5 · Représentants du terminal — permanences / 5 · Terminal representatives — duties**

Colonnes : N° / No. · Nom / Name · Fonction / Rank · De (heure) / From (time) · À (heure) / To (time).

Lignes préremplies : aucune ; lignes vierges ajoutées : 4 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (liste de contrôle) — Responsabilités des représentants du terminal / Responsibilities of the terminal representatives**

Colonnes à cocher : Vu / Seen · Visa / Initials ; colonne remarques.

| Point de contrôle FR / EN |
|---|
| Vérifier que tous les points des listes de contrôle de sécurité sont en ordre / Ensure all safety checklist items are in order |
| Présence continue au parc à bacs, à l'appontement, au navire et au collecteur / Continuous manning of tank farm, jetty, vessel and manifold |
| Vigilance permanente contre tout déversement à terre, à bord, au collecteur, en mer / Be always alert of any oil spill on shore, vessel, manifold, sea |
| Lire et viser les consignes permanentes / Read and acknowledge the standing instructions |
| Amarres, passerelle, dalots, parc à bacs surveillés en permanence / Moorings, gangway, scuppers, tank farm attended at all times |
| Vannes, tuyauteries, manomètres, bacs en ordre / Valves, pipelines, pressure gauges, tanks all in order |
| Appeler le chef de quart terre en cas de doute / Call the shore officer whenever in doubt |
| Vérifier l'éclairage et les points d'accès de sûreté / Check lights and security access points |
| Rapprochement horaire des quantités et investigation de tout écart / Hourly reconciliation and investigation of any discrepancy |
| Communication maintenue entre toutes les parties ; rondes de sécurité continues / Communications maintained between all parties; continuous safety patrols |

**Section (tableau) — 6 · Données des bacs du parc / 6 · Tank farm tanks data**

Colonnes : Bac / Shore tank · Produit / Product · Avant — HLA / Before — HLA · Avant — ATG / Before — ATG · Avant — ruban / Before — hand dip · Après déplacement — ATG / After line displacement — ATG · Après opération — HLA / After — HLA · Après opération — ATG / After — ATG · Après opération — ruban / After — hand dip.

Lignes préremplies : PumpingLogSheet (SHORE).start_level_mm, actual_stop_level_mm ; lignes vierges ajoutées : 4 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — 7 · Commentaires, remarques, observations / 7 · Comments, remarks, observations**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| / | — (à compléter sur le papier) | texte | pleine |

**Signatures** : TER — Préparé par — terminal / Prepared by — terminal · NAV — Pris connaissance — navire / Acknowledged — ship

## 6.92 `DRAFT_SURVEY` — Rapport de draft survey / Draft survey report

Partie émettrice : INS — Inspecteur et laboratoire. Standard : Code de procédures uniformes pour les draft surveys (CEE-ONU) ; pratique des inspecteurs / UNECE code of uniform standards and procedures for draught surveys; surveyors' practice. Rôles émetteurs : INS. Type de document : `DRAFT_SURVEY_REPORT`. Répond à : `MB1:B1.13`, `MB2:B2.14`. Offert : gabarit MB1 ou MB2. Orientation : portrait. Objet : Le rapport de draft survey : tirants d'eau, déplacements, déductions, quantité par différence, avec les valeurs bord, terre et inspecteur.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Cargaison / Cargo | PortCall.product | texte | demi |
| Quantité déclarée / Declared quantity | PortCall.quantity | texte | demi |
| Longueur entre perpendiculaires (m) / Length between perpendiculars (m) | — (à compléter sur le papier) | texte | demi |
| Port en lourd (t) / Deadweight (t) | Vessel.dwt | texte | demi |
| Draft survey initial / Initial draft survey | jalon DRAFT_SURVEY_INITIAL | texte | demi |
| Draft survey final / Final draft survey | jalon DRAFT_SURVEY_FINAL | texte | demi |

**Section (tableau) — Tirants d'eau lus / Drafts read**

Colonnes : Lecture / Reading · Initial (m) / Initial (m) · Final (m) / Final (m).

Lignes préremplies : aucune ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Déplacement et déductions / Displacement and deductibles**

Colonnes : Élément / Item · Initial (t) / Initial (t) · Final (t) / Final (t).

Lignes préremplies : aucune ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Quantité de cargaison / Cargo quantity**

Colonnes : Mesure / Measurement · Navire / Ship · Terre / Shore · Inspecteur / Surveyor.

Lignes préremplies : Measurement DRAFT_I / DRAFT_F : valeurs SHIP, SHORE, SURVEYOR ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

Note de section : La quantité de cargaison est la différence des déplacements nets ; aucune des trois valeurs n'est la référence (EF-8.1). / The cargo quantity is the difference of the net displacements; none of the three figures is the reference (EF-8.1).

**Section (champs) — Conditions et remarques / Conditions and remarks**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| État de la mer, houle, visibilité des marques / Sea state, swell, visibility of the marks | — (à compléter sur le papier) | texte | pleine |
| Réserves / Remarks | — (à compléter sur le papier) | texte | pleine |

**Signatures** : INS — Inspecteur / Surveyor · NAV — Capitaine / chef officier / Master / chief officer · TER — Terminal / Terminal

## 6.93 `CARGO_MANIFEST` — Manifeste de cargaison / Cargo manifest

Partie émettrice : AGE — Agence maritime. Standard : Convention FAL de l'OMI, formulaire 2 (déclaration de cargaison) / IMO FAL Convention, form 2 (cargo declaration). Rôles émetteurs : AGE, NAV. Type de document : `CARGO_MANIFEST`. Répond à : `MB1:B1.01`, `MC1:C1.03`, `MG1:G1.01`, `MR1:R1.01`, `MX1:X1.01`. Offert : toujours. Orientation : portrait. Objet : Le manifeste de cargaison et ses listes : connaissements, marques, colis ou unités, poids, chargeur et destinataire.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |
| Port de chargement / déchargement / Port of loading / discharge | PortCall.last_port, next_port | texte | demi |
| Cargaison déclarée / Declared cargo | PortCall.product, quantity | texte | demi |

**Section (tableau) — Marchandises / Cargo**

Colonnes : Connaissement / B/L no. · Marques et numéros / Marks and numbers · Nombre et nature des colis / unités / Number and kind of packages / units · Description / Description · Poids brut (kg) / Gross weight (kg) · Volume (m³) / Measurement (m³) · Chargeur / Shipper · Destinataire / Consignee · Remarques / Remarks.

Lignes préremplies : PortCall.product, CallParty COM ; lignes vierges ajoutées : 8 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Totaux / Totals**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nombre total de colis / unités / conteneurs / Total packages / units / containers | — (à compléter sur le papier) | texte | demi |
| Poids brut total (t) / Total gross weight (t) | PortCall.quantity (MT) | texte | demi |
| Marchandises dangereuses (voir déclaration DG) / Dangerous goods (see DG declaration) | — (à compléter sur le papier) | texte | demi |

**Signatures** : NAV — Capitaine ou agent autorisé / Master or authorised agent

## 6.94 `STOWAGE_PLAN` — Plan d'arrimage / de chargement ou de déchargement / Stowage / loading or discharge plan

Partie émettrice : NAV — Navire / capitaine. Standard : Code BLU §3 (vrac) ; Code CSS et manuel d'assujettissement (divers, roulier) / BLU Code §3 (bulk); CSS Code and cargo securing manual (general cargo, ro-ro). Rôles émetteurs : AGE, NAV. Type de document : `STOWAGE_PLAN`. Répond à : `MB1:B1.02`, `MB2:B2.03`, `MG1:G1.03`, `MR1:R1.02`. Offert : gabarit MB1 ou MB2 ou MG1 ou MR1. Orientation : portrait. Objet : Le plan par cale, baie ou pont : cargaison, quantités, séquence, cadence, ballastage, contraintes et accords.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |
| Cargaison / quantité / Cargo / quantity | PortCall.product, quantity | texte | demi |
| Tirant d'eau à l'arrivée / au départ (m) / Draft arrival / departure (m) | Vessel.draft_m | texte | demi |

**Section (tableau) — Plan par cale ou pont / Plan per hold or deck**

Colonnes : Cale ou pont / Hold or deck / Cale ou pont / Hold or deck · Cargaison / lot / Cargo / parcel · Quantité prévue / Planned quantity · Séquence / Sequence · Cadence (t/h, mvts/h) / Rate (t/h, moves/h) · Ballastage / stabilité / Ballast / stability · Observations / Remarks.

Lignes préremplies : aucune ; lignes vierges ajoutées : 3 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Contraintes et accords / Limits and agreements**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Contraintes de structure (moments, efforts tranchants, charge par cale ou par pont) / Structural limits (bending, shear, load per hold or deck) | — (à compléter sur le papier) | texte | pleine |
| Tirant d'eau et assiette visés à la fin / Target draft and trim on completion | — (à compléter sur le papier) | texte | demi |
| Nivellement / saisissage / Trimming / lashing | — (à compléter sur le papier) | texte | demi |
| Ordre d'arrêt et délai / Stop order and stop time | — (à compléter sur le papier) | texte | demi |
| Communication (VHF, téléphone) / Communication (VHF, telephone) | — (à compléter sur le papier) | texte | demi |

Note de section : Plan d'arrimage conforme au manuel d'assujettissement de la cargaison (Code CSS) et aux calculs de stabilité du bord. / Stowage plan per the cargo securing manual (CSS Code) and the ship's stability calculations.

**Signatures** : NAV — Capitaine / chef officier / Master / chief officer · TER — Terminal / Terminal

## 6.95 `DG_DECLARATION` — Déclaration de marchandises dangereuses / Dangerous goods declaration

Partie émettrice : AGE — Agence maritime. Standard : Code IMDG, chapitre 5.4 ; Convention FAL, formulaire 7 / IMDG Code, chapter 5.4; FAL Convention, form 7. Rôles émetteurs : AGE, NAV. Type de document : `DG_DECLARATION`. Répond à : `MC1:C1.02`, `MG1:G1.02`, `MX1:X1.02`. Offert : toujours. Orientation : portrait. Objet : La déclaration des marchandises dangereuses à bord : positions, n° ONU, classes, emballages, polluants marins.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |
| Niveau de sûreté / Security level | — (à compléter sur le papier) | texte | demi |

**Section (tableau) — Marchandises dangereuses / Dangerous goods**

Colonnes : Position / conteneur / Stowage position / container · N° ONU / UN number · Désignation officielle / Proper shipping name · Classe / division / Class / division · Groupe d'emballage / Packing group · Risques subsidiaires / Subsidiary risks · Nombre et type de colis / Number and kind of packages · Masse / volume / Mass / volume · Point d'éclair / Flashpoint · Polluant marin / Marine pollutant · EmS / EmS.

Lignes préremplies : aucune ; lignes vierges ajoutées : 8 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (texte) — Déclaration du chargeur / Shipper's declaration**

> Je déclare que le contenu de cet envoi est décrit ci-dessus de façon complète et exacte par sa désignation officielle de transport, et qu'il est classé, emballé, marqué, étiqueté ou placardé et à tous égards en état d'être transporté conformément aux règlements internationaux et nationaux applicables.
>
> *I hereby declare that the contents of this consignment are fully and accurately described above by the proper shipping name, and are classified, packaged, marked and labelled/placarded, and are in all respects in proper condition for transport according to the applicable international and national governmental regulations.*


**Signatures** : AGE — Chargeur / agent / Shipper / agent · NAV — Capitaine / Master

## 6.96 `HOLD_INSPECTION` — Rapport d'inspection des cales / de la cargaison / Hold / cargo inspection report

Partie émettrice : INS — Inspecteur et laboratoire. Standard : Pratique des inspecteurs de cargaisons sèches ; Code BLU ; Code IMSBC / Dry cargo surveyors' practice; BLU Code; IMSBC Code. Rôles émetteurs : INS, TER. Type de document : `HOLD_INSPECTION`. Répond à : `MB1:B1.06`, `MB2:B2.05`, `MG1:G1.05`, `MR1:R1.04`. Offert : gabarit MB1 ou MB2 ou MG1 ou MR1. Orientation : portrait. Objet : L'inspection des cales ou de la cargaison avant les opérations : propreté, étanchéité, réserves, acceptation.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Cargaison prévue / Intended cargo | PortCall.product | texte | demi |
| Inspection / Inspection | jalon HOLDS_ACCEPTED | texte | demi |
| Inspecteur / Surveyor | CallParty INS | texte | demi |

**Section (tableau) — Cales / espaces inspectés / Holds / spaces inspected**

Colonnes : Cale / Hold · Propreté / Cleanliness · Sèche / Dry · Étanchéité des panneaux / Hatch cover tightness · Odeur / résidus / Odour / residues · Infestation / Infestation · Échelles / éclairage / Ladders / lighting · Acceptée / Accepted · Réserves / Remarks.

Lignes préremplies : aucune ; lignes vierges ajoutées : 2 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Conclusion / Conclusion**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Cales acceptées pour la cargaison prévue / Holds accepted for the intended cargo | jalon HOLDS_ACCEPTED | texte | demi |
| Cales refusées et travaux demandés / Holds rejected and work required | — (à compléter sur le papier) | texte | pleine |

**Signatures** : INS — Inspecteur / Surveyor · NAV — Capitaine / Master · TER — Terminal / Terminal

## 6.97 `TALLY_SHEET` — Feuille de pointage et constat de réception / Tally sheet and out-turn statement

Partie émettrice : INS — Inspecteur et laboratoire. Standard : Pratique du pointage contradictoire ; constat de réception (out-turn) / Joint tally practice; out-turn statement. Rôles émetteurs : INS, TER. Type de document : `TALLY_SHEET`. Répond à : `MG1:G1.07`, `MG1:G1.10`, `MR1:R1.06`, `MR1:R1.09`. Offert : gabarit MC1 ou MG1 ou MR1. Orientation : portrait. Objet : Le pointage des colis ou unités par le navire et par la terre, les écarts, les dommages, le constat de réception contre le manifeste.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Cargaison / Cargo | PortCall.product | texte | demi |
| Quantité au manifeste / Manifest quantity | PortCall.quantity | texte | demi |
| Début / fin des opérations / Start / end of operations | jalons CARGO_OPS_START / END | texte | demi |

**Section (tableau `tally`) — Pointage / Tally**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Date / équipe / Date / shift | texte | — |
| Cale / pont / lot / Hold / deck / lot | texte | — |
| Marques / Marks | texte | — |
| Pointé navire / Ship tally (`ship`) | nombre | total |
| Pointé terre / Shore tally (`shore`) | nombre | total |
| Écart / Difference (`difference`) | nombre — calcul `sub(shore, ship)` | total |
| Endommagés / Damaged | nombre | total |
| Observations / Remarks | texte | — |

Lignes préremplies : pointage saisi par l'émetteur ; écart = pointé terre − pointé navire et totaux calculés ; lignes vierges ajoutées : 10 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Constat de réception (out-turn) / Out-turn statement**

Colonnes : Mesure / Measurement · Navire / Ship · Terre / Shore · Inspecteur / Surveyor.

Lignes préremplies : Measurement TALLY : valeurs SHIP, SHORE, SURVEYOR ; PortCall.quantity ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Signatures** : TER — Terminal / Terminal · NAV — Navire / Ship · INS — Inspecteur / Surveyor

## 6.98 `MATES_RECEIPT` — Reçu de bord (mate's receipt) / Mate's receipt

Partie émettrice : NAV — Navire / capitaine. Standard : Pratique maritime — reçu de bord, préalable au connaissement / Maritime practice — mate's receipt before the bill of lading. Rôles émetteurs : NAV. Type de document : `MATES_RECEIPT`. Répond à : `MB2:B2.15`, `MG1:G1.11`. Offert : gabarit MB2 ou MG1. Orientation : portrait. Objet : Le reçu de bord de la cargaison chargée, avec les réserves du bord, avant l'émission du connaissement.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Chargeur / Shipper | CallParty COM | texte | demi |
| Port de destination / Port of destination | PortCall.next_port | texte | demi |

**Section (tableau) — Marchandises reçues à bord / Cargo received on board**

Colonnes : Marques et numéros / Marks and numbers · Nombre et nature des colis / Number and kind of packages · Description / Description · Poids brut / Gross weight · Volume / Measurement · Cale / pont / Hold / deck.

Lignes préremplies : PortCall.product, quantity ; lignes vierges ajoutées : 5 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Réserves du bord / Master's remarks**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| État apparent de la marchandise et de l'emballage / Apparent order and condition of the goods and packing | — (à compléter sur le papier) | texte | pleine |
| Reçu à bord le / Received on board on | jalon CARGO_OPS_END | texte | demi |

**Signatures** : NAV — Chef officier / capitaine / Chief officer / master · AGE — Agent / chargeur / Agent / shipper

## 6.99 `OUTTURN_REPORT` — Rapport d'opération du terminal (out-turn) / Terminal operation report (out-turn)

Partie émettrice : TER — Terminal / dépôt. Standard : Rapports d'opération des terminaux ; pesées et pointages / Terminal operation reports; weighings and tallies. Rôles émetteurs : TER. Type de document : `OUTTURN_REPORT`. Répond à : `MB1:B1.14`, `MC1:C1.11`, `MX1:X1.08`. Offert : gabarit MB1 ou MB2 ou MC1 ou MG1 ou MR1 ou MX1. Orientation : portrait. Objet : Le rapport d'opération du terminal : relevé par équipe, arrêts, quantités pesées ou pointées, unités endommagées.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |
| Cargaison / quantité / Cargo / quantity | PortCall.product, quantity | texte | demi |
| Début / fin des opérations / Start / end of operations | jalons CARGO_OPS_START / END | texte | demi |

**Section (tableau `shifts`) — Relevé par équipe / Record per shift**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Date / équipe / Date / shift | texte | — |
| Moyens (grues, portiques, bennes) / Means (cranes, gantries, grabs) | texte | — |
| Cale / baie / lot / Hold / bay / lot | texte | — |
| Quantité ou mouvements / Quantity or moves (`moved`) | nombre | total |
| Cadence / Rate | texte | — |
| Arrêts (h) / Stoppages (h) (`stopped`) | nombre | total |
| Incidents / Incidents | texte | — |

Lignes préremplies : relevé saisi par l'émetteur ; totaux calculés ; lignes vierges ajoutées : 8 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (tableau) — Arrêts enregistrés / Stoppages recorded**

| Colonne FR / EN | Saisie en ligne | Pied de colonne |
|---|---|---|
| Début / From (`start`) | date et heure | — |
| Fin / To (`end`) | date et heure | — |
| Cause / Cause | texte | — |
| Imputable à / Attributable to | liste : navire · terre · tiers · météo | — |

Lignes préremplies : reports.interruptions ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Quantités constatées / Quantities established**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Pesée à terre (bascule, bande) / Shore weighing (weighbridge, belt scale) | Measurement SCALE (SHORE) | texte | demi |
| Pointage terre / Shore tally | Measurement TALLY (SHORE) | texte | demi |
| Unités ou conteneurs endommagés / Damaged units or containers | — (à compléter sur le papier) | texte | pleine |
| Observations / Remarks | — (à compléter sur le papier) | texte | pleine |

**Signatures** : TER — Terminal / Terminal · NAV — Navire / Ship

## 6.100 `CARGO_DAMAGE` — Constat de dommages ou de manquants / Damage or shortage report

Partie émettrice : INS — Inspecteur et laboratoire. Standard : Usage maritime — constat contradictoire, réserve de droits / Maritime practice — joint report, reservation of rights. Rôles émetteurs : AGE, INS, NAV, TER. Type de document : `CARGO_DAMAGE_REPORT`. Répond à : `MB1:B1.15`, `MC1:C1.12`, `MG1:G1.12`, `MR1:R1.10`. Offert : toujours. Orientation : portrait. Objet : Le constat contradictoire de dommages ou de manquants, avec réserve de droits.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |

**Section (champs) — Constat / Report**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Date et heure du constat / Date and time of the report | — (à compléter sur le papier) | texte | demi |
| Lieu (cale, pont, quai, aire) / Place (hold, deck, quay, yard) | — (à compléter sur le papier) | texte | demi |
| Objet endommagé ou manquant (cargaison, navire, installation, engin) / Damaged or missing item (cargo, vessel, facility, equipment) | — (à compléter sur le papier) | texte | pleine |
| Description des dommages ou des manquants / Description of the damage or shortage | — (à compléter sur le papier) | texte | pleine |
| Circonstances et cause apparente / Circumstances and apparent cause | — (à compléter sur le papier) | texte | pleine |
| Témoins / Witnesses | — (à compléter sur le papier) | texte | demi |
| Photos jointes (références) / Photos attached (references) | — (à compléter sur le papier) | texte | demi |
| Mesures conservatoires prises / Protective measures taken | — (à compléter sur le papier) | texte | pleine |

**Section (texte) — Réserve de droits / Reservation of rights**

> Le présent constat est dressé contradictoirement sans reconnaissance de responsabilité ; chaque partie réserve ses droits.
>
> *This report is drawn up jointly without admission of liability; each party reserves its rights.*


**Signatures** : INS — Inspecteur / Surveyor · NAV — Navire / Ship · TER — Terminal / Terminal

## 6.101 `BLU_AGREEMENT` — Accord de chargement / déchargement navire-terminal (Code BLU) / Ship/terminal loading / unloading agreement (BLU Code)

Partie émettrice : TER — Terminal / dépôt. Standard : Code BLU de l'OMI, §3 et appendice 2 — plan de chargement ou de déchargement / IMO BLU Code, §3 and appendix 2 — loading or unloading plan. Rôles émetteurs : NAV, TER. Type de document : `BLU_AGREEMENT`. Répond à : `MB1:B1.07`, `MB2:B2.07`. Offert : gabarit MB1 ou MB2. Orientation : portrait. Objet : Le plan de chargement ou de déchargement convenu entre le vraquier et le terminal : passes, cadences, déballastage, arrêts.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Cargaison / quantité / Cargo / quantity | PortCall.product, quantity | texte | demi |
| Terminal / Terminal | CallParty TER | texte | demi |
| Opération / Operation | PortCall.template_codes | texte | demi |

**Section (tableau) — Plan convenu — séquence par passe / Agreed plan — sequence per pour**

Colonnes : Passe / Pour · Cale / Hold · Quantité (t) / Quantity (t) · Cadence (t/h) / Rate (t/h) · Déballastage / ballastage pendant / Deballasting / ballasting during · Durée estimée / Estimated duration · Observations / Remarks.

Lignes préremplies : aucune ; lignes vierges ajoutées : 8 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Accords / Agreements**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Cadence maximale convenue (t/h) / Agreed maximum rate (t/h) | — (à compléter sur le papier) | texte | demi |
| Quantité maximale par passe (t) / Maximum quantity per pour (t) | — (à compléter sur le papier) | texte | demi |
| Signal et délai d'arrêt / Stop signal and stop time | — (à compléter sur le papier) | texte | demi |
| Communication (canal VHF, téléphone) / Communication (VHF channel, telephone) | — (à compléter sur le papier) | texte | demi |
| Nivellement et moyens / Trimming and means | — (à compléter sur le papier) | texte | demi |
| Tirant d'eau et assiette finaux visés / Target final draft and trim | — (à compléter sur le papier) | texte | demi |
| Conditions d'arrêt (météo, houle, dommages) / Stop conditions (weather, swell, damage) | — (à compléter sur le papier) | texte | pleine |

Note de section : Le plan est convenu avant le début des opérations et modifié d'un commun accord ; le navire peut demander l'arrêt à tout moment (Code BLU §3 et §5). / The plan is agreed before the operations start and changed by mutual agreement; the ship may ask for a stop at any time (BLU Code §3 and §5).

**Signatures** : NAV — Capitaine / Master · TER — Représentant du terminal / Terminal representative

## 6.102 `BAY_PLAN` — Plan de chargement conteneurs (bay plan) / Container bay plan

Partie émettrice : AGE — Agence maritime. Standard : Pratique des terminaux à conteneurs — messages BAPLIE / COPRAR ; SOLAS VI (VGM) / Container terminal practice — BAPLIE / COPRAR messages; SOLAS VI (VGM). Rôles émetteurs : AGE, NAV. Type de document : `BAY_PLAN`. Répond à : `MC1:C1.01`, `MC1:C1.10`. Offert : gabarit MC1. Orientation : portrait. Objet : Les listes et plans échangés pour les opérations conteneurs et le plan final tel qu'arrimé.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Mouvements prévus / Planned moves | PortCall.quantity (MOVES / BOX / TEU) | texte | demi |
| Terminal / Terminal | CallParty TER | texte | demi |

**Section (tableau) — Listes et messages échangés / Lists and messages exchanged**

Colonnes : Liste / message / List / message · Référence / Reference · Reçu le / Received on · Conteneurs / Containers · TEU / TEU · Observations / Remarks.

Lignes préremplies : aucune ; lignes vierges ajoutées : 0 ; lignes ajoutées par l'émetteur : oui (marquées si le tableau vient du registre).

**Section (champs) — Confirmation du bord / Ship's confirmation**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Stabilité et contraintes vérifiées / Stability and stresses checked | — (à compléter sur le papier) | texte | demi |
| Saisissage vérifié / Lashing checked | — (à compléter sur le papier) | texte | demi |
| Poids vérifiés (VGM) / Verified gross masses (VGM) | — (à compléter sur le papier) | texte | demi |
| Observations / Remarks | — (à compléter sur le papier) | texte | pleine |

**Signatures** : NAV — Capitaine / chef officier / Master / chief officer · TER — Planificateur du terminal / Terminal planner

## 6.103 `CARGO_INFO_IMSBC` — Déclaration de cargaison du chargeur (Code IMSBC) / Shipper's cargo declaration (IMSBC Code)

Partie émettrice : AGE — Agence maritime. Standard : Code IMSBC, section 4 — information sur la cargaison / IMSBC Code, section 4 — cargo information. Rôles émetteurs : AGE, COM. Type de document : `CARGO_INFO_IMSBC`. Répond à : `MB2:B2.01`. Offert : gabarit MB2. Orientation : portrait. Objet : L'information du chargeur sur la cargaison en vrac : groupe, humidité, TML, risques, certificats.

**Section (champs) — Navire et escale / Vessel and call**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Navire / Vessel | Vessel.name, Vessel.imo | texte | demi |
| Pavillon / type / Flag / type | Vessel.flag, Vessel.vessel_type | texte | demi |
| Escale / voyage / Call / voyage | PortCall.reference, PortCall.voyage_number | texte | demi |
| Port / Port | Port.name, Port.code | texte | demi |
| Poste / zone / Berth / area | PortCall.berth ou CallStage.berth_kind de l'étape en cours | texte | demi |
| Agence / Agency | PortCall.agency (Organization.name) | texte | demi |
| Chargeur / Shipper | CallParty COM | texte | demi |
| Cargaison / Cargo | PortCall.product | texte | demi |
| Quantité (t) / Quantity (t) | PortCall.quantity | texte | demi |

**Section (champs) — Information sur la cargaison (Code IMSBC §4.2) / Cargo information (IMSBC Code §4.2)**

| Champ FR / EN | Source de préremplissage | Saisie en ligne | Largeur |
|---|---|---|---|
| Nom d'expédition de la cargaison en vrac (BCSN) / Bulk cargo shipping name (BCSN) | PortCall.product | texte | demi |
| Groupe (A, B, C) / Group (A, B, C) | — (à compléter sur le papier) | texte | demi |
| Classe OMI / risque / IMO class / hazard | — (à compléter sur le papier) | texte | demi |
| Facteur d'arrimage (m³/t) / Stowage factor (m³/t) | — (à compléter sur le papier) | texte | demi |
| Angle de repos / Angle of repose | — (à compléter sur le papier) | texte | demi |
| Teneur en humidité (%) / Moisture content (%) | — (à compléter sur le papier) | texte | demi |
| Limite d'humidité transportable (TML, %) / Transportable moisture limit (TML, %) | — (à compléter sur le papier) | texte | demi |
| Date de l'essai d'humidité / Date of the moisture test | — (à compléter sur le papier) | texte | demi |
| Date de l'essai de TML / Date of the TML test | — (à compléter sur le papier) | texte | demi |
| Propriétés chimiques pertinentes / Relevant chemical properties | — (à compléter sur le papier) | texte | pleine |
| Certificats joints / Certificates attached | — (à compléter sur le papier) | texte | pleine |

Note de section : L'échantillonnage et les essais suivent le Code IMSBC (section 8) ; pour une cargaison du groupe A, la teneur en humidité est inférieure à la TML. / Sampling and testing follow the IMSBC Code (section 8); for a group A cargo the moisture content is below the TML.

**Signatures** : COM — Chargeur / Shipper · NAV — Capitaine / Master
