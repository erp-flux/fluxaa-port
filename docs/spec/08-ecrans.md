# 8. Écrans — catalogue des écrans

> Chapitre **rédigé** (FLX-SPEC-003, onglet 2), tenu à la main à chaque livraison ; sa source de vérité est le code livré : quand un chapitre et le code divergent, le code fait foi et l'écart est consigné dans `docs/ARCHITECTURE.md` §11.


Chaque écran de la plateforme : adresse, rôles qui l'ouvrent, objectif, zones et composants, données affichées, actions offertes, états particuliers, et sa capture sur les données de démonstration. Les écrans sont décrits tels que livrés ; une réécriture conserve les adresses, les rôles et les actions, la mise en forme restant libre dans les limites des conventions d'interface.

## 8.1 Conventions d'interface

Toutes les pages suivent le même gabarit (`templates/base.html`) et la même feuille de style (`static/css/fluxaa.css`, 1 feuille, aucune bibliothèque CSS) ; l'interactivité tient en deux scripts auto-hébergés (`static/js/app.js`, HTMX 2.0.11) sous une politique de sécurité de contenu sans script en ligne. Les écrans sont rendus côté serveur (Django) ; HTMX rafraîchit seulement le tableau de bord (toutes les 60 s) et le tableau AIS.

| Convention | Règle |
| --- | --- |
| Gabarit de page | Barre supérieure (marque, menu principal, badge du port avec son fuseau, chips des rôles de la personne, commutateur FR / EN, cloche des notifications avec compteur, nom de la personne → *Mon compte*, déconnexion), zone `main` à largeur maximale 1 320 px, pied de page (fuseau du port, heures stockées en UTC). Lien d'évitement vers le contenu. |
| Menu principal | *Tableau de bord* (tous sauf un compte NAV seul), *Escales*, *Tableau du port* (1.4 ; tous sauf un compte NAV seul, selon l'accès `CALL_BOARD`), *Tableau AIS*, *Statistiques* (DIR, APO, CAP), *Assistant* (si l'assistance est activée pour le port et le rôle), *Espace sûreté* (SUR, CAP), *Pilotage* (DIR, administrateur), *Paramétrage* (administrateur du port, superutilisateur) → administration Django. L'entrée courante porte `aria-current="page"`. |
| Menu principal (1.9) | Les entrées sont regroupées : *Tableau de bord*, *Escales*, *Navires*, **Port** ▾ (*Tableau du port*, *Tableau AIS*, *Plan des postes*, *Mouvements du jour*, *Main courante* — capitainerie —, *Météo aux postes*), **Rapports** ▾ (*Centre de rapports*, *Rapports conservés*, *Statistiques*), **Sécurité** ▾ (*Sécurité du port*, *Conformité des navires*, *Espace sûreté*), *Finances*, *Assistant*, *Paramétrage*. Un groupe est un `<details class="navgroup">` : il s'ouvre au clic ou au clavier, sans script. |
| Gabarit de page (1.11) | La barre supérieure devient une **colonne à gauche** (`header.topbar`, mêmes éléments dans le même ordre : marque, carte du port `.portcard`, `nav.mainnav` avec une icône par entrée, `.right` = langue, **thème**, déconnexion) et la page (`div.page`) porte sa propre barre `.toolbar` : cloche avec compteur, personne connectée (initiales, organisation, rôles) → *Mon compte*. Colonne pleine à partir de 1 600 px ; **rail d'icônes** de 961 à 1 599 px, ouvert au survol ou au clavier (`:hover`, `:focus-within`, CSS seul ; ses libellés suivent la largeur de la colonne par une requête de conteneur, rien ne change pendant l'attente de l'ouverture) ; barre repliée derrière *Menu* jusqu'à 960 px. Largeur maximale du contenu : 1 296 px. Détail au § 8.12. |
| Thèmes (1.11) | `html[data-theme="light"|"dark"]`, lu dans le cookie `fluxaa_theme` de l'appareil ; clair par défaut ; les panneaux sombres du thème clair portent `.on-dark`. Détail au § 8.12. |
| Barre repliée (1.9) | Sous 860 px (960 px depuis la 1.11) le menu et la ligne du compte se replient derrière un bouton *Menu* (une case à cocher `#menu-toggle` et son `label.menu-btn`, CSS seul) ; la barre garde une ligne : marque, cloche avec compteur (`a.bell-mini`), bouton. Ouvert, le menu est une colonne, les groupes s'ouvrent sur place, la ligne du compte suit. L'ordre des éléments dans `.wrap` (case, bouton, `nav.mainnav`, `.right`) porte la règle. |
| Barre de filtres (1.9) | Toute liste qui se cherche porte une barre `.listfilter` : un champ de recherche (`.grow`), des listes de choix, des cases (`.tick`), *Filtrer* et *Effacer* (`.go`). Deux formes : **côté serveur** (formulaire `GET`, paramètres combinables, valeur inconnue ou date impossible ignorée) pour les listes paginées ou longues ; **dans la page** (`.listfilter.inpage[data-filter="#liste"]`, lignes `data-row` avec `data-role`, `data-status`, `data-late`…) pour les listes d'une escale et les registres — les mots tapés se combinent (ET), un compteur dit « n / total », la sélection est gardée dans la session du navigateur (`sessionStorage`), une ligne atteinte par son ancre efface la sélection, la barre n'apparaît qu'à partir de deux lignes et disparaît à l'impression. |
| Vues d'une liste (1.9) | *Ouvertes / Faites / Annulées*, *À venir / Tenues et passées / Toutes* : des onglets `nav.viewtabs` dont le courant porte `aria-current="true"`, avec leur nombre quand il se calcule ; leurs liens gardent les filtres de la barre. |
| Titulaire d'un lien | Pas de menu ; la barre montre le nom du titulaire, son organisation, son rôle et *Quitter* ; seules les pages de son escale sont accessibles. |
| Messages | Les messages Django (`flash success / error / warning`) sous la barre ; un **refus de point d'arrêt** s'affiche dans l'encadré dédié `_refusal.html` (transition refusée, tâches manquantes avec responsable et action attendue, raisons ; depuis la 1.4 : pour chaque tâche, les organisations qui en répondent avec leur moyen d'agir — chip verte *compte(s)* / *lien d'accès*, chip bloquée *ni compte ni lien* / *aucun accès capitaine valide* — et les boutons *Fournir le document* / *Ouvrir la demande* / *Enregistrer le jalon* / *Le faire dans les tâches* pour qui peut agir, *Remettre son accès au capitaine*, *Relancer la partie* pour AGE et CAP) et reste inscrit au journal. |
| Confirmation | Les actes irréversibles (décisions, clôtures, annulations, dépôt sûreté) portent `data-confirm` : une boîte de confirmation native avant l'envoi. |
| Formulaires d'action | Chaque action est un formulaire `POST` vers `/escales/<id>/action/<action>/` avec jeton CSRF, un champ caché `back` (retour à l'onglet et à l'ancre), replié dans un `<details class="action">` quand il demande une saisie. Sans JavaScript, tout fonctionne (boutons `<noscript>` pour les listes à soumission automatique). |
| Chips | `chip status st-<STATUT>` pour l'état de l'escale ; `chip done / pending / hold / late / reminder / escalated / contested / tacit / na / deferred / blocking` pour les états ; `role` pour un code de rôle (info-bulle = libellé) ; `code` pour un code de catalogue (monospace) ; `conf` pour le niveau N1…N3. |
| Tableaux | `table.grid` dans `div.tablewrap` (défilement horizontal sur petit écran) ; lignes de section `tr.section-row` ; colonnes numériques en `num` (monospace). |
| Heures | Affichées `jj/mm HH:MM` dans le fuseau du port (`<time>`), suffixe *est.* pour une estimation ; saisies en `datetime-local` interprétées dans le fuseau du port — **toutes**, y compris celles des pages de sécurité depuis la 1.9 (elles étaient lues en UTC) ; `data-default-now` préremplit à l'heure courante. Une liste qui court sur plus d'une année montre l'année dès qu'elle n'est pas l'année en cours (filtre `daytime`). Seuls les papiers et la vérification publique affichent de l'UTC, et le disent. |
| Nombres (1.9) | Montants en `floatformat:"2g"` (groupés et virgule décimale selon la langue), taux et quantités par `finance.services.short()` (sans zéros inutiles, jamais de notation scientifique), chiffres des rapports par le filtre `figure`. |
| Langue | FR par défaut (langue du compte, sinon cookie, sinon langue du port) ; chaque libellé passe par `{% trans %}` ; les libellés de catalogue sont stockés en FR et EN (`label_fr` / `label_en`) et choisis par `pick()`. |
| États vides | Un paragraphe `p.empty` nomme ce qui manque et, quand c'est possible, l'action à faire (« Aucune escale. Annoncez la première… »). |
| Erreurs | 403 / 404 : pages Django standard ; un objet invisible pour le rôle répond 404, jamais 403 (son existence n'est pas révélée, règle 4). Une règle métier violée revient en message d'erreur sur la page d'origine. |
| Accessibilité | Libellés explicites (`label for`), `aria-label` sur les commandes sans texte, `role="table"` sur le plan des postes, `sr-only` pour les barres, contraste AA, cibles tactiles ≥ 44 px dans l'appli terrain, tout utilisable au clavier. |
| Impression | Les formulaires standards et le rapport des faits ont leur propre gabarit A4 (`reports/`), sans barre ni menu. |
| Téléphone | Les pages sont fluides jusqu'à 390 px : aucune ne déborde en largeur (vérifié page par page en 1.9), les tableaux larges défilent dans leur `tablewrap`, les tuiles de chiffres passent deux par deux, la barre se replie (ci-dessus). L'écran prévu pour le terrain reste l'**appli terrain**. |

### Inventaire des écrans

| Écran | Adresse | Qui | Section |
| --- | --- | --- | --- |
| Connexion, second facteur (vérification, activation), mon compte | `/compte/connexion/`, `/compte/mfa/verifier/`, `/compte/mfa/activer/`, `/compte/` | comptes | 8.2 |
| Accès par code, lien d'accès, nom du titulaire | `/bord/`, `/bord/<jeton>/`, `/bord/nom/` | capitaine et parties sans compte | 8.2 |
| Tableau de bord | `/` | tous sauf NAV seul | 8.3 |
| Liste des escales, annonce d'escale | `/escales/`, `/escales/nouvelle/` | tous ; AGE | 8.3 |
| Conférence de placement — tableau des escales du port (1.4, refondu 1.5) ; plan d'occupation des postes (1.5) | `/escales/port/`, `/escales/port/?format=csv`, `/escales/port/occupation/`, `…/occupation/?format=csv` | comptes du port autorisés (`CALL_BOARD`) | 8.3 |
| Fiche d'escale : en-tête, frise, onglets | `/escales/<id>/?tab=<onglet>` | parties de l'escale | 8.4 – 8.6 |
| Formulaires de l'escale, aperçu d'un formulaire, rapport des faits | `/escales/<id>/formulaires/`, `…/formulaires/<code>/`, `…/formulaires/<code>/remplir/` (1.8), `…/rapport-des-faits/` | parties | 8.7 |
| Appli terrain | `/escales/<id>/terrain/` | parties qui saisissent | 8.7 |
| Liste de contrôle navire/terre en ligne (1.4) | `/escales/<id>/liste-de-controle/` | NAV, TER (renseignent, signent) ; lecteurs `SAFETY_CHECKLIST` | 8.7 |
| Navires du port, fiche navire (1.7) | `/navires/` (`vessel_list`), `/navires/<id>/` (`vessel_detail`) | toutes les parties (lecture) ; AGE de ses escales, CAP, APO (saisie) | 8.8b |
| Sûreté de l'escale : déclaration de sûreté (1.7) | `/escales/<id>/surete/` (`call_security`) | AGE, NAV (lien), CAP, SUR | 8.8b |
| Niveau de sûreté du port (1.7) | `/surete/niveau/` (`security_level`, `POST`) | SUR, CAP, APO | 8.8b |
| Sécurité du port : accueil, incidents, activités, actions (1.7) | `/securite/` (`hub`), `/securite/incidents/` (`incident_list`), `/securite/incidents/nouveau/` (`incident_new`), `/securite/incidents/<id>/` (`incident_detail`), `/securite/activites/` (`activity_list`), `/securite/activites/nouvelle/` (`activity_new`), `/securite/activites/types/` (`activity_types`), `/securite/activites/<id>/` (`activity_detail`), `/securite/activites/<id>/invitation.ics` (`activity_ics`), `/securite/actions/` (`action_list`) | toutes les parties du port ; capitainerie, autorité portuaire, direction pour la conduite | 8.8b |
| Espace sûreté, dépôt, journal des accès | `/surete/`, `/surete/<réf>/`, `/surete/journal/` | SUR, CAP | 8.8 |
| Notifications | `/notifications/` | comptes | 8.8 |
| Vérification publique | `/verifier/`, `/verifier/<code>/` | public | 8.8 |
| Tableau AIS | `/carte/` | comptes du port | 8.9 |
| Statistiques, assistant du port, pilotage | `/statistiques/`, `/assistant/`, `/pilotage/` | DIR, APO, CAP ; administrateur | 8.9 |
| Administration et paramétrage | `/admin/…` | administrateur du port | 8.10 |
| Export d'escale (archive zip), téléchargement d'un document | `/escales/<id>/export/`, `/escales/<id>/documents/<id>/` | COM, DIR ; lecteurs | fichiers, pas d'écran |
| Routes utilitaires (sans écran propre) | `/compte/deconnexion/` (déconnexion), `/compte/langue/` (changement de langue, `POST lang`), `/compte/version/` (version 1 ou 2 de l'interface, `POST design`), `/compte/theme/` (thème clair ou sombre de l'appareil, `POST theme`, 1.11 — § 8.12), `/bord/<token>/` (entrée par le lien d'accès, puis `/bord/nom/`), `/bord/sortie/` (fin de session du lien), `/admin/login/` (renvoi vers la connexion de la plateforme), `/surete/piece/<id>/` (pièce chiffrée de l'espace sûreté, SUR et CAP), `/escales/<id>/assistant/verification/<id>/` (vérification des valeurs lues par l'assistant, onglet Documents), `/healthz` (état de l'instance pour la supervision, sans authentification) | selon la route | 8.2, 8.5, 8.8 |

## 8.2 Accès : connexion, second facteur, mon compte, accès sans compte

### Connexion — `/compte/connexion/`

|  |  |
| --- | --- |
| Accès | public (page d'entrée de tout compte) |
| Objet | ouvrir une session par courriel et mot de passe ; renvoyer vers la page demandée (`next`) |
| Composants | page d'entrée à deux colonnes depuis la 1.9 (`core/auth_base.html` : la rade en carte marine à gauche, le panneau à droite — détail au § 8.11) : titre, phrase d'accroche, formulaire (`username` courriel, `password`), note sur le second facteur, puis sous *Pas de compte ?* les boutons *Entrer avec un code d'accès* (capitaine d'un navire, ou partie invitée à une escale) et *Vérifier une autorisation* |
| Règles | 10 échecs d'un compte depuis une adresse, 30 depuis une adresse, 50 sur un compte → blocage 15 min (`AttemptWindow`, message *Trop de tentatives*) ; un rôle décideur (`FLUXAA_MFA_REQUIRED_ROLES`) est envoyé vers l'activation ou la vérification du second facteur avant toute page ; chaque connexion est inscrite au journal des accès (`login`) |
| États | erreur d'identifiants ; blocage temporaire ; compte inactif = même message qu'un mauvais mot de passe |

*Capture d'écran : Connexion — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Second facteur — vérification `/compte/mfa/verifier/` et activation `/compte/mfa/activer/`

|  |  |
| --- | --- |
| Accès | compte connecté ; la vérification est exigée à la connexion des rôles décideurs puis à chaque décision si la dernière vérification date de plus de 8 h (`FLUXAA_MFA_STEPUP_SECONDS`) |
| Objet | prouver son identité par un second facteur : le code de l'application d'authentification (TOTP, RFC 6238) ou, depuis la 1.9 et si le port l'accepte, un **code à six chiffres envoyé par courriel** (§ 8.11) |
| Activation | QR code à scanner, clé en clair pour saisie manuelle, code à six chiffres ; remplacement d'une application : code de l'ancienne **et** de la nouvelle ; téléphone perdu → réinitialisation par l'administrateur (`reset_mfa`, journalisée, courriel à la personne) |
| Vérification | titre *Vérifiez votre identité*, un champ `code`, la case *Se souvenir de cet appareil pendant 30 jours* (1.9 : dispense du code à la connexion depuis ce navigateur, jamais pour une décision), *Continuer*, puis les liens *Envoyer un nouveau code* et de changement de méthode ; après succès, la session est marquée vérifiée (`fluxaa_mfa_verified_at`, avec la méthode) et renvoyée vers `next` |
| Règles | 5 codes faux → 15 min (compteur commun à l'application et au courriel) ; secret de l'application chiffré (`FLUXAA_SIGNING_KEY`) ; code par courriel gardé sous la seule forme d'une empreinte, valable 10 minutes, utilisable une fois ; les changements sont journalisés (`mfa.enabled`, `mfa.changed`, `mfa.reset`, `mfa.verified`, `mfa.device_forgotten`) et notifiés par courriel |

*Capture d'écran : Second facteur — vérification — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Second facteur — activation — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Mon compte — `/compte/`

|  |  |
| --- | --- |
| Accès | tout compte |
| Objet | voir ses rôles, régler ses notifications, activer le second facteur, oublier les appareils mémorisés (1.9), gérer son jeton d'API |
| Composants | quatre sections : *Rôles* (chips, rappel de la règle 5), *Notifications* (case *Récapitulatif quotidien pour les tâches normales* — les tâches bloquantes et les escalades partent toujours immédiatement), *Double authentification* (application : état, *Activer* ou *Remplacer* ; code par courriel : *Accepté* ou *Non accepté par votre port* ; **appareils mémorisés** : navigateur, mémorisé le, jusqu'au, dernière utilisation, *Oublier*, *Les oublier tous*), *Jeton d'API* (créer / remplacer / révoquer ; affiché une seule fois) |
| Actions | `POST /compte/` avec `action` = `digest`, `token`, `revoke`, `device_forget` (un appareil par `device`, tous sans ce champ) ; la création d'un jeton demande un code récent et est journalisée (`api_token.created`) |

*Capture d'écran : Mon compte — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Accès par code — `/bord/` ; par lien — `/bord/<jeton>/` ; nom du titulaire — `/bord/nom/`

|  |  |
| --- | --- |
| Accès | public ; le code (8 caractères, alphabet sans ambiguïté) ou le jeton (43 caractères) vient d'un `MasterAccessLink` valide (non révoqué, non expiré) |
| Objet | ouvrir, sans compte, **une seule escale** : le capitaine (rôle NAV, jusqu'au départ) ou une partie convoquée (TER, INS, COM, PRE, SVC, jusqu'à la clôture) |
| Parcours | `/bord/` : champ `code` (saisie en capitales, format `XXXX-XXXX`) → session de lien → fiche de l'escale. `/bord/<jeton>/` : même chose depuis le lien reçu par courriel ou QR. Si le lien n'a pas encore de titulaire nommé, `/bord/nom/` demande le **nom complet** (3 à 160 caractères) avant toute autre page : tout ce que le titulaire saisit est nominatif (`link.named`) |
| Règles | 10 codes faux par adresse → blocage 15 min (`master-ip`) ; chaque accès réussi ou refusé est inscrit au journal des accès (`master.access`, `master.denied`) ; la session de lien ne donne ni tableau de bord, ni autre escale, ni pièce N4 ; *Quitter* ferme la session et purge les données hors ligne |

*Capture d'écran : Accès par code (téléphone) — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Nom du titulaire d'un lien (téléphone) — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Ce que voit le titulaire d'un lien

Le capitaine voit la fiche de son escale avec les onglets Aperçu, Tâches, Jalons, Demandes, Documents, Échanges (pas Mesures ni Journal ni Parties), ses tâches NAV, les formulaires de sa famille, l'appli terrain ; une partie convoquée voit la même fiche avec les droits de son rôle et le cloisonnement de son organisation.

*Capture d'écran : Escale vue par le capitaine (téléphone) — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Jalons vus par le capitaine (téléphone) — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Escale vue par un laboratoire convoqué par lien — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

## 8.3 Tableau de bord, liste des escales, annonce d'escale

### Tableau de bord — `/`

|  |  |
| --- | --- |
| Accès | tout compte d'un port sauf un compte NAV seul (matrice `dashboard`, verbe V ; DIR tient aussi E) ; un compte sans ce droit est renvoyé vers la liste des escales |
| Objet | la situation du port d'un coup d'œil : qui est attendu, en rade, à quai, parti ; l'occupation des postes sur 72 h ; les sept indicateurs ; les prochaines tâches de ses rôles |
| Périmètre | seulement les escales où l'organisation de la personne tient un rôle actif (`rights.call_queryset_for_user`) : la capitainerie, l'autorité et la direction voient tout le port parce qu'elles sont parties par défaut de chaque escale ; une agence ne voit que les siennes ; les brouillons n'apparaissent pas (l'agence en voit le nombre) |
| Composants | en-tête (*Escales de navires pétroliers*, nom du port, boutons *Annoncer une escale* pour AGE et *Toutes les escales*) ; **Plan des postes — 72 heures** (`build_plan`) : une ligne par poste ou zone actif du port (nature puis code) et une ligne *Pas encore attribué* ; fenêtre de −12 h à +60 h graduée toutes les 12 h (sous 720 px de large, trois repères seulement : début, milieu, fin), trait vertical à l'heure courante ; une barre par escale de ETB/ATB à ETD/ATD (de ETA/ATA pour une rade ou une zone STS ; 36 h par défaut sans fin connue) : pleine = réel, contour = estimé, verte = transfert en cours, ▲ = tâche escaladée ; un navire attendu à quai mais mouillé en rade est aussi dessiné en pointillé sur la première ligne de rade ; info-bulle = navire et statut, clic = fiche ; **Indicateurs — 90 derniers jours** (`reports.indicators`) : sept tuiles — attente moyenne en rade (h), occupation moyenne du poste (h), durée nette moyenne de transfert (h), part des temps morts à cause établie contradictoirement (%), tâches bloquantes faites à l'heure (%), délai moyen de décision des autorités (h), contestations ouvertes — info-bulle = escales sources ; **quatre colonnes** : *Attendus* (déclarée, acceptée, planifiée), *En rade / en approche / en déhalage*, *À quai / en opération* (à quai, en opération, opérations terminées), *Partis (24 h)*, chacune avec compteur, navire → fiche, référence, zone et poste, chip de statut, chip *Escaladée*, dernier temps connu (ETA, ATA, ATB ou ATD) ; **Vos prochaines tâches** : les 12 tâches en attente les plus proches, avec échéance, pour les rôles de la personne (échéance, escale → onglet Tâches, code et intitulé, rôle, chips d'alerte et *Bloquante*) ; lien *n escales en brouillon non déclarées* pour l'agence |
| Comportement | la zone `#board` est rechargée par HTMX toutes les 60 s (`hx-get` sur `/` ; avec l'en-tête `HX-Request` la vue répond le corps seul, `_dashboard_body.html`) ; sans JavaScript la page reste exacte à son chargement |
| Règles | les dossiers de sûreté ne sont jamais comptés ; chaque chiffre est recalculé à la demande à partir du registre (aucune table d'agrégats) ; une escale partie quitte les colonnes 24 h après son ATD |
| Variantes | direction (B01) et capitainerie (B02) : tout le port ; agence (B03) : ses escales, le bouton d'annonce et le compteur de brouillons |

*Capture d'écran : Tableau de bord — direction — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Tableau de bord — capitainerie — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Tableau de bord — agence — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Liste des escales — `/escales/`

|  |  |
| --- | --- |
| Accès | tout compte (menu *Escales*) ; page d'arrivée d'un compte sans tableau de bord |
| Objet | retrouver une escale par référence, navire ou IMO ; consulter les archives |
| Composants | en-tête (*Escales*, « Escales sur lesquelles votre organisation tient un rôle », bouton *Annoncer une escale* si AGE) ; formulaire de recherche en GET : champ `q` (navire, IMO ou référence, recherche « contient » sans distinction de casse), sélecteur `scope` (*Escales en cours* = brouillons, statuts actifs et escales parties ; *Toutes, archives incluses* = closes et annulées comprises), bouton *Filtrer* ; tableau `grid` : Référence (lien, monospace), Navire et IMO, Zone d'opération et poste attribué, ETA / ATA, ETD / ATD (suffixe *est.* pour une estimation), Statut (chip) ; tri par ETA décroissante, 300 lignes au plus |
| Règles | les brouillons ne sont montrés qu'à l'agence ; aucune escale d'une autre organisation n'est listée ni retrouvable par la recherche (règle 4) |
| États | vide : « Aucune escale. Annoncez la première… » pour l'agence, « Aucune escale n'implique votre organisation pour le moment » pour les autres |

*Capture d'écran : Liste des escales — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Liste des escales — recherche dans les archives — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Annonce d'escale — `/escales/nouvelle/`

|  |  |
| --- | --- |
| Accès | AGE seulement ; un autre rôle reçoit le message *Seule une agence maritime peut créer une escale* et revient à la liste |
| Objet | créer l'escale en brouillon avec sa **nature de cargaison** (1.5), ses gabarits, ses heures estimées et la **validité de l'annonce**, sa cargaison, les **documents attendus** et ses parties avec **l'accès** donné à chacune ; les tâches de toutes les parties sont instanciées aussitôt (`services.calls.create_call`) pour la nature de cargaison choisie, les parties sont notifiées à la déclaration ; pour un transbordement navire-navire, l'escale du navire partenaire est créée en même temps |
| Composants | huit groupes de champs (`data-announce`, module *annonce* de `app.js`). **Navire** : liste des navires du port (`vessel`, avec le type de navire) ou repli *Enregistrer un nouveau navire* (`new_imo` 7 chiffres, `new_name` mis en capitales, `new_flag`, **`new_kind`** type de navire (1.5 : pétrolier brut / produits / chimiquier, gazier, vraquier, porte-conteneurs, cargo divers, roulier, frigorifique, passagers, OSV, remorqueur, navire d'État, pêche, autre), `new_type` type en clair, `new_dwt`). **Cargaison** (1.5) : **nature de la cargaison** (boutons radio `cargo_kind` : vrac liquide, vrac sec, conteneurs, marchandises diverses, roulier, autre — *elle détermine les gabarits d'opération, les unités, les méthodes de mesure et la liste de contrôle de sécurité*), produit / nature, quantité déclarée, **unité** (`quantity_unit`, filtrée sur la nature : MT, m³ @15 °C, bbl, EVP, boîtes, mouvements, unités, m³ en vrac, passagers), durée d'opération prévue (h) et référence de lot / de réservation (`planned_pump_hours`, `batch_reference`, time sheet). **Où et quoi** : zone d'opération (boutons radio `kind` : quai / appontement, rade, bouée au large SPM / CBM, zone STS au large), poste ou zone demandé (`requested_berth`, facultatif), opérations (cases `operations` : les gabarits actifs du port **filtrés sur la nature de cargaison** — M1…M8 pour le vrac liquide, MB1 / MB2 pour le vrac sec, MC1 pour les conteneurs, MG1 pour les divers, MR1 pour le roulier, MX1 pour toute autre escale ; info-bulle = description), modules complémentaires (`modules`). **Transbordement navire-navire** (1.5 ; bloc `data-sts`, dévoilé par M3 ou la zone STS) : rôle de ce navire (`sts_role` : livre / reçoit la cargaison), puis le partenaire — escale déjà annoncée (`linked_call`, escales en cours de l'agence), **ou** navire enregistré (`partner_vessel`) avec son agence (`partner_agency` : *la mienne* ou une autre agence du port), **ou** navire nouveau (`partner_imo`, `partner_name`, `partner_flag`, `partner_kind`, `partner_dwt`) : l'escale du partenaire est créée aussitôt, sous son agence, avec le rôle inverse, et l'agence qui annonce y garde un accès d'agence associée. **Horaires et validité de l'annonce** (fuseau du port) : ETA obligatoire, ETB, début et fin estimés des opérations (`ets`, `etc`), ETD, **validité de l'annonce en jours** (`validity_days`, obligatoire ; préremplie avec le défaut du port, plafonnée à son maximum ; texte : *valable pendant cette période, conservée pour la facturation ; une escale pas encore à quai à son terme devient obsolète et doit être refaite ; une escale à quai n'est jamais interrompue, son dépassement est compté*). **Voyage** : numéro, dernier port, prochain port. **Documents attendus** (1.5) : la liste *Exigés par les gabarits* (lecture, filtrée sur les opérations cochées : code de tâche, intitulé, rôle), les cases *Documents facultatifs du catalogue du port* (`expected_documents` : tous les types non générés, avec leurs rôles émetteurs) et le tableau *Autres documents (liste ouverte)* (`custom_doc_label`, `custom_doc_role` parmi les rôles émetteurs, `custom_doc_hours` avant l'ETA ; *+ Ajouter un document*, ✕) — chacun devient une tâche de la partie qui l'émet. **Parties que vous invitez et leur accès** : la liste ouverte (`_party_rows.html`) — une ligne par partie : rôle (`party_role` : TER, INS, COM, PRE, SVC et **AGE** pour une agence associée (1.5)), organisation enregistrée (`party_org`, filtrée sur le rôle) ou *— nouvelle organisation —* (nom, nature suggérée ou libre, courriel, téléphone), **accès au dossier** (`party_access` : accès complet, lecture seule, ou un accès partiel prédéfini — tâches et documents ; suivi ; mesures et documents ; demandes et tâches ; opérations) ; *+ Ajouter une partie*, ✕ ; sans JavaScript, toutes les colonnes restent visibles et saisissables, aucune case n'est masquée |
| Le formulaire s'adapte à l'opération (1.6) | **Questions propres à chaque modèle** : un bloc par modèle d'opération ou module qui pose des questions (`fieldset[data-intake="<code>"]`, *M4 Soutage — ce que le port demande pour cette opération*), **caché tant que le modèle n'est pas coché** et dévoilé par la case (`app.js`) — grade, quantité et mode de livraison des soutes ; volume et méthode des eaux de ballast ; nature et quantité des résidus, dégazage ; nature des travaux, point chaud, immobilisation ; relevants et débarquants ; débit, pression et collecteur d'un déchargement ; état des citernes et base du connaissement d'un chargement ; fenêtre, POAC et configuration d'un STS ; objet, durée, états de chargement et défenses d'un accostage à couple ; cales, navire gréé, groupe IMSBC, cadence du vrac sec ; mouvements, reefers, DG, hors gabarit des conteneurs ; colis, pièce la plus lourde, projet des divers ; unités, engins lourds, rampe du roulier ; description de toute autre escale — chaque question avec son aide ; une question obligatoire (\*) ne lie que tant que son bloc est visible. **Accostage à couple** (bloc `data-double-banking`, dévoilé par le module M9) : position de ce navire (*vient à couple du navire à quai — extérieur* / *est à quai et reçoit l'autre — intérieur*, `db_position`), puis l'autre navire — **une escale du port** (`db_partner_call` : navire, référence, agence, poste, ETB — de toute agence, comme la conférence de placement les montre), **ou** un navire enregistré sans escale (`db_partner_vessel`), **ou** un navire nouveau (*Ou enregistrer l'autre navire* : `db_imo`, `db_name`, `db_flag`, `db_kind`, `db_dwt`), et l'**agence de l'autre navire** (`db_partner_agency`, *— la mienne —* ou une autre agence du port, pour un navire sans escale ; repli *Son agence n'est pas dans la liste* : `db_agency_name`, `db_agency_email` — même repli dans le bloc du transbordement, `partner_agency_name`, `partner_agency_email`). **Une escale choisie désactive les champs navire et agence** du bloc (grisés, bord pointillé : elle a déjà les siens). **Refus** : le formulaire refusé revient tel que saisi, le motif en tête, rien n'ayant été enregistré. **Occupation du poste** : sous le poste demandé, un fragment rechargé à chaque changement du poste ou des heures (`hx-get /escales/nouvelle/occupation/`) dit qui tient ou attend ce poste sur la fenêtre demandée (navire, référence, agence, état, à quai depuis / ETB, ETD — encadré `notice warn`) et propose un autre poste, d'autres heures ou un accostage à couple ; ou *aucune autre escale ne tient ni n'attend ce poste* |
| Parties proposées et compatibilité du poste (1.6) | sous les parties, **les parties qu'appellent les opérations cochées** (terminal, inspecteur, réceptionnaire, prestataire STS, soutier, manutentionnaire, draft surveyor, société de pointage, fournisseur de défenses…), chacune avec son rôle et sa raison, et un bouton *Ajouter* qui crée la ligne avec le rôle et la nature préremplis ; sous le poste demandé, avec l'occupation du poste, **le navire au regard des limites d'acceptation du poste** (✓ / ✗ / ! par ligne et l'avis), lu dès qu'un navire est choisi ou qu'un DWT est saisi, et l'avertissement d'un poste qui ne reçoit pas la nature de cargaison choisie |
| Transbordement : le partenaire d'une autre agence (1.6) | le bloc *Transbordement navire-navire : les deux navires* (dévoilé par M3 ou la zone STS) offre l'escale partenaire en deux groupes — *Mes escales* et *Escales du port — autres agences (conférence de placement)* —, ou un navire sans escale et son agence ; une escale d'une autre agence est seulement nommée (message *… relève d'une autre agence : elle en est avertie, et rien de son dossier n'est lu par ce lien tant que la capitainerie n'a pas autorisé la zone et la fenêtre STS*) |
| Actions | *Créer l'escale en brouillon* (POST) → message « Escale \<réf> créée en brouillon : renseignez les données du navire, puis déclarez-la » et redirection vers la fiche ; *Annuler* → liste ; (1.6) message *Liée à \<réf> pour l'accostage à couple : l'accord exprès du navire intérieur est requis…* ou *\<réf> relève d'une autre agence : elle en est avertie, et les deux dossiers se montreront l'un l'autre dès que la capitainerie aura autorisé l'accostage à couple*, ou *L'escale du navire partenaire \<réf> a été créée et reliée* ; avertissement *\<poste> est tenu ou attendu sur la même fenêtre par …* quand le poste demandé est pris sans M9 |
| Règles | référence `<PORT>-<année>-<numéro sur 4 chiffres>` (compteur annuel du port) ; le module MA2 est ajouté de lui-même pour une bouée, MA3 pour une rade ou une zone STS ; les gabarits sont pris à leur version publiée et la combinaison zone / opérations / modules **et nature de cargaison** est contrôlée (`_check_templates` : *Le gabarit MB1 ne s'applique pas à cette nature de cargaison*) ; les tâches du socle commun réservées à une nature (M0:29, M0:31 — vrac liquide ; M0:31b — quai, hors liquide) ne sont instanciées que pour elle ; la validité est un entier entre 1 et le maximum du port, `valid_until` = création + validité ; un STS exige un rôle (livre / reçoit) et un partenaire, l'agence du partenaire doit être une agence du port ; l'étape 1 de l'escale est créée avec la zone et les opérations demandées ; parties automatiques : l'agence (AGE) puis les parties par défaut du port (capitainerie, autorité portuaire, douanes-immigration-santé, sûreté, services nautiques…) ; une organisation nouvelle est créée dans le port avec le seul rôle donné, sa nature normalisée (`normalize_kind` : un libellé connu en FR ou EN devient son code, un libellé libre est conservé tel quel), son courriel en minuscules, et l'acte `organization.created` est inscrit au journal du port (visible CAP, APO, DIR, AGE) ; un nom déjà enregistré (sans distinction de casse) est réutilisé s'il porte le rôle, refusé sinon (*… est enregistrée dans le port sans le rôle … : demandez à l'administrateur du port*), refusé aussi s'il est inactif ; une ligne *nouvelle organisation* sans nom est refusée (*Nommez l'organisation que vous invitez*) ; une ligne sans organisation ni nom est ignorée ; l'agence n'invite que TER, INS, COM, PRE et SVC — une autorité nouvelle est invitée par la capitainerie depuis l'onglet Parties ; une partie sans compte reçoit son propre accès par courriel à la déclaration (lien à remettre par QR ou impression si elle n'a pas de courriel) |
| États | toute erreur revient sur le formulaire avec les valeurs saisies — les réponses aux questions des modèles comprises : navire absent (*Choisissez un navire ou enregistrez-en un nouveau*), poste incompatible avec la zone, gabarit hors de la nature de cargaison, validité hors bornes, escale partenaire d'une autre agence (*la capitainerie relie les escales de deux agences*), rôle STS manquant, organisation sans nom ou sans le rôle, accès partiel sans onglet ; (1.6) question obligatoire d'un modèle coché sans réponse (*M4 — Quantité totale (t) est obligatoire pour cette opération*), réponse mal typée, accostage à couple sans autre navire |

*Capture d'écran : Annonce d'escale — un terminal enregistré, un laboratoire et un avitailleur nouveaux — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran (1.6) : Annonce adaptée à l'opération — bloc de l'accostage à couple (navire à quai désigné parmi les escales de la conférence), questions du modèle, occupation du poste — voir le catalogue des écrans.*

*Capture d'écran (1.5) : Annonce d'une escale de vrac sec — nature de cargaison, gabarits filtrés, validité, documents attendus, agence associée en accès partiel — voir le catalogue des écrans.*

### Conférence de placement — tableau des escales du port — `/escales/port/` (1.4, refondu 1.5)

|  |  |
| --- | --- |
| Accès | tout compte du port dont un rôle figure parmi les lecteurs `CALL_BOARD` (défaut : tous sauf NAV) ; un titulaire de lien n'y accède pas ; un autre port n'y voit rien ; l'accès est journalisé (`view board`) |
| Objet | la consultation de **toutes les escales déclarées** du port — par les agences, les autres parties du port et les parties intéressées — dans la présentation de la **conférence de placement** des ports (1.5) : qui est à quai, en rade, attendu, parti, avec la nature de la cargaison et le tonnage, les formulaires FAL et le manifeste déposés ; **sans rien d'opérationnel** sur l'escale d'une autre agence |
| Composants | en-tête (titre, texte d'objet, boutons *Plan d'occupation des postes*, *Télécharger (CSV)*, *Mes escales*) ; quatre sections dans l'ordre des conférences de placement — **À quai** (à quai, en opération, opérations terminées), **En rade** (en approche sans arrivée enregistrée → attendus ; arrivés, au mouillage, en déhalage), **Attendus** (déclarée, acceptée, planifiée), **Partis (24 h)** (parties ou closes depuis moins de 24 h à l'ATD) — avec le compte de chacune ; colonnes : poste / zone (code ou nature), navire (nom en gras — **lien seulement si l'organisation tient un rôle** sur l'escale, sinon mention *consultation seule* ; OMI, pavillon, type de navire ; *STS ↔ partenaire*), n° escale (toujours affiché), consignataire, **nature de la cargaison** (produit ou nature, codes des opérations) et **tonnage** (quantité et unité, ou durée prévue) **quand le port les montre** (`Port.board_shows_cargo`, vrai par défaut comme sur la conférence de placement ; décoché : les deux colonnes disparaissent), ETA, **FAL** (formulaires FAL ou preuve de dépôt présents : oui / non), **Manifeste** (manifeste ou déclaration de cargaison : oui / non), arrivée rade (ATA), ETB / ATB, ETD / ATD (suffixe *est.*), chip de statut ; pied : nombre d'escales, rappel du fuseau |
| Jamais affiché | parties, tâches, demandes, documents, mesures, journal, échanges d'une autre agence : rien d'opérationnel (`board.rows` ne produit pas ces champs) ; la nature de la cargaison et le tonnage ne sont montrés que si le port le décide |
| CSV | `?format=csv` : les mêmes lignes (section, poste, navire, OMI, n° escale, consignataire, cargaison, tonnage, ETA, FAL, manifeste, ATA, ETB, ETD, état) en UTF-8, nom `conference-placement-<PORT>-<date>.csv` |
| API | `GET /api/v1/board/` : les mêmes champs (`reference` toujours donnée, `party: false` pour une escale où l'organisation n'a pas de rôle ; `vessel_kind`, `cargo`, `quantity` (nuls quand le port ne les montre pas), `fal_filed`, `manifest_filed`, `sts_partner` ; `shows_cargo` en tête) |
| Règles | le paramétrage `CALL_BOARD` peut restreindre le tableau (par exemple aux autorités) : les autres rôles reçoivent *introuvable* ; une escale archivée, annulée, rejetée ou obsolète n'y figure pas ; un brouillon non plus |

*Capture d'écran : Conférence de placement — vue d'une agence — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Plan d'occupation des postes — `/escales/port/occupation/` (1.5)

|  |  |
| --- | --- |
| Accès | les mêmes lecteurs que la conférence de placement (`CALL_BOARD`) ; journalisé (`view board_occupation`) |
| Objet | le plan d'occupation des postes sur une période, comme les feuilles d'occupation des terminaux : une ligne par escale et par poste ou zone, avec l'opération, le mandant, le produit et la quantité (quand le port les montre), ETA / ETB / ETD et l'état — *opération terminée*, *opérations en cours*, *navire attendu* |
| Composants | en-tête (boutons *Conférence de placement*, *Télécharger (CSV)*) ; formulaire *Du / Au* (`start`, `end`, dates ; défaut : de la veille à J + 14) ; tableau `conference` : poste / zone, n° escale, navire (lien si l'organisation tient un rôle), opération (codes des gabarits), consignataire, mandant (armateur / affréteur / réceptionnaire de l'escale), produit, quantité, ETA, ETB, ETD (suffixe *est.*), état (chip) ; lignes teintées par état (`occ-completed`, `occ-ongoing`, `occ-expected`) ; *Aucune escale sur cette période* |
| CSV | `?start=&end=&format=csv` : poste, n° escale, navire, opérations, consignataire, mandant, produit, quantité, ETA, ETB, ETD, état |
| API | `GET /api/v1/board/occupation/?start=&end=` : les mêmes lignes (`results`, `shows_cargo`) |
| Règles | une escale entre dans la période si sa fenêtre (ATA ou ETA → ATD ou ETD) la chevauche ; même cloisonnement que la conférence : rien d'opérationnel sur l'escale d'une autre agence ; obsolètes, annulées, rejetées et brouillons exclus |

*Capture d'écran : Plan d'occupation des postes — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

## 8.4 Fiche d'escale : en-tête, frise de passage, onglets Aperçu et Tâches

### La fiche — `/escales/<id>/?tab=<onglet>`

|  |  |
| --- | --- |
| Accès | un compte dont l'organisation tient un rôle actif sur l'escale, ou le titulaire d'un lien de cette escale (`account_or_master`) ; toute autre personne reçoit 404 ; un brouillon n'est visible que de l'agence et du capitaine |
| Objet | la page unique de l'escale : tout ce qui la concerne, pour chaque partie selon ses droits ; chaque ouverture d'onglet est inscrite au journal des accès (`view`, détail = onglet) |
| En-tête (`callhead`) | référence et numéro de voyage ; nom du navire ; IMO, pavillon, type, agence, poste attribué (code et nom) ou zone demandée ; **nature de la cargaison**, produit et quantité avec son unité (vue complète seulement) ; ligne **Annonce valable jusqu'au …** (1.5 ; *obsolète* ou *dépassée* en gras et en rouge le cas échéant) ; chip **Accès partiel : onglets** ou **Lecture seule** — *donné par l'agent principal* — pour une partie dont l'accès est restreint (1.5) ; chip de statut ; codes des gabarits appliqués ; lien *Partenaire : \<navire>* quand l'escale est reliée ; boutons *Appli terrain*, *Rapport des faits* (vue complète), *Formulaires*, *Export* (COM, DIR) |
| Frise de passage (`build_strip`) | de l'arrivée (ATA ou ETA) au départ (ATD, ETD, sinon T1 + 6 h, sinon arrivée + 48 h) ; segments *attente* (ATA → ATB), *à quai* (ATB → T0 et T1 → ATD), *transfert* (T0 → T1), *interruption* (hachuré, un segment par arrêt déclaré avec sa cause), *à venir* ; repères ATA, NOR, ATB, T0, T1, ATD (ou leur estimation, suffixe *est.*) espacés d'au moins 7 % ; trait *maintenant* ; légende ; masquée pour un prestataire seul |
| Ancrages (`dl.anchors`) | six repères : Arrivée / ETA, NOR, Amarré / ETB, T0, T1, Départ / ETD — une estimation est grisée, un temps manquant vaut — |
| Onglets | Aperçu, Tâches (compteur des tâches en attente), Jalons, Demandes, Documents, Mesures, Contestations (compteur des contestations ouvertes), Échanges, Journal, Parties ; un prestataire seul (PRE) ne voit que Aperçu, Tâches, Jalons, Demandes, Documents, Échanges (`can_see_full_call`) ; **une partie en accès partiel ne voit que les onglets que l'agent principal lui a donnés** (1.5, `rights.access_of`) et un onglet hors de son accès la ramène au premier onglet permis ; une partie en lecture seule voit tous ses onglets mais **aucun bouton d'action** (`_strip_acts`) ; le capitaine et une partie convoquée par lien ont les mêmes onglets que leur rôle ; l'onglet courant porte `aria-current` ; un onglet inconnu ramène à Aperçu |
| Refus | un refus de point d'arrêt rencontré par une action s'affiche en tête de la fiche (`_refusal.html`) après la redirection, une seule fois (`pop_refusal`) |
| Assistance | quand l'assistance EF-17 est activée pour le port et le rôle, `apps.ai.views.tab_context` ajoute à l'onglet des propositions marquées comme telles (revue assistée, remarques préremplies) — jamais une écriture au registre |

### Onglet Aperçu — `?tab=apercu`

|  |  |
| --- | --- |
| Colonne principale | **Feux verts** (1.5 ; `#feux-verts` ; toute partie de l'escale) : une carte par feu vert du socle commun — **Capitainerie** (M0:09, donné par la décision sur la demande *Feu vert* : bouton *Par sa demande*), **Sûreté et base navale** (M0:09b), **Terminal** (M0:09c, escales à quai), **Mandant — armateur / affréteur** (M0:09d) — avec son état (*donné* par qui et quand, *attendu* avec l'échéance, *refusé*, *sans objet*) et, pour la partie qui le détient, *Donner le feu vert* (`task_complete` avec note facultative) et *Retirer* (`green_withdraw`, motif obligatoire, confirmation : *les opérations qu'il autorise sont retenues jusqu'à ce qu'il soit redonné*) ; **Avant la déclaration** (1.4 ; brouillon, AGE et CAP ; `#declaration`) : pour chaque élément que la déclaration attend (M0:02, M0:03, M0:05) la tâche, les organisations qui en répondent avec leur moyen d'agir (chips), la dernière relance, et les boutons *Fournir le document* / *Confirmer dans les tâches* (qui peut agir), *Remettre son accès au capitaine* (navire sans accès valide) ou *Relancer* (`remind`) ; chip verte *Tout est là : l'escale peut être déclarée* quand rien ne manque ; **Liste de contrôle navire/terre** (1.4 ; lecteurs ; NAV et TER) : état (*en cours de renseignement* / *signée par les deux parties* avec l'heure), progression bord et terre (points cochés, ✓ signé), accords écrits, prochaine vérification répétée, lien *Ouvrir la liste de contrôle* ; **Ce que la plateforme refusera — et pourquoi** (vue complète) : huit transitions — Déclaration, Feu vert, Attribution du poste, Autorisation de mouvement, Accostage, Début du transfert, Autorisation de départ, Clôture — évaluées à l'instant par `holdpoints.evaluate` : chip *Ouverte* ou *Bloqué* avec la liste des tâches bloquantes manquantes (code, intitulé, rôle responsable) et des raisons (autorisation expirée, contestation ouverte, mesure incomplète…) ; **Revue assistée** (si activée) : bouton *Revoir l'escale avec l'assistant*, constats de règles et constats de l'assistant avec gravité, bouton *Signaler comme alerte* (confirmation) ; **Vos tâches ouvertes sur cette escale** : jusqu'à 8 tâches en attente des rôles de la personne (code, intitulé, nature, délai, échéance, chips d'alerte et *Bloquante*), lien *Toutes vos tâches* → onglet Tâches filtré ; **Notice of readiness** quand elle a été remise : date, émetteur, état par rôle (contresignée, en attente, contestée, tacite) ; **Étapes de l'escale** (vue complète) : une ligne par étape (ordre, zone et poste, opérations, fenêtre prévue, amarré, quitté, état *courante* / *planifiée* / *faite* / *annulée* avec motif) |
| Liens entre escales (1.6) | **Transbordement** (`#transbordement`) : rôle de ce navire, navire partenaire, sa référence, son rôle et son agence ; pastille *lien à confirmer par l'autorisation de zone et de fenêtre STS de la capitainerie* tant que le lien n'est pas confirmé (`link_confirmed`) ; **Accostage à couple** (`#accostage-a-couple`) : position, autre navire, même pastille pour l'autorisation d'accostage à couple ; **Autres navires désignant cette escale** (`#navires-lies`) : les escales qui nomment celle-ci — navires-filles d'un navire-mère, navires annoncés à couple —, avec agence, rôle ou position, état et ETA ; dans l'en-tête, le partenaire n'est un lien que si son dossier est ouvert à l'utilisateur |
| Colonne latérale | **Validité de l'annonce** (1.5 ; `#validite`) : *Annoncée pour n jours — jusqu'au … UTC*, *Reste …* ou chip *obsolète* (depuis le …) ou *dépassée* (n h — *comptée pour la facturation*), *Temps au port*, *Annonce refaite à partir de \<réf>* ou *Refaite sous le numéro \<réf>* (lien), bouton **Refaire l'annonce** (`renew`, agent principal d'une escale obsolète, annulée ou rejetée, confirmation : *une nouvelle escale en brouillon est créée avec les mêmes navire, opérations, cargaison et parties*) ; **Transbordement navire-navire** (1.5 ; escale STS reliée) : rôle de ce navire (livre / reçoit), navire partenaire et son escale ; **Accostage à couple** (1.6 ; `#accostage-a-couple` ; escale liée OUTER / INNER) : position de ce navire (*extérieur — vient à couple du navire à quai* / *intérieur — à quai, reçoit l'autre navire*), autre navire, sa référence et son agence, chip *lien à confirmer par l'autorisation d'accostage à couple de la capitainerie* tant que l'autre escale (d'une autre agence) ne renvoie pas le lien, rappel des règles (accord exprès du navire intérieur, études du terminal) ; **Déclaré à l'annonce** (1.6 ; `#declare-a-l-annonce` ; quand l'agence a répondu aux questions d'au moins un modèle) : par modèle (code, nom), les questions et les réponses telles que déclarées (`dl.facts`), avec la mention que les demandes de ces opérations en partent préremplies ; **Agence** (AGE ; mention *— agence associée* pour une co-agence, qui ne voit alors que la phrase *L'agent principal déclare, révise, annule et clôture l'escale ; vous agissez dans l'accès qu'il vous a donné*) : *Déclarer l'escale* (brouillon ; confirmation ; exige M0:02, M0:03, M0:05 ; **agent principal seulement**), *Réviser les heures* (ETA, ETB, début et fin des opérations, ETD, motif → échéances recalculées), *Produire le rapport des faits* (opérations terminées ou navire parti ; remarques de l'agence, préremplissage par l'assistant signalé par une étiquette et un champ `remarks_assisted`), *Demander la clôture* (navire parti), *Annuler l'escale* (brouillon à planifiée ; motif ; confirmation), *Relier une escale partenaire* (référence, lien STS / extérieur / intérieur) ; **Capitainerie** (CAP) : *Clore l'escale* (navire parti ; refusé tant qu'une contestation est ouverte ou que le rapport des faits n'est pas signé), *Archiver* (escale close) ; **Parties** (vue complète) : une ligne par organisation avec ses chips de rôle ; **Dépôt confidentiel de sûreté** (AGE, NAV, SUR, CAP, escale non close) : nature (gardes armés, escorte, plan de sûreté, incident, autre), nombre de gardes, société, embarquement, débarquement, escorte, détails → espace sûreté chiffré, rien dans la fiche ni le journal |
| Actions (`POST /escales/<id>/action/…`) | `declare`, `estimates`, `statement`, `close_request`, `cancel`, `link`, `close`, `archive`, `stage_add`, `stage_cancel`, `secure_deposit`, `remind` (1.4), `renew`, `green_withdraw`, `task_complete` d'un feu vert (1.5) ; assistance : `ai:review`, `ai:raise_alert`, `ai:remarks` |
| Règles | *Planifier l'étape suivante* (AGE, CAP ; escale ni close ni partie) crée aussitôt les tâches des nouvelles opérations pour toutes les parties ; quitter l'étape courante est un déhalage enregistré par les services nautiques sous autorisation de mouvement en vigueur ; une étape planifiée s'annule avec motif |
| Variantes | téléphone (C02) : colonnes empilées, frise et ancrages conservés ; anglais, port de Freetown (C03) : mêmes écrans, libellés EN, fuseau et références SLFNA ; plusieurs étapes (C06) ; escale déclarée (C07) ; escale close (C08) ; escale acceptée puis planifiée (C09) |

*Capture d'écran : Aperçu — escale en opération, vue de l'agence — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Aperçu — téléphone — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Aperçu — en anglais, port de Freetown — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Aperçu — escale en plusieurs étapes — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Aperçu — escale déclarée — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Aperçu — escale close — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Aperçu — escale acceptée et planifiée — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran (1.5) : Aperçu — panneau des feux verts, validité de l'annonce, transbordement navire-navire — voir le catalogue des écrans.*

*Capture d'écran (1.5) : Aperçu — escale obsolète et bouton « Refaire l'annonce » — voir le catalogue des écrans.*

### Onglet Tâches — `?tab=taches` et `?tab=taches&mine=1`

|  |  |
| --- | --- |
| Objet | la liste de contrôle vivante de l'escale : chaque tâche instanciée des gabarits, par gabarit, avec son rôle, son échéance, son état et l'action qui la fait avancer |
| Visibilité (`rights.visible_tasks`) | l'agence et la capitainerie voient toutes les tâches ; un autre rôle voit les tâches de ses rôles, celles qu'il cosigne et les tâches *ANY* ; un prestataire seul ne voit que les siennes ; lien *Seulement mes tâches* / *Toutes les tâches que je peux voir* |
| Composants | un tableau par gabarit (ligne de section = code du gabarit, *Ad hoc* pour les tâches ajoutées) : # (numéro M0:12), tâche (intitulé, section, motif de non-application, note d'exécution ; chip *feu vert* ; chip *demandé à l'annonce* pour un document attendu), rôle (chip, cosignataires, *signature conjointe — signé : …*), échéance (heure et règle de délai, ex. *ETA − 24 h*), état (chip *À faire* / *Faite* / *Non applicable* + alerte *Bientôt due* / *En retard* / *Escaladée* + *Bloquante*), action ; bandeau *Votre accès à cette escale ne permet pas d'agir sur les tâches* pour une partie sans droit d'agir (1.5) |
| Actions | **chaque tâche de la personne s'exécute sur sa ligne** (1.5, `_task_execute.html`, `_execution`) : une tâche documentaire déplie *Fournir le document* : les formulaires qui y répondent, à remplir en ligne (1.8, *Remplissez-le ici, puis soumettez et signez*), le dépôt d'un fichier (fichier et titre, type imposé par la tâche) quand le rôle émet ce type — jamais pour un type généré —, et, pour le rapport des faits, *Générer le rapport des faits* (agence) ; un rôle de la tâche qui n'émet pas ce document lit *Fourni par X* et, s'il le signe, *Vous le signez une fois déposé* avec *Signer la version N*, sinon, s'il est co-rôle de la tâche, *Vous contresignez la tâche une fois faite* — une partie qui voit une tâche ouverte à toutes (`ANY`) sans en être co-rôle lit seulement *Fourni par X* (1.8) ; une tâche de demande déplie *Déposer la demande* (les champs du type de demande, générés de son schéma ; `request_create`) ; une tâche de décision déplie *Décider — \<réf>* pour chaque demande en attente (décision, conditions, motif ; `request_decide` ; *Poste, validité et autres détails : dans l'onglet Demandes*) ou *aucune demande à décider pour l'instant* — pour l'exécutant d'un ordre de service (services nautiques), *Exécutée par les ordres qui vous sont adressés* avec un lien par ordre ouvert (1.8) ; un rôle qui ne dépose ni ne décide la demande lit *Exécutée par X* (et, s'il est co-rôle de la tâche, *— vous contresignez la tâche une fois faite*) (1.8) ; une tâche de jalon déplie *Enregistrer le jalon* (type parmi ceux de la tâche, heure UTC, note ; `milestone`) — un rôle qui ne l'enregistre pas lit *Enregistré par X* et, s'il en est contresignataire, *vous contresignez le jalon dans l'onglet des jalons* (sinon, s'il est co-rôle de la tâche, *vous contresignez la tâche une fois faite*) ; une tâche de confirmation offre *Marquer faite* ou *Décider* (`task_complete`, note facultative ; natures C, R, D ; au rôle de la tâche, et à ses co-rôles pour une confirmation C seulement — comme `tasks.complete_task` ; jamais pour COM) ; le feu vert du mandant offre *Donner le feu vert* (bloc des feux verts) ; *Signer* (`task_sign`, signature conjointe, un rôle à la fois, jamais COM ; pas pour une tâche conjointe liée à un jalon — la reconnaissance de la NOR, M0:24, se fait en contresignant le jalon) ; un co-rôle d'une tâche qu'il n'exécute pas lit *Exécutée par X — vous contresignez la tâche une fois faite* ; sur une tâche **faite**, non conjointe, un co-rôle autre que celui qui l'a faite et qui n'a pas encore répondu déplie **Contresigner** (`task_countersign`, commentaire facultatif ; *Contester* avec commentaire, confirmation, ouvre un différend avec le rôle qui l'a faite) — l'état affiche *contresignée par : …* et *contestée par : …* (1.8) ; *Non applicable* (`task_na`, motif obligatoire et tracé, rôles autorisés par `na_roles`, escale non close) ; *Ajouter une tâche ad hoc* (AGE, CAP ; `task_adhoc` : intitulés FR et EN, rôle, ancrage ETA/ETB/ATB/T0/T1/ATD et décalage en heures ; explicitement marquée, jamais bloquante) ; les liens *Dans l'onglet Jalons* / *Dans l'onglet Documents* restent pour les cas que la ligne ne couvre pas |
| Règles | les tâches sont affectées à des rôles, jamais à des personnes ; une tâche bloquante ne peut venir que des gabarits du port ; une tâche liée à une demande, un jalon ou un document n'est close que par cet objet (la ligne le propose, l'onglet de l'objet reste accessible) ; chaque signature, exécution ou non-application est un acte du journal ; une partie en lecture seule ou dont l'accès partiel exclut les tâches ne se voit proposer aucun acte (le serveur refuse de toute façon, `ACTION_SCOPES`) |
| Variantes | capitainerie (C04) : toutes les tâches ; terminal (C05) : ses tâches et celles qu'il cosigne, formulaires d'action dépliés |

*Capture d'écran : Tâches — vue de la capitainerie — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Tâches — vue du terminal, formulaires d'action dépliés — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

## 8.5 Onglets Jalons, Demandes et Documents

### Onglet Jalons — `?tab=jalons`

|  |  |
| --- | --- |
| Objet | la chronologie contradictoire de l'escale : un émetteur par jalon, les autres parties contresignent ou contestent ; le silence devient une contresignature tacite après le délai du port, jamais un accord |
| Visibilité (`rights.visible_milestones`) | toutes les parties voient tous les jalons ; un prestataire seul ne voit que les siens et, s'il parle pour la terre, ceux qu'il doit contresigner |
| Colonne principale | tableau : heure déclarée (et heure système `sys.` d'enregistrement), jalon (libellé du type, cause et motif d'une interruption, note, chips *saisie différée*, *rectification*, *saisie concurrente — contestation ouverte*, *enregistré par la plateforme*), émetteur (nom, organisation, rôle), contresignatures (une chip par rôle attendu : *contresigné* / *en attente* / *contesté* / *tacite*), actions |
| Actions | *Contresigner* (`countersign`, pour un rôle attendu dont l'état est *en attente*) ; *Contester* (`countersign` avec `contest=1`, motif obligatoire ; rôles contestataires du type ou `*`, jamais l'émetteur) ; **Enregistrer un jalon** (colonne latérale, `milestone`) : type (les types actifs du port que le rôle émet ; les jalons d'origine ATA/NOR/ATB… pour les rôles d'origine sauf COM ; un type gardé par un point d'arrêt porte `data-hold`), heure déclarée (heure du port, préremplie à maintenant), cause d'interruption (liste fermée du port ; le motif libre devient obligatoire pour *Autre*), interruption que ce jalon termine (quand des arrêts sont ouverts), note, case *Ressaisie depuis la procédure papier* (marquée différée) ; bouton *Ouvrir l'appli terrain* |
| Règles | un terminal ou un prestataire qui ne parle pas pour la terre ne contresigne ni ne conteste en son nom (`speaks_for_shore`) ; un jalon gardé par un point d'arrêt est refusé avec la tâche manquante nommée et le refus reste au journal ; deux heures déclarées par deux parties pour le même jalon = saisie concurrente et contestation ouverte d'office ; un jalon ne se corrige pas : une rectification est un nouveau jalon lié à l'ancien |

*Capture d'écran : Jalons — vue du terminal — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Onglet Demandes — `?tab=demandes` et `?tab=demandes&type=<code>`

|  |  |
| --- | --- |
| Objet | les demandes et autorisations de l'escale : le rôle demandeur ne décide jamais ; chaque approbation produit une autorisation avec une validité et un code de vérification public |
| Visibilité (`rights.visible_requests`) | selon la confidentialité de la demande : N1 = toutes les parties sauf INS et PRE ; N2 = AGE, CAP, DIR ; N3 = personne d'autre — plus, toujours, le demandeur, les rôles décideurs et l'exécutant du type ; une demande de contrôle d'acceptabilité (vetting) est aussi visible de l'armateur ; INS n'a aucun droit sur les demandes ; un prestataire ne voit que ses demandes et les ordres de service qu'il exécute |
| Colonne principale | une carte par demande : type, référence, niveau de confidentialité, demandeur et date de soumission, rôles qui décident, rôle qui exécute et prestataire désigné ; chip d'état (*Créée*, *Soumise*, *En instruction*, *Complément demandé*, *Approuvée*, *Approuvée sous conditions*, *Refusée*, *Planifiée*, *Exécutée*, *Annulée*, *Expirée*) ; les champs saisis (`dl.facts`, selon le schéma du type) ; la décision (rôle, date, conditions, motif — le motif d'un refus de vetting n'est montré qu'à l'agence, à l'armateur et au service instructeur) ; l'autorisation (numéro, état calculé à l'affichage *valide* / *expirée* / *annulée* / *pas encore en vigueur*, valide jusqu'au, poste, code de vérification → `/verifier/<code>/`) |
| Actions | *Décider* (`request_decide`, rôles décideurs du type, jamais le demandeur ; confirmation *Cette décision engage le port* ; décision Approuver / Approuver sous conditions / Demander un complément / Refuser ; poste ou zone attribué pour un type qui attribue un poste ; effet et validité (défaut = heures de validité du type) ; conditions ; motif obligatoire pour un refus ou un complément ; **second facteur exigé** : sans session forte, le lien le dit et la décision est renvoyée vers la vérification) ; *Prendre en instruction* (`request_review`) ; *Confirmer la prestation* (`request_schedule` : heure prévue ; `request_execute` : réalisée) pour le rôle exécutant ; *Nommer le prestataire* (`request_provider`, demandeur, quand plusieurs prestataires tiennent le rôle) ; *Soumettre à nouveau* (`request_submit`, après un complément) ; *Annuler* (`request_cancel`, motif) ; **Nouvelle demande** (colonne latérale) : liste des types que le rôle peut demander (`data-autosubmit`, bouton *Choisir* sans JavaScript) puis le formulaire du type (`request_create`) généré de son `form_schema` (`_schema_fields.html`, partagé avec l'annonce et l'exécution en ligne) — champs texte, zone de texte, liste, date-heure, nombre, case à cocher, obligatoires marqués \* — **prérempli de ce que l'annonce a déclaré** (1.6 : étiquette *prérempli depuis l'annonce — à vérifier avant d'envoyer* ; mêmes clés que la fiche du modèle ; navire partenaire ou navire intérieur ajoutés par le registre), et le prestataire à désigner quand plusieurs tiennent le rôle |
| Règles | une tâche liée à une demande se clos par la décision ; l'autorisation est l'acte écrit : numéro, validité, conditions, code public ; une autorisation expirée ne vaut plus pour les points d'arrêt (ex. accostage sous autorisation de mouvement échue) ; chaque décision est journalisée avec son rôle et sa session vérifiée |
| Variantes | décideur (D02) : formulaires de décision ; demandeur (D03) : ses demandes, annulation et nouvelle demande ; formulaire d'un type (D04) : `?type=BERTH`, demande de poste |

*Capture d'écran : Demandes — vue du décideur (capitainerie) — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Demandes — vue du demandeur (agence) — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Demandes — formulaire d'un type de demande — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Onglet Documents — `?tab=documents`

|  |  |
| --- | --- |
| Objet | les pièces de l'escale : fournies par les parties ou émises par la plateforme (formulaires standards) ; chaque fichier a son empreinte SHA-256 ; un document signé est figé — un changement crée une nouvelle version, l'ancienne reste lisible |
| Visibilité (`rights.visible_documents`) | l'émetteur voit toujours sa pièce ; N1 = tout rôle lecteur de documents ; N2 = AGE, CAP, DIR, COM, les signataires requis et l'audience du type ; N3 = l'émetteur et le rôle contrepartie ; un prestataire seul ne voit que ce qu'il a émis |
| Colonne principale | tableau : document (titre → ouverture en ligne, version `vN`, niveau, type, nom du fichier d'origine, empreinte abrégée avec l'empreinte complète en info-bulle, chip *saisie différée*), émetteur (nom, organisation, rôle, date), état (*Émis*, *Signé*, *Remplacé*, *Annulé*), signatures (✓ signataire et rôle ; *requis : …*), actions |
| Colonne latérale (1.5) | **Documents attendus** : les documents demandés à l'annonce ou depuis (`requested_at_creation`) avec leur rôle, leur échéance et leur état ; *Aucun document demandé au-delà des gabarits* ; formulaire **Demander d'autres documents** (AGE, CAP ; `documents_request` : cases des types du catalogue, ligne *Autre document* libre avec son rôle et son délai) — chacun devient une tâche non bloquante de la partie qui l'émet, notifiée |
| Actions | *Télécharger* (`/escales/<id>/documents/<id>/`, journalisé) ; *Signer* (`document_sign`, rôle signataire requis non encore signé ; signature manuscrite facultative sur `canvas.sigpad`, attachée à l'empreinte exacte de la version) ; *Nouvelle version* (`document_upload` avec `previous_id`, émetteur seulement, pièce non générée, escale non close) ; *Modifier (nouvelle version)* (formulaire déposé par la partie : ouvre le formulaire à remplir, 1.8) ; *Annuler* (`document_cancel`, émetteur seulement, motif obligatoire et tracé, confirmation ; le document reste lisible, marqué *Annulé* avec son motif ; escale non close, 1.8) ; *Lire avec l'assistant* / *Vérifier les valeurs lues* (assistance EF-17, pièces extractibles : proposition de valeurs, rien n'est enregistré sans validation) ; **Formulaires standards** (colonne latérale) : les formulaires offerts à la partie pour cette escale (à remplir en ligne, 1.8, et leur aperçu) et *Tous les formulaires de l'escale* ; **Fournir un document** (`document_upload`) : tâche liée (ses tâches documentaires en attente, présélectionnée par `?task=`), type (les types non générés que le rôle émet, présélectionné par `?type=`), titre facultatif, confidentialité (défaut du type, N1, N2, N3) et contrepartie N3, fichier |
| Règles | le connaissement ne peut être émis avant les instructions documentaires écrites du donneur d'ordre et une quantité convenue — aucun rôle ne lève ce verrou (`BL_ISSUE`) ; fournir la pièce d'une tâche documentaire clot la tâche ; une pièce générée par la plateforme n'est pas remplaçable par un fichier : on la réémet ou on la modifie depuis son formulaire (nouvelle version du document de la même partie ; une autre partie qui dépose le même formulaire dépose le sien, 1.8) ; **dépôt automatique** : la plateforme dépose elle-même, sous le rôle de l'auteur de l'acte, l'acte écrit de chaque décision (autorisation, approbation sous conditions, refus — feu vert, poste, mouvement, libre pratique, formalités, autorisation de départ…) avec la confidentialité et les lecteurs de la demande, la notice de disponibilité dès qu'elle est remise (`NOR_TENDERED`) et le time sheet avec le rapport des faits (`forms.auto_issue`) ; les autres formulaires sont émis par leur partie depuis la page Formulaires |

*Capture d'écran : Documents — vue de l'agence : les actes des décisions et la NOR, déposés par la plateforme — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

## 8.6 Onglets Mesures, Contestations, Échanges, Journal et Parties

### Onglet Mesures — `?tab=mesures`

|  |  |
| --- | --- |
| Objet | les quantités bord, terre et inspecteur de chaque mesure, les **relevés par citerne** de chaque côté (validés par l'inspecteur avant d'être vus des autres), et le **journal de pompage tenu par les deux bords** avec l'écart terre − bord heure par heure ; la plateforme calcule, apparie et signale, et ne désigne jamais une valeur de référence (1.4, FLX-CDC-002 §6.12) |
| Visibilité | quantités et citernes : lecteurs `MEASUREMENTS` (paramétrage ; défaut AGE, NAV, TER, CAP, INS, COM, DIR) ; journal de pompage : lecteurs `PUMPING_LOG` (même défaut) ; NAV, TER et INS voient toujours ce qu'ils saisissent ou valident ; les autres rôles voient *Les quantités et le journal de pompage ne sont pas visibles pour votre rôle* |
| Section **Quantités — bord, terre, inspecteur** | *Ouvrir une mesure* (INS, TER, NAV ; `measurement_open` : nature, unité) replié en tête ; une carte par mesure (nature, produit, unité, tolérance %) : tableau Bord / Terre / Inspecteur (valeur, °C, densité, saisi par) et colonne Écarts (chaque paire, chip *dans la tolérance* / *hors tolérance* pour bord − terre ; *valeur bord ou terre manquante — bloque la clôture*) ; *Saisir ma valeur* (`measurement_value`) ; puis deux volets **Citernes du navire** (relevées par le navire) et **Bacs du terminal** (relevés par le terminal), avec dans leur titre les chips *n validé(s) — total*, *n en attente de l'inspecteur*, *n rejeté(s)* : tableau citerne (nom, chip du rôle, heure, *correction*, note), niveau (mm), °C, eau libre, densité, TOV, GOV, VCF, GSV, masse (t), état (*validé* avec l'heure, *rejeté* avec le motif, *en attente de l'inspecteur — votre partie et l'inspecteur seulement*), actions ; ligne **Total des citernes validées** face au chiffre déclaré du côté ; *Relever une citerne* (`tank_reading`, son côté seulement : citerne, creux / innage, °C, eau libre, TOV, GOV, VCF, densité à 15 °C, GSV, masse, heure du relevé, note — GSV et masse calculés s'ils sont vides) ; *Contester cette quantité* (`dispute_open`) |
| Actions sur un relevé | INS : *Valider* (`tank_review` decision=validate) et *Rejeter* (motif obligatoire) sur un relevé en attente ; le côté : *Corriger* (nouveau relevé qui remplace le précédent, `supersedes`) tant qu'il n'est pas validé |
| Section **Journal de pompage — bord et terre** (`#pompage` ; **Journal de pompage — les deux navires** pour un transbordement navire-navire, 1.5 : la série « terre » est le journal du navire partenaire, tenu sur sa propre escale, et l'écart affiché est *partenaire − bord*) | boutons repliés pour le côté qui saisit (NAV, TER parlant pour la terre) : **Relevé de pompage bord / terre** (`pumping` : feuille (citerne), heure, bar, niveau, °C, transféré depuis le précédent, cumul, m³/h, remarque — les quantités laissées vides sont calculées depuis la feuille) et **Ouvrir une feuille de journal de pompage** (`sheet_open` : citerne / bac, produit, niveau de départ, niveau d'arrêt prévu, m³/m, densité, VCF, prévu m³ et t, débit et pression attendus, début et fin estimés) ; deux cartes **Bord** et **Terre** (cumul m³ en grand, cumul t, nombre de relevés, débit et pression moyens, chaque feuille : citerne, produit, planifié, barème, densité, VCF, débit attendu ; *Terminer la feuille* (`sheet_close` : niveau d'arrêt réel, volume final) ou chip *terminée — volume*) ; **tableau des relevés appariés** : heure ; terre : bar, niveau, transféré, cumul m³, cumul t, m³/h ; bord : bar, transféré, cumul ; écart terre − bord : m³, horaire %, cumulé % avec chip *arrêt pour investigation* et **ligne surlignée** au-delà de la tolérance ; remarques (chip du rôle, texte ; *différé*, *automatique*) ; note de lecture (fenêtre de 45 min, écart signé terre − bord, aucun chiffre de référence, journal imprimé sur la page Formulaires) |
| Règles | émetteur unique par côté ; un relevé de citerne en attente ou rejeté n'est vu que par son côté et l'inspecteur ; un relevé validé ne se corrige plus ; une feuille terminée n'accepte plus de relevé ; tolérance du port (0,300 %) ; les lecteurs se règlent au paramétrage ; depuis la 1.5 les natures de mesure comprennent le **draft survey initial et final**, la **pesée à terre** et le **pointage** (unités : MT, m³, bbl, EVP, boîtes, mouvements, unités…) pour les escales de vrac sec, de conteneurs, de divers et de roulier |
| Variantes | vue du terminal (saisie terre, validation absente) ; vue de l'inspecteur (boutons *Valider* / *Rejeter*) ; vue de l'armateur (lecture seule) ; capitaine sur téléphone (saisie bord) |

*Capture d'écran : Mesures — vue du terminal : quantités, citernes et journal de pompage des deux bords — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Mesures — vue de l'inspecteur : relevés à valider — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Onglet Contestations — `?tab=contestations`

|  |  |
| --- | --- |
| Objet | les contestations de l'escale : elles n'arrêtent jamais l'opération et la plateforme ne tranche jamais ; les parties répondent et closent, avec ou sans accord ; une contestation ouverte empêche la clôture de l'escale |
| Visibilité | l'en-tête (objet, référence, ouvreur, contrepartie, état) pour tout rôle lecteur de contestations ; les exposés sont bilatéraux (N3) : les deux parties et la capitainerie ; un prestataire ne voit que les siennes |
| Colonne principale | une carte par contestation : objet, référence, ouverte par (rôle), contrepartie, date, mention *ouverte par la plateforme (saisies concurrentes)* ; chip *Ouverte* / *Répondue* / *Close* ; fil des écritures (nature, auteur, rôle, heure, texte) ou la mention de confidentialité |
| Actions | *Répondre* (`dispute_respond`, contrepartie, ou ouvreur quand elle est répondue) ; *Clore* (`dispute_close` : l'ouvreur choisit *avec accord* / *sans accord* ; la capitainerie n'enregistre qu'une fin sans accord — un accord appartient aux parties ; texte obligatoire) ; **Ouvrir une contestation** (colonne latérale, rôles ouvreurs, escale non close ; `dispute_open` : porte sur *un autre sujet* ou *les quantités* (connaissement verrouillé), objet, contrepartie, exposé) — pour un jalon, le bouton *Contester* de la chronologie rattache la contestation au jalon |
| Règles | cibles possibles : jalon, tâche, mesure, document, demande, autre ; une contestation sur les quantités maintient le verrou du connaissement ; chaque écriture est journalisée |

*Capture d'écran : Contestations — vue du terminal — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Onglet Échanges — `?tab=echanges`

|  |  |
| --- | --- |
| Objet | la correspondance de l'escale : chaque échange est rattaché à l'escale et, si possible, à un objet ; il n'y a pas de messagerie libre |
| Visibilité (`rights.thread_visible`) | le côté créateur (son organisation) et les rôles invités ; N1 = toutes les parties sauf un prestataire non invité ; N2 = participants et direction ; N3 = les deux parties |
| Colonne principale | une carte par fil : objet, niveau, chips des rôles participants, résumé de l'assistant (marqué *à vérifier contre les messages*) quand il a été demandé, fil des messages (auteur, rôle, heure, texte), champ de réponse |
| Actions | *Envoyer* une réponse (`thread_post`, rôles rédacteurs, escale non close) ; **Nouvel échange** (`thread_create` : objet, rôles destinataires (cases), confidentialité N2 par défaut / N3 bilatéral / N1 toutes les parties, message) ; *Résumer avec l'assistant* (`ai:summarize`) |
| Règles | un fil N3 n'admet qu'une autre partie ; les messages sont horodatés et immuables ; l'ouverture d'un fil et chaque message sont des actes du journal visibles des seuls participants |

*Capture d'écran : Échanges — vue de l'agence — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Onglet Journal — `?tab=journal`

|  |  |
| --- | --- |
| Objet | la preuve : chaque acte, refus et alerte de l'escale, dans l'ordre, chacun portant l'empreinte du précédent (chaînage SHA-256) |
| Visibilité (`journal.entry_visible`) | chaque entrée porte ses rôles lecteurs ; un prestataire ne lit que ce que son organisation a fait et les ordres de service qu'il exécute ; les entrées d'un échange ou d'un document suivent la visibilité de l'objet |
| Composants | chip *Chaîne intacte — n entrées vérifiées* ou *Chaîne rompue à l'entrée s* (CAP, DIR ; `journal.verify_chain` sur tout le port) ; tableau : #, heure (à la seconde), qui (nom et rôle), quoi (résumé dans la langue de la page ; chip *refusé* pour un refus de point d'arrêt), empreinte abrégée (complète en info-bulle) ; 400 dernières entrées ; **Audit des accès** (CAP, DIR, SUR ; `AuditEntry`, 200 dernières) : qui a consulté, téléchargé ou exporté quoi |
| Règles | aucune action sur cet onglet : le journal est en ajout seul ; une entrée n'est jamais modifiée ni supprimée, la rupture serait détectée ; les dossiers de sûreté n'y apparaissent jamais |

*Capture d'écran : Journal — vue de la capitainerie — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Onglet Parties — `?tab=parties`

|  |  |
| --- | --- |
| Objet | les rôles tenus sur l'escale — datés, révocables — et les accès sans compte (capitaine, parties convoquées) |
| Visibilité | toute partie de l'escale (vue complète) ; la gestion (inviter, révoquer, désigner, émettre un accès) est réservée à l'agence et à la capitainerie |
| Colonne principale | texte d'objet (1.5) : *L'agent principal — l'agence qui a annoncé l'escale — donne à chaque partie qu'il invite tout le dossier, une partie (les onglets listés) ou la lecture seule ; les parties propres du port gardent leur accès complet ; une agence associée agit dans l'accès qui lui a été donné* ; **Rôles sur cette escale** : tableau organisation (mention *(partie par défaut du port)*, nature de l'organisation), rôle (code et libellé ; chip **agent principal** ; chip *parle pour la terre* ; bouton *Désigner pour la terre* quand plusieurs organisations tiennent le même rôle TER ou PRE), **accès** (1.5 : *complet* pour une partie du port ou l'agent principal ; chip *Accès complet* / *Accès partiel* avec ses onglets / *Lecture seule* ; bouton *Modifier* (agent principal, CAP ; `party_access`) : boutons radio accès complet / partiel — les onglets cochés / lecture seule, cases des dix onglets, *Fixer l'accès*), depuis, état (*active* / *révoquée* avec heure et motif), action *Révoquer* (motif obligatoire) ; **Inviter une partie** (escale non close) : le même composant que l'annonce, à une ligne — rôle (l'agence : TER, INS, COM, PRE, SVC, AGE ; la capitainerie : tous les rôles), organisation enregistrée (filtrée sur le rôle) ou *— nouvelle organisation —* avec nom, nature (suggestions du rôle, saisie libre), courriel, téléphone, **accès au dossier** (agent principal, CAP) ; bouton *Inviter* |
| Colonne latérale (AGE, CAP) | **Accès du capitaine** : le capitaine n'a pas de compte ; l'agence émet un lien ou un code limité à l'escale, valide jusqu'au départ (`master_link` : nom du capitaine, remis par courriel / QR / impression / SMS / autre, navire concerné (ce navire, navire intérieur en accostage à couple), **courriel du capitaine** (facultatif, 1.4 : la plateforme lui envoie son accès avec la liste de ce que le port attend de lui — certificats, déclarations… — et journalise l'envoi), note de remise) ; après émission, lien, code et QR sont **affichés une seule fois** (`fluxaa_new_master_link` en session) ; liste des liens (nom, canal, expiration, dernier usage, *Révoquer* / *révoqué* / *expiré*) ; **Accès des parties sans compte** : à la déclaration chaque partie sans compte reçoit son lien par courriel, valide jusqu'à la clôture, le titulaire donne son nom au premier usage ; émission manuelle (`party_link` : partie TER / INS / COM / PRE / SVC, nom du titulaire facultatif, canal) ; liste des liens (organisation, rôle, titulaire ou *nom demandé au premier usage*, *émis à la déclaration → adresse* ou canal, échéance, dernier usage, *Révoquer*) |
| Actions | `party_add`, `party_revoke`, `party_shore`, `party_access` (1.5), `master_link`, `master_revoke`, `party_link`, `link_revoke` |
| Règles | l'accès d'une partie est fixé par l'agent principal ou la capitainerie ; l'agent principal et les parties propres du port gardent leur accès complet ; un accès partiel nomme au moins un onglet ; le changement prend effet à la page suivante et est inscrit au journal (`party.access`) ; l'agence ne révoque que les parties qu'elle a invitées (jamais une partie par défaut du port), la capitainerie révoque toute partie ; révoquer un rôle retire l'accès aussitôt et conserve tout ce que l'organisation a saisi ; les rôles décideurs gardent toujours un compte avec second facteur — aucun lien n'est émis pour CAP, APO, ADM, SUR ; une organisation nouvelle est créée selon les mêmes règles qu'à l'annonce (`register_organization`) et reçoit aussitôt son lien si l'escale est déclarée |
| Variantes | parties d'une escale en opération (E05, formulaire d'invitation déplié sur *nouvelle organisation*) ; convocations d'une escale en plusieurs étapes avec liens émis à la déclaration (E06) |

*Capture d'écran : Parties — rôles, invitation d'une nouvelle organisation — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Parties — convocations et liens émis à la déclaration — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran (1.5) : Parties — l'agent principal fixe l'accès d'une agence associée — voir le catalogue des écrans.*

## 8.7 Formulaires standards, rapport des faits, appli terrain

### Formulaires de l'escale — `/escales/<id>/formulaires/`

|  |  |
| --- | --- |
| Accès | toute partie de l'escale, compte ou lien (bouton *Formulaires* de l'en-tête ; onglet Documents) ; chaque ouverture est inscrite au journal des accès (`view`, `forms`) |
| Objet | chaque partie émet d'ici les documents que l'escale lui demande — les tâches « fournir un document » et les décisions sur les demandes qui lui sont adressées — dans une structure unique ; ce que le registre sait est prérempli, le reste est complété et signé sur le papier puis déposé comme version du même document |
| Catalogue | 76 formulaires (`services/forms/`) en onze familles, dans l'ordre d'émission : AGE agence maritime (13), NAV navire / capitaine (12), TER terminal / dépôt (9), CAP capitainerie (13, dont 12 des 17 actes d'autorisation partagés avec APO et ADM), APO autorité portuaire (1), ADM douanes, immigration, santé (4), SUR sûreté (3), SVC services nautiques (2), INS inspecteur et laboratoire (7), COM armateur / affréteur (4), PRE prestataires (8) ; le détail par formulaire est dans l'onglet *Formulaires standards* |
| Composants | en-tête de l'escale (référence → fiche, navire, statut, bouton *Documents*) ; **n formulaires que vous pouvez émettre sur cette escale** (`form_svc.available` : rôles de la personne ∩ rôles du formulaire, et formulaire offert par les gabarits de l'escale — `offered()` : sans condition, ou si l'escale porte l'un des gabarits du formulaire, ou si elle est reliée) ; tableau par famille (ligne de section = rôle émetteur) : formulaire (titre FR et EN, code, objet), *Répond à* (les tâches `M0:12` et demandes `REQ:<TYPE>` qu'il satisfait), standard de référence, signé par (rôles et qualités), déposé (version, état, date et émetteur du document généré → ouverture en ligne), actions ; **n formulaires émis par les autres parties de l'escale** : par famille, titre et standard — reçus comme documents de l'escale |
| Actions | *Aperçu / imprimer* → `/escales/<id>/formulaires/<code>/` (page A4 autonome, journalisée `form:<code>`) ; *Remplir et soumettre* / *Modifier (nouvelle version)* → `/escales/<id>/formulaires/<code>/remplir/` (1.8, § 8.7b) ; *Déposer tel quel* (`form_issue` : génère le formulaire depuis le registre et le dépose dans les documents de l'escale, empreinté, sous le rôle de la personne ; une émission suivante du même formulaire devient la version suivante du même document) |
| Règles | un formulaire n'est généré que par les rôles qui l'émettent et seulement si l'escale l'appelle (STS, soutage, travaux… ne sont pas offerts à une escale qui ne les comporte pas) ; le document déposé est généré (`generated=True`), porte son SHA-256, sa version et les signatures électroniques des rôles nommés ; le papier complété et signé est déposé comme nouvelle version ; le connaissement reste derrière son verrou (`BL_ISSUE`) même depuis cette page |
| Variantes | agence (F01), capitainerie (F01b), inspecteur (F01c) : chacun voit sa famille et celles des autres |

*Capture d'écran : Formulaires — vue de l'agence — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Formulaires — vue de la capitainerie, actes déposés — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Formulaires — vue de l'inspecteur — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Un formulaire — `/escales/<id>/formulaires/<code>/`

|  |  |
| --- | --- |
| Accès | les rôles émetteurs du formulaire, sur une escale qui l'appelle ; sinon 404 |
| Structure unique (`reports/form.html`) | 1. **bandeau d'en-tête** identique sur tous : port, titre FR / EN, standard de référence, numéro `<CODE>-<référence>-<nn>` et heure de génération UTC ; métadonnées navire / IMO / pavillon, escale et voyage, zone ou poste (et étape), arrivée ATA ou ETA ; introduction du formulaire ; 2. **corps** : sections du standard, de cinq natures — `fields` (champs préremplis ou à compléter, larges ou non), `table` (colonnes bilingues, lignes du registre puis lignes vierges), `checklist` (points de contrôle ISGOTT avec une case ☐ par colonne et remarques), `text` (paragraphes bilingues), `qr` (QR code SVG et adresse, pour la vérification publique d'un acte) ; note de section ; note de confidentialité ; 3. **signatures** : une colonne par rôle signataire (qualité, rôle, nom / date / heure) ; 4. **pied scellé** : généré depuis le registre par …, dernière écriture du journal n° et son empreinte, nombre de signatures électroniques enregistrées, numéro du formulaire |
| Mise en page | page autonome sans barre ni menu, A4 portrait (paysage pour le time sheet et les tableaux larges), styles d'impression (`@page`, coupures évitées dans les lignes et les signatures), heures en UTC |
| Exemples | liste de contrôle navire / terre `SSSCL` (ISGOTT 6e éd., chap. 25 ; NAV et TER ; répond à M0:28) — F02 ; time sheet `TIME_SHEET` (chronologie du registre, BIMCO ; AGE ; signé AGE, NAV, TER ; M0:37 ; paysage) — F03 ; notice de disponibilité `NOR` (AGE, NAV ; signée NAV, TER, COM ; M0:23) — F04, et la même sur une escale planifiée, vierge là où le registre ne sait pas encore — F05 ; acte d'autorisation *Feu vert* `AUTH_GREEN_LIGHT` (CAP ; répond à `REQ:GREEN_LIGHT` et M0:09 ; décision, conditions, validité, QR de vérification) — F08 ; certificat de quantité `QUANTITY_CERT` (API MPMS 11, 12, 17 ; INS ; offert pour M1, M2, M3) — F09 ; bordereau de réception des déchets `WASTE_RECEIPT` (MEPC.1/Circ.834, app. 3 ; PRE, signé PRE et NAV ; `REQ:WASTE_COLLECTION`, M0:32…) — F10 ; notification des eaux de ballast `BALLAST_NOTIFICATION` (BWM 2004, A.868(20) ; NAV ; M0:15, M5:5.02, M5:5.03), émise par le capitaine depuis son lien — F11 ; ordre de mouvement `MOVEMENT_ORDER` (A.960(23) ; SVC ; `REQ:MARINE_SERVICES`, M0:18) — F12 ; acte *Formalités douanières et d'immigration* `AUTH_CUSTOMS_IMMIGRATION` (ADM ; `REQ:CUSTOMS_IMMIGRATION`, M0:22) — F13 |

*Capture d'écran : Liste de contrôle navire / terre (ISGOTT) — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Time sheet — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Notice de disponibilité — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Notice de disponibilité — escale planifiée, champs vierges — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Acte d'autorisation — feu vert, avec QR de vérification — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Certificat de quantité — inspecteur — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Bordereau de réception des déchets — prestataire — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Notification des eaux de ballast — émise par le capitaine — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Ordre de mouvement — services nautiques — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Acte d'autorisation — formalités douanières et d'immigration — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Remplir un formulaire en ligne — `/escales/<id>/formulaires/<code>/remplir/` (1.8) — 8.7b

Le formulaire standard s'affiche comme un formulaire à remplir. **Rôles** : ceux du formulaire (`Form.roles`) ; lecture seule (champs inactifs, aucun bouton) si l'accès à l'escale n'autorise pas à agir sur les documents. Les listes de contrôle navire/terre (`SSSCL`, `BLU_CHECKLIST`, `CARGO_SAFETY_CHECKLIST`) renvoient à leur page (`/escales/<id>/liste-de-controle/`), où chaque bord répond pour lui-même.

| Zone | Contenu |
|---|---|
| En-tête | Escale, lien *Formulaires*, titre, standard de référence, numéro du formulaire, date du brouillon gardé ou « part de la dernière version déposée » ; *Aperçu / imprimer* |
| Bandeaux | Lecture seule ; « La version N déposée par X attend votre signature » avec *La signer* (onglet Documents) |
| Champs | Une zone par champ ; valeur du registre préremplie et corrigeable — pastille *registre*, ou *corrigé* (infobulle : ce que dit le registre) |
| Tableaux | Les lignes tenues du registre sont affichées telles quelles ; seules leurs cellules vides et les lignes vierges se saisissent |
| Listes de contrôle | Une liste ☐ / ✔ oui / ✘ non / n/a par colonne et une remarque par point ; une réponse donnée par le registre est affichée, non modifiable |
| Signatures | Les rôles du bloc de signature ; « Absents de l'escale : … — leur signature n'est pas demandée » ; *Agir en tant que* si la personne tient plusieurs rôles du formulaire ; signature manuscrite facultative (tablette, souris) |
| Versions déposées | Les six dernières versions visibles de ce formulaire, toutes parties : version, état, date, émetteur, nombre de signatures |

| Action (`do`) | Effet |
|---|---|
| `save` (*Enregistrer le brouillon*, aussi touche Entrée) | Enregistre le brouillon (`FormEntry`, état `DRAFT`) ; rien n'est déposé. |
| `submit` (*Soumettre*, confirmation) | Dépose le formulaire dans les documents de l'escale comme document généré (empreinte SHA-256) : version suivante du document de **la même partie** s'il y en a un, sinon version 1 ; signatures demandées (`fill.signers_for`) : types de signataires exigés par le port pour ce type de document, puis les rôles du bloc de signature présents sur l'escale (parties en vigueur, et toujours le navire) ; journal `form.submitted`. La tâche « fournir un document » de ce type est faite au dépôt, sauf si le port exige des signatures pour ce type : elle l'est alors à la dernière signature. |
| `submit_sign` (*Soumettre et signer*, confirmation) | Idem, puis signature électronique immédiate sous un rôle signataire de la personne (`as_role` s'il signe, sinon le premier) ; refus si son rôle ne signe pas. Masqué sur une escale close. |
| `discard` (*Abandonner le brouillon*, confirmation) | Le brouillon passe à `DISCARDED`. |

Règles. Un brouillon appartient à l'organisation qui le saisit (ses membres le partagent) ou au lien d'accès par lequel il est saisi (capitaine, partie sans compte). Une nouvelle édition part des valeurs de la dernière édition **de la même partie** (`FormEntry.based_on`) ; ce qu'une autre partie a déposé du même formulaire est son propre document. Chaque zone a une **clé tirée de ce qu'elle est**, jamais de sa position : `f-…` (titre de la section et libellé du champ), `t-…` (titre de la section, valeurs de la ligne tenues du registre ou rang de la ligne vierge, titre de la colonne), `c-…` (titre de la section, point de contrôle, colonne ; `remark` pour la remarque) — empreinte SHA-1 tronquée à 12 caractères. Si le registre change entre le brouillon et le dépôt (ligne ajoutée, demande décidée), une valeur saisie reste à sa place ou, si sa place a disparu, est écartée : elle ne glisse jamais sur une autre ligne. Une valeur postée pour une cellule tenue du registre, ou pour une clé inconnue, est ignorée ; un état de case inconnu est refusé et la page est rendue telle que saisie. Un champ corrigé apparaît sur le document déposé avec, à côté, « corrigé — registre : … ».

Accès depuis : la page *Formulaires* (*Remplir et soumettre*, ou *Modifier (nouvelle version)* quand la partie a déjà déposé ce formulaire), l'onglet Documents (bloc *Formulaires standards* et ligne d'un formulaire déposé par la partie), la tâche « fournir un document » (onglet Tâches).

*Captures : complément du catalogue des écrans (`fluxaa-port-ecrans-complement-1.7-1.8.pdf`), J01 à J07 — la page Formulaires, le formulaire à remplir (champs, lignes, cases), les onglets Documents et Tâches de chaque rôle.*

#### Depuis la 1.10 — le formulaire de l'émetteur (EXG-R-25 à R-29)

La même page porte désormais ce que l'émetteur ajoute, modifie et fait calculer. Elle fonctionne sans JavaScript (chaque bouton est un envoi du formulaire qui garde la saisie et revient à la section, `#s-<section>`) ; avec htmx, un bouton de section ne remplace que sa section et les valeurs calculées se mettent à jour à chaque emplacement quitté.

| Zone | Contenu |
|---|---|
| En-tête | « part de votre modèle habituel “…” » quand le brouillon naît d'un modèle ; « modèle “…” » ensuite ; *Formulaire vierge à imprimer* (l'aperçu sans saisie) |
| *Ce formulaire est le vôtre : adaptez-le* | les six habilitations du rôle sur ce formulaire (pastilles ✓ ; pastille pointillée et infobulle pour celles que le port ne lui accorde pas) ; rappel : rien ne modifie le registre, heures à l'heure du port imprimées en UTC, emplacements ∑ calculés ; *Partir d'un modèle* (liste : formulaire standard, versions prêtes, modèles du port, modèles de l'organisation ; bouton *En partir*, confirmation) ; *Garder ce formulaire comme modèle* (nom, *Notre modèle habituel*, *Garder comme modèle* ; modèles de l'organisation avec *retirer*) |
| *Enregistrer au registre, depuis cette page* | sur le time sheet, le journal de pompage et le rapport de jaugeage, pour le rôle qui peut l'enregistrer : *Un événement (jalon)* (événement, heure déclarée, cause d'une interruption, motif, interruption qui se termine, note), *Relevé de pompage* (feuille, heure, pression, niveau, température, quantité, cumul, débit, remarque), *Une citerne jaugée* (jaugeage, citerne, heure, creux, température, eau libre, densité, TOV, GOV, VCF, GSV, masse, remarque) |
| Champs | l'emplacement de son type : date et heure, date, heure, nombre, durée (`h:mm`), liste déroulante, zone à suggestions ; un champ calculé est une sortie (∑) — avec, s'il diffère, « registre : … » ; un champ calculé à saisie possible est une zone de saisie suivie de « calculé : … — ce que vous saisissez l'emporte » ; une valeur du registre que le rôle ne peut pas corriger s'affiche en lecture ; rubriques ajoutées (nom, valeur) ; *Ajouter une rubrique* |
| Tableaux | ligne du registre : texte, ou zones de saisie avec « registre : … » dessous quand le tableau est ouvert aux corrections ; lignes vierges et lignes ajoutées (liseré) : l'emplacement du type de chaque colonne ; colonnes calculées (∑ dans l'en-tête) : sorties ; pied : pied fixe du formulaire et pied calculé (« Total », ou « Bilan / Summary » quand il mêle moyennes et dernières valeurs) ; *Ajouter des lignes* ; *Corriger des valeurs du registre* / *Fermer les corrections* (ou *Modifier les lignes standard du formulaire*) |
| Listes de contrôle | points du formulaire ; points ajoutés : libellé français, libellé anglais facultatif, cases, remarque ; *Ajouter des contrôles ou des essais* |
| Textes | par paragraphe : pastille *rédaction standard*, *votre rédaction*, *retiré du document* ou *paragraphe que vous ajoutez* ; deux zones, *Français* et *English* ; *Rétablir la rédaction standard* ; avertissement quand une seule langue est réécrite ; *Ajouter un paragraphe* |
| Signatures | le bloc suit la saisie quand le formulaire le prévoit (lettre de protestation) ; « signe sur le papier » pour un signataire sans rôle ; « Votre document diffère du formulaire standard : … » ; *Enregistrer et prévisualiser le document* |

| Action (`do`) | Effet |
|---|---|
| `calc` (envoyé par la page à chaque emplacement quitté) | Renvoie les valeurs calculées pour ce qui est sur la page (`<output id="o_…" hx-swap-oob>`) ; ne garde rien, ne refuse rien. |
| `more:rows:<section>`, `more:pars:…`, `more:items:…`, `more:fields:…` | Garde la saisie puis ajoute à la section 3 lignes, 1 paragraphe, 2 contrôles ou 1 rubrique ; refus si le port ne l'accorde pas au rôle ou si la section est à son maximum. |
| `amend:<section>` / `amend_off:<section>` | Ouvre le tableau aux corrections des valeurs données, ou le referme (les corrections saisies restent). |
| `restore:<section>:<n>` | Rétablit la rédaction standard du paragraphe (ou retire un paragraphe ajouté). |
| `model:use` (`model` = `standard`, `preset:<code>` ou l'identifiant d'un modèle) | Le brouillon repart du modèle ; la saisie de la page est remplacée (confirmation). |
| `model:keep` (`model_name`, `model_usual`) | Garde la page comme modèle de l'organisation ; refus sans nom, sans organisation, ou si rien n'est à garder. |
| `model:retire:<id>` | Retire un modèle de l'organisation. |
| `reg:milestone`, `reg:pumping`, `reg:tank` (champs `reg_…`) | Garde le brouillon, puis enregistre le fait au registre avec ses règles ; revient au bloc *Enregistrer au registre*. |
| `preview` | Garde le brouillon et ouvre l'aperçu du document (`…/formulaires/<code>/?draft=1`) dans un nouvel onglet. |

États : une valeur illisible (date, nombre, durée, valeur hors liste) est refusée à `save`, `submit` et `model:keep` avec un message nommant l'emplacement ; la page est réaffichée avec la saisie. Escale close ou accès en lecture : ni cadre d'adaptation, ni bloc du registre, ni boutons.

L'onglet **Documents** (§ 8.7) gagne, dans *Signer*, la zone *Signer sous réserve — votre réserve (facultative)* ; la réserve s'affiche sous la signature (pastille *sous réserve*). Le **pro forma des droits de port** (§ 8.11) affiche *Validité de l'annonce (jours)* avec son terme et *Au-delà de la validité (jours)* ; le rapport **Faits de facturation** gagne les colonnes *Validité de l'annonce (jours)*, *Valable jusqu'au*, *Au-delà de la validité (h)*. L'administration gagne *Règles de personnalisation des formulaires* et *Modèles de formulaire*.

*Captures : complément du catalogue des écrans de la version 1.10 (`fluxaa-port-ecrans-complement-1.10.pdf`).*

### Rapport des faits — `/escales/<id>/rapport-des-faits/`

|  |  |
| --- | --- |
| Accès | toute partie en vue complète (pas un prestataire seul) ; journalisé (`view`, `statement`) |
| Objet | l'aperçu, à tout moment, du rapport des faits consolidé tel que la plateforme le générera (`reports.render_statement`) ; les faits viennent du registre seul |
| Sections | en-tête (navire, escale, port) ; Parties ; Étapes de l'escale ; Chronologie contradictoire (chaque jalon avec l'état de chaque contresignature, les saisies différées et tacites comptées) ; Interruptions (cause, imputation, durée) ; Time sheet (temps par imputation) ; Alertes émises (toutes, EF-6.4) ; Contestations ouvertes ; Remarques de l'agence (sous son nom, avec la mention *rédigées avec l'assistant* le cas échéant) ; Intégrité (dernière écriture du journal et son empreinte) |
| Émission | depuis l'Aperçu, *Produire le rapport des faits* (`statement`, AGE, après la fin des opérations) le dépose comme document `SOF` généré (tâche M0:36) ; le capitaine et le terminal le signent dans l'onglet Documents ; la clôture exige le rapport signé |

*Capture d'écran : Rapport des faits — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Appli terrain — `/escales/<id>/terrain/`

|  |  |
| --- | --- |
| Accès | toute partie de l'escale, compte ou lien (bouton *Appli terrain* ; onglet Jalons) ; les données viennent de l'API `GET /api/v1/calls/<réf>/field-bundle/` et repartent par `POST …/sync/` |
| Objet | saisir sur la jetée, sans connexion : jalons, contresignatures et contestations, relevé de pompage ; installable (manifeste `/manifest.webmanifest`, service worker `/sw.js`) ; cibles tactiles ≥ 44 px, boutons *big* |
| Composants | en-tête (référence, statut, navire, rôles, *Retour à l'escale*) ; barre d'état (chips *connecté* / *hors ligne*, *données enregistrées du …*, entrées en attente, entrées refusées ; bouton *Synchroniser maintenant* ; dernière synchronisation ; résultat) ; navigation Jalons / À contresigner / Relevé de pompage / Mes tâches / Sur cet appareil ; **Enregistrer un jalon** : interruptions ouvertes, grille des types que le rôle émet, formulaire (heure déclarée avec bouton *Maintenant*, cause et motif, interruption que ce jalon termine, note, photo par la caméra) ; **À contresigner** : chaque jalon en attente avec *Contresigner* (confirmation) ou *Contester* (motif obligatoire) ; **Relevé de pompage** (TER, NAV : heure, pression, débit, température et, depuis la 1.4, niveau de la citerne, quantité transférée, cumul — le relevé rejoint la feuille ouverte du côté à la synchronisation, ce qui est laissé vide y est calculé) ; **Mes tâches** (lecture seule, par échéance) ; **Entrées sur cet appareil** : la file locale avec l'heure du fait et l'heure d'enregistrement, et les résultats des dernières synchronisations |
| Règles | chaque entrée garde l'heure déclarée du fait et l'heure de sauvegarde sur l'appareil ; le registre ajoute la sienne à la réception et marque *saisie différée* les arrivées tardives ; une saisie concurrente n'écrase jamais l'autre — le registre ouvre une contestation ; une escale close refuse toute entrée ; *Quitter* (session de lien) purge les données hors ligne ; sans JavaScript, la page le dit et renvoie à la fiche |

*Capture d'écran : Appli terrain (téléphone) — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Liste de contrôle navire/terre en ligne — `/escales/<id>/liste-de-controle/` (1.4)

|  |  |
| --- | --- |
| Accès | NAV (capitaine par son lien, sur téléphone) et TER (parlant pour la terre) renseignent et signent ; les lecteurs `SAFETY_CHECKLIST` (défaut : CAP, APO, INS, AGE, SUR, DIR) lisent ; lien depuis la tâche M0:28 (*Liste de contrôle en ligne*), l'aperçu et le formulaire ; l'accès est journalisé |
| Objet | la liste de contrôle de sécurité de l'escale renseignée point par point depuis la plateforme par les deux bords, signée par les deux, répétée pendant les opérations ; son **référentiel suit la nature de la cargaison** (1.5, `checklists.standard_for`) : ISGOTT (SSSCL, 7 parties) pour le vrac liquide, **Code BLU** (liste navire / terminal, 22 points en 4 parties) pour le vrac sec, **liste des opérations de manutention** (20 points, parties A–D : accès et passerelle, engins et grues, arrimage et marchandises dangereuses, communications) pour les conteneurs, les divers, le roulier et les autres escales ; sa signature complète fait la tâche M0:28, enregistre le jalon `SSSCL_SIGNED` et dépose le formulaire pré-rempli correspondant (SSSCL, BLU_CHECKLIST ou CARGO_SAFETY_CHECKLIST) |
| En-tête | titre, référence (lien vers la fiche), navire, poste, version et chip d'état (*en cours de renseignement*, *signée par les deux parties*, *annulée*) ; boutons *Retour à l'escale*, *Formulaire imprimable* (aperçu `SSSCL` pré-rempli) ; encadré de refus s'il y a lieu |
| Sans liste | texte d'objet, formulaire *Ouvrir la liste de contrôle* (`checklist_open` : intervalle des vérifications répétées, facultatif) pour NAV et TER ; *Pas encore ouverte* pour les lecteurs |
| Avec liste | trois cartes **Bord** (points cochés / total, *n répondu non*, *signée* / *pas encore signée*), **Terre (terminal)** (idem), **Accords (partie 5A)** (écrits / total, intervalle des vérifications répétées et prochaine échéance) ; ligne *Ouverte par … · navire signée par … · terre signée par … · formulaire déposé* ; puis **une section par partie** (1A, 1B, 2, 3, 4, 5A, 6) : chaque point avec son code, son libellé FR et EN, la marque *R* (répété), la ligne *Navire : … · Terre : …* (dernière réponse de chaque côté, remarque, auteur et heure) et les répétitions (↻ heure, côté, réponse) ; pour le côté qui saisit, tant que la liste est ouverte : boutons radio *Oui / Non / S. O.* et champ remarque (obligatoire pour un non) ou champ *valeur convenue* (5A) ; bouton *Enregistrer cette partie* (`checklist_answer` : seules les réponses qui changent sont enregistrées) ; liste signée : *Répéter maintenant les vérifications (R) de cette partie* (répétition numérotée) |
| Signatures | *Signer pour le navire* / *Signer pour le terminal* (`checklist_sign`, commentaire facultatif, confirmation) : refusé tant qu'un point du côté est « non » ou non coché, ou qu'un accord manque, avec la liste des points ; *Votre partie a signé — en attente de l'autre* ; *Annuler cette liste de contrôle* (AGE, CAP ; motif) ; versions successives listées |
| Téléphone | une colonne, cibles de 18 px pour les boutons radio, champs pleine largeur (`.cl-item`) ; aucun menu pour le capitaine |

*Capture d'écran : Liste de contrôle navire/terre — vue du terminal, liste signée — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Liste de contrôle navire/terre — capitaine sur téléphone — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

## 8.8 Espace sûreté, notifications, vérification publique d'une autorisation

### Espace sûreté — `/surete/`, un dossier `/surete/<référence>/`, journal des accès `/surete/journal/`

|  |  |
| --- | --- |
| Accès | SUR et CAP du port (`n4_role`) ; tout autre compte reçoit 404 partout (règle S5 : l'existence de l'espace n'est pas révélée) ; menu *Espace sûreté* |
| Objet | gardes armés, escortes, plans de sûreté et incidents (N4) : stockés à part, dans la base `secure`, chiffrés avec leurs propres clés, jamais sur un tableau de bord ni dans un export ; chaque accès est journalisé nominativement |
| Liste (`secure/index.html`) | tableau des dossiers du port : référence `N4-<PORT>-<année>-<nnnn>` → dossier, nature (gardes armés, escorte navale, plan / déclaration de sûreté, incident, autre), escale, navire, dépôt, décision due, statut (*Soumis*, *En instruction*, *Approuvé*, *Approuvé sous conditions*, *Refusé*, *Exécuté*, *Clos*) ; bouton *Journal des accès* ; la consultation de la liste est elle-même journalisée (`LIST`) |
| Dossier (`secure/item.html`) | en-tête (nature, référence, navire, escale, déposé par et rôle, date, statut) ; **Demande** : les champs déchiffrés à la lecture (nombre de gardes, société, embarquement, débarquement, escorte, détails…) ; **Décision** (décision, modalités, par qui, quand) ; **Pièces jointes** (nom, SHA-256, téléchargement déchiffré) et ajout *Ajouter (chiffré)* ; colonne latérale pour SUR : **Décider et fixer les modalités** (dossier soumis ou en instruction ; Approuvé / Approuvé sous conditions / Refusé ; modalités ou motif obligatoires ; confirmation ; **session forte exigée** — sinon renvoi vers la vérification du second facteur) ; **Confirmations** : Embarquement, Débarquement (passe le dossier à *Exécuté*), Mesures anti-intrusion — chacune une fois |
| Journal des accès (`secure/log.html`) | #, heure, personne, rôle, action (`LIST`, `VIEW`, `DECIDE`, `CONFIRM`, `ATTACH`, `DOWNLOAD`…), dossier, *notifié* ; chaîné : une altération serait détectée ; un accès par un rôle autre que SUR (la capitainerie) est notifié à l'autorité de sûreté |
| Règles | le dépôt se fait depuis la fiche d'escale (*Dépôt confidentiel de sûreté*, AGE / NAV / SUR / CAP) et ne laisse aucune trace dans l'escale, son journal ni ses exports ; seule l'autorité de sûreté décide et confirme, la capitainerie lit ; les clés N4 (`FLUXAA_N4_KEYS`) sont distinctes de la clé de signature ; aucune API n'expose ces dossiers hors du dépôt (`POST …/secure-deposit/`) |

*Capture d'écran : Espace sûreté — liste des dossiers — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Fiche navire, sûreté de l'escale et sécurité du port (1.7) — 8.8b

|  |  |
| --- | --- |
| Navires (`vessel_list`, `vessel_detail`) | liste du port avec recherche (nom, OMI, indicatif) et pastille *n manquants* pour les chiffres que lit la grille du poste ; page du navire en cinq blocs — identité, classe et propriétaire ; dimensions et jauges (LHT, entre perpendiculaires, bau, creux, GT, NT, DWT) ; tirant d'eau d'été, déplacements et TPC ; équipements que le poste limite ; sûreté (compagnie, CSO, ISSC) — et les escales du navire. Les chiffres impossibles sont refusés, les inhabituels signalés ; chaque correction au journal |
| Tirants d'eau (aperçu de l'escale, `_draughts.html`) | tableau par phase (arrivée, opération, départ) : AV, AR, milieu, moyen, assiette, eau, déplacement, source ; constats `ok / info / warn / stop` (ligne de charge, limite du poste, pied de pilote, assiette, cohérence avec la quantité) ; formulaire *Déclarer un tirant d'eau* selon le rôle ; historique complet |
| Sûreté de l'escale (`call_security`, `secure/_dos_form.html`, `_dos_state.html`) | la déclaration de sûreté vue par le côté navire : état (*en cours d'accord*, *à signer*, *signée*, *en vigueur*, *clôturée*), contenu, onze tâches de l'appendice 1, signatures, modifications faites ; actions *Demander*, *Modifier*, *Signer pour le navire* ; la vue de l'autorité est dans le dossier N4 (`secure/dos.html`) avec *Accuser*, *Signer pour l'installation* (second facteur), *Refuser*, *Clôturer* |
| Niveau de sûreté (`security_level`) | formulaire de l'espace sûreté (niveau, motif, échéance) ; historique ; second facteur |
| Accueil (`hub`) | indicateurs des douze derniers mois (incidents, ouverts, presque-accidents par événement avec conséquences, déclarés en retard, actions en retard, délai de prise en charge), incidents ouverts, activités à venir, cycles en retard, actions de l'organisation |
| Incidents (`incident_list`, `incident_new`, `incident_detail`) | liste filtrée (état, catégorie, gravité) ; choix de la catégorie (30, groupées) puis formulaire de la catégorie : l'événement (titre, gravité OMI, date-heure, escale, lieu, récit) et les rubriques des textes, section par section ; dossier : faits, rubriques remplies, conduite (prendre en charge, enquête, cellule de crise, retour d'expérience, reclasser, informer, note), compléments, actions, clôture, historique ; un incident de sûreté ne passe pas ici : il est déposé dans l'espace sûreté et le récépissé est rendu |
| Exercices et réunions (`activity_list`, `activity_new`, `activity_types`, `activity_detail`, `activity_ics`) | situation des cycles, programme annuel, liste *À venir* / *Tenues et passées*, filtre par famille ; formulaire de planification ; fréquences par type (capitainerie, autorité portuaire, direction) ; dossier de l'activité : préparation, convocation, report, annulation, enregistrement (présents, notes par point, compte rendu, évaluation de 0 à 3 par critère pour un exercice), clôture, décisions et actions ; invitation `.ics` |
| Actions (`action_list`) | actions décidées (état ouvert, fait, annulé), avec leur origine (incident ou activité), responsable, échéance |


*Capture d'écran : Dossier de sûreté — décision et confirmations — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Journal des accès de l'espace sûreté — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

**Recherche et filtres des listes de sécurité (paramètres GET, tous facultatifs, combinables ; une valeur inconnue est ignorée).** Incidents : `q` (référence, titre, récit, navire, lieu), `category`, `severity`, `status` (`open`, `CLOSED` ou un état), `date_from` et `date_to` (AAAA-MM-JJ, sur la date de l'événement), `late=1` (préavis tardif). Activités : `q` (référence, titre, lieu, type), `type` (identifiant), `status`, `family`, `date_from`, `date_to`, `show` (`planned`, `past`, `all` ; `all` par défaut dès qu'une recherche, un état ou une période est donné). Actions : `status` (`OPEN`, `DONE`, `CANCELLED`), `q`, `owner` (organisation), `origin` (`incident` ou `activity`), `overdue=1`. Chaque liste affiche son nombre de résultats (incidents) et un bouton « Effacer ».

*Captures : complément du catalogue des écrans (`fluxaa-port-ecrans-complement-1.7-1.8.pdf`), K01 à K14 — navires, fiche navire, tirants d'eau, déclaration et niveau de sûreté, sécurité du port (incidents, activités, fréquences, actions).*

### Notifications — `/notifications/`

|  |  |
| --- | --- |
| Accès | tout compte (cloche de la barre, compteur des non lues) |
| Objet | les notifications de la personne : toujours dérivées d'un acte ou d'une échéance d'une escale, jamais saisies à la main |
| Composants | liste des 200 dernières : titre (en gras tant que non lue) → lien vers l'objet, date, mentions *envoyée par courriel* / *SMS*, chip *Bloquante* ; bouton *Tout marquer comme lu* (POST) |
| Règles | les tâches bloquantes et les escalades partent toujours immédiatement, les tâches normales suivent le réglage *Récapitulatif quotidien* du compte ; les canaux (courriel, SMS, webhook) sont configurés par port ; rien de l'espace sûreté n'y transite sauf l'avis d'accès à l'autorité de sûreté |

*Capture d'écran : Notifications — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Vérification publique d'une autorisation — `/verifier/` et `/verifier/<code>/`

|  |  |
| --- | --- |
| Accès | public, sans compte (lien de la page de connexion, QR code imprimé sur chaque acte d'autorisation) |
| Objet | vérifier qu'une autorisation émise par le port existe et est en vigueur, sans accès au dossier de l'escale (EF-2.5) |
| Composants | champ *Code de vérification* (monospace, mis en capitales) et bouton *Vérifier* (GET) ; résultat : chip *En vigueur* / *Annulée* / *Pas en vigueur* ; autorisation (numéro), type, port, navire et IMO, émise par (libellé du rôle), validité de → à (UTC) ; sinon *Aucune autorisation ne correspond à ce code* |
| Règles | le code (`verification_code`) est propre à chaque autorisation, l'état est calculé à l'instant (`is_valid(now)`, annulation) ; rien d'autre de l'escale n'est révélé (ni cargaison, ni parties, ni demandes) ; le sceau (`seal`) de l'acte est tronqué à 16 caractères dans la réponse ; la page est aussi servie par l'API publique `GET /api/v1/verify/<code>/` |

*Capture d'écran : Vérification publique — saisie du code — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Vérification publique — résultat — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

## 8.9 Tableau AIS, statistiques, assistant du port, pilotage du paramétrage

### Tableau AIS — `/carte/`

|  |  |
| --- | --- |
| Accès | tout compte du port (menu *Tableau AIS*) ; l'ouverture est journalisée (`view`, `ais_board`) ; rafraîchi par HTMX toutes les 60 s (`/carte/` avec `HX-Request` renvoie le fragment `_board.html`) |
| Objet | les positions diffusées par les navires eux-mêmes, reçues sur les 24 dernières heures (`MAX_AGE_HOURS`) : elles informent, corroborent l'arrivée et le départ déclarés (une alerte, jamais une correction) et ne remplacent jamais un jalon saisi par son émetteur |
| Composants | en-tête (port, *n navires entendus*, heure, *n dans les eaux du port*, *n avec une escale*) ; **carte** (SVG `viewBox` dans la boîte des eaux du port : fond = extrait de carte du port s'il est configuré (`/carte/fond/`, PNG / JPEG / WebP vérifiés par leur contenu), carrés = postes, cercles = rades et zones STS, triangle orienté par navire avec son nom, classé ▲ à quai / en opération, △ attendu / en approche, ▽ parti, ◇ sans escale dans ce port ; légende et limites de la boîte) — sans boîte configurée, le tableau n'est qu'une liste et le dit ; **écarts entre l'image AIS et le registre** (`discrepancies`) : navire entendu dans les eaux du port sans arrivée enregistrée, navire entendu hors des eaux alors que l'escale est à quai, aucune position depuis plus de 6 h (`SILENT_HOURS`) pour une escale en cours, navire encore amarré plus d'une heure après le départ enregistré — chacun avec le lien de l'escale ; **tableau** : navire (MMSI, IMO), escale (référence et statut, ou *navire connu, pas d'escale en cours*), position en degrés et minutes décimales (chip *hors de la boîte*), vitesse / route, statut AIS, destination, dernier rapport et âge en minutes |
| Règles | un écart est une question pour la capitainerie et l'agence : le registre garde ce que ses émetteurs ont déclaré et eux seuls le rectifient ; un rapport de moins de 120 min (`FRESH_MINUTES`) décrit le présent ; seules les escales visibles de la personne sont rapprochées ; les positions viennent d'un récepteur ou d'un flux configuré (guide de déploiement §15), jamais saisies à la main |

*Capture d'écran : Tableau AIS — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Statistiques — `/statistiques/`

|  |  |
| --- | --- |
| Accès | DIR, APO, CAP, administrateur du port, superutilisateur (menu *Statistiques*) ; un superutilisateur d'une instance nationale choisit le port (`?port=CODE`) ; chaque consultation et chaque export sont journalisés (`view` / `export`, `statistics`, période) |
| Objet | les statistiques du port sur une période (EF-10.2 étendu) : chaque chiffre est recalculé à l'ouverture depuis le registre, rien n'est stocké ni ajusté ; les mois sont ceux de l'ETA pour les escales, de l'événement pour les décisions, contestations et signatures ; les brouillons ne comptent pas |
| Période | `from` / `to` (dates ; défaut : les 365 derniers jours) ; bouton *Afficher* ; bouton *CSV* (`?format=csv` : les mêmes tableaux, fichier `fluxaa-<PORT>-statistiques-<période>.csv`) |
| Sections | **tuiles** : escales de la période, terminées, annulées ou rejetées, tonnes déclarées (MT seulement), attente en rade moyenne et médiane, durée nette de transfert, séjour au port, délai de décision (et nombre) ; **Escales et quantités par mois** : quatre graphiques en barres SVG (`_bar_chart.html`, sans bibliothèque ; chaque graduation à la hauteur de sa valeur, virgule décimale en français) — escales, tonnes, attente, transfert — et le tableau mensuel replié ; **Ce que le port a traité** : par modèle d'opération, par zone demandée, par produit, par poste (escales, heures à quai, taux d'occupation pour les quais et appontements) ; **Interruptions et temps morts** : nombre, heures, part à cause établie contradictoirement, par cause et imputation, par imputation — l'imputation est dite en mots (*la terre*, *le navire*, *la météo*, *un tiers*, *non précisé*), l'export CSV garde le code du registre ; **Décisions des autorités** : par type de demande et rôle décideur, décisions, refus, sous conditions, moyenne / médiane / plus long (h) ; **Contestations et contresignatures** : ouvertes, encore ouvertes, closes avec / sans accord, ouvertes automatiquement, jours pour clore ; réponses de contresignature, contresignées, tacites (%), contestées (%), par sujet ; **Saisies, documents et alertes** : jalons, saisies tardives, documents, alertes, jalons par source, alertes par nature ; **Tâches faites à l'heure, par rôle** (faites, à l'heure, bloquantes, bloquantes à l'heure) |
| Règles | une direction, une autorité ou une capitainerie ne compte que les escales qui lui sont visibles ; les délais décrivent le flux des demandes, pas une personne ; une interruption contestée garde sa cause déclarée jusqu'à la clôture de la contestation ; les dossiers de sûreté ne sont jamais comptés |

*Capture d'écran : Statistiques — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Assistant du port — `/assistant/`

|  |  |
| --- | --- |
| Accès | DIR, CAP, APO (`PORT_ROLES`) d'un port où l'assistance EF-17 est activée (`client.enabled_for`) ; sinon 404 ; menu *Assistant* ; chaque ouverture est journalisée (`view`, `assistant_port`) |
| Objet | un point de situation à la demande et des questions sur le registre, rédigés en clair ; l'assistant lit le registre comme la personne le voit, cite les escales, dit quand le registre ne montre pas quelque chose et n'approuve, ne signe, ne clot ni ne corrige jamais rien |
| Composants | **Point du port** : bouton *Préparer le point* / *Actualiser le point* (`action=brief`) ; texte daté (« écrit à … depuis le registre à cet instant ») ; **Interroger le registre** : question (600 caractères au plus, `QUESTION_MAX_CHARS`), bouton *Demander* (`action=ask`), réponse datée ; **Ce qui a été donné à l'assistant** (replié) : l'inventaire des objets fournis (rôles seulement, jamais une personne ; rien du domaine de sûreté) |
| Règles | réponses depuis les escales que la personne peut ouvrir, le tableau AIS et les indicateurs des 90 derniers jours ; rien n'est enregistré dans une escale ; chaque requête est tracée (`AssistantRun` : empreinte des données envoyées, inventaire, modèle) ; les résultats sont personnels et gardés en session seulement ; une indisponibilité du service revient en message d'erreur, jamais en page vide |

*Capture d'écran : Assistant du port — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Pilotage du paramétrage (calibrage) — `/pilotage/`

|  |  |
| --- | --- |
| Accès | administrateur du port et direction (DIR) ; menu *Pilotage* ; journalisé (`view`, `calibration`) |
| Objet | dire à l'administrateur quels gabarits, délais et seuils produisent du bruit ou des retards — les chiffres jugent le paramétrage, jamais les personnes (EF-6.5, ENF-8) |
| Composants | sélecteur de période `days` = 30 / 90 / 180 / 365 jours (`data-autosubmit`, bouton sans JavaScript) ; **Notifications reçues par personne et par escale** : moyenne, maximum, paires personne-escale au-dessus de 15 (cible EF-6), tâches escaladées ; **Alertes par gabarit d'escale** : escales, alertes, alertes par escale, par nature ; **Échéances et saisies par rôle** : tâches dues, en retard (%), retard moyen (h), jalons saisis, délai moyen de saisie (min, entre l'heure déclarée et l'enregistrement — ressaisies hors ligne et papier comprises) |
| Règles | seules les escales déclarées de la période comptent ; aucune action sur la page : le réglage se fait dans l'administration (gabarits, types de jalons, points d'arrêt, délais du port) |

*Capture d'écran : Pilotage du paramétrage — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

## 8.10 Administration et paramétrage — `/admin/…`

### Principes

|  |  |
| --- | --- |
| Accès | administrateur du port (`is_port_admin`) et superutilisateur ; menu *Paramétrage* ; toute autre personne reçoit la page de connexion de l'administration |
| Outil | l'administration Django, en-tête *FLUXAA Port — paramétrage*, index *Paramétrage du port / Port settings* ; deux blocs : **Organisation du port** (`core` : ports, organisations, utilisateurs, postes / zones) et **Registre des escales** (`registry` : abonnements webhook, causes d'interruption, gabarits d'escale, navires, parties par défaut, points d'arrêt, types de demande, types de document, types de jalon, versions de gabarit) |
| Cloisonnement (`PortScopedAdmin`) | chaque liste et chaque formulaire sont restreints au port de l'administrateur ; les listes déroulantes vers un autre objet ne proposent que ceux du port ; le superutilisateur voit tout |
| Second facteur | lire est permis avec un mot de passe ; **ajouter ou modifier exige une vérification récente du second facteur** (`_recent_second_factor`, ENF-3.1) — sinon le formulaire est en lecture seule |
| Suppression | **jamais** : aucun objet de paramétrage ne se supprime (`has_delete_permission` = faux) ; on désactive (`is_active`) ; une version de gabarit publiée est figée |
| Traçabilité | chaque création ou modification d'un compte est journalisée (`user.administered`, journal des accès) et notifiée par courriel à la personne avec les champs changés ; les autres modifications restent dans l'historique de l'administration Django (`LogEntry`) |

*Capture d'écran : Administration — accueil — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Port — `/admin/core/port/<id>/change/`

|  |  |
| --- | --- |
| Champs | identité (code, nom, pays, fuseau, langue par défaut, actif — code, pays et actif en lecture seule pour l'administrateur du port) ; **Délais et seuils** : délai de contresignature (min ; passé ce délai un jalon non contresigné vaut contresignature tacite, EF-3.4), délai de rappel (h), escalade après retard (min ; une tâche bloquante en retard l'est immédiatement), tolérance bord / terre (%), seuil d'écart AIS (min), heure du résumé quotidien ; **Accès capitaine** : validité du lien après le départ (h), validité maximale (jours) ; **Annonces et tableau des escales (1.5)** : validité par défaut d'une annonce (jours, 15), validité maximale (jours, 90), *le tableau des escales montre la nature de la cargaison et le tonnage* (coché par défaut, comme la conférence de placement) ; **Conservation et sûreté** : conservation (années), courriel de l'autorité de sûreté (reçoit les notifications d'accès N4) ; **Eaux du port — tableau AIS** : les quatre limites du cadre (degrés décimaux), fond de carte facultatif (PNG ou JPEG couvrant exactement le cadre), positions AIS conservées (jours) ; **Assistance IA (EF-17)** : activée, référence de l'accord du port — réservées au superutilisateur (décision de gouvernance de l'opérateur) |
| Règles | un port ne se crée que par le superutilisateur (`bootstrap_ports`) ; l'administrateur du port ne voit que le sien |

*Capture d'écran : Administration — paramètres du port — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Organisations — `/admin/core/organization/`

|  |  |
| --- | --- |
| Liste | nom, nom court, nature, rôles, courriel, téléphone, actif ; filtres actif et nature ; recherche sur le nom, le nom court et la nature |
| Formulaire | port, nom, nom court, **nature de partie** (champ libre avec la liste de suggestions `PARTY_KINDS`, non exhaustive ; un libellé connu est normalisé en son code), **rôles que l'organisation peut tenir** (cases), courriel, téléphone, actif |
| Règles | une organisation invitée à la volée depuis une annonce ou un onglet Parties arrive ici avec son seul rôle : l'administrateur la complète (autres rôles, coordonnées) ; désactiver une organisation empêche toute nouvelle invitation sans toucher aux escales passées |

*Capture d'écran : Administration — organisations — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Utilisateurs — `/admin/core/user/<id>/change/`

|  |  |
| --- | --- |
| Liste | nom, courriel, organisation, rôles, second facteur, administrateur du port, actif ; filtres actif / administrateur / second facteur / intégration |
| Formulaire | courriel (identifiant), mot de passe, nom complet, organisation (du port), rôles (cases, limités aux rôles que l'organisation peut tenir — règle 5), langue, téléphone ; **Administration** : actif, administrateur du port, compte d'intégration et périmètres (superutilisateur seulement) ; **Notifications et sécurité** : résumé quotidien seulement, second facteur activé, dernière connexion (lecture seule) |
| Règles | le second facteur ne s'active que par la personne elle-même depuis *Mon compte* (l'administrateur ne peut que le **réinitialiser** en décochant la case : secret effacé, acte journalisé, courriel à la personne) ; aucune suppression : on désactive ; chaque modification est journalisée et notifiée |

*Capture d'écran : Administration — utilisateur — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Postes et zones — `/admin/core/berth/`

|  |  |
| --- | --- |
| Liste | code, nom FR, nom EN, nature (quai / appontement, rade, bouée SPM / CBM, zone STS), LOA maximale, tirant d'eau maximal, DWT maximal, natures de cargaison, récupération des vapeurs, actif ; filtres nature et actif |
| Formulaire | port, code, noms FR / EN, nature, **limites d'acceptation — comparées aux caractéristiques du navire par la grille de vetting (1.5)** : LOA maximale, tirant d'eau maximal, DWT maximal, largeur maximale, déplacement maximal, hauteur maximale du collecteur au-dessus de l'eau, pied de pilote minimal, âge maximal du navire, SWL minimale des grues, tirant d'air maximal ; **conditions d'exploitation** : limites météo, récupération des vapeurs, natures de cargaison traitées (vide = toutes ; `["LIQUID"]` pour un appontement pétrolier, `["CONTAINER", "RORO"]` pour un terminal à conteneurs) ; position (latitude, longitude, rayon en m pour une rade ou une zone) pour le tableau AIS, notes, actif |
| Règles | la nature d'un poste doit correspondre à la zone d'opération demandée ; les limites alimentent le formulaire *Limites du poste*, la **grille de vetting** (`VETTING_CHECKLIST` : chaque limite au regard de la donnée du navire, statut Y / N / K / Z, avis APTE / APTE SOUS VIGILANCE / INAPTE / NON ÉVALUÉ) et le contrôle d'acceptabilité |

*Capture d'écran : Administration — postes et zones — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Gabarits d'escale et versions — `/admin/registry/calltemplate/`, `/admin/registry/templateversion/<id>/change/`

|  |  |
| --- | --- |
| Gabarits | liste : code (M0, M1…M9, MA2, MA3, et depuis la 1.5 MB1, MB2, MC1, MG1, MR1, MX1), noms, nature (module / opération), **natures de cargaison concernées** (vide = toutes ; les gabarits du vrac liquide, du vrac sec, des conteneurs… ne sont proposés que pour leur nature), version publiée, actif ; versions en ligne (numéro, état, publication, notes, lien) ; action *Créer une version brouillon (copie de la version publiée) à modifier* |
| Version de gabarit | gabarit, numéro, état (brouillon / publiée / retirée), publication, publiée par (lecture seule), notes ; **tâches du gabarit** en ligne, modifiables seulement en brouillon : numéro et ordre, section FR / EN, intitulés FR / EN ; *Qui et comment* : rôle, nature (F fournir, R renseigner, D décider, C confirmer, S signer), signature conjointe, rôles cosignataires ; *Échéance (toujours relative)* : ancrage (ETA, ETB, ATB, T0, T1, ATD…) et décalage en minutes, libellés de délai ; *Criticité* : criticité (bloquante / normale), confidentialité, fondement du blocage, non-application permise, **feu vert** (1.5 : la tâche est affichée sur le panneau des feux verts de l'escale et sa partie peut la retirer avec un motif), **seulement pour ces natures de cargaison** (1.5 ; vide = toutes) ; *Complétée par* (replié) : code de type de demande et côté, codes de jalons, code de type de document, événement automatique, continue, par navire, natures de poste ; action *Publier la version brouillon sélectionnée (les nouvelles escales l'utiliseront)* |
| Règles | une version publiée ne se modifie plus : on crée un brouillon, on le modifie, on le publie ; les escales en cours gardent la version qu'elles ont prise (`CallTemplateUse`) ; la publication est refusée si la version est incohérente (`publish_version` : codes de tâches uniques, rôles valides, références aux types existants) ; une tâche bloquante ne peut venir que d'ici |

*Capture d'écran : Administration — gabarits d'escale — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Administration — version de gabarit et ses tâches — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Types de jalons — `/admin/registry/milestonetype/`

|  |  |
| --- | --- |
| Liste | numéro, code, libellés FR / EN, rôle émetteur (ou *origine* pour ATA, NOR, ATB… saisis par les rôles d'origine ; *système* pour les jalons enregistrés par la plateforme), point d'arrêt, actif ; filtres actif et émetteur |
| Formulaire | port, numéro, code, libellés, émetteur, **contresignataires** (cases), rôles contestataires (`*` = tous), saisie terrain permise, point d'arrêt gardant le jalon, ancre d'escale alimentée (ATA, ATB, T0, T1, ATD…), ordre, actif |

*Capture d'écran : Administration — types de jalons — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Types de demandes — `/admin/registry/requesttype/`, `/admin/registry/requesttype/<id>/change/`

|  |  |
| --- | --- |
| Liste | code, libellés, rôles demandeurs, autorités décideuses, confidentialité, actif ; filtres actif et confidentialité |
| Formulaire | port, code, libellés et descriptions FR / EN, **rôles demandeurs** et **autorités décideuses** (cases — un rôle ne peut être les deux), rôle exécutant (ordre de service), confidentialité de la demande et du motif de refus, contrôle d'acceptabilité (vetting), attribue un poste, heures de validité de l'autorisation, **schéma du formulaire** (`form_schema`, JSON : clé, type texte / zone de texte / liste / date-heure / nombre / case, libellés FR / EN, obligatoire, options), ordre, actif |
| Règles | le schéma génère le formulaire de l'onglet Demandes et les champs du formulaire *Réponse à une demande* ; chaque type décidé a son acte d'autorisation (`AUTH_<CODE>`) dans le catalogue des formulaires ; INS n'est jamais demandeur ni décideur |

*Capture d'écran : Administration — types de demandes — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

*Capture d'écran : Administration — un type de demande et son schéma — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Types de documents — `/admin/registry/documenttype/`

|  |  |
| --- | --- |
| Liste | code, libellés, confidentialité par défaut, **lecteurs** (1.4 : *toutes les parties* pour N1, la liste des rôles « + AGE, CAP, DIR, COM » sauf lecteurs limités), généré, connaissement, actif ; filtres actif, confidentialité, lecteurs limités |
| Formulaire | port, code, libellés, ordre, actif ; groupe **Qui émet, qui signe, qui lit** (texte d'aide sur N1 / N2 / N3) : **rôles émetteurs**, **signataires requis**, confidentialité par défaut, **lecteurs (N2)** (cases), **lecteurs limités à la liste ci-dessus** (1.4 : `readers_exact` — l'agence, la capitainerie, la direction et l'armateur ne sont plus ajoutés d'office ; réglage livré pour le certificat de qualité) ; conservation ; *généré* et *connaissement* en lecture seule |
| Règles | le verrou du connaissement ne se paramètre pas (`is_bill_of_lading` figé) ; un type généré ne reçoit pas de fichier libre : ses pièces viennent des formulaires ; les rôles émetteurs d'un type doivent couvrir les rôles des formulaires qui le produisent (test automatique) |

*Capture d'écran : Administration — types de documents — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Accès aux rapports — `/admin/registry/reportaccess/` (1.4)

|  |  |
| --- | --- |
| Liste | rapport (journal de pompage ; mesures et relevés de citernes validés ; liste de contrôle navire/terre ; tableau des escales du port ; depuis la 1.9 : chacun des neuf rapports du centre, la planification du port — plan des postes, mouvements du jour, météo —, la main courante de la capitainerie), rôles lecteurs, note ; filtre par rapport |
| Formulaire | port, rapport, **rôles lecteurs** (cases), note ; pas de suppression (une ligne par rapport et par port, créée à l'amorçage avec les défauts du catalogue) |
| Règles | c'est ici que le port décide **qui lit** le journal de pompage, les mesures et les relevés validés, la liste de contrôle et le tableau du port (EXG-Q-08) et, depuis la 1.9, chaque rapport du centre, le plan du port et la main courante (EXG-R-18, EXG-R-21 ; défauts au chapitre 4, § 4.11) ; l'administrateur du port lit toujours tous les rapports ; les documents (time sheet, rapport des faits, certificats) ont leurs lecteurs sur leur type de document ; le navire et le terminal lisent toujours ce qu'ils tiennent |

*Capture d'écran : Administration — accès aux rapports — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Points d'arrêt — `/admin/registry/holdpoint/<id>/change/`

|  |  |
| --- | --- |
| Liste | transition, tâches requises |
| Formulaire | port, transition (déclarer, feu vert, attribuer un poste, autorisation de mouvement, pilote à bord, accostage, début du transfert, accostage à couple, travaux à chaud, émission du connaissement, autorisation de départ, clôture…), **exigences** en ligne : gabarit et numéro de tâche bloquante requis (une ligne par tâche) |
| Règles | une transition par port ; l'évaluation (`holdpoints.evaluate`) nomme la tâche manquante et son rôle à chaque refus ; les règles non paramétrables (contestation ouverte, mesure incomplète, rapport des faits non signé, verrou du connaissement) s'ajoutent toujours |

*Capture d'écran : Administration — point d'arrêt — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Causes d'interruption — `/admin/registry/interruptioncause/`

|  |  |
| --- | --- |
| Liste | code, libellés, imputable à (navire, terre, tiers / externe, météo, ou aucune imputation), motif obligatoire, actif, ordre ; filtres imputation et actif |
| Règles | liste fermée proposée à la saisie d'une interruption (fiche et appli terrain) ; l'imputation alimente le time sheet et les statistiques de temps morts ; *Autre* exige un motif |

*Capture d'écran : Administration — causes d'interruption — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Abonnements webhook — `/admin/registry/webhooksubscription/`

|  |  |
| --- | --- |
| Liste | nom, adresse, actif, créé le |
| Formulaire | port, nom, adresse HTTPS, événements souscrits, actif ; **secret** généré et affiché en lecture seule (signature HMAC des livraisons, en-tête `X-Fluxaa-Signature`) |
| Règles | chaque livraison est tentée avec reprise ; le contenu suit le format de l'onglet API ; rien du domaine de sûreté n'est jamais livré |

*Capture d'écran : Administration — abonnements webhook — voir le catalogue des écrans (`fluxaa-port-ecrans.pdf`) ou l'onglet 2 de FLX-SPEC-003.*

### Autres écrans d'administration

Navires (`/admin/registry/vessel/` : nom, IMO, pavillon, type, DWT — complétés aussi à l'annonce), Parties par défaut (`/admin/registry/portdefaultparty/` : organisation et rôle invités automatiquement sur chaque escale — capitainerie, autorité, douanes-immigration-santé, sûreté, services nautiques ; jamais supprimées, désactivées par l'organisation), et, pour le superutilisateur, les ports et les comptes d'intégration.


## 8.11 Écrans de la version 1.9

Les écrans ajoutés par la version 1.9 (FLX-CDC-002 §6.16). Ils suivent les conventions du § 8.1 ; leurs captures sont dans le complément du catalogue des écrans (`fluxaa-port-ecrans-complement-1.9.pdf`).

### Connexion et second facteur — `/compte/connexion/`, `/compte/mfa/verifier/`, `/compte/mfa/activer/`, `/compte/`

|  |  |
| --- | --- |
| Accès | public pour la connexion ; la personne connectée pour les autres |
| Gabarit | `templates/core/auth_base.html`, commun aux trois pages d'entrée (`login.html`, `mfa_verify.html`, `mfa_setup.html`) : deux colonnes — à gauche la rade dessinée comme une carte marine (`templates/core/_chart.html`, SVG décoratif masqué aux lecteurs d'écran : sondes, isobathes, jetée, navires ; aucune photographie), à droite le panneau `.entry-panel` avec la marque, le commutateur FR / EN, le formulaire et le pied *registre opérationnel des escales* ; sous 860 px la carte devient un bandeau de 132 px au-dessus du panneau |
| Connexion (`login`) | *E-mail*, *Mot de passe*, *Se connecter* ; note : *après votre mot de passe, la plateforme demande un second facteur* ; sous *Pas de compte ?*, deux boutons : *Entrer avec un code d'accès* (capitaine d'un navire, ou partie invitée — `/bord/`) et *Vérifier une autorisation* (`/verifier/`) ; un échec ne dit jamais lequel des deux champs est faux ; après trop d'échecs : *Trop de tentatives infructueuses. Attendez jusqu'à quinze minutes avant de réessayer.* (10 par compte et par adresse, 30 par adresse, 50 par compte, sur 15 minutes) |
| Vérification (`mfa_verify`) | titre *Vérifiez votre identité* ; méthode **code par courriel** : *Nous avons envoyé un code à six chiffres à votre adresse électronique. Il est valable 10 minutes*, suivi de l'adresse masquée (`cap.*****@demo************`) ; méthode **application d'authentification** : *Ouvrez votre application d'authentification…* ; champ *Code à six chiffres* (`autocomplete="one-time-code"`), case *Se souvenir de cet appareil pendant 30 jours* avec sa précision *Se connecter depuis cet appareil ne redemandera pas de code. Une décision en demandera toujours un.*, bouton *Continuer* ; liens : *Pas de courriel reçu ? Envoyer un nouveau code*, *Recevoir plutôt un code par courriel* / *Utiliser plutôt votre application d'authentification* (selon ce que le port accepte et ce que le compte possède), *Installer une application d'authentification (fonctionne sans réseau, plus sûre que le courriel)* quand le compte n'en a pas, *Se déconnecter* |
| Règles | code par courriel : six chiffres, valable 10 minutes (`EMAIL_CODE_MINUTES`), utilisable une fois, seule son empreinte à clé est gardée (`EmailCode`) ; un nouvel envoi au plus toutes les 60 secondes et six par heure ; ouvrir de nouveau la page ne renvoie rien tant qu'un code valable attend ; **cinq codes faux en quinze minutes** suspendent la vérification du compte jusqu'à la fin de la fenêtre, pour l'application comme pour le courriel (compteur commun `mfa`) ; l'appareil mémorisé (`TrustedDevice`, cookie `fluxaa_device`, 30 jours réglables par `FLUXAA_MFA_REMEMBER_DAYS`, 0 = jamais) dispense du code **à la connexion** depuis ce navigateur, **jamais pour une décision** : toute décision renvoie ici (`?next=`), le code tapé vaut alors `FLUXAA_MFA_STEPUP_SECONDS` ; un port peut n'accepter que l'application (`Port.second_factor = TOTP_ONLY`) ; `FLUXAA_MFA_EMAIL=0` retire le code par courriel de toute l'installation ; un compte d'intégration n'en reçoit jamais ; chaque vérification est écrite au journal d'audit avec sa méthode |
| Mon compte (`profile`) | récapitulatif quotidien des tâches normales ; **double authentification** : application (*Active* / *Non active*, *Activer*, *Remplacer*), code par courriel (*Accepté* avec l'adresse masquée / *Non accepté par votre port*) ; **appareils mémorisés** (navigateur et système, mémorisé le, jusqu'au, dernière utilisation, *Oublier* ; *Les oublier tous*) ; jeton d'API (créé après un code récent, montré une fois, révocable) |

### Centre de rapports — `/rapports/`, `/rapports/<slug>/`, `/rapports/conserves/`, `/rapports/conserves/<reference>/`

|  |  |
| --- | --- |
| Accès | chaque rapport aux rôles que l'administrateur du port lui a ouverts (`ReportAccess`, codes `RPT_*` ; lecteurs par défaut au chapitre 4, § 4.11.1 ; écran de réglage au § 8.10 *Accès aux rapports*) ; l'administrateur du port les lit tous ; un rapport fermé au lecteur répond 404 |
| Centre (`centre`) | une carte par rapport ouvert au lecteur (titre, objet, envoi programmé en cours s'il y en a un) ; *Derniers rapports conservés* (les huit plus récents) et le lien *Tous les rapports conservés* |
| Rapport (`report`) | barre de choix selon le rapport : *Du* / *Au* avec les raccourcis *7 jours*, *30 jours*, *90 jours*, *Ce mois*, *Le mois dernier*, *Cette année* (30 jours par défaut, trois ans au plus), *Jour* (mouvements du jour), *Escale (référence)* (dossier d'escale), *Poste*, *Terminal*, *Agence*, *Nature de la cargaison*, bouton *Afficher* ; puis le papier : port, titre, sous-titre, choix retenus, **périmètre** (*Toutes les escales déclarées du port* pour l'administrateur du port ; pour tout autre lecteur *Les escales sur lesquelles <organisation> tient un rôle*), *calculé le … par …* ; sections de trois natures : chiffres clés (`kpis`), tableaux (`table`, lignes liées à l'escale, ligne de total), textes (`text`) ; pied : **empreinte SHA-256** du contenu (code, titre, sous-titre, choix, sections) |
| Actions | *Imprimer* (feuille du navigateur, sans barre ni filtres), *PDF* (`?format=pdf`), *Classeur (.xlsx)* (`?format=xlsx`, une feuille par tableau), *Conserver ce rapport* (`action=archive`), envoi programmé (`action=subscribe` : *Chaque jour*, *Chaque semaine (le lundi)* ou *Chaque mois (le 1er)*, *à partir de* telle heure du port ; *Arrêter l'envoi*, `action=unsubscribe`), *Commentaire de l'assistant* (`action=comment`, quand l'assistant est activé pour le lecteur ; le commentaire vaut pour les choix affichés) ; chaque lecture et chaque export sont écrits au journal d'audit |
| Les neuf rapports | `situation` — Situation journalière du port (navires à quai, en rade, attendus et partis ; demandes en attente de décision, tâches bloquantes en retard, incidents ouverts) ; `escale` — Dossier d'escale (de l'annonce au départ : temps, parties, tâches, jalons, demandes, documents, arrêts, quantités) ; `activite` — Activité du port (escales, tonnages, attente en rade, durées, interruptions, décisions et tâches sur une période) ; `terminal` — Rapport du terminal (chiffres bord, terre et inspecteur, écart, durées de transfert, cadences, arrêts par cause) ; `securite` — Sécurité du port (incidents par catégorie et gravité, actions de suivi, exercices et réunions, respect des cycles) ; `durees` — Comparaison des durées d'escale (attente, temps à quai, transfert net et cadence, poste par poste et terminal par terminal) ; `mouvements` — Mouvements du jour (arrivées, accostages, déhalages et départs, avec les pilotes, remorqueurs et équipes affectés) ; `conformite` — Conformité des navires (certificats à renouveler, inspections à bord et retenues, résultats des contrôles de listes) ; `facturation` — Faits de facturation des escales (par escale partie : navire, temps, cargaison, mouvements faits et moyens nautiques, services exécutés, droits de port calculés au barème — le même contenu que `GET /api/v1/billing-facts/`) |
| Rapports conservés (`runs`, `run`) | liste filtrée par rapport (`report`) et par texte (`q` : référence, titre, choix, auteur) : référence `RPT-<port>-<année>-<numéro à cinq chiffres>`, rapport, sélection, conservé le, par, empreinte ; un rapport conservé est relu **tel qu'il était** (ses données sont celles du jour où il a été conservé), l'empreinte est recalculée à l'ouverture et comparée ; *Imprimer*, *PDF*, *Classeur (.xlsx)*, *Le recalculer aujourd'hui* ; il est relu par son auteur et par les collègues de la même organisation qui tiennent les mêmes rôles |
| Règles | un rapport ne montre jamais plus que l'application : `calls_in_scope(actor)` (jamais un brouillon), puis les droits de chaque donnée ; les tableaux qui servent à conduire le port (retards, cycles) sont réservés à la capitainerie, à l'autorité portuaire et à la direction ; l'envoi programmé conserve le rapport et envoie un **lien**, jamais les chiffres ; un rapport conservé n'est ni modifié ni supprimé |

### Finances — `/finances/`, `/finances/bareme/`, `/escales/<pk>/proforma/`, `/escales/<pk>/compte/`, `/escales/<pk>/compte/piece/<line_id>/`, `/escales/<pk>/staries/`

|  |  |
| --- | --- |
| Accès | barème : tout compte du port ; pro forma : agence, armateur ou affréteur, capitainerie, autorité portuaire, direction, sur les escales qu'ils voient ; compte d'escale : **l'agence qui le tient et son mandant (armateur ou affréteur partie à l'escale), personne d'autre** — 404 pour tout autre rôle, port compris, et pour le mandant tant que rien ne lui a été envoyé ; staries : agence, armateur ou affréteur de l'escale |
| Accueil (`hub`) | titre *Finances des escales* ; pour le mandant *Comptes définitifs en attente de votre approbation* ; *Comptes d'escale* (ceux que l'agence tient, ceux adressés au mandant : escale, navire, état, prévisionnel, provision, définitif, solde ; recherche et filtre d'état dans la page) ; pour l'agence *Vos escales sans compte* (en cours, ou parties depuis moins de 45 jours : *Ouvrir le compte*) ; *Pro forma des droits de port* (les 25 dernières escales du lecteur) ; lien vers le *Barème du port* et le nombre de ses lignes |
| Barème (`tariff`) | lignes en vigueur par section (*Droits de port*, *Pilotage*, *Remorquage*, *Lamanage*, *Marchandise et terminal*, *Honoraires d'agence*, *Équipage et intendance*, *Fournitures et services*, *Autre*) : code, libellé, **assiette en toutes lettres** (*Par escale (forfait)*, *Par unité de jauge brute (GT)*, *Par unité de jauge brute et par jour au port*, *Par mètre de longueur hors tout et par heure à quai*, *Par tonne de marchandise*, *Par heure à quai*, *Par mouvement — 2 par escale ordinaire*, *Par unité*), taux écrit comme la langue l'écrit, minimum de perception, *s'applique à* (natures de cargaison et zones en toutes lettres, *toute cargaison* à défaut) ; recherche et filtre de section dans la page ; l'administrateur tient le barème dans `/admin/finance/tariffitem/` |
| Pro forma (`proforma`) | chiffres de l'escale (navire, jauge brute, longueur, jours au port, heures à quai, tonnes) ; tableau *Droits de port d'après le barème du port* : section, droit, assiette, quantité lue, taux, montant, remarque *minimum de perception appliqué*, total ; note *calculé d'après les heures estimées* ou *d'après les heures réelles* ; *Droits non calculés* avec ce qui manque (jauge, longueur, quantité) ; mention *ce n'est pas une facture : la facture du port fait foi* ; impression, PDF, classeur |
| Compte d'escale (`account`, `voucher`) | état (*En préparation*, *Prévisionnel envoyé*, *Compte définitif envoyé*, *Contesté par le mandant*, *Approuvé par le mandant*) ; lignes par section : prévu, définitif, fournisseur, n° et date de facture, pièce jointe, note ; totaux, provision demandée et reçue, solde ; actions de l'agence : *Ouvrir le compte* (devise), *Ajouter une ligne* et *Enregistrer la ligne* avec sa pièce, *Retirer la ligne* (une ligne du prévisionnel envoyé reste, avec un définitif à 0 et sa raison), puis sous *Étapes du compte* : *Envoyer le prévisionnel au mandant* avec la provision demandée, *Enregistrer la provision reçue*, envoyer le compte définitif (chaque ligne porte alors un montant définitif) ; *Votre réponse au compte définitif*, pour le mandant : *Approuver le compte définitif*, *Contester le compte* (motif, *Envoyer la contestation à l'agence*) ; *Lire la pièce avec l'assistant* (proposition des valeurs de la ligne, à vérifier puis enregistrer) ; *Historique du compte* (ouverture, envois, provision, contestation, approbation) ; papiers `?paper=pda` et `?paper=fda` ; chaque pièce est servie par `voucher` aux deux seuls lecteurs |
| Staries (`laytime`) | titre *Simulateur de staries* ; *Heures du registre* (NOR, amarrage, début et fin du transfert, arrêts) ; *Termes de la charte-partie*, la **vôtre** : staries allouées en heures, ou quantité et cadence par jour ; délai de préavis (6 h par défaut) ; début du décompte (*NOR + délai de préavis, ou début du transfert s'il est antérieur*, *Amarré*, *Début du transfert*) ; surestaries et dépêche par jour, devise ; quels arrêts comptent, selon le côté : *au navire*, *à la terre*, *à la météo*, *à un tiers*, *non précisé* ; *Lire mes clauses avec l'assistant* (texte collé de la charte-partie : chiffres proposés, à vérifier) ; *Calculer* ; *Résultat* : début et fin, heures comptées et exclues, chiffres clés (allouées, utilisées, gagnées ou en surestaries, montant), tableau des arrêts avec le côté **en toutes lettres** ; le décompte imprimable (`?paper=1`) ; *Conserver le scénario* (nommé ; *Scénarios conservés par votre organisation*, *Oublier*) ; **Proposer le décompte à l'autre partie** (une fois le transfert terminé, escale non clôturée) : dépose le PDF sous les documents de l'escale (`LAYTIME_STATEMENT`, N3, lu par les deux parties, à signer par l'autre) ; une nouvelle proposition remplace la précédente tant qu'elle n'est pas signée |
| Règles | la plateforme n'émet aucune facture, ne détient aucun paiement, ne tranche jamais entre deux décomptes ; le mandant ne lit jamais un montant définitif avant l'envoi du compte définitif ; une simulation n'est lue par personne d'autre que son organisation tant qu'elle n'est pas proposée ; sur une escale clôturée la proposition n'est plus offerte et la page le dit |

### Planification du port — `/port/planification/`, `/port/mouvements/`, `/port/main-courante/`, `/port/meteo/`, `/escales/<pk>/planification/`

|  |  |
| --- | --- |
| Accès | plan, mouvements, météo : les rôles que le port a ouverts au code `PORT_PLAN` de `ReportAccess` (par défaut tous les rôles du port : chacun lit le plan, la capitainerie le tient — chapitre 4, § 4.11.2 ; qui écrit quoi : chapitre 3, § 3.4) ; main courante : code `WATCH_LOG` (par défaut capitainerie, autorité portuaire, direction) ; 404 sinon |
| Plan des postes (`plan`) | frise par poste sur 3, 7 ou 14 jours (`day`, `days` ; *précédent*, *suivant*) : séjours attribués, séjours demandés, indisponibilités, marque de l'instant présent ; **Ce qui se chevauche** (deux navires au même poste, un navire et une indisponibilité) ; **Postes demandés alors qu'ils sont tenus** (qui demande, de quand à quand, qui tient le poste et jusqu'à quand) ; *Arrivées : l'heure déclarée, l'heure calculée, l'heure demandée* : ETA déclarée par l'agence, heure calculée d'après l'AIS (distance à la station de pilotage ÷ vitesse, position de moins de 2 h, navire à plus de 3 nœuds) et écart en heures, heure demandée par la capitainerie avec son motif et l'accusé du navire ; *Navires au mouillage* : position donnée, rayon, dernière position AIS (moins de 45 minutes) et distance ; *Postes indisponibles* : *Rendre un poste indisponible pour une période* (poste, du, au, nature : *Maintenance*, *Travaux*, *Dragage*, *Météo*, *Autre* ; motif), *Rouvrir* — par la capitainerie ou l'autorité portuaire ; les escales dont le séjour recoupe l'indisponibilité sont prévenues |
| Sur la page d'une escale (`call_action`, bloc `planning/_call.html`) | mouvements de l'escale ; *Demander une heure d'arrivée* (capitainerie : heure future et motif ; l'agence ou le capitaine en accuse réception par *Le navire l'a reçue* ; la capitainerie la retire par *Lever*) ; *Donner une position de mouillage* (capitainerie : latitude, longitude en degrés décimaux, rayon de 50 à 5 000 m, 300 m par défaut ; *Libérer*) ; **Ordonner un mouvement d'urgence** (capitainerie seule, second facteur : *Accostage*, *Déhalage* ou *Appareillage du quai*, de, vers, motif d'au moins 10 caractères, heure de l'ordre s'il est saisi après coup — ni future, ni vieille de plus de 24 h) ; bandeau tant que l'ordre tient, puis *à régulariser* ; *Rédiger le compte rendu qui le régularise* (capitainerie ou autorité portuaire, 30 caractères au moins, écrit une fois : *Régulariser*) |
| Mouvements du jour (`movements`) | jour choisi (`day`) : heure, mouvement (*Arrivée (en rade)*, *Accostage*, *Déhalage*, *Appareillage du quai*, *Départ*), navire et escale, de → vers, moyens affectés, état (*Planifiée*, *Confirmé par les services nautiques*, *Faite*, *Annulée*), marque d'urgence ; services nautiques, capitainerie et autorité portuaire : *Planifier un mouvement* (référence de l'escale, nature, heure, de, vers), *Proposer les mouvements d'après les heures estimées des escales* (arrivée, accostage et appareillage, là où aucun mouvement n'existe), *Affecter* (moyens, heure, note : *Enregistrer*, ou *Enregistrer et confirmer* — l'agence, le terminal et la capitainerie sont alors prévenus), *Faite*, *Annuler le mouvement* (motif) ; registre *Pilotes, remorqueurs, équipes et vedettes* (*Pilote*, *Remorqueur*, *Équipe de lamanage*, *Pilotine / vedette* : nom, précision, hors service du … au … et pourquoi) ; un moyen hors service à cette heure, ou déjà pris sur un mouvement à moins de 90 minutes, est signalé — l'affectation est enregistrée quand même |
| Main courante (`watch`) | titre *Main courante de la capitainerie* ; registre chronologique que la capitainerie et l'autorité portuaire écrivent (*Porter à la main courante*) et ne corrigent pas, imprimable : catégorie (*Événement*, *Consigne*, *Information*, *Relève de quart*), escale liée (référence), texte, auteur, rôle, heure ; la **relève de quart** garde la situation du port à cet instant : navires à quai, en rade, attendus, partis, mouvements dans les 12 heures, postes indisponibles, niveau de sûreté ; recherche (`q` : texte, auteur, référence d'escale ; `category`, `date_from`, `date_to`), 300 entrées au plus |
| Météo aux postes (`weather`) | *Derniers relevés*, par poste : le dernier relevé des 12 dernières heures qui s'y applique — le sien, à défaut celui du port — (vent, rafales, direction, houle, courant, visibilité ; source), limites que le port a fixées au poste, dépassement nommé avec la valeur et la limite (les rafales se lisent contre leur propre limite, à défaut contre celle du vent ; la visibilité est un plancher) ; *Saisir un relevé* : capitainerie, autorité portuaire, terminal, services nautiques ; les relevés d'une station arrivent par `POST /api/v1/weather/` ; un dépassement alerte l'escale à quai (terminal, capitaine, capitainerie, agence), **au plus une alerte par escale toutes les trois heures** ; un relevé vieux de plus de 2 h est gardé et n'alerte personne |
| Règles | une alerte d'attribution (limites du poste dépassées, poste tenu, poste indisponible) ne bloque pas : la capitainerie décide ; l'ordre d'urgence tient lieu de l'autorisation de mouvement pendant 12 h, ne lève rien d'autre (un départ du port garde son congé, une retenue garde le navire), est annoncé à toutes les parties et écrit au journal et à la main courante ; sans compte rendu après 24 h, rappel à la capitainerie et à la direction ; l'escale ne se clôture pas tant qu'il n'est pas régularisé |

### Conformité des navires — `/conformite/`, `/conformite/listes/`, `/conformite/listes/<pk>/`, `/escales/<pk>/conformite/`, `/navires/<pk>/certificats/`

|  |  |
| --- | --- |
| Accès | capitainerie, autorité portuaire, sûreté, direction, administrations, agence, terminal — chacun sur les escales qu'il voit ; 404 pour les autres rôles |
| Accueil (`hub`) | titre *Conformité des navires en escale*, pour les escales en cours du lecteur : *Navires retenus*, *Certificats à renouveler* (expirés ou expirant avant le départ : navire, certificat, échéance, escale ; recherche et filtre dans la page), *Contrôles avec correspondance*, *Dernières inspections à bord* (40 au plus) ; liens vers les *Listes de contrôle* |
| Certificats (`certificate`, sur la fiche du navire) | bloc *Certificats du navire* : certificat (vingt natures : immatriculation, classification, franc-bord, sécurité de construction, du matériel d'armement, radioélectrique, gestion de la sécurité ISM, document de conformité, sûreté ISPS, IOPP, IAPP, ISPP, eaux de ballast, CLC, soutes, P&I, travail maritime, aptitude chimiques-gaz, jaugeage, *Autre certificat* à nommer), numéro, délivré par, délivré le, expire le, état (*valide*, *expire sous 30 jours*, *expiré*, *sans date* ; *expire avant le départ* se lit sur la page d'une escale et à l'accueil de la conformité, où l'échéance est comparée au départ prévu), saisi par, mention *lu sur un document, validé* ; *Saisir ou renouveler un certificat* (un renouvellement remplace le certificat de la même ligne, le précédent est gardé dans l'historique du registre), *Retirer* : agence, capitainerie, autorité portuaire ; les certificats validés à partir d'un document lu par l'assistant entrent au registre |
| Listes (`lists`, `list_detail`) | *Liste de sanctions* ou *Navires non reçus (port ou terminal)* : nom, source, à qui elle est, inscriptions en vigueur ; les listes du port sont tenues par la capitainerie, l'autorité portuaire ou la sûreté et lues aussi par la direction, les administrations et les agences ; un terminal tient **sa** liste de navires non reçus, lue par lui, la capitainerie et l'autorité portuaire ; *Créer une liste* ; page d'une liste : inscriptions (navire, n° OMI, société, référence, motif, inscrit le), recherche (`q`) et vue (`state` : en vigueur, retirées, toutes), *Ajouter une inscription*, *Coller plusieurs inscriptions* (une par ligne : OMI ; navire ; société ; motif ; référence ; date), *Retirer* (l'inscription reste au registre, marquée retirée), suspendre la liste |
| Sur la page d'une escale (`call_action`, bloc `compliance/_call.html`) | **contrôle de listes** : le navire est comparé à chaque liste en vigueur par n° OMI, par nom, par les noms de son propriétaire et de son gérant ; *Contrôler de nouveau le navire sur les listes* (capitainerie, autorité portuaire, sûreté, agence de l'escale) ; *Conclure sur ce contrôle* (capitainerie, autorité portuaire, sûreté) : *Écarté (ce n'est pas ce navire)* ou *Confirmé (ce navire figure sur la liste)*, avec la note de ce qui a été vérifié ; **inspections à bord** (*Enregistrer une inspection à bord*) : nature (*Contrôle par l'État du port*, *État du pavillon*, *Société de classification*, *Inspection de sécurité du terminal*, *Douane*, *Santé*, *Autre*), autorité, inspecteur, résultat (*En cours*, *Aucune déficience*, *Déficiences à lever*, **Retenue**), nombre de déficiences, constats, actions ; bandeau *Navire retenu* et *Lever la retenue* (note) |
| Règles | une correspondance ne refuse rien d'elle-même : un nom seul est une homonymie tant qu'une personne n'a pas conclu ; un terminal n'enregistre que sa propre inspection de sécurité et n'ordonne jamais de retenue ; une **retenue** (capitainerie, autorité portuaire, administrations, sûreté ; motifs obligatoires) refuse le congé de départ tant qu'elle n'est pas levée par une autorité ; un certificat expiré ou expirant avant le départ est signalé une fois par escale à l'agence et à la capitainerie |

### Terminal — `/terminal/controles/`, `/escales/<pk>/parcelles/`

|  |  |
| --- | --- |
| Contrôles du terminal (`checks`) | réservé au terminal (404 sinon), *Ajouter un contrôle* : les contrôles que **son** organisation ajoute à la liste navire/terre de ses escales, partie T *Exigences propres du terminal* (codes `T.1`, `T.2`…) : texte en français et en anglais (l'un des deux suffit), qui répond (le navire, le terminal, les deux conjointement), *valeur à saisir* (convenue une fois, avant le transfert) ou oui / non, *répété pendant le transfert* ; un contrôle à la fois « valeur » et « répété » est refusé avec son motif ; modifier, désactiver ; les contrôles sont copiés dans la liste à son ouverture : une liste signée reste telle qu'elle a été signée |
| Parcelles (`parcels`) | titre *Parcelles de cargaison*, imprimable ; lues par ceux qui voient toute l'escale ; *Ajouter une parcelle*, une ligne par qualité, destinataire ou connaissement : produit, quantité déclarée et unité, chargeur, destinataire, n° de connaissement, quantité au connaissement, quantité reconnue (outturn), arrimage, note ; totaux dans l'unité de l'escale et écart avec la quantité déclarée de l'escale ; l'agence de l'escale déclare, le terminal complète ; *Retirer la parcelle* la marque retirée ; plus rien n'est saisi sur une escale clôturée |
| Règles | le connaissement n'est pas émis avant le reçu de bord là où les opérations en prévoient un et où le port garde le verrou (`Port.mates_receipt_lock`, actif par défaut) ; les relevés de jaugeage automatique d'un terminal arrivent par `POST /api/v1/atg/` (compte d'intégration du terminal, portée `atg`) et entrent dans les mesures de l'escale comme relevés de la terre, en attente de la validation de l'inspecteur |

### Filtres ajoutés aux écrans existants

Envoyés au serveur — liste des escales (`/escales/`) : `q` (référence, navire, n° OMI, voyage), `scope` (*en cours* / *toutes*), `status`, `berth` (un poste ou une nature de poste), `operation` (module d'opération), `cargo`, `agency`, `eta_from`, `eta_to`, `late=1` ; navires (`/navires/`) : `q`, `kind` (type), `flag` (pavillon), `state` (*en escale*, *fiche incomplète*) ; notifications (`/notifications/`) : `q`, `state` (*non lues*, *bloquantes*), `date_from`, `date_to` ; rapports conservés : `report`, `q` ; main courante : `q`, `category`, `date_from`, `date_to` ; inscriptions d'une liste : `q`, `state` ; incidents, activités et actions de sécurité : leurs vues marquées (`nav.viewtabs`), qui gardent les filtres d'une vue à l'autre.

Appliqués dans la page (barre `.listfilter.inpage`, sans rechargement, mention *Aucune ligne ne correspond*) — onglets de l'escale : Tâches (texte, rôle, état, *bloquantes*, *en retard*), Documents (texte, état, émetteur), Demandes (texte, état), Jalons (texte, émetteur, contresignatures), Journal (texte, rôle, *refus* ; journal des accès : texte, acte) ; espace sûreté (texte, nature, état) ; tableau AIS (texte, navires rattachés ou non à une escale) ; finances (comptes : texte, état ; escales du pro forma : texte) ; barème (texte, section) ; conformité (certificats : texte, état).

### Escale clôturée

Une escale close, archivée, rejetée, annulée ou expirée ne reçoit plus rien à la main : l'onglet Documents remplace *Fournir un document* par la mention que l'escale est clôturée, la page d'un formulaire se lit et s'imprime sans bouton de dépôt, les staries ne proposent plus de décompte, les parcelles et les inspections ne se saisissent plus. L'acte écrit de la décision qui a clos ou rejeté l'escale y est déposé : c'est le dernier document qu'elle reçoit.

## 8.12 Interface « Vigie » (version 1.11)

La version 1.11 redessine les écrans sans en changer l'adresse, les rôles, les données ni les actions : tout ce qui précède reste exact, sauf la mise en forme décrite ici. Les captures de la 1.11 sont livrées à part, dans les deux thèmes.

### Thème clair, thème sombre — `POST /compte/theme/`

|  |  |
| --- | --- |
| Accès | public (comme `/compte/langue/`) : la page de connexion offre le choix |
| Commande | formulaire `.langswitch.themeswitch` : deux boutons `name="theme"` `value="light"` / `value="dark"` (*Clair*, *Sombre*), `aria-pressed` sur le thème en cours ; champ caché `next` |
| Effet | cookie `fluxaa_theme` (un an, `HttpOnly`, `SameSite=Lax`, `Secure` avec le cookie de session) puis renvoi vers `next` s'il est sur le site, sinon `/` ; une valeur inconnue vaut `light` ; `GET` répond 405 |
| Lecture | `core.context_processors.theme_of` → variable `THEME` → `<html data-theme="…">` et `<meta name="theme-color">` ; une valeur de cookie inconnue n'est jamais écrite dans la page |
| Règles | le choix est celui de l'**appareil**, pas du compte ; rien n'est écrit en base ni au journal ; l'impression rétablit les couleurs claires |

### Gabarit — `templates/base.html`

| Zone | Contenu |
| --- | --- |
| Colonne (`header.topbar`) | marque → tableau de bord ; carte du port (deux lettres du code, nom, `code — fuseau`) ; menu : *Tableau de bord*, *Escales*, *Navires*, groupes **Port**, **Rapports**, **Sécurité** (`details.navgroup`, ouvert quand il contient la page courante), *Finances*, *Assistant*, *Paramétrage* selon les droits ; l'entrée courante porte `aria-current="page"`, un fond et un trait rouge ; pied : langue, thème, *Se déconnecter* |
| Rail (961 – 1 599 px) | la colonne fait 76 px : marque, tuile du port, icônes, déconnexion ; elle s'ouvre par-dessus la page sous le pointeur ou quand un de ses éléments a le focus ; les libellés restent dans la page pour les lecteurs d'écran |
| Barre de page (`.toolbar`) | cloche (`a.toolbell`, compteur des notifications non lues), personne (`a.userchip` : initiales, nom, organisation, rôles) ; masquée sous 961 px, où la barre repliée de la 1.9 les porte |
| Visiteur sans compte | `body.plain` : pas de colonne ni de barre de page ; la barre du haut porte la marque, le port, la langue, le thème et, pour le titulaire d'un lien, son nom et *Quitter* |
| Icônes | dessinées par la balise `{% icon "nom" %}` (`apps/registry/templatetags/fluxaa.py`, vingt-cinq tracés), toujours à côté d'un mot, masquées aux lecteurs d'écran ; aucune bibliothèque ni police d'icônes |

### Tableau de bord — `/`

| Zone | Contenu |
| --- | --- |
| Situation du port (`section.hero.on-dark`) | heure du port et date ; quatre compteurs dans l'ordre du passage — *Attendus*, *En rade / en approche / en déhalage*, *À quai / en opération*, *Partis (24 h)* — ; **Plan des postes — 72 heures** avec sa légende (*Réel*, *Estimé*, *Transfert en cours*, *Actualisé chaque minute*) |
| Plan | mêmes données qu'avant (`build_plan`) ; nouveautés : les barres d'une ligne qui se chevauchent prennent des **lignes séparées** (`plan_lanes` : `bar.lane`, `bar.top`, hauteur de la ligne du poste) ; un transfert en cours porte sa **part écoulée** (`bar.elapsed`, pleine) et son départ estimé ; une barre de moins de 14 % de la largeur a le **nom du navire à côté d'elle** (avant elle dans la seconde moitié du plan, après elle dans la première ; la place du nom compte dans le calcul des lignes) ; étiquette *maintenant* ; passé assombri ; sous 720 px : deux repères d'échelle, pas de nom à côté des barres |
| À quai / en opération | une fiche par navire : nom → escale, référence, statut ; type et pavillon, cargaison et quantité, poste, agence, arrivée (ATA), amarrage (ATB), début du transfert (T0), fin (T1) ou départ estimé (ETD) avec sa distance ; *Passage jusqu'ici* (les segments de la bande de passage) ; *Ouvrir le dossier* |
| Attendus | une ligne par escale : jour (tuile), navire, référence, zone ou poste, statut, heure et distance (« dans 5 h », « retard de 2 h ») ; lien *Conférence de placement* |
| En rade, Partis | listés seulement quand ils ne sont pas vides (leur nombre est toujours dans les compteurs) |
| Vos prochaines tâches | douze au plus, par échéance : navire → onglet Tâches, code, rôle, intitulé en deux parties, *Bloquante*, niveau d'alerte, échéance et distance ; nombre de tâches en retard ; pour une agence, le nombre de brouillons |
| Indicateurs | les sept indicateurs des 90 derniers jours : libellé, chiffre, unité, jauge pour un pourcentage ; info-bulle = escales sources |
| Comportement | inchangé : `#board` rechargé par HTMX toutes les 60 s (`_dashboard_body.html`) |

### Dossier d'escale — `/escales/<id>/`

| Zone | Contenu |
| --- | --- |
| Tête (`div.callhead.on-dark`) | référence, voyage, gabarits ; navire et statut ; IMO, pavillon, type, agence ; escale liée ; accès partiel ou lecture seule ; boutons (*Appli terrain*, *Rapport des faits*, *Formulaires*, *Export*, *Parcelles*, *Droits de port*, *Compte d'escale*, *Staries* selon les droits) ; faits (`dl.callfacts` : poste, cargaison, quantité, validité de l'annonce) ; bande de passage (`.strip`, légende en classes) ; heures (`dl.anchors`) |
| Sous la tête | ce que dit la planification du port (`planning/_call.html`) et la conformité du navire (`compliance/_call.html`), chacun dans une carte ; puis les onglets (`nav.tabs`) |
| Aperçu — points d'arrêt | `ol.gates` : une porte par transition, dans l'ordre de l'escale, *Ouverte* (coche) ou *Bloqué* (cadenas) ; `ul.blocked` : pour chaque porte bloquée, les tâches manquantes (code, intitulé, rôle) et les raisons — le même contenu que le tableau de la 1.10 |
| Aperçu — feux verts | une tuile par feu vert (voyant, partie, état, intitulé, auteur et heure, actions) ; en tête, « n sur m donnés » |
| Formulaires, appli terrain | même tête sombre (`.callhead.on-dark`, `.fieldhead.on-dark`) |

### Connexion et pages d'entrée — `templates/core/auth_base.html`

La carte de la rade est sombre dans les deux thèmes ; elle porte la marque et la devise *Keeping Africa Moving* (masquées sous 860 px, où la marque passe dans le panneau). Le panneau porte la langue, le thème, le formulaire ; le bouton principal de chaque page d'entrée est le bouton rouge (`.btn.cta`).

### Couleurs et marque

| Règle | Mise en œuvre |
| --- | --- |
| Jetons | toutes les couleurs sont des variables déclarées dans `:root` (thème clair) et redéfinies pour `:root[data-theme="dark"], .on-dark` |
| Rouge de marque `#8D0104` | le logo, la page courante (trait du menu, soulignement de l'onglet), les liens qui agissent et **le** bouton principal d'une page (`.btn.cta`) ; jamais un statut |
| Statuts | un mot et un signe (`chip done / late / hold…`), sur leur palette propre, dans les deux thèmes |
| Contrastes | couleurs de texte mesurées à 4,5:1 au moins contre leurs fonds dans les deux thèmes |
| Impression | couleurs claires quel que soit le thème ; colonne, barre de page, onglets et boutons masqués |

