# Serveur en direct (Contabo, États-Unis)

Un serveur **Contabo aux États-Unis** (région US Central) fait tourner Cotes Value en continu, à la place de la
chaîne GitHub Actions. Il est en service depuis le 01/12/2026 ; le serveur précédent, en Allemagne (Hetzner), a été
abandonné parce que Pinnacle refuse l'Allemagne.

| | GitHub Actions (secours) | Serveur en direct |
|---|---|---|
| Fréquence des cycles | toutes les 5 min, parfois retardés ou sautés | **environ 1 min** (`PERIODE_S`, 60 s ; médiane 62 s, de 60 à 80 s pour 8 cycles sur 10 sur les 200 derniers, mesuré le 06/12/2026 ; un cycle complet toutes les 5 min, des cycles rapides entre) |
| Âge de la cote française à la décision | jusqu'à 5 min et plus | médiane 102 s, 219 s pour 9 paris sur 10 (paris du 02 au 04/12/2026) |
| Alertes | Pushover et Chrome | Pushover seulement (voir Limites) |
| Clone des données | à chaque cycle | une fois, puis mises à jour |
| Site | à chaque cycle | toutes les 5 min (workflow site.yml) |

GitHub reste la **roue de secours**. Le serveur pousse un battement (`serveur_direct.json`) dans la branche
`donnees` toutes les 5 minutes. Tant qu'il a moins de 15 minutes, GitHub ne relance plus sa chaîne de collecte et
ne règle plus les paris. Si le serveur s'arrête ou tombe, GitHub reprend tout seul à sa prochaine surveillance
(toutes les 30 minutes).

## 1. Le serveur

**Serveur actuel** : VPS Contabo, région US Central (États-Unis). Ce que son emplacement change :

- **Pinnacle** : lu (il refuse l'Allemagne, d'où le départ de Hetzner) ; il refuse encore parfois des requêtes
  (HTTP 403, page Santé).
- **Betfair** : refuse les États-Unis ; lu par le relais Supabase en Irlande (« Betfair par le relais » ci-dessous).
- **Unibet** : refuse presque toujours l'accueil depuis ce serveur (224 pannes « accueil HTTP 403 » du 28/11 au
  04/12/2026). Après 3 cycles refusés, un essai toutes les 15 min ; ses cotes de moins de 30 min servent de repli.
  Sonde du 04/12/2026 depuis GitHub (IP américaine) : seul l'accueil est refusé, la page football donne le jeton
  et les sports, même sans empreinte de navigateur. Le lecteur la lit d'abord depuis le 04/12/2026.

**Pour installer un autre serveur** : un VPS Linux Ubuntu ou Debian (`serveur/installer.sh` utilise apt), 2 vCPU et
4 Go conseillés, dans un pays que Pinnacle accepte (pas l'Allemagne). Clé SSH, et pare-feu conseillé : n'autoriser
en entrée que SSH (port 22). Le serveur ne reçoit rien, il ne fait qu'appeler. Note son adresse IP.

## 2. Créer le jeton GitHub

github.com → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate :

- Repository access : **Only select repositories** → `Matttgic/cotes-value` ;
- Permissions : **Contents : Read and write**, **Actions : Read and write** ;
- Expiration : 1 an (le renouveler ensuite).

Copie le jeton (il ne s'affiche qu'une fois).

## 3. Installer

Depuis ton ordinateur ou ton téléphone (Termux, JuiceSSH…) :

```bash
ssh root@ADRESSE_IP
git clone https://github.com/Matttgic/cotes-value /opt/cotes-value
bash /opt/cotes-value/serveur/installer.sh
```

## 4. Configurer

```bash
nano /etc/cotes-value.env
```

- `GITHUB_TOKEN` : le jeton de l'étape 2.
- Les autres lignes : les mêmes valeurs que les secrets GitHub du même nom. GitHub ne permet pas de relire un
  secret : reprends-les à la source (tableau de bord Pushover, comptes des API).
- `PUSHOVER_BANKROLL` : ta bankroll de départ, pour la mise Kelly 1/8 des alertes (bankroll automatique ensuite).
- `PUSHOVER_STRATEGIES` : laisse vide. Le serveur suit les cases du bloc « Alertes Pushover » du site (page
  Notifications) ; enregistre-les là une fois avec ton code personnel.
- `HC_PING_URL` (facultatif) : l'adresse de ping d'un check Healthchecks, la même que le secret GitHub
  `HC_PING_URL`. Voir « Alerte si plus rien ne collecte » ci-dessous.

Enregistrer : Ctrl+O, Entrée, Ctrl+X.

## 5. Démarrer et vérifier

```bash
systemctl start cotes-value-direct
journalctl -u cotes-value-direct -f        # journal en direct (Ctrl+C pour quitter)
```

Au démarrage, le serveur pousse son battement, attend la fin du cycle GitHub en cours, puis enchaîne ses cycles.
Ce qu'il faut voir :

- dans le journal : « démarrage : cycle toutes les 60 s » (le délai visé ; un cycle dure en pratique environ
  3 min), puis des enregistrements toutes les 5 minutes ;
- sur GitHub → Actions : les runs « Collecte et comparaison » s'arrêtent, « Publier le site » tourne toutes les
  5 minutes ;
- sur le site : la page Santé indique des relevés toutes les minutes environ.

## Arrêter, revenir à GitHub

```bash
systemctl stop cotes-value-direct          # rend la main à GitHub (battement « inactif »)
systemctl disable cotes-value-direct       # ne plus démarrer au redémarrage du serveur
```

GitHub reprend à sa prochaine surveillance (30 minutes au plus). Pour reprendre tout de suite : Actions →
« Collecte et comparaison » → Run workflow.

## Ce que fait le serveur tout seul

- **Code** : toutes les 10 minutes (`MAJ_CODE_S=600`), il récupère le code fusionné sur GitHub et redémarre dessus.
  Rien à faire après une PR.
- **Deux cadences** (04/12/2026) : entre deux cycles complets (toutes les 5 minutes, `CYCLE_COMPLET_S=300`), le serveur
  enchaîne des **cycles rapides** (`CYCLE_RAPIDE=oui`) qui ne relisent que les sources jouées (Pinnacle, Polymarket,
  Matchbook, PMU, Unibet, NetBet, Betclic, Winamax) et sautent les annexes lourdes (historique des références, props
  joueurs et défis EURIA, ~24 s gagnées par cycle rapide). Les sources d'observation (OlyBet, Vbet, Betfair, Smarkets,
  FanDuel, DraftKings, boosts) et les annexes tournent sur chaque cycle complet.
- **Données** : il ne télécharge que les fichiers utiles (clone partiel). Les jours passés de `cotes/` et
  `opportunites/` restent intacts sur GitHub.
- **Conflits** : si quelqu'un écrit dans `donnees` en même temps (un résultat saisi à la main, par exemple), ses
  changements sont repris ; sur un même fichier, la version du serveur l'emporte.
- **Flux Polymarket** : un processus à part (`cotes/polymarket_flux.py`) reste abonné au websocket des carnets
  Polymarket et écrit le meilleur achat / vente toutes les 2 s dans `flux_polymarket/prix.json`. Chaque cycle prend
  ce prix à la place de celui de l'API gamma quand il est plus récent (`prix_flux` sur la ligne, compteur
  `polymarket_flux` dans le journal du cycle). Sans message depuis 30 s, le prix du flux est ignoré et gamma reprend.
  Coupure : reconnexion seule, attente de 1 à 60 s ; processus arrêté : relancé au cycle suivant.
  `POLYMARKET_FLUX=non` le coupe. Sur GitHub Actions, rien ne change.
- **Page Santé** : les seuils d'alerte sont ajustés aux cycles d'une minute, complétés par un seuil en durée réelle
  (15 min pour Pinnacle, 30 min pour les autres sources jouées) avec alerte Pushover en cas de panne prolongée.
- **Publication en fond** (02/12/2026) : le commit se fait entre deux cycles ; le push, les références, le signal
  Healthchecks et le site partent dans un fil à part, et le cycle suivant démarre sans les attendre. Un push refusé
  (écriture faite ailleurs) est repris entre deux cycles.
- **Push en échec** : après 14 minutes sans push réussi, le serveur suspend ses cycles et ses alertes (GitHub
  reprend à 15 minutes, sans doublon). Il réessaie chaque minute ; si GitHub a écrit entre-temps, ses données font
  foi (les commits du serveur restent sur la branche locale `secours-serveur`). Même règle au démarrage.
- **Jeton** : lu dans `/etc/cotes-value.env` à chaque push, jamais écrit dans `donnees/.git/config`. Pour le
  renouveler : modifier le fichier puis `systemctl restart cotes-value-direct`.
- **Garde-fous git** : un commit en échec n'est plus compté comme enregistré ; un verrou ou un rebase restés après
  un arrêt brutal sont retirés au démarrage ; un commit qui supprimerait plus de 20 fichiers est refusé ; un clone
  interrompu est refait (dans `donnees.tmp`, renommé une fois complet).
- **Dépendances** : si `requirements.txt` change avec le code, elles sont installées avant le redémarrage ; en cas
  d'échec, le code revient à la version précédente.
- **Disque** : une fois par jour, tout étant poussé, la copie locale de `donnees` ne garde que le dernier commit.
- **Winamax** : lu sur deux connexions en parallèle (`WINAMAX_SOCKETS`, 1 à 3 ; 2 par défaut ; 1 = comme avant).
- **Unibet** : le jeton `X-LVS-HSToken` renouvelé par `/lvs-api` et les nœuds de sports sont gardés dans la mémoire de
  travail (`horizon_direct`) jusqu'à 12 h, ce qui évite de relire les pages HTML protégées par DataDome à chaque cycle ;
  en cas d'expiration (`401`/`403` sur `/lvs-api`), le lecteur réouvre la page HTML une seule fois. Après 3 cycles
  refusés de suite (`accueil HTTP 403` ou `jeton absent`), un seul essai toutes les 15 minutes ; entre-temps, ses cotes
  de moins de 30 minutes servent de repli.

## Betfair par le relais (serveur aux États-Unis)

Betfair refuse la France, l'Allemagne et les États-Unis (HTTP 403). La fonction Supabase `betfair-relais`
(`supabase/functions/betfair-relais/index.ts`) lit l'Exchange depuis l'Irlande pour le serveur. Tout se fait au
téléphone :

1. **Secret** : sur le serveur, `openssl rand -hex 24` ; copier la valeur affichée.
2. **Fonction** : tableau de bord Supabase → Edge Functions. Si `betfair-relais` n'apparaît pas après la fusion,
   « Deploy a new function » → « Via Editor », nom `betfair-relais`, coller tout le fichier `index.ts`, Deploy.
3. **Réglages de la fonction** : désactiver « Verify JWT » (la fonction contrôle elle-même l'en-tête `x-secret`).
4. **Secret de la fonction** : Edge Functions → Secrets → `BETFAIR_RELAIS_SECRET` = la valeur de l'étape 1.
5. **Serveur** : ajouter à `/etc/cotes-value.env`, puis `systemctl restart cotes-value-direct` :
   ```
   BETFAIR_RELAIS_URL=https://<référence du projet>.supabase.co/functions/v1/betfair-relais
   BETFAIR_RELAIS_SECRET=<la valeur de l'étape 1>
   ```

Vérification : dans le journal du cycle (`etat.json`, étape `betfair`), « relais HTTP 401 » = secret différent,
« relais HTTP 404 » = fonction absente, « HTTP 403 » = Betfair refuse aussi la région du relais : essayer
`BETFAIR_RELAIS_REGION=eu-north-1` (Stockholm). Seuls les hôtes de Betfair sont joignables par la fonction.

## Unibet par le relais (Paris, `eu-west-3`)

Depuis le serveur américain, DataDome bloque les pages HTML d'Unibet nécessaires pour obtenir `X-LVS-HSToken`. La
fonction Supabase `unibet-relais` (`supabase/functions/unibet-relais/index.ts`) lit le jeton et les nœuds de sports
depuis Paris (`eu-west-3`) ; grâce à la persistance du jeton en mémoire, le serveur ne l'appelle qu'au démarrage ou
quand `/lvs-api` expire le jeton (~1 à 2 appels par jour). Déploiement au téléphone :

1. **Secret** : sur le serveur, `openssl rand -hex 24` ; copier la valeur affichée.
2. **Fonction** : tableau de bord Supabase → Edge Functions → « Deploy a new function » → « Via Editor », nom
   `unibet-relais`, coller tout le fichier `supabase/functions/unibet-relais/index.ts`, Deploy.
3. **Réglages de la fonction** : désactiver « Verify JWT » (la fonction contrôle elle-même l'en-tête `x-secret`).
4. **Secret de la fonction** : Edge Functions → Secrets → `UNIBET_RELAIS_SECRET` = la valeur de l'étape 1.
5. **Serveur** : ajouter à `/etc/cotes-value.env`, puis `systemctl restart cotes-value-direct` :
   ```
   UNIBET_RELAIS_URL=https://<référence du projet>.supabase.co/functions/v1/unibet-relais
   UNIBET_RELAIS_SECRET=<la valeur de l'étape 1>
   ```

Si `/lvs-api` venait aussi à refuser les États-Unis, ajouter `UNIBET_RELAIS_API=oui` pour relayer également les appels
`/lvs-api` par la même fonction (seul l'hôte `www.unibet.fr` est joignable).

## Genybet et Betsson par le relais (Paris, `eu-west-3`)

Genybet (`sport.genybet.fr`, plateforme SportNCo comme NetBet) et Betsson (`www.betsson.fr`) sont agréés ANJ mais
refusent les IP hors France (HTTP 403). Parions Sport en ligne a fusionné avec Unibet (déjà lu). La fonction Supabase
`france-relais` (`supabase/functions/france-relais/index.ts`) relaie uniquement ces trois hôtes depuis Paris
(`eu-west-3`). Déploiement au téléphone :

1. **Secret** : sur le serveur, `openssl rand -hex 24` ; copier la valeur affichée.
2. **Fonction** : tableau de bord Supabase → Edge Functions → « Deploy a new function » → « Via Editor », nom
   `france-relais`, coller tout le fichier `supabase/functions/france-relais/index.ts`, Deploy.
3. **Réglages de la fonction** : désactiver « Verify JWT » (la fonction contrôle elle-même l'en-tête `x-secret`).
4. **Secret de la fonction** : Edge Functions → Secrets → `FRANCE_RELAIS_SECRET` = la valeur de l'étape 1.
5. **Serveur** : ajouter à `/etc/cotes-value.env` :
   ```
   FRANCE_RELAIS_URL=https://<référence du projet>.supabase.co/functions/v1/france-relais
   FRANCE_RELAIS_SECRET=<la valeur de l'étape 1>
   ```
6. **Sonde en direct** (sans toucher à la collecte) :
   ```bash
   set -a; source /etc/cotes-value.env; set +a
   /opt/cotes-value/.venv/bin/python /opt/cotes-value/scripts/sonde_bookmakers.py --relais-paris
   ```
   La sonde vérifie le décodage Nuxt de Genybet (`sport.genybet.fr/football` et `/tennis`) avec le lecteur NetBet et
   inspecte les réponses de Betsson. Dès que `FRANCE_RELAIS_URL` et `FRANCE_RELAIS_SECRET` sont renseignés,
   **Genybet** (`cotes/direct/genybet.py`) est lu automatiquement en **observation seule** sur les cycles complets
   toutes les 5 minutes (sauté en cycle rapide ; `SOURCE_GENYBET=off` pour le couper) afin de mesurer sa CLV Pinnacle
   avant toute ouverture en jeu réel.

**Marchés lus** (02/12/2026) : en plus du résultat, des totaux, des handicaps, des deux équipes marquent, du score
exact et de mi-temps / fin de match, Betfair donne trois marchés que Pinnacle ne cote pas : « résultat et plus/moins de
2,5 ou 3,5 buts », « résultat et les deux équipes marquent » (football) et le score exact en sets (tennis). Ils sont
comparés aux marchés Betclic « Résultat & Nombre total de buts », « Résultat & les 2 équipes marquent » et « Score Final
Sets ». Les bourses servent alors aussi au contrôle des intitulés, pour ces seuls marchés. Une issue Betclic au format
inattendu n'est pas devinée : elle est notée dans `marches_inconnus.json` (« betclic-issues »). Comme tous les paris
Betfair, ces paris restent observés tant que la référence n'est pas validée.

**Matchs lus** (02/12/2026) : football, basket, hockey, volley et tennis, dans cet ordre de priorité (sports des
paris pris). Le catalogue des marchés est gardé sur disque (`memoire/betfair_catalogue.json.gz`) ; un seul sport est
relu par cycle (~20 appels), au plus tôt 10 minutes après sa dernière lecture. Les prix (60 appels par cycle au plus,
catalogue compris) lisent d'abord, pour tous les matchs, le résultat et les marchés que seules les bourses cotent
(combinés, mi-temps / fin de match, score exact en sets), puis le reste pour les matchs les plus proches. Basket,
hockey et volley : « Match Odds » (vainqueur prolongation comprise ; avec le nul, 1N2 du temps réglementaire) ;
basket, en plus : « Handicap » et « Total Points » (toutes les lignes, prolongation comprise), lus après le
résultat. Les autres types de marché sont relevés dans `marches_inconnus.json` (« betfair ») pour être ajoutés
d'après leurs vrais noms.

## Alerte si plus rien ne collecte (Healthchecks)

La page Santé et la relance GitHub tournent sur GitHub ou sur le serveur. Si les deux s'arrêtent, ou si la boucle
reste bloquée, personne ne prévient. Healthchecks reçoit un signal de vie et alerte quand il cesse.

1. Créer un compte sur healthchecks.io (offre gratuite) ou utiliser une instance auto-hébergée.
2. Créer un check : période 5 minutes, délai de grâce 30 minutes (les cycles GitHub sont parfois retardés).
3. Intégrations : ajouter Pushover (ou un autre canal).
4. Copier l'adresse de ping du check dans le secret GitHub `HC_PING_URL` et, si le serveur tourne, dans
   `/etc/cotes-value.env` (même valeur), puis `sudo systemctl restart cotes-value-direct`.

Le signal part seulement après un cycle réussi suivi d'un enregistrement poussé : par la chaîne GitHub
(étape « Signal de vie ») ou par le serveur (toutes les 5 minutes). Sans `HC_PING_URL`, rien n'est envoyé.
Un arrêt volontaire de plus de 30 minutes donne une alerte : mettre le check en pause sur Healthchecks.

## Limites

- Le serveur ne règle pas les paris plus souvent : le règlement reste horaire.
- Les notifications Chrome ne partent pas du serveur : le service qui les envoie n'accepte que GitHub Actions.
  Les alertes arrivent par Pushover (stratégies du bloc « Alertes Pushover »). Elles reviennent dès que
  GitHub reprend la main.
- Un lancement à la main de « Collecte et comparaison » ou du règlement pendant que le serveur tourne est arrêté
  par la garde du battement, comme la surveillance et le règlement automatiques.
- Si le serveur reste joignable mais ne pousse plus (jeton expiré, par exemple), GitHub reprend 15 minutes après
  le dernier battement, et le serveur suspend ses cycles. Le journal (`journalctl`) donne la cause.
- Le règlement horaire (environ 76 s) se fait encore entre deux cycles : pendant ce temps, pas de collecte.
