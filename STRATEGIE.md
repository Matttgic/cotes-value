# Stratégie jouée (à lire en premier)

> **Document de référence, à jour au 7 décembre 2026.** C'est la seule stratégie réellement jouée et alertée sur
> Pushover. Tout le reste du dépôt (« Règle du 14/11 », tranches A à E, défis…) est **suivi pour comparaison ou
> archivé**, et n'est **pas** joué. Le laboratoire (~97 stratégies) a été retiré le 06/12/2026.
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
- **Observées** (prises et réglées, jamais jouées) : Betfair, Smarkets, Kalshi, Modèle (`REFERENCES_OBSERVEES`).
  Modèle (08/12/2026, `cotes/modele_lignes.py`) : cote juste estimée d'une demi-ligne de total ou de handicap
  qu'aucune référence ne cote, à partir des autres lignes Pinnacle du match (Poisson pour les buts du football,
  loi normale sur au moins 5 lignes ailleurs ; hockey et handicaps du football exclus). Jamais dans le Consensus.
- **Bookmakers français** (cotes à jouer) : PMU, Unibet, NetBet, Betclic, Winamax (OlyBet exclu). Genybet (lu par
  le relais de Paris depuis le 04/12) est seulement observé (`BOOKMAKERS_SEULEMENT_OBSERVES`).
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
| Genybet | jamais joué, seulement observé (`BOOKMAKERS_SEULEMENT_OBSERVES`) |
| Winamax | repéré par au moins 2 références (`SOURCES_MIN_WINAMAX`) |
| Polymarket | jamais seul : une 2ᵉ référence jouée doit repérer la même cote |
| Consensus | une référence jouée doit repérer la même cote (Polymarket seul ne suffit pas) |
| Prix Pinnacle | âge réel du prix (cache) ≤ 60 s (`AGE_PINNACLE_MAX_S`, 8 min jusqu'au 06/12/2026, 2 min jusqu'au 08/12/2026), sauf si une 2ᵉ référence jouée repère la cote |
| Betfair, Smarkets, Kalshi, Modèle | références seulement observées, jamais jouées |
| Matchbook hors football et tennis | basket, hockey, football américain (lus depuis le 08/12/2026) : jamais seul, une 2ᵉ référence jouée doit repérer la même cote (`SPORTS_MATCHBOOK_VERIFIES`) |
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

- Pushover, depuis le serveur en direct (Contabo, États-Unis, un cycle par minute environ, médiane 62 s le 06/12 :
  [docs/serveur-direct.md](docs/serveur-direct.md)) ; la cote française a 102 s en médiane à la décision.
- **Cote minimale** (« min » de l'alerte, 06/12) : la cote la plus basse à jouer garde l'écart de jeu, cote juste ×
  1,04 (Betclic × 1,10), 1,30 au moins (`cote_min_jeu`). Avant : × 1,02. Sous cette cote, ne pas jouer ; la relance
  « plus jouable » part à ce seuil.
- Stratégie cochée sur le site : **« Base · paris uniques »** (cette stratégie) seulement ; alertes surebets coupées
  le 04/12 (`cv_pushover_choix`).
- Une alerte ne part que dans les 15 minutes qui suivent la décision, si la cote française est encore récente ; une
  2ᵉ alerte signale quand le pari n'est plus jouable (« plus jouable », « cote baissée »).
- **Unibet revérifié juste avant l'envoi** (06/12, `cotes/alertes/verif_unibet.py`) : la page du match est relue ;
  match retiré ou commencé (410), cote retirée ou sous la cote minimale : l'alerte est retenue et relue au cycle
  suivant. Sinon elle part avec la cote relue. Lecture impossible : l'alerte part telle quelle.

## 6. Résultats et comment les lire

- **Où** : site, Accueil et Bilan (paris uniques, Kelly ⅛ corrigé × sources). Données brutes : branche `donnees`,
  `paris.json` (un pari = une détection ; filtrer avec `motif_hors_jeu` et `premiers_par_selection`).
- **Au 04/12/2026** (5/10 → 4/12, 1 000 €, règles du 04/12 relues) : 447 paris joués, +719 € (ROI +19,3 %, CLV
  Pinnacle +6,74 %) avec le plafond par ticket ; 433 paris, +585 € (ROI +16,9 %) avec aussi celui par match. Avant les
  corrections du 04/12 :
  614 paris, +1 026 € (ROI +17,5 %, CLV +6,43 %), gonflés par le Consensus compté comme une source et par des
  références arrivées après la décision ([revue](docs/analyses-filtres/2026-12-04-revue.md)).
- **Au 05/12/2026** : 453 paris, +704 € (ROI +18,7 %) avec le plafond par ticket ; 439 paris, +571 € avec aussi
  celui par match. Courbe plate depuis le 17/11 : volume divisé par 4 (environ 150 € misés par semaine au lieu de
  650 €), CLV des paris joués tombée à +2,0 % ± 2,8 depuis le 20/11, et gain passé supérieur de 426 € à ce que la CLV
  laissait attendre (+278 €). [Analyse](docs/analyses-filtres/2026-12-05-stagnation.md).
- **Attention** : les filtres du 30/11 au 03/12 ont été choisis sur ces mêmes paris puis appliqués rétroactivement à
  tout le bilan. Ce chiffre est donc **optimiste** ; seuls les paris joués après le 03/12/2026 le jugent vraiment.
- **Au 06/12/2026** ([diagnostic](docs/analyses-filtres/2026-12-06-diagnostic.md)) : 457 paris, +549 € (ROI +15,1 %)
  avec les deux plafonds. Sur toutes les détections, la CLV passe de +3,1 % (05/10 – 19/11) à +0,8 % (20 – 30/11)
  puis −2,3 % ± 1,3 (décembre), pour tous les bookmakers et tranches d'écart. Paris joués depuis le 20/11 : CLV
  +2,1 % à la détection, environ +0,8 % au prix relu 3 min après la décision : à l'équilibre, rien de prouvé.
- **CLV jouable** (depuis le 06/12) : la cote relue au premier relevé d'au moins 3 min après la décision
  (`cote_jouable`, `clv_jouable`) ; `python scripts/bilan_joue.py` donne le bilan par semaine avec elle. C'est elle
  qui juge la stratégie : il faut environ 100 paris joués avec une CLV jouable mesurée.
- **CLV corrigée** (07/12, [recherche](docs/analyses-filtres/2026-12-07-recherche.md)) : une clôture Pinnacle au
  même prix que la détection, lue moins de 20 min après, est la même copie du cache ; elle ne compte plus
  (`cloture_figee`, partout). Paris joués : CLV +7,0 % (249) → +6,8 % (216) ; décembre +3,3 % → +1,4 %.
- Le meilleur signal reste la **CLV** contre la clôture Pinnacle (positive et significative pour la règle témoin
  après son gel, [docs/historique/audit-26-11-strategie.md](docs/historique/audit-26-11-strategie.md)). Le ROI, lui,
  ne prouve encore rien.

## 7. Ce qui n'est PAS la stratégie jouée

| Élément | Statut |
| --- | --- |
| « Règle du 14/11 » / « règle principale » (`cotes/regle_principale.py`, [docs/regle-principale.md](docs/regle-principale.md)) : écart ≥ 3 %, 24 h, mise fixe 10 € | **Témoin gelé** pour un test statistique de CLV. Pas joué. |
| Tranches A à E (`SIMULATIONS`), mises fixes de 10 € | Découpage d'analyse. Pas une stratégie. |
| Règle « fraîche » : prix Pinnacle de moins de 60 s, règle de prise (écart ≥ 3 %), un pari par cote française, mises Kelly comme la règle jouée (`python scripts/bilan_joue.py --fraiche`) | **Observée** depuis le 07/12/2026, ni jouée ni alertée : seul segment positif sur chaque période (CLV +2,0 % ± 2,2 au prix jouable depuis le 20/11). En Kelly : ~2,3 paris misés par jour, +30 à +40 € par mois attendus pour 1 000 € (écart-type ≈ 70 €). À rejuger vers le 28/12. |
| Laboratoire : ~97 stratégies (Claude, ChatGPT, Gemini, Jules, Eden, Néon, M3, convergence…), page Stratégies, « Recommandées », protocole, webhook Pinnacle 2 | **Retirés le 06/12/2026** : aucune ne battait la clôture depuis le gel du 20/11. Docs dans [docs/historique/](docs/historique/README.md). |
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
| 04/12/2026 | PR de Gemini (#192) : Genybet lu par le relais de Paris, seulement observé ; alertes surebets coupées (seule « Base · paris uniques » reste alertée). |
| 05/12/2026 | Revue des PR de Gemini (#189 à #192 : sans effet sur le bilan) et de la stagnation : aucune règle changée ; juger sur la CLV des paris joués depuis le 03/12, il faut environ 100 paris mesurés, soit 4 à 5 semaines. |
| 06/12/2026 | Diagnostic : l'avantage a disparu depuis fin novembre sur toutes les détections ; chaque minute de retard coûte environ 0,5 point de CLV. Cote minimale des alertes au seuil de jeu (4 %, Betclic 10 %) au lieu de 2 % ; cote jouable enregistrée (3 min après la décision) et bilan par semaine (`scripts/bilan_joue.py`). Règle de prise et de jeu inchangées ; recommandation : couper ou réduire les mises tant que la CLV jouable n'est pas positive. |
| 06/12/2026 | Alertes Unibet revérifiées sur la page du match juste avant l'envoi Pushover : match retiré ou commencé, cote retirée ou sous la cote minimale, l'alerte est retenue (constat : pages « expirées », cote Unibet souvent changée en 2 à 15 min). Règle de prise et de jeu inchangées. |
| 06/12/2026 | Grand nettoyage : laboratoire retiré (~97 stratégies, page Stratégies, « Recommandées », protocole, pauses, notes, webhook Pinnacle 2 et leurs fichiers de données) : aucune ne battait la clôture Pinnacle depuis le 20/11. Notifs et Pushover ne proposent plus que les bases (paris uniques, une par référence), avec leur bilan calculé dans le navigateur ; page Décision jugée par la seule règle principale. Règle de prise, de jeu, mise et alertes (« Base · paris uniques ») inchangées. |
| 06/12/2026 | Prix Pinnacle de plus de 2 min (au lieu de 8) observé en une source. Paris uniques depuis le 20/11 : CLV +0,49 % (68) puis +0,41 % (101) sous 2 min, sur les deux moitiés (20–29/11, 30/11–6/12), contre −2,20 % pour tous depuis le 30/11 (287) ; de 3 à 8 min, −3,6 % depuis le 30/11. Paris joués : 37 → 11 du 20 au 29/11, 36 → 18 du 30/11 au 6/12 (environ 2 par jour) ; ceux qui passent en observation (prix de 2 à 8 min, une source) : CLV +4,3 % (26) puis −3,3 % (15). Couper les totaux d'équipe, Betclic, Polymarket ou les 6–12 h n'aurait pas suffi (−1,47 % depuis le 30/11). Observé, pas joué : prix de moins de 1 min sans baisse Pinnacle de notre côté (+4,5 % puis +3,0 %, 20 et 27 paris, choisi après coup). |
| 07/12/2026 | Recherche de stratégies ([analyse](docs/analyses-filtres/2026-12-07-recherche.md)) : CLV sans les clôtures Pinnacle figées (même prix lu moins de 20 min après la détection : 97 % des cas sous 5 min) ; le segment « moins d'1 h » du 06/12 était cet artefact. Depuis le 20/11, aucune combinaison de filtres ne tient sur toutes les détections (−0,8 %) ; seul le prix Pinnacle de moins de 60 s tient sur chaque période (+2,6 %, +2,0 % au prix jouable, ~9 paris par jour) : règle « fraîche » observée, pas jouée. À éviter : cote française qui vient de monter (−3,5 %), basket (−4,2 %), Polymarket mal associé en décembre (12 gagnés pour 31 attendus). Règle de prise, de jeu, mise et alertes inchangées. |
| 07/12/2026 | Recherche refaite en mises Kelly ([analyse](docs/analyses-filtres/2026-12-07-recherche.md), §4) : le barème Kelly (avantage qui grandit avec l'écart) tient pour les prix Pinnacle frais sur chaque période, plus pour les prix anciens depuis le 20/11 (négatifs à chaque tranche d'écart : Kelly y mise le plus sur les plus grands retards ; 63 % des mises jouées depuis le 20/11). Règle fraîche suivie en mises Kelly (`bilan_joue --fraiche`) : ~2,3 paris misés par jour, +30 à +40 € par mois attendus pour 1 000 €, écart-type ≈ 70 € ; depuis le 26/10 : 55 paris, −14 €, CLV +7,3 %. Règle de prise, de jeu, mise et alertes inchangées. |
| 07/12/2026 | Étude « 300 à 500 € par mois » ([analyse](docs/analyses-filtres/2026-12-07-objectif-300-500.md)) : aujourd'hui +27 à +35 € par mois pour 1 000 € en Kelly ⅛ (règle fraîche). Levier principal : un prix Pinnacle toujours frais (flux payant, ×2 à ×3 values jouables estimées : une vraie value disparaît en quelques minutes, le cache en montre une partie), puis le capital (3 000 à 6 000 € en Kelly ⅛ pour 300 à 500 € par mois si le volume double ou triple). Cotes boostées : pas un levier (value médiane −12 %, 95 réglés à −1,3 %). Kelly ¼ pas avant ~150 paris frais confirmés. Aucune règle changée. |
| 07/12/2026 | PinnFeed gratuit : football seul (le basket n'est pas proposé dans l'offre gratuite), relu toutes les 92 s (≈ 940 requêtes sur 1 000 par jour) au lieu de 3 min : prix de 30 s à 2 min, sous 60 s environ un tiers du temps. Clé et réglages en place sur le serveur. |
| 07/12/2026 | PinnFeed, offre gratuite : la clé ne sert qu'à 2 adresses IP par jour (remise à zéro à minuit UTC), le basket n'est pas dans les 2 sports de la clé (`sport_not_in_plan`). La collecte respecte ces refus : attente demandée suspendue jusqu'à son terme, sport hors offre plus demandé de la journée ; `PINNFEED_SPORTS` doit reprendre les sports choisis dans le tableau de bord PinnFeed. |
| 07/12/2026 | PinnFeed branché (`cotes/pinnfeed.py`) : avec la clé `PINNFEED_KEY` sur le serveur, le prix Pinnacle de chaque marché principal du match est celui de PinnFeed quand il est plus frais que notre copie en cache (0 à 15 min) ; gratuit : 30 s de retard, 2 sports (football et basket par défaut), relus toutes les 3 min. Le pari garde `flux_pinnacle` (« pinnfeed » ou vide) pour mesurer l'effet (`bilan_joue --fraiche`, objectif : values fraîches par jour doublées). Règle de prise, de jeu, mise et alertes inchangées ; sans clé, rien ne change. |
| 07/12/2026 | Paris à moins d'une heure du match : pas de filtre de délai. En mises Kelly, « règle jouée ∩ < 1 h » ne relève pas le CLV (+5,1 % contre +7,3 % avant le 20/11, +2,1 % contre +1,9 % depuis) et divise le gain mensuel par 5 à 7 ; horizon de 36 h inchangé (docs/analyses-filtres/2026-12-07-moins-1h.md). |
| 08/12/2026 | Couverture : Matchbook lu aussi en basket, hockey et football américain (marchés dont le nom fixe la période ; observé quand il est seul) ; référence observée « Modèle » pour les demi-lignes de totaux et handicaps absentes chez toutes les références ; PinnFeed espace ses lectures sur le plafond de bande passante constaté (`pause_effective`) ; règlements rangés un fichier par site dans [docs/reglements/](docs/reglements/README.md), avec les questions encore ouvertes (OlyBet, Genybet, PMU actuel, Betclic jamais lus). |
| 08/12/2026 | Règlements lus et gardés en entier dans [docs/reglements/textes/](docs/reglements/textes/) : PMU du 01/12/2026, Unibet du 04/12/2026, Betclic FR v8.10, OlyBet. Effets : hockey PMU sans période écrite = prolongation et tirs au but inclus ; hockey Betclic = temps réglementaire par défaut (vainqueur à 2 issues : prolongation incluse) ; OlyBet hockey = temps réglementaire, basket = prolongation incluse (ses marchés « match » sont enfin comparés) ; PMU « Paiement anticipé » (20UP, 3UP) exclus, ils remplaçaient la Moneyline ; tennis PMU : le joueur qui abandonne après un set complet est perdant (plus remboursé). Football Unibet : toutes les cotes « match » sont en « 90 Mins », rien à changer. |
| 08/12/2026 | Règlement Winamax gardé en entier ([texte](docs/reglements/textes/winamax-2026-12-08.txt), [fiche](docs/reglements/winamax.md)). Un intitulé « prolongations incluses » l'emporte sur la règle des marchés avec nul (baseball 12.1.3 : 1N2 prolongations incluses, avant comparé au 1N2 des 9 manches) ; « prolongations non incluses » = temps réglementaire. 4e quart-temps Winamax sans prolongation ; `MT2?`/`QT4?` restent non comparés. |
| 08/12/2026 | Analyse complète ([synthèse](docs/analyses-filtres/2026-12-08-analyse-complete.md), [tables](docs/analyses-filtres/2026-12-08-analyse-complete-tables.md)) : aucun seuil d'écart seul ne gagne depuis le 20/11 (−1,2 % ± 1,2) ; les règles classées sur P1 + P2 ne prédisent pas P3. Signaux qui tiennent : prix Pinnacle de moins de 60 s et plusieurs sources. Règle inchangée ; **proposé** : prix Pinnacle ≤ 60 s au lieu de 120 s pour les paris à une source (CLV depuis le 20/11 +3,5 % ± 2,9 contre +1,8 %, 1,8 alerte par jour au lieu de 2,3). Betclic 10 %, Winamax 2 sources, écart 4 %, mise minimale 4 € confirmés. |
| 08/12/2026 | **Prix Pinnacle ≤ 60 s** (au lieu de 2 min) pour un pari d'une seule source (choix de l'utilisateur, [analyse complète](docs/analyses-filtres/2026-12-08-analyse-complete.md)). Volume ([analyse](docs/analyses-filtres/2026-12-08-volume.md)) : relâcher cote, écart, délai ou mise minimale ajoute des paris mais pas de gain attendu (+16 € par mois, Kelly ⅛) ; les cotes bloquées par l'âge du prix ont une CLV négative ; PinnFeed gratuit n'a donné aucun pari ; PinnFeed payant (49 $) au plus +21 € par mois attendus : pas pris. |
| 10/12/2026 | Accueil › Winamax à part : **bilan** de toutes les values Winamax de la règle de prise (jouées ou non), une mise fictive de 10 € par cote depuis le 26/11 (`cotes/winamax_suivi.py › resultat`). Réglées au cycle de règlement : statut du pari identique s'il existe, sinon scores lus et paris frères. Règle inchangée. |

Détail : [docs/analyses-filtres/](docs/analyses-filtres/).
