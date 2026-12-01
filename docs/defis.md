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

Autres sources essayées le 30/11/2026 (sonde lancée depuis GitHub, recherche web) :

| Piste | Résultat |
|---|---|
| Pages d'opérations Winamax (`/europe-affiche`, `/challenge-man-of-mymatch`, `/semaine-des-grilles`) | 200 depuis GitHub, titre et conditions lisibles ; « l'Europe à l'affiche » : freebets sur les buteurs (jusqu'à 50 € par soir), marché sans cote juste |
| Plan du site Winamax (`sitemap.xml`) | 23 765 pages, ni datées ni rangées par date ; 1 861 pages d'opérations par mots-clés, surtout anciennes ou poker : rien ne dit lesquelles sont en cours |
| Page promotions Winamax (`/paris-sportifs/promotions`) | 200, application vide côté serveur ; aucune adresse d'API de promotions dans ses scripts |
| Betclic (`/promotions`, `/missions`, `/promotions/mission-us-ch6988`) | 403 partout, depuis GitHub aussi |
| Fil X de Betclic (« chaque jour un nouveau défi ») | widget public : 429 (trop de demandes), ici et depuis GitHub |
| PMU : CMS Prismic public (`pmu-pump.cdn.prismic.io`) | lisible, mais seulement turf, poker et FAQ |
| PMU : `/sport/bonus-promotions/`, `parisportif.pmu.fr/promotions` | application vide ; redirection vers une page 404 |
| PMU : offres « untargeted-offers » | API du compte client (connect.awl.pmu.fr) : non sondée |
| Sites spécialisés (goal.com, comparateurs) | offres de bienvenue seulement, rien de daté sur les défis des clients |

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

Conditions scannées (`dfScanner`) : chaque ligne « Libellé : valeur » de la description et chaque puce du règlement
est classée et affichée sur la carte : ✓ appliquée (mise, cote minimale ou maximale, par sélection ou totale, nombre de
sélections, type, moment, sport, compétition, marché, matchs éligibles et leurs dates, résultat du pari, « paris réglés
avant » : match fini avant la limite), ℹ information (freebets, cashout, cotes boostées, un pari par match, versement…),
? non comprise : alerte « à lire » sur la carte. Priorité : champs du bookmaker, puis lignes scannées, puis texte libre.
Sport lu du plus sûr au moins sûr (conditions, support, objectif, titre, conditions, description) ; titre contradictoire :
pas de conseil. Promo sans condition de pari (tirage au sort) : rien à jouer.

Le meilleur pari et deux autres choix sont affichés. Une cote minimale sans précision (Unibet `minimalOdd`) est
exigée de chaque sélection : le pari reste valable. Pas de conseil pour les marchés joueurs, le score exact et le
live (pas de cote juste).

## Limites

- Les cotes bougent entre le relevé et le pari : vérifier avant de miser.
- Compétitions reconnues par leur nom (Ligue 1, Premier League, LaLiga, Serie A, Bundesliga, coupes d'Europe, NBA,
  NHL…) : « Premier League » peut aussi désigner un autre pays ; la compétition est affichée sur chaque sélection.
- Règlement du défi à lire : cotes boostées, cashout, paris en freebet souvent exclus, inscription parfois requise.
- Défis saisis gardés dans le navigateur seulement.
