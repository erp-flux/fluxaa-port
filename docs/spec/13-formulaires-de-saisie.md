# 13. Formulaires de saisie

> Chapitre **rédigé** (FLX-SPEC-003, onglet 3), tenu à la main à chaque livraison ; sa source de vérité est le code livré : quand un chapitre et le code divergent, le code fait foi et l'écart est consigné dans `docs/ARCHITECTURE.md` §11.


Tous les formulaires par lesquels une personne écrit dans le registre : pour chacun, l'écran qui le porte, l'action serveur, les rôles autorisés, puis champ par champ le nom technique, le libellé français et anglais, le type, l'obligation, les valeurs ou la validation, la source ou la valeur par défaut, et enfin les effets (objets créés, journal, notifications) et les refus possibles.

## 13.1 Conventions des formulaires

| Convention | Règle |
| --- | --- |
| Transport | chaque formulaire est un `POST` avec jeton CSRF ; les actions d'escale vont à `/escales/<id>/action/<action>/` (`views.call_action`), les actions de compte à leur page, les actions de sûreté à `/surete/<réf>/` avec un champ `action` ; les mêmes actes existent dans l'API (`/api/v1/…`, onglet API) avec les mêmes champs en JSON |
| Retour | un champ caché `back` (`?tab=<onglet>#<ancre>` ou chemin absolu) dit où revenir ; sinon la fiche de l'escale ; une adresse externe est ignorée (`back_url`) ; modèle redirection-après-POST : un rechargement ne rejoue jamais l'acte |
| Validation | côté serveur, dans les services (`apps/registry/services/*`), jamais seulement dans le navigateur : l'attribut HTML `required` n'est qu'une aide ; les valeurs inconnues sont ignorées (`validate_form` d'une demande), les chaînes sont tronquées à la longueur du modèle |
| Dates et heures | saisies en `datetime-local` et interprétées dans le fuseau du port (`parse_local`) ; stockées en UTC ; une valeur illisible répond *Date et heure invalides* ; un jalon ne peut être déclaré dans le futur ; `data-default-now` préremplit l'heure courante |
| Nombres | quantités et relevés en `inputmode=decimal`, point ou virgule acceptés, une quantité est un nombre positif ; les montants de cargaison en 3 décimales, l'unité MT / m³ @15 °C / bbl @60 °F |
| Réponses du serveur (`web_action`) | succès → message vert et redirection vers `back` ; `PermissionRefused` ou `RuleViolation` → message rouge, rien n'est écrit ; `HoldPointRefused` → l'encadré de refus (transition tentée, tâches manquantes avec rôle et action attendue, raisons) et une écriture `holdpoint.refused` au journal ; `StrongAuthRequired` → avertissement et renvoi vers la vérification du second facteur avec retour automatique ; objet hors de portée → 404 (jamais 403, règle 4) |
| Idempotence | un acte ne s'applique qu'une fois : contresigner deux fois, signer deux fois, confirmer deux fois est refusé (*votre rôle a déjà …*) ; une tâche close ne se referme pas ; l'appli terrain et l'API portent un `client_uuid` par entrée pour que la synchronisation ne crée pas de doublon |
| Journal | tout acte qui écrit au registre produit une écriture chaînée `journal.record` (action, rôle, rôles lecteurs, résumé FR / EN, charge utile) ; les lectures sensibles produisent une écriture d'audit `journal.audit` (`view`, `download`, `export`, `login`…) ; les actions sont nommées `<objet>.<verbe>` (`call.created`, `milestone.countersigned`, `request.decided`…) et listées dans l'onglet Catalogues |
| Notifications | dérivées de l'acte, jamais saisies : chaque effet « notifie … » ci-dessous crée une `Notification` par personne concernée, envoyée aussitôt (bloquante ou escalade) ou au récapitulatif quotidien selon le compte ; les abonnements webhook reçoivent les actions du journal |
| Double authentification | exigée à la connexion pour CAP, APO, SUR (`FLUXAA_MFA_REQUIRED_ROLES`) et pour tout administrateur ; exigée à nouveau (*step-up*, `FLUXAA_MFA_STEPUP_SECONDS` = 8 h) pour : décider une demande, décider un dossier N4, créer un jeton d'API d'un rôle décideur, modifier le paramétrage ; dans l'API, l'en-tête `X-MFA-Code` tient lieu de step-up |
| Qui agit | le rôle vient de l'organisation de la personne sur l'escale (plusieurs rôles possibles) ; un titulaire de lien tient un seul rôle et agit en son nom (`link.named`) ; l'API peut préciser `role` quand la personne en tient plusieurs |
| Longueurs | nom d'organisation 200, nature 80, téléphone 40, nom de titulaire 160 (3 au moins), motif de non-application / annulation libre mais obligatoire, note de jalon 2 000, question à l'assistant 600, remarques du rapport des faits 4 000, fichier 25 Mo (`FLUXAA_MAX_UPLOAD_MB`), pièce N4 10 Mo |
| Escale close | aucune écriture après la clôture (*The call is closed*), sauf l'archivage ; les lectures restent |

## 13.2 Compte et accès

### Connexion — `POST /compte/connexion/` (`core.LoginView`)

| Champ | Libellé FR / EN | Type | Obligatoire | Valeurs, validation | Source / défaut |
| --- | --- | --- | --- | --- | --- |
| `username` | Courriel / E-mail | email | oui | identifiant du compte, insensible à la casse | — |
| `password` | Mot de passe / Password | password | oui | vérifié par Django (hachage Argon2 / PBKDF2 selon la configuration) | — |
| `next` | — | hidden | non | chemin de retour, seulement relatif au site (`_safe_next`) | page demandée, sinon `/` |

**Effets** : session ouverte (clé régénérée), écriture d'audit `login` ; un rôle décideur ou un administrateur est envoyé vers `/compte/mfa/verifier/` (ou `/compte/mfa/activer/` s'il n'a pas encore de second facteur) avant toute page. **Refus** : *Courriel ou mot de passe incorrect* (même message pour un compte inactif) ; *Trop de tentatives…* (HTTP 429) au-delà de 10 échecs du compte depuis l'adresse, 30 depuis l'adresse, 50 sur le compte, pendant 15 min (`throttle.LIMITS`).

### Second facteur — activation `POST /compte/mfa/activer/` et vérification `POST /compte/mfa/verifier/`

| Champ | Libellé FR / EN | Type | Obligatoire | Valeurs, validation | Source / défaut |
| --- | --- | --- | --- | --- | --- |
| `code` | Code à six chiffres / Six-digit code | text `inputmode=numeric`, `autocomplete=one-time-code` | oui | 6 chiffres (espaces tolérés) : TOTP RFC 6238 avec une fenêtre de tolérance d'un pas, ou — vérification seulement, 1.9 — le code envoyé par courriel, valable 10 minutes, une fois | application d'authentification ou courriel |
| `method` (1.9, vérification) | — | hidden, ou `?method=` | non | `totp` ou `email` ; une méthode que le compte n'a pas ou que le port refuse est ramenée à la première disponible | l'application si elle est activée, sinon le courriel |
| `remember` (1.9, vérification) | Se souvenir de cet appareil pendant 30 jours / Remember this device for 30 days | checkbox | non | `on` ; proposé seulement si `FLUXAA_MFA_REMEMBER_DAYS` > 0 | décoché |
| `action` (1.9, vérification) | Envoyer un nouveau code / Send a new code | bouton | non | `resend` : nouvel envoi par courriel (un par minute, six par heure) | — |
| `current_code` | Code de l'application actuelle / Code of your current application | text | oui si remplacement | code de l'ancienne application (`mfa.verify_user`) | — |
| `next` | — | hidden | non | retour | `/` |

**Activation** : le secret en attente est généré en session (`mfa_pending_secret`) et montré en QR (`otpauth://`) et en clair ; au bon code, il est chiffré (`FLUXAA_SIGNING_KEY`) et enregistré, la session est marquée vérifiée (`mfa.mark_session`), écriture d'audit `mfa.enabled` ou `mfa.changed`, courriel à la personne (*une nouvelle application vient d'être enregistrée…*). **Vérification** : au bon code, session marquée vérifiée (`fluxaa_mfa_verified_at`, méthode, clé régénérée), appareil mémorisé si la case est cochée (cookie `fluxaa_device`), écriture d'audit `mfa.verified`, retour à `next` ; en méthode courriel, l'ouverture de la page envoie le code s'il n'y en a pas un valable en attente. **Refus** : *Le code n'est pas valide* (application) ou *Le code n'est pas valide, ou il a expiré. Demandez-en un nouveau si besoin* (courriel) ; 5 codes faux → *Trop de codes incorrects…* (429) pendant 15 min, le bon code compris ; *Un code a été envoyé il y a moins d'une minute : vérifiez votre boîte de réception…* ; *Trop de codes demandés. Patientez jusqu'à une heure, ou utilisez une autre méthode* (429) ; un remplacement sans le code de l'ancienne application est refusé (un mot de passe seul ne suffit jamais à prendre le second facteur).

### Mon compte — `POST /compte/` (`core.profile`)

| Champ | Libellé FR / EN | Type | Obligatoire | Valeurs, validation | Source / défaut |
| --- | --- | --- | --- | --- | --- |
| `action` | — | hidden | oui | `digest` (préférence de notification), `token` (créer ou remplacer le jeton d'API), `revoke` (révoquer le jeton), `device_forget` (1.9 : oublier un appareil mémorisé) | bouton pressé |
| `device` (1.9) | — | hidden | non | identifiant de l'appareil à oublier ; absent : tous les appareils de la personne | ligne de l'appareil |
| `notify_digest_only` | Récapitulatif quotidien pour les tâches normales / Daily digest for normal tasks | checkbox | non | `on` ; les tâches bloquantes et les escalades partent toujours immédiatement | `User.notify_digest_only` |

**Effets** : `digest` enregistre la préférence ; `token` supprime l'ancien jeton, en crée un nouveau affiché une seule fois, écriture d'audit `api_token.created` ; `revoke` supprime le jeton. **Refus** : un rôle soumis au second facteur sans session forte est renvoyé vers la vérification avant de créer un jeton.

### Langue et déconnexion — `POST /compte/langue/`, `POST /compte/deconnexion/`

| Champ | Type | Valeurs |
| --- | --- | --- |
| `language` | hidden | `fr` ou `en` (boutons FR / EN de la barre) ; mémorisé sur le compte et en cookie |
| `next` | hidden | page courante |

**Effets** : la langue change pour la session et le compte ; la déconnexion ferme la session (POST seulement, jamais par lien).

### Accès par code — `POST /bord/` (`registry.master_entry`) ; par lien — `GET /bord/<jeton>/`

| Champ | Libellé FR / EN | Type | Obligatoire | Valeurs, validation | Source / défaut |
| --- | --- | --- | --- | --- | --- |
| `code` | Code d'accès / Access code | text, capitales, `XXXX-XXXX` | oui | 8 caractères de l'alphabet sans ambiguïté (`ABCDEFGHJKMNPQRSTUVWXYZ23456789`), tiret et casse ignorés ; comparé par empreinte (`code_hash`) à un `MasterAccessLink` non révoqué et non expiré | remis par l'agence (QR, impression, SMS…) |
| jeton (dans l'adresse) | — | 43 caractères `token_urlsafe(32)` | — | comparé par empreinte (`token_hash`) | courriel ou QR |

**Effets** : session de lien (`fluxaa_master_link_id`, clé régénérée), écriture d'audit `master.access` avec `last_used_at` ; redirection vers la fiche de l'escale, ou vers `/bord/nom/` si le lien n'a pas encore de titulaire nommé. **Refus** : *Ce code n'est pas valide, a expiré ou a été révoqué…* (écriture `master.denied`) ; 10 codes faux depuis une adresse → *Trop de tentatives…* (429) 15 min.

### Nom du titulaire — `POST /bord/nom/` (`registry.link_name`)

| Champ | Libellé FR / EN | Type | Obligatoire | Valeurs, validation | Source / défaut |
| --- | --- | --- | --- | --- | --- |
| `name` | Votre nom complet / Your full name | text | oui | 3 à 160 caractères, espaces réduits | — |

**Effets** : `MasterAccessLink.master_name` renseigné une fois pour toutes, écriture d'audit `link.named` ; tout acte du titulaire porte ensuite ce nom (signatures, contresignatures, dépôts). **Refus** : *Indiquez votre nom complet*. Un lien déjà nommé ne repasse pas par cette page.

### Quitter — `POST /bord/sortie/`

Sans champ. **Effets** : la session de lien est fermée, en-tête `Clear-Site-Data: "cache"` pour purger les données hors ligne de l'appli terrain ; retour à `/bord/?sortie=1`.

## 13.3 Escale : annonce, déclaration, heures, annulation, parties, accès, étapes, escale partenaire

### Annonce d'escale — `POST /escales/nouvelle/` (`views.call_create` → `calls.create_call`) — AGE

| Champ | Libellé FR / EN | Type | Obligatoire | Valeurs, validation | Source / défaut |
| --- | --- | --- | --- | --- | --- |
| `vessel` | Navire enregistré / Registered vessel | select | oui, sauf nouveau navire | `Vessel` du port | — |
| `new_imo` | IMO | text `[0-9]{7}` | si nouveau navire | 7 chiffres, unique dans le port | — |
| `new_name` | Nom / Name | text | si nouveau navire | mis en capitales | — |
| `new_flag`, `new_kind`, `new_type`, `new_dwt` | Pavillon, Type de navire, Type (détail), DWT / Flag, Kind of vessel, Type, DWT | text, select, text, number ≥ 0 | non | `new_kind` parmi `VesselKind` (1.5 : TANKER_CRUDE, TANKER_PRODUCT, TANKER_CHEM, GAS, BULK, CONTAINER, GENERAL, RORO, REEFER, PASSENGER, OSV, TUG, NAVAL, FISHING, OTHER) ; `Vessel.full_clean()` | `TANKER_PRODUCT` |
| `cargo_kind` | Nature de la cargaison / Kind of cargo (1.5) | radio | oui | `LIQUID` vrac liquide, `DRY` vrac sec, `CONTAINER`, `GENERAL` divers, `RORO`, `OTHER` (`CargoKind`) ; filtre les gabarits, les unités, les mesures et la liste de contrôle | `LIQUID` |
| `kind` | Zone d'opération / Operating area | radio | oui | `JETTY` quai / appontement, `ANCHORAGE` rade, `SPM` bouée au large, `STS_AREA` zone STS (`Berth.Kind`) | — |
| `requested_berth` | Poste ou zone demandé / Requested berth or area | select | non | `Berth` actif du port, de la nature `kind` | — |
| `operations` | Opérations / Operations | cases | au moins une en pratique | codes des gabarits actifs de nature OPERATION **de la nature de cargaison** (M1…M8 liquide ; MB1, MB2 vrac sec ; MC1 conteneurs ; MG1 divers ; MR1 roulier ; MX1 toute escale) — un gabarit d'une autre nature est refusé (`_check_templates`) | — |
| `modules` | Modules complémentaires / Additional modules | cases | non | gabarits de nature MODULE (M9, MA2, MA3…) ; MA2 ajouté d'office pour SPM, MA3 pour rade et zone STS | — |
| `linked_call` | Escale partenaire déjà annoncée / Partner call | select | non | escale en cours de la même agence ; lien `STS` | — |
| `sts_role` | Rôle dans le transfert STS / Role in the STS transfer (1.5) | radio | si STS (M3 ou zone STS avec partenaire) | `DONOR` livre la cargaison, `RECEIVER` la reçoit (`StsRole`) ; le partenaire prend le rôle inverse | — |
| `partner_vessel`, `partner_agency` | Navire partenaire (enregistré), Agence du navire partenaire (1.5) | select, select | non | `Vessel` du port autre que le navire annoncé ; agence du port (`allowed_roles` ∋ AGE) ou vide = la mienne ; **crée l'escale du partenaire** sous cette agence, avec l'agence annonçante en agence associée ; les deux champs sont **désactivés dès qu'une escale partenaire est choisie** (`linked_call` : elle a déjà son navire et son agence) | — |
| `partner_agency_name`, `partner_agency_email` | *Son agence n'est pas dans la liste* : Nom de l'agence, E-mail de l'agence (1.6) | texte ≤ 200, e-mail | non | pour un navire sans escale encore, quand `partner_agency` est vide : l'agence est **enregistrée dans le port** (`calls.partner_agency` → `register_organization`, rôle AGE, nature *agence maritime / consignataire*) ou **retrouvée par son nom** si elle existe déjà ; l'escale du partenaire est créée sous elle ; si personne ne peut encore se connecter pour elle, **les administrateurs fonctionnels du port sont avertis** et l'agent annonçant le lit sur l'escale créée | — |
| `partner_imo`, `partner_name`, `partner_flag`, `partner_kind`, `partner_dwt` | Enregistrer le navire partenaire (1.5) | text, text, text, select, number | IMO et nom si navire partenaire nouveau | mêmes règles que le navire annoncé | — |
| `eta` | ETA | datetime-local | oui | heure du port | — |
| `validity_days` | Validité de l'annonce (jours) / Validity of the announcement (days) (1.5) | number | oui | entier entre 1 et `Port.max_validity_days` (90) ; `valid_until` = création + validité ; conservée pour la facturation | `Port.default_validity_days` (15) |
| `etb`, `ets`, `etc`, `etd` | ETB, Début / Fin des opérations (est.), ETD | datetime-local | non | heure du port | — |
| `product` | Produit / nature de la cargaison / Product | text | non | libre (ex. *Gasoil 10 ppm*, *Clinker*, *Tcs/Tcs*, *Véhicules*) | — |
| `quantity`, `quantity_unit` | Quantité déclarée, Unité / Declared quantity, Unit | number (3 décimales), select | non | `MT`, `M3` (@15 °C), `BBL`, `TEU` EVP, `BOX` boîtes, `MOVES` mouvements, `UNIT` unités, `M3B` m³ en vrac, `PAX` passagers (`QUANTITY_UNITS`, filtrées sur la nature par `UNITS_BY_CARGO`) | `MT` |
| `planned_pump_hours`, `batch_reference` | Durée d'opération prévue (h), Référence de lot / de réservation | number (0,25), text ≤ 60 | non | alimentent le time sheet | — |
| `expected_documents[]` | Documents facultatifs du catalogue du port / Optional documents (1.5) | cases | non | codes de `DocumentType` actifs non générés (sauf `OTHER`) ; chacun devient une tâche F non bloquante de son premier rôle émetteur (`request_documents`) | — |
| `custom_doc_label[]`, `custom_doc_role[]`, `custom_doc_hours[]` | Autres documents (liste ouverte) : document, fourni par, heures avant l'ETA (1.5) | text ≤ 200, select, number ≥ 0 | libellé pour qu'une ligne compte | rôle parmi `DOC_ROLES` (AGE, NAV, TER, INS, COM, PRE, SVC, CAP, APO, ADM, SUR) ; type `OTHER`, échéance ETA − heures | 24 h |
| `voyage`, `last_port`, `next_port` | Voyage, Dernier port, Prochain port | text | non | libres | — |
| `party_role[]` | Rôle / Role | select, une par ligne | — | `TER`, `INS`, `COM`, `PRE`, `SVC`, `AGE` agence associée (`AGENCY_INVITABLE_ROLES`, 1.5) | trois lignes TER, INS, PRE |
| `party_org[]` | Organisation enregistrée / Registered organisation | select | — | id d'une `Organization` active du port portant le rôle, `new` = nouvelle, vide = ligne ignorée | — |
| `party_name[]` | Nouvelle organisation : nom / New organisation: name | text ≤ 200 | si `new` | ≥ 2 caractères après réduction des espaces ; un nom existant (sans casse) réutilise l'organisation si elle porte le rôle | — |
| `party_kind[]` | Nature (suggérée ou libre) / Kind | text ≤ 80, datalist `kinds-<rôle>` | non | `normalize_kind` : libellé FR ou EN connu → code `PARTY_KINDS`, sinon conservé | — |
| `party_email[]`, `party_phone[]` | Courriel, Téléphone / E-mail, Phone | email, text ≤ 40 | non | courriel en minuscules | — |
| `party_access[]` | Accès au dossier / Access to the file (1.5) | select | — | `FULL`, `READ`, ou `PARTIAL:<onglets>` parmi les accès prédéfinis (`ACCESS_PRESETS` : tâches et documents ; aperçu, jalons, journal ; mesures et documents ; demandes et tâches ; aperçu, tâches, demandes, documents) — `parse_access` | `FULL` |
| `party_<ROLE>` | (anciens champs) | hidden | non | un id d'organisation par rôle, encore accepté | — |
| `op_<MODÈLE>_<clé>` | les questions du modèle d'opération / what the port asks for this operation (1.6) | selon `intake_schema` : text, textarea, number, integer, datetime-local, checkbox, select | selon la fiche, **seulement si le modèle est coché** | typées et validées par `intake.parse_intake` ; refus *\<Modèle> — \<question> est obligatoire pour cette opération*, *… : un nombre est attendu*, *… : choisissez l'une des options proposées* ; gardées dans `operation_details[<MODÈLE>]` | — |
| `linked_call` (1.6) | Escale partenaire déjà annoncée | select à deux groupes | l'un des trois si M3 | *Mes escales* (brouillon ou active) → lien réciproque ; *Escales du port — autres agences (conférence de placement)* : escales actives non brouillon en rade ou en zone STS → **lien à sens unique**, agence, capitaine et capitainerie de l'escale désignée avertis, rôle STS inverse pris d'office, confirmé par l'autorisation `STS_ZONE` | — |
| `db_position` | Accostage à couple : ce navire vient à couple (extérieur) / est à quai et reçoit l'autre (intérieur) (1.6) | radio | si M9 | `OUTER`, `INNER` → `link_kind` de l'escale annoncée, position inverse sur l'autre | `OUTER` |
| `db_partner_call` | L'autre navire : une escale du port (1.6) | select | l'un des trois si M9 | escale active non brouillon, à quai ou attendue à quai, **de toute agence** (conférence de placement) ; même agence ou capitainerie : lien réciproque ; autre agence : lien à sens unique jusqu'à l'autorisation d'accostage à couple | — |
| `db_partner_vessel` | Ou un navire enregistré sans escale encore (1.6) | select | l'un des trois si M9 | `Vessel` du port autre que le navire annoncé ; **crée l'escale de l'autre navire** (`_create_db_partner`) | — |
| `db_imo`, `db_name`, `db_flag`, `db_kind`, `db_dwt` | Ou enregistrer l'autre navire (1.6) | text, text, text, select, number | IMO et nom si navire nouveau | mêmes règles que le navire annoncé | — |
| `db_partner_agency` | Agence de l'autre navire (1.6) | select | non | agence du port ou vide = la mienne ; pour un navire sans escale ; l'agence annonçante devient agence associée de l'escale créée ; désactivé, comme `db_partner_vessel`, dès qu'une escale du port est choisie (`db_partner_call`) | — |
| `db_agency_name`, `db_agency_email` | *Son agence n'est pas dans la liste* : Nom de l'agence, E-mail de l'agence (1.6) | texte ≤ 200, e-mail | non | mêmes règles que `partner_agency_name` / `partner_agency_email` : agence enregistrée ou retrouvée par son nom, escale de l'autre navire créée sous elle, administrateurs du port avertis si elle n'a pas de compte | — |

**Effets** : `PortCall` en brouillon (`DRAFT`) avec la référence `<PORT>-<année>-<nnnn>`, sa nature de cargaison, sa validité (`valid_until`), les gabarits pris à leur version publiée (`CallTemplateUse`), l'étape 1 (`CallStage`), les parties (AGE agent principal, parties par défaut du port, parties nommées avec leur accès), toutes les tâches instanciées pour la nature de cargaison (`instantiate_tasks`), les tâches documentaires demandées (`D1`, `D2`…, `requested_at_creation`), les organisations nouvelles créées (`organization.created`), le lien réciproque sur l'escale partenaire — créée dans le même acte pour un STS avec navire partenaire (`_create_sts_partner` : zone STS, M3 + MA3, rôle inverse, agence nommée, agence annonçante en agence associée) ; journal `call.created` ; les tâches `auto_event=call.created` sont closes par la plateforme ; message *Escale \<réf> créée en brouillon…*. Depuis la 1.6 : les réponses aux questions des modèles (`operation_details`) et, pour un accostage à couple, le lien avec l'autre escale (réciproque ou à sens unique selon l'agence) ou l'escale de l'autre navire créée dans le même acte ; message *Liée à \<réf> pour l'accostage à couple : l'accord exprès du navire intérieur est requis avant l'autorisation* ou *\<réf> relève d'une autre agence : elle en est avertie…* ; avertissement *\<poste> est tenu ou attendu sur la même fenêtre par …* quand le poste demandé est occupé sans M9. **Refus** : *Seule une agence maritime peut créer une escale* ; *Choisissez un navire ou enregistrez-en un nouveau* ; *Ce navire n'est pas enregistré dans ce port* ; *Le poste demandé ne correspond pas à la zone d'opération* ; *L'escale partenaire appartient à un autre port* ; *Escale partenaire introuvable parmi vos escales…* ; *Nommez l'organisation que vous invitez* ; *… est enregistrée dans le port sans le rôle …* ; *… existe mais est inactive* ; combinaison de gabarits invalide (`_check_templates`) ; *Le gabarit … ne s'applique pas à cette nature de cargaison* ; *La validité de l'annonce est comprise entre 1 et n jours pour ce port* ; *Nature de cargaison inconnue* ; *Un navire livre la cargaison et l'autre la reçoit* ; *Le navire partenaire est un autre navire* ; *L'agence du navire partenaire doit être une agence de ce port* ; *Un accès partiel nomme au moins un onglet du dossier* ; 1.6 : *Un accostage à couple nomme l'autre navire : une escale du port, un navire enregistré ou un navire nouveau* ; *Dans un accostage à couple, ce navire est soit à l'extérieur, soit à l'intérieur* ; *Une seule escale partenaire à la fois* ; *\<Modèle> — \<question> est obligatoire pour cette opération*.

### Occupation du poste demandé — `GET /escales/nouvelle/occupation/` (`views.berth_occupation`, fragment HTMX) — AGE — 1.6

| Champ | Type | Règle |
| --- | --- | --- |
| `requested_berth`, `eta`, `etb`, `etd` | ceux du formulaire d'annonce (`hx-include`) | rechargé à chaque changement du poste ou des heures (`hx-trigger`) |
| `vessel`, ou `new_imo`, `new_name`, `new_dwt` ; `cargo_kind` | ceux du formulaire d'annonce (1.6) | le navire choisi (ses caractéristiques enregistrées) ou le navire nouveau (son DWT seul) est lu contre les limites d'acceptation du poste (`forms/cargo.vetting_rows_for`) ; la nature de cargaison contre les natures reçues par le poste (`Berth.cargo_kinds`) |

**Effets** : aucun (lecture) ; la réponse liste les escales actives qui tiennent ou attendent le poste sur la fenêtre (navire, référence, agence, état, à quai depuis / ETB, ETD) et propose un autre poste, d'autres heures ou un accostage à couple ; puis (1.6) le bloc *Le navire au regard des limites d'acceptation du poste* — avis et lignes évaluables (✓ / ✗ / !) — ou la mention que les caractéristiques ou les limites ne sont pas renseignées, et l'avertissement *ce poste reçoit : … — pas la nature de cargaison choisie* ; vide hors agence.

**Parties proposées par l'opération** (1.6, sans champ propre) : sous la légende des parties, la liste `[data-party-hints]` montre pour chaque modèle coché les parties qu'il appelle (`PARTIES_BY_OPERATION`) ; le bouton *Ajouter* d'une ligne crée une ligne de partie (`party_role` présélectionné, `party_kind` prérempli pour une organisation nouvelle) — le reste de la ligne (organisation enregistrée ou nouvelle, accès) se renseigne comme toute autre partie.

### Refaire l'annonce — `renew` (`calls.renew_call`) — agent principal — 1.5

Sans champ (confirmation). **Préalables** : escale obsolète (`EXPIRED`), annulée ou rejetée ; aucune reprise encore active. **Effets** : nouvelle `PortCall` en brouillon — même navire, zone, poste demandé, opérations, modules, cargaison, quantité et unité, durée prévue, lot, voyage, rôle STS, parties et accès ; même validité en jours, comptée depuis la reprise ; `renewed_from` ; journal `call.renewed` sur l'escale refaite et `call.created` sur la nouvelle ; message *Annonce refaite : nouvelle escale \<réf> créée en brouillon (validité n jours)* ; redirection vers la nouvelle escale. **Refus** : *L'agent principal refait l'annonce de l'escale* ; *Seule une annonce obsolète, annulée ou rejetée est refaite* ; *Cette annonce a déjà été refaite*.

### Fixer l'accès d'une partie — `party_access` (`calls.set_party_access`) — agent principal, CAP — 1.5

| Champ | Libellé | Type | Obligatoire | Valeurs, validation |
| --- | --- | --- | --- | --- |
| `party_id` | — | hidden | oui | `CallParty` active de l'escale, ni partie par défaut ni agent principal |
| `access` | Accès complet / Accès partiel — les onglets cochés / Lecture seule | radio | oui | `FULL`, `PARTIAL`, `READ` (`CallParty.Access`) |
| `scopes[]` | onglets | cases | si `PARTIAL` (au moins un) | `apercu`, `parties`, `taches`, `demandes`, `jalons`, `documents`, `mesures`, `contestations`, `echanges`, `journal` (`SCOPES`) |

**Effets** : `access`, `scopes`, `access_set_by`, `access_set_at` ; journal `party.access` ; partie notifiée ; message *Accès de \<organisation> fixé : …*. **Refus** : *L'agent principal ou la capitainerie fixe l'accès d'une partie* ; *L'agent principal et les parties propres du port gardent leur accès complet* ; *Accès inconnu* ; *Un accès partiel nomme au moins un onglet du dossier*.

### Retirer un feu vert — `green_withdraw` (`tasks.withdraw_green_light`) — la partie qui l'a donné, CAP — 1.5

| Champ | Libellé | Type | Obligatoire | Valeurs |
| --- | --- | --- | --- | --- |
| `task_id` | — | hidden | oui | tâche `green_light` faite de l'escale |
| `reason` | Motif (obligatoire, communiqué à toutes les parties concernées) | text | oui | libre |

**Effets** : la tâche repasse `PENDING` avec la note *retiré par \<rôle> : \<motif>* ; les points d'arrêt qu'elle garde se referment ; journal `task.green_light_withdrawn` ; notification temps réel à AGE, CAP, NAV, TER, APO (*FEU VERT RETIRÉ par … — motif*) ; message *Feu vert retiré : toutes les parties concernées en sont informées*. **Refus** : *Seul un feu vert peut être retiré* ; *Ce feu vert est une décision sur une demande : il se retire en annulant l'autorisation* ; *Ce feu vert n'a pas été donné* ; *Un motif est requis*.

### Demander d'autres documents — `documents_request` (`tasks.request_documents`) — AGE, CAP — 1.5

| Champ | Libellé | Type | Obligatoire | Valeurs |
| --- | --- | --- | --- | --- |
| `document_types[]` | Documents du catalogue | cases | — | codes de `DocumentType` actifs non générés |
| `custom_label`, `custom_role`, `custom_hours` | Autre document : libellé, fourni par, heures avant l'ETA | text, select, number | libellé pour compter | rôle parmi `DOC_ROLES` ; type `OTHER` |

**Effets** : une tâche F non bloquante par document (`D<n>`, `requested_at_creation`, échéance ETA − heures), journal `documents.requested`, partie notifiée ; message *n document(s) désormais attendu(s) sur l'escale*. **Refus** : *Rôle inconnu pour un document* ; escale close.

### Relancer une partie — `remind` (`preparation.remind`) — AGE, CAP — 1.4

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `task_id` | — | hidden | oui | une tâche en attente de l'escale, visible du rôle (encadré *Avant la déclaration*, encadré de refus) | — |

**Effets** : notification temps réel aux comptes des rôles de la tâche (jamais au rôle de qui relance) ; pour une tâche du navire, courriel de rappel à l'adresse de l'accès capitaine (`preparation.send_task_reminder`) ; journal `task.reminded` (AGE, CAP, rôles de la tâche) ; message *Relance envoyée (n destinataire(s)) et consignée au journal* ; la dernière relance s'affiche sous l'élément. **Refus** : *L'agence ou la capitainerie envoie les relances* ; *Cette tâche n'est pas en attente* ; *Le capitaine n'a pas d'accès valide : remettez-le depuis l'onglet Parties…* ; *L'accès du capitaine a été remis sans adresse de courriel : relancez-le par le canal de remise (…)*.

### Déclarer l'escale — `declare` (`calls.declare_call`) — AGE

Sans champ (confirmation). **Préalables** (point d'arrêt `DECLARE`) : jeu de données du navire M0:02, certificats du capitaine M0:03, contrôle des sanctions M0:05 ; une escale STS ou à couple doit déjà être reliée. **Effets** : statut `DECLARED` ; création et soumission de la demande `GREEN_LIGHT` au nom de l'agence ; toutes les parties notifiées (`declared:<id>`) ; les demandes déposées pendant le brouillon atteignent leur autorité ; **convocation** : chaque partie TER / INS / COM / PRE / SVC sans compte reçoit un lien d'accès (`party_link.issued`, `auto`), envoyé à son courriel quand elle en a un. **Refus** : *Seule l'agence déclare l'escale* ; *Seule une escale en brouillon peut être déclarée* ; *STS et accostage à couple relient deux navires : indiquez l'escale partenaire…* ; refus de point d'arrêt avec les tâches manquantes.

### Réviser les heures — `estimates` (`calls.update_estimates`) — AGE (ETB : APO une fois le poste attribué)

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `eta`, `etb`, `ets`, `etc`, `etd` | ETA, ETB, Début des opérations, Fin, ETD | datetime-local | ETA ne peut être vidée | heure du port ; un champ vide ne change rien (`ESTIMATE_FIELDS`) | valeurs courantes |
| `reason` | Motif / Reason | text | non | libre | — |

**Effets** : les estimations sont mises à jour, chaque échéance relative est recalculée en cascade (`recompute_deadlines`, sans notification à la baisse) ; journal `call.estimates_revised` ; parties notifiées. **Refus** : *L'escale est close* ; *ETA est obligatoire* ; *ETB est saisie par Autorité portuaire seulement (émetteur unique)* après attribution du poste.

### Annuler l'escale — `cancel` (`calls.cancel_call`) — AGE

| `reason` | Motif / Reason | text | oui | libre |
| --- | --- | --- | --- | --- |

**Effets** : statut `CANCELLED` (depuis brouillon, déclarée, acceptée ou planifiée seulement, `CALL_TRANSITIONS`) ; journal `call.status` avec le motif ; toutes les parties notifiées. **Refus** : *Seule l'agence peut annuler son escale* ; *Un motif est requis* ; transition interdite (*de … vers …*) au-delà de l'approche.

### Demander la clôture, clore, archiver — `close_request` (AGE), `close` (CAP), `archive` (CAP)

Sans champ. **`close_request`** (`confirm_closure`, tâche M0:39 côté agence) : après le départ seulement ; journal `call.closure_requested`, capitainerie notifiée. **`close`** (`close_call`, point d'arrêt `CLOSE`) : exige la demande de l'agence, aucune contestation ouverte, le rapport des faits signé, les mesures complètes et les tâches bloquantes de clôture ; statut `CLOSED`, plus aucune écriture ensuite. **`archive`** (`archive_call`) : `CLOSED` → `ARCHIVED`. **Refus** : *Seule l'agence confirme la demande de clôture* ; *L'escale ne peut être close qu'après le départ* ; *L'agence n'a pas encore demandé la clôture* ; *Seule la capitainerie clot une escale* ; refus de point d'arrêt (contestation ouverte, mesure incomplète, rapport non signé).

### Relier une escale partenaire — `link` (`calls.link_partner`) — AGE (ses escales), CAP (deux agences)

| Champ | Libellé | Type | Obligatoire | Valeurs, validation |
| --- | --- | --- | --- | --- |
| `partner` | Référence de l'escale partenaire / Reference of the partner call | text | oui | référence (capitales) ou identifiant d'une escale du même port, différente de celle-ci ; introuvable → 404 |
| `link_kind` | Lien / Link | select | oui | `STS`, `OUTER` (ce navire à l'extérieur), `INNER` (à l'intérieur) ; le lien réciproque est posé sur l'autre escale (`RECIPROCAL_LINK`) |

**Effets** : `linked_call` et `link_kind` sur les deux escales, écriture au journal de chacune (`call.linked`). **Refus** : *L'escale partenaire est indiquée par l'agence* (ou par la capitainerie pour deux agences) ; *Choisissez une autre escale du même port* ; *Lien inconnu* ; escale close.

### Inviter une partie — `party_add` (`calls.register_organization` + `calls.add_party`) — AGE (TER, INS, COM, PRE, SVC), CAP (tout rôle)

| Champ | Libellé | Type | Obligatoire | Valeurs, validation |
| --- | --- | --- | --- | --- |
| `role` | Rôle / Role | select | oui | rôles invitables par l'acteur |
| `organization` | Organisation enregistrée / Registered organisation | select | oui ou `new` | id d'une organisation active du port portant le rôle (`allowed_roles`), ou `new` |
| `party_name`, `party_kind`, `party_email`, `party_phone` | Nouvelle organisation : nom, nature, courriel, téléphone | text, text (datalist), email, text | nom si `new` | mêmes règles qu'à l'annonce |
| `access` | Accès au dossier (1.5) | select | non | `FULL`, `READ`, `PARTIAL:<onglets>` (`ACCESS_PRESETS`) ; agent principal et CAP seulement, `FULL` sinon |

**Effets** : organisation créée le cas échéant (`organization.created`) ; `CallParty` (réutilisé s'il existe déjà actif) avec son accès ; journal `party.granted` ; si l'escale n'est plus en brouillon : notification *Vous êtes invité sur l'escale…* et convocation (lien d'accès émis pour une partie sans compte) ; les ordres de service en attente de prestataire lui sont attribués s'il est seul de son rôle (`assign_pending_providers`). **Refus** : *L'escale est close* ; *Cette organisation n'est pas active dans ce port* ; *… n'est pas habilitée au rôle …* ; *L'agence ne peut inviter que des terminaux, des inspecteurs, des armateurs/affréteurs, des prestataires, des services nautiques et des agences associées* ; *Cette agence est l'agent principal de l'escale* ; *Nommez l'organisation que vous invitez*.

### Désigner pour la terre, révoquer un rôle — `party_shore`, `party_revoke` — AGE, CAP

| Champ | Type | Obligatoire | Valeurs |
| --- | --- | --- | --- |
| `party_id` | hidden | oui | `CallParty` de l'escale |
| `reason` (révocation) | text | oui | libre |

**`party_shore`** (`designate_shore_side`) : la partie TER ou PRE désignée enregistre les jalons et le chiffre côté terre et contresigne pour la terre ; journal `party.shore_side`. **`party_revoke`** (`revoke_party`) : `revoked_at`, `revoke_reason` ; l'accès cesse aussitôt, les saisies restent ; les liens d'accès de l'organisation sur l'escale sont révoqués ; journal `party.revoked`. **Refus** : *L'agence ou la capitainerie désigne le côté terre* ; *Seul un terminal ou un prestataire actif de l'escale peut parler pour la terre* ; *Un motif est requis* ; *Ce rôle n'est pas actif sur l'escale* ; *Seule la capitainerie peut révoquer ce rôle* (partie par défaut du port, ou rôle non invitable par l'agence).

### Accès du capitaine — `master_link` (`calls.issue_master_link`) — AGE

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `master_name` | Nom du capitaine / Master's name | text | oui | la signature est nominative | — |
| `channel` | Remis par / Handed over by | select | oui | `EMAIL`, `QR`, `PRINT`, `SMS`, `OTHER` | `EMAIL` |
| `vessel_position` | Navire / Vessel | select | oui | `OWN` ce navire, `INNER` navire intérieur (accostage à couple) | `OWN` |
| `send_to` (1.4) | Courriel du capitaine (facultatif) / Master's e-mail | email | non | adresse à laquelle la plateforme envoie l'accès avec la liste de ce que le port attend du navire (tâches NAV en attente et échéances) | — |
| `note` | Note de remise / Delivery note | text | non | libre | — |

**Effets** : `MasterAccessLink` rôle NAV (jeton et code stockés par empreinte ; `sent_to` = l'adresse), expiration = ETD + `master_link_grace_hours` du port, plafonnée à `master_link_max_days` ; lien, code et QR affichés **une seule fois** (session `fluxaa_new_master_link`) ; journal `master_link.issued` (AGE, CAP) ; avec une adresse : courriel « votre accès capitaine » (`preparation.access_mail`) et journal `master_link.sent`. **Refus** : *Le lien d'accès est émis par l'agence* ; *Le nom du capitaine est requis…* ; *L'escale est close* ; *L'expiration doit être dans le futur*.

### Accès d'une partie sans compte — `party_link` (`calls.issue_party_link`) — AGE, CAP

| Champ | Libellé | Type | Obligatoire | Valeurs |
| --- | --- | --- | --- | --- |
| `party_id` | Partie / Party | select | oui | `CallParty` actif de rôle TER, INS, COM, PRE ou SVC (`LINK_ROLES`) |
| `holder_name` | Nom du titulaire (facultatif : demandé au premier usage) / Holder's name | text ≤ 160 | non | vide → `/bord/nom/` au premier usage |
| `channel`, `note` | Remis par, Note | select, text | oui, non | comme ci-dessus |

**Effets** : lien de rôle `<rôle>` pour l'organisation, valable jusqu'à la clôture au plus tard `party_link_max_days` ; affiché une fois ; journal `party_link.issued` (AGE, CAP, le rôle). **Refus** : *Le lien d'accès d'une partie est émis par l'agence ou la capitainerie* ; *Ce rôle n'est pas actif sur l'escale* ; *Le rôle … décide ou conduit l'escale : il lui faut un compte, pas un lien* (CAP, APO, ADM, SUR, DIR).

### Révoquer un accès — `master_revoke`, `link_revoke` (`calls.revoke_master_link`) — AGE, CAP

| `link_id` | hidden | oui | `MasterAccessLink` de l'escale | `reason` facultatif (défaut —) |
| --- | --- | --- | --- | --- |

**Effets** : `revoked_at` ; la session du titulaire est refusée à sa prochaine requête ; journal `master_link.revoked`. **Refus** : *Seule l'agence ou la capitainerie peut révoquer cet accès*.

### Planifier ou annuler une étape — `stage_add`, `stage_cancel` (`stages.add_stage`, `stages.cancel_stage`) — AGE, CAP

| Champ | Libellé | Type | Obligatoire | Valeurs, validation |
| --- | --- | --- | --- | --- |
| `berth_kind` | Zone d'opération / Operating area | select | oui | `Berth.Kind` |
| `berth` | Poste / zone (facultatif, attribué par le port) | select | non | poste actif de la nature choisie |
| `operations` | Opérations à cette étape / Operations at this stage | cases | non | gabarits OPERATION actifs |
| `planned_from`, `planned_to` | Prévu du / au | datetime-local | non | fin après début |
| `reason` | Motif / Reason | text ≤ 300 | non (obligatoire pour annuler) | libre |
| `stage_id` (annulation) | hidden | oui | étape `PLANNED` de l'escale |  |

**Effets** : `CallStage` suivant (ordre n+1, `PLANNED`), ses tâches créées aussitôt pour toutes les parties (`instantiate_tasks`, lignes nouvelles seulement), journal `call.stage_planned`, parties notifiées ; l'annulation marque l'étape `CANCELLED` avec motif (jamais supprimée, ses tâches restent et peuvent être déclarées sans objet), journal `call.stage_cancelled`. **Refus** : *Les étapes d'une escale sont planifiées par l'agence ou la capitainerie* ; *L'escale est close ou le navire est parti* ; *Zone d'opération inconnue* ; *Le poste demandé ne correspond pas à la zone* ; *La fin de la fenêtre doit suivre son début* ; *Seule une étape planifiée peut être annulée* ; *Un motif est requis*.

## 13.4 Tâches et jalons

### Marquer une tâche faite ou décidée — `task_complete` (`tasks.complete_task`) — le rôle de la tâche (ou `ANY`)

| Champ | Libellé | Type | Obligatoire | Valeurs |
| --- | --- | --- | --- | --- |
| `task_id` | — | hidden | oui | tâche de l'escale visible du rôle |
| `note` | Note (facultatif) / Note (optional) | text | non | libre, gardée comme `completion_note` |

Depuis la 1.5, chaque tâche en attente de la personne porte sur sa ligne de l'onglet Tâches le formulaire qui l'exécute (`_task_execute.html`) : `document_upload` (fichier, titre ; type et tâche imposés), `request_create` (les champs du type), `request_decide` (une demande en attente), `milestone` (type et heure), ou ce `task_complete` ; les mêmes actions que les onglets de l'objet, avec un retour sur l'onglet Tâches (`back`). Un **feu vert** (`Task.green_light`) se donne par ce `task_complete` depuis le panneau de l'aperçu ou la ligne de tâche — COM y est admis.

**Effets** : tâche `DONE` avec l'heure, le rôle et la personne (`completed_by`, nom du titulaire de lien le cas échéant) ; journal `task.completed` ; l'alerte en cours s'éteint ; un point d'arrêt qui l'attendait s'ouvre ; pour un feu vert, notification temps réel *feu vert donné par …* à AGE, CAP, NAV, TER, APO. **Refus** : *Cette tâche n'est pas affectée à votre rôle* ; *Cette tâche est déjà close* ; *L'escale est close* ; *Les armateurs et affréteurs n'ont pas de droit de saisie…* (COM fournit des documents — sauf son feu vert) ; *Votre accès à cette escale est en lecture seule…* / *… ne couvre pas cette partie du dossier* (1.5) ; *Cette tâche exige la signature de chaque partie : utilisez « Signer »* ; *Cette tâche se réalise par sa demande (…)* ; *… par l'enregistrement de ses jalons* ; *… en fournissant le document attendu* — une tâche liée à un objet ne se clot que par cet objet.

### Signer une tâche conjointe — `task_sign` (`tasks.sign_task`) — chaque rôle signataire (rôle + cosignataires)

| `task_id` | hidden | oui | tâche `joint=True` | `note` : commentaire facultatif |
| --- | --- | --- | --- | --- |

**Effets** : `TaskSignature` (`SIGNED`, nominative) ; journal `task.signed` ; quand tous les rôles ont signé, la tâche passe `DONE` et le jalon système associé est enregistré (ex. liste de contrôle navire / terre signée). **Refus** : *Cette tâche est déjà close* ; *Votre rôle a déjà signé cette tâche* ; COM ne signe pas.

### Déclarer une tâche sans objet — `task_na` (`tasks.mark_not_applicable`) — rôles de `na_roles`

| `task_id` | hidden | oui |  | `reason` | Motif (obligatoire, tracé) / Reason | text | oui |
| --- | --- | --- | --- | --- | --- | --- | --- |

**Qui** : pour une décision, une demande ou une tâche attendue par un point d'arrêt, seul le rôle affecté (jamais un corôle ni le demandeur) ; pour une tâche conjointe, seule la capitainerie avec second facteur ; sinon le rôle, ses corôles et la capitainerie. **Effets** : statut `NA`, `na_reason`, journal `task.not_applicable`. **Refus** : *Un motif est requis* ; *Cette tâche est déjà close* ; *Cette tâche ne peut être déclarée sans objet* ; escale close.

### Contresigner ou contester une tâche — `task_countersign` (`tasks.countersign_task`) — corôle d'une tâche faite, autre que celui qui l'a faite (onglet Tâches, *Contresigner*, depuis la 1.8 ; API `POST …/tasks/<id>/countersign/`)

| Champ | Libellé | Type | Obligatoire | Valeurs |
| --- | --- | --- | --- | --- |
| `task_id` | — | hidden | oui | tâche faite, non conjointe, visible du rôle |
| `comment` | Commentaire (facultatif pour contresigner, obligatoire pour contester) / Comment (optional to countersign, required to contest) | text | pour contester | libre |
| `contest` | boutons *Contresigner* (`0`) / *Contester* (`1`, confirmation) | submit | oui | `0` ou `1` |

Offert sur la ligne d'une tâche **faite**, non conjointe, à un co-rôle autre que celui qui l'a faite et qui n'a pas encore répondu, escale non close. **Effets** : `TaskSignature` `COUNTERSIGNED` ou `CONTESTED`, journal `task.countersigned` ; une contestation ouvre un différend (`TASK`) avec le rôle qui a fait la tâche ; l'état de la ligne affiche *contresignée par : …* / *contestée par : …*. **Refus** : *Les tâches conjointes se signent, ne se contresignent pas* ; *Seule une tâche faite peut être contresignée* ; *Votre rôle a déjà répondu* ; escale close.

### Ajouter une tâche ad hoc — `task_adhoc` (`tasks.create_ad_hoc_task`) — AGE, CAP

| Champ | Libellé | Type | Obligatoire | Valeurs |
| --- | --- | --- | --- | --- |
| `title_fr`, `title_en` | Tâche (français), Tâche (anglais) | text | FR oui | libres |
| `role` | Rôle / Role | select | oui | AGE, NAV, TER, CAP, APO, SVC, ADM, SUR, INS, PRE |
| `anchor` | Ancrage / Anchor | select | non | vide, ETA, ETB, ATB, T0, T1, ATD |
| `offset_hours` | Décalage (heures, négatif = avant) / Offset | number | non | entier, converti en minutes |

**Effets** : tâche `template_code=""` marquée ad hoc, nature C, jamais bloquante, échéance calculée si l'ancrage est connu ; journal `task.ad_hoc` ; elle apparaît aussitôt dans les tâches du rôle et ses rappels suivent les règles ordinaires. **Refus** : *Ancrage inconnu*.

### Enregistrer un jalon — `milestone` (`milestones.record_milestone`) — rôle émetteur du type ; types d'origine : TER, NAV, PRE, SVC, CAP, INS, AGE

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `type` | Jalon / Milestone | select | oui | code d'un `MilestoneType` actif du port, émis par le rôle (jamais un type SYSTEM) | — |
| `declared_at` | Heure déclarée (heure du port) / Declared time | datetime-local | oui | pas dans le futur (tolérance 5 min) | maintenant |
| `cause` | Cause — pour une interruption / Cause | select | si `INTERRUPTION_START` | code d'une `InterruptionCause` active (liste fermée) | — |
| `cause_reason` | Motif (obligatoire pour « Autre ») / Reason | text | si la cause l'exige | libre | — |
| `related_id` | Interruption que ce jalon termine / Interruption that ends | select | si `INTERRUPTION_END` | arrêt ouvert de l'escale, enregistré par la même partie | — |
| `note` | Note | text ≤ 2 000 | non | libre | — |
| `paper` | Ressaisie depuis la procédure papier / Re-entry from the paper fallback | checkbox | non | `1` → source `PAPER`, marquée différée | `ONLINE` |
| (API) `rectifies_id`, `rectification_reason` | Rectifie le jalon, Motif | int, text | pour une rectification | même type, même émetteur, motif obligatoire | — |
| (API) `client_uuid`, `device_recorded_at`, `role`, `photo` | — | — | non | idempotence de la synchronisation, heure de l'appareil, rôle choisi, photo jointe | — |

**Effets** : `Milestone` scellé (`seal`) avec `declared_at`, `recorded_at`, source, `deferred` (synchronisé après le seuil ou déclaré plus de `FLUXAA_LATE_ENTRY_SECONDS` = 30 min avant son enregistrement) ; journal `milestone.recorded` (indicateurs *saisie différée*, *rectification*, *saisie concurrente*) ; contresignatures attendues créées pour les rôles du type, contresignataires notifiés ; effets du type : ancre de l'escale (`sets_anchor` ATA, NOR, ATB, T0, T1, ATD), avancement du statut (`sets_status` le long de la chaîne opérationnelle), tâches closes (`completes_tasks`), changement d'étape (`stages.on_milestone`) ; un type gardé par un point d'arrêt est évalué à l'heure déclarée — une autorisation en vigueur alors mais échue à l'enregistrement laisse passer le jalon marqué différé et crée une alerte à la capitainerie et à l'agence ; une **saisie concurrente** (même type, même étape, autre partie) ne remplace rien : le jalon est marqué `is_conflict` et une contestation est ouverte d'office (`auto`) entre les deux émetteurs. **Refus** : *L'escale est close* ; *Ce jalon est enregistré par la plateforme* ; *Une autre organisation parle pour la terre sur cette escale…* ; *Un jalon ne peut être déclaré dans le futur* ; *Une interruption exige une cause de la liste fermée* ; *La cause « … » exige un motif* ; *Indiquez l'interruption qui se termine* ; *Cette interruption est déjà close* ; *La fin ne peut précéder le début* ; *La fin d'une interruption est enregistrée par la partie qui en a enregistré le début* ; *« … » est enregistré par … seulement (émetteur unique)* ; refus de point d'arrêt (tâche manquante nommée, écriture `holdpoint.refused`).

### Contresigner ou contester un jalon — `countersign` (`milestones.countersign_milestone`) — rôles contresignataires et contestataires du type

| Champ | Libellé | Type | Obligatoire | Valeurs |
| --- | --- | --- | --- | --- |
| `milestone_id` | — | hidden | oui | jalon visible de l'escale |
| `contest` | — | hidden | non | `1` = contestation |
| `comment` | Motifs (obligatoire) / Grounds (mandatory) | textarea | si contestation | libre |

**Effets** : `MilestoneSignature` `COUNTERSIGNED` ou `CONTESTED`, nominative ; journal `milestone.countersigned` ; une contestation ouvre une `Dispute` rattachée au jalon avec l'émetteur pour contrepartie ; le silence au-delà de `countersign_delay_minutes` du port devient `TACIT` par le planificateur (`milestone.tacit`, jamais un accord). **Refus** : *Une contestation expose ses motifs* ; *Une autre organisation parle pour la terre…* ; *Votre rôle a déjà contresigné / contesté ce jalon* ; l'émetteur ne contresigne pas son propre jalon.

### Rectifier un jalon — API seulement (`POST …/milestones/` avec `rectifies_id`)

Un jalon ne se modifie pas : la rectification est un nouveau jalon du même type, par le même émetteur, avec un motif, lié à l'ancien (`is_rectification`) ; les deux restent visibles et figurent sur le rapport des faits ; les contresignataires sont sollicités à nouveau. **Refus** : *Une rectification concerne un jalon du même type* ; *Seul l'émetteur d'un jalon peut le rectifier* ; *Une rectification exige un motif*.

## 13.5 Demandes et décisions

### Nouvelle demande — `request_create` (`requests.create_request` puis `submit_request`) — rôles demandeurs du type

| Champ | Libellé | Type | Obligatoire | Valeurs, validation |
| --- | --- | --- | --- | --- |
| `type` | Type / Type | hidden (choisi par `?type=` dans la colonne latérale) | oui | code d'un `RequestType` actif du port dont `requester_roles` ∩ rôles de la personne |
| un champ par entrée de `form_schema` | `label_fr` / `label_en` du schéma | selon `type` : `text` (texte), `textarea`, `select` (options du schéma), `datetime` (datetime-local, heure du port), `number` / `integer`, `boolean` (case) | `required` du schéma | `validate_form` : obligatoires présents, nombres et dates valides, choix parmi les options ; les clés inconnues sont ignorées |
| `provider` | Prestataire qui exécute la prestation / Provider | select | si plusieurs organisations tiennent le rôle exécutant | `Organization` partie à l'escale avec `executor_role` ; un seul candidat → attribué d'office ; aucun → nommé plus tard |

**Effets** : `ServiceRequest` `<référence>-Rnn`, confidentialité du type, données validées, `CREATED` puis `SUBMITTED` (journal `request.created`, `request.submitted`) ; les autorités décideuses — ou, pour un ordre de service sans décideur, le prestataire — sont notifiées (`notify_submission`) ; sur un brouillon, la notification attend la déclaration ; la tâche liée au type (`request_type_code`, côté demandeur) est close par la soumission. **Refus** : type inconnu → 404 ; *Le champ « … » est obligatoire* ; *… doit être un nombre* ; *… doit être une date et une heure* ; *Choix invalide pour « … »* ; *Choisissez le prestataire parmi les organisations participant à l'escale* ; escale close.

Les types de demande livrés (feu vert, poste, mouvement, libre pratique, formalités, services nautiques, soutage, déballastage, dégazage, travaux à chaud, immobilisation, STS, accostage à couple, collecte des déchets, relève d'équipage…) et leurs schémas sont dans l'onglet *Catalogues* ; chaque type décidé a son acte écrit `AUTH_<TYPE>` dans l'onglet *Formulaires standards*.

### Prendre en instruction — `request_review` (`requests.take_under_review`) — rôles décideurs

`request_id` seulement. **Effets** : `SUBMITTED` → `UNDER_REVIEW`, journal `request.under_review`. **Refus** : *Le rôle demandeur ne peut instruire sa propre demande (règle 2)* ; transition interdite.

### Décider — `request_decide` (`requests.decide_request`) — rôles décideurs du type, session forte exigée

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `request_id` | — | hidden | oui | demande `SUBMITTED` ou `UNDER_REVIEW` visible | — |
| `decision` | Décision / Decision | select | oui | `APPROVED`, `APPROVED_COND`, `INFO_REQUIRED`, `REFUSED` | — |
| `berth` | Poste ou zone attribué / Berth or area assigned | select | si le type attribue un poste (`assigns_berth`) | poste actif de la nature de l'escale ou d'une étape planifiée | — |
| `valid_from` | Effet / Effective from | datetime-local | non | heure du port | maintenant |
| `valid_until` | Valide jusqu'au / Valid until | datetime-local | non | après `valid_from` | `valid_from` + `validity_hours` du type |
| `conditions` | Conditions | text | si `APPROVED_COND` | libre | — |
| `reason` | Motif (obligatoire pour un refus ou un complément) / Reason | textarea | si `REFUSED` ou `INFO_REQUIRED` | libre ; pour un contrôle d'acceptabilité ou un type à motif N3, le motif d'un refus n'est lisible que de l'agence, de l'armateur et du service instructeur et ne figure pas dans la charge utile du journal | — |

**Effets** : statut de la demande, `decision_role` / `decision_org` / `decision_user` / `decided_at`, journal `request.decided` ; en cas d'approbation : **`Authorization`** numérotée `AUT-<PORT>-<année>-<nnnnnn>`, scellée, avec `verification_code` public, validité, conditions, poste ; le poste attribué va à l'étape concernée (`stages.assign_berth`) et à l'escale ; statut d'escale avancé si le type le prévoit (`approval_status`, ex. feu vert → `ACCEPTED`, poste → `PLANNED`) ; jalon système enregistré si le type le prévoit (`approval_milestone`) ; tâches closes (`decision_completes`) ; un refus peut faire passer l'escale à `REJECTED` (`refusal_status`) ; **l'acte écrit de la décision** (`AUTH_<TYPE>`, approbation ou refus) est généré et déposé aussitôt dans les documents de l'escale sous le rôle décideur (`file_decision_act` → `forms.auto_issue`), avec la confidentialité de la demande et ses lecteurs (le demandeur lit toujours l'acte de sa demande), le code de vérification et son QR pour une approbation, jamais le motif d'un refus restreint ; demandeur, agence (et armateur pour un vetting) notifiés ; les points d'arrêt `GREEN_LIGHT` et `BERTH_ASSIGN` sont vérifiés avant d'approuver. **Refus** : `StrongAuthRequired` → renvoi vers le second facteur ; *Décision inconnue* ; *Le rôle ou la personne demandeur ne peut jamais décider sur sa propre demande (règle 2)* ; *Cette demande n'attend pas de décision* ; *Un refus ou une demande de complément expose son motif* ; *Une approbation sous conditions énonce les conditions* ; *L'expiration doit suivre la date d'effet* ; *Sélectionnez le poste ou la zone attribué* ; *Le poste attribué ne correspond pas à la zone d'opération de l'escale ni d'une étape planifiée* ; refus de point d'arrêt. Une défaillance de la génération de l'acte ne bloque jamais la décision : elle est journalisée côté serveur et l'autorité émet l'acte à la main depuis la page Formulaires.

### Confirmer la prestation — `request_schedule`, `request_execute` (`requests.schedule_request`, `execute_request`) — rôle exécutant (le prestataire désigné)

| Champ | Libellé | Type | Obligatoire | Valeurs | Défaut |
| --- | --- | --- | --- | --- | --- |
| `request_id` | — | hidden | oui | ordre de service visible | — |
| `scheduled_for` | Prévu pour / Scheduled for | datetime-local | oui (programmation) | heure du port | maintenant |
| `note` | Note | text | non (exécution) | libre | — |

**Effets** : `SCHEDULED` (journal `request.scheduled`) puis `EXECUTED` (`request.executed`, `executed_at`, `executed_by`) ; un ordre sans autorité décideuse se programme dès `SUBMITTED`, un ordre décidé seulement après approbation ; tâches closes par la programmation (`decision_completes`) et par l'exécution (`execution_completes`). **Refus** : *Cet ordre de service est exécuté par un autre prestataire* ; *Cette demande n'attend pas…* ; transition interdite.

### Nommer le prestataire — `request_provider` (`requests.assign_provider`) — la partie demandeuse

| `request_id` | hidden | oui |  | `provider` | Prestataire / Provider | select | oui | organisation candidate (`provider_candidates`) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |

**Effets** : `provider_org` ; le prestataire est notifié (`notify_submission`). **Refus** : *Cette demande n'est pas exécutée par un prestataire* ; *Seule la partie demandeuse nomme le prestataire* ; *Le prestataire de cet ordre ne peut plus être choisi* ; *Choisissez le prestataire parmi les organisations participant à l'escale*.

### Soumettre à nouveau, annuler — `request_submit`, `request_cancel` — la partie demandeuse

| `request_id` | hidden | oui |  | `reason` (annulation) | Motif | text | oui |
| --- | --- | --- | --- | --- | --- | --- | --- |

**Effets** : `INFO_REQUIRED` → `SUBMITTED` (journal `request.submitted`, autorité notifiée) ; `CREATED` / `SUBMITTED` / `INFO_REQUIRED` → `CANCELLED` (journal `request.cancelled`). **Refus** : *Seule la partie demandeuse soumet / annule la demande* ; *Un motif est requis* ; transition interdite (une demande décidée ne s'annule pas : l'autorité annule l'autorisation, `cancel_authorization`, motif obligatoire, journal `authorization.cancelled`).

### Expiration — planificateur (`requests.expire_authorizations`)

Sans formulaire : une autorisation échue passe la demande à `EXPIRED` (journal `authorization.expired`), demandeur et agence alertés ; l'état affiché (*valide*, *expirée*, *annulée*, *pas encore en vigueur*) est toujours recalculé à l'instant.

## 13.6 Documents, mesures et journal de pompage

### Déposer un document — `document_upload` (`documents.upload_document`) — rôles émetteurs du type (`DocumentType.issuer_roles`, sinon tout rôle ayant « C » sur document)

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `task_id` | Pour la tâche / For the task | select | non | tâches `PENDING` de l'escale attendant un document (`document_type_code`) dont le rôle ou un co-rôle est tenu par la personne ; présélection par `?task=` depuis l'onglet Tâches | — |
| `type` | Type / Type | select | oui | `DocumentType` actif du port, non généré, dont `issuer_roles` ∩ rôles de la personne ; présélection par `?type=` ; une tâche désignée exige exactement le type qu'elle attend | — |
| `title` | Titre (facultatif) / Title | text | non | libre | libellé du type |
| `confidentiality` | Confidentialité | select | non | *défaut du type*, `N1` toutes parties, `N2` restreint, `N3` bilatéral ; `N4` jamais (espace sûreté) | `default_confidentiality` du type |
| `counterpart_role` | Contrepartie (N3) / Counterpart | select | si `N3` | AGE, NAV, TER, COM, INS, CAP ; à défaut, premier `audience_roles` du type | — |
| `file` | Fichier / File | file | oui | extensions `.pdf .png .jpg .jpeg .webp .heic .tif .tiff .doc .docx .xls .xlsx .csv .txt .eml .msg .html .xml .json .zip` ; taille ≤ `FLUXAA_MAX_UPLOAD_MB` (25 Mo) ; non vide ; type MIME reconnu sur les premiers octets pour PDF, PNG, JPEG, WebP (un fichier qui prétend l'être sans l'être est stocké en octets bruts, téléchargement seulement) | — |
| `previous_id` | *Nouvelle version* (bouton du document) | hidden | non | document `ISSUED` ou `SIGNED` de la même escale et du même type, non généré, dont la personne est l'émetteur | — |
| (ligne de tâche, 1.5) | *Fournir le document* sur l'onglet Tâches | `task_id` et `type` cachés, `file`, `title` | — | le type est celui que la tâche attend ; un document demandé à l'annonce sous un libellé libre attend le type `OTHER` | — |

**Effets** : `Document` en statut `ISSUED`, version 1 (ou version du précédent + 1, le précédent passant `REPLACED`), empreinte SHA-256, taille, type MIME, `issuer_role` / `issuer_org` / `issuer_user` ou `issuer_master`, `required_signers` = `signer_roles` du type, lecteurs N2 (`audience_roles` du type et du document), `retention_until` = aujourd'hui + `retention_years` du type ; journal `document.issued` (visible des lecteurs du document) ; la tâche désignée — ou l'unique tâche en attente de ce type pour le rôle émetteur — est close par le dépôt (`system_complete`, preuve `document:<id>`) ; si le type exige des signatures, la tâche attend la dernière signature et les signataires sont notifiés (clé `document:<id>:sign`). Un type `is_bill_of_lading` passe par le verrou `BL_ISSUE` (`holdpoints.check`) : refus `LockRefused` journalisé `holdpoint.refused`. Depuis l'application de terrain, le dépôt porte `client_uuid` (idempotent) et `deferred` (saisie différée). **Refus** : *Choisissez un fichier* ; *Type de document inconnu* ; *L'escale est close* ; *Ce document est généré depuis le registre, jamais déposé (EF-7.3)* ; *Les documents N4 sont déposés dans l'espace sûreté seulement* ; *Un document bilatéral (N3) nomme sa contrepartie* ; *Type de fichier non accepté (…)* ; *Fichier trop volumineux (max 25 Mo)* ; *Le fichier est vide* ; *La tâche … attend un autre document : …* ; *La tâche … n'est pas accomplie par la fourniture d'un document* ; *Cette tâche est déjà close* ; *Une nouvelle version concerne la même escale et le même type* ; *Seul un document émis ou signé peut être remplacé* ; *Seul l'émetteur publie une nouvelle version* ; refus du verrou du connaissement.

### Signer — `document_sign` (`documents.sign_document`) — rôles signataires requis qui n'ont pas encore signé

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `document_id` | — | hidden | oui | document `ISSUED` visible, dont `required_signers` contient un rôle de la personne non encore signé | — |
| `signature_image` | Signature manuscrite (facultative) / Hand-drawn signature | hidden (canvas `sigpad`, bouton *Effacer*) | non | data URL `data:image/png;base64,` de 400 000 caractères au plus | vide |

**Effets** : `DocumentSignature` (rôle, libellé du signataire, `signed_at`, `document_sha256` de la version exacte, image, sceau), journal `document.signed` ; quand tous les rôles requis ont signé : statut `SIGNED` (cette version est figée ; un changement crée une nouvelle version), journal `document.fully_signed` ; si le port exige des signatures pour ce type, la tâche liée — ou, à défaut, la seule tâche en attente de ce type assignée à l'émetteur (rôle ou co-rôle) — est close (1.8 : jamais la tâche d'une autre partie). **Refus** : *Seul un document émis en attente de signatures peut être signé* ; *Image de signature invalide* ; aucun rôle signataire en attente ; escale close.

### Annuler — `document_cancel` (`documents.cancel_document`) — l'émetteur (même organisation) — onglet Documents, *Annuler* sur la ligne du document (depuis la 1.8), confirmation

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `document_id` | — | hidden | oui | document visible, `DRAFT`, `ISSUED` ou `SIGNED` | — |
| `reason` | Motif / Reason | text | oui | non vide | — |

**Effets** : statut `CANCELLED`, `cancel_reason`, journal `document.cancelled` ; le document reste lisible (jamais supprimé). **Refus** : *Seul l'émetteur annule un document* ; *Un motif est requis* ; *Ce document ne peut plus être annulé* ; escale close.

### Consulter, télécharger — `document_download` (`/escales/<id>/documents/<doc>/`) — lecteurs du document

Sans formulaire. Chaque consultation est inscrite au journal d'accès (`download`). Affichage dans le navigateur (`?inline=1`) pour les PDF et images reconnus sur leur contenu et pour les documents HTML générés par la plateforme (rapport des faits, formulaires), sous `Content-Security-Policy: sandbox` ; tout fichier envoyé par une partie est sinon servi en `application/octet-stream` (téléchargement), jamais rendu comme une page du site. Lecteurs : N1 toutes les parties, N2 superviseurs (`AGE`, `CAP`, `DIR`) + `COM` + émetteur + signataires + `audience_roles`, N3 émetteur et contrepartie ; un prestataire (`PRE`) ne lit que ses propres pièces N1.

### Ouvrir une mesure — `measurement_open` (`measurements.create_measurement`) — INS, TER, NAV (natures depuis la 1.5 : jaugeage initial / final, draft survey initial / final, pesée à terre, pointage ; unités `QUANTITY_UNITS`)

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `kind` | Nature / Kind | select | oui | `INITIAL` jaugeage initial, `FINAL` jaugeage final, `OBQ`, `ROB`, `BL` chiffre du connaissement, `OTHER` | `INITIAL` |
| `unit` | Unité / Unit | select | oui | `MT`, `M3` (m³ @15 °C), `BBL` (bbl @60 °F) | `MT` |

**Effets** : `Measurement` (produit = `PortCall.product`, `tolerance_pct` = `Port.quantity_tolerance_pct`, 0,300 % par défaut, figée à l'ouverture), journal `measurement.created` visible des rôles ayant « V » sur mesure. L'onglet est masqué aux autres rôles (*Les quantités ne sont pas visibles de votre rôle*). **Refus** : *Nature de mesure inconnue* ; escale close.

### Saisir ma valeur — `measurement_value` (`measurements.add_value`) — NAV pour le bord, TER pour la terre (l'organisation qui parle pour la terre), INS pour l'inspecteur — un émetteur par valeur (règle 1)

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `measurement_id` | — | hidden | oui | mesure de l'escale | — |
| `party` | Partie / Party | select | oui | parmi `SHIP`, `SHORE`, `SURVEYOR` selon les rôles tenus (`SHIP` ↔ NAV, `SHORE` ↔ TER, `SURVEYOR` ↔ INS) | la première tenue |
| `value` | Quantité / Quantity | text `inputmode=decimal` | oui | nombre ≥ 0, virgule ou point décimal acceptés (`parse_decimal` refuse une valeur mêlant les deux) ; prérempli depuis le connaissement validé par l'assistant pour une mesure `BL` (`?prefill_bl=`, étiquette *prérempli — à vérifier*) | — |
| `temperature_c` | Température (°C) | text décimal | non | nombre | — |
| `density` | Densité / Density | text décimal | non | nombre | — |
| `note` (API, terrain) | Note | text | non | libre | — |

**Effets** : `MeasurementValue` scellée (sceau sur mesure, partie, valeur, rôle, auteur, heure, valeur corrigée), `declared_at` / `entered_at`, `deferred` si saisie différée (terrain : `source`, `device_recorded_at`, `client_uuid` idempotent) ; une nouvelle valeur de la même partie devient la valeur courante, la précédente reste au registre (`supersedes`) ; journal `measurement.value` ; les écarts bord/terre, bord/inspecteur, terre/inspecteur sont recalculés à l'affichage ; si |bord − terre| dépasse la tolérance : `Alert` de nature `QUANTITY` (*écart bord/terre x % (tolérance y %) — ouvrir une contestation si nécessaire ; la plateforme ne tranche pas*) et notification temps réel NAV, TER, INS, AGE, COM. La plateforme ne désigne jamais de valeur de référence ; une mesure sans valeur bord ou terre bloque la clôture (point d'arrêt `CLOSE`). **Refus** : *Partie inconnue* ; *Cette valeur est saisie par son titulaire seulement (émetteur unique)* ; *L'escale est close* ; *Une quantité est un nombre positif* ; *« … » doit être un nombre* ; *Une correction concerne une valeur de la même partie* ; *Le chiffre terre est saisi par le terminal qui parle pour la terre sur cette escale*.

### Journal de pompage — `pumping` (`measurements.add_pumping_entry`) — TER, NAV

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `sheet_id` (1.4) | Feuille (citerne) / Sheet (tank) | select | non | une feuille ouverte du côté ; sans valeur, la feuille ouverte du côté la plus récente (appli terrain) | la première |
| `declared_at` | Heure / Time | datetime-local (`data-default-now`) | non | heure du port | maintenant |
| `pressure_bar` | bar | text décimal | non | pression au collecteur | — |
| `level_mm` (1.4) | Niveau (mm) / Level | text décimal | non | niveau (dip) ou creux de la citerne | — |
| `temperature_c` | °C | text décimal | non | température | — |
| `hourly_m3` (1.4) | Transféré depuis le précédent (m³) / Moved since previous | text décimal | non | vide → \|niveau − niveau précédent (ou de départ)\| / 1000 × barème de la feuille | calculé |
| `cumulative_m3` (1.4) | Cumul (m³) / Cumulated | text décimal | non | vide → cumul précédent + transféré ; cumul (t) = cumul × densité × VCF | calculé |
| `rate_m3h` | m³/h | text décimal | non | débit ; vide → transféré ÷ heures depuis le relevé précédent | calculé |
| `note` | Remarque / Remark | text (300) | non | libre (début du déchargement, changement de bac…) | — |
| `tank`, `device_id`, `automatic` (API) | — | — | non | citerne ; relevé instrumenté : source `AUTOMATIC`, identifiant de l'appareil ; `client_uuid` idempotent | — |

**Effets** : `PumpingLogEntry` (`recorded_at`, rôle, auteur, côté par la feuille, `deferred` si saisie différée), journal `pumping.entry` ; la ligne est appariée au relevé de l'autre bord déclaré à moins de 45 minutes (`compare_sides`) et l'écart terre − bord horaire ou cumulé au-delà de la tolérance du port crée une alerte `QUANTITY` et une notification temps réel aux lecteurs du journal (*arrêt pour investigation*) ; notification groupée *relevés en cours* (une par côté et fenêtre de six heures). **Refus** : *L'escale est close* ; *« … » doit être un nombre* ; *Les relevés du bord sont saisis par le navire, ceux de la terre par le terminal* ; *Les relevés de la terre sont saisis par le terminal qui parle au nom du côté terre* ; *Cette feuille est terminée* ; *Cette feuille appartient à une autre escale*.

### Ouvrir une feuille de journal de pompage — `sheet_open` (`measurements.open_pumping_sheet`) — NAV (feuille bord), TER parlant pour la terre (feuille terre) — 1.4

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `tank` | Citerne / bac — Tank | text (40) | non | bac à terre ou citernes du navire concernés | — |
| `product` | Produit / Product | text | non | — | produit de l'escale |
| `start_level_mm`, `expected_stop_level_mm` | Niveau de départ, niveau d'arrêt prévu (mm) | text décimal | non | — | — |
| `m3_per_metre` | m³/m | text décimal | non | barème : volume par mètre de niveau | — |
| `density`, `vcf` | Densité (t/m³), VCF | text décimal | non | — | — |
| `planned_quantity_m3`, `planned_quantity_mt` | Prévu (m³), prévu (t) | text décimal | non | t vide → m³ × densité × VCF | calculé |
| `expected_rate_m3h`, `expected_pressure_bar` | Débit attendu (m³/h), pression attendue (bar) | text décimal | non | — | — |
| `estimated_start`, `estimated_completion` | Début estimé, fin estimée | datetime-local | non | heure du port | — |

**Effets** : `PumpingLogSheet` (côté selon le rôle, auteur), journal `pumping.sheet`, notification aux lecteurs du journal. **Refus** : rôle sans côté (*Les relevés du bord sont saisis par le navire…*) ; terminal qui ne parle pas pour la terre ; escale close.

### Terminer une feuille — `sheet_close` (`measurements.close_pumping_sheet`) — le côté de la feuille — 1.4

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `sheet_id` | — | hidden | oui | une feuille de l'escale, du côté de la personne | — |
| `actual_stop_level_mm`, `final_volume_m3` | Niveau d'arrêt réel (mm), volume final (m³) | text décimal | non | volume final vide → dernier cumul de la feuille | calculé |
| `note` (API) | Note | text | non | ajoutée à la note de la feuille | — |

**Effets** : `closed_at`, journal `pumping.sheet_closed` ; la feuille n'accepte plus de relevé. **Refus** : *Cette feuille est déjà terminée* ; côté ou escale close.

### Relever une citerne — `tank_reading` (`measurements.add_tank_reading`) — NAV (citernes du navire), TER parlant pour la terre (bacs du terminal) — 1.4

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `measurement_id` | — | hidden | oui | une mesure de l'escale | — |
| `tank` | Citerne / bac — Tank | text (40) | oui | nom de la citerne (3P) ou du bac (TK-101) | — |
| `level_mm`, `temperature_c`, `free_water_mm`, `density`, `tov_m3`, `gov_m3`, `vcf`, `gsv_m3`, `weight_mt` | creux / innage (mm), °C, eau libre (mm), densité à 15 °C, TOV, GOV, VCF, GSV (m³), masse (t) | text décimal | au moins une valeur | GSV vide → GOV × VCF ; masse vide → GSV × densité (API MPMS ch. 12) | calculé |
| `declared_at` | Heure du relevé / Time of the reading | datetime-local (`data-default-now`) | non | heure du port | maintenant |
| `note` | Note | text (300) | non | libre | — |
| `supersedes` | — | hidden | non | relevé du même côté et de la même mesure que celui-ci corrige (bouton *Corriger*) | — |
| `side` (API) | — | — | non | `SHIP` ou `SHORE` ; déduit du rôle sinon | selon le rôle |

**Effets** : `TankReading` scellé, état *en attente de l'inspecteur*, visible de son côté et de l'inspecteur seulement ; journal `tank.reading` (rôle, INS) ; notification temps réel à l'inspecteur (une par mesure, côté et heure). **Refus** : *Nommez la citerne ou le bac* ; *Saisissez au moins une valeur* ; *Une correction porte sur un relevé de la même partie* ; rôle qui n'est pas le côté ; escale close.

### Valider ou rejeter un relevé — `tank_review` (`measurements.review_tank_reading`) — INS — 1.4

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `reading_id` | — | hidden | oui | un relevé visible de l'inspecteur, en attente, non remplacé | — |
| `decision` | Valider / Rejeter — Validate / Reject | hidden (`validate`, `reject`) | oui | — | — |
| `note` | Motif / Reason | text (300) | pour un rejet | libre | — |

**Effets** : `TankReadingReview` scellé ; validé → journal `tank.validated` (lecteurs des mesures), relevé visible de tous les lecteurs, total des citernes validées mis à jour, notification groupée aux lecteurs ; rejeté → journal `tank.rejected` (côté, INS), notification temps réel au côté et à l'agence, le côté enregistre un relevé corrigé. **Refus** : *Les relevés de citernes sont validés par l'inspecteur* ; *Ce relevé a déjà été examiné* ; *Ce relevé a été corrigé : examinez le dernier relevé* ; *Un rejet indique son motif*.

### Liste de contrôle de sécurité en ligne — `checklist_open`, `checklist_answer`, `checklist_sign`, `checklist_cancel` (`services/checklist`) — NAV et TER parlant pour la terre ; annulation AGE, CAP — 1.4 (page `/escales/<id>/liste-de-controle/`) ; référentiel selon la nature de cargaison depuis la 1.5 (`SafetyChecklist.standard` : SSSCL, BLU, CARGO)

| Action | Champs | Validation | Effets |
| --- | --- | --- | --- |
| `checklist_open` | `repeat_interval_h` (décimal, facultatif) | une seule liste ouverte à la fois ; rôle d'un côté | `SafetyChecklist` v*n* avec les 45 points copiés ; journal `checklist.opened` ; notification temps réel à l'autre bord et à l'agence |
| `checklist_answer` | `part` (code de partie, pour le retour) ; `item_code` (répété : les points du formulaire) ; par point : `state_<code>` (`YES` / `NO` / `NA`), `remark_<code>` (300) ou `value_<code>` (accord, 300) ; `repetition` (0 = initial ; *n* pour une répétition) | le côté répond à ses points ; un *non* exige une remarque ; une valeur d'accord non vide ; liste ouverte — signée : points R seulement, en répétition ; seules les réponses qui changent sont enregistrées | `SafetyCheckAnswer` scellés (append-only) ; journal `checklist.answer` ; un *non* notifie l'autre bord, l'agence et la capitainerie en temps réel |
| `checklist_sign` | `comment` (300, facultatif) | tous les points du côté *oui* ou *S. O.*, accords écrits, pas déjà signé | `SafetyChecklistSignature` scellée ; signature de la tâche conjointe M0:28 pour le rôle ; seconde signature → liste `SIGNED`, M0:28 faite, jalon `SSSCL_SIGNED`, formulaire `SSSCL` déposé pré-rempli (lié à la liste), intervalle lu au point 5A.8 s'il manquait ; journaux `checklist.signed`, `checklist.completed` ; notifications (autre bord et agence ; puis NAV, TER, AGE, CAP, INS) |
| `checklist_cancel` | `reason` (300) | liste ouverte ; AGE ou CAP | `CANCELLED` avec motif ; journal `checklist.cancelled` |

**Refus** : *La liste de contrôle navire/terre est renseignée par le navire et le terminal* ; *…par le terminal qui parle au nom du côté terre* ; *Une liste de contrôle est déjà en cours* ; *Ce point est renseigné par l'autre partie* ; *Un « non » indique ce qui reste à faire (remarque)* ; *La liste est signée : seules les vérifications répétées…* ; *Les points répondus « non » doivent être résolus avant de signer : …* ; *Points non encore vérifiés : …* ; *Accords non encore écrits (partie 5A) : …* ; *Votre partie a déjà signé* ; *Seule une liste de contrôle ouverte peut être annulée*. Les mêmes actes existent dans l'API (`POST …/safety-checklist/`, `…/safety-checklist/answer|sign|cancel/`).

## 13.7 Contestations, échanges, rapport des faits, formulaires standards et assistant

### Ouvrir une contestation — `dispute_open` (`disputes.open_dispute`) — tout rôle sauf DIR (`OPENING_ROLES`), escale non close

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `target_kind` | Concerne / Concerns | select (onglet Contestations) ou hidden (depuis l'objet contesté) | oui | `OTHER` *un autre sujet (heures, documents, prestations…)*, `MEASUREMENT` *les quantités — le connaissement reste verrouillé jusqu'à la clôture* ; depuis un objet : `MILESTONE`, `TASK`, `DOCUMENT`, `REQUEST` | `OTHER` |
| `target_id` | — | hidden | non | identifiant d'un objet de l'escale de la nature indiquée | — |
| `subject` | Objet / Subject | text | oui | non vide, 250 caractères ; prérempli depuis une mesure (*nature — produit*) | — |
| `counterpart_role` | Contrepartie / Counterpart | select | non | AGE, NAV, TER, INS, SVC, CAP, APO, PRE (depuis une mesure : NAV, TER, INS, AGE hors rôles tenus) ; si l'objet contesté a un auteur unique de ce rôle, la contestation lui est adressée (organisation ou capitaine) | — |
| `statement` | Exposé / Statement | textarea | oui | non vide | — |

**Effets** : `Dispute` `DSP-<PORT>-<année>-<nnnnn>` en statut `OPEN`, première entrée `STATEMENT`, journal `dispute.opened` (visible de tous : l'en-tête est public, l'exposé et les réponses sont bilatéraux — ouvreur, contrepartie, capitainerie), notification de la contrepartie, de l'agence et de la capitainerie ; une contestation `MEASUREMENT` non close ferme le verrou `BL_ISSUE` et toute contestation non close bloque la clôture de l'escale (point d'arrêt `CLOSE`). La plateforme ouvre elle-même une contestation (`auto_created`) sur une contresignature contestée d'un jalon ou d'une tâche et sur des saisies concurrentes. **Refus** : *Une contestation énonce son objet et ses motifs* ; *Sujet de contestation inconnu* ; *L'élément contesté n'appartient pas à cette escale* ; escale close.

### Répondre — `dispute_respond` (`disputes.respond`) — la contrepartie (ou, sans contrepartie nommée, tout rôle ouvreur autre que l'ouvreur) ; l'ouvreur dès qu'une réponse existe

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `dispute_id` | — | hidden | oui | contestation `OPEN` ou `ANSWERED` de l'escale | — |
| `text` | Réponse / Response | textarea | oui | non vide | — |

**Effets** : entrée `RESPONSE` ; `OPEN` → `ANSWERED` à la première réponse d'un autre rôle que l'ouvreur ; journal `dispute.answered` ; notification de l'ouvreur et de la contrepartie. **Refus** : *Cette contestation est close* ; *La réponse est vide* ; *Cette contestation est adressée à une autre partie* ; escale close.

### Clore — `dispute_close` (`disputes.close`) — l'ouvreur (même organisation) ou la capitainerie ; jamais arbitrée

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `dispute_id` | — | hidden | oui | contestation non close | — |
| `agreed` | avec accord / sans accord | radio `1` / `0` (ouvreur) ; hidden `0` (capitainerie : *constate que la contestation s'achève sans accord : un accord appartient aux parties*) | oui | — | — |
| `text` | Comment elle s'achève / How it ends | textarea | oui | non vide | — |

**Effets** : entrée `CLOSURE`, statut `CLOSED_AGREED` ou `CLOSED_NOT_AGREED`, `closed_at`, journal `dispute.closed` ; le verrou du connaissement et la clôture de l'escale ne sont plus retenus par elle. **Refus** : *Cette contestation est déjà close* ; *Indiquez comment la contestation s'achève* ; *La capitainerie ne constate qu'une clôture sans accord : un accord appartient aux parties* ; un autre titulaire du rôle ouvreur (autre organisation) ne peut pas la clore.

### Ouvrir un échange — `thread_create` (`correspondence.create_thread`) — tout rôle sauf DIR (`WRITERS`), escale non close

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `subject` | Objet / Subject | text | oui | non vide, 250 caractères | — |
| `participants` | Avec / With | cases à cocher, un rôle par case (tous les rôles sauf ceux de la personne) | oui sauf N1 | codes de `ALL_ROLES` ; le rôle de l'auteur est toujours participant | — |
| `confidentiality` | Confidentialité | select | oui | `N2` restreint aux participants, `N3` bilatéral (exactement une autre partie), `N1` toutes les parties de l'escale ; `N4` refusé | `N2` |
| `body` | Message | textarea | oui | non vide | — |

**Effets** : `Thread` (participants triés, `related_kind` / `related_id` lorsqu'il est ouvert depuis un objet par l'API) et premier `Message`, journal `thread.created` (visible de tous en N1, des participants sinon), notification des parties invitées. **Refus** : *Les sujets de sûreté vont dans l'espace sûreté* ; *Un échange bilatéral réunit exactement deux parties* ; *Choisissez au moins une autre partie* ; *Objet et message sont requis* ; escale close.

### Répondre dans un fil — `thread_post` (`correspondence.post_message`) — participants du fil

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `thread_id` | — | hidden | oui | fil visible de l'escale | — |
| `body` | Répondre… / Reply… | text | oui | non vide | — |
| `document` (API) | pièce jointe | identifiant | non | document de la même escale, lisible de l'auteur | — |

**Effets** : `Message` (`author_label`, `sent_at`), `last_message_at` du fil ; notification des parties invitées et, dans sa propre organisation seulement, de la partie créatrice. Les fils d'un rôle se lisent par tout titulaire du rôle dans l'organisation participante (`rights.thread_visible`). **Refus** : *Vous n'êtes pas participant de cet échange* ; *Le message est vide* ; *La pièce jointe appartient à une autre escale* ; escale close.

### Rapport des faits — `statement` (`reports.issue_statement_of_facts`) — AGE, escale `OPS_COMPLETE` ou `DEPARTED` (onglet Aperçu)

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `remarks` | Remarques de l'agence (facultatives) / Agency remarks | textarea | non | libre ; prérempli par l'assistant après *Rédiger les remarques avec l'assistant* (étiquette *prérempli par l'assistant — relire avant de générer*) | vide |
| `remarks_assisted` | — | hidden `1` | non | présent quand le brouillon vient de l'assistant | — |

**Effets** : le rapport des faits est rendu depuis le registre seul (EF-7.3 : chronologie des jalons et contresignatures, interruptions et imputations, quantités, documents, contestations) par `reports.render_statement`, puis déposé comme document généré `SOF` (N1, signataires NAV et TER notifiés, version n + 1 si un rapport émis ou signé existe), rattaché à la tâche M0:36 ; les remarques sont imprimées sous le nom de l'agence avec la mention *rédigées par …* ou *projet préparé avec l'assistant IA, relu et validé par …* ; le **time sheet** (`TIME_SHEET`, M0:37) est déposé automatiquement dans la foulée (`forms.auto_issue`). Aperçu sans dépôt : `/escales/<id>/rapport-des-faits/` (journal d'accès `view`). **Refus** : *Le rapport des faits est produit par l'agence* ; *Le rapport des faits est produit après la fin des opérations*.

### Émettre un formulaire standard — `form_issue` (`forms.issue`) — rôles du formulaire (page Formulaires, `/escales/<id>/formulaires/`)

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `code` | — | hidden (bouton *Déposer tel quel* de la ligne ; *Émettre et déposer* avant la 1.8) | oui | code d'un des 94 formulaires offert à l'escale (`forms.offered` : rôles, opérations, **nature de cargaison** et gabarits du formulaire) et émis par un rôle de la personne | — |
| `as_role` (API) | — | — | non | quand la personne tient plusieurs rôles du formulaire | premier rôle tenu (ordre alphabétique) |

**Effets** : rendu HTML du formulaire prérempli (`forms.render`), déposé par `documents.upload_document` comme document généré du type du formulaire, nom `<référence>_<code>.html`, titre `<titre FR> / <titre EN> — <référence>`, numéro `CODE-RÉFÉRENCE-nn`, version n + 1 du document de même titre encore émis ou signé **déposé par la même partie** (1.8 ; une autre partie dépose le sien, version 1), confidentialité du type, signataires du type ; journal `document.issued`. L'aperçu (`/escales/<id>/formulaires/<code>/`) est libre et ne dépose rien. Le formulaire *Connaissement — données d'émission* passe par le verrou `BL_ISSUE`. Les dépôts automatiques (acte de chaque décision, NOR, time sheet) sont décrits en 4.2. **Refus** : *Formulaire inconnu* ; *Ce formulaire n'est pas généré par votre rôle* ; *Ce formulaire ne s'applique pas aux opérations de cette escale* (ni à sa nature de cargaison) ; refus du verrou du connaissement ; escale close ; accès sans droit d'agir sur les documents (1.5).

### Remplir un formulaire en ligne — `form_fill` (`/escales/<id>/formulaires/<code>/remplir/`, `fill.save`, `fill.submit`, `fill.discard`) — rôles du formulaire (1.8)

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `v_f-…` | libellé du champ | text (textarea pour un champ large) | non | 2 000 caractères au plus | la valeur du registre, sinon la dernière édition de la partie |
| `v_t-…` | colonne du tableau | text | non | cellule vide d'une ligne du registre, ou ligne vierge ; 2 000 caractères | — |
| `v_c-…` | point de contrôle — colonne | select | non | vide (☐), `YES` (✔), `NO` (✘), `NA` (n/a) | la réponse du registre (alors non modifiable) |
| `v_c-…` (remarque) | Remarques | text | non | 2 000 caractères | — |
| `as_role` | Agir en tant que | select | si plusieurs rôles du formulaire | un rôle du formulaire tenu par la personne | premier rôle tenu |
| `signature_image` | Signature manuscrite (facultative) | canvas → PNG en base64 | non | `data:image/png;base64,…`, 400 000 caractères au plus | — |
| `do` | *Enregistrer le brouillon* (`save`, aussi Entrée) / *Soumettre* (`submit`) / *Soumettre et signer* (`submit_sign`) / *Abandonner le brouillon* (`discard`) | submit | oui | — | `save` |

**Effets** : `save` met à jour le brouillon (`FormEntry` `DRAFT`, de l'organisation ou du lien d'accès), créé à la première saisie à partir de la dernière édition de la même partie ; `submit` dépose le formulaire rempli (`forms.issue` avec les valeurs et les signataires de `fill.signers_for`), passe l'entrée à `SUBMITTED` liée au document, journal `form.submitted` (plus `document.issued`), notification de signature aux rôles signataires ; `submit_sign` signe en plus (`document.signed`) ; `discard` passe l'entrée à `DISCARDED`. Un refus rend la page telle que saisie, avec le message. **Refus** : *Votre accès à cette escale est en lecture seule* ; *Ce formulaire n'est pas généré par votre rôle* (et 404 en lecture) ; *Une case du formulaire prend l'un des états proposés* ; *Rien à déposer : le formulaire est vide* ; *Votre rôle ne signe pas ce formulaire* ; *Ce brouillon appartient à une autre personne* ; *Cette saisie n'est plus un brouillon* ; *Image de signature invalide* ; signature sur une escale close. Les listes de contrôle navire/terre renvoient à leur page.

**Depuis la 1.10** (`fill.read_post`, `fill.add_places`, `fill.open_corrections`, `fill.restore_text`, `fill.keep_model`, `fill.start_from`, `views._record_from_form`) — les champs `v_…` prennent le type de leur emplacement, et la page poste de quoi ajouter, corriger, calculer :

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `v_f-…`, `v_t-…` de type date et heure | libellé du champ ou de la colonne | datetime-local | non | à l'heure du port ; se lit aussi `jj/mm/aaaa hh:mm` (et `… UTC`) ; sinon « une date et une heure sont attendues (jj/mm/aaaa hh:mm) » | la valeur du registre, à l'heure du port |
| … de type date / heure | idem | date / time | non | `aaaa-mm-jj` ou `jj/mm/aaaa` ; `hh:mm` | — |
| … de type nombre | idem | text (`inputmode="decimal"`) | non | virgule ou point, espaces admis ; sinon « un nombre est attendu » | — |
| … de type durée | idem | text (`h:mm`) | non | `1:30`, `1h30`, `90 min`, `1,5` ; sinon « une durée est attendue (h:mm) » | — |
| … liste fermée | idem | select | non | un des codes offerts ; sinon « choisissez l'une des valeurs proposées » | — |
| … liste ouverte | idem | text + datalist | non | libre, 2 000 caractères | — |
| `v_a-…` | cellule d'une ligne donnée, tableau ouvert aux corrections | selon la colonne | non | comme ci-dessus ; la même valeur que celle donnée n'est pas une correction et n'est pas gardée | la valeur donnée |
| `r_f-…` | — | hidden, un par rubrique que le registre remplit et que le rôle peut corriger | non | ce que le registre disait quand la page a été servie, tel que la rubrique le renvoie si on n'y touche pas : `v_f-…` égal à `r_f-…` (ou à la valeur du registre du moment) n'est pas une saisie — rien n'est gardé pour la rubrique, et une correction antérieure est retirée | la valeur du registre |
| `v_p-…` (deux par paragraphe) | *Français*, *English* | textarea | non | 2 000 caractères ; les deux vides retirent le paragraphe ; un texte égal à la rédaction standard (aux espaces près) n'est pas gardé | la rédaction standard |
| `v_c-…` de libellé (deux par contrôle ajouté) | contrôle ou essai ajouté — français, anglais | text | non | 500 caractères ; sans libellé, le contrôle n'est pas imprimé | — |
| `v_f-…` de rubrique (deux par rubrique ajoutée) | *Rubrique que vous ajoutez*, *Sa valeur* | text | non | 200 et 2 000 caractères | — |
| `n_rows_<section>`, `n_pars_…`, `n_items_…`, `n_fields_…` | — | hidden | non | nombre d'emplacements ajoutés affichés ; plafonné ; ne fait jamais baisser le compte gardé | — |
| `amend_<section>` | — | hidden | non | `1` quand le tableau est ouvert aux corrections | — |
| `model` | *Partir d'un modèle* | select | pour `model:use` | `standard`, `preset:<code>`, identifiant d'un modèle du port ou de l'organisation ; sinon « Modèle inconnu. » | `standard` |
| `model_name`, `model_usual` | *Nom du modèle*, *Notre modèle habituel* | text (80), checkbox | nom pour `model:keep` | « Donnez un nom au modèle. » ; « Rien à garder… » si la page ne porte que ce qui appartient à l'escale | le modèle dont part le brouillon |
| `reg_type`, `reg_at`, `reg_cause`, `reg_cause_reason`, `reg_related`, `reg_note` | un événement (jalon) | select, datetime-local, select, text, select, text | type | ceux de l'action `milestone` de l'escale | heure : maintenant |
| `reg_sheet`, `reg_at`, `reg_pressure_bar`, `reg_level_mm`, `reg_temperature_c`, `reg_hourly_m3`, `reg_cumulative_m3`, `reg_rate_m3h`, `reg_note` | un relevé de pompage | select, datetime-local, nombres, text | non | ceux de l'action `pumping` | heure : maintenant |
| `reg_measurement`, `reg_tank`, `reg_at`, `reg_level_mm`, `reg_temperature_c`, `reg_free_water_mm`, `reg_density`, `reg_tov_m3`, `reg_gov_m3`, `reg_vcf`, `reg_gsv_m3`, `reg_weight_mt`, `reg_note` | une citerne jaugée | select, text, datetime-local, nombres, text | jaugeage, citerne, un chiffre au moins | ceux de l'action `tank_reading` | — |
| `do` | voir le chapitre 8, § 8.7b | submit / envoi htmx | oui | `save`, `submit`, `submit_sign`, `discard`, `preview`, `calc`, `more:<quoi>:<section>`, `amend:<section>`, `amend_off:<section>`, `restore:<section>:<n>`, `model:use`, `model:keep`, `model:retire:<id>`, `reg:milestone`, `reg:pumping`, `reg:tank` | `save` |

**Effets (1.10)** : `calc` ne garde rien ; `more`, `amend`, `restore`, `preview`, `reg:` et `model:retire` gardent d'abord la saisie telle quelle (valeurs illisibles comprises) ; `save`, `submit` et `model:keep` refusent une valeur illisible. Refus propres à la 1.10 : « Le port ne permet pas à votre rôle d'ajouter cela au formulaire. », « … de corriger les valeurs du registre sur ce formulaire. », « … de garder des modèles de ce formulaire. », « Un modèle est gardé par une organisation : un accès par lien n'en a pas. », « Cette section ne peut pas en recevoir davantage : déposez le formulaire et poursuivez sur un second. », « Ce modèle n'est pas l'un de ceux de votre organisation. ». Le dépôt écrit au journal `form.submitted` avec le décompte de ce que l'émetteur a adapté ; garder un modèle écrit au journal d'accès `form.model_kept`.

**Signer un document** (`document_sign`, onglet Documents) gagne le champ `reservation` — *Signer sous réserve — votre réserve (facultative)*, textarea, 500 caractères, espaces resserrés — : avec une réserve, le message est « Document signé sous réserve : votre réserve est enregistrée avec votre signature. ».

### Assistant — actions `ai.*` — port dont `ai_assistance_enabled` est vrai ; jamais par un lien d'accès ; l'assistant propose, une personne valide

| Action | Adresse (POST) | Rôles | Entrées | Effets |
| --- | --- | --- | --- | --- |
| Lire avec l'assistant (`extract`) | `/escales/<id>/assistant/extraction/<doc>/` | selon le type lu : `Q88` AGE, NAV ; `CERTIFICATES` AGE, NAV, CAP, APO, ADM ; `BL` AGE, NAV, TER, INS | document `ISSUED` ou `SIGNED` lisible de la personne | `AssistantRun` (`EXTRACT`, journal d'accès `assistant` avec l'inventaire de ce qui a été transmis) et `ExtractionReview` `PROPOSED` ; rien n'est enregistré |
| Vérifier les valeurs lues (`extraction`) | `/escales/<id>/assistant/verification/<revue>/` | la personne autorisée à lire ce type | Q88 et BL : une ligne par champ — `keep` (case, clé) et `value_<clé>` (valeur corrigeable), avec la citation (`evidence`) et la valeur actuelle du navire ; certificats : `row` (index), `keep_<i>`, `name_<i>`, `number_<i>`, `expiry_<i>` (AAAA-MM-JJ) ; `decision=dismiss` écarte la proposition ; avertissement si le numéro OMI lu diffère de celui de l'escale | Q88 : fiche navire mise à jour sur les seuls champs applicables (pavillon, type, indicatif, MMSI, DWT, LOA, largeur, tirant d'eau, année, armateur, gestionnaire ; jamais le nom ni l'OMI), journal `vessel.updated` ; certificats et connaissement : journal `document.data_validated` sous le nom du validateur ; un connaissement validé préremplit la mesure `BL` (`mesures?prefill_bl=`) ; refus *Cette extraction a déjà été traitée*, *« … » n'est pas une valeur valide pour la fiche navire*, *Les dates d'expiration s'écrivent AAAA-MM-JJ*, *La quantité doit être un nombre*, escale close |
| Revue de l'escale (`review`) | `/escales/<id>/assistant/revue/` | AGE, CAP, APO, TER, INS | le registre tel que la personne le voit (`payloads.call_digest`) | constats affichés dans l'Aperçu (*question pour une personne*, références citées), complétés de constats déterministes ; rien n'est enregistré |
| Lever une alerte (`raise_alert`) | `/escales/<id>/assistant/revue/<run>/alerte/<i>/` | la personne qui a lancé la revue | index du constat | `Alert` sous son nom, journal `alert.raised` ; refus *Seule la personne qui a lancé la revue peut lever ses constats*, *Constat inconnu* |
| Résumer un échange (`summarize`) | `/escales/<id>/assistant/echange/<fil>/` | participants du fil | les messages du fil | résumé affiché avec la mention *résumé par l'assistant — à vérifier avec les messages* ; rien n'est enregistré |
| Rédiger les remarques (`remarks`) | `/escales/<id>/assistant/remarques/` | AGE | le registre de l'escale | brouillon des remarques prérempli dans le formulaire du rapport des faits, marqué `remarks_assisted` |
| Assistant du port (`port`) | `/assistant/` (GET : synthèse ; POST `question`) | DIR, CAP, APO | question de 600 caractères au plus sur les escales visibles | réponse citée par référence d'escale, jamais nominative ; refus *Écrivez la question*, *La question est trop longue (600 caractères au plus)* |

Règles communes : *L'assistance IA n'est pas activée pour ce port* et *L'assistant n'est pas disponible par un lien d'accès* ; l'assistant ne décide, ne corrige et ne signe jamais ; chaque exécution est journalisée (`AssistantRun` : fonctionnalité, modèle, inventaire des objets transmis, durée) ; les pièces N4 et les contenus invisibles de la personne ne sont jamais transmis ; une indisponibilité du service affiche *L'assistant n'a pas pu traiter cette demande* sans autre effet.

## 13.8 Sûreté N4 et administration du port

### Déposer une demande de sûreté — `secure_deposit` (`secure.deposit`) — AGE, NAV, SUR, CAP ; écriture seule (onglet Aperçu, escale non close)

| Champ | Libellé | Type | Obligatoire | Valeurs, validation | Défaut |
| --- | --- | --- | --- | --- | --- |
| `kind` | Nature / Kind | select | oui | `ARMED_GUARDS` gardes armés, `ESCORT` escorte navale, `SECURITY_PLAN` plan ou déclaration de sûreté, `INCIDENT` incident de sûreté, `OTHER` autre sujet de sûreté | `ARMED_GUARDS` |
| `guards` | Nombre de gardes / Number of guards | text `inputmode=numeric` | non | libre | — |
| `company` | Société / Company | text | non | libre | — |
| `embark` | Embarquement / Embarkation | datetime-local | non | heure du port | — |
| `disembark` | Débarquement / Disembarkation | datetime-local | non | heure du port | — |
| `escort` | Escorte (route, durée) / Escort | text | non | libre | — |
| `details` | Détails / Details | textarea | non | libre ; la demande doit avoir au moins un champ renseigné | — |

**Effets** : `SecureItem` dans la **base sûreté** (`SECURE_DATABASE_URL`), charge utile chiffrée avec `FLUXAA_N4_KEYS` (`secure.encrypt`), référence `N4-<PORT>-<année>-<nnnn>` affichée **une seule fois** comme reçu au déposant (*Conservez-le : cette demande n'apparaîtra nulle part ailleurs dans l'escale*), statut `SUBMITTED`, `due_at` = ETA − 24 h pour les gardes armés (A1.02), déposant (`submitted_role`, libellé, organisation), journal d'accès sûreté `CREATE`, courriel aux utilisateurs SUR du port (référence seule, jamais le contenu). Rien n'apparaît dans l'escale : aucune entrée de journal d'escale, aucune notification, aucune pièce dans l'onglet Documents, aucun export, aucun envoi à l'assistant. **Refus** : rôle non autorisé → *introuvable* ; *L'escale est close* ; *Nature de demande de sûreté inconnue* ; *La demande est vide*.

### Espace sûreté — `/surete/` (liste), `/surete/<référence>/` (dossier), `/surete/journal/` (journal d'accès), `/surete/piece/<id>/` (pièce) — SUR et CAP du port (`n4_role`), tout autre rôle voit *introuvable*

| Action | Formulaire (POST sur le dossier) | Qui | Entrées | Effets |
| --- | --- | --- | --- | --- |
| Lister, consulter | — | SUR, CAP | — | déchiffrement à l'affichage ; journal d'accès `LIST` (nombre de dossiers), `VIEW` (dossier) ; la liste montre référence, escale, nature, déposant, échéance, statut |
| Décider et fixer les modalités (`action=decide`) | `decision` select `APPROVED` / `APPROVED_COND` / `REFUSED` ; `modalities` textarea obligatoire (modalités ou motif) | SUR seulement ; **session forte** (second facteur récent, sinon renvoi vers `/compte/2fa/verifier/?next=`) ; dossier `SUBMITTED` ou `UNDER_REVIEW` | — | statut = décision, `SecureDecision` (décision, modalités, auteur, heure), journal d'accès `DECIDE` ; refus *Seule l'autorité de sûreté décide*, *Décision inconnue*, *Ce dossier n'attend pas de décision*, *Indiquez les modalités ou le motif* |
| Confirmer (`action=confirm`) | bouton `what` = `embarked` embarquement, `disembarked` débarquement, `anti_intrusion` mesures anti-intrusion (A1.03 / A1.04) | SUR | — | horodatage du champ correspondant, une seule fois ; le débarquement passe le dossier `EXECUTED` ; journal d'accès `CONFIRM` ; refus *Seule l'autorité de sûreté confirme*, *Confirmation inconnue*, *Déjà confirmé* |
| Joindre une pièce (`action=attach`) | `file` (fichier) | SUR, CAP | fichier ≤ 10 Mo | `SecureAttachment` chiffrée, journal d'accès `ATTACH` ; lecture d'une pièce journalisée `READ` ; refus *Fichier trop volumineux (10 Mo maximum dans l'espace sûreté)* |
| Journal d'accès | — | SUR, CAP | — | toutes les lectures et écritures de l'espace (qui, quand, quoi, adresse), chaîne vérifiable (`verify_chain`) |

Statuts d'un dossier : `SUBMITTED`, `UNDER_REVIEW`, `APPROVED`, `APPROVED_COND`, `REFUSED`, `EXECUTED`, `CLOSED`. Les champs `embarked_at`, `disembarked_at`, `anti_intrusion_confirmed_at` portent les confirmations. L'espace n'a ni recherche plein texte ni export : la confidentialité N4 prime sur la commodité (FLX-SPEC-002, EF-12).

### Administration du port — `/admin/` — administrateur du port (`is_port_admin`, limité à son port) ou superutilisateur

Les écrans de réglage n'ont pas de connexion propre : celle de la plateforme s'applique (limites d'essais, second facteur), puis l'administrateur revient à la page demandée. Toute modification d'un compte (rôles, activation, mot de passe, remise à zéro du second facteur) est inscrite au journal d'accès (`user.administered`, champs modifiés).

| Écran | Modèle | Champs (groupes) | Règles |
| --- | --- | --- | --- |
| Port | `Port` | identité : `code`, `name`, `country`, `timezone`, `default_language`, `is_active` · *Délais et seuils* : `countersign_delay_minutes`, `reminder_lead_hours`, `escalation_after_minutes`, `quantity_tolerance_pct`, `ais_divergence_minutes`, `digest_hour_local` · *Accès capitaine* : `master_link_grace_hours`, `master_link_max_days` · *Conservation et sûreté* : `retention_years`, `security_authority_email` · *Eaux du port — tableau AIS* : `map_lat_min` / `map_lat_max`, `map_lon_min` / `map_lon_max`, `map_image`, `ais_retention_days` · *Assistance IA (EF-17)* : `ai_assistance_enabled`, `ai_agreement_reference` | l'administrateur ne voit que son port ; sans cadre AIS le tableau est une liste |
| Organisations | `Organization` | `name`, `short_name`, `kind` (nature de partie, liste non exhaustive `PARTY_KINDS` + saisie libre), `allowed_roles`, `email`, `phone`, `is_active` | une organisation créée depuis une escale (*Inviter une partie*) apparaît ici (journal `organization.created`) |
| Utilisateurs | `User` | `email`, mot de passe, `full_name`, `organization`, `roles` (rôles que la personne peut exercer, dans ceux de son organisation), `language`, `phone` · *Administration* : `is_active`, `is_port_admin`, `is_integration`, `integration_scopes` · *Notifications et sécurité* : `notify_digest_only`, `mfa_enabled`, `last_login` (lecture) | décocher `mfa_enabled` efface l'enrôlement : la personne réenrôle une application à la prochaine connexion (téléphone perdu) ; un compte d'intégration reçoit un jeton API depuis son profil (journal `api_token.created`) |
| Postes | `Berth` | `code`, `name_fr`, `name_en`, `kind` (nature de zone), `max_loa_m`, `max_draft_m`, `has_vapour_recovery`, `is_active` | proposés à l'attribution de poste selon la nature de l'escale ou de l'étape |
| Gabarits | `CallTemplate`, `TemplateVersion`, `TemplateTask` | gabarit : `code`, `name_fr` / `name_en`, `kind`, `published`, `is_active` · version : `number`, `status` (`DRAFT` → `PUBLISHED`), `published_at`, `published_by`, `notes` · tâche (en ligne) : `number`, `order`, `section_fr` / `section_en`, `title_fr` / `title_en` ; *Qui et comment* : `role`, `nature` (C/F/S/D), `joint`, `co_roles` ; *Échéance (toujours relative)* : `anchor`, `offset_minutes`, `timing_fr` / `timing_en` ; *Criticité* : `criticality`, `confidentiality`, `hold_basis`, `not_applicable_allowed` ; *Accomplie par* : `request_type_code` / `request_side`, `milestone_codes`, `document_type_code`, `auto_event`, `continuous`, `per_vessel`, `berth_kinds` | les tâches ne se modifient que sur une version `DRAFT` ; la publication fige la version ; une escale garde les versions de ses tâches |
| Points d'arrêt | `HoldPoint`, `HoldPointRequirement` | `transition` (`GREEN_LIGHT`, `BERTH_ASSIGN`, `CLOSE`…), `description_fr` / `description_en`, exigences (`template_code`, `task_number`) | le verrou `BL_ISSUE` n'est pas configurable |
| Types de jalons | `MilestoneType` | `number`, `code`, `label_fr` / `label_en`, `emitter_role`, `hold_point`, `is_active` | les codes système utilisés par les règles ne se renomment pas |
| Types de demande | `RequestType` | `code`, libellés, `requester_roles`, `decider_roles`, `executor_role`, `confidentiality`, `form_schema`, `validity_hours`, `assigns_berth`, `approval_status`, `approval_milestone`, `refusal_status`, `decision_completes`, `execution_completes`, `is_active` | chaque type décidé a son acte `AUTH_<TYPE>` |
| Types de document | `DocumentType` | `code`, libellés, `issuer_roles`, `default_confidentiality`, `signer_roles`, `audience_roles`, `retention_years`, `is_active` ; `generated` et `is_bill_of_lading` en lecture seule | le verrou du connaissement ne se désactive pas |
| Causes d'interruption | `InterruptionCause` | `code`, libellés, `attributable_to` (`SHIP`, `SHORE`, `THIRD`, `WEATHER`), `requires_reason`, `order`, `is_active` | imputation du time sheet |
| Parties par défaut | `PortDefaultParty` | `organization`, `role` | invitées d'office à chaque escale (capitainerie, autorité portuaire, sûreté, administrations, services) |
| Navires | `Vessel` | `name`, `imo`, `flag`, `vessel_type`, `dwt`, dimensions, armateur, gestionnaire | créés aussi à l'annonce d'une escale |
| Abonnements webhook | `WebhookSubscription` | `name`, `url`, `actions` (vide = toutes les actions N1), `is_active`, `secret` (lecture) | publication signée des événements du journal (API) |

Les catalogues livrés pour chaque port (gabarits M0–M9, MA2 et MA3 — le module A1 de sûreté vit dans l'espace sûreté, jalons, demandes, documents, causes, points d'arrêt, parties) sont dans l'onglet *Catalogues* ; la commande `bootstrap_ports` les installe et `load_demo` charge le jeu de démonstration.

## 13.9 Fiche navire, tirants d'eau, sûreté de l'escale et sécurité du port (1.7)

Les dates et heures de ces formulaires suivent la règle de leur écran : la déclaration de sûreté et le niveau de sûreté sont saisis à l'heure du port (`parse_local`) ; depuis la 1.9 les incidents et les activités le sont aussi, comme le disent leurs libellés (*Survenu le (heure du port)*, *Début (heure du port)*, *Tenue le (heure du port)*) — jusqu'à la 1.8 ces heures étaient lues en UTC alors que les pages les affichaient à l'heure du port, sans effet à Freetown et à Lomé (UTC), fausses ailleurs.

### Fiche navire — `/navires/<id>/` (`vessels.update`) — CAP, APO ; l'agence pour les navires de ses escales (ou un navire qu'elle a annoncé et qui n'a pas encore d'escale)

| Champ | Type | Validation |
| --- | --- | --- |
| `flag`, `vessel_type`, `call_sign`, `mmsi`, `class_society`, `pi_club`, `owner_name`, `manager_name`, `company_imo`, `cso_name`, `cso_phone`, `issc_issuer` | text | 160 caractères |
| `built_year`, `gt`, `nt`, `dwt`, `displacement_t`, `light_displacement_t` | entier | positif ; année de 1900 à l'année + 3 |
| `loa_m`, `lbp_m`, `beam_m`, `depth_m`, `draft_m`, `tpc`, `manifold_height_m`, `air_draft_m`, `crane_swl_t` | décimal (point ou virgule) | positif |
| `issc_valid_until` | date | AAAA-MM-JJ |

Un champ vidé exprès efface la valeur ; un champ absent n'est pas touché. **Refus** : bau ≥ LHT ; longueur entre perpendiculaires > LHT ; jauge nette > jauge brute ; déplacement lège ≥ déplacement ; tirant d'eau d'été ≥ creux ; année invraisemblable. **Remarques** (enregistré, à confirmer) : déplacement − lège ≠ port en lourd (écart > 10 % ou 500 t) ; rapport LHT / bau hors de 3 à 9,5 ; tirant d'eau d'été > LHT / 6 ; TPC supérieur au rectangle LHT × bau. Journal `vessel.updated` avec les champs changés. Les mêmes champs, préfixés, figurent à l'annonce d'un navire nouveau.

### Déclarer un tirant d'eau — `draught_declare` (`draughts.declare`) — AGE, NAV (déclaré), SVC (pilote), CAP (pilote, mesuré), APO et TER (mesuré), INS (expertise) ; onglet Aperçu

| Champ | Type | Obligatoire | Valeurs |
| --- | --- | --- | --- |
| `condition` | select | oui | `ARRIVAL`, `OPERATION`, `DEPARTURE` |
| `fwd`, `aft` | décimal (m) | oui | — |
| `mid` | décimal (m) | non | moyenne des moyennes avec le milieu |
| `displacement` | entier (t) | non | — |
| `density` | décimal | non | densité de l'eau, 0,990 à 1,060 t/m³ (1,025 eau de mer, 1,000 eau douce) |
| `source` | select | non | une source permise au rôle (défaut : la première) |
| `note` | text | non | 300 caractères |

**Effets** : une ligne `CallDraught` en ajout seul (la dernière de chaque phase fait foi), journal `draught.stated` ; un dépassement de limite (poste, pied de pilote) avertit la capitainerie et l'agence. **Refus** : rôle ou source non permis ; avant ou arrière manquant ; nombre illisible ; escale close.

### Déclaration de sûreté — `/escales/<id>/surete/` (côté navire : AGE, NAV) et `/surete/<référence>/` (côté installation : SUR, CAP)

Côté navire, `action` = `open` (demander), `amend` (modifier, `reference`), `sign` (signer pour le navire, `reference`, `signatory`). Champs (`dos_…`) : `interface` (`SHIP_FACILITY` / `SHIP_SHIP`), `ship_name`, `imo`, `flag`, `facility` ou `other_ship_name`, `other_ship_imo`, `other_ship_signatory`, `place`, `activities` (cases, liste du Code), `activity_note`, `reasons` (cases, A/5.2 et B/5.2–5.3), `reason_note`, `ship_level` et `facility_level` (1 à 3), `valid_from`, `valid_until`, `continuous`, `measure_<tâche>` pour chacune des onze tâches de l'appendice 1 (`FACILITY`, `SHIP`, `BOTH`), les contacts (`pfso_name`, `pfso_phone`, `facility_contact`, `master_name`, `sso_name`, `sso_phone`, `cso_name`, `cso_phone`, `company`), `annex`. Préremplis de l'escale et de la fiche navire (activités selon les opérations : M1 et M2 cargaison liquide, M3 cargaison liquide et navire à navire, M4 soutage, M6 déchets, M7 réparations, M8 personnes et provisions, M9 accostage à couple, vrac et marchandises diverses, conteneurs et rouliers). Côté installation, `action` = `dos_ack`, `dos_amend`, `dos_sign` (second facteur), `dos_refuse` (`reason`), `dos_close`, `attach` (`file`). **Refus** : navire et installation (ou autre navire) non nommés ; aucune activité ; aucun motif ; niveau hors de 1 à 3 ; fin avant le début ; pour signer : une tâche de sûreté sans réponse, les agents qui signent non nommés ou sans téléphone ni canal radio ; déclaration continue à deux niveaux différents ; durée d'une déclaration continue au-delà du plafond du port. **Remarques** : niveaux différents, niveau de l'installation différent de celui du port. Toute modification après signature rend les deux signatures caduques. Rien de la déclaration n'apparaît dans le registre opérationnel.

### Niveau de sûreté du port — `/surete/niveau/` (`security_level.set_level`) — SUR, CAP, APO ; second facteur

| Champ | Type | Obligatoire | Valeurs |
| --- | --- | --- | --- |
| `level` | select | oui | 1, 2, 3 |
| `reason` | text | oui | 400 caractères |
| `until` | datetime-local (heure du port) | non | dans le futur |

**Effets** : `SecurityLevelChange` (ajout seul) avec l'ancien et le nouveau niveau, le motif, l'auteur et la fin prévue ; niveau du port changé ; journal `security.level_changed` lisible de tous ; chaque escale en cours en est avertie en temps réel. La fin prévue est affichée ; une fois passée, le niveau reste en vigueur et ceux qui le fixent sont rappelés une fois (étape `security_level` du planificateur) — la plateforme ne baisse jamais le niveau d'elle-même. **Refus** : rôle ; second facteur ; niveau hors de 1 à 3 ; motif vide ; fin passée ; date illisible. API : `POST /api/v1/security-level/` (`level`, `reason`, `valid_until` ISO 8601, en-tête `X-MFA-Code`).

### Déclarer un incident — `/securite/incidents/nouveau/?category=<code>` (`incidents.report`) — toute personne d'un compte du port

| Champ | Type | Obligatoire | Valeurs |
| --- | --- | --- | --- |
| `category` | caché (choisie sur la page précédente) | oui | une des 30 catégories |
| `severity` | select | oui | `NEAR_MISS`, `MARINE_INCIDENT`, `LESS_SERIOUS`, `SERIOUS`, `VERY_SERIOUS` |
| `occurred_at` | datetime-local (heure du port) | oui | pas dans le futur (5 min de tolérance) |
| `title` | text | oui | 4 à 200 caractères |
| `description` | textarea | oui | — |
| `call` | select | non | une escale visible de la personne |
| `vessel_label`, `location` | text | non | 160 / 200 caractères |
| `f_<rubrique>` | selon la rubrique | non | texte, nombre, entier, date-heure, oui/non, liste ou cases ; une valeur hors liste ou un nombre invalide est refusé |

**Effets** : catégorie d'exploitation → `Incident` `INC-<port>-<année>-<n>`, historique en ajout seul, journal `incident.reported` (CAP, APO, DIR), avis en temps réel à la capitainerie, l'autorité portuaire et la direction (*URGENT* si grave), et à l'agence et au terminal de l'escale ; catégorie de sûreté → dépôt chiffré dans l'espace sûreté, sans aucune trace dans le registre, la personne reçoit le numéro du dépôt. **Refus** : catégorie ou gravité absente ; titre trop court ; récit vide ; date future ; escale inconnue ou invisible ; dépôt par un lien d'accès.

### Conduire un incident — `/securite/incidents/<id>/`, champ `do`

| `do` | Qui | Champs | Effet |
| --- | --- | --- | --- |
| `ack` | CAP, APO, DIR | — | pris en charge ; le déclarant est averti |
| `investigate` | idem | — | enquête |
| `complement` | l'organisation déclarante ou CAP, APO, DIR | `text`, `f_<rubrique>` | ligne d'historique avec les rubriques changées ; la capitainerie est avertie |
| `note` | CAP, APO, DIR | `text` | note interne |
| `reclassify` | idem | `severity`, `reason` | gravité changée, motif tracé |
| `share` | idem | `organization` | l'organisation lit et complète ; ses membres sont avertis |
| `action` | idem | `description`, `owner_org` ou `owner_label`, `due_date`, `kind` | action de suivi ; l'incident passe en *actions* ; le responsable est averti |
| `action_done` / `action_cancel` | le responsable / CAP, APO, DIR | `action`, `note` (obligatoire pour faire) | action close |
| `close` | CAP, APO, DIR | `root_cause` (obligatoire si grave), `lessons` (obligatoire) | clos ; refusé tant qu'une action est ouverte |
| `debrief` / `crisis` | organisateurs du type | — | retour d'expérience préparé (jour ouvré, 9 h) ou cellule de crise convoquée dans 30 minutes, rattachés à l'incident |

### Activités — `/securite/activites/nouvelle/` et `/securite/activites/<id>/`

Planifier (`activities.schedule`, rôles organisateurs du type, CAP, APO, DIR) : `type`, `title` (défaut : nom du type), `starts_at` (heure du port, pas plus d'une heure dans le passé), `ends_at` (défaut : durée du type), `location`, `call`, `objectives`, `scenario` (lu des seuls organisateur, SUR, CAP, APO pour un type confidentiel), `invited` (défaut : organisations des rôles invités du type) ; `do=programme` + `year` ébauche le programme de l'année (CAP, APO, DIR). Sur la fiche, `do` : `update` (mêmes champs, `agenda_title` / `agenda_notes`), `convene` (au moins un invité, début futur), `postpone` (`new_start`, `reason`), `cancel` (`reason`), `held` (`held_at`, présence `att_<organisation>`, `others` une personne par ligne, ordre du jour, `minutes`, notes `ev_<critère>` de 0 à 3, `summary` ; au moins un présent), `close` (compte rendu obligatoire ; évaluation obligatoire pour un exercice), `action`, `action_done`, `action_cancel`. Fréquences (`/securite/activites/types/`, CAP, APO, DIR) : `type`, `interval_days` et `max_gap_days` (1 à 3 650, vide = sans cycle), `is_active`.

### Recherche et filtres des listes (GET)

Incidents : `q`, `category`, `severity`, `status` (`open`, `CLOSED`), `date_from`, `date_to` (AAAA-MM-JJ), `late=1`. Activités : `q`, `type`, `status`, `family`, `date_from`, `date_to`, `show` (`planned`, `past`, `all`). Actions : `status`, `q`, `owner`, `origin` (`incident`, `activity`), `overdue=1`. Une valeur inconnue est ignorée.


## 13.10 Formulaires de la version 1.9

Chaque page de la 1.9 poste vers elle-même avec un champ caché `do` (ou `action` pour les rapports) qui nomme l'acte ; un refus est affiché en bandeau et rien n'est écrit. Les heures se tapent à l'heure du port (`datetime-local`), les nombres dans la forme de la langue (`1 250,50` ou `1,250.50`), une date impossible est refusée avec un message. Après l'écriture : bandeau *Enregistré.* et retour à la page.

### Rapport — `GET` et `POST /rapports/<slug>/` (`reporting.views.report`)

| Champ | Type | Valeurs, validation |
| --- | --- | --- |
| `from`, `to` | date | période ; défaut : les 30 derniers jours ; trois ans au plus ; une fin future ou une valeur illisible reviennent au défaut |
| `day` | date | jour des *Mouvements du jour* ; défaut : aujourd'hui (heure du port) |
| `call` | text | référence de l'escale (ou son identifiant) du *Dossier d'escale* |
| `berth`, `terminal`, `agency` | select | un poste, un terminal, une agence du port ; une valeur d'un autre port est ignorée |
| `cargo` | select | nature de cargaison (`CargoKind`) |
| `format` | lien | `pdf` ou `xlsx` : le fichier au lieu de la page |
| `action` (POST) | bouton | `archive` (conserver) ; `subscribe` avec `frequency` (`DAILY`, `WEEKLY`, `MONTHLY`) et `hour` (0 à 23, heure du port) ; `unsubscribe` ; `comment` (commentaire de l'assistant) |

**Rapports conservés** — `GET /rapports/conserves/` : `report` (code), `q` (référence, titre, sélection, auteur) ; `GET /rapports/conserves/<référence>/?format=pdf|xlsx`.

### Compte d'escale — `POST /escales/<pk>/compte/` (`finance.views.account`)

| `do` | Qui | Champs | Refus |
| --- | --- | --- | --- |
| `open` | l'agent principal | `currency` (défaut : devise du barème du port) | *Le compte de cette escale est déjà ouvert* |
| `add` | l'agent principal | `section` (une section du barème), `label`, `estimated`, `final`, `supplier`, `invoice_number`, `invoice_date`, `note`, `voucher` (fichier) | *Nommez la ligne du compte* ; *Choisissez la rubrique de la ligne* ; *Le prévisionnel est envoyé : une nouvelle ligne ne porte qu'un montant définitif* ; *Donnez un montant à la ligne, ou joignez sa pièce justificative* ; montant illisible ou négatif ; fichier vide ou trop gros |
| `line` | l'agent principal | `line` et les mêmes champs | *Cette ligne a été retirée* ; *Le prévisionnel est envoyé au mandant : il n'est plus modifié. Saisissez le montant définitif* |
| `withdraw` | l'agent principal | `line` | *Une ligne du prévisionnel envoyé reste au compte : donnez-lui un montant définitif de 0 et dites pourquoi dans sa note* |
| `read` | l'agent principal, assistant activé | `line` (qui porte une pièce) | assistant indisponible |
| `send_estimate` | l'agent principal | `advance` (provision demandée) | *Le prévisionnel est déjà envoyé* ; *Le prévisionnel n'a encore aucune ligne* ; *Aucun armateur ou affréteur n'est partie à cette escale : ajoutez d'abord le mandant aux parties* |
| `advance` | l'agent principal | `amount`, `received_on` | *Le compte est approuvé : il n'est plus modifié* |
| `send_final` | l'agent principal | — | *Le compte définitif est déjà envoyé* ; *Ces lignes n'ont pas encore de montant définitif (0 si rien n'a été dépensé) : …* |
| `approve` | le mandant | — | *Aucun compte définitif n'attend votre réponse* |
| `query` | le mandant | `text` | *Dites ce que vous contestez : la ligne, le montant, la pièce manquante* |

Tout autre lecteur reçoit 404. `GET ?paper=pda|fda` : le papier du prévisionnel ou du définitif (`&format=pdf|xlsx`) ; `GET …/compte/piece/<line_id>/` : la pièce (`?inline=1` pour un type affichable).

### Staries — `POST /escales/<pk>/staries/` (`finance.views.laytime_view`)

| Champ | Type | Valeurs, validation | Défaut |
| --- | --- | --- | --- |
| `allowed_hours` | nombre | staries allouées en heures ; sinon `quantity` et `rate_per_day` (allouées = quantité ÷ cadence × 24) | — |
| `notice_hours` | nombre | délai de préavis après la NOR | 6 |
| `start_rule` | select | `NOR_NOTICE`, `ALL_FAST`, `START` | `NOR_NOTICE` |
| `after_hours` | nombre | temps compté après la fin du transfert | 0 |
| `demurrage_per_day`, `despatch_per_day`, `currency` | nombre, nombre, texte (3 lettres) | taux journaliers et devise | devise USD |
| `count_SHIP`, `count_SHORE`, `count_WEATHER`, `count_THIRD`, `count_` | cases (avec le champ caché `counts`) | un arrêt imputé à ce côté compte-t-il dans les staries ? | navire : non ; terre, météo, tiers, non précisé : oui |
| `do` | bouton | `compute` (défaut), `save` avec `name` (garder le scénario), `forget` avec `scenario`, `clauses` avec `clauses` (texte lu par l'assistant), `propose` | — |

**Refus** : *Indiquez les staries allouées, en heures — ou la quantité et la cadence par jour dont elles se calculent* ; *Le registre n'a pas encore d'heure à partir de laquelle les staries peuvent courir (NOR, amarrage ou début du transfert)* ; chiffre illisible ou négatif ; *Nommez le scénario pour le conserver* ; `propose` : *Un décompte se propose une fois le transfert terminé*, *Personne ne tient le rôle « … » sur cette escale*, escale clôturée. `GET ?scenario=<id>` reprend un scénario ; `?paper=1` rend le décompte imprimable.

### Plan des postes — `POST /port/planification/` (`planning.views.plan`) — CAP, APO

| `do` | Champs | Refus |
| --- | --- | --- |
| `close` | `berth`, `starts_at`, `ends_at`, `kind` (`MAINTENANCE`, `WORKS`, `DREDGING`, `WEATHER`, `OTHER`), `reason` (3 caractères au moins) | *Choisissez le poste* ; *L'indisponibilité se termine après son début* ; *Dites pourquoi le poste est indisponible* |
| `reopen` | `closure`, `reason` | — |

`GET` : `day` (premier jour affiché), `days` (`3`, `7` ou `14`).

### Planification d'une escale — `POST /escales/<pk>/planification/` (`planning.views.call_action`)

| `do` | Qui | Champs | Refus |
| --- | --- | --- | --- |
| `rta` | CAP | `rta`, `reason` (3 caractères au moins) | *Le navire est arrivé* ; *L'heure d'arrivée demandée est dans le futur* ; *Dites pourquoi cette heure est demandée* |
| `rta_ack` | l'agent principal, le capitaine | `request` | *Cette demande a été remplacée* |
| `rta_cancel` | CAP | `request` | — |
| `anchor` | CAP | `latitude`, `longitude` (degrés décimaux), `radius_m` (50 à 5 000, défaut 300), `berth` (zone de mouillage, facultatif) | coordonnée illisible ou hors limites ; *Rayon : entre 50 et 5 000 mètres* ; escale clôturée |
| `anchor_release` | CAP | `position` | — |
| `emergency` | CAP, second facteur | `kind` (`BERTHING`, `SHIFTING`, `UNBERTHING`), `reason` (10 caractères au moins), `place_from` (défaut : le poste tenu), `place_to`, `ordered_at` (vide : maintenant) | *Un mouvement d'urgence est ordonné par la capitainerie* ; *Un mouvement d'urgence s'ordonne pour une escale en cours* ; *En urgence, un navire est accosté, déhalé ou appareillé de son poste. Un départ du port garde son autorisation de sortie* ; *Dites ce qui rend le mouvement urgent* ; ordre futur ; ordre de plus d'un jour ; *Un ordre d'urgence est déjà en vigueur pour cette escale* |
| `emergency_regularise` | CAP, APO | `movement`, `account` (30 caractères au moins) | *Ce mouvement d'urgence est déjà régularisé* ; *Rédigez le compte rendu : ce qui s'est passé, ce qui a été fait, comment cela s'est terminé* |

### Mouvements — `POST /port/mouvements/?day=` (`planning.views.movements`) — SVC, CAP, APO

| `do` | Champs | Refus |
| --- | --- | --- |
| `plan` | `call` (référence), `kind` (`ARRIVAL`, `BERTHING`, `SHIFTING`, `UNBERTHING`, `DEPARTURE`), `planned_at`, `place_from`, `place_to`, `note` | *Référence d'escale inconnue* ; *Choisissez une escale en cours ou attendue* ; *Indiquez l'heure du mouvement* |
| `propose` | — | — (crée les mouvements que les heures estimées du jour impliquent et qui n'existent pas) |
| `assign`, `confirm` | `movement`, `planned_at`, `resources` (plusieurs), `note` | *Ce mouvement est terminé* ; les conflits de moyens sont des avertissements, pas des refus |
| `done`, `cancel` | `movement`, `reason` (annulation : 3 caractères au moins) | *Dites pourquoi le mouvement est annulé* |
| `resource` | `resource` (modification), `kind` (`PILOT`, `TUG`, `MOORING`, `LAUNCH`), `name`, `detail`, `is_active`, `unavailable_from`, `unavailable_until`, `unavailable_reason` | nom manquant |

### Main courante — `POST /port/main-courante/` (`planning.views.watch`) — CAP, APO

`category` (`EVENT`, `INSTRUCTION`, `INFO`, `HANDOVER` ; une valeur inconnue devient `EVENT`), `text` (3 caractères au moins : *Rédigez la mention*), `call` (référence, facultative : *Référence d'escale inconnue*). `GET` : `q`, `category`, `date_from`, `date_to`.

### Météo — `POST /port/meteo/` (`planning.views.weather`) — CAP, APO, TER, SVC

| Champ | Type | Validation |
| --- | --- | --- |
| `berth` | select | un poste, ou vide : relevé du port, qui vaut pour chaque poste sans relevé propre plus récent |
| `observed_at` | datetime-local | vide : maintenant |
| `wind_kn`, `gust_kn` | nombre | 0 à 200, 0 à 250 nœuds |
| `wind_dir_deg` | nombre | 0 à 360 |
| `swell_m`, `current_kn`, `visibility_nm` | nombre | 0 à 30 m, 0 à 20 nœuds, 0 à 50 NM |
| `note` | text | 200 caractères |

**Refus** : *Donnez au moins un relevé : vent, rafales, houle, courant ou visibilité* ; valeur illisible ou hors limites ; *Un relevé est saisi par la capitainerie, un terminal ou les services nautiques*.

### Certificat d'un navire — `POST /navires/<pk>/certificats/` (`compliance.views.certificate`) — AGE, CAP, APO

`kind` (une des vingt natures, chapitre 4 § 4.11.3), `name` (obligatoire pour `OTHER`), `number`, `issued_by`, `issued_on`, `expires_on` ; `do=supersede` avec `certificate` retire un certificat du registre courant (il est gardé, marqué remplacé). **Refus** : *Choisissez le certificat* ; *Nommez le certificat* ; *Un certificat expire après sa délivrance*.

### Listes de contrôle — `POST /conformite/listes/` et `/conformite/listes/<pk>/` (`compliance.views.lists`, `list_detail`)

| Acte | Qui | Champs | Refus |
| --- | --- | --- | --- |
| créer une liste | CAP, APO, SUR ; TER avec `own=1` | `name` (3 caractères au moins, unique dans le port), `kind` (`SANCTIONS`, `EXCLUSION` ; une liste de terminal : `EXCLUSION` seulement), `source` | *Nommez la liste* ; *Choisissez la nature de la liste* ; *Une liste porte déjà ce nom* |
| `do=add` | qui tient la liste | `imo` (7 chiffres), `vessel_name`, `company`, `reason`, `reference`, `listed_on` | *Indiquez le numéro OMI, le nom du navire ou la société — ou l'inscription figure déjà sur la liste* |
| `do=import` | qui tient la liste | `lines` : une inscription par ligne, `OMI ; navire ; société ; motif ; référence ; date`, séparées par des points-virgules, des virgules ou des tabulations, avec ou sans ligne d'en-tête ; 5 000 lignes au plus | *Collez les lignes de la liste* |
| `do=delist` | qui tient la liste | `entry` | — |
| `do=active` | qui tient la liste | `is_active` (`1` / `0`) | *Cette liste est tenue par son propriétaire* |

Chaque ajout relance le contrôle des escales en cours. `GET` d'une liste : `q`, `state` (`listed`, `delisted`, `all`).

### Conformité d'une escale — `POST /escales/<pk>/conformite/` (`compliance.views.call_action`)

| `do` | Qui | Champs | Refus |
| --- | --- | --- | --- |
| `screen` | CAP, APO, SUR, l'agent principal | — | *Le port ne tient encore aucune liste de contrôle* (information) |
| `review` | CAP, APO, SUR | `screening`, `outcome` (`CLEARED`, `CONFIRMED`), `note` (5 caractères au moins) | *Ce contrôle n'a rien trouvé* ; *Dites ce que vous concluez* ; *Dites sur quoi vous concluez : le numéro vérifié, le document vu* |
| `inspect` | CAP, APO, ADM, SUR ; TER pour sa propre inspection de sécurité | `kind`, `authority` (2 caractères au moins), `inspector`, `outcome` (`PENDING`, `CLEAR`, `DEFICIENCY`, `DETENTION`), `deficiencies` (entier), `findings`, `actions` | *L'escale est clôturée* ; *Nommez l'autorité ou l'organisme qui a inspecté* ; *Un terminal n'enregistre que sa propre inspection de sécurité* ; *Une retenue est ordonnée par une autorité du port* ; *Une retenue énonce ses motifs* |
| `lift` | CAP, APO, ADM, SUR | `inspection`, `note` (5 caractères au moins) | *Aucune retenue n'est en vigueur sur cette inspection* ; *Dites sur quoi la retenue est levée* |

### Contrôles du terminal — `POST /terminal/controles/` (`terminal.views.checks`) — TER

`text_fr`, `text_en` (l'un des deux au moins), `side` (`SHIP`, `SHORE`, `BOTH`), `is_value` (`1` : valeur à saisir), `repetitive` (`1` : répété pendant le transfert), `check` (modification), `is_active`. **Refus** : *Rédigez le contrôle, en français ou en anglais* ; *Dites qui répond au contrôle* ; *Une valeur saisie est convenue une fois, avant le transfert : un contrôle répété pendant le transfert se répond par oui ou par non. Gardez l'une des deux cases.*

### Parcelles — `POST /escales/<pk>/parcelles/` (`terminal.views.parcels`) — l'agent principal, le terminal de l'escale

`product` (obligatoire), `quantity`, `unit` (une unité de quantité du registre), `shipper`, `consignee`, `bl_number`, `bl_quantity`, `outturn_quantity`, `stowage`, `note`, `parcel` (modification) ; `do=withdraw` avec `parcel`. **Refus** : *Nommez le produit de la parcelle* ; *Unité inconnue* ; quantité illisible ou négative ; *Cette parcelle a été retirée* ; escale clôturée.

### Filtres (GET)

Les paramètres des barres de filtres sont au chapitre 8, § 8.11 *Filtres ajoutés aux écrans existants* ; un paramètre inconnu ou une valeur hors liste sont ignorés, jamais refusés.

