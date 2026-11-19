# Journal des versions

Chaque livraison est consignée ici (FLX-CDC-002 §8, méthode de travail) : version, date, ce qui change pour les
utilisateurs, ce qui change pour l'exploitant (migrations, variables, services), et les tests qui le couvrent.

## 1.9 — 19 novembre 2026

Ce que le port attendait autour du registre des escales : une connexion plus simple, des rapports à lire et à imprimer, l'assistant pour tous les rôles, les finances de l'escale, la planification du port, la conformité des navires, les outils du terminal, des filtres de recherche partout — et l'essentiel des exigences du cahier des charges qui restaient « à développer » (FLX-CDC-002 §6.16, EXG-R-17 à EXG-R-24 ; EXG-M-01 à EXG-M-16, dont ce qui reste à faire est listé plus bas, sans arrondi). La livraison se termine par une relecture de toute l'application, écran par écran, en français et en anglais, à l'ordinateur et au téléphone : ses corrections sont listées plus bas, y compris celles de défauts anciens.

Pour les utilisateurs :

* **Connexion** (EXG-R-17) : page d'entrée à l'identité FLUXAA. Le second facteur se donne par l'application d'authentification ou par un **code à six chiffres envoyé au courriel du compte** (*Recevoir plutôt un code par courriel* ; valable 10 minutes, une fois, un envoi par minute au plus) — chaque port l'accepte ou non. *Se souvenir de cet appareil pendant 30 jours* dispense du code **à la connexion** depuis ce navigateur, **jamais pour une décision** : décider demande toujours un code. *Mon compte* liste les appareils mémorisés et les oublie.
* **Centre de rapports** (EXG-R-18, menu *Rapports*) : neuf rapports calculés du registre à l'ouverture — *situation journalière*, *dossier d'escale*, *activité du port*, *rapport du terminal*, *sécurité du port*, *comparaison des durées d'escale*, *mouvements du jour*, *conformité des navires*, *faits de facturation*. Chacun se filtre (période, poste, terminal, agence, nature de cargaison), se lit à l'écran, s'**imprime** en A4 (en-tête, date de calcul, auteur, périmètre, empreinte), se prend en **PDF** ou en **classeur .xlsx**, se **conserve** tel qu'il est aujourd'hui (numéroté, empreinte SHA-256, relu à l'identique) et se **fait envoyer** chaque jour, semaine ou mois (un lien vers le rapport conservé, jamais les chiffres). Un rapport ne montre jamais plus que l'application : les escales de l'organisation du lecteur ; tout le port pour son administrateur. L'administrateur décide quel rôle lit quel rapport.
* **Assistant pour tous les rôles** (EXG-R-19, optionnel) : questions sur le registre dans les droits de chacun, *point du jour* personnel, traduction français ↔ anglais, premier jet d'un retour d'expérience d'incident, d'un compte rendu de réunion ou d'exercice, commentaire d'un rapport, lecture d'une facture pour le compte d'escale et des clauses de staries d'une charte-partie. Toujours une proposition relue par une personne, jamais une décision, jamais une donnée de sûreté ; plafond mensuel par port.
* **Finances de l'escale** (EXG-R-20, menu *Finances*) : **barème du port** publié sur la plateforme et **pro forma des droits de port** de chaque escale ; **compte d'escale** que l'agence tient pour son mandant — prévisionnel envoyé, provision demandée et reçue, lignes définitives avec leurs pièces, compte définitif **approuvé ou contesté par le mandant** —, lu par eux deux seulement ; **simulateur de staries** privé de l'organisation qui le lance, compté sur les heures du registre, et — quand elle le choisit — **décompte proposé à l'autre partie**, déposé sous les documents de l'escale et signé (EXG-M-05). La plateforme n'émet aucune facture, ne détient aucun paiement et ne tranche jamais entre deux décomptes.
* **Planification du port** (EXG-R-21, menu *Port*) : **plan des postes** (escales qui tiennent ou demandent un poste, indisponibilités, chevauchements, postes demandés alors qu'ils sont tenus) ; **alerte à l'attribution** quand le navire dépasse les limites du poste, qu'un autre navire le tient ou qu'il est indisponible — l'alerte ne bloque rien, l'autorité qui attribue décide (EXG-M-01, M-03) ; heure d'arrivée **calculée d'après l'AIS** à côté de l'ETA déclarée, et **heure d'arrivée demandée** par la capitainerie ; **position de mouillage** avec cercle d'évitage et alerte de dérive (EXG-M-02) ; **mouvements du jour** avec pilotes, remorqueurs, lamaneurs et vedettes affectés et confirmés (EXG-M-12) ; **main courante** de la capitainerie avec relève de quart ; **météo aux postes** en regard des limites que le port a fixées, relevés saisis ou reçus d'une station par l'API (EXG-M-14).
* **Mouvement d'urgence** (EXG-M-08) : incendie, météo, sûreté, avarie — la capitainerie ordonne le mouvement depuis la page de l'escale (second facteur) ; l'ordre tient lieu d'autorisation de mouvement pendant douze heures, toutes les parties sont prévenues, et l'escale ne se clôture pas avant que la capitainerie ait rédigé le compte rendu qui le régularise.
* **Conformité des navires** (EXG-R-22, menu *Sécurité*) : **registre des certificats** sur la fiche du navire, échéances comparées au départ prévu (EXG-M-04) ; **listes de sanctions** suivies par le port et **listes des navires non reçus** du port ou d'un terminal, contrôle automatique de tout navire déclaré, correspondances examinées par la capitainerie, l'autorité portuaire ou la sûreté ; **inspections à bord** et **retenue** — aucun congé de départ tant qu'elle n'est pas levée (EXG-M-06) ; **fiche du navire** qui rassemble ses escales dans le port, ses inspections et retenues et son registre de certificats (EXG-M-13, en partie : voir plus bas).
* **Terminal** (EXG-R-23) : **contrôles propres du terminal** ajoutés à la liste navire/terre de ses escales ; **parcelles de cargaison** par qualité, destinataire ou connaissement, avec quantité reconnue et écart (EXG-M-10) ; relevés de jaugeage automatique reçus par l'API ; **verrou du reçu de bord** avant le connaissement, réglable par port (EXG-M-09).
* **Filtres de recherche** (EXG-R-24) : sur la liste des escales (navire, état, poste, cargaison, agence, opération, dates, retard), les navires, les notifications ; dans la page pour les longues listes d'une escale (tâches, documents, demandes, jalons, journal) et pour les registres (espace sûreté, barème, comptes, certificats, tableau AIS) — la sélection est gardée le temps de la session du navigateur, et un compteur dit combien de lignes restent.
* **Sept demandes complémentaires** (EXG-M-07) : prolongation de séjour en rade ou changement de position de mouillage, opération au mouillage, travaux sous-marins, essais machine, accès des personnes et des véhicules en zone portuaire (décidée par la sûreté, N3), avitaillement, **assistance médicale ou évacuation sanitaire** (saisit l'autorité sanitaire, N3, à traiter en trente minutes) — chacune avec son formulaire, son autorité et son acte écrit déposé de lui-même.
* **Faits de facturation** (EXG-M-11) : par escale partie, le navire, ses temps, la cargaison, les mouvements faits avec les moyens qui les ont servis, les services exécutés et les droits de port au barème — au centre de rapports et par l'API (`GET /api/v1/billing-facts/`).
* **Indicateurs complémentaires** (EXG-M-16) : séjour au port de l'arrivée au départ, préavis donné par l'annonce, arrivée par rapport à la dernière estimation, accostage dans la fenêtre de son autorisation, lettres de protêt et contestations par terminal.
* **Téléphone** : sous 860 px le menu et la ligne du compte se replient derrière un bouton ; la barre tient en une ligne de 52 pixels de haut (elle en occupait 260).
* **Démonstration** : les deux ports reçoivent un barème, un compte d'escale avec sa provision, des moyens nautiques et des mouvements, une indisponibilité de poste, une heure d'arrivée demandée, un mouillage surveillé, des relevés météo dont un au-delà de sa limite, une main courante, des certificats dont un qui expire avant le départ, une correspondance de liste à examiner, une inspection, des contrôles de terminal, des parcelles, deux demandes complémentaires, deux incidents, un exercice tenu, une réunion convoquée, un rapport conservé et un abonnement.

Ce qui reste à développer des exigences EXG-M-01 à EXG-M-16 du cahier des charges (le détail, exigence par exigence, est dans `docs/TRACABILITE_CDC.md`) :

* **EXG-M-01** : les restrictions d'une décision de poste ou de mouvement (jour seulement, marée, pied de pilote, remorqueurs, vitesse, sens unique) s'écrivent dans ses conditions, en texte libre — pas encore en champs structurés paramétrés par port.
* **EXG-M-04** : pas de date de visa ; liste des natures de certificat fixée dans le code ; pas de pièce jointe à la saisie d'un certificat.
* **EXG-M-09** : la chaîne documentaire de la cargaison n'est pas présentée en séquence dans l'onglet Documents.
* **EXG-M-10** : les mesures et les documents ne se rattachent pas encore à une parcelle.
* **EXG-M-13** : les acceptations de vetting, incidents, contestations, protêts et refus de point d'arrêt ne sont pas rassemblés sur la fiche du navire.
* **EXG-M-14** : l'orage n'est pas une grandeur relevée ; l'interruption pour cause météo n'est pas proposée avec sa cause préremplie.
* **EXG-M-16** : débit réel contre débit déclaré ; incidents et refus de point d'arrêt par poste et par partie ; liste des escales derrière chaque indicateur.
* Compléments mineurs : position de mouillage reprise dans l'acte (M-02), rang dans la file d'attente (M-03), nature « vetting » d'une inspection et lien avec son rapport (M-06), incident posé comme jalon et avis à la sûreté (M-08), état des autorisations sur chaque ligne des mouvements du jour (M-12).

Corrections de la relecture (défauts de la 1.9 en cours de construction et défauts plus anciens) :

* **Cases à cocher des demandes** (depuis la 1.6) : une réponse oui / non cochée à l'écran sur le formulaire d'une demande était enregistrée « non » — la page envoyait une valeur que l'action ne lisait pas. Sans effet visible jusqu'ici, bloquant dès qu'une confirmation est obligatoire (isolement des prises d'eau avant des travaux sous-marins). Corrigé ; le test rejoue désormais la valeur même que la page envoie.
* **Dates impossibles** (depuis la 1.2) : une date bien formée mais inexistante (31 février) dans un filtre, un formulaire ou un appel de l'API provoquait une erreur serveur à seize endroits ; elle est maintenant ignorée ou refusée avec un message.
* **Textes gardés en deux langues** : le journal, les alertes et les notifications gardent un texte français et un texte anglais ; plusieurs y écrivaient un libellé dans la langue de celui qui agissait (état d'une escale, décision, nature de cargaison, limite d'un poste…). Chaque texte est maintenant écrit dans sa langue.
* **Libellés figés dans la langue de l'installation** (depuis la 1.5) : les niveaux d'accès d'une partie (« accès complet », « lecture seule », accès partiels) s'affichaient en français à un lecteur anglais ; de même les titres des familles d'incident, le poste et les opérations proposés pour une étape, les liens des formulaires et les textes de référence des activités (désormais tenus dans les deux langues).
* **Escale clôturée** : une partie pouvait encore déposer un formulaire sur une escale clôturée (depuis la 1.4) ; ni document ni formulaire ne s'y déposent plus à la main, et les pages le disent au lieu d'offrir ce qui serait refusé. L'acte écrit d'une décision qui clôt ou rejette une escale reste déposé : c'est sa trace.
* **Heures de la sécurité du port** (depuis la 1.7) : les heures saisies sur les pages des incidents et des activités étaient lues en UTC alors que les pages les affichent à l'heure du port — sans effet à Freetown et à Lomé, fausses d'une heure ou plus ailleurs. Elles sont lues à l'heure du port ; trois mentions « UTC » inexactes sont retirées.
* **Pages de la sécurité du port** : boutons d'action empilés au lieu d'être côte à côte, chiffres de l'accueil en colonne — remis en ligne et en tuiles ; une activité qui a eu lieu se disait « Bloquée » en français (au lieu de « Tenue ») ; un second enregistrement du compte rendu effaçait les personnes présentes ; les vues *ouvertes / faites / annulées* et *à venir / tenues* sont des onglets qui marquent la vue courante et gardent les filtres ; une recherche lancée depuis *à venir* cherche partout.
* **Liens d'action illisibles** : « Retirer », « Lever », « Oublier », « ✕ » s'affichaient en gris très clair sur fond blanc ; ils ont la couleur des liens.
* **Barème** : la page montrait les codes du catalogue (LIQUID, JETTY), « nombre ci-dessous » — une formule du formulaire d'administration — et des taux à quatre décimales ; un taux d'un million se serait écrit `1.25e+06`. Libellés en toutes lettres, « par mouvement — 2 par escale ordinaire », chiffres écrits comme la langue les écrit.
* **Staries** : le côté auquel un arrêt est imputable s'affichait par son code (SHORE) à l'écran et sur le papier remis à l'autre partie ; le titre du décompte gardait le point décimal en français.
* **Imputation d'un arrêt ailleurs que dans les staries** (depuis la 1.6) : la page des statistiques, le rapport des faits, le rapport d'opération du terminal et trois rapports du centre (activité du port, rapport du terminal, dossier d'escale) montraient le code du registre (SHORE, SHIP, WEATHER, THIRD) ; ils disent « la terre », « le navire », « la météo », « un tiers » à l'écran et dans les rapports, « terre / shore » sur les papiers imprimés dans les deux langues. L'export CSV des statistiques et l'API gardent le code.
* **Contrôles du terminal** : un contrôle « valeur à saisir » coché « répété pendant le transfert » perdait la seconde case en silence ; le refus est dit avec son motif.
* **Météo** : les rafales étaient comparées à la limite de vent même quand le poste a une limite de rafales ; les limites s'affichent avec leur nom.
* **Plan des postes** : un poste demandé alors qu'il est tenu n'était visible que par deux barres superposées ; il est dit en toutes lettres.
* **Alerte à l'attribution d'un poste** : elle prévenait la capitainerie, l'agence et le terminal de ce qui se chevauche ou dépasse les limites, mais pas l'autorité portuaire, qui attribue le poste ; elle la prévient aussi.
* **Schéma de l'API** : la description du paramètre `cargo` des faits de facturation nommait un code qui n'existe pas (`DRY_BULK` au lieu de `DRY`).
* **Plan des postes du tableau de bord** (défaut de la 1.9 en construction, vu à la relecture des captures d'écran) : l'écran de planification réutilisait les noms de styles du plan « 72 heures » du tableau de bord, qui s'en trouvait écrasé contre la marge — voies sans largeur, barres réduites à une lettre. Les styles de la planification sont rangés sous une classe à eux (`.planboard`) ; un test refuse désormais qu'une section de la feuille de style redéfinisse un sélecteur d'une autre, et le test par les écrans mesure la largeur des deux plans. Sur téléphone, ce plan n'affiche plus que trois repères d'heure au lieu de sept qui se chevauchaient ; une barre « poste demandé » garde un texte lisible au survol.
* **Graphiques des statistiques** (depuis la 1.6) : pour un petit nombre d'escales, la graduation « 1 » était tracée à la hauteur de la plus grande barre et les suivantes sortaient du cadre — chaque graduation est à la hauteur de sa valeur ; les valeurs prennent la virgule décimale en français.
* **Notes de l'assistant** : une règle de style égarée dans la section des rapports changeait la couleur et les marges de toutes les notes de l'assistant (résumés des échanges, premiers jets) — retirée.
* **Libellés et chiffres relevés sur les captures d'écran** : le pro forma des droits de port gardait « nombre ci-dessous » dans sa colonne *Assiette* (la formule du formulaire d'administration, déjà retirée du barème) ; dans l'historique d'un compte d'escale, la provision reçue s'affichait « 23242.00 USD » au lieu de s'écrire comme les autres montants ; le bouton de la demande d'heure d'arrivée s'appelait « Demande » — il dit « Demander cette heure » ; sous l'attente moyenne du rapport d'activité, la médiane gardait le point décimal en français.
* **Démonstration** : un accostage confirmé à un poste occupé, une main courante qui contredisait la situation, un incident déclaré « à 21 h 40 » quelle que soit l'heure du chargement, des escales passées toutes annoncées le jour même — rendus cohérents.

Pour l'exploitant :

* **Migrations** : `core.0010` à `core.0015` (codes par courriel, appareils mémorisés, second facteur par port, plafond de l'assistant, devise du barème, station de pilotage, verrou du reçu de bord), `registry.0022` à `registry.0025` (accès aux rapports, natures d'alerte ; `0025` ajoute la sûreté aux émetteurs de l'acte d'autorisation des ports déjà installés), `ai.0004`, `safety.0002` (texte de référence anglais, rempli depuis le catalogue quand le port n'a pas réécrit le sien), et les applications nouvelles `reporting.0001`, `finance.0001`, `planning.0001`–`0002`, `compliance.0001`, `terminal.0001`. Aucune opération manuelle : `migrate` puis `bootstrap_ports` (rejoué par le conteneur à chaque démarrage) installent les sept types de demande, le type de document du décompte de staries et les accès aux rapports sans toucher au paramétrage existant.
* **Dépendances** : `openpyxl` (classeurs) et `reportlab` (PDF des rapports, polices standard seulement).
* **Variables** (facultatives) : `FLUXAA_MFA_EMAIL` (1 par défaut ; 0 : jamais de code par courriel) et `FLUXAA_MFA_REMEMBER_DAYS` (30 ; 0 : pas d'appareil mémorisé). Le courriel sortant doit être configuré pour que les codes arrivent.
* **Paramétrage du port** (administration) : second facteur accepté, plafond mensuel de l'assistant, devise et lignes du barème, station de pilotage, limites météo de chaque poste, verrou du reçu de bord, accès aux rapports par rôle.
* **Planificateur** : étapes nouvelles `reports` (rapports programmés), `anchorages` (dérive au mouillage), `certificates` (échéances), `emergencies` (ordres d'urgence à régulariser).
* **API** : `POST /api/v1/weather/` (relevés d'une station), `POST /api/v1/atg/` (jaugeage automatique d'un terminal), `GET /api/v1/billing-facts/` (portée `billing` pour un compte d'intégration) ; schéma OpenAPI régénéré (82 opérations).
* `static/css/fluxaa.css` et `static/js/app.js` modifiés : rechargement forcé du navigateur après la mise à jour.
* **Démonstration locale sous Windows** : l'installation locale n'envoie aucun courriel ; `CODES-DEMO.cmd` affiche désormais, sous les codes de l'application d'authentification, le code « envoyé par courriel » relu dans le journal du service web (`deploy/windows/courriels.ps1`, chargé à part : s'il échoue, les autres codes restent affichés). Ce script n'a pas pu être exécuté ici faute de Windows : à défaut, le code se lit par `docker compose logs web`.

Tests : 319 tests automatisés (217 en 1.8), dont `tests/test_signin.py` (10), `tests/test_reporting.py` (13), `tests/test_ai.py` (17), `tests/test_finance.py` (7), `tests/test_planning.py` (11), `tests/test_compliance.py` (4), `tests/test_terminal.py` (4), `tests/test_filters.py` (20), `tests/test_backlog19.py` (22), `tests/test_stylesheet.py` (2). Le test par les écrans (`scripts/test_interface.py`, installation neuve, second facteur imposé) passe de 256 à **296 vérifications, toutes réussies** : il gagne une section 1.9 de 40 vérifications — connexion par code reçu par courriel et appareil mémorisé, rapports, finances, planification, conformité, terminal, filtres, compléments du cahier des charges, téléphone, anglais — et ouvre les pages nouvelles avec douze comptes (onze rôles et une seconde agence), le capitaine entré par code et un visiteur sans compte. C'est ce test qui a trouvé le défaut des cases à cocher des demandes.

## 1.8 — 13 novembre 2026

Les documents émis se remplissent, se modifient, se signent et se soumettent en ligne ; chaque rôle a la main sur ses tâches (FLX-CDC-002 §6.15, EXG-R-16).

Cette livraison remplace la première livraison 1.8 du même jour, après une relecture complète de la 1.7 et de la 1.8 (corrections ci-dessous). Les migrations sont les mêmes (`registry.0020`, `registry.0021`) : une installation de la première livraison se met à jour comme d'habitude, sans autre opération.

Pour les utilisateurs :

* **Formulaires à remplir** : à l'édition, chaque formulaire standard s'affiche comme un formulaire (*Formulaires › Remplir et soumettre*, ou depuis la tâche « fournir un document ») — champs, cellules vides des tableaux, lignes vierges et cases des listes de contrôle (☐ ✔ ✘ n/a) à saisir. Ce que le registre connaît est déjà renseigné : un **champ** prérempli peut être corrigé (pastille *corrigé* ; le document déposé montre la valeur corrigée et, à côté, celle du registre) ; les **lignes qu'un tableau tient du registre** (jalons, relevés, journal de pompage) ne se retouchent pas dans le formulaire — elles se corrigent à leur source —, seules leurs cellules vides se remplissent.
* *Enregistrer le brouillon* (repris plus tard, partagé par l'organisation ou propre au lien d'accès) ; *Soumettre* : dépôt dans les documents de l'escale comme document généré (empreinte SHA-256) ; *Soumettre et signer* : signature électronique aussitôt, manuscrite facultative ; *Modifier (nouvelle version)* : la nouvelle édition repart de la dernière de la même partie et devient la version suivante de **son** document, l'ancienne reste lisible. Une autre partie qui dépose le même formulaire (le navire après le terminal, un second inspecteur) dépose le sien — elle n'est plus refusée.
* **Signatures** : celles du bloc de signature du formulaire, pour les rôles **présents sur l'escale** (le navire toujours), plus celles que le port exige pour ce type de document ; un rôle absent n'est pas attendu. La tâche « fournir un document » est faite au dépôt, sauf si le port exige des signatures pour ce type : elle l'est alors à la dernière. Le document est figé quand tous ont signé.
* La **liste de contrôle navire/terre** (ISGOTT, BLU, manutention) garde sa page, où chaque bord répond pour lui-même : le formulaire y conduit.
* **Documents** : l'émetteur **annule** un document déposé par erreur, avec un motif tracé et affiché ; un formulaire déposé se **modifie** depuis sa ligne (*Modifier (nouvelle version)*).
* **Tâches — chaque rôle a la main** : une tâche « fournir un document » ouvre le formulaire à remplir (ou le dépôt d'un fichier, ou la génération du rapport des faits) ; un rôle qui prend part à une tâche sans l'exécuter voit **qui l'exécute** et la **contresigne ou la conteste** une fois faite (bouton nouveau, la contestation ouvre un différend) ; un rôle qui suit un jalon enregistré par un autre (jaugeages, draft survey, début et fin d'opérations) voit qui l'enregistre et, s'il en est contresignataire, contresigne le jalon ; la reconnaissance de la NOR (terminal, armateur) se fait en contresignant son jalon ; les services nautiques exécutent les ordres qui leur sont adressés ; le feu vert du mandant renvoie au bloc des feux verts. Aucun bouton ne propose plus un acte que le serveur refuserait (« Marquer fait » d'un co-rôle sur une tâche de saisie, « Signer » de la NOR, dépôt d'un fichier pour un document généré), et seul un co-rôle est invité à contresigner : une partie qui voit une tâche ouverte à toutes (la lettre de protêt) voit qui la fournit, sans promesse de contreseing.
* Le propriétaire/affréteur (dossier STS, mandat du POAC) et la capitainerie (plan de déhalage d'urgence d'un accostage à couple) fournissent le document de leur propre tâche.
* Une confirmation est demandée avant de soumettre, de signer, d'abandonner un brouillon ou de contester.

Corrections de la première livraison 1.8 :

* **Valeurs saisies** : elles étaient rangées par position ; qu'une ligne s'ajoute au registre (un jalon, un relevé) et une valeur tapée dans un tableau pouvait glisser sur la ligne voisine. Chaque valeur est désormais attachée à ce qu'elle renseigne (le champ, la ligne, la colonne).
* **Deuxième partie** : une autre partie qui déposait le même formulaire était refusée (« seul l'émetteur publie une nouvelle version ») ; chacune a maintenant son document et ses versions.
* **Signatures attendues** : un formulaire attendait la signature de rôles absents de l'escale, et la tâche « fournir un document » restait ouverte faute d'elle ; seuls les rôles présents sont attendus, et la tâche est faite au dépôt (ou à la dernière signature si le port en exige pour ce type).
* **Boutons manquants** : le contreseing ou la contestation d'une tâche faite, et l'annulation d'un document, existaient côté serveur sans bouton à l'écran ; ils sont à l'écran.
* **Boutons refusés** : « Marquer fait » offert à un co-rôle, « Signer » sur la reconnaissance de la NOR, dépôt d'un fichier offert à qui n'émet pas le document — retirés ; promesse de contreseing faite à une partie qui n'est pas co-rôle — retirée.
* **Confirmations** : celles posées sur un bouton (soumettre, signer, contester) n'étaient pas demandées ; elles le sont.
* La page de remplissage occupe toute la largeur (les tableaux à sept colonnes et plus étaient serrés dans 760 px).

Corrections de la relecture de la 1.7 :

* **Niveau de sûreté** : fixer un niveau avec une **fin prévue** provoquait une erreur serveur (date sans fuseau) ; la fin prévue se saisit à l'heure du port, s'affiche avec le niveau et dans l'historique, et, une fois passée, ceux qui fixent le niveau en sont **rappelés une fois** — la plateforme ne baisse jamais le niveau d'elle-même. L'API refuse une date illisible.
* **Déclaration de sûreté** : les activités préremplies d'après les opérations de l'escale étaient fausses pour quatre modèles (le transbordement M3 proposait « vrac solide », le déballastage M5 « provisions », l'escale technique M8 « navire à navire », l'accostage à couple M9 « soutage ») ; corrigé — M3 cargaison liquide et navire à navire, M8 personnes et provisions, M9 accostage à couple, M5 rien d'office — et les escales de vrac, marchandises diverses, conteneurs et rouliers ont désormais leurs activités. L'alerte « navire à navire » ne se déclenche plus pour une escale technique ; elle se déclenche pour un accostage à couple. Le jumelage de l'escale (partenaire de transfert, navire à couple) coche aussi l'activité correspondante. Le motif A/5.2.5 (« navire à navire avec un navire **sans plan de sûreté approuvé** ») était coché d'office pour toute opération navire à navire ou à couple : le registre ne sait pas si l'autre navire a un plan approuvé — le motif n'est plus précoché, la question reste posée par l'alerte ; seul le niveau de sûreté du port (un fait) précoche son motif.
* **Fréquences des activités** : un intervalle de 0 jour était accepté et rendait l'ébauche du programme sans fin ; il faut désormais de 1 à 3 650 jours, et un type à 0 est traité comme sans cycle.
* **Invitation `.ics`** : lignes repliées à 75 octets (RFC 5545), sans couper un caractère.
* **Déclaration d'incident** : pour les catégories à signaler sur-le-champ, l'invitation à prévenir la capitainerie disait « dans les 0 h » ; elle dit « sur-le-champ, d'abord par VHF ou téléphone ».
* Le catalogue compte **25** types d'activité (et non 26 comme écrit dans la 1.7).
* Le test par les écrans parcourt aussi, pour chaque rôle, les pages des navires et de la sécurité du port avec leurs filtres, et les formulaires à remplir.

Pour l'exploitant :

* Migrations `registry.0020` (modèle `FormEntry`) et `registry.0021` (émetteurs ajoutés aux types `STS_DOC` et `DOUBLE_BANKING_DOC` déjà installés, sans toucher au reste du paramétrage). Nouveau module `services/forms/fill.py`, écran `/escales/<id>/formulaires/<code>/remplir/`. Le planificateur gagne l'étape `security_level` (rappel de la fin prévue d'un niveau de sûreté). `static/js/app.js` modifié : relancer `collectstatic` au déploiement (fait par les scripts de démarrage). Aucune variable nouvelle.

Tests : `tests/test_form_fill.py` (15), `tests/test_task_actions.py` (9) — dont la vérification, pour **chaque tâche de chaque gabarit**, que le rôle auquel elle est assignée dispose de l'acte qui l'achève ; `tests/test_dos.py` (9, dont le niveau de sûreté avec fin prévue par la page et par l'API, et les activités préremplies par opération) ; `tests/test_safety.py` (22, dont les fréquences).

## 1.7 — 13 novembre 2026

La fiche navire, les tirants d'eau, la déclaration de sûreté et la sécurité du port (FLX-CDC-002 §6.14, EXG-R-12 à EXG-R-15).

Pour les utilisateurs :

* **Fiche navire complète** (EXG-R-12) : LHT, longueur entre perpendiculaires, bau, creux, jauge brute et nette, port en lourd, **déplacement au tirant d'eau d'été**, déplacement lège, TPC, classe, club P&I, compagnie, agent de sûreté de la compagnie (CSO) et certificat ISSC. Saisie à l'annonce d'un navire nouveau, puis sur la page du navire (menu *Navires*) : l'agence tient les fiches de ses escales, la capitainerie toutes. Les chiffres **impossibles sont refusés** (bau ≥ LHT, jauge nette > jauge brute, déplacement lège ≥ déplacement, tirant d'eau d'été ≥ creux) ; les chiffres inhabituels sont signalés pour confirmation. Chaque changement est inscrit au journal.
* **Tirants d'eau à l'arrivée, en opération et au départ** (EXG-R-12) : avant, arrière, milieu (facultatif), déplacement et densité de l'eau, par phase ; chaque déclaration est conservée, la dernière de chaque phase fait foi ; déclarés par l'agence ou le capitaine, relevés par le pilote, le terminal, le port ou l'inspecteur (source indiquée). La plateforme **calcule** : tirant d'eau moyen (moyenne des moyennes avec le milieu), assiette, tolérance d'eau peu salée, comparaison à la ligne de charge d'été, à la limite du poste, au **pied de pilote** (profondeur du poste − tirant d'eau, au zéro des cartes) et la cohérence avec la quantité déclarée (hors prestataire). Un dépassement de limite avertit la capitainerie et l'agence ; il ne refuse rien : l'autorisation reste la décision de la capitainerie.
* **Déclaration de sûreté (DoS)** (EXG-R-13, SOLAS XI-2/9, Code ISPS A/5 et appendice 1) : demandée depuis l'escale (*Sûreté de l'escale*), préremplie, avec les motifs du Code, les activités couvertes, les niveaux du navire et de l'installation, la période (ou une déclaration continue, plafonnée par le port), les onze tâches de sûreté de l'appendice 1 assurées par l'installation, le navire ou les deux, l'annexe, les contacts. **Conservée dans l'espace sûreté chiffré** (aucune trace dans l'aperçu, le journal, les exports) ; le côté navire (agence, capitaine par son lien) la lit, la modifie et signe pour le navire ; l'agent de sûreté de l'installation l'accuse, la complète et signe pour l'installation (second facteur). **Toute modification après signature rend les deux signatures caduques.** Conservation selon la durée du port.
* **Niveau de sûreté du port** (ISPS A/4) : fixé par l'autorité de sûreté, la capitainerie ou l'autorité portuaire (second facteur), avec son motif et son échéance ; historique conservé ; chaque escale en cours en est prévenue.
* **Sécurité du port** (EXG-R-14, EXG-R-15) — nouveau menu :
  * **Déclaration d'incident à toutes les rubriques des textes** : 30 catégories (abordage, contact, échouement, incendie, envahissement, avarie de propulsion, rupture d'amarres, pollution, marchandises dangereuses, cargaison et conteneurs perdus, blessure, décès, homme à la mer, transfert de pilote, santé publique, équipement, danger pour la navigation, presque-accident…) ; le formulaire n'affiche que les rubriques de la catégorie, tirées de SOLAS (I/21, II-1, II-2, III, V/20, V/23, V/31), MARPOL (annexes I–VI, protocole I), OPRC, ISM §9, MLC 2006 (règle 4.3), RSI 2005 et du Code d'enquête MSC.255(84) — conditions, situation du navire, dommages, pollution, personnes, intervention, avis donnés, preuves à conserver (VDR, AIS, vidéo, journaux), enquête et causes. **Gravité** selon la classification de l'OMI plus le presque-accident ; délai d'avis à la capitainerie propre à chaque catégorie, déclaration tardive signalée.
  * **Incidents de sûreté (ISPS)** — accès non autorisé, arme, passager clandestin, menace, piraterie (MSC.1/Circ.1333), alerte SSAS, manquement au plan, cyber, contrebande, surveillance suspecte, sabotage : **déposés dans l'espace sûreté chiffré** par n'importe quel acteur du port, avec ou sans escale ; le registre n'en garde ni journal, ni notification, ni ligne.
  * **Conduite d'un incident** : pris en charge, enquête, actions correctives avec responsable et échéance, partage avec une autre partie, reclassement motivé, notes internes, clôture avec cause (obligatoire pour un incident grave) et enseignements ; l'historique est en ajout seul ; statistiques (presque-accidents par événement avec conséquences, délai de prise en charge, déclarations tardives, actions en retard).
  * **Exercices, formations, audits, inspections et réunions** : catalogue de 25 types propre à chaque port (exercices de sûreté tous les trois mois et en vraie grandeur chaque année — ISPS B/18.5 et B/18.6 —, lutte antipollution OPRC, incendie, évacuation, homme à la mer, médical, matières dangereuses, urgence STS / accostage à couple, essai des communications, formations, audits du PFSP, comités de sûreté et de sécurité-santé-environnement, communauté portuaire, pré-opération / SIMOPS, retour d'expérience, cellule de crise) ; **fréquences ajustables** par le port ; planification, convocation (invités par rôle), report, annulation, ordre du jour, présence, compte rendu, grille d'évaluation des exercices, **décisions transformées en actions** ; **situation de chaque cycle** (à jour, bientôt dû, en retard, écart dépassé, jamais tenu) ; **programme annuel ébauché** en un clic ; invitation `.ics` ; scénario et évaluation d'un exercice de sûreté **réservés** à l'organisateur, à l'agent de sûreté et à la capitainerie.
  * **Touches spéciales** : *Cellule de crise* (convoquée en 30 minutes depuis l'incident) et *Retour d'expérience* (préparé en un clic, rattaché à l'incident) ; rappels à J−7 et J−1, actions en retard, incidents non pris en charge dans le délai, cycles en retard (hebdomadaire) par le planificateur.
* API : `GET/POST /api/v1/safety/incidents/`, `GET …/incidents/{id}/`, `GET …/incident-categories/` (rubriques de chaque catégorie), `GET/POST …/safety/activities/`, `GET …/activities/{id}/`, `GET …/safety/compliance/` ; `GET/POST /api/v1/vessels/`, `GET/PATCH …/vessels/{id}/`, `GET/POST …/calls/{ref}/draughts/`, `…/calls/{ref}/security/dos/`, `…/secure/items/{ref}/dos/`, `…/security-level/`.

Recherche et filtres : les listes de la sécurité du port se cherchent et se filtrent — incidents (texte libre sur la référence, le titre, le navire, le lieu et le récit ; catégorie, gravité, état, période, préavis tardif), activités (texte libre, type, état, période, famille ; la recherche porte sur toutes les dates) et actions (texte libre, responsable, origine incident ou activité, en retard) ; le nombre de résultats est affiché et « Effacer » remet la liste entière.

Pour l'exploitant :

* Migrations `core.0008`, `core.0009`, `registry.0019`, `secure.0003`, `safety.0001` (déclencheurs d'ajout seul sur les tirants d'eau, les changements de niveau et l'historique des incidents ; aucune suppression sur les autres tables). Nouvelle application `apps.safety` (menu *Sécurité du port*, route `/securite/`). Aucune variable nouvelle.
* Le catalogue des types d'activité s'installe par port au premier usage ; ce que le port a réglé n'est jamais écrasé. Les fréquences sont des valeurs de départ tirées des textes : le port les ajuste aux exigences de son autorité désignée (*Sécurité du port › Exercices et réunions › Fréquences*).
* Le planificateur (`run_scheduler`) gagne l'étape `safety`.

Tests : `tests/test_vessel_draughts.py` (10), `tests/test_dos.py` (7), `tests/test_safety.py` (21).

## 1.6 — 13 novembre 2026

L'annonce s'adapte à l'opération (FLX-CDC-002 §6.13, EXG-R-11).

Pour les utilisateurs :

* **Questions propres à chaque modèle d'opération** sur le formulaire d'annonce : dévoilées par le coche du modèle, obligatoires seulement alors, typées (nombre à virgule accepté, date-heure du port), gardées sur l'escale par modèle (*Aperçu › Déclaré à l'annonce*), reprises à la reprise d'une annonce et copiées au partenaire d'un STS ou d'un accostage à couple ; seize fiches livrées (M1 à M9, MA3, MB1, MB2, MC1, MG1, MR1, MX1), adaptables par le port.
* **Demandes préremplies depuis l'annonce** (soutage, ballast, dégazage, travaux, immobilisation, relève, zone STS, accostage à couple, mouillage), signalées comme telles sur la ligne de la tâche et dans l'onglet Demandes — à vérifier avant transmission. **Chaque demande ne reprend que les réponses de son opération** (le modèle dont une tâche la lève) : une clé de même nom dans un autre modèle n'est pas reprise — le volume de ballast n'est pas un volume de déchets, la durée d'un accostage à couple n'est pas celle d'une immobilisation. La demande d'acceptation du navire s'ouvre avec le produit, la quantité et le poste de l'annonce, et les trois dernières cargaisons déclarées. Un nombre décimal déclaré (450,5 t) préremplit la demande en français comme en anglais.
* **Ce que l'agence déclare à l'annonce se lit comme le produit et la quantité** : par les parties qui lisent l'escale entière, pas par un prestataire — ni sur l'aperçu, ni par l'API, ni par le préremplissage ; il lit ce qui le concerne dans la demande qui lui est adressée. Les nombres déclarés s'écrivent dans la langue du lecteur (1 200 ; 450,5).
* **Accostage à couple nommé à l'annonce** (module M9) : position de ce navire (extérieur / intérieur) et l'autre navire — une escale du port de n'importe quelle agence (vue sur la conférence de placement), un navire enregistré ou nouveau dont l'escale est créée sous son agence ; lien réciproque entre escales de la même agence, à sens unique vers l'escale d'une autre agence jusqu'à l'autorisation d'accostage à couple de la capitainerie ; l'agence, le capitaine et la capitainerie de l'autre escale avertis aussitôt ; l'en-tête et l'aperçu montrent la configuration.
* **Transbordement avec le navire-mère d'une autre agence** : l'escale partenaire se choisit aussi parmi les escales des autres agences que la conférence de placement montre en rade ou en zone STS ; elle est **nommée, jamais ouverte** — son agence, son capitaine et la capitainerie avertis —, le rôle inverse (livre / reçoit) est pris d'office, le lien reste *à confirmer* jusqu'à l'autorisation de zone et de fenêtre STS, et rien du dossier désigné (journal de pompage) n'est lu avant ; une escale peut être désignée par plusieurs navires (*Autres navires désignant cette escale*) ; même règle pour l'action *Relier une escale partenaire*.
* **L'agence de l'autre navire n'est ni forcément celle qui annonce, ni forcément déjà enregistrée** : pour un navire sans escale encore (transbordement ou accostage à couple), *Son agence n'est pas dans la liste* la nomme (nom, e-mail ; API `agency_name`, `agency_email`, `agency_phone`) ; elle est enregistrée dans le port comme agence maritime — ou retrouvée par son nom —, l'escale de son navire est créée sous elle, **elle seule la déclare**, et les administrateurs du port sont avertis tant que personne ne peut se connecter pour elle ; l'agence annonçante y garde un accès d'agence associée. Une escale partenaire choisie, les champs *navire* et *agence* du bloc se grisent.
* **Une annonce refusée revient telle qu'elle a été saisie, et n'enregistre rien** : l'annonce s'exécute en une transaction (écran et API) — plus de navire nouveau ou d'organisation laissés en chemin par un refus, plus de formulaire à ressaisir. Un navire « nouveau » dont le port connaît déjà l'IMO est nommé, avec le renvoi à la liste des navires enregistrés. Par l'API, un enregistrement refusé par sa propre validation (e-mail d'une organisation nommée…) répond `400 validation_error`, champ par champ, au lieu d'une erreur serveur.
* **Avant de demander un poste** : qui le tient ou l'attend sur la fenêtre demandée ; **la compatibilité du navire avec les limites d'acceptation du poste** (✓ / ✗ / ! par ligne et l'avis) et un avertissement si le poste ne reçoit pas la nature de cargaison choisie.
* **Parties proposées par l'opération** : la liste des parties qu'appelle chaque modèle coché (terminal, inspecteur, réceptionnaire, prestataire STS, soutier, installation de réception, manutentionnaire, draft surveyor, société de pointage, fournisseur de défenses…), chacune ajoutée d'un bouton avec son rôle et sa nature ; dix natures de parties ajoutées au catalogue (terminaux de vrac, à conteneurs, divers / roulier ; manutentionnaire, saisissage, fumigation, pont-bascule ; société de pointage, inspecteur de soutage ; transitaire).
* Un choix de l'annonce repris dans un champ libre d'une demande s'y lit en clair (*Allègement ou complément de cargaison au poste*, *VLSFO 0,5 %*), plus par son code.
* Données de démonstration : deux escales du consignataire associé — **MT LAGUNE DEMO** à couple de MT ATLANTIC DEMO (demande d'accostage à couple en attente, tenue par le point d'arrêt) et **MT KARA DEMO**, second navire-fille du navire-mère MT HARMATTAN DEMO (autorisation de zone STS en attente) ; la paire STS partage désormais la cargaison (60 000 t et 30 000 t).
* API : `POST /api/v1/calls/` accepte `operation_details` et `double_banking`, et `linked_call` peut désigner l'escale d'une autre agence vue sur la conférence ; `GET` rend `operation_details`, `declared`, `linked_call` (`kind`, `reciprocal`, `confirmed`) et `named_by` (les escales qui désignent celle-ci) ; export `fluxaa-port-export/1.3` (`link_kind`, `operation_details`).
* **Étude d'intégration Kpler / MarineTraffic** (`docs/INTEGRATIONS.md`) : inventaire des points d'entrée et de sortie de la plateforme, revue des produits Kpler (positions AIS, arrivées attendues et ETA, escales observées, fiche navire et propriété, Risk & Compliance, Direct Access, Container Intelligence) et ce que chacun apporterait à une escale, trajectoire en cinq étapes ; **adaptateur livré** `scripts/kpler_marinetraffic_adapter.py` (positions MarineTraffic / Kpler AIS → tableau AIS de FLUXAA, essai à sec, tests).
* La relecture avant livraison a corrigé quatre défauts de la 1.6 elle-même — le préremplissage par simple coïncidence de clé entre modèles ; les réponses de l'annonce servies à un prestataire ; un nombre décimal prérempli vidé par le navigateur en français ; la mention *lien à confirmer…*, trop longue, qui élargissait la page de l'aperçu — et deux plus anciens, que le formulaire allongé rendait plus coûteux : l'annonce refusée qui perdait la saisie et pouvait laisser un navire ou une organisation enregistrés ; l'erreur serveur de l'API sur l'e-mail invalide d'une organisation nommée. Chacun est couvert par un test.
* Le test de bout en bout a montré que la capitainerie ne peut décider une demande déposée sur une escale encore en brouillon d'une autre agence (invisible pour elle jusqu'à la déclaration) : comportement voulu, le scénario déclare l'escale avant la décision.

Pour l'exploitant :

* Migration `registry.0018` (fiche d'intention des gabarits, réponses de l'annonce ; installation des fiches livrées sur les gabarits existants). Aucune variable nouvelle.
* Suite de tests rendue indépendante de l'ordre : chaque test commence dans la langue du port du monde de test (Freetown, anglais) — un test des feux verts ne passait que s'il suivait un test ayant laissé l'anglais actif ; il passe désormais seul comme dans la suite, et chaque fichier de tests a été rejoué isolément. La vérification des chapitres générés (`generate_spec --check`) ignore les durées qui avancent avec l'horloge (heures au port d'une escale en cours).
* Tests : 152 (`tests/test_announcement.py`, quatorze tests ; `tests/test_integrations.py`, deux tests) ; test par les écrans : 238 vérifications, second facteur imposé (section « 1.6 — L'annonce s'adapte à l'opération », scénario S14 de `docs/spec/14`).

## 1.5 — 12 novembre 2026

Généralisation de la plateforme : toutes les cargaisons, toutes les parties sous contrôle (FLX-CDC-002 §6.13, EXG-R-01 à R-10).

Pour les utilisateurs :

* **Chaque tâche se fait sur sa ligne** (*Tâches*) : le document à déposer, la demande à remplir, la décision à prendre, le jalon à enregistrer, la confirmation à donner, sans changer d'onglet.
* **Validité de l'annonce** : fixée en jours à l'annonce (défaut et plafond du port : 15 et 90 jours), rappelée 72 h puis 24 h avant l'échéance ; une escale pas encore à quai à l'échéance devient **obsolète** (lisible, plus modifiable) et l'agent principal **refait l'annonce** d'un bouton ; une escale à quai n'est jamais interrompue, son **dépassement** est compté. La validité, le temps au port et le dépassement forment la **base de facturation** (encart *Validité de l'annonce*, time sheet section E, API, export).
* **Quatre feux verts** sur le panneau de l'aperçu : capitainerie (sa décision), **sûreté et base navale** (avant le mouvement et l'amarrage), **terminal** et **mandant — armateur / affréteur** (avant le transfert) ; chacun donne le sien d'un bouton et peut le **retirer avec un motif** : toutes les parties sont informées, le point d'arrêt se referme.
* **Agent principal et accès contrôlé** : l'agence qui annonce donne à chaque partie invitée tout le dossier, une partie (les onglets choisis) ou la lecture seule, à l'annonce ou depuis *Parties* ; une **agence associée** peut être nommée pour une partie des opérations ; les onglets, les boutons et l'API suivent l'accès donné ; les autorités du port gardent tout.
* **Transbordement navire-navire en deux escales** : le navire qui livre et celui qui reçoit ont chacun leur escale, leur agence et leur équipe ; l'escale du partenaire est créée depuis l'annonce ; les deux journaux de pompage sont rapprochés relevé par relevé.
* **Documents attendus dès l'annonce** : les documents exigés par les gabarits sont listés ; l'agence ajoute ceux du catalogue qu'elle attend et tout autre document (liste ouverte, rôle, délai) — chacun devient une tâche de la partie qui l'émet ; *Documents › Documents attendus* pour en demander d'autres.
* **Toutes les cargaisons** : nature de la cargaison et type de navire à l'annonce ; gabarits **MB1** déchargement et **MB2** chargement de vrac sec, **MC1** conteneurs, **MG1** marchandises diverses et colis, **MR1** roulier, **MX1** toute autre escale (passagers, navire d'État, pêche, recherche, relâche) ; unités (EVP, boîtes, mouvements, unités, m³ en vrac, passagers) ; mesures draft survey, pesée à terre, pointage ; jalons de début et fin des opérations ; listes de contrôle du **Code BLU** et des **opérations de manutention** en ligne ; dix-sept formulaires de plus — PAEC (ISGOTT 22.2), grille de vetting, plan de manutention, manifeste, plan d'arrimage, bay plan, déclaration de marchandises dangereuses, déclaration IMSBC, accord BLU, draft survey, inspection des cales, pointage, reçu de bord, out-turn, constat de dommages, listes BLU et manutention (94 formulaires au total).
* **Conférence de placement** (ex-*Tableau du port*) : à quai, en rade, attendus, partis, avec la nature de la cargaison et le tonnage quand le port les montre, formulaires FAL et manifeste déposés ; téléchargement CSV ; **plan d'occupation des postes** sur une période (opération, mandant, produit, quantité, ETA / ETB / ETD, état), CSV aussi.
* **Grille de vetting** : chaque limite d'acceptation du poste comparée aux données du navire (Y / N / K / Z) et un avis.
* Une partie en lecture seule, ou dont l'accès partiel exclut un onglet, ne se voit proposer aucun bouton d'action ; le serveur refusait déjà, l'écran ne prétend plus le contraire.

Pour l'exploitant :

* Migrations `core.0007` (ports : validité par défaut et maximale, tableau avec cargaison ; postes : limites d'acceptation, natures de cargaison), `registry.0016` (escales, parties, tâches, navires, gabarits, mesures, listes de contrôle) et `registry.0017` (nouvelle version publiée du gabarit M0 par port, gabarits et catalogue cargo, points d'arrêt) — `docs/DEPLOIEMENT.md` §9.1 : les escales en cours gardent leur version de gabarit. Aucune variable nouvelle. Format d'export `fluxaa-port-export/1.2` (champs ajoutés seulement).
* Données de démonstration : un consignataire associé et un terminal conteneurs et vrac, les comptes `age2` et `ter2`, quatre navires (vraquier, porte-conteneurs, roulier, cargo divers) avec leurs caractéristiques, des limites d'acceptation illustratives sur les postes, les escales E (vrac sec, acceptée, agence associée en accès partiel), F (conteneurs), G (roulier), H (divers, obsolète à refaire), et les feux verts des escales A et B.
* Tests : 136 (`tests/test_generalisation.py`, onze tests) ; test par les écrans : 214 vérifications (`scripts/test_interface.py`, scénario S13 de `docs/spec/14`, second facteur imposé).

## 1.4 — 12 novembre 2026

Contrôle des pertes, interface navire/terre et préparation de la déclaration (FLX-CDC-002 §6.12, EXG-Q-01 à Q-10).

Pour les utilisateurs :

* **Journal de pompage tenu par le navire et par le terminal** (*Mesures › Journal de pompage — bord et terre*) : chaque bord ouvre sa feuille (citerne, niveau de départ et d'arrêt prévu, m³ par mètre, densité, VCF, quantité et débit prévus, heures estimées) et relève heure par heure ; la plateforme calcule les volumes horaires et cumulés, les tonnes et le débit, apparie les relevés des deux bords, affiche l'écart terre − bord horaire et cumulé et alerte en temps réel au-delà de la tolérance du port — « arrêter pour investigation ». Formulaire `PUMPING_LOG` généré. Lu par la capitainerie, l'inspecteur, l'armateur et l'affréteur (superintendant, trader, loss control), la direction et l'agence.
* **Time sheet** dans la structure des time sheets de terminal (informations générales, activités standard, arrêts et retards comptés ou imputés, quantités et performance par produit, récapitulatif des temps, exclusions), généré par l'agence, le terminal ou le navire, lu par toutes les parties ; heures de pompage prévues et référence de lot à l'annonce de l'escale.
* **Relevés de citernes** : les citernes du navire par le navire, les bacs à terre par le terminal (niveau, température, eau libre, densité, TOV, GOV, VCF, GSV, poids) ; **l'inspecteur valide ou rejette** avant que les autres parties ne les voient ; un relevé rejeté se corrige par un nouveau relevé, totaux validés par bord.
* **Certificat de qualité du laboratoire** lu par le terminal, l'armateur ou l'affréteur, le navire, l'inspecteur et le port seulement.
* **Accès aux rapports décidés au paramétrage** (*Paramétrage › Accès aux rapports*) : journal de pompage, mesures validées, liste de contrôle, tableau des escales ; case « lecteurs limités à la liste ci-dessus » sur un type de document.
* **Tableau des escales du port** (*Tableau du port*) : toutes les escales déclarées — attendues, en rade, à quai, parties depuis moins de 24 h — pour les agences, les parties du port et les parties intéressées, sans rien d'opérationnel : une agence ne voit jamais la cargaison, les quantités, les parties, les tâches ni les documents d'une escale d'une autre agence, et n'ouvre que les siennes.
* **Liste de contrôle navire/terre en ligne** (page *Liste de contrôle*) : les 45 points de l'ISGOTT par partie, cochés par le bord concerné (oui, non, sans objet, valeur, remarque), signature pour le navire et pour le terminal, points répétitifs re-cochés pendant le transfert ; la seconde signature fait la tâche M0:28, pose le jalon et dépose le formulaire `SSSCL` rempli ; un « non » est notifié aussitôt.
* **Avant la déclaration** (*Aperçu*) : ce qui manque, **qui en répond** (organisation, rôle, comptes ou lien), et les moyens de décanter — fournir le document (l'agence peut déposer les certificats au nom du capitaine), confirmer, remettre son accès au capitaine, **relancer** (notification aux comptes, courriel au capitaine, journal). Les refus de point d'arrêt nomment les responsables de la même façon. L'accès capitaine peut être envoyé par courriel, avec la liste de ce que le port attend de lui.
* **Toute action de ces écrans est notifiée à l'équipe** de l'escale, avec des clés groupées pour les saisies répétitives (une notification par bord et par tranche de six heures pour les relevés de pompage).

Pour l'exploitant :

* Migrations `registry.0014` (tables) et `registry.0015` (déclencheurs append-only et sans suppression, valeurs par défaut appliquées aux ports installés sans écraser leurs réglages). Aucune variable nouvelle. Export au format `fluxaa-port-export/1.1` (champs ajoutés seulement). Nouveaux points d'accès de l'API : `tanks/`, `tanks/<id>/review/`, `pumping-sheets/`, `pumping-sheets/<id>/close/`, `pumping-log/` (comparaison), `safety-checklist/`, `safety-checklist/<action>/`, `/api/v1/board/`, action `remind`. Données de démonstration : feuilles et relevés des deux bords, relevés de citernes, liste de contrôle signée sur MT ATLANTIC DEMO (`load_demo`).
* Tests : 125 (`tests/test_loss_control.py`, douze tests) ; test par les écrans : 174 vérifications (`scripts/test_interface.py`, scénario S12 de `docs/spec/14`).

## 1.3.1 — 10 novembre 2026

Révision de la version 1.3 après un test complet de bout en bout par l'interface (148 vérifications : tous les
écrans et toutes les actions de l'escale, avec chaque rôle, le capitaine par code et une partie par lien ;
`docs/spec/14-parcours-plan-et-recette.md` §14.3).

Pour les utilisateurs :

* **Annonce d'escale avec un navire nouveau** : l'annonce échouait (erreur serveur) quand le navire était saisi à la
  volée plutôt que choisi dans la liste ; corrigé, avec le même garde-fou sur tout identifiant vide ou non numérique
  envoyé par un formulaire (le registre répond « introuvable » ou ignore la valeur, jamais une erreur serveur).
* **Mise à niveau d'une installation existante** : les escales en cours d'une installation qui tournait avec la
  version 1.2 reçoivent au premier démarrage les documents que la 1.3 dépose d'elle-même (acte de chaque décision
  déjà prise, notice de disponibilité, time sheet). Sans cela, une installation mise à jour sans recharger ses données
  montrait des décisions sans acte dans l'onglet Documents.

Pour l'exploitant :

* `manage.py backfill_generated_documents` (idempotente, `--dry-run`, `--port`), exécutée par `entrypoint.sh` après
  les catalogues ; le lanceur Windows signale un changement de version et rappelle comment recharger des escales
  neuves (`docs/DEPLOIEMENT.md` §9.1). Aucune migration, aucune variable nouvelle.
* `generate_spec --check` ne signale plus comme obsolètes les chapitres 06 et 07 quand seuls les exemples tirés des
  données de démonstration ont bougé (codes de vérification, heures, empreintes, identifiants) : il ne refuse un
  dossier que si la structure décrite par le code a changé.
* Tests : 113 (`test_an_upgraded_installation_catches_up_the_documents_it_did_not_file_before`).

## 1.3 — 2 novembre 2026

Pour les utilisateurs :

* **Chaque partie émet ses documents depuis la plateforme, qui les archive.** Soixante-seize formulaires standards
  (quatorze en 1.2), groupés par partie émettrice sur la page *Formulaires* de l'escale et proposés selon les
  opérations de l'escale : l'**acte écrit de chaque décision** des autorités (feu vert, acceptation du navire,
  poste, mouvement, libre pratique, formalités d'arrivée et de sortie, congé de départ, mouillage, zone STS,
  soutage, rejet de ballast, dégazage, travaux, immobilisation, relève, accostage à couple — avec la demande telle
  que déposée, la validité, les conditions et le QR du code de vérification public) ; les conditions limites du
  poste ; pour l'agence : avis d'arrivée, attestation de contrôle des sanctions, notification STS à l'État côtier,
  mandat du POAC, déclarations FAL 2, 3 et 4, liste de relève d'équipage, données du connaissement (toujours
  derrière son verrou), compte d'escale ; pour le navire : eaux de ballast (BWRF), plans de déchargement et de
  chargement, trois dernières cargaisons, déclaration d'inertage, permis de travail par point chaud, permis
  d'entrée en espace clos, déclaration d'événement ; pour le terminal : synthèse du vetting, mise en sécurité du
  poste, relevé des bacs, bon de réception, inspection de la bouée, dossier d'accostage à couple ; pour la sûreté :
  liste d'accès, information de sûreté avant l'arrivée ; pour les services nautiques : ordre de mouvement, bon de
  prestation ; pour l'inspecteur : procès-verbal d'échantillonnage, certificats de quantité, de qualité, de
  propreté des citernes, de citernes vides, de dégazage ; pour l'armateur : recap de nomination, instruction
  documentaire, assurances, lettre de garantie ; pour les prestataires : bordereau de réception des déchets, liste
  de contrôle soutage, étude de compatibilité STS, attestation des défenses et flexibles, agrément de
  l'installation de réception, dossier des intervenants (`docs/FORMULAIRES.md`).
* **Les actes se déposent d'eux-mêmes.** L'acte écrit de chaque décision (approbation, approbation sous conditions
  ou refus — autorisation de départ, formalités, libre pratique, feu vert, poste, mouvement…) est généré et déposé
  dans les documents de l'escale au moment de la décision, sous le rôle décideur, avec la confidentialité et les
  lecteurs de la demande (le demandeur lit toujours l'acte de sa demande ; le motif d'un refus restreint n'y figure
  pas) ; la notice de disponibilité est déposée dès qu'elle est remise, le time sheet avec le rapport des faits.
  Une réémission manuelle reste possible ; une panne de génération ne bloque jamais l'acte. Le paramétrage du port
  expose désormais le cadre des eaux du port (limites, fond de carte, rétention) pour le tableau AIS.
* **Liste ouverte des parties à inviter.** À l'annonce comme dans l'onglet Parties (et par l'API), l'agence invite
  autant d'organisations qu'il en faut : enregistrées dans le port, ou nouvelles — nom, nature choisie dans une
  liste suggérée non exhaustive (pilotage, laboratoire, avitailleur, collecteur de déchets, correspondant P&I,
  réceptionnaire, chantier, plongée…) ou écrite librement, courriel, téléphone. Une nouvelle organisation est
  créée avec le rôle de l'invitation, journalisée, puis convoquée par lien à la déclaration.

Pour l'exploitant :

* Migrations : `core 0006` (nature de l'organisation), `registry 0012` (seize types de document des formulaires,
  ajoutés aux ports installés), `registry 0013` (lecteurs propres à un document, `Document.audience_roles`).
  Aucune variable nouvelle. Le paquet `apps/registry/services/forms/` remplace le
  module `forms.py` (même interface) ; `scripts/forms_catalogue.py` imprime le catalogue.
* Données de démonstration : natures des organisations ; un réceptionnaire, un correspondant P&I et un fournisseur
  d'eau douce sans compte sur chaque escale ; un avitailleur et une société de remorquage enregistrés.
* Tests : 112 (`tests/test_parties.py` ajouté, `tests/test_forms.py` étendu) ; chapitre 6 du dossier de
  spécifications régénéré (`generate_spec`).
* Documentation : le dossier de spécifications `docs/spec/` compte seize chapitres (05, 08, 10 à 16 rédigés ;
  01 à 04, 06, 07, 09 générés) ; le chapitre 16 reprend l'annexe I du cahier des charges FLX-CDC-002 v1.3 —
  le référentiel des opérations portuaires d'une escale pétrolière (rade et mouillage, pilotage et mouvements,
  quai, transfert, opérations annexes, STS, départ, événements ; demandes, documents, traçabilité) — et dit, pour
  chaque pratique, si elle est livrée, à paramétrer ou à développer ; `docs/TRACABILITE_CDC.md` trace les
  exigences EXG de FLX-CDC-002, dont les seize exigences nouvelles EXG-M-01 à M-16 (aucune livrée en 1.3).

## 1.2 — 28 octobre 2026

Pour les utilisateurs :

* **Convocation de chaque partie dès la déclaration**, avec son propre accès : notification pour les comptes ;
  pour une organisation sans compte (terminal, inspecteur, armateur, prestataire, services nautiques), un **lien
  d'accès nominatif** envoyé par courriel, valable jusqu'à la clôture de l'escale ; le titulaire donne son nom à la
  première ouverture ; l'agence ou la capitainerie émet ou révoque un lien à tout moment (onglet Parties). Un lien
  ne décide jamais.
* **Dépôt de documents par toute partie** (type « Autre document », types des formulaires standards).
* **Escales à plusieurs étapes** : rade, zone STS, bouée, quai, et retour ; planification de l'étape suivante par
  l'agence ou la capitainerie (tâches créées aussitôt), déhalage enregistré par les services nautiques sous
  autorisation de mouvement, jalons et tâches rattachés à leur étape, rapport des faits par étape.
* **Quatorze formulaires standards** générés du registre dans une structure unique (NOR, time sheet, liste de
  contrôle navire/terre ISGOTT, accord pré-transfert, rapport de jaugeage API MPMS, relevé flexibles, lettre de
  protestation, FAL 1 et 5, déclaration de sûreté ISPS, déclaration maritime de santé, notification des déchets
  MARPOL, listes STS OCIMF, fiche pilote A.960, note de soutes) : aperçu imprimable, dépôt dans l'escale comme
  document généré, aussi par lien et par API (`docs/FORMULAIRES.md`).

Pour l'exploitant :

* Migrations : `core 0005` (validité maximale des liens de partie), `registry 0008` à `0011` (liens de partie,
  étapes d'escale et leur garde-fou base de données, étape des tâches). Aucune variable nouvelle ; le courrier
  électronique (`EMAIL_*`) sert désormais aussi à la convocation des parties.
* Données de démonstration : un laboratoire sans compte convoqué par lien sur l'escale STS, une seconde étape à
  quai sur la même escale ; le lanceur Windows écrit le lien dans `COMPTES-DEMO.txt` (ligne `LIEN`).
* Tests : 104 (`tests/test_links.py`, `tests/test_stages.py`, `tests/test_forms.py` ajoutés).

## 1.1 — 25 octobre 2026

* Tableau AIS (`/carte/`, commande `ais_listen`, API de positions), statistiques du port (`/statistiques/`, export
  CSV), assistant du port (point du port, questions sur le registre, avec l'assistance IA). 95 tests.

## 1.0 — 25 octobre 2026

* Première livraison : registre des escales, tâches, jalons, demandes et autorisations, points d'arrêt,
  documents, mesures, contestations, échanges, sûreté N4, accès capitaine, appli terrain, tableau de bord, API,
  export de réversibilité, pile Docker, lanceur Windows.
