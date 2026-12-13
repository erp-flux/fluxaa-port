# FLUXAA Port

**Registre opérationnel des escales de navires** — pétroliers, vraquiers, porte-conteneurs, cargos, rouliers et toute autre escale ; rade, bouées et zones STS au large, quais. Une plateforme web commune à toutes les parties d'une escale (agence maritime, capitaine, terminal, capitainerie, autorité portuaire, services nautiques, douanes-immigration-santé, sûreté, inspecteur indépendant, armateur ou affréteur, prestataires), placée sous la garde de l'autorité portuaire.

Pilote livré pour **Freetown (SLFNA)** et **Lomé (TGLFW)**, interface **français / anglais**. Le code met en œuvre le cahier des charges FLX-CDC-001 et le corpus qui le précède (PRO-MAR-001, FLX-SPEC-001, FLX-SPEC-002) ; la correspondance exigence par exigence est dans [docs/TRACABILITE_CDC.md](docs/TRACABILITE_CDC.md).

## Ce que fait la plateforme

* **L'agence crée l'escale ; la plateforme crée le travail de chacun.** Les tâches de toutes les parties sont instanciées depuis les gabarits du port — socle M0, opérations du vrac liquide M1 à M8, du vrac sec MB1 et MB2, des conteneurs MC1, des marchandises diverses MG1, du roulier MR1, de toute autre escale MX1, modules M9 et MA1 à MA3 — selon la **nature de la cargaison**, assignées à des rôles, avec des échéances relatives à l'ETA, l'ETB, l'ATB, T0, T1, l'ATD ou la NOR, recalculées en cascade ; **chaque tâche se fait sur sa ligne**.
* **L'annonce s'adapte à l'opération.** Chaque modèle coché pose ses propres questions (soutage, ballast, travaux, STS, accostage à couple, vrac sec, conteneurs…), gardées sur l'escale et préremplissant les demandes ; un transbordement ou un accostage à couple nomme l'autre navire et son agence dès l'annonce — y compris le navire-mère ou le navire à quai d'une autre agence, nommé sans être ouvert jusqu'à l'autorisation de la capitainerie ; l'agence lit qui tient le poste et si son navire passe les limites d'acceptation avant de le demander ; les parties qu'appelle l'opération lui sont proposées.
* **Une annonce a une validité, un agent principal et des feux verts.** La validité fixée à l'annonce est rappelée, rend l'escale obsolète si le navire n'est pas à quai à son terme (l'agent principal la refait d'un bouton) et compte, avec le temps au port et le dépassement, pour la facturation ; l'agent principal donne à chaque partie — terminal, inspecteur, mandant, prestataire, agence associée — tout le dossier, une partie ou la lecture seule ; la capitainerie, la sûreté et base navale, le terminal et le mandant donnent chacun leur **feu vert**, retirable avec motif, avant le mouvement, l'amarrage et le transfert ; un transbordement navire-navire a deux escales, deux agences, deux équipes, et des journaux rapprochés.
* **Une chronologie contradictoire.** Chaque jalon a un seul émetteur ; les autres parties contresignent ou contestent ; le silence devient « contresignature tacite », jamais un accord. Double horodatage, saisie hors ligne, ressaisie de la procédure papier.
* **Ce que la plateforme refuse, et pourquoi.** Points d'arrêt : déclaration, feu vert, poste, mouvement, pilote, début de transfert, départ, clôture ; verrou du connaissement que personne ne peut lever. Chaque refus nomme la tâche manquante et son responsable, et reste au journal.
* **Un moteur unique de demandes et d'autorisations** : formulaires paramétrables, qui demande ne décide jamais, décision sous double authentification, autorisation à expiration obligatoire et code de vérification public.
* **Documents, mesures, contestations, échanges**, tous rattachés à l'escale : empreintes SHA-256, versions, signatures ; quantités bord / terre / inspecteur sans valeur de référence ; contestations jamais « rejetées » ; aucune messagerie libre.
* **Rien ne s'efface.** Ni par l'application, ni par l'administration, ni par un accès direct à la base : garde-fous applicatifs, déclencheurs PostgreSQL, rôle sans droit de suppression, journal chaîné vérifiable hors plateforme.
* **Sûreté (N4) à part** : base distincte, chiffrement par des clés propres, dépôt en écriture seule, accès nominatif journalisé.
* **Chaque partie convoquée dès la déclaration**, avec son propre accès : notification pour les comptes, **lien nominatif sans compte** (valable jusqu'à la clôture) pour un terminal, un inspecteur, un armateur, un prestataire ou un service nautique qui n'en a pas ; **accès capitaine** par lien ou code remis par l'agence ; toute partie dépose ses documents ; **appli terrain** installable qui fonctionne sans réseau sur l'appontement.
* **Une escale qui change de zone** — rade, zone STS, bouée, quai, et retour — se compose d'**étapes** successives, chacune avec son poste, ses opérations, ses tâches et ses jalons ; le déhalage est gardé par l'autorisation de mouvement.
* **Chaque partie émet ses documents depuis la plateforme, qui les archive** : cent un formulaires standards (NOR, time sheet, journal de pompage, listes de contrôle ISGOTT, Code BLU et opérations de manutention, PAEC, grille de vetting, manifeste, plan d'arrimage, bay plan, déclaration de marchandises dangereuses, accord BLU, draft survey, pointage, reçu de bord, out-turn, rapport de jaugeage API MPMS, FAL, déclaration de sûreté ISPS, déclaration maritime de santé, notification et bordereau des déchets MARPOL, eaux de ballast BWM, listes STS OCIMF, fiche pilote A.960, permis de travail et d'entrée, certificats de quantité, de qualité, de propreté et de dégazage, acte écrit de chaque décision du port avec son code de vérification, ordre de mouvement, bons de prestation, instruction documentaire, lettre de garantie…), une famille par rôle, générés depuis le registre dans **une structure unique**, à imprimer, signer et déposer — [docs/FORMULAIRES.md](docs/FORMULAIRES.md).
* **Chaque bord saisit, l'inspecteur valide, le port décide qui lit** : journal de pompage tenu par le navire et par le terminal, feuille par bord et relevé par relevé, rapprochés heure par heure avec l'écart terre − bord et l'alerte « arrêter pour investigation » ; relevés des citernes du navire et des bacs à terre validés par l'inspecteur avant d'être vus des autres ; time sheet de terminal lu par toutes les parties ; certificat de qualité du laboratoire réservé au terminal, à l'armateur, au navire, à l'inspecteur et au port ; **accès aux rapports réglés au paramétrage**.
* **La liste de contrôle navire/terre se remplit et se signe en ligne**, point par point et bord par bord, répétitions pendant le transfert comprises ; la seconde signature fait la tâche, pose le jalon et dépose le formulaire.
* **La conférence de placement et le plan d'occupation des postes** pour les agences, les parties du port et les parties intéressées — à quai, en rade, attendus, partis, nature de la cargaison et tonnage quand le port les montre, FAL et manifeste, CSV — sans rien d'opérationnel d'une autre agence ; **avant la déclaration**, l'agence voit ce qui manque, qui en répond, et relance ; **les documents attendus** se demandent dès l'annonce, liste ouverte.
* **Une liste ouverte de parties** : l'agence invite autant d'organisations qu'il en faut — enregistrées dans le port ou nouvelles (nom, nature suggérée ou libre, courriel, téléphone) —, convoquées chacune avec son propre accès à la déclaration.
* **Tableau de bord** (plan des postes sur 72 h, sept indicateurs traçables), **API publique** documentée, **export de réversibilité** au format ouvert.
* **Des photographies aux portes** (1.12, recadrées en 1.13) : la connexion, le second facteur, l'accès par code et la vérification publique d'une autorisation montrent chacun une photographie du métier, tirée en noir et blanc sous les deux couleurs de la marque ; elle reste sombre dans les deux thèmes, son sujet tient entier quelle que soit la forme de l'écran, et elle se réduit à un bandeau sur un écran étroit.
* **Deux thèmes, un menu en colonne** (1.11) : interface claire par défaut — réglée pour se lire en plein jour sur un quai — ou sombre, au choix de chaque appareil ; la situation du port et la tête d'une escale sur un panneau sombre ; les escales qui se chevauchent à un poste dessinées sur des lignes séparées ; les points d'arrêt d'une escale sur une ligne, avec ce qui bloque chacun.
* **Assistance IA optionnelle, pour tous les rôles** (désactivée par défaut, plafond mensuel par port) : extraction pré-remplie à valider, revue de cohérence, résumés, projet de remarques ; **questions sur le registre** dans les droits de chacun, **point du jour** du port ou de ses propres escales, traduction français ↔ anglais, premier jet d'un retour d'expérience ou d'un compte rendu, commentaire d'un rapport, lecture d'une facture pour le compte d'escale et des clauses de staries d'une charte-partie — toujours une proposition relue par une personne, jamais une décision, jamais une donnée N4.
* **Tableau AIS** : les navires entendus dessinés sur le plan des eaux du port (récepteur local, flux aisstream.io ou système tiers), rapprochés des escales ; les écarts avec le registre sont posés comme des questions, jamais corrigés.
* **Statistiques** du port sur une période libre, recalculées du registre et exportables : escales, tonnages, attentes, interruptions par cause, délais de décision, contestations, saisies, tâches dans les délais par rôle.
* **Connexion en deux temps, sans rien installer** (1.9) : après le mot de passe, le code de l'application d'authentification **ou un code à six chiffres envoyé au courriel du compte** — chaque port l'accepte ou non ; *Se souvenir de cet appareil pendant 30 jours* dispense du code à la connexion, jamais pour une décision.
* **Centre de rapports** (1.9) : neuf rapports calculés du registre — situation journalière, dossier d'escale, activité du port, rapport du terminal, sécurité du port, comparaison des durées d'escale, mouvements du jour, conformité des navires, faits de facturation — filtrés, lus à l'écran, **imprimés**, pris en PDF ou en classeur, **conservés** tels quels avec leur empreinte, envoyés chaque jour, semaine ou mois ; un rapport ne montre jamais plus que l'application.
* **Finances de l'escale** (1.9) : barème du port et pro forma des droits de port ; compte d'escale que l'agence tient pour son mandant (prévisionnel, provision, définitif avec ses pièces, approuvé ou contesté), lu par eux deux seulement ; simulateur de staries et décompte proposé à l'autre partie. La plateforme n'émet aucune facture, ne détient aucun paiement, ne tranche jamais.
* **Planification du port** (1.9) : plan des postes avec indisponibilités, chevauchements et postes demandés alors qu'ils sont tenus ; heure d'arrivée calculée d'après l'AIS et heure d'arrivée demandée par la capitainerie ; position de mouillage surveillée ; mouvements du jour avec pilotes, remorqueurs et lamaneurs ; **mouvement d'urgence** ordonné par la capitainerie puis régularisé ; main courante et relève de quart ; météo aux postes en regard de leurs limites.
* **Conformité des navires** (1.9) : registre des certificats et de leurs échéances, listes de sanctions et de navires non reçus avec contrôle de tout navire déclaré, inspections à bord et **retenue** qui refuse le congé de départ ; la fiche du navire rassemble ses escales, ses inspections et ses certificats d'une escale à l'autre.
* **Outils du terminal** (1.9) : contrôles propres ajoutés à la liste navire/terre, parcelles de cargaison avec quantité reconnue et écart, jaugeage automatique reçu par l'API, verrou du reçu de bord avant le connaissement.
* **Des filtres partout où une liste est longue** (1.9) : escales, navires, notifications, onglets d'une escale, registres — et un menu qui se replie sur téléphone.
* **Des documents qui sont ceux de leur émetteur** (1.10) : sur chacun des cent un formulaires, l'émetteur réécrit ou ajoute des paragraphes, des lignes, des contrôles, des essais, des rubriques, et corrige une valeur du registre — dans ce que le port permet à son rôle ; le document déposé marque ce qu'il a ajouté, réécrit ou corrigé, et le registre n'est jamais modifié. Types de saisie et **listes déroulantes** ; **durées, quantités, débits, écarts et totaux calculés** pendant la saisie, comme sur les feuilles de travail des terminaux (time sheet ; journal de pompage par le niveau du bac, avec le reste à transférer et la fin estimée ; rapport de jaugeage avec le facteur de correction du volume des tables 54A et 54B, la masse et le poids dans l'air ; certificat de qualité ; pointage) ; un brouillon qui ne garde que ce que l'émetteur a changé et suit le registre pour le reste ; un fait enregistré au registre sans quitter le document ; modèles de l'organisation et du port, versions prêtes de la lettre de protestation, **signature sous réserve**.
* **La validité de l'annonce dans la facturation** (1.10) : les jours fixés à la création de l'escale sont une assiette du barème du port — dus que l'escale se clôture avant leur terme ou non —, les jours au-delà sont comptés à part ; pro forma et faits de facturation les portent.

## Démarrer

### Pour essayer sur un PC Windows (démonstration locale, un double-clic)

1. Installez [Docker Desktop](https://www.docker.com/products/docker-desktop/) si ce n'est pas déjà fait (redémarrage possible), et ouvrez-le une première fois.
2. Double-cliquez sur **`DEMARRER.cmd`** (à la racine de ce dossier). Si Windows demande confirmation (« Voulez-vous exécuter ce fichier ? » ou « Windows a protégé votre ordinateur » → *Informations complémentaires* → *Exécuter quand même*), acceptez.
3. La première fois, comptez 5 à 15 minutes : le lanceur crée la configuration (`deploy/.env`, secrets générés), construit l'image, démarre les services, charge les données de démonstration de Lomé et de Freetown, fait reconnaître le certificat local par Windows (répondez *Oui*) et ouvre `https://localhost/`.

Les comptes et le mot de passe sont écrits dans **`COMPTES-DEMO.txt`**. Les rôles qui décident (capitainerie, autorité portuaire, douanes-santé, sûreté) et l'administrateur du port demandent un code à 6 chiffres : **`CODES-DEMO.cmd`** l'affiche — celui de l'application d'authentification et, si vous choisissez *Recevoir plutôt un code par courriel* sur la page, celui que l'installation locale écrit dans son journal au lieu de l'envoyer. **`ARRETER.cmd`** arrête la plateforme en conservant les données ; **`REINITIALISER-DEMO.cmd`** efface tout pour repartir d'une installation neuve. Cette installation locale est réservée à la démonstration (certificat local, courriels non envoyés) ; une mise en service suit [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md).

### En production ou en préproduction (Docker)

```bash
cd deploy
cp .env.example .env        # puis renseigner les secrets (voir docs/DEPLOIEMENT.md §3)
docker compose up -d --build
```

Le guide complet — prérequis, secrets, premier compte, sauvegardes, **test de restauration trimestriel**, mises à jour — est dans [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md).

### En développement (sans Docker)

Prérequis : Python 3.12+, PostgreSQL 16 (les déclencheurs d'intégrité sont propres à PostgreSQL), gettext.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
createdb fluxaa_dev && createdb fluxaa_secure_dev
export DJANGO_DEBUG=1 \
       DATABASE_URL="postgres://postgres@localhost/fluxaa_dev" \
       SECURE_DATABASE_URL="postgres://postgres@localhost/fluxaa_secure_dev" \
       FLUXAA_N4_KEYS="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')" \
       FLUXAA_SIGNING_KEY="dev-only"
python manage.py migrate && python manage.py migrate --database secure
python manage.py compilemessages
python manage.py bootstrap_ports
python manage.py load_demo --port TGLFW --password Demo-Fluxaa-2026   # données fictives
python manage.py runserver          # http://127.0.0.1:8000
python manage.py run_scheduler      # dans un second terminal : alertes, tacites, expirations
```

Comptes de démonstration : `<rôle>.<port>@demo.fluxaa.test` (par exemple `age.tglfw@…`, `cap.tglfw@…`, `ter.slfna@…`), mot de passe choisi à l'appel de `load_demo`. Les secrets TOTP des rôles décideurs (CAP, APO, ADM, SUR) et de l'utilisateur `dir`, administrateur fonctionnel du port, sont affichés par la commande. Accès capitaine : `/bord/`. **Ne jamais charger les données de démonstration sur un port en production** : elles ne pourraient plus être effacées.

## Tests

```bash
# un PostgreSQL 16 accessible suffit : les bases de test (test_…) sont créées puis supprimées par pytest
export DATABASE_URL="postgres://postgres@localhost/fluxaa" SECURE_DATABASE_URL="postgres://postgres@localhost/fluxaa_secure"
pytest
ruff check .        # contrôle du code (règles fixées dans ruff.toml)
```

La suite (380 tests) joue les **huit scénarios de recette S1 à S8** du cahier des charges et les scénarios ajoutés depuis (S9 à S13 : accès sans compte, escale à étapes, formulaires standards, contrôle des pertes et liste de contrôle en ligne, généralisation — validité, feux verts, accès contrôlé, STS, documents attendus, toutes cargaisons), les invariants d'intégrité (refus de mise à jour et de suppression par la base, détection d'altération du journal), les droits par rôle et par organisation, le parcours web de chaque rôle, l'API, les accès par lien des parties sans compte, les escales à plusieurs étapes, les formulaires standards, le tableau AIS (ingestion, décodage NMEA, projection, écarts, visibilité), les statistiques, l'assistance IA (dont la preuve qu'aucune donnée N4 ne lui parvient), la connexion par code reçu par courriel et l'appareil mémorisé, le centre de rapports, les finances, la planification, la conformité, les outils du terminal, les filtres, les formulaires que leur émetteur adapte et que la plateforme calcule (1.10 : lignes, paragraphes, contrôles et rubriques ajoutés, corrections du registre, règle du port, calculs du time sheet, du journal de pompage et du rapport de jaugeage, tables de correction du volume, modèles, signature sous réserve, ce qu'un brouillon garde), la vérification hors plateforme d'un export et, dans `tests/test_security.py`, chacune des attaques relevées par la revue de sécurité ([docs/SECURITE.md](docs/SECURITE.md)). S'y ajoute un test **par les écrans** avec un navigateur réel, `scripts/test_interface.py` (321 vérifications sur une installation neuve : une escale complète avec chaque rôle, les fonctions de la 1.9 et de la 1.10, puis chaque écran de chaque rôle — [docs/spec/14-parcours-plan-et-recette.md](docs/spec/14-parcours-plan-et-recette.md) §14.3).

## Organisation du code

```
apps/core       ports, organisations, utilisateurs, postes, double authentification (application, code par
                courriel, appareils mémorisés), garde-fous d'écriture
apps/registry   escales, gabarits et tâches, jalons, demandes, documents, mesures, contestations,
                échanges, alertes, notifications, journal chaîné, exports, tableau de bord, appli terrain
apps/api        API publique v1
apps/secure     domaine sûreté N4 (base séparée)
apps/ai         assistance IA optionnelle (EF-17) : escale, port et, depuis la 1.9, tous les rôles
apps/ais        tableau AIS : ingestion (NMEA, aisstream, API), plan des eaux du port, écarts
apps/safety     sécurité du port : incidents, actions de suivi, exercices et réunions (1.7)
apps/reporting  centre de rapports : calcul, impression, PDF, classeur, conservation, envoi programmé (1.9)
apps/finance    barème et pro forma, compte d'escale, staries (1.9)
apps/planning   plan des postes, mouvements et moyens nautiques, urgence, main courante, météo (1.9)
apps/compliance certificats, listes de contrôle, inspections et retenue (1.9)
apps/terminal   contrôles propres du terminal, parcelles de cargaison (1.9)
templates/      écrans (HTML + HTMX), rapport des faits imprimable
static/         feuille de style, scripts, appli terrain hors ligne (service worker)
locale/fr       traductions françaises
deploy/         Dockerfile, docker-compose, Caddy (HTTPS), initialisation PostgreSQL
scripts/        sauvegarde, restauration, vérification d'un export
tests/          tests automatisés (PostgreSQL)
docs/           documentation
```

## Documentation

| Document | Pour qui |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | équipe technique — composants, invariants, journal chaîné, arbitrages entre documents du corpus, points ouverts |
| [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md) | exploitant — installation, secrets, sauvegardes, restauration, mises à jour |
| [docs/GUIDE_UTILISATEUR.md](docs/GUIDE_UTILISATEUR.md) | chaque rôle — ce qu'il voit, ce qu'il fait, ce qui sera refusé ; démonstration en dix minutes |
| [docs/PARAMETRAGE.md](docs/PARAMETRAGE.md) | administrateur fonctionnel du port — gabarits, types de demande, causes, seuils, accès aux rapports, sans code |
| [docs/API.md](docs/API.md) | intégrateurs — authentification, erreurs, points d'accès, synchronisation hors ligne, webhooks |
| [docs/FORMULAIRES.md](docs/FORMULAIRES.md) | toutes les parties — les cent un formulaires standards par partie émettrice, leur structure unique, leur dépôt, leur API |
| [docs/FORMAT_EXPORT.md](docs/FORMAT_EXPORT.md) | port et auditeurs — format de réversibilité et vérification d'intégrité |
| [docs/spec/00-README.md](docs/spec/00-README.md) | équipe de développement — le dossier de spécifications détaillées FLX-SPEC-003 en seize chapitres : modèle de données, énumérations, droits, catalogues, règles métier, formulaires, API, écrans, routes, notifications, exigences non fonctionnelles, données de référence, formulaires de saisie, parcours et recette, glossaire, référentiel des opérations portuaires |
| [docs/TRACABILITE_CDC.md](docs/TRACABILITE_CDC.md) | maîtrise d'ouvrage — chaque exigence des cahiers des charges (FLX-CDC-001, FLX-CDC-002), son code et sa preuve ; ce qui reste à développer |
| [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md) | ports, exploitant — points d'entrée et de sortie de la plateforme, étude d'intégration des produits Kpler / MarineTraffic (positions, ETA, escales observées, fiche navire, conformité), trajectoire ; adaptateur AIS livré (`scripts/kpler_marinetraffic_adapter.py`) |
| [docs/SECURITE.md](docs/SECURITE.md) | équipe technique, auditeurs, test d'intrusion — garanties, vérifications réalisées, limites connues |
| [docs/COMPOSANTS.md](docs/COMPOSANTS.md) | juridique — composants libres et licences (CDC §9) |

## Avant la mise en service

Le code ne tranche pas ce qui relève d'une décision : horodatage qualifié et niveau de signature électronique (**point ouvert O04**), hébergement (O05), périmètre exact du pilote (O06), liste fermée des causes d'interruption négociée avec les parties, noms et limites réels des postes de Freetown et de Lomé, test d'intrusion. Voir [docs/ARCHITECTURE.md §12](docs/ARCHITECTURE.md).

## Propriété

Code source, documentation et éléments graphiques : propriété de FLUXAA (FLX-CDC-001 §9). Les composants libres utilisés et leurs licences sont déclarés dans [docs/COMPOSANTS.md](docs/COMPOSANTS.md) ; tous autorisent l'exploitation commerciale.
