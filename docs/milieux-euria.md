# Milieux d'Euria : premier audit (29/11/2026)

Données : archive des milieux réglés (`donnees/euria_regles/2026-11.json`), matchs du 22 au 29/11/2026. Chiffres
refaits par `python etudes/milieux_euria.py --donnees CHEMIN` (`--tous` pour inclure les milieux hors value).

## Constat

- 12 275 milieux réglés, mais **203 matchs** seulement : environ 60 milieux par match, tous réglés sur le même score.
  Les écarts sont donc regroupés par match, et le bilan est aussi donné avec un milieu par match.
- En value : rendement **−11,1 %** pour +1,3 % attendus ; 2 563 milieux tombés pour 3 867 attendus. Avec un milieu par
  match : 135 matchs, −8,9 % pour +2,5 % attendus, 58 tombés pour 83 attendus, écart de −4,0 écarts-types. Pas de la
  malchance.
- 99 % des milieux reposaient sur une ligne absente chez la référence, estimée par la loi normale. Au basket, elle était
  trop étroite : les scores réels s'écartaient de la moyenne du modèle **1,55 fois** plus que prévu sur les handicaps
  (98 matchs) et **1,84 fois** sur les totaux (26 matchs). Le facteur était le même sur chaque moitié de la période
  (handicaps 1,56 puis 1,63 ; totaux 1,69 puis 1,86). La chance du milieu était surestimée d'environ 35 % : la value
  affichée venait surtout de cette erreur.
- Les milieux de plus de 10 résultats avec une cote sous 1,25 (échelles de lignes alternatives, souvent les deux paris
  chez le même bookmaker) : 60 % des milieux, **68 % des pertes**, 2 900 tombés pour 4 485 attendus.
- Juste : Poisson (totaux de buts du football), 54 tombés pour 56 attendus, mais aucun milieu en value (−4 %). Deux
  lignes chez la référence : trop peu (82 milieux, 26 matchs).
- Aucun autre critère ne rend rentable : espérance plus haute, bookmakers, plus petite cote, avance sur le match, durée
  d'affichage, NBA ou non. Pires : basket hors NBA (48 % des milieux attendus), détectés 6 à 12 h avant le match
  (48 %), Unibet / Winamax (26 %).
- Écart-type corrigé (facteur appris sur la première moitié, testé sur la seconde) : les milieux restés en value
  perdent encore (−11,7 %, 8 matchs : trop peu pour conclure).

## Règles appliquées (cotes/euria.py)

1. `FACTEUR_SIGMA` : écart-type de la loi normale × 1,6 pour les handicaps du basket, × 1,8 pour les totaux. Autres
   sports : pas assez de matchs pour le mesurer.
2. `MODELES_FIABLES` : en value seulement avec les deux lignes chez la référence ou Poisson. Les milieux de la loi
   normale restent suivis (réglés, archivés, onglet Stats) pour vérifier la loi corrigée.
3. `LARGEUR_MAX` / `COTE_MIN_LARGE` : milieu de plus de 10 résultats avec une cote sous 1,25 écarté (plus suivi).
4. Archive : chance de chaque côté (`p_dessous`, `p_dessus`), modèle (`modele` : pinnacle, poisson, normale), moyenne
   et écart-type de la loi normale (`mu`, `sigma`, déjà corrigé), nombre de lignes de la référence (`lignes_connues`).
   Colonne `modele` dans `euria-stats.json` (déduite pour les milieux d'avant).

## Sources ajoutées (29/11, soir)

1. **Autres références** : quand Pinnacle n'a pas une ligne, sa chance est prise chez Matchbook, Smarkets, Betfair ou
   Polymarket (modèle `autre_reference`, en value), à condition qu'au moins une ligne soit commune et que les deux
   références s'y accordent à 3 points de pourcentage près (`TOLERANCE_REFERENCES`), lue depuis moins de 10 min.
   Volume non mesuré : les lignes des bourses ne sont pas archivées depuis le 14/11 (ce jour-là : Matchbook sur 703
   marchés handicap ou total, Smarkets sur 491, Pinnacle sur 10 506).
2. **Paris joueurs** (Winamax, Unibet ; référence Pinnacle) : même recherche, par joueur et statistique. Au 29/11,
   Pinnacle n'a qu'une ligne par joueur et statistique dans 97 % des cas : les milieux joueurs en value (deux lignes
   chez la référence) seront rares. Ligne absente estimée par Poisson pour les passes et rebonds du basket, les passes
   et points du hockey (dispersion 0,9 à 1,1 sur les paris fictifs réglés ; 1,45 pour les points du basket, pas
   estimés) : modèle `poisson_joueur`, suivi, pas en value. Règlement : feuille de match ESPN, comme les paris joueurs
   fictifs (`props_papier.regler`).

## Bookmakers à ajouter (sonde du 29-30/11, `scripts/sonde_bookmakers.py`, depuis GitHub Actions)

| Site | Réponse | Suite |
|---|---|---|
| Vbet | page et WebSocket BetConstruct (`wss://swarm-2.vbet.fr`, site 277) : 18 matchs de basket, 289 marchés handicap ou total | **lu depuis le 30/11** (`cotes/direct/vbet.py`) pour les données seulement : pas de compte, ses milieux sont suivis (Stats) mais jamais en value (`NON_JOUES`), ni dans les surebets, les conversions de freebets ou les paris (`comparaison.SANS_PARIS`) |
| bet365 | 200 le 29/11, 403 Cloudflare (anti-robot) le 30/11 | instable, application propre : pas de lecteur |
| Parions Sport en ligne, ZEbet | redirigés vers unibet.fr | déjà lus (Unibet) |
| Bwin | redirigé vers help.bwin.fr/closed | fermé |
| Betsson, Genybet | 403 (IP non française) | non lus |
| Feelingbet | connexion coupée | non lu |
| PokerStars | redirigé vers foxsports.com | adresse à revoir |

Règlement de Vbet lu le 30/11 (docs/reglements.md) : basket prolongations incluses, hockey temps réglementaire ;
ses marchés de basket et de hockey sont comparés depuis.

## Suite

- Juger un milieu par match : il en faut environ **450** pour voir un avantage de +3 % (écart-type de 32 € pour 100 €
  par match, à deux écarts-types).
- Relancer l'étude quand la loi corrigée aura une centaine de matchs réglés : « facteur_sigma_restant » doit être
  proche de 1. Si c'est le cas, et seulement alors, la loi normale peut revenir dans `MODELES_FIABLES`.

---

# Deuxième audit et stratégie milieux (04/12/2026)

Données : 17 807 milieux réglés sur 398 matchs (17/11 → 04/12/2026), dont **874 milieux (147 matchs)** depuis la
refonte du 29/11.

## Constats majeurs

1. **Deux bugs sur la loi normale (`cotes/euria.py`)** :
   - **Mélange de deux sigmas incompatibles** : `FACTEUR_SIGMA` (×1,6 / ×1,8) n'était appliqué qu'à la jambe estimée,
     tandis que l'autre jambe gardait la probabilité brute de Pinnacle. Dans les queues, `p1 + p2 − 1` inventait 5× à
     8× trop de probabilité (361/383 milieux basket post-29/11 gonflés de plus de 50 % : 37,6 attendus sur HANDICAP
     pour 15,9 réels attendus et 14 tombés). Au centre, ×1,6/×1,8 écrasait `p_milieu` de 22 à 44 %, faisant disparaître
     les vrais milieux +EV sous −2 %.
   - **`FACTEUR_SIGMA` faux pour la NBA + *winner's curse* à 2 lignes** : sur la NBA post-29/11, le `sigma` brut colle
     déjà aux scores réels (`z_sd = 0,94` sur 59 matchs HANDICAP, `0,97` sur 39 matchs TOTAL ; `1,00–1,07` en NFL).
     En revanche, l'ajustement `x(z)` sur 2 lignes seulement produisait un biais d'atténuation (`σ = 6,1` en NBA ou
     `6,6` en Top 14), créant de faux milieux +EV. Recalculée avec un `sigma` brut cohérent, la loi normale post-29/11
     est calibrée (12 tombés / 13,8 attendus ; sur `EV > 0` : 5 / 5,3, ROI +3,8 %).
2. **Modèles exacts (1 par match)** :
   - `pinnacle` (2 lignes chez la référence) `EV > 0` : **+15,2 %** sur 13 matchs (7 tombés / 4,4 attendus ; +17,1 %
     hors OlyBet ; +23,2 % avec `ref = Pinnacle` seul). Volume faible (~0,7 match/j) et 0 alerte envoyée à 2 %.
   - `poisson` Football `TOTAL` : parfaitement calibré (45 tombés / 44,8 attendus sur 55 matchs). **Hockey `TOTAL`** :
     non calibré (1 / 2,5, −16,3 % — cage vide / prolongations).
   - `autre_reference` (38/42 = Pinnacle + Polymarket) : −11,4 % (9 / 12,7 attendus). Polymarket bruité sur alt lines.
3. **Sensibilité au coût hors milieu** : une erreur relative de 10 % sur `p_milieu` coûte `0,10 × |hors_100|` (−0,60 €
   à `hors = −4 €` contre −3,82 € à `hors = −35 €`).

## Règles appliquées le 04/12/2026 (`cotes/euria.py`, `cotes/alertes/promos.py`, `cotes/pipeline/analyse.py`)

1. **Loi normale réparée (toujours en observation, hors `MODELES_FIABLES`)** : `FACTEUR_SIGMA` retiré, régression
   `z(x)` sur au moins `LIGNES_NORMALE_MIN = 5` lignes, plancher physique `SIGMA_MIN`, et différence cohérente
   `p_milieu = S(bas) − S(haut)` sur la même courbe.
2. **Filtres de jeu Phase A (`en_value`)** :
   - Modèles fiables : `pinnacle` (2 lignes), `poisson` sur Football `TOTAL` uniquement (hockey retiré de `POISSON`,
     `TOTAL_DOM/EXT` en observation), `autre_reference` hors Polymarket (`REFERENCES_FIABLES`).
   - Bookmakers jouables : hors Vbet et hors OlyBet (`BOOKS_EXCLUS_JEU`).
   - Qualité : `esperance_100 ≥ +0,5 €`, `hors_100 ≥ −20 €`, `min(cotes) ≥ 1,35`.
3. **Alertes & mise Kelly (`promos.py`)** : seuil d'alerte ramené de 2 % à **1 %**, **1 seule alerte par match**
   (meilleure EV), mise **¼ Kelly milieu** plafonnée à **10 % de la bankroll** et **1,5 % de risque hors milieu**.
4. **Milieux dynamiques (`milieux_dynamiques`)** : détection sur les paris `HANDICAP`/`TOTAL` déjà pris et à venir
   de couvertures chez un autre bookmaker créant un **milieu garanti** (`hors_100 ≥ 0`, freeroll) ou une couverture
   peu chère et +EV (`hors_100 ≥ −12 €`, `EV ≥ +1 %`, marge couverture ≤ 3 %), publiés dans `euria.json` et alertés
   sous la case `milieux`.

