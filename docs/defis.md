# Défis et missions (page Défis)

But : remplir les défis des bookmakers (freebets à gagner) avec le pari le moins cher, choisi d'après la cote juste.
Code : `cotes/defis.py` (lecture, réserve de paris, publication), `web/defis.js` (conseil, formulaire), tests :
`tests/test_defis.py`.

## Ce qui est lu

| Bookmaker | Accès (relevé du 30/11/2026, serveur hors de France) | Sur la page |
|---|---|---|
| Unibet | https://www.unibet.fr/promotions/defi : 200, défis dans l'état « serverApp-state » (`PromoChallenge`) | lus toutes les 30 min |
| Winamax | 403 (CloudFront) | saisis à la main |
| Betclic | 403 (Akamai) | saisis à la main |
| PMU | www.pmu.fr/sport/ : application Next.js vide côté serveur (défis chargés après coup ; `defis.pmu.fr`, CMS Prismic dans sa configuration) | saisis à la main |

`Actions › Sonde défis` (`scripts/sonde_defis.py`) note ce que ces adresses renvoient depuis GitHub, pour écrire les
lecteurs qui manquent. Les missions personnelles (liées au compte) ne sont jamais publiques : saisie à la main.

## Le conseil

Réserve : à chaque cycle, par bookmaker (Winamax, Betclic, Unibet, PMU), les cotes qui ont une cote juste (mêmes
garde-fous que les surebets : lue depuis moins de 10 min, match pas commencé, intitulé contrôlé), jusqu'à 12 % sous la
cote juste, 2 500 au plus. Pour un défi, les paris qui remplissent ses conditions (simple ou combiné, sélections,
cote par sélection et totale, sport, compétition, marché, matchs avant la fin du défi ; « simple ou combiné » : les deux
comparés), puis :

    espérance = mise × (cote × p − 1) + récompense × taux × P(récompense)

- combiné : matchs différents, cote et `p` multipliées ;
- P(récompense) : `p` (défi gagnant), 1 (pari placé), 1 − `p` (remboursé si perdant) ;
- taux : conversion d'un freebet chez ce bookmaker, médiane des meilleures conversions du cycle (page Euria ; 0,52 à
  0,57 le 30/11), 0,50 sans mesure ; 1 pour une récompense en argent.

Le meilleur pari et deux autres choix sont affichés. Une cote minimale sans précision (Unibet `minimalOdd`) est
exigée de chaque sélection : le pari reste valable. Pas de conseil pour les marchés joueurs, le score exact et le
live (pas de cote juste).

## Limites

- Les cotes bougent entre le relevé et le pari : vérifier avant de miser.
- Compétitions reconnues par leur nom (Ligue 1, Premier League, LaLiga, Serie A, Bundesliga, coupes d'Europe, NBA,
  NHL…) : « Premier League » peut aussi désigner un autre pays ; la compétition est affichée sur chaque sélection.
- Règlement du défi à lire : cotes boostées, cashout, paris en freebet souvent exclus, inscription parfois requise.
- Défis saisis gardés dans le navigateur seulement.
