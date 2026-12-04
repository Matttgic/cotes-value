# Stratégie jouée (à lire en premier)

> **Document de référence, à jour au 4 décembre 2026 (soir).** C'est la seule stratégie réellement jouée et alertée sur
> Pushover. Tout le reste du dépôt (laboratoire de dizaines de stratégies, « Règle du 14/11 », stratégies Claude,
> ChatGPT, Gemini, Jules, Eden, Néon, défis…) est **suivi pour comparaison ou archivé**, et n'est **pas** joué.
> En cas de doute, le code fait foi : `cotes/simulation.py` (`motif_hors_regle`, `motif_hors_jeu`, `mise_conseillee`).

## En une phrase

On joue chez les bookmakers français chaque **cote française unique** dont l'**écart** avec la cote juste d'une
référence « sharp » est d'au moins **4 %**, lue il y a moins de 5 minutes, de 0 à 36 h avant le match, avec une
**mise Kelly ⅛ corrigée** d'au moins 4 € pour 1 000 € de bankroll, multipliée par le nombre de références jouées qui
la repèrent à la décision (3 au plus), **5 % de la bankroll au plus par ticket et par match**.

## 1. Ce qu'on compare

- **Références jouées** (cote juste, marge retirée) : Pinnacle, Polymarket, Matchbook. Seules elles comptent comme
  sources (`REFERENCES_JOUEES`).
- **Consensus** (moyenne des références) : référence de prise, jamais comptée comme source ; joué seulement si une
  référence jouée repère la même cote, Polymarket seul ne suffisant pas.
- **Observées** (prises et réglées, jamais jouées) : Betfair, Smarkets, Kalshi (`REFERENCES_OBSERVEES`).
- **Bookmakers français** (cotes à jouer) : PMU, Unibet, NetBet, Betclic, Winamax (OlyBet exclu).
- **Écart** = cote française × probabilité juste − 1 (`cotes/comparaison.py`).

## 2. Règle de prise (le pari est enregistré)

`cotes/simulation.py › motif_hors_regle` :

| Critère | Valeur |
| --- | --- |
| Cote | ≤ 5 (`COTE_MAX_PRISE`) |
| Écart | ≥ 3 % (`ECART_MIN_PRISE`) |
| Fraîcheur | chaque lecture (cote française et référence) a moins de 5 min (`FRAICHEUR_PRISE_MIN`) |
| Avance | au plus 36 h avant le match |
| Exclus | OlyBet ; Winamax avant le 01/12/2026 18 h UTC |
| Doublons | **paris uniques** : une seule mise par cote française (bookmaker, match, marché, issue), la première détection, quelle que soit la référence (`premiers_par_selection`) |

## 3. Règle de jeu (le pari est joué, alerté et compté dans les bilans)

Un pari pris n'est **joué** que s'il passe aussi `cotes/simulation.py › motif_hors_jeu` (« filtre B », choisi le
03/12/2026, [docs/analyses-filtres/2026-12-03-filtres.md](docs/analyses-filtres/2026-12-03-filtres.md)) :

| Critère | Valeur |
| --- | --- |
| Écart | ≥ 4 % (`ECART_MIN_JEU`) |
| Betclic | écart ≥ 10 % (`ECART_MIN_BETCLIC`) |
| Winamax | repéré par au moins 2 références (`SOURCES_MIN_WINAMAX`) |
| Polymarket | jamais seul : une 2ᵉ référence jouée doit repérer la même cote |
| Consensus | une référence jouée doit repérer la même cote (Polymarket seul ne suffit pas) |
| Prix Pinnacle | âge réel du prix (cache) ≤ 8 min (`AGE_PINNACLE_MAX_S`), sauf si une 2ᵉ référence jouée repère la cote |
| Betfair, Smarkets, Kalshi | références seulement observées, jamais jouées |
| Mise | ≥ 4 € pour 1 000 € (`MISE_MIN_JEU`), mise × sources comprise |

**Sources** (`compteur_sources`) : les références jouées qui repèrent la même cote française dans la règle de prise
(écart ≥ 3 %, `source_comptee`), observées comprises, comme l'alerte en direct les voit, au relevé de la décision ; si le pari n'est pas jouable ainsi (Winamax, Polymarket, prix Pinnacle ancien),
celles arrivées dans les 15 minutes où l'alerte peut encore partir. Aucune référence arrivée plus tard ne compte.

Les autres paris restent pris et réglés (« observés ») pour l'analyse, mais sortent des alertes et des bilans.

## 4. Mise

- **Kelly ⅛ sur l'avantage corrigé** (`mise_conseillee`), pour 1 000 € de bankroll, plafond 5 %. L'avantage n'est
  pas l'écart annoncé mais sa valeur mesurée (`AVANTAGE_COMPTE`) : 3 % → 0,18 %, 4 % → 1,01 %, 5 % → 2,19 %,
  7 % → 4,64 %, 10 % et plus → 8,15 %.
- **× sources** : si 2 ou 3 références jouées repèrent la même cote française, la mise est multipliée d'autant (3 au
  plus, `facteur_sources`).
- **Plafonds** : 5 % de la bankroll par ticket, × sources compris (`mise_jouee`), et 5 % par match, tous paris et
  bookmakers confondus, alertes en cours comprises (`mises_jouees` ; alertes : `cotes/alertes/bankroll.py › plafonner`,
  qui réduit la mise ou retient l'alerte d'un match déjà au plafond). Un match est reconnu par le nom chez la
  référence ou par l'identifiant chez le bookmaker (`cles_match`). Un pari que le plafond par match ramènerait sous
  4 € pour 1 000 € n'est pas joué. Le bilan du site applique le plafond par ticket, pas celui par match.
- Ramenée à la bankroll réelle à l'envoi (`PUSHOVER_BANKROLL`, bankroll automatique : `cotes/alertes/bankroll.py`) et
  **arrondie à l'euro supérieur**.
- **À jouer en premier** : écart ≥ 10 % ou repéré par 2 références et plus (`raison_priorite`).

## 5. Alertes

- Pushover, depuis le serveur en direct (Contabo, États-Unis, un cycle toutes les 3 minutes environ :
  [docs/serveur-direct.md](docs/serveur-direct.md)) ; la cote française a 102 s en médiane à la décision.
- Stratégies cochées sur le site : **« Base · paris uniques »** (cette stratégie) et **surebets**.
- Une alerte ne part que dans les 15 minutes qui suivent la décision, si la cote française est encore récente ; une
  2ᵉ alerte signale quand le pari n'est plus jouable (« plus jouable », « cote baissée »).

## 6. Résultats et comment les lire

- **Où** : site, Accueil et Bilan (paris uniques, Kelly ⅛ corrigé × sources). Données brutes : branche `donnees`,
  `paris.json` (un pari = une détection ; filtrer avec `motif_hors_jeu` et `premiers_par_selection`).
- **Au 04/12/2026** (5/10 → 4/12, 1 000 €, règles du 04/12 relues) : 447 paris joués, +719 € (ROI +19,3 %, CLV
  Pinnacle +6,74 %) avec le plafond par ticket ; 433 paris, +585 € (ROI +16,9 %) avec aussi celui par match. Avant les
  corrections du 04/12 :
  614 paris, +1 026 € (ROI +17,5 %, CLV +6,43 %), gonflés par le Consensus compté comme une source et par des
  références arrivées après la décision ([revue](docs/analyses-filtres/2026-12-04-revue.md)).
- **Attention** : les filtres du 30/11 au 03/12 ont été choisis sur ces mêmes paris puis appliqués rétroactivement à
  tout le bilan. Ce chiffre est donc **optimiste** ; seuls les paris joués après le 03/12/2026 le jugent vraiment.
- Le meilleur signal reste la **CLV** contre la clôture Pinnacle (positive et significative pour la règle témoin
  après son gel, [docs/historique/audit-26-11-strategie.md](docs/historique/audit-26-11-strategie.md)). Le ROI, lui,
  ne prouve encore rien.

## 7. Ce qui n'est PAS la stratégie jouée

| Élément | Statut |
| --- | --- |
| « Règle du 14/11 » / « règle principale » (`cotes/regle_principale.py`, [docs/regle-principale.md](docs/regle-principale.md)) : écart ≥ 3 %, 24 h, mise fixe 10 € | **Témoin gelé** pour un test statistique de CLV. Pas joué. |
| Tranches A à E (`SIMULATIONS`), mises fixes de 10 € | Découpage d'analyse. Pas une stratégie. |
| Laboratoire : ~97 stratégies (Claude, ChatGPT, Gemini, Jules, Eden, Néon, M3, défis, convergence…), page Stratégies et « Recommandées » | Suivies pour comparaison, registre gelé le 20/11/2026. Pas jouées. |
| Stratégies retirées, anciens audits, idées | Archivés dans [docs/historique/](docs/historique/README.md). |

## 8. Historique des décisions récentes

| Date | Décision |
| --- | --- |
| 20/11/2026 | Fraîcheur des lectures 5 min ; registre des stratégies gelé ; règle du 14/11 jugée seule (CLV). |
| 30/11/2026 | Écart minimum joué : 4 %. |
| 01/12/2026 | Betclic joué à partir de 10 % ; Winamax repris, joué à 2 références. |
| 03/12/2026 | Polymarket seul observé ; 24–36 h joués ; mise minimale 4 € pour 1 000 €. |
| 04/12/2026 | Revue de l'analyse de Jiminy Néon : seules Pinnacle, Polymarket et Matchbook comptent comme sources, connues à la décision (Consensus jamais compté ; Smarkets et Kalshi observés) ; prix Pinnacle de plus de 8 min observé en une source ; plafonds de 5 % de la bankroll par ticket et par match. Kelly ⅛ gardé (1/6 reporté). |
| 04/12/2026 | Relecture de Gemini : Consensus que seul Polymarket repère observé ; sources comptées dans la règle de prise (écart ≥ 3 %), observées comprises, au bilan comme en direct ; match reconnu aussi par l'identifiant du bookmaker ; reste sous 4 € au plafond par match non joué. Bilan : 433 paris, +585 €. |

Détail : [docs/analyses-filtres/](docs/analyses-filtres/).
