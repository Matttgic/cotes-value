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
