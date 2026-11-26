# 5. Règles métier

> Chapitre **rédigé** (FLX-SPEC-003, onglet principal, sections 4, 6, 7 et 8), tenu à la main à chaque livraison ; sa source de vérité est le code livré : quand un chapitre et le code divergent, le code fait foi et l'écart est consigné dans `docs/ARCHITECTURE.md` §11.

Les règles que le code applique, avec la fonction et le test qui les portent : règles d'or et invariants, cycles de vie, droits et confidentialité, points d'arrêt et verrous. Les énumérations et la matrice des droits sont générées dans les chapitres 02 et 03.

## 5.1 Règles d'or et invariants

Six règles d'or (FLX-CDC-001 §0.3) gouvernent toute fonctionnalité ; elles ne sont jamais contournables par un écran, un paramétrage ni un administrateur, et toute évolution qui les toucherait est soumise à FLUXAA avant développement. Chacune est tenue à un endroit précis du code, que la colonne *Mise en œuvre* nomme pour qu'une réécriture la place au même niveau : dans les services, jamais dans les vues.

| N° | Règle | Ce que cela impose | Mise en œuvre livrée |
| --- | --- | --- | --- |
| 1 | **Émetteur unique** : un fait n'est saisi que par le rôle qui en répond ; les autres contresignent ou contestent | chaque type de jalon porte son émetteur, ses contresignataires et ses contestataires ; chaque valeur de mesure porte sa partie (bord = NAV, terre = TER, inspecteur = INS) ; chaque tâche porte son rôle ; une fin d'interruption revient à la partie qui en a saisi le début ; côté terre unique et désigné quand plusieurs terminaux ou prestataires participent | `MilestoneType.emitter_role`, `services/milestones.record_milestone`, `services/measurements.add_value`, `CallParty.shore_side`, `rights.shore_org_id` |
| 2 | **Qui demande ne décide jamais** | contrôle par rôle et par personne à la décision ; un type de demande dont un rôle serait à la fois demandeur et décideur est refusé au paramétrage ; toute décision exige un second facteur récent | `services/requests.decide_request`, `RequestType.clean()`, `StrongAuthRequired` |
| 3 | **Aucune suppression, administrateur compris** | modèles en ajout seul ou sans suppression ; déclencheurs PostgreSQL `fluxaa_refuse()` sur les tables du registre, du domaine N4 et des traces IA ; rôle d'exécution sans privilège `DELETE` ; une erreur se corrige par un nouvel enregistrement lié (rectification, nouvelle valeur, nouvelle version) ; une escale close est figée | `apps/core/guards.py` (`AppendOnlyModel`, `NoDeleteModel`), migrations `*_database_guards`, `apply_db_grants`, déclencheur `fluxaa_document_frozen` |
| 4 | **Besoin d'en connaître** : quatre niveaux N1 (escale), N2 (restreint, défaut), N3 (bilatéral), N4 (sûreté, base distincte) | tout accès passe par les services de droits, jamais par une requête directe ; un objet invisible n'existe pas (404), son existence n'est jamais révélée ; le domaine N4 est une autre base, chiffrée, en écriture seule pour les déposants | `services/rights.py` (matrice §7), `apps/secure` |
| 5 | **Les droits viennent du rôle de l'organisation sur l'escale**, datés et révocables | `CallParty` (organisation × rôle × escale, `valid_from`, `revoked_at`) ∩ rôles que la personne peut exercer ; ce qui a un auteur est cloisonné par organisation ; un lien sans compte porte un rôle et une organisation | `services/context.actor_for_call`, `rights.acts_for` |
| 6 | **Toute attente est une tâche** assignée, datée, relancée | les gabarits instancient les tâches à la création et à chaque étape ; les échéances sont relatives à une ancre et recalculées en cascade ; rappel, retard, escalade par le planificateur ; aucune messagerie libre | `services/calls.instantiate_tasks`, `recompute_deadlines`, `services/alerts.py` |

**Invariants complémentaires** que le code tient et qu'une réécriture doit reproduire :

| Invariant | Mise en œuvre attendue |
| --- | --- |
| Journal opposable | chaque acte produit une entrée de journal dont l'empreinte SHA-256 couvre son contenu et l'empreinte précédente (chaîne par port, `ChainHead`) ; les consultations, téléchargements et exports alimentent une seconde chaîne (`AuditEntry`) ; une commande recalcule les deux chaînes, un script autonome vérifie un export sans la plateforme |
| Double horodatage | un jalon porte l'heure déclarée (`declared_at`) et l'heure d'enregistrement (`recorded_at`), plus l'heure de l'appareil hors ligne ; déclaré plus de `FLUXAA_LATE_ENTRY_SECONDS` (1 800 s) avant son enregistrement, il est marqué « saisie différée » ; le point d'arrêt est évalué à l'heure déclarée |
| Silence qualifié | passé `Port.countersign_delay_minutes` (120), un jalon non contresigné reçoit une contresignature **tacite**, mentionnée comme telle partout (rapport des faits, export) ; ce n'est pas un accord |
| Contestation jamais rejetée | une contestation se répond et se clot (avec ou sans accord) par les parties ; la capitainerie peut la clore sans accord, jamais la trancher ; non close, elle bloque la clôture et, pour une quantité, le connaissement |
| Autorisation à expiration | toute autorisation porte `valid_from`, `valid_until` (obligatoire, refus en `clean()` et `save()`) et un code de vérification public ; un point d'arrêt regarde l'autorisation **en vigueur à l'heure du fait**, pas le drapeau de la tâche |
| Rien n'est absolu dans les échéances | une tâche ne stocke jamais de date absolue d'échéance saisie : `anchor` + `offset_minutes`, `due_at` étant recalculé |
| Fichier déposé jamais page du site | type reconnu par le contenu (PDF, images) ; tout autre fichier servi en octets bruts sous politique `sandbox` ; `Content-Security-Policy` stricte sur chaque page |
| Un seul moteur de règles | web, API, appli terrain et synchronisation appellent les mêmes fonctions de service ; aucune règle n'est implémentée dans un gabarit HTML ou en JavaScript seulement |
| Zéro personne dans les chiffres | statistiques, indicateurs et pilotage sont calculés par rôle, jamais par personne ; l'assistant IA ne reçoit que des rôles |

## 5.2 Cycles de vie et états

Chaque objet du registre a un graphe d'états fermé ; une transition hors du graphe est refusée par le service, jamais par l'écran seul. Les tables ci-dessous sont normatives : les codes sont ceux de l'API et de l'export.

### 5.2.1 Escale (`PortCall.status`)

*Schéma : statuts d'une escale · 15 statuts (dont **Obsolète** depuis la 1.5), chemin nominal et sorties — dessiné dans FLX-SPEC-003 (onglet principal).*

| De | Vers | Déclenché par | Condition |
| --- | --- | --- | --- |
| DRAFT | DECLARED | AGE, *Déclarer l'escale* | point d'arrêt `DECLARE` (M0:02, 03, 05 faits) ; convoque les parties, crée la demande de feu vert |
| DRAFT, DECLARED, ACCEPTED, PLANNED | CANCELLED | AGE (agent principal), *Annuler* (motif) | avant tout accostage |
| DRAFT, DECLARED, ACCEPTED, PLANNED, APPROACHING | EXPIRED (obsolète) | la plateforme, `scheduler.watch_validity` (1.5) | la validité de l'annonce (`valid_until`) est échue sans que le navire soit à quai ; `expired_at` posé ; parties notifiées ; une escale à quai n'est jamais rendue obsolète — son **dépassement** est compté |
| EXPIRED, CANCELLED, REJECTED | → nouvelle escale DRAFT (`renewed_from`) | AGE (agent principal), *Refaire l'annonce* (`renew_call`, 1.5) | une seule reprise active par escale ; même navire, zone, opérations, modules, cargaison, parties et accès ; même validité en jours, comptée depuis la reprise |
| DECLARED | ACCEPTED / REJECTED | décision CAP sur `GREEN_LIGHT` | approbation → jalon `GREEN_LIGHT` ; refus → motif N3 |
| ACCEPTED | PLANNED | décision APO sur `BERTH` | point d'arrêt `BERTH_ASSIGN` ; poste affecté à l'étape |
| PLANNED | APPROACHING | jalon `ARRIVAL` (NAV) | pose ATA |
| APPROACHING | AT\_BERTH | jalon `ALL_FAST` (SVC) ou `STS_ALONGSIDE` (PRE) | point d'arrêt `BERTHING` ; pose ATB |
| AT\_BERTH | IN\_OPERATION | jalon `TRANSFER_START` (TER) ou `STS_TRANSFER_START` (PRE) | point d'arrêt `START_TRANSFER` ; pose T0 |
| IN\_OPERATION | OPS\_COMPLETE | jalon `TRANSFER_END` / `STS_TRANSFER_END` | pose T1 (la dernière fin l'emporte) |
| AT\_BERTH, IN\_OPERATION, OPS\_COMPLETE | SHIFTING | jalon `SHIFT_START` (SVC) | étape suivante planifiée, autorisation de mouvement en vigueur, tâches bloquantes de l'étape suivante faites |
| SHIFTING | AT\_BERTH, IN\_OPERATION | jalons d'accostage ou de transfert de l'étape suivante | idem |
| APPROACHING, AT\_BERTH, OPS\_COMPLETE, SHIFTING | DEPARTED | jalon `DEPARTED` (SVC) | point d'arrêt `DEPARTURE` ; pose ATD ; le lien capitaine expire après `master_link_grace_hours` |
| DEPARTED | CLOSED | CAP, *Clôturer* (après *Demander la clôture* par AGE) | point d'arrêt `CLOSE` ; contestations closes, mesures complètes, rapport des faits signé ; éteint les liens |
| CLOSED | ARCHIVED | CAP ou DIR, *Archiver* | escale figée (toute écriture refusée) |

`ACTIVE_STATUSES` (tableau de bord, liens de partie valides) = DECLARED … SHIFTING ; `is_terminal_state` = CLOSED, ARCHIVED, REJECTED, CANCELLED, EXPIRED ; `EXPIRABLE_STATUSES` = DRAFT, DECLARED, ACCEPTED, PLANNED, APPROACHING. Les ancres de l'escale gardent leur sens sur plusieurs étapes : ATA première arrivée, ATB premier accostage, T0 premier début de transfert, T1 dernière fin, ATD appareillage final ; chaque étape porte en plus ses propres `atb` et `atd`.

### 5.2.2 Étape d'escale (`CallStage.status`)

| État | Sens | Entrée | Sortie |
| --- | --- | --- | --- |
| CURRENT | l'étape où le navire est ou va | première étape à la création ; étape suivante au `SHIFT_START` | DONE au `SHIFT_START` suivant |
| PLANNED | étape à venir | *Planifier l'étape suivante* (AGE, CAP) : tâches des nouvelles opérations créées, lignes spécifiques à la zone des gabarits déjà présents ajoutées | CURRENT au déhalage ; CANCELLED avec motif |
| DONE | étape quittée (`atd` posé) | `SHIFT_START` | — |
| CANCELLED | étape abandonnée, jamais supprimée | *Annuler l'étape* (motif) ; ses tâches restent et peuvent être déclarées sans objet | — |

Une seule étape est CURRENT ; un poste attribué (`BERTH`) va à la première étape PLANNED de cette zone, sinon à l'étape courante et à l'escale ; un jalon porte l'étape courante ; un point d'arrêt ignore les tâches rattachées à une autre étape.

### 5.2.3 Demande et autorisation (`ServiceRequest.status`, `Authorization`)

| De | Vers | Par | Règle |
| --- | --- | --- | --- |
| CREATED | SUBMITTED | demandeur, *Soumettre* (ou création avec `submit`) | pièces attendues du type jointes ; le type nomme ses rôles demandeurs |
| SUBMITTED | UNDER\_REVIEW | décideur, *Prendre en instruction* | — |
| SUBMITTED, UNDER\_REVIEW | APPROVED / APPROVED\_COND / REFUSED / INFO\_REQUIRED | décideur (second facteur) | jamais le demandeur, ni par rôle ni par personne ; motif obligatoire pour refus, conditions, complément ; approbation → `Authorization` (validité obligatoire, code public), jalon d'approbation, tâches terminées, statut d'escale si le type le dit |
| INFO\_REQUIRED | SUBMITTED | demandeur | après complément |
| SUBMITTED (commande sans décideur), APPROVED, APPROVED\_COND | SCHEDULED | exécutant (SVC, PRE), *Programmer* | heure programmée |
| SCHEDULED, APPROVED, APPROVED\_COND, SUBMITTED (commande) | EXECUTED | exécutant, *Confirmer l'exécution* | termine la tâche d'exécution |
| EXECUTED, REFUSED, EXPIRED, APPROVED\* | CLOSED | système ou décideur | — |
| APPROVED\*, SCHEDULED | EXPIRED | planificateur (`expire_authorizations`) | `valid_until` dépassé sans exécution ; alerte `EXPIRY` |
| CREATED … SCHEDULED | CANCELLED | demandeur ou décideur (motif) | — |

Une autorisation est en ajout seul : elle ne se modifie pas, elle s'annule (`AuthorizationEvent` CANCELLED, motif) ou expire ; sa vérification publique (`/verifier/<code>/`) est journalisée (VERIFIED). `is_valid(at)` = `valid_from ≤ at < valid_until` et non annulée.

### 5.2.4 Tâche (`Task.status`, `alert_level`)

| État | Par | Règle |
| --- | --- | --- |
| PENDING → DONE | titulaire du rôle (ou co-rôle), *Réaliser* / *Fournir* ; ou le système quand le jalon, le document ou la décision attendu arrive | une tâche conjointe (`joint`) exige la signature de chaque rôle (`TaskSignature`) ; une tâche de décision (`request_side = decide`) n'est jamais faite à la main : seule la décision la termine |
| PENDING → NA (sans objet) | le rôle responsable, motif obligatoire | refusé pour une tâche `not_applicable_allowed = false`, pour une tâche de décision attendue par un point d'arrêt si l'acteur n'en répond pas |
| alert\_level NONE → REMINDER → LATE → ESCALATED | planificateur | voir section 9 ; redescend sans bruit quand l'échéance s'éloigne |

### 5.2.5 Jalon et contresignature (`Milestone`, `MilestoneSignature.state`)

Un jalon n'a pas de statut : il existe, horodaté deux fois, et porte des drapeaux : `deferred` (saisie différée), `is_conflict` (saisie concurrente détectée à la synchronisation : conservée, contestation ouverte), `is_rectification` + `rectifies` (nouveau jalon lié à celui qu'il corrige, motif obligatoire, même organisation émettrice), `source` (ONLINE, OFFLINE, PAPER, AIS, SYSTEM). Chaque contresignataire attendu a une ligne `MilestoneSignature` : PENDING → COUNTERSIGNED (contresigne) ou CONTESTED (conteste : ouvre une contestation) ; PENDING → TACIT par le planificateur passé le délai du port.

### 5.2.6 Document (`Document.status`)

| De | Vers | Par | Règle |
| --- | --- | --- | --- |
| — | ISSUED | émetteur (rôle émetteur du type), dépôt ou génération | empreinte SHA-256, type reconnu par le contenu, confidentialité du type, contrepartie obligatoire en N3 |
| ISSUED | SIGNED | chaque signataire requis (rôles du type) | la dernière signature fige le document ; une signature porte l'empreinte exacte de la version |
| ISSUED, SIGNED | REPLACED | émetteur, *Nouvelle version* | nouvelle ligne `version + 1` avec `previous` ; l'ancienne reste lisible |
| ISSUED | CANCELLED | émetteur (organisation émettrice seulement), motif | jamais un document signé |

Le connaissement (`is_bill_of_lading`) n'est émis que si le verrou `BL_ISSUE` est levé (section 8).

**Dépôt automatique des actes.** Certains documents ne dépendent pas d'un clic : la plateforme les génère et les dépose elle-même comme documents générés, sous le rôle de l'auteur de l'acte (`forms.auto_issue`) — l'**acte écrit de chaque décision** (`AUTH_<TYPE>`, approbation, approbation sous conditions ou refus ; confidentialité et lecteurs de la demande, `Document.audience_roles` ; code de vérification et QR pour une approbation ; jamais le motif d'un refus restreint), la **notice de disponibilité** à la remise du jalon `NOR_TENDERED`, le **time sheet** avec le rapport des faits. Une génération qui échoue est journalisée côté serveur et ne bloque jamais l'acte : la partie émet alors le formulaire à la main depuis la page Formulaires. Tout document ainsi déposé est visible dès l'acte dans l'onglet Documents de ses lecteurs (onglet *4. Formulaires standards*, § 4.2).

### 5.2.7 Contestation (`Dispute.status`)

OPEN (ouverte par une partie sur un jalon, une tâche, une mesure, un document, une demande ou autre, avec contrepartie) → ANSWERED (la contrepartie répond ; une réponse ne règle rien) → CLOSED\_AGREED (l'organisation qui l'a ouverte la clot par accord) ou CLOSED\_NOT\_AGREED (l'une des parties ou la capitainerie la clot sans accord). Il n'existe pas de « rejet ». OPEN et ANSWERED bloquent la clôture de l'escale ; une contestation de mesure OPEN ou ANSWERED maintient le verrou du connaissement.

### 5.2.8 Lien d'accès sans compte (`MasterAccessLink`)

Émis (jeton et code hachés, affichés une seule fois ; `auto_issued` quand la plateforme convoque à la déclaration) → nommé (`master_name` à l'émission ou à la première ouverture ; tant qu'il est vide, le lien n'ouvre que la page *Votre nom*) → éteint par révocation (`revoked_at`, motif ; aussi quand le rôle de la partie est révoqué), par expiration (`expires_at` ; capitaine : départ + délai de grâce, au plus `master_link_max_days` ; partie : clôture de l'escale, au plus `party_link_max_days`) ou par la fin de l'escale. Un lien ne porte jamais un rôle décideur.

## 5.3 Droits, confidentialité, cloisonnement

Les droits sont calculés côté serveur pour un **acteur** = une personne (ou un lien sans compte) × les rôles que son organisation tient sur l'escale × les rôles qu'elle peut exercer, avec deux drapeaux : `strong_auth` (second facteur récent) et `is_link` / `is_master` (accès sans compte). Trois couches s'appliquent dans l'ordre : la matrice objet × rôle (ce que le rôle peut faire), la confidentialité de l'objet (qui le voit), le cloisonnement par organisation (qui agit sur un objet qui a un auteur).

### 5.3.1 Matrice objet × rôle (FLX-SPEC-001 §5, `rights.MATRIX`)

Verbes : **C** créer · **V** voir · **S** saisir ou modifier · **A** approuver ou décider · **Cs** contresigner · **Ct** contester · **K** clore · **E** exporter.

| Objet | AGE | NAV | TER | CAP | APO | SVC | ADM | SUR | INS | COM | PRE | DIR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Escale | C S K V | V | V | A K V | S V | V | V | V | V | V E | V | V E |
| Navire | C S V | V Ct | V | A V | V | V | V | V | V | V | — | V |
| Partie | C V | V | V | A V | V | V | V | V | V | V | V | V |
| Demande | C S V | V Ct | C S V | A V | A V | V | A V | A V | — | V | C S V | V |
| Autorisation | V | V | V | C A V | C A V | V | C A V | C A V | — | V | V | V E |
| Jalon | S Cs V | Cs Ct V | S Cs V | V Ct | V | S V | S V | S V | S Cs V | V Ct | S | V E |
| Mesure | V | S Cs V | S Cs V | V | — | — | — | — | S Cs V | V Ct | — | V E |
| Contestation | C V | C V | C V | V A | V | V | V | V | C V | C V | V | V E |
| Document | C S V | C Cs V | C S V | V A | V | V | C A V | C V | C S V | V | C | V E |
| Échange | C V | C V | C V | C V | C V | C V | C V | C V | C V | C V | C V | V |
| Poste | V | — | V | A V | C S A V | S V | — | — | — | — | — | V |
| Tableau de bord | V | — | V | V | V | V | V | V | V | V | V | V E |
| Journal des accès | — | — | — | V | — | — | — | V | — | — | — | V E |

La matrice est nécessaire, pas suffisante : le type de jalon, de document ou de demande restreint encore qui émet, et les règles ci-dessous s'ajoutent.

### 5.3.2 Confidentialité (`Confidentiality`)

| Niveau | Sens | Qui voit |
| --- | --- | --- |
| N1 | de l'escale | toutes les parties de l'escale ayant le verbe V sur l'objet |
| N2 (défaut) | restreint | l'émetteur, les destinataires du type (`audience_roles`, signataires requis), les superviseurs `N2_SUPERVISORS` = {AGE, CAP, DIR}, et COM pour les documents |
| N3 | bilatéral | l'émetteur et la contrepartie nommée (`counterpart_role`), plus la capitainerie pour les exposés d'une contestation ; motif de refus d'un vetting : AGE, COM et le service qui a décidé |
| N4 | sûreté | personne dans le registre : base distincte, dépôt en écriture seule par AGE et NAV, lecture par SUR et CAP, chaque accès journalisé et signalé à l'autorité de sûreté ; un N4 ne se dépose jamais comme document du registre |

Règles de visibilité par objet (telles que codées) : une **tâche** est vue par son rôle et ses co-rôles, par AGE et CAP (toutes), par toute partie sauf un prestataire quand elle est `ANY` ; un **jalon** est vu de tous sauf d'un prestataire, qui ne voit que les siens et ceux qu'il contresigne comme côté terre ; une **demande** est vue selon sa confidentialité, de son demandeur, de ses décideurs et de son exécutant, jamais de l'inspecteur ; un prestataire ne voit que les demandes qu'il a faites et les commandes qui lui sont confiées ; un **document** est vu de son organisation émettrice, puis selon N1/N2/N3 ; un prestataire ne voit que ses propres documents ; une **contestation** montre son en-tête à toute partie et ses exposés aux deux parties et à CAP ; un **fil d'échange** est vu de son organisation créatrice et des rôles invités (N1 : toute partie sauf prestataire non invité ; DIR voit les N2) ; une **alerte** est vue des rôles destinataires, CAP et DIR ; les **mesures** sont vues des rôles ayant V (NAV, TER, INS, AGE, CAP, COM, DIR) ; le **brouillon** d'escale n'est vu que de l'agence et du capitaine.

### 5.3.3 Cloisonnement par organisation (`rights.acts_for`)

Plusieurs organisations peuvent tenir le même rôle sur une escale (deux prestataires, deux inspecteurs, armateur et affréteur). Tout ce qui a un auteur — document, demande, fil, chiffre de mesure, contestation, rectification de jalon, fin d'interruption — n'est lu, remplacé, annulé ou clos que par **l'organisation qui l'a émis**, qu'elle ait agi par un compte ou par son lien sans compte ; le navire est une seule partie, tout lien capitaine valide parle pour lui. Côté terre (TER à quai, PRE en mer), une seule organisation enregistre les jalons, le chiffre terre et contresigne au nom de la terre : celle que l'agence ou la capitainerie a désignée (`CallParty.shore_side`), ou la seule à tenir le rôle ; à plusieurs sans désignation, aucune (refus explicite). Une commande de service nomme son prestataire quand plusieurs participent.

### 5.3.4 Second facteur et accès sans compte

| Situation | Règle |
| --- | --- |
| Connexion de CAP, APO, SUR, et de tout administrateur du port | mot de passe puis second facteur, dès la connexion (`FLUXAA_MFA_REQUIRED_ROLES`) : code de l'application d'authentification (TOTP) ou, depuis la 1.9, code à six chiffres envoyé au courriel du compte quand le port l'accepte ; sans second facteur, ni les pages ni l'API ne s'ouvrent |
| Appareil mémorisé (1.9) | la personne peut demander que le navigateur soit mémorisé (30 jours par défaut) : ses connexions suivantes ne redemandent pas de code ; **une décision en redemande toujours un** (`mfa.session_is_strong` ne reconnaît qu'un code tapé) ; la personne oublie ses appareils depuis *Mon compte* |
| Toute décision, clôture, révocation, acte d'administration | second facteur de moins de `FLUXAA_MFA_STEPUP_SECONDS` (8 h) : redemandé sinon ; par l'API, en-tête `X-MFA-Code` |
| Remplacement de l'application d'authentification | exige un code de l'ancienne ; téléphone perdu : réinitialisation par l'administrateur, journalisée, personne prévenue par courriel |
| Tentatives | limitées par compte et par adresse (mot de passe, second facteur, code d'accès) ; suspension jusqu'à quinze minutes ; le compteur des codes faux est commun à l'application et au courriel ; six envois de code par courriel au plus par heure ; une seule page de connexion, l'administration comprise |
| Lien ou code sans compte | rôles NAV, TER, INS, COM, PRE, SVC seulement ; portée une escale ; nom complet exigé ; jamais `strong_auth` ; ni tableau de bord, ni assistant, ni export, ni espace sûreté ; l'API l'accepte avec `Authorization: Master <jeton>` |
| Comptes d'intégration | jeton d'API créé après second facteur, un seul actif par personne, révocable ; un compte de périmètre `ais` ne peut qu'écrire des observations et des positions AIS |

## 5.4 Points d'arrêt et verrous

Un point d'arrêt (`HoldPoint`, EF-11) est une transition que la plateforme **refuse** tant que les tâches qu'il requiert ne sont pas faites ou que son invariant n'est pas satisfait. Le refus est explicite : il nomme chaque tâche manquante, son responsable et l'action attendue, est écrit au journal (`holdpoint.refused`, lisible par la capitainerie et l'agence) et produit une alerte bloquante. Les tâches requises sont paramétrables par port (`HoldPointRequirement`) ; les invariants de la seconde table ne le sont pas.

**Algorithme (`services/holdpoints.evaluate`)** — pour une transition `T` d'une escale, à l'heure `at` de l'acte (l'heure déclarée d'un jalon, pas l'heure de saisie) et pour une étape de référence (l'étape courante, ou l'étape suivante pour un déhalage) :

1. prendre les exigences du point d'arrêt du port pour `T` : couples (gabarit, numéro de tâche) ;
2. pour chaque tâche de l'escale qui correspond et qui n'est pas rattachée à une autre étape : si elle est `PENDING`, elle manque ; si c'est une tâche de **décision** (`request_side = decide`) faite, vérifier que l'autorisation qu'elle a produite est **en vigueur à `at`** (ni expirée, ni pas encore valable, ni annulée), sinon motif de refus ;
3. ajouter les invariants non paramétrables de `T` ;
4. aucune tâche manquante et aucun motif → autorisé ; sinon lever `HoldPointRefused` (ou `LockRefused` pour le connaissement) avec la liste bilingue des manques.

Une tâche déclarée « sans objet » par le rôle qui en répond ne manque plus ; une tâche de décision attendue par un point d'arrêt ne peut être déclarée sans objet que par son décideur.

### 5.4.1 Transitions gardées et tâches requises (paramétrage livré)

| Transition | Déclenchée par | Tâches requises (gabarit:n° — rôle) |
| --- | --- | --- |
| `DECLARE` déclarer l'escale | AGE | M0:02 jeu de données navire (AGE) · M0:03 certificats statutaires et d'assurance (NAV) · M0:05 contrôle des sanctions (AGE) |
| `GREEN_LIGHT` accorder le feu vert | décision CAP | M0:06 demande de vetting (TER) · M0:07 décision de vetting (CAP) |
| `BERTH_ASSIGN` attribuer un poste | décision APO | M0:06, M0:07, M0:09 feu vert de la capitainerie (CAP) |
| `MOVEMENT_AUTH` autorisation de mouvement | décision CAP | M0:21 libre pratique (ADM) · M0:22 formalités douanières et d'immigration (ADM) · **M0:09b feu vert de la sûreté et de la base navale (SUR, 1.5)** · M5:5.04 rejet des eaux de ballast (CAP, si M5) |
| `PILOT_BOARDING` pilote à bord (arrivée) | jalon SVC | M0:25 autorisation de mouvement (CAP) |
| `BERTHING` amarrage, à couple | jalons SVC / PRE | M0:25 · **M0:09b (SUR, 1.5)** · M3:3.03 zone et fenêtre STS (CAP, si M3) · MA2:A2.02 conditions de houle et courant (CAP, si bouée) |
| `START_TRANSFER` début du transfert / des opérations | jalons TER / PRE (`TRANSFER_START`, `STS_TRANSFER_START`, et `CARGO_OPS_START` pour les autres cargaisons, 1.5) | M0:27 réunion pré-transfert · M0:28 liste de contrôle de sécurité (ISGOTT, BLU ou manutention selon la cargaison) · M0:29 essai d'arrêt d'urgence (vrac liquide) · M0:31 mise en sécurité du poste (TER, vrac liquide) · **M0:09c feu vert du terminal (TER, quai) · M0:09d feu vert du mandant (COM) · M0:31b poste prêt — manutention (TER, quai, hors liquide) (1.5)** ; selon l'opération : M1:1.04–1.07, M2:2.04–2.09, M3:3.01–3.11, M4:4.01–4.06, et depuis la 1.5 MB1:B1.04–B1.07 (cales acceptées, plan BLU convenu, draft survey initial, engins), MB2:B2.05–B2.07, MC1:C1.02 / C1.05, MG1:G1.03 / G1.05, MR1:R1.02 / R1.04, MX1:X1.03 (détail dans l'onglet *5. Catalogues*, point d'arrêt `START_TRANSFER`) |
| `DOUBLE_BANKING` accostage à couple | décision | M9:9.02 accord du navire intérieur (NAV) · 9.04 analyse d'amarrage · 9.06 matrice des opérations simultanées · 9.08 plan de déhalage d'urgence (TER) |
| `HOT_WORK` travaux par point chaud | décision CAP | M7:7.04 autorisation (CAP) · 7.05 certificat de dégazage (INS) · 7.06 permis nominatif (NAV) |
| `BL_ISSUE` émission du connaissement | dépôt AGE | M2:2.16 instruction documentaire écrite (COM) · MB2:B2.16 (vrac sec, 1.5) + invariants ci-dessous |
| `DEPARTURE_CLEARANCE` congé de départ | décision CAP | M0:32 déchets remis (PRE) · M0:33 formalités de sortie (ADM) · M7:7.12 certificats mis à jour (NAV, si M7) |
| `PILOT_BOARDING_DEP` pilote à bord (départ) | jalon SVC | M0:34 congé de départ (CAP) |
| `DEPARTURE` dernière amarre, appareillage | jalons SVC | M0:34 |
| `CLOSE` clôture | CAP | M0:36 rapport des faits produit et signé (AGE) + invariants |
| déhalage `SHIFT_START` | jalon SVC | étape suivante planifiée ; autorisation de mouvement en vigueur à l'heure du fait ; tâches bloquantes de l'étape suivante (celles du point d'arrêt `PILOT_BOARDING` évalué sur cette étape) |

### 5.4.2 Invariants non paramétrables

| Verrou | Règle | Qui pourrait le lever |
| --- | --- | --- |
| Connaissement | impossible sans l'instruction documentaire écrite du mandant (M2:2.16 faite), sans accord sur la quantité (certificat de quantité M2:2.15 fait), avec une contestation de mesure non close (OPEN ou ANSWERED) ou un écart bord/terre final hors tolérance | personne — ni rôle, ni paramétrage, ni administrateur |
| Poste et feu vert | impossibles sans une acceptation de navire (vetting) valide et non expirée quand l'escale en a demandé une | personne |
| Clôture | impossible tant qu'une contestation n'est pas close (une réponse ne suffit pas), qu'une mesure est incomplète (valeur bord ou terre absente) ou, depuis la 1.9, qu'un mouvement d'urgence n'est pas régularisé par son compte rendu | la capitainerie peut clore une contestation sans accord, jamais la trancher ; elle écrit le compte rendu |
| Retenue (1.9) | un navire retenu après une inspection à bord n'obtient ni congé de départ, ni pilote au départ, ni départ (`DEPARTURE_CLEARANCE`, `PILOT_BOARDING_DEP`, `DEPARTURE`) tant que la retenue n'est pas levée | une autorité du port (CAP, APO, ADM, SUR), par un acte motivé |
| Reçu de bord (1.9) | là où les opérations de l'escale prévoient un reçu de bord, le connaissement n'est pas émis avant lui | le port, par son réglage `Port.mates_receipt_lock` — l'accord sur la quantité, lui, n'est pas un réglage |
| Autorisation périmée | une tâche de décision faite n'ouvre un point d'arrêt que si son autorisation est en vigueur à l'heure du fait | une nouvelle demande décidée |
| Décision sans objet | une tâche de décision ne se fait pas à la main et ne se déclare sans objet que par son décideur | — |
| Escale close | aucune écriture sur une escale close, archivée, rejetée, annulée ou expirée (`PortCall.is_terminal_state`, `errors.ensure_open`) : ni document, ni formulaire, ni parcelle, ni inspection, ni proposition de décompte ; seul l'acte écrit de la décision qui l'a close ou rejetée y est encore déposé (1.9 : un formulaire pouvait encore y être déposé à la main depuis la 1.4) | — |

**Message de refus (O).** Format, en français et en anglais, affiché dans un encadré dédié et renvoyé par l'API (`409 hold_point_refused`, `missing[]`, `reasons[]`) : « Refusé : « *transition* » n'est pas encore possible. Tâche manquante `M0:25` « *intitulé* » — responsable : *rôle* — action attendue : *nature*. » puis les motifs d'invariant. Le même texte est journalisé et devient une alerte bloquante adressée à CAP, AGE et au rôle qui a tenté l'acte. Depuis la 1.4, l'encadré nomme pour chaque tâche manquante **qui en répond** (les organisations tenant le rôle, avec leur moyen d'agir : compte, lien d'accès, ou rien) et offre à qui le regarde ses propres moyens d'agir (fournir le document, confirmer, relancer la partie, remettre son accès au capitaine) — §5.5.6.

## 5.5 Contrôle des pertes et interface navire/terre (version 1.4, FLX-CDC-002 §6.12)

### 5.5.1 Journal de pompage tenu par les deux bords (`measurements.open_pumping_sheet`, `add_pumping_entry`, `compare_sides`)

| Règle | Détail |
| --- | --- |
| Deux feuilles | le navire (capitaine par son lien, ou compte NAV) ouvre la feuille **bord** (`PumpingLogSheet.side = SHIP`), le terminal qui parle au nom du côté terre la feuille **terre** ; une feuille porte la citerne ou le bac, le produit, le niveau de départ et d'arrêt prévu, le barème (m³ par mètre), la densité, le VCF, la quantité prévue (m³ et t — t = m³ × d × VCF quand elle n'est pas saisie), le débit et la pression attendus, les heures estimées ; plusieurs feuilles par côté (changement de bac) ; la feuille est **terminée** par son côté (niveau d'arrêt réel, volume final = dernier cumul si absent) et n'accepte plus de relevé |
| Un relevé | heure déclarée, pression au collecteur, débit, température, **niveau (mm)**, **quantité transférée depuis le relevé précédent (m³)**, **cumul (m³)**, cumul (t), remarque ; ce que la partie ne saisit pas est **calculé depuis la feuille** et figé dans le relevé (append-only) : transféré = |niveau − niveau précédent (ou de départ)| / 1000 × barème ; cumul = cumul précédent + transféré ; tonnes = cumul × d × VCF ; débit = transféré ÷ heures écoulées. Un relevé sans feuille désignée rejoint la feuille ouverte du côté (appli terrain) ; émetteur unique : NAV pour le bord, TER parlant pour la terre ; COM, INS et les autres lisent |
| Appariement | un relevé terre et un relevé bord déclarés à moins de **45 minutes** l'un de l'autre forment une ligne (`compare_sides`, `PAIRING_WINDOW`) ; écart = **terre − bord**, horaire (sur le transféré) et cumulé (sur le cumul), en m³ et en % du chiffre bord ; aucun chiffre n'est la référence |
| Même période (1.10) | le transféré d'un relevé couvre le temps écoulé depuis le relevé précédent **de la même feuille**. L'écart horaire n'est pas calculé quand les deux relevés d'une ligne couvrent visiblement des périodes différentes : chaque bord avait un relevé précédent, et ces deux relevés n'étaient pas appariés entre eux (un bord a sauté un relevé : son relevé suivant couvre deux heures, celui de l'autre une seule). La ligne porte alors `periods_differ` (« périodes différentes » à l'écran), l'écart cumulé reste calculé et lève seul l'alerte. Le premier relevé d'un bord n'a pas de précédent : sa quantité est celle qu'il déclare pour l'heure, et elle est comparée. *Avant la 1.10 l'écart horaire était calculé dans tous les cas, et levait l'alerte du seuil d'arrêt sur un transfert équilibré (`tests/test_loss_control.py::test_the_hourly_deviation_compares_the_same_period_or_nothing`).* |
| Seuil d'arrêt | quand l'écart horaire **ou** cumulé dépasse `Port.quantity_tolerance_pct` (0,300 %, la règle des journaux de pompage des terminaux « arrêter le déchargement pour investigation si l'écart dépasse 0,3 % »), une alerte `QUANTITY` est créée (pièce du dossier, rapport des faits) et notifiée **en temps réel** aux lecteurs du journal ; la plateforme signale et ne tranche pas, n'arrête rien |
| Lecteurs | décidés au paramétrage (`ReportAccess PUMPING_LOG`, défaut NAV, TER, CAP, INS, COM, DIR, AGE) ; le journal imprimé (`PUMPING_LOG`, formulaire généré, émis par TER ou NAV) suit les lecteurs de son type de document |

### 5.5.2 Relevés par citerne validés par l'inspecteur (`add_tank_reading`, `review_tank_reading`, `rights.tank_reading_visible`)

| Règle | Détail |
| --- | --- |
| Qui relève | les citernes à cargaison du navire : le navire ; les bacs du terminal : le terminal qui parle pour la terre ; nul autre (COM, INS, AGE : refus) ; une mesure (`Measurement`) porte les relevés de ses deux côtés en plus des totaux déclarés |
| Un relevé | citerne, creux ou innage (mm), température, eau libre, densité à 15 °C, TOV, GOV, VCF, GSV, masse ; GSV = GOV × VCF et masse = GSV × densité sont calculés quand ils ne sont pas saisis (API MPMS ch. 12) ; au moins une valeur ; scellé, append-only ; une **correction** est un nouveau relevé qui remplace le précédent (`supersedes`) |
| Validation | seul l'inspecteur (INS) **valide** ou **rejette** (motif obligatoire) le dernier relevé d'une citerne, une seule fois (`TankReadingReview`, append-only ; le dernier examen fait l'état : PENDING, VALIDATED, REJECTED) ; un relevé remplacé ne s'examine plus |
| Visibilité | un relevé en attente ou rejeté n'est vu que par **son côté** (le navire ; le terminal qui l'a saisi) et par l'inspecteur ; un relevé **validé** est vu par les lecteurs des mesures (`ReportAccess MEASUREMENTS`) ; l'export et l'API suivent la même règle ; l'écran montre par côté le total des citernes validées face au chiffre déclaré du côté, et le nombre de relevés en attente ou rejetés |
| Notifications | relevé saisi → l'inspecteur (temps réel, une fois par mesure, côté et heure) ; validé → les lecteurs (une fois par mesure, côté et heure) ; rejeté → le côté et l'agence (temps réel : le capitaine n'a pas de compte, l'agence relaie) |

### 5.5.3 Lecteurs décidés au paramétrage (`ReportAccess`, `rights.report_readers`, `DocumentType.readers_exact`)

| Rapport | Qui lit (défaut) | Où se règle |
| --- | --- | --- |
| Journal de pompage (`PUMPING_LOG`) | NAV, TER, CAP, INS, COM, DIR, AGE | administration → *Accès aux rapports* |
| Mesures et relevés validés (`MEASUREMENTS`) | NAV, TER, CAP, INS, COM, DIR, AGE | idem (remplace la colonne V de la matrice `measurement`) |
| Liste de contrôle navire/terre (`SAFETY_CHECKLIST`) | NAV, TER, CAP, APO, INS, AGE, SUR, DIR ; les deux bords lisent toujours | idem |
| Tableau des escales du port (`CALL_BOARD`) | tous les rôles sauf NAV | idem |
| Time sheet (`TIME_SHEET`) | **toutes les parties** (N1) ; émis par AGE, TER ou NAV | type de document |
| Certificat de qualité (`QUALITY_CERT`) | TER, COM (trader, superintendant, contrôle des pertes), NAV, INS (émetteur), CAP, APO, DIR — **pas l'agence** : `readers_exact` retire la règle N2 qui ajoute AGE, CAP, DIR et COM | type de document (*lecteurs limités à la liste*) |

`bootstrap_ports` crée les lignes manquantes avec ces défauts et ne touche jamais au réglage du port ; la migration `0015` applique les nouveaux défauts aux ports déjà installés **seulement** s'ils tiennent encore l'ancienne valeur du catalogue.

### 5.5.4 Cloisonnement entre agences et tableau des escales du port (`board`)

Les informations opérationnelles d'une escale (parties, tâches, demandes, documents, mesures, journal de pompage, liste de contrôle, échanges, journal, export, API) ne sont accessibles qu'aux organisations qui y tiennent un rôle actif (`rights.call_queryset_for_user`, `actor_for_call`) : une autre agence répond *introuvable* (404) sur chaque page et chaque route API de l'escale, ne reçoit aucune notification, ne voit pas la référence dans ses listes. Le **tableau des escales du port** (`/escales/port/`, `GET /api/v1/board/`) montre à tout compte du port autorisé (`CALL_BOARD`) chaque escale déclarée et non close (actives ; parties ou closes depuis moins de 24 h à l'ATD) avec les seuls champs d'un tableau de port : navire (nom, OMI, pavillon), agence, zone ou poste, gabarits d'opération (codes), état, ETA/ATA, ETB/ATB, ETD/ATD ; jamais le produit, la quantité, les parties ou un lien : la référence et le lien n'apparaissent que pour les organisations qui tiennent un rôle sur l'escale (*consultation seule* sinon).

### 5.5.5 Liste de contrôle navire/terre en ligne (`services/checklist`, `SafetyChecklist`)

| Règle | Détail |
| --- | --- |
| Ouverture | le navire ou le terminal parlant pour la terre ouvre la liste (une seule ouverte à la fois ; versions successives) ; les points du catalogue (`apps/registry/ssscl.py`, structure de l'ISGOTT 6e éd. : 1A, 1B, 2, 3, 4, 5A accords, 6 vérifications répétées — 45 points, formulés par la plateforme) sont **copiés dans l'enregistrement** : une liste signée reste lisible telle que signée ; intervalle des vérifications répétées saisi à l'ouverture ou convenu au point 5A.8 |
| Réponses | chaque côté coche ses points (oui / non / sans objet), les points communs demandent les deux ; un « non » exige une remarque et notifie l'autre bord, l'agence et la capitainerie en temps réel ; les accords (5A) sont écrits par l'un ou l'autre côté ; chaque réponse est un enregistrement scellé et nominatif (append-only), la dernière réponse par point et par côté fait l'état |
| Signature | un côté signe quand tous ses points sont « oui » ou « sans objet » et que les accords sont écrits ; la signature signe aussi la **tâche conjointe M0:28** pour son rôle ; la seconde signature clôt la liste (`SIGNED`), termine M0:28, ce qui enregistre le jalon système `SSSCL_SIGNED` (point d'arrêt du début de transfert) et dépose le formulaire `SSSCL` pré-rempli des coches (document généré, lié à la liste) |
| Après signature | seules les vérifications répétées (points R) se cochent à nouveau, numérotées (`repetition` 1, 2…), jusqu'à la clôture de l'escale ; la prochaine échéance = dernière répétition (ou signature) + intervalle |
| Annulation | l'agence ou la capitainerie annule une liste ouverte (motif) ; une liste signée ne s'annule pas |
| Lecture | les deux bords toujours ; les autres rôles selon `SAFETY_CHECKLIST` ; le capitaine la renseigne depuis son téléphone (page `/escales/<id>/liste-de-controle/`, sans menu) |

### 5.5.6 Préparation de la déclaration (`services/preparation`)

| Règle | Détail |
| --- | --- |
| Ce qui manque, qui en répond | `preparation.readiness` : pour chaque tâche que le point d'arrêt `DECLARE` attend (M0:02 jeu de données navire — AGE ; M0:03 certificats — NAV, **co-rôle AGE** depuis la 1.4 ; M0:05 sanctions — AGE), les organisations tenant le rôle ou un co-rôle, avec leur moyen d'agir (comptes, lien d'accès, accès capitaine valide) et l'action qui la termine (document à fournir, demande, jalon, confirmation) ; affiché dans l'aperçu (*Avant la déclaration*, brouillon, AGE et CAP) et dans l'encadré de refus |
| Les certificats par l'agence | l'agence dépose les certificats statutaires pour le compte du capitaine (type `CERTIFICATES`, émetteurs NAV et AGE) et la tâche M0:03 se termine (co-rôle) ; l'acte est journalisé sous le rôle AGE |
| Accès capitaine par courriel | `issue_master_link(send_to=…)` : le lien et le code sont envoyés au capitaine avec la **liste de ce que le port attend de lui** (tâches NAV en attente, avec leurs échéances) ; journal `master_link.sent` ; le lien et le code restent affichés une fois à l'agence |
| Relance | l'agence ou la capitainerie relance une tâche en attente (`remind`) : notification temps réel aux comptes du rôle (jamais au rôle de l'émetteur de la relance) ; pour le navire, courriel à l'adresse de l'accès capitaine — refus explicite s'il n'a pas d'accès valide ou si l'accès a été remis sans adresse ; journal `task.reminded` ; dernière relance affichée |
| À la création | les autres comptes de l'agence sont notifiés de ce que la déclaration attend (le créateur le lit à l'écran) |

## 5.6 Généralisation de la plateforme (version 1.5, FLX-CDC-002 §6.13)

### 5.6.1 Validité d'une annonce et reprise (`calls.validity_for`, `expire_call`, `renew_call`, `scheduler.watch_validity`)

| Règle | Détail |
| --- | --- |
| Fixée à l'annonce | chaque escale porte une validité en jours (`PortCall.validity_days`, obligatoire à l'annonce ; défaut `Port.default_validity_days` = 15, plafond `Port.max_validity_days` = 90 ; entier entre 1 et le plafond) et la date qu'elle fixe (`valid_until` = création + validité) ; l'API la reçoit (`validity_days`) ou prend le défaut |
| Rappels | le planificateur (`watch_validity`, toutes les minutes avec les autres surveillances) notifie l'agence et la capitainerie **72 h puis 24 h** avant l'échéance (`VALIDITY_REMINDERS_H`), une fois chacun (le rappel de 24 h en temps réel) |
| Obsolescence | à l'échéance, une escale **pas encore à quai** (DRAFT, DECLARED, ACCEPTED, PLANNED, APPROACHING) passe **Obsolète** (`EXPIRED`, `expired_at`), ses liens d'accès s'éteignent, l'agence, la capitainerie et l'autorité portuaire sont notifiées en temps réel ; elle reste lisible et exportable, aucune écriture n'y est plus acceptée ; une escale **à quai ou au-delà n'est jamais interrompue** : son dépassement (`validity_overrun`, heures au-delà de `valid_until`) est signalé chaque jour et compté |
| Reprise | l'agent principal refait l'annonce (`renew_call`) : nouvelle escale en brouillon, même navire, zone, opérations, modules, cargaison, quantité, voyage, parties et accès, même validité en jours comptée depuis la reprise, `renewed_from` ; une seule reprise non terminée par escale ; l'ancienne pointe vers la nouvelle |
| Facturation | la validité annoncée, le temps passé au port et le dépassement sont la base de facturation de l'escale : `PortCall.billing_basis()` (validité, du / au, arrivée, départ, clôture, obsolescence, heures au port, heures de dépassement) est exposée dans la fiche (*Validité de l'annonce*), le time sheet (section E) et l'API (`billing_basis`) ; la plateforme ne facture pas, elle donne les chiffres |

### 5.6.2 Feux verts de chaque partie (`tasks.green_lights`, `complete_task`, `withdraw_green_light`)

| Règle | Détail |
| --- | --- |
| Quatre feux | des tâches du socle commun portent `green_light` : **M0:09** capitainerie (donné par la décision sur la demande *Feu vert*), **M0:09b** sûreté et base navale (SUR, ETA − 24 h), **M0:09c** terminal (TER, ETB − 6 h, escales à quai), **M0:09d** mandant — armateur / affréteur (COM, ETB − 6 h) ; un port en ajoute ou en retire dans le gabarit M0 (case *feu vert* d'une tâche de version brouillon) |
| Ce qu'ils gardent | M0:09b est requis par `MOVEMENT_AUTH` (autorisation de mouvement) et `BERTHING` (amarrage) ; M0:09c et M0:09d par `START_TRANSFER` (début du transfert ou des opérations) ; un refus de point d'arrêt les nomme comme toute tâche manquante |
| Donner | la partie qui tient le rôle le donne depuis le panneau de l'aperçu ou sa ligne de tâche (`task_complete`, note facultative ; COM y est admis bien qu'il ne fasse aucune autre tâche de confirmation) ; l'acte est journalisé et notifié en temps réel à AGE, CAP, NAV, TER |
| Retirer | la partie qui l'a donné, ou la capitainerie, le **retire avec un motif obligatoire** (`withdraw_green_light`) : la tâche redevient à faire avec la mention *retiré par \<rôle> : \<motif>*, les points d'arrêt qu'elle garde se referment aussitôt, toutes les parties concernées sont notifiées (*FEU VERT RETIRÉ par … — motif*) ; le feu vert de la capitainerie, lié à une autorisation, se retire par l'annulation de l'autorisation |
| État | `green_lights(call)` donne pour chaque feu : *donné* (par qui, quand), *attendu* (échéance), *refusé* (décision de refus sur la demande), *sans objet* (tâche non applicable) ; même lecture dans l'API (`GET …/green-lights/`) |

### 5.6.3 Accès contrôlé au dossier et agences associées (`CallParty.access`, `rights.access_of`, `can_act_in`, `require_act`, `calls.set_party_access`)

| Règle | Détail |
| --- | --- |
| Agent principal | l'agence qui annonce l'escale (`PortCall.agency`) est l'**agent principal** : elle seule déclare, révise les heures, annule, confirme la clôture et refait l'annonce ; elle donne à chaque partie qu'elle invite l'accès au dossier |
| Trois niveaux | `FULL` : tous les onglets de son rôle, agit dans son rôle ; `PARTIAL` : les onglets listés (`scopes` parmi aperçu, parties, tâches, demandes, jalons, documents, mesures, contestations, échanges, journal), agit dans ces onglets seulement ; `READ` : tous les onglets de son rôle, **aucun acte** ; l'agent principal, les parties par défaut du port et les parties invitées par la capitainerie gardent l'accès complet — une tentative de le restreindre est refusée |
| Qui fixe | à l'annonce (ligne de partie, accès prédéfini), à l'invitation et à tout moment depuis l'onglet Parties (`party_access`) par l'agent principal ou la capitainerie ; journal `party.access`, partie notifiée |
| Application | écran : les onglets hors accès ne sont pas offerts, un onglet demandé hors accès ramène au premier permis ; une partie sans droit d'agir ne voit aucun bouton d'action (`_strip_acts`) ; chaque action POST est rattachée à un onglet (`ACTION_SCOPES`) et `rights.require_act` la refuse hors accès avec un refus explicite (*Votre accès à cette escale est en lecture seule…* / *… ne couvre pas cette partie du dossier (tâches) : l'agent principal le donne*) ; API : les vues de sous-ressources portent leur onglet (`CallAPIView.scope`) — 404 hors accès en lecture, refus en écriture ; `your_access` dans la représentation de l'escale |
| Agences associées | une opération peut nommer **plusieurs agences** : l'agent principal invite une autre agence du port avec le rôle AGE (`AGENCY_INVITABLE_ROLES` comprend AGE) et l'accès voulu ; l'agence associée voit l'escale dans sa liste, agit dans son accès, et n'est jamais agent principal ; une agence associée n'invite pas |
| Rôles tenus à plusieurs | toute partie dont le rôle est tenu par plusieurs organisations (deux terminaux, deux inspecteurs…) reçoit son propre accès ; la désignation *parle pour la terre* reste celle de la 1.3 |

### 5.6.4 Transbordement navire-navire : deux escales, deux équipes (`calls._create_sts_partner`, `measurements.counterpart_entries`)

| Règle | Détail |
| --- | --- |
| Deux escales | un STS implique le navire qui **livre** et celui qui **reçoit** (`PortCall.sts_role` : DONOR / RECEIVER) ; chacun a **sa propre escale**, son agence, ses parties, ses tâches et ses mesures ; les deux sont reliées (`linked_call`, rôles inverses) |
| Création | à l'annonce, l'agence nomme son rôle et le partenaire : une escale déjà annoncée (la sienne), un navire enregistré ou un navire nouveau ; dans les deux derniers cas la plateforme **crée l'escale du partenaire** aussitôt — sous l'agence nommée (une agence du port) ou la sienne — avec la zone STS, le gabarit M3 et le module MA3, le rôle inverse, la même cargaison et la même validité ; l'agence qui annonce y est inscrite comme **agence associée** (accès complet) pour suivre l'opération ; l'API fait de même (`sts_partner`) |
| Journaux rapprochés | sur une escale STS, la « terre » du journal de pompage est le journal **bord du partenaire** : `compare_sides` apparie les relevés des deux navires (fenêtre de 45 min), l'écart affiché et exporté est *partenaire − bord* ; les feuilles, relevés et validations restent ceux de chaque escale |
| Invariant | un navire ne peut être son propre partenaire ; l'agence du partenaire doit être une agence du port ; l'un livre, l'autre reçoit |

### 5.6.5 Documents attendus dès l'annonce (`tasks.request_documents`, `Task.requested_at_creation`)

| Règle | Détail |
| --- | --- |
| Obligatoires | les documents que les gabarits exigent (tâches de nature F) sont instanciés comme avant et bloquent ce qu'ils bloquent ; l'annonce les liste, par opération cochée, pour information |
| Ajoutés | l'agence ajoute à l'annonce les documents **facultatifs du catalogue** (`expected_documents`, tout type non généré actif) et **tout autre document** de la liste ouverte (`custom_documents` : libellé, rôle émetteur, heures avant l'ETA) ; après l'annonce, l'agence ou la capitainerie en demande d'autres depuis l'onglet Documents (`documents_request`) |
| Ce qu'ils deviennent | chaque document demandé devient une **tâche non bloquante** de nature F de la partie qui l'émet (numéro `D1`, `D2`…, type de document du catalogue ou `OTHER` pour un libellé libre, échéance relative à l'ETA, `requested_at_creation`), notifiée à la partie, visible dans *Documents attendus* ; la fournir termine la tâche ; la liste n'est jamais close |

### 5.6.6 Toutes les cargaisons (`CargoKind`, `CallTemplate.cargo_kinds`, `TemplateTask.cargo_kinds`, `checklists`, `forms`)

| Règle | Détail |
| --- | --- |
| Nature de cargaison | chaque escale porte une nature (`PortCall.cargo_kind` : vrac liquide, vrac sec, conteneurs, marchandises diverses, roulier, autre) et chaque navire un type (`Vessel.vessel_kind`) ; la nature choisit les **gabarits** offerts (`CallTemplate.cargo_kinds` ; M1, M2, M3, M6, MA2 : liquide ; MB1, MB2 : vrac sec ; MC1 : conteneurs ; MG1 : divers ; MR1 : roulier ; MX1 : toute escale ; M4, M5, M7, M8, M9, MA3 : toutes), les **tâches du socle commun** qui s'appliquent (`TemplateTask.cargo_kinds` : M0:29 et M0:31 réservées au liquide, M0:31b au quai hors liquide), les **unités** (`UNITS_BY_CARGO`), les **natures de mesure** (draft survey, pesée, pointage), la **liste de contrôle** (`checklists.standard_for` : SSSCL, BLU, CARGO) et les **formulaires** (`Form.cargo_kinds`, `Form.templates`) |
| Gabarits livrés | MB1 déchargement de vrac sec (17 tâches : manifeste et plan de déchargement, cales acceptées, plan BLU convenu, draft survey initial et final, engins et trémies, cadence, nettoyage, out-turn…), MB2 chargement de vrac sec (19 : déclaration IMSBC, humidité et TML, cales inspectées, séquence de chargement, trimming, instruction documentaire, connaissement…), MC1 opérations conteneurs (13 : bay plan, liste des mouvements, EDI, reefers, DG, pointage, EIR…), MG1 marchandises diverses et colis (14 : plan d'arrimage, assujettissement, pointage, reçus de bord, constats), MR1 roulier (12 : liste des véhicules, rampe, saisissage, pointage, dommages), MX1 autre escale — passagers, navire d'État, pêche, recherche, relâche (9 : objet, autorisations, services, sûreté) ; jalons `HOLDS_ACCEPTED`, `DRAFT_SURVEY_INITIAL`, `CARGO_OPS_START` (point d'arrêt `START_TRANSFER`, pose T0), `CARGO_OPS_END` (pose T1), `DRAFT_SURVEY_FINAL` ; 18 types de document (manifeste, plan d'arrimage, bay plan, déclaration DG, déclaration IMSBC, accord BLU, draft survey, inspection des cales, pointage, reçu de bord, out-turn, constat de dommages, liste BLU, liste manutention, PAEC, grille de vetting, plan de manutention, plan d'occupation) |
| Listes de contrôle | vrac liquide : ISGOTT (45 points, 7 parties) ; vrac sec : **Code BLU** (22 points : avant l'arrivée, avant les opérations, pendant, après ; navire / terminal / commun) ; conteneurs, divers, roulier, autre : **opérations de manutention** (20 points : accès et passerelle, engins et grues, arrimage et marchandises dangereuses, communications et urgence) ; même mécanique (ouverture, réponses des deux bords, signatures, répétitions, formulaire déposé) |
| Formulaires | quinze formulaires ajoutés (PAEC et plan de manutention pour le liquide ; grille de vetting ; manifeste, plan d'arrimage, bay plan, déclaration DG, déclaration IMSBC, accord BLU, draft survey, inspection des cales, pointage, reçu de bord, out-turn, constat de dommages) ; le time sheet s'adapte (opération, jalons `CARGO_OPS_*`, validité et dépassement en section E) ; les formulaires liquides (journal de pompage, pré-transfert, ullage, flexibles, SSSCL) ne sont offerts qu'au vrac liquide |
| Migration | `0017_catalogue_1_5` publie pour chaque port une nouvelle version de M0 (tâches 09b, 09c, 09d, 31b ; 09 marquée feu vert ; 29 et 31 réservées au liquide), ajoute les gabarits, jalons, types de document et points d'arrêt du catalogue cargo ; les escales en cours gardent leur version de gabarit, leurs tâches M0:09 existantes sont marquées feu vert |

## 5.7 L'annonce s'adapte à l'opération (version 1.6, FLX-CDC-002 §6.13, EXG-R-11)

### 5.7.1 Questions propres à chaque modèle d'opération (`CallTemplate.intake_schema`, `PortCall.operation_details`, `services/intake`)

| Règle | Détail |
| --- | --- |
| Fiche d'intention d'un modèle | chaque modèle d'opération ou module porte les **questions que le port pose à l'annonce quand il est choisi** (`intake_schema`, même grammaire que `RequestType.form_schema` : `key`, `label_fr/en`, `type` text / textarea / number / integer / datetime / boolean / select, `required`, `options`, `help_fr/en`) ; le catalogue livre les fiches de M1 à M9, MA3, MB1, MB2, MC1, MG1, MR1 et MX1 (`catalog.INTAKE`) ; le port les adapte dans l'administration (ajout, retrait, caractère obligatoire) |
| Formulaire adaptatif | l'annonce affiche le bloc de chaque modèle **au moment où il est coché** (`fieldset[data-intake]`, script `app.js`) ; une question obligatoire ne lie que tant que son bloc est visible (`data-required` → `required`) ; côté serveur `intake.parse_intake` ne lit que les modèles choisis, type chaque réponse (nombre à virgule ou espace accepté, entier, date-heure du port, option de la liste, case à cocher) et refuse une question obligatoire sans réponse (*M4 — Quantité totale (t) est obligatoire pour cette opération*) ; le formulaire revient rempli |
| Conservation | les réponses sont gardées sur l'escale par code de modèle (`operation_details` : `{"M4": {"grade": "VLSFO", "quantity_mt": 450}}`), inscrites au journal `call.created`, montrées sur l'aperçu (*Déclaré à l'annonce*, `intake.declared`), reprises à la reprise d'une annonce (`renew_call`), copiées au partenaire d'un STS (M3) et d'un accostage à couple (M9), servies par l'API (`operation_details`, `declared`) et par l'export (format 1.3). **Lecture** : comme le produit et la quantité, ces réponses (soutier, grade et quantité soutés, trois dernières cargaisons, manutentionnaire…) ne sont montrées qu'à ceux qui lisent l'escale entière (`rights.can_see_full_call`) — un prestataire nommé sur l'escale ne les lit ni sur l'aperçu ni par l'API ; il lit ce qui le concerne dans la demande qui lui est adressée |
| Préremplissage des demandes | une demande ne commence qu'avec ce dont le registre répond (`intake.prefill_for_request`) : **(1)** les réponses aux questions **du modèle dont une tâche lève cette demande**, pour les clés que la fiche et le formulaire partagent — `BUNKERING` ← M4 (grade, quantité, soutier, accord du terminal), `BALLAST_DISCHARGE` ← M5 (volume, méthode), `GAS_FREEING` ← M6 (méthode), `HOT_WORK` et `IMMOBILIZATION` ← M7 (travaux ; durée, remise en service), `CREW_CHANGE` ← M8 (relevants, débarquants), `STS_ZONE` ← M3 (fenêtre, POAC), `DOUBLE_BANKING` ← M9 (objet, durée), `ANCHORAGE_POSITION` ← MA3 (arrivée en rade) ; **une clé partagée par hasard avec un autre modèle n'est pas reprise** (le volume de ballast n'est pas un volume de déchets, la durée d'un accostage à couple n'est pas celle d'une immobilisation, la fenêtre d'un transbordement n'est pas le créneau d'un poste) ; **(2)** les faits du navire déclarés une fois, quel que soit le modèle qui les a demandés (`intake.SHARED_KEYS` : `last_cargoes`, les trois dernières cargaisons → `VESSEL_ACCEPTANCE`) ; **(3)** ce que l'escale dit elle-même (`product`, `quantity`, `requested_berth` → `VESSEL_ACCEPTANCE`) et le navire de son lien (`partner_vessel` d'un STS, `inner_vessel` d'un accostage à couple). Un choix repris dans un champ libre s'y lit en clair, plus par son code. La demande, sur l'onglet Demandes comme sur la ligne de sa tâche, porte la mention *prérempli depuis l'annonce — à vérifier avant d'envoyer* ; rien n'est prérempli pour qui ne lit pas l'escale entière |
| Occupation du poste | quand l'agence choisit un poste et une fenêtre (ETA / ETB / ETD), un fragment HTMX (`/escales/nouvelle/occupation/`, `calls.berth_occupation`) lui montre **qui tient ou attend ce poste sur la fenêtre** (escales actives dont le poste attribué ou demandé est celui-là et dont la fenêtre — ATB/ETB/ETA à ATD/ETD, 36 h par défaut — chevauche) et lui propose un autre poste, d'autres heures ou un accostage à couple ; à la création, le même chevauchement vaut un avertissement si M9 n'est pas choisi |

| Parties proposées par l'opération | chaque modèle porte les **parties qu'il appelle habituellement** (`apps/core/parties.PARTIES_BY_OPERATION` : M1 terminal pétrolier, inspecteur de cargaison, réceptionnaire, laboratoire ; M3 prestataire STS (POAC, défenses, flexibles), inspecteur, affréteur ; M4 soutier, inspecteur de soutage ; M6 installation de réception, nettoyage de citernes ; M7 entreprise de réparation, classification, plongée ; M8 agence de relève, avitailleur, eau douce, médical ; M9 fournisseur de défenses ; MB1 / MB2 terminal de vrac, manutentionnaire, draft surveyor, réceptionnaire ou chargeur, pont-bascule ; MC1 terminal à conteneurs, manutentionnaire, transitaire ; MG1 / MR1 terminal, manutentionnaire, société de pointage, réceptionnaire). L'annonce les liste **au moment où le modèle est coché** (`[data-party-hints]`), chacune avec son rôle et la raison de sa présence ; un bouton **ajoute la ligne de partie** avec le rôle et la nature préremplis (`app.js`, `addRow`). Suggestion issue de la pratique portuaire, jamais une obligation : la liste des parties reste ouverte, et les natures `BULK_TERMINAL`, `CONTAINER_TERMINAL`, `GENERAL_CARGO_TERMINAL`, `STEVEDORE`, `LASHING`, `FUMIGATION`, `WEIGHBRIDGE`, `TALLY_COMPANY`, `BUNKER_SURVEYOR`, `FREIGHT_FORWARDER` complètent le catalogue des natures de parties |
| Compatibilité navire / poste à l'annonce | le même fragment lit, dès qu'un poste est demandé et qu'un navire est choisi (ou qu'un DWT est saisi pour un navire nouveau), les **limites d'acceptation du poste contre les caractéristiques du navire** (`forms/cargo.vetting_rows_for`, mêmes lignes que la grille de vetting : LOA, tirant d'eau, largeur, déplacement, port en lourd, collecteur, tirant d'air, âge, SWL) et l'avis (`vetting_verdict`) ; seules les lignes évaluables s'affichent (✓ dans la limite, ✗ limite obligatoire dépassée, ! vigilance) ; un poste dont les natures de cargaison reçues (`Berth.cargo_kinds`) excluent la nature choisie est signalé. Lecture indicative avant la demande de poste : la grille complète du terminal reste le formulaire `VETTING_CHECKLIST` émis sur l'escale |

### 5.7.2 Accostage à couple nommé à l'annonce (`calls.create_call(db_partner=…)`, `_create_db_partner`, `_on_board`, `complete_reciprocal_link`)

| Règle | Détail |
| --- | --- |
| Bloc de l'annonce | cocher le module **M9** révèle le bloc *Accostage à couple* : la **position** de ce navire — `OUTER` vient à couple du navire à quai, `INNER` est à quai et reçoit l'autre —, puis **l'autre navire** : une **escale du port** (`db_partner_call`, toute agence : les escales déclarées ou plus avancées, non terminées, à quai ou attendues à quai, telles que la conférence de placement les montre — `_double_banking_candidates`, lecteurs `CALL_BOARD`), un **navire enregistré** sans escale (`db_partner_vessel`) ou un **navire nouveau** (`db_imo`, `db_name`…), et pour ces deux derniers l'**agence de l'autre navire** (`db_partner_agency`, vide = la mienne) ; sans autre navire, l'annonce avec M9 est refusée |
| Même agence | l'escale désignée appartient à l'agence (ou l'acteur est la capitainerie) : les deux escales sont liées **dans les deux sens** aussitôt (`link_kind` OUTER / INNER réciproques, journal `call.linked` des deux côtés) |
| Autre agence | l'escale désignée appartient à une autre agence : le lien est posé **à sens unique** sur l'escale annoncée (`linked_call`, `link_kind`), l'aperçu porte *lien à confirmer par l'autorisation d'accostage à couple de la capitainerie* ; l'**agence du navire intérieur, son capitaine et la capitainerie sont avertis aussitôt** (`_notify_partner_link`, clé `double_banking:<annoncée>:<désignée>`) ; la **décision favorable de la capitainerie sur la demande `DOUBLE_BANKING`** (point d'arrêt `DOUBLE_BANKING` : accord exprès du navire intérieur 9.02, analyse d'amarrage 9.04, matrice SIMOPS 9.06, plan de déhalage 9.08) rend le lien **réciproque** (`requests.decide_request` → `complete_reciprocal_link`, journal sur l'escale intérieure) ; la capitainerie peut aussi lier les deux escales elle-même (`link`) |
| Navire sans escale | l'autre navire reçoit **sa propre escale** dans le même acte (`_create_db_partner`) : même zone, mêmes heures, mêmes opérations et le module M9, position inverse, sous son agence si elle est nommée (l'agence annonçante y est **agence associée**), avec les réponses M9 de l'annonce ; l'agence nommée est avertie (`double_banking:<partenaire>:nominated`) |
| Agence que le port ne connaît pas encore | l'agence de l'autre navire — d'un accostage à couple comme d'un transbordement — n'est **ni forcément celle qui annonce, ni forcément déjà enregistrée** : *Son agence n'est pas dans la liste* la nomme (nom, e-mail ; API `agency_name`, `agency_email`, `agency_phone`) ; `calls.partner_agency` l'**enregistre dans le port** avec le seul rôle AGE et la nature *agence maritime / consignataire* (`register_organization`, journal `organization.created`), ou la **retrouve par son nom** — jamais de doublon ; l'escale de l'autre navire est créée sous elle. **Elle seule déclare cette escale** (agent principal) : tant que personne ne peut se connecter pour elle (`calls.agency_has_account`), les **administrateurs fonctionnels du port sont avertis** (`agency_without_account:<organisation>:<escale>`, lien vers sa fiche) et l'agent annonçant le lit sur l'escale créée ; il y garde son accès d'agence associée |
| Annonce refusée | l'annonce s'exécute en **une transaction** (`views._announce` sous `transaction.atomic`, API `POST /calls/` de même) : un refus — règle du registre, question obligatoire sans réponse, IMO déjà pris, e-mail invalide — **n'enregistre rien en chemin** (ni navire nouveau, ni organisation nouvelle, ni escale du partenaire, ni notification) et **le formulaire revient tel qu'il a été saisi**, le motif en tête |
| Garde-fous | l'autre navire est un autre navire ; une seule escale partenaire à la fois (STS ou accostage) ; la position est OUTER ou INNER ; l'agence du navire partenaire est une agence du port ; une escale non visible sur la conférence (brouillon, close) ne peut être désignée par une autre agence (*Escale partenaire introuvable parmi vos escales : la capitainerie lie les escales de deux agences*) |
| Affichage | l'en-tête de l'escale dit *À couple de X (accostage à couple)* ou *Reçoit X à couple* ; l'aperçu porte le bloc *Accostage à couple* (position, autre navire, agence, lien confirmé ou à confirmer) ; les deux dossiers se montrent l'un l'autre une fois le lien réciproque |

### 5.7.3 Transbordement : le partenaire d'une autre agence, le navire-mère (`calls.create_call(linked_call=…)`, `link_partner`, `link_confirmed`, `incoming_links`)

| Règle | Détail |
| --- | --- |
| Trois façons de nommer le partenaire | à l'annonce d'un transbordement (modèle M3 ou zone STS), le bloc *les deux navires* propose : **une escale de l'agence** (`Mes escales`), **une escale d'une autre agence** que la conférence de placement montre en rade ou en zone STS (`views._sts_candidates` : escales actives non brouillon, zone `STS_AREA` / `ANCHORAGE` ou rôle STS renseigné), ou **un navire sans escale** (enregistré ou nouveau) dont l'escale est créée sous son agence (1.5, `_create_sts_partner`) — une agence du port, ou une agence que le port ne connaît pas encore, nommée sur place (§5.7.2, *Agence que le port ne connaît pas encore*). Une escale choisie, les champs *navire* et *agence* du bloc se désactivent : elle a déjà les siens |
| Escale d'une autre agence : nommée, jamais ouverte | l'escale annoncée porte le lien (`linked_call`, `link_kind` STS) ; l'escale désignée n'est pas modifiée ; son **agence, son capitaine et la capitainerie sont avertis aussitôt** (`_notify_partner_link`, clé `sts_link:<annoncée>:<désignée>`) ; l'agence annonçante ne reçoit **aucun accès** au dossier désigné (en-tête sans lien, `404` à l'adresse du dossier) |
| Côtés du transfert | un navire livre, l'autre reçoit : si le rôle de l'escale annoncée est laissé vide, elle prend **l'inverse de celui de l'escale désignée** (`_inverse_sts_role`) ; deux escales du même côté ne se lient pas (*Un navire livre la cargaison et l'autre la reçoit*, `_check_sts_roles`) |
| Lien confirmé (`link_confirmed`) | le lien vaut pour les deux dossiers quand les deux escales sont de la **même agence**, quand l'escale désignée **pointe en retour**, ou quand la capitainerie a **autorisé la configuration** de l'escale annoncée (demande `STS_ZONE` approuvée pour un transbordement, `DOUBLE_BANKING` pour un accostage à couple) ; l'autorisation rend en outre le lien réciproque si l'escale désignée n'a pas encore de partenaire (`complete_reciprocal_link`, qui lui donne le rôle inverse si elle n'en a pas) |
| Rien n'est lu par un lien non confirmé | tant que le lien n'est pas confirmé, le journal de pompage du partenaire **n'est pas rapproché** sur le dossier annoncé (`measurements.counterpart_entries` rend une série vide) et l'aperçu porte *lien à confirmer par l'autorisation de zone et de fenêtre STS de la capitainerie* |
| Navire-mère et navires-filles | une escale peut être désignée par **plusieurs** escales (un navire-mère en zone STS, des navires-filles d'agences différentes ; un navire à quai et plusieurs navires annoncés à couple) : `incoming_links` les liste sur son aperçu (*Autres navires désignant cette escale* : navire, référence, agence, rôle ou position, état, ETA) — jamais un brouillon d'une autre agence, ni une escale annulée, rejetée ou obsolète ; le navire-mère garde un seul `linked_call` (son premier partenaire) ; chaque navire-fille rapproche **son** journal de celui du navire-mère sur son propre dossier |
| Déclaration | l'obligation de nommer le partenaire avant de déclarer (modèles `requires_linked_call`) est satisfaite aussi quand une autre escale déclarée désigne déjà celle-ci |
| Lien après l'annonce | l'action *Relier une escale partenaire* de l'aperçu suit la même règle : escale de l'agence → lien réciproque ; escale d'une autre agence vue sur la conférence → lien à sens unique et notification ; sinon *introuvable* |
| Limite connue | sur le dossier du navire-mère, le rapprochement des journaux de pompage se fait avec son premier partenaire seulement ; celui des autres navires-filles se lit sur leurs dossiers (la capitainerie et l'inspecteur invité sur chacun les voient tous) |

## 5.8 Fiche navire, tirants d'eau, déclaration de sûreté, sécurité du port (version 1.7, FLX-CDC-002 §6.14, EXG-R-12 à EXG-R-15)

### Fiche navire et tirants d'eau (EXG-R-12)

| Règle | Énoncé |
| --- | --- |
| Chiffres impossibles | refusés à la saisie (annonce, page du navire, API) : bau ≥ LHT ; longueur entre perpendiculaires > LHT ; jauge nette > jauge brute ; déplacement lège ≥ déplacement ; tirant d'eau d'été ≥ creux ; année de construction hors 1900 – année + 3. Les chiffres inhabituels (rapport LHT / bau hors 3 – 9,5, tirant d'eau d'été > LHT / 6, TPC au-delà d'un rectangle LHT × bau, DWT incohérent avec déplacement − lège) sont rendus comme remarques à confirmer |
| Qui modifie | la capitainerie et l'autorité portuaire pour tout navire ; une agence pour les navires de ses escales, ou ceux qu'elle a enregistrés et qu'aucune escale n'utilise encore ; chaque changement est inscrit au journal (`vessel.updated`) avec les champs modifiés |
| Tirants d'eau | trois phases (`ARRIVAL`, `OPERATION`, `DEPARTURE`) ; chaque déclaration est une ligne **en ajout seul** (déclencheur de base de données) ; la dernière de chaque phase fait foi ; la source dépend du rôle (agence et capitaine : déclaré ; inspecteur : draft survey ; marine : pilote ; capitainerie : pilote ou mesuré ; autorité portuaire et terminal : mesuré) ; bornes 0,5 – 30 m, densité 0,990 – 1,060 |
| Calculs | tirant d'eau moyen = (AV + AR) / 2, ou (AV + AR + 6 × milieu) / 8 avec la lecture au milieu ; assiette = AR − AV ; tolérance d'eau peu salée = Δ / (4 × TPC) × (1,025 − densité) / 0,025 ; pied de pilote = profondeur du poste − tirant d'eau le plus fort (au zéro des cartes, sans marée) |
| Constats | `ok`, `info`, `warn`, `stop` : ligne de charge d'été (+ tolérance), limite de tirant d'eau du poste, pied de pilote contre `min_ukc_m`, assiette au-delà de 1 % de la LHT (indicatif), cohérence entre le changement de tirant d'eau (déplacements, ou TPC) et la quantité déclarée (écart > 25 %, omis pour un prestataire). **Un constat n'est jamais un refus** : un `stop` avertit la capitainerie et l'agence, l'autorisation reste la décision de la capitainerie |

### Déclaration de sûreté et niveau de sûreté (EXG-R-13)

| Règle | Énoncé |
| --- | --- |
| Lieu | `SecureItem` de nature `DOS`, base `secure`, contenu chiffré ; aucune trace dans l'escale, son journal, les alertes ou les exports |
| Contenu | motifs (partie A §5.2 : huit), activités (douze), niveaux du navire et de l'installation, période de validité ou déclaration continue, onze tâches de l'appendice 1 assurées par l'installation, le navire ou les deux, annexe, contacts, signataires |
| Préremplissage (`dos.prefill`, `dos.hints`) | navire, pavillon, OMI, poste, lieu, niveaux (celui du port), période (de l'accostage, réel ou prévu — à défaut de l'arrivée prévue — jusqu'au départ prévu), compagnie et CSO de la fiche navire ; activités d'après les opérations de l'escale (M1, M2 liquide ; M3 liquide et navire à navire ; M4 soutage ; M6 déchets ; M7 travaux ; M8 personnes et provisions ; M9 à couple ; vrac, marchandises diverses, conteneurs, rouliers) et son jumelage (partenaire de transfert, navire à couple) ; parmi les motifs, seul le **niveau élevé du port**, qui est un fait. Le registre ne sait pas si l'autre navire d'une opération navire à navire ou à couple a un plan approuvé : le motif A/5.2.5 n'est pas coché, la question est posée par une alerte (*à envisager*), comme l'ISSC absent ou expiré |
| Contrôles | la fin suit le début ; niveaux 1 à 3 ; déclaration continue : un seul niveau, durée ≤ `Port.dos_continuous_max_days` (valeur du port, pas une règle du Code) ; plus de deux semaines → continue ; « navire à un niveau supérieur » exige un niveau navire > installation ; niveau de l'installation égal à celui du port ; **toutes les tâches renseignées avant une signature** ; officiers nommés et joignables |
| Étapes | demandée (agence, capitaine, autorité) → accusée par l'autorité de sûreté → signée pour le navire (agence ; capitaine par son lien) → signée pour l'installation (SUR, second facteur) → en vigueur sur sa période → clôturée ; refusée avec motif |
| Modification | possible tant que non clôturée ; **après signature, elle rend les deux signatures caduques** et ramène la déclaration en instruction ; seuls les champs modifiés sont conservés dans les révisions |
| Accès | côté navire : agence et capitaine (lien) ; côté installation : SUR (signe), CAP (lit) ; accès nominatif au journal N4, sans courriel d'autorité pour les accès `DOS_*` du côté navire |
| Conservation | `Port.retention_years` après la fin (partie A §5.6, SOLAS XI-2/9.2.3) |
| Niveau du port | `Port.security_level` ; changé par SUR, CAP ou APO avec second facteur, motif obligatoire, échéance facultative ; historique en ajout seul ; les escales en cours (statuts actifs) en sont notifiées |

### Incidents (EXG-R-14)

| Règle | Énoncé |
| --- | --- |
| Catégories et rubriques | 30 catégories — 19 d'exploitation, 11 de sûreté — ; les rubriques demandées sont celles des sections applicables à la catégorie (conditions, navire, manœuvre, incendie, pollution, cargaison, personnes, santé, équipement, dommages, intervention, avis, preuves, enquête ; sûreté et piraterie pour les catégories de sûreté) ; une valeur hors choix ou un nombre invalide est refusé ; une rubrique vide est ignorée |
| Gravité | classification de l'OMI (très grave, grave, peu grave, incident maritime) plus le presque-accident (ISM §9) ; reclassement par la capitainerie avec motif, tracé |
| Délai d'avis | propre à la catégorie (0 à 24 h) depuis l'événement ; une déclaration plus tardive est marquée, jamais refusée |
| Sûreté | une catégorie `SEC_*` est déposée dans N4 (`deposit_incident`), par tout compte du port, avec ou sans escale ; **aucune ligne, aucun journal, aucune notification dans le registre** ; récépissé rendu |
| Visibilité | capitainerie, autorité portuaire, direction, sûreté : tous ; sinon l'organisation déclarante, les organisations avec lesquelles il est partagé, les parties de l'escale liée ; autrement 404 |
| Conduite | `REPORTED` → `ACKNOWLEDGED` (capitainerie) → `INVESTIGATING` → `ACTIONS` → `CLOSED` ; la première déclaration n'est jamais modifiée : un complément (déclarant ou capitainerie) est une ligne d'historique qui liste les rubriques changées ; l'historique est en ajout seul |
| Actions | décidées par la capitainerie (ou l'organisateur d'une activité), avec responsable et échéance non passée ; closes par leur responsable ou la capitainerie (annulation : capitainerie) ; une action ouverte empêche la clôture de l'incident |
| Clôture | capitainerie ; **cause racine obligatoire pour un incident grave ou très grave ; enseignements toujours obligatoires** |
| Statistiques | total, ouverts, par catégorie et gravité, presque-accidents par événement avec conséquences, délai moyen de prise en charge, déclarations tardives, actions en retard |

### Activités : exercices, formations, audits, inspections, réunions (EXG-R-15)

| Règle | Énoncé |
| --- | --- |
| Catalogue | 25 types par port, installés au premier usage et jamais écrasés ; chaque type : famille, domaine, texte de référence, intervalle et écart maximal (ajustables), durée, confidentialité, rôles organisateurs, rôles invités, ordre du jour, critères d'évaluation. Valeurs de départ : exercice de sûreté tous les 90 j (ISPS B/18.5), exercice en vraie grandeur 365 j avec 548 j au plus entre deux (B/18.6) — **valeurs de départ, que le port ajuste à son autorité désignée** |
| Cycle | pour chaque type à intervalle : dernière tenue, prochaine prévue, jours écoulés, état `OK` (< 85 % de l'intervalle), `DUE_SOON`, `OVERDUE` (> intervalle), `GAP_BREACH` (> écart maximal), `NEVER` |
| Programme | la capitainerie ou l'autorité portuaire ébauche l'année : pour chaque type qu'elle peut organiser, les occurrences manquantes (jours ouvrés, sans doublon) |
| États | `DRAFT` (visible de l'organisateur seul) → `CONVENED` (invités avertis) → `HELD` → `CLOSED` ; `POSTPONED` et `CANCELLED` avec motif, invités avertis |
| Tenue et clôture | présents obligatoires ; la tenue ne précède pas le début ; **clôture : compte rendu obligatoire ; évaluation obligatoire pour un exercice** (notes 0 à 3 par critère ; résultat : ≥ 2,5 satisfaisant, ≥ 1,5 à améliorer, sinon insuffisant) ; les décisions deviennent des actions |
| Confidentialité | scénario et évaluation d'un type confidentiel (exercices de sûreté, audit du plan, comité de sûreté) : organisateur, SUR, CAP, APO ; l'invitation ne contient jamais le scénario |
| Rattachements | une activité peut se rattacher à une escale (réunion de pré-opération / SIMOPS) et à un incident (cellule de crise, retour d'expérience) |


## 5.9 Documents remplis en ligne, et la main de chaque rôle sur ses tâches (version 1.8, FLX-CDC-002 §6.15, EXG-R-16)

### Formulaires remplis en ligne (`services/forms/fill.py`, `FormEntry`, `forms.issue`)

| Règle | Contenu |
|---|---|
| Qui remplit | les rôles du formulaire (`Form.roles`) offerts sur l'escale (`forms.available`) ; agir exige le droit d'agir sur les documents (`can_act_in(…, "documents")`) ; sinon lecture seule |
| Ce qui se saisit | tout champ (prérempli ou non) ; dans un tableau, les cellules vides des lignes tenues du registre et les lignes vierges — **jamais une valeur que le registre a donnée à une ligne** ; dans une liste de contrôle, les cases et remarques que le registre n'a pas renseignées ; une case prend ☐, `YES`, `NO` ou `NA` (autre état refusé) ; 2 000 caractères au plus par zone |
| Clés | tirées de ce qu'est la zone (section, libellé, valeurs de la ligne, colonne), jamais de sa position : un changement du registre entre brouillon et dépôt n'envoie jamais une valeur sur une autre ligne ; une valeur dont la place a disparu est écartée |
| Brouillon | un par organisation (partagé par ses membres) ou par lien d'accès (capitaine, partie sans compte) ; abandon possible ; la consultation de la page ne crée rien |
| Ce que le brouillon garde (1.10) | **ce que la personne a changé, jamais une copie de ce que la page lui a donné** (`fill._untouched`, `fill.read_post`). Une rubrique que le registre remplit est postée avec ce que le registre disait quand la page a été servie (`r_<clé>`) : rendue telle quelle — ou égale à ce que le registre dit à l'enregistrement — elle n'est pas gardée, et une correction antérieure de cette rubrique est retirée ; de même une cellule non modifiée d'un tableau ouvert aux corrections et un paragraphe laissé dans sa rédaction standard (aux espaces près). La page suivante et le document déposé montrent donc le registre et la rédaction du jour, sauf là où l'émetteur a écrit autre chose. Défaut des versions 1.8 et 1.9 : tout ce que la page renvoyait était gardé, et une copie du registre devenue ancienne était affichée « corrigé » et imprimée « corrigé par l'émetteur — registre : … » |
| Entrées d'avant la 1.10 | brouillons et éditions marqués par la migration `registry.0027` (`fill.EARLIER`) : rien n'y distingue une correction d'une copie ; les rubriques que le registre renseigne y **repartent du registre** (`_apply_fields`), la page annonce combien de rubriques portaient autre chose (`fill.left_to_registry`), et le premier enregistrement retire la marque et ces copies. Ce qui a été saisi là où le registre ne dit rien est conservé ; les documents déjà déposés ne sont pas touchés |
| Dépôt | document généré (empreinte SHA-256) sous le rôle de la personne ; version suivante du document de **la même partie** (`rights.is_document_issuer`) s'il existe, l'ancienne passe à *Remplacé* et reste lisible ; une autre partie dépose son propre document ; un formulaire sans aucune valeur (ni registre ni saisie) est refusé ; journal `form.submitted` |
| Signatures demandées (`signers_for`) | les signataires que le port exige pour ce type de document (`DocumentType.signer_roles`), puis les rôles du bloc de signature du formulaire **présents sur l'escale** (parties en vigueur, et toujours le navire) ; un rôle absent n'est pas attendu ; *Soumettre et signer* signe aussitôt sous un rôle signataire de la personne |
| Tâche | la tâche « fournir un document » de ce type est faite **au dépôt** si le port n'exige pas de signatures pour ce type ; sinon à la **dernière signature** ; à la dernière signature, seule la tâche de l'émetteur (rôle ou co-rôle) peut être achevée — jamais celle d'une autre partie attendant un document du même type |
| Document déposé | un champ corrigé montre la valeur corrigée et, à côté, « corrigé — registre : … » |
| Listes de contrôle navire/terre | remplies sur leur page, chaque bord pour lui-même (EXG-Q-10) ; le formulaire y renvoie |

### La main de chaque rôle sur ses tâches (`views._tab_tasks`, `views._execution`, `tasks.countersign_task`)

| Règle | Contenu |
|---|---|
| Une seule action proposée : celle que le serveur accepte | *Marquer faite* au rôle de la tâche, et à ses co-rôles pour une confirmation (C) seulement ; dépôt d'un fichier au rôle qui émet le type (jamais pour un type généré) ; dépôt ou décision d'une demande aux rôles du type ; enregistrement d'un jalon à son émetteur ; *Signer* une tâche conjointe sans jalon, jamais par COM |
| Qui exécute | un rôle de la tâche qui ne l'exécute pas lit qui l'exécute (*Fourni par*, *Exécutée par*, *Enregistré par*) et ce qui lui revient : signer le document une fois déposé (s'il en est signataire), contresigner le jalon (s'il en est contresignataire), ou, s'il est co-rôle de la tâche, la contresigner une fois faite ; une partie qui voit une tâche ouverte à toutes (`ANY`) sans en être co-rôle lit seulement qui la fournit — aucune promesse d'un contreseing que le serveur refuserait |
| Contreseing d'une tâche faite | un co-rôle autre que celui qui l'a faite, une fois ; *Contresigner* ou *Contester* (commentaire, différend ouvert avec le rôle qui l'a faite) ; tâche non conjointe, escale non close |
| Reconnaissance de la NOR (M0:24) | tâche conjointe liée au jalon `NOR_TENDERED` : faite quand le terminal et l'armateur ont **contresigné le jalon** |
| Ordres de service | l'exécutant (services nautiques pour M0:18) exécute les ordres qui lui sont adressés ; leur exécution achève la tâche |
| Catalogue | pour chaque tâche de chaque gabarit, le rôle assigné dispose de l'acte qui l'achève (vérifié par `tests/test_task_actions.py`) ; le propriétaire/affréteur émet le dossier STS (mandat du POAC, M3:3.04), la capitainerie le dossier d'accostage à couple (plan de déhalage d'urgence, M9:9.08) |

### Documents : annulation par l'émetteur (`documents.cancel_document`)

Un document *Émis*, *Signé* ou brouillon est annulé par son émetteur seulement, avec un motif obligatoire, tracé au journal et affiché ; il reste lisible ; escale non close.


## 5.10 Connexion, rapports, finances, planification, conformité, terminal (version 1.9, FLX-CDC-002 §6.16, EXG-R-17 à EXG-R-24)

Les règles ci-dessous sont celles que le code applique ; les écrans sont au chapitre 8 § 8.11, les formulaires de saisie au chapitre 13 § 13.10, les catalogues et les délais au chapitre 4 § 4.11, les groupes de rôles au chapitre 3 § 3.4.

### Connexion et second facteur (`core/mfa.py`, EXG-R-17)

| Règle | Détail |
| --- | --- |
| Deux méthodes | `mfa.methods(user)` : l'application d'authentification si le compte l'a activée, le code par courriel si `mfa.email_allowed(user)` — l'installation l'autorise (`FLUXAA_MFA_EMAIL`), le port l'accepte (`Port.second_factor` ≠ `TOTP_ONLY`), le compte a une adresse et n'est pas un compte d'intégration ; l'application est proposée d'abord |
| Code par courriel | six chiffres tirés au hasard (`secrets`), valable 10 minutes, utilisable une fois ; seule son empreinte HMAC-SHA-256 à clé est gardée (`EmailCode`) ; un nouveau code annule le précédent ; ouvrir la page ne renvoie rien tant qu'un code valable attend ; un envoi par minute au plus, six par heure ; le courriel est écrit dans la langue de la personne et rappelle de ne jamais donner le code |
| Codes faux | comptés par compte, application et courriel confondus : cinq en quinze minutes suspendent toute vérification jusqu'à la fin de la fenêtre, le bon code compris |
| Appareil mémorisé | `TrustedDevice` : un jeton aléatoire dans le cookie `fluxaa_device` (httpOnly, sécurisé), son empreinte en base, une échéance (`FLUXAA_MFA_REMEMBER_DAYS`, 0 = fonction retirée), un libellé navigateur / système ; il vaut second facteur **pour la connexion** (`mfa.session_verified`), jamais pour une décision (`mfa.session_is_strong`) ; il est oublié par la personne, et par toute réinitialisation du second facteur |
| Traces | `mfa.verified` (méthode, appareil mémorisé ou non), `mfa.device_forgotten`, au journal d'audit |
| Force des deux méthodes | le code par courriel ne vaut que ce que vaut la boîte aux lettres : le port qui veut l'application pour tous ceux qui décident choisit `TOTP_ONLY` ; l'API garde l'en-tête `X-MFA-Code` de l'application |

### Centre de rapports (`apps/reporting`, EXG-R-18)

| Règle | Détail |
| --- | --- |
| Qui lit | `reporting.core.can_read` : l'administrateur du port toujours ; les autres selon `ReportAccess` (un code par rapport) ; un rapport fermé répond 404 |
| Ce qu'il lit | `calls_in_scope(actor)` : toutes les escales déclarées pour l'administrateur du port ; pour tout autre lecteur celles où son organisation tient un rôle (`rights.call_queryset_for_user`) ; jamais un brouillon ; chaque donnée garde ses droits (mesures, demandes, contestations) ; les tableaux de conduite du port sont réservés à `MANAGEMENT_ROLES` |
| Calcul | à l'ouverture, depuis le registre : `core.build(code, actor, params)` rend des données simples (titre, sous-titre, choix, périmètre, sections `kpis` / `table` / `text`, heure de calcul, auteur) et leur empreinte SHA-256 ; l'écran, l'impression, le PDF et le classeur rendent ces mêmes données |
| Conserver | `services.archive` : numéro `RPT-<port>-<année>-<n° à cinq chiffres>`, contenu et empreinte écrits une fois (`ReportRun`, sans modification ni suppression) ; relu par son auteur et par ses collègues de la même organisation qui tiennent tous ses rôles (`can_read_run`) ; l'empreinte est recalculée à chaque ouverture |
| Envoi programmé | `ReportSubscription` : chaque jour, chaque lundi ou chaque 1er du mois, à partir d'une heure du port ; l'étape `reports` du planificateur calcule le rapport **pour son lecteur**, le conserve et lui notifie un **lien** — jamais un chiffre dans le courriel ; un abonnement dont le lecteur a perdu le droit de lire ne part plus |
| Papiers hors catalogue | le pro forma, le compte d'escale et le décompte de staries prennent la même forme (`core.paper`) : même page, mêmes fichiers, même empreinte |

### Finances de l'escale (`apps/finance`, EXG-R-20, EXG-M-05, EXG-M-11)

| Règle | Détail |
| --- | --- |
| Barème | `TariffItem` par port (section, assiette, taux, minimum de perception, natures de cargaison et zones auxquelles la ligne s'applique) ; public à tout compte du port ; tenu par l'administrateur |
| Pro forma | `services.proforma(call)` : chaque ligne applicable × la quantité lue sur l'escale (jauge brute, longueur, jours au port, heures à quai, tonnes, nombre de mouvements) ; heures réelles quand elles existent, estimées sinon — le papier le dit ; minimum appliqué quand le calcul est en dessous ; ce qui manque est nommé au lieu d'être compté pour zéro ; lu par AGE, COM, CAP, APO, DIR ; **ce n'est pas une facture** |
| Compte d'escale | un par escale, tenu par l'agent principal (`PortAccount`) ; lu par lui et par son mandant (COM partie à l'escale) seulement, le port compris (404) ; états `DRAFT` → `PDA_SENT` → `FDA_SENT` (ou directement depuis `DRAFT` quand aucun prévisionnel n'a été envoyé), puis `APPROVED`, ou `QUERIED` — l'agence corrige et renvoie le définitif ; le mandant ne voit rien avant l'envoi du prévisionnel, et aucun montant définitif avant l'envoi du compte définitif |
| Lignes | une ligne a un montant ou une pièce ; après l'envoi du prévisionnel, une ligne prévue ne change plus de montant prévu et ne se retire plus (définitif à 0 et raison en note), une ligne nouvelle ne porte qu'un définitif ; le compte définitif ne part que si chaque ligne a son définitif ; un compte approuvé ne change plus ; une pièce (25 Mo par défaut) garde son nom, son type et son empreinte et n'est servie qu'aux deux lecteurs |
| Provision | l'avance de fonds, dite *provision* à l'écran : demandée à l'envoi du prévisionnel, constatée reçue par l'agence (montant, date) ; le solde (définitif − provision) est calculé |
| Chaque acte | écrit dans l'historique du compte (`AccountEvent`, avec les totaux du moment) ; l'envoi du prévisionnel et celui du définitif sont notifiés au mandant, l'approbation et la contestation à l'agence |
| Staries | `laytime.compute` : staries allouées (heures, ou quantité ÷ cadence × 24) contre temps utilisé du début (NOR + préavis ou début du transfert s'il est antérieur ; amarré ; début du transfert) à la fin du transfert (plus un délai convenu), moins les arrêts que les clauses excluent selon leur imputation ; surestaries ou dépêche au taux journalier ; chaque étape du calcul est listée ; rien n'est écrit sur l'escale |
| Scénarios | gardés par organisation (`LaytimeScenario`) ; lus par elle seule |
| Décompte proposé | une fois le transfert terminé et l'escale non clôturée : PDF déposé sous les documents de l'escale (`LAYTIME_STATEMENT`, N3), lu par les deux parties, signature demandée à l'autre ; une nouvelle proposition remplace celle qui n'est pas encore signée ; la plateforme ne tranche jamais entre deux décomptes |
| Faits de facturation | par escale partie : navire, temps, cargaison, mouvements faits et moyens, services exécutés, droits au barème — même contenu au centre de rapports et par `GET /api/v1/billing-facts/` |
| Ce que la plateforme ne fait pas | aucune facture émise, aucun paiement détenu, aucun arbitrage |

### Planification du port (`apps/planning`, EXG-R-21, EXG-M-01, M-02, M-03, M-08, M-12, M-14)

| Règle | Détail |
| --- | --- |
| Lecture | plan, mouvements, météo : `ReportAccess` `PORT_PLAN` ; main courante : `WATCH_LOG` |
| Séjour d'une escale | `services.window(call)` : de l'accostage (réel, sinon estimé, sinon ETA) au départ (réel, sinon estimé, sinon 36 h après le début) |
| Alerte à l'attribution | à l'autorisation d'accostage (`requests` → `alert_on_assignment`) : limites du poste dépassées (longueur, largeur, tirant d'eau, port en lourd, déplacement, tirant d'air), autre navire au poste dans la même fenêtre, poste indisponible ; alerte `BERTH` à CAP, AGE, TER ; **l'attribution tient** : la capitainerie décide |
| Indisponibilité | posée et levée par CAP ou APO (poste, début, fin après le début, nature, motif) ; écrite au journal du port ; les escales dont le séjour la recoupe sont prévenues (AGE, TER, CAP) |
| Heure d'arrivée | calculée d'après l'AIS (`ais_eta` : distance à la station de pilotage du port ÷ vitesse ; position de moins de 2 h, vitesse d'au moins 3 nœuds), affichée **à côté** de l'ETA de l'agence, jamais à sa place ; **demandée** par la capitainerie (heure future, motif), accusée par l'agence ou le capitaine, levée par la capitainerie ; alerte `ARRIVAL` |
| Mouillage | position donnée par la capitainerie (degrés décimaux, rayon 50–5 000 m) ; l'étape `anchorages` compare la dernière position AIS (moins de 45 min) : hors du cercle → alerte `ANCHOR` à CAP, AGE, NAV, SVC, au plus une fois par heure |
| Mouvements | planifiés, proposés (depuis les heures estimées), affectés, confirmés, faits ou annulés par SVC, CAP, APO ; un moyen hors service ou déjà pris à moins de 90 min est **signalé**, l'affectation est enregistrée ; la confirmation prévient AGE, TER, CAP |
| Mouvement d'urgence | ordonné par CAP seule, second facteur, pour une escale en cours ; accostage, déhalage ou appareillage du quai (un départ du port garde son congé) ; motif d'au moins 10 caractères ; heure de l'ordre ni future ni vieille de plus de 24 h ; un seul ordre en vigueur par escale ; il tient lieu de l'autorisation de mouvement (`MOVEMENT`) aux transitions `PILOT_BOARDING` et `BERTHING` pendant 12 h, et de rien d'autre ; annoncé à toutes les parties (alerte bloquante `EMERGENCY`), écrit au journal de l'escale et, comme consigne, à la main courante |
| Régularisation | compte rendu écrit une fois par CAP ou APO (30 caractères au moins) ; il clôt l'ordre ; sans lui après 24 h, rappel à CAP et DIR ; la clôture de l'escale est refusée tant qu'il manque |
| Main courante | écrite par CAP ou APO, jamais corrigée ni supprimée ; une relève de quart garde la situation du port à l'instant |
| Météo | relevés saisis (CAP, APO, TER, SVC) ou reçus d'une station (`POST /api/v1/weather/`) ; un relevé de moins de 2 h au-delà d'une limite du poste alerte l'escale à quai (`WEATHER` : TER, NAV, CAP, AGE), au plus une fois toutes les trois heures par escale ; la plateforme n'arrête rien : elle dit ce qui a été lu |

### Conformité des navires (`apps/compliance`, EXG-R-22, EXG-M-04, M-06, M-13)

| Règle | Détail |
| --- | --- |
| Certificats | registre par navire ; entrés par AGE, CAP, APO, ou issus d'un document lu par l'assistant **et validé par une personne** ; un renouvellement garde l'ancien, marqué remplacé ; états : expiré, expire avant le départ, expire sous 30 jours, en vigueur, sans échéance ; l'étape `certificates` signale une fois par escale un certificat expiré ou expirant avant le départ (alerte `CERT` à AGE, CAP, TER ; notification à AGE et CAP) |
| Listes | de sanctions ou de navires non reçus ; celles du port tenues par CAP, APO, SUR ; un terminal tient la sienne (non reçus seulement) ; une inscription se retire sans s'effacer |
| Contrôle | à la déclaration de l'escale, à chaque changement d'une liste, à la demande : n° OMI, puis nom (quand l'inscription n'a pas d'OMI), puis propriétaire et gérant ; résultat gardé (`Screening`) ; une correspondance alerte (`SCREEN`) ceux qui l'examinent et, pour une liste du port, l'agence ; **rien n'est refusé** : un nom seul est une homonymie tant qu'une personne n'a pas conclu |
| Examen | par CAP, APO ou SUR : écarté ou confirmé, avec la note de ce qui a été vérifié ; tracé au journal ; une confirmation prévient AGE, TER, CAP, APO |
| Inspection | enregistrée par une autorité (CAP, APO, ADM, SUR) ou, pour sa propre inspection de sécurité, par le terminal ; résultat : en cours, aucune déficience, déficiences à lever, retenue |
| Retenue | ordonnée par une autorité seulement, motifs obligatoires ; alerte bloquante `DETENTION` ; refuse le congé de départ, le pilote au départ et le départ ; levée par une autorité avec sa note |
| Fiche du navire | elle rassemble les escales du navire dans le port, ses inspections et retenues et son registre de certificats, d'une escale à l'autre ; les incidents, contestations, protêts, refus de point d'arrêt et acceptations de vetting se lisent encore escale par escale (EXG-M-13, à compléter) |

### Terminal (`apps/terminal`, EXG-R-23, EXG-M-09, M-10)

| Règle | Détail |
| --- | --- |
| Contrôles propres | par organisation de terminal ; copiés dans la liste navire/terre à son ouverture (partie T) : une liste ouverte ou signée ne change plus quand le terminal modifie ses contrôles ; un contrôle « valeur » se convient une fois avant le transfert, un contrôle « répété » se répond par oui ou non : les deux à la fois sont refusés |
| Parcelles | déclarées par l'agent principal, complétées par le terminal de l'escale ; lues par qui voit toute l'escale ; une parcelle retirée reste au registre ; les totaux se font dans l'unité de l'escale, l'écart avec la quantité déclarée n'est donné que si toutes les parcelles sont dans cette unité |
| Jaugeage automatique | `POST /api/v1/atg/` : compte d'intégration du terminal (portée `atg`, rôle TER) ; les relevés entrent comme relevés de la terre et attendent la validation de l'inspecteur, comme une saisie à la main |
| Reçu de bord | voir § 5.4.2 |

### Règles transverses de la 1.9

| Règle | Détail |
| --- | --- |
| Heures tapées | toute heure tapée sur un écran est à l'heure du port (pages de la sécurité du port comprises depuis la 1.9) ; seuls les papiers et la vérification publique sont en UTC, et le disent |
| Dates tapées | une date impossible (31 février) est ignorée dans un filtre, refusée avec un message dans un formulaire ou par l'API (`core/dates.py`) |
| Textes gardés en deux langues | le journal, les alertes et les notifications gardent un texte français et un texte anglais : chacun est écrit dans sa langue (`core/bilingual.py`), jamais dans celle de la personne qui agit |
| Libellés | un libellé construit une fois au chargement du code suit la langue de chaque lecteur (`gettext_lazy`) |
| Filtres | un filtre ne donne jamais accès à une ligne que la liste ne montrerait pas sans lui ; une valeur inconnue est ignorée |
| Sept demandes complémentaires | prolongation de séjour en rade ou changement de mouillage, opération au mouillage, travaux sous-marins, essais machine (décidées par CAP), accès des personnes et des véhicules (SUR, N3), avitaillement, assistance médicale ou évacuation sanitaire (ADM ; N3 pour la seconde) : chacune avec son formulaire, sa validité, son délai de traitement et son acte écrit `AUTH_<code>` (chapitre 4 § 4.5, chapitre 6) |

## 5.11 Formulaires de l'émetteur, calculs, listes ; validité dans la facturation (version 1.10, FLX-CDC-002 §6.17, EXG-R-25 à EXG-R-30)

### Contenu ajouté ou modifié par l'émetteur (`services/forms/fill.py`, `FormPolicy`, EXG-R-25, R-26, R-27)

| Règle | Détail |
| --- | --- |
| Ce que l'émetteur peut faire | réécrire, retirer (les deux textes vides) ou ajouter un paragraphe d'une section de texte ; ajouter des lignes à un tableau ; ajouter des contrôles ou des essais à une liste ; ajouter des rubriques (nom et valeur) à une section de champs ; corriger une valeur donnée par le registre — un champ directement, une cellule d'un tableau une fois le tableau ouvert aux corrections ; garder et utiliser des modèles |
| Habilitation (`policy_for`) | `FormPolicy` par port : formulaire (vide = tous), rôle émetteur (vide = tous), six permissions (`allow_texts`, `allow_rows`, `allow_items`, `allow_fields`, `allow_amend`, `allow_templates`). La règle la plus précise s'applique seule : formulaire et rôle, puis formulaire, puis rôle, puis générale. **Sans règle, tout est permis.** Une personne qui tient plusieurs rôles émetteurs du formulaire a ce que l'un d'eux permet. L'administration refuse une règle dont le rôle n'émet pas le formulaire |
| Ce qui n'est pas permis | n'a pas de clé (`keyed`) : ni affiché, ni lu à l'enregistrement — une valeur postée pour un emplacement non accordé est ignorée ; l'action correspondante (`add_places`, `open_corrections`, `keep_model`) est refusée (`PermissionRefused`) |
| Emplacements ajoutés | aucun n'est affiché avant d'être demandé ; chaque demande en ajoute 3 lignes, 1 paragraphe, 2 contrôles, 1 rubrique ; au plus 80 lignes, 20 paragraphes, 40 contrôles, 20 rubriques par section (au-delà : refus) ; le compte est gardé avec le brouillon (`#rows:<section>`…) et ne diminue jamais (une page ouverte plus tôt ne reprend pas des lignes) |
| Clés | celles de la 1.8 pour les emplacements du formulaire ; une ligne, un paragraphe, un contrôle, une rubrique ajoutés sont repérés par leur rang dans leur section ; un paragraphe standard par son texte français (un texte standard qui change repart du standard) |
| Le registre | n'est **jamais** modifié depuis un formulaire : une ligne ajoutée, une valeur corrigée n'existent que dans le document de leur émetteur |
| Ce que dit le document | ligne ajoutée à un tableau alimenté par le registre : marque « ＋ » et légende « absente du registre de l'escale » ; valeur corrigée : la valeur de l'émetteur et dessous « registre / registry : » la valeur du registre ; valeur standard du formulaire modifiée : « formulaire standard / standard form : » ; paragraphe propre à l'émetteur : trait en marge et légende ; contrôle ou rubrique ajoutés : marque « ＋ » ; pied : « Contenu adapté par l'émetteur : … » et le modèle utilisé |
| Tableau alimenté par le registre | celui qui déclare la source de ses lignes (ou `fed=True`), même quand le registre n'en donne encore aucune : arrêts du time sheet, relevés du journal de pompage. Les lignes données aux autres tableaux sont le contenu standard du formulaire (essais d'un certificat, catégories d'un reçu) : une ligne ajoutée n'y est pas marquée |
| Une seule langue | un paragraphe standard réécrit dans une seule langue n'est imprimé que dans celle-là ; la page le signale |
| Journal | `form.submitted` porte le décompte : `rows_added`, `paragraphs_own`, `paragraphs_removed`, `checks_added`, `headings_added`, `corrections`, `standard_changed` ; son résumé le dit en français et en anglais |
| Escale close | aucune de ces actions n'est acceptée sur une escale figée (`ensure_open`) ; un accès en lecture ne voit ni boutons ni champs actifs |

### Types de saisie, listes et calculs (`services/forms/calc.py`, EXG-R-28, R-29)

| Règle | Détail |
| --- | --- |
| Types | `text`, `datetime`, `date`, `time`, `number`, `duration`, `choice` ; une saisie est ramenée à une forme unique (`read`) : un instant en UTC (`2026-11-25T14:00Z`), une date ISO, `hh:mm`, un nombre à point, `h:mm` |
| Heures | une date et heure sans fuseau est **à l'heure du port** ; elle est imprimée en UTC (`25/11/2026 14:00 UTC`) comme les heures du registre, `25/11 14:00` dans les colonnes des journaux |
| Valeur illisible | refusée à l'enregistrement et au dépôt (`RuleViolation`, nommant l'emplacement et ce qui est attendu) ; gardée telle que saisie par les actions qui ne font que conserver la page (ajouter, corriger, prévisualiser, enregistrer au registre) |
| Listes | fermée : la valeur est l'un des codes offerts (autre valeur refusée) ; ouverte : des suggestions, la saisie reste libre. Imprimée dans les deux langues ; sur un formulaire sans choix, une liste fermée s'imprime en cases à cocher. Aucun libellé de rubrique ne demande plus de cocher une case : ce sont des listes ; une valeur du registre donnée par le code d'une liste est imprimée par son libellé ; un calcul lit le code choisi |
| Calculs | expressions d'une table fermée de fonctions (`calc.FUNCTIONS`), analysées, jamais évaluées comme du code ; faits par le serveur à chaque affichage, enregistrement, dépôt, et à chaque emplacement quitté (`do=calc`, qui ne garde rien) |
| Portée | dans une ligne : les colonnes de son tableau (une colonne calculée se déclare avant celle qui la lit ; une colonne « saisie possible » déclarée après est lue telle que saisie), celles de la ligne précédente dans l'ordre imprimé (`prev.`), celles de la ligne la plus proche au-dessus où une colonne est remplie (`above.colonne`, `above.colonne.autre`), et les **champs nommés du formulaire** qui portent une valeur du registre ou de la personne — jamais un champ calculé ; dans un champ : les champs nommés et les colonnes des tableaux nommés, dans l'ordre imprimé |
| Relevé précédent du même bord | dans un journal tenu par deux bords, une ligne peut ne porter le relevé que de l'un : la quantité d'un bord se compte depuis son propre relevé précédent (`sub(cum, above.cum)`), son débit sur le temps écoulé depuis ce relevé (`elapsed(above.cum.at, at)`), et l'écart horaire n'est pas calculé quand les deux bords ont pris leur relevé précédent sur des lignes différentes (`ifsame`) — la règle du registre (§5.5.1) |
| Journal de pompage | une ligne ajoutée se calcule comme le registre calcule un relevé : transféré = \|niveau − niveau précédent (ou de départ)\| ÷ 1000 × barème de la feuille terre, à défaut cumul − cumul précédent ; cumul = cumul précédent + transféré ; tonnes = cumul × densité × VCF ; débit = transféré ÷ heures écoulées. La feuille terre du registre donne le barème, la densité, le VCF et la quantité prévue (la dernière ouverte quand il y en a plusieurs) ; sans feuille terre au registre, son en-tête se saisit sur le document. Totaux : écart cumulé = cumul terre − cumul bord **du dernier relevé où les deux bords ont un cumul** (`lastwhere`), avec son heure — jamais le dernier relevé de chacun ; reste à transférer = quantité prévue − cumul ; fin estimée = dernier relevé terre + reste ÷ débit moyen des relevés ; les moyennes de la terre (pression, débit) sont celles des lignes du document, relevés du registre et lignes ajoutées ; celles du bord, sans colonne dans ce journal, viennent du registre |
| Facteur de correction du volume | `vcf(table, densité, température)` : tables 54A (pétroles bruts) et 54B (produits raffinés) d'ASTM D1250-80 / API MPMS 11.1 (1980). Densité à 15 °C prise à 0,5 kg/m³ près (0,8332 t/m³ ou 833,2 kg/m³), température à 0,05 °C près ; α = K0/ρ² + K1/ρ, arrondi à sept décimales — 54A : K0 613,9723 ; 54B : K0 346,4228 et K1 0,4388 jusqu'à 770,0 kg/m³, α = −0,00336312 + 2680,3206/ρ² de 770,5 à 787,5, K0 594,5418 de 788,0 à 838,5, K0 186,9696 et K1 0,4862 au-delà ; VCF = exp(−α·Δt·(1 + 0,8·α·Δt)), Δt = t − 15, arrondi à quatre décimales. Rien hors de 610,5–1075 kg/m³ (54A) ou 653–1075 kg/m³ (54B) et de −18 à 95, 125 ou 150 °C selon la densité ; rien tant que l'émetteur n'a pas choisi la table. Une valeur saisie l'emporte |
| Masse et poids | masse (dans le vide) = GSV × densité à 15 °C ; poids dans l'air = masse − 0,0011 × GSV (table 56, méthode courte) ; tonnes longues = poids dans l'air × 0,984206 ; barils US à 60 °F = GSV × facteur de la table 52 (6,293 proposé, saisissable) |
| Ordre | un tableau qui déclare `order_by` imprime ses lignes dans l'ordre de cette colonne de date et heure ; une ligne sans heure reste à la suite |
| Ce qui ne se calcule pas | reste vide : valeur manquante, fin antérieure au début, division par zéro, densité qui n'est ni en t/m³ ni en kg/m³ |
| Arrondi | un nombre calculé est arrondi à la décimale de son emplacement avant d'être lu par un autre calcul ; les heures du registre sont lues à la minute, telles qu'imprimées |
| Ligne du registre | garde la valeur que le registre a calculée, sauf si l'une de ses cellules a été corrigée — la valeur recalculée porte alors la mention du registre ; un rang (`always`) est recalculé sur toutes les lignes sans mention |
| Saisie possible (`free`) | ce que l'émetteur tape l'emporte sur le calcul, qui lui est montré à côté |
| Pied de colonne | somme, moyenne, dernière ou première valeur, minimum, maximum, nombre — sur les lignes du registre et les lignes ajoutées ; ce qui n'est pas une somme le dit (« moy. / avg », « dernier / last ») |
| Calcul et registre | un champ calculé qui diffère de la valeur que le registre donnait l'imprime dessous (« calculé — registre : … ») |

### Enregistrer au registre depuis un formulaire (`views._record_from_form`, EXG-R-26)

| Règle | Détail |
| --- | --- |
| Formulaires | `TIME_SHEET` (un jalon que le rôle émet), `PUMPING_LOG` (un relevé de son côté), `ULLAGE` (une citerne de son côté sur une mesure du registre) — `Form.registry_entry` |
| Droits | ceux du registre, inchangés : agir dans l'onglet concerné (`rights.require_act`), émetteur unique du jalon, points d'arrêt, côté navire ou terre du relevé, validation de la jauge par l'inspecteur avant qu'elle soit lue des autres |
| Brouillon | gardé avant l'enregistrement (`fill.keep`) ; un refus du registre s'affiche sur la page, la saisie reste |

### Modèles, versions prêtes, signature (`FormTemplate`, `Form.presets`, `DocumentSignature.reservation`, EXG-R-27)

| Règle | Détail |
| --- | --- |
| Modèle | gardé par une organisation sous un nom (unique par port, organisation et formulaire) ; contient la rédaction, les lignes, contrôles et rubriques ajoutés et les champs que le registre laisse vides — jamais une correction du registre, une réponse sur une ligne du registre ni une case cochée ; un accès par lien, sans organisation, n'en garde pas |
| Modèle habituel | un par organisation et par formulaire ; un nouveau brouillon en part quand la partie n'a pas encore déposé ce formulaire sur l'escale (sinon il part de sa dernière édition) |
| Modèle du port | sans organisation, proposé à tous les émetteurs du formulaire ; publié et retiré dans l'administration |
| Lecture | une organisation ne voit ni n'utilise le modèle d'une autre |
| Version prête | écrite avec le formulaire, alimentée par les faits du registre au moment où elle est choisie (lettre de protestation : attente de poste, arrêts, écart de quantité, débit) ; elle remplace la saisie du brouillon |
| Bloc de signatures | celui du formulaire, ou celui que donne la saisie (`Form.signers_from`) : pour la lettre de protestation, l'émetteur puis la partie de l'escale choisie comme destinataire ; un destinataire hors plateforme, ou du même rôle que l'émetteur, signe sur le papier |
| Signature sous réserve | tout signataire peut joindre une réserve (500 caractères) : scellée avec la signature (le sceau d'une signature sans réserve garde sa forme antérieure), inscrite au journal (`document.signed`, « sous réserve »), montrée dans l'onglet Documents, l'API et l'export ; le document n'est pas modifié et est figé de la même façon |

### La validité de l'annonce dans la facturation (`apps/finance`, EXG-R-30)

| Règle | Détail |
| --- | --- |
| Assiettes | `VAL_DAY` par jour de validité de l'annonce ; `GT_VAL` par unité de jauge brute et par jour de validité ; `OVR_DAY` par jour au-delà de la validité |
| Jours de validité | ceux fixés à la création de l'escale (`PortCall.validity_days`, § 5.6) — dus que l'escale se clôture avant leur terme ou non |
| Dépassement | de la fin de validité au départ, à défaut à la clôture, à l'obsolescence ou à maintenant (`PortCall.billing_basis`) ; tout jour commencé compte ; sans dépassement la ligne `OVR_DAY` n'apparaît pas et son minimum de perception ne s'applique pas |
| Pro forma | affiche la validité, son terme et les jours au-delà parmi les faits de l'escale |
| Faits de facturation | par escale : `validity_days`, `valid_from`, `valid_until`, `overrun_hours`, `closed_within_validity` — à l'écran, en PDF, en classeur et par l'API ; totaux de la période : jours de validité annoncés, escales au-delà de leur validité |

### Autres règles de la 1.10

| Règle | Détail |
| --- | --- |
| Plan d'occupation | sans dates, il couvre le mois en cours et le suivant (écran et API) |
| Taille d'un envoi | `DATA_UPLOAD_MAX_NUMBER_FIELDS = 6000` ; le plus grand formulaire à son maximum en poste environ 3 900 |
