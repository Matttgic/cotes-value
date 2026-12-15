# Notifications — Cotes Value

> Les notifications du navigateur ne sont plus proposées. Utilisez le bloc Pushover dans l’onglet Notifications. Les instructions Chrome ci-dessous sont conservées comme référence historique.

Dans Chrome sur Android, ouvrir l'onglet **Notifications**, cocher les stratégies,
puis **Activer les notifications** et accepter la permission Chrome. Le bouton
**Envoyer un test** vérifie la réception sur cet appareil. Aucune installation
d'application n'est nécessaire. Les choix sont propres à chaque appareil.

Depuis le 06/12/2026 (retrait du laboratoire), seules les **bases des alertes** se cochent : « Base · paris uniques »
(`base_uniques`, une mise par cote française) et une base par référence (`base_pinnacle`, `base_polymarket`…),
`cotes/notifications.py` (`BASES`, `selections_bases`). Chaque case affiche ses paris réglés, sa réussite et son ROI
depuis le 14/10, à 10 € par pari, calculés dans le navigateur (`web/suivi.js`, `bilansBases`). Le service Supabase
accepte toute clé de stratégie bien formée : il n'a pas besoin d'être redéployé.

Les nouvelles sélections sont transmises à la fin des scans (environ cinq
minutes, parfois davantage si GitHub ou les API retardent un cycle). Une cote
peut bouger entre sa détection et l'ouverture du bookmaker. Cette fonctionnalité
ne promet pas de réserver un prix et ne place aucun pari.

## Sélection et dédoublonnage

- Le flux utilise les sélections officielles, avec leurs plafonds, dates de
  lancement et dédoublonnages. Il ne réapplique pas seulement des seuils d'edge.
- Même bookmaker, match, marché, période, ligne, issue, joueur et prix que la
  cote encore proposée au dernier passage. Témoins et offres suspectes exclus.
- Un identifiant stable regroupe les références et votes : une seule alerte par
  appareil et par sélection au même prix, même si plusieurs stratégies votent.
- Les dates sont conservées par stratégie. Ajouter une stratégie ne transforme
  pas les prises anciennes des autres stratégies en nouvelles alertes.
- Seules les prises après activation ou changement des préférences sont
  recevables. Pas de rattrapage historique à l'inscription.
- Prise datant de moins de 15 minutes, coup d'envoi à plus d'une minute,
  relevé transmis depuis moins de dix minutes. Pour un match à moins de 6 h : prix français de 5 minutes au plus (Winamax,
  OlyBet, NetBet) ou 10 minutes (PMU, Unibet, Betclic, dont les marchés secondaires sont relus en rotation). Expiration du push après cinq
  minutes au maximum ; une notification reçue trop tard n'est pas affichée.

## Architecture

`cotes/notifications.py` produit `site/notifications.json` à partir des mêmes
prises que les badges du site. `scripts/envoyer_notifications.py` transmet ce
flux après sauvegarde des données, avant la publication Pages, pour éviter
de retarder les alertes avec le déploiement du HTML. Une panne de notification
ne bloque pas le scanner ; l'étape GitHub Actions indique l'erreur.

Le service `cv-notifications` est isolé dans le projet Supabase déjà actif
`EdgeScope` (`tapotyftgyacbnjmeovn`). Il ne modifie pas les tables ou fonctions
de cette application. Les trois nouvelles tables `cv_push_*` sont fermées aux
rôles publics : RLS activée, aucun droit `anon`/`authenticated`. Le schéma est
reproduit dans `notifications-schema.sql` ; migration appliquée via Supabase.

La clé VAPID privée est générée côté serveur et conservée dans `cv_push_config`.
La page ne reçoit que la clé publique. La configuration vérifie la création
d'une requête chiffrée sans l'envoyer. Les dépendances directes de l'expéditeur
sont fixées à `web-push@3.6.7` et `jose@6.1.0`.

Chaque appareil possède un UUID et un secret aléatoire de 256 bits, stockés
localement. Le serveur ne conserve que l'empreinte de ce secret. Lecture des
préférences, test et désactivation exigent cette preuve. L'inscription valide
l'abonnement navigateur, impose une origine CORS exacte et limite le service
à 20 appareils. Seuls les endpoints HTTPS des fournisseurs de push autorisés
sont acceptés, sans redirections. Aucun abonnement n'est publié dans GitHub.

L'envoi de nouvelles alertes exige un jeton OIDC GitHub signé : issuer,
audience, dépôt immuable `1404917041`, nom, branche et chemin du workflow de
collecte sont contrôlés. Aucun secret d'envoi n'est à copier dans GitHub.
`verify_jwt=false` à la passerelle Supabase est nécessaire pour cette identité
externe ; l'authentification est assurée dans la fonction.

Les livraisons utilisent une réservation atomique en base, jusqu'à trois essais
espacés d'au moins deux minutes. Le service worker dédoublonne aussi dans
IndexedDB. Les abonnements expirés (HTTP 404/410) sont retirés, les appareils
non actualisés depuis 90 jours supprimés, les livraisons nettoyées après huit
jours. **Désactiver** supprime l'abonnement ; si le serveur est momentanément
injoignable, le navigateur se désabonne tout de même.

`sw.js` n'intercepte aucune requête et ne met pas le HTML en cache. Le clic sur
une notification ouvre **À jouer**. Les versions du site antérieures au
déploiement doivent être rechargées une fois pour afficher le nouvel onglet.

## Validation et limites

Tests Python du flux, de l'identité GitHub et des prix ; tests Node des
préférences, de la fraîcheur, du refus des envois non autorisés, des endpoints,
des doublons et du service worker. Inscription/préférences/désactivation et
réservation atomique vérifiées sur le service déployé avec un appareil
synthétique supprimé immédiatement, sans push envoyé.

La réception Android doit être confirmée par le bouton **Envoyer un test** sur
le téléphone. Les permissions Android, l'économie de batterie, l'arrêt forcé
de Chrome et les coupures réseau peuvent retarder ou empêcher la livraison.
Le plafond d'une stratégie atteint avant l'activation ne sera pas contourné.

Références : https://developer.mozilla.org/en-US/docs/Web/API/Push_API ;
https://supabase.com/docs/guides/functions/auth ;
https://docs.github.com/en/actions/concepts/security/openid-connect.

## Fraîcheur et chemin rapide — 17 octobre 2026

La collecte Actions s'exécute en trois phases sous le même verrou des données :

1. `cycle.py --reglement non --sans-site` collecte, compare et sauvegarde les prises ; commit/push des données.
2. `envoyer_notifications.py --donnees donnees --flux notifications-rapides.json` recalcule les mêmes sélections officielles et demande les envois, avant la génération du site et les sources de résultats.
3. `cycle.py --seulement-reglement --reglement auto` conserve le rattrapage du règlement horaire et construit le site ; second commit des résultats et diagnostics.

Une erreur d'envoi ne bloque pas la phase de règlement. Les alertes ne précèdent jamais la sauvegarde distante des prises. Les plafonds, règles et prix d'origine des stratégies restent identiques.

Pour les nouveaux relevés PulseScore, `collecte_recue` est l'heure de réception de la réponse par page, avant la pause volontaire entre requêtes ; `collecte_debut` décrit le début de sa requête logique, retries compris. Pinnacle horodate la réponse des marchés par sport. Ces heures locales ne prouvent pas l'heure de mise à jour interne du fournisseur, qu'on ne possède pas toujours. Les anciens `detecte` ne sont pas réécrits et restent parfois des heures de début de lot.

Les alertes écartent les prix de plus de cinq minutes à la préparation et les dates futures. L'heure du prix figure dans le texte de notification, sans changement nécessaire du service Supabase. La déduplication et la date de validation de chaque stratégie restent intactes. Une notification n'est pas une réservation de cote : le prix peut encore changer avant le clic, et Chrome peut retarder la réception.

`notifications_diagnostic.json` conserve les 100 dernières tentatives de cycles : préparation, début/fin de demande d'envoi, métadonnées publiques des signaux et bilan agrégé de l'expéditeur. Aucun jeton ni abonnement n'y figure. `sent` signifie une acceptation par le service Push, pas une réception certifiée sur le téléphone, et n'est pas un résultat individuel par signal. Le site affiche « Envoi demandé », jamais une réception inventée.

`prix_revu` / `prix_revu_le` suivent la dernière lecture API du même marché, période, ligne et issue. Ils ne modifient pas `cote`, `ecart`, `mise` ou les résultats de la prise. Une ligne absente ne produit pas un faux nouveau prix ; sa dernière observation vieillit simplement. Les cotes modifiées et l'heure de lecture sont visibles dans Paris et les listes de stratégies, avec l'heure du relevé initial.

## Pushover (alertes sur le téléphone, sans Chrome)

Le canal le plus rapide : `scripts/envoyer_notifications.py` envoie chaque nouvelle alerte à l'API Pushover **avant** le
service Web Push de Chrome. Le message donne le pari, puis le lien du match chez le bookmaker (lien cliquable sous le texte) :

```
Winamax – Football
Lens – Lille
Lens @ 2,10 (min 2,00)
sam. 25/10 15h00
Eden                      <- stratégie(s) qui ont retenu l'alerte
[Ouvrir le match chez Winamax]  <- toucher ouvre la page du match
```

Un lien qui remplit directement le panier n'existe chez aucun bookmaker : le lien ouvre la page du match, où il reste à
toucher la cote. Le lien est celui de `cotes/liens.py`, vérifié le 25/10/2026 sur de vrais matchs chez les six bookmakers :

| Bookmaker | Page du match | D'où vient le lien |
|---|---|---|
| Winamax | `winamax.fr/paris-sportifs/match/<id>` | identifiant du match |
| PMU | `pmu.fr/sport/event/<id>` (redirige vers la page du match) | identifiant du match |
| NetBet | `netbet.fr/evenement/<id>` | identifiant du match |
| Betclic | `betclic.fr/<sport>/<compétition>/<équipes>-m<id>` (le site ne lit que `-m<id>`) | identifiant du match |
| Unibet | `unibet.fr/paris-<sport>/<pays>/<compétition>/<id>/<équipes>` | chemin relevé par la collecte |
| OlyBet | `olybet.fr/sportsbook/pre-match/match/<sport>/<région>/<compétition>/<id>` | chemin relevé par la collecte |

Chez Unibet et OlyBet, sport, pays et compétition doivent être exacts : sans le chemin de la collecte (vieux pari), le lien
de **repli** ouvre la page du sport chez le bookmaker et l'annonce (« Page du sport chez Unibet (match à chercher) »).
Plus aucune recherche Google. Le même lien est sur le site : bouton « Parier chez … » dans la ligne de chaque pari en
cours (onglet Paris, Mes stratégies, listes des stratégies) ; l'application du bookmaker s'ouvre à la place du navigateur
quand le téléphone l'associe à son site.

**Mise en place (une fois)**

1. Compte et application Pushover (iOS/Android, environ 5 € une fois par plateforme). Noter la clé utilisateur (page
   d'accueil du compte) et créer une application (« Create an Application/API Token ») pour obtenir son jeton.
2. Dépôt GitHub, Settings → Secrets and variables → Actions :
   - secrets `PUSHOVER_USER_KEY` et `PUSHOVER_APP_TOKEN` ;
   - **stratégies** : à choisir sur le site, page Notifications, bloc « Alertes Pushover » : cocher, saisir un code
     personnel (au moins 8 caractères, défini au premier enregistrement, mémorisé sur l'appareil, à resaisir ailleurs),
     « Enregistrer pour Pushover ». Aucun abonnement Chrome n'est nécessaire. Le choix est enregistré dans la table
     `cv_pushover_choix` (une ligne, protégée par le code haché) ; le job le lit à chaque cycle auprès de la fonction
     `cv-notifications` (action `strategies`, identité GitHub Actions). Tant qu'aucun choix n'est enregistré, le job
     suit les cases de l'abonnement Chrome, s'il existe. Tout décocher et enregistrer coupe Pushover.
   - variable `PUSHOVER_STRATEGIES` (facultative) : si elle est remplie, elle remplace tout. Clés séparées par des
     virgules, par exemple `base_uniques,base_pinnacle` ; vide ou `auto` = choix du site.
     `python scripts/envoyer_notifications.py --strategies` liste toutes les clés avec leur nom.
   - variable facultative `PUSHOVER_PRIORITY` : `0` (défaut, respecte les heures calmes de Pushover), `1` (les ignore), `-1`.
3. Rien d'autre : sans les deux secrets ou sans stratégie cochée, le canal est inactif. Un changement de la variable
   s'applique au cycle suivant.

**Comportement**

- Une alerte n'est envoyée qu'une fois (`pushover_envoyes.json`, trois jours d'historique, copie de secours dans le
  cache Actions, `scripts/envoyes_secours.py`).
- Le message reste sur le téléphone jusqu'au coup d'envoi, 24 heures au plus (`ttl`). Avec une heure seulement, une alerte reçue pendant la nuit avait disparu avant d'être lue.
- Quota gratuit de Pushover : 10 000 messages par mois et par application ; un 429 arrête l'envoi du passage.
- Le bilan est dans `notifications_diagnostic.json` (champ `pushover` : actif, source des stratégies, nombre de stratégies, envois, échecs, clés
  inconnues), jamais le jeton ni la clé.

## Origine, statut vivant et journal réel (audit du 20/11/2026)

- **Origine de la value** (`cotes/origine.py`) : à la prise, l'historique des cotes du jour dit si le bookmaker
  venait de monter sa cote (`hausse`), de la baisser, si elle est apparue dans l'heure, ou si seule la référence a
  bougé (`stable`). Champ `origine` du pari, ligne « Origine : … » dans l'alerte. Informatif : aucune règle n'en dépend.
- **Revérification Unibet** (`cotes/alertes/verif_unibet.py`, 06/12/2026) : juste avant l'envoi Pushover, la page du
  match (le lien de l'alerte) est relue avec curl_cffi. Son état serveur (« serverApp-state » › `EventsDetail`) porte
  tous les marchés ; ils passent par la traduction de la collecte (`unibet.marche_depuis`, `pulsescore.traduire`),
  vérifiée identique sur 189 cotes d'un match. Match absent (HTTP 404/410, liste vide : retiré ou commencé), sélection
  absente ou suspendue, ou cote sous la cote minimale : l'alerte est retenue, non notée comme envoyée, relue au cycle
  suivant. Sinon elle part avec la cote relue (écart et mise recalculés). Lecture impossible, lien de repli ou pari
  introuvable : elle part telle quelle. Six pages au plus par cycle. Les retenues sont dans
  `notifications_diagnostic.json` › `pushover.retenues_unibet` (motif, cote relue).
- **Statut vivant** (`cotes/alertes/statut.py`) : la cote relue des alertes des 3 dernières heures. Sous la cote
  alertée : « Cote baissée » ; sous la cote minimale : « Plus jouable ». Pushover : une relance discrète
  (priorité −1) par statut. Web push : `statuts` dans `notifications.json`, et `web/sw.js` remplace la notification
  encore affichée (même `tag`), si `cv-notifications` les transmet un jour (non utilisé aujourd'hui).
- **Journal réel** (`web/journal.js`) : chaque alerte Pushover porte quatre liens (Joué, Refusé, Plafonné, Disparu)
  vers `#notifications?journal=<pari>&r=…`. La réponse reste sur l'appareil ; la page Notifs donne le gain réel à la
  cote obtenue et signale un bookmaker qui plafonne (3 mises plafonnées et 30 % des réponses au moins).
