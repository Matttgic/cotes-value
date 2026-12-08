# Règlements des bookmakers français : ce que le code applique

Lus le 05/10/2026 ; PMU, Unibet, Betclic et OlyBet lus (ou relus) le 08/12/2026. Pour chaque bookmaker : la
règle officielle, ce que le code en fait, et ce qui reste à
vérifier. Le code concerné est dans `cotes/pulsescore.py` (`REGLE_PAR_DEFAUT`, `PERIODE_VERIFIEE`,
`periode_match`) pour la comparaison, et dans `cotes/reglement.py` (`scores_par_periode`, `_regler_abandon`)
pour le règlement.

Un fichier par site, avec les questions encore ouvertes : [`docs/reglements/`](reglements/README.md) (08/12/2026).

Principe : quand on ne sait pas si une prolongation compte, le marché **n'est pas comparé** (période
`MATCH?`). On préfère rater une erreur de cote que parier sur un marché différent de celui de la référence.

## Sources

| Bookmaker | Document | Accès |
|---|---|---|
| Winamax | Règlement des paris sportifs, <https://www.winamax.fr/cgu-paris-sportifs> | Lu en entier ; texte entier gardé le 08/12/2026 ([reglements/textes/winamax-2026-12-08.txt](reglements/textes/winamax-2026-12-08.txt)) |
| Unibet | Règlement FDJ Online Gaming and Betting France, applicable au 04/12/2026 | Lu en entier (PDF déposé, 08/12/2026 ; [texte](reglements/textes/unibet-2026-12-04.txt)) |
| NetBet | Règlement des paris sportifs et règles BetBuilder, netbet.fr | Lu en entier |
| PMU | Règlement PMU des Paris en Ligne du 01/12/2026 | Lu en entier (PDF, 08/12/2026 ; [texte](reglements/textes/pmu-2026-12-01.txt)) |
| Vbet | Règlement général des paris sportifs, <https://www.vbet.fr/reglement-general-des-paris-sportifs-proposes> | Sections basket, hockey, football américain lues le 30/11/2026 (depuis GitHub Actions) |
| Betclic | Règlement des paris sportifs Betclic FR v8.10 du 23/11/2026 | Lu en entier (PDF, 08/12/2026 ; [texte](reglements/textes/betclic-fr-2026-11-23.txt)) |

## Prolongations : hockey, basket, football américain, baseball

Pinnacle cote ces sports dans deux versions : temps réglementaire et prolongation incluse. Il faut donc
savoir laquelle le bookmaker français propose.

Au football, au handball et au rugby, tous les bookmakers règlent sur le temps réglementaire, comme
Pinnacle : pas de différence.

Les marchés où le nul existe (1N2, double chance, remboursé si nul, handicap à 3 issues, mi-temps/fin de
match) portent toujours sur le temps réglementaire.

### Hockey sur glace

| Bookmaker | Règle officielle | Dans le code |
|---|---|---|
| Winamax | « Les paris sur le hockey sur glace sont proposés par défaut sur la base du temps règlementaire. Dans certains cas, les prolongations sont comptabilisées : le cas échéant, Winamax le précisera dans l'intitulé ou l'aide du pari. » | Temps réglementaire par défaut. **Exception** : « Nombre de buts » du match et vainqueur à 2 issues = prolongation incluse ; totaux par équipe = temps réglementaire seulement (vérifié sur le site et dans l'appli) |
| Unibet | « A défaut d'être précisée, la période à prendre en compte est le temps réglementaire. » ; pour les face-à-face et handicaps, « pour certains sports, il sera tenu compte des éventuelles prolongations ». **Vérifié dans l'appli** : « temps réglementaire » est écrit dans l'intitulé quand il s'applique | Temps réglementaire si l'intitulé le dit, sinon prolongation incluse. **Exception** : totaux par équipe = temps réglementaire seulement (vérifié dans l'appli) |
| NetBet | « Dans tous les sports qui adoptent un certain temps de jeu, le résultat qui fait foi est celui qui est établi après le temps de jeu normal (ou temps réglementaire) […]. Les prolongations ou séance de tirs au but n'auront aucune influence sur l'issue des paris sauf dans les cas contraires mentionnés sur le site. » | Temps réglementaire, sauf libellé contraire. (Les règles BetBuilder, prolongation incluse, ne concernent que les paris BetBuilder, qu'on ne simule pas) |
| PMU | Règlement du 01/12/2026 : les offres « qui ne font pas référence à une période spécifique (ex. tiers-temps 1, temps réglementaire, etc.) incluront également les résultats issus d'éventuelles prolongations et tirs au but » ; le vainqueur en prolongation n'est crédité que d'un but | Prolongation et tirs au but inclus sauf période écrite (08/12/2026) |
| Vbet | « Sauf indication contraire, tous les paris sur le hockey sur glace sont établis sur la base du temps réglementaire, soit une durée de match de 60 minutes […] mais excluant les prolongations ou la séance de tirs aux buts. » | Temps réglementaire |
| Betclic | Règlement v8.10 : « Par défaut en l'absence d'indication contraire, le pari est proposé sur le temps réglementaire du match soit 60 (soixante) minutes. » Vainqueur du match : « incluant les prolongations éventuelles et tirs au but ». Handicap : temps réglementaire « même pour les matchs de championnat américain » | Temps réglementaire sauf intitulé (08/12/2026 ; avant : prolongation incluse) ; vainqueur à 2 issues : prolongation incluse |

**Handicaps à ±1,5, ±2,5…** : la prolongation (but en or) ou les tirs au but partent d'une égalité et
donnent toujours 1 but d'écart. Un handicap -1,5 est donc perdu et un +1,5 gagné avec ou sans
prolongation : ces handicaps sont comparés à Pinnacle chez tous les bookmakers. Les handicaps à ±0,5 ou
±1, eux, changent avec la prolongation et suivent la règle du bookmaker.

**Tirs au but** (Winamax, NetBet, PMU) : le vainqueur de la séance reçoit un but de plus. Exemple NetBet :
« France - Allemagne 2-2 à la fin des prolongations. La France remporte la séance de tirs aux buts. Le
score final sera donc de 3-2 pour la France. Le nombre de buts marqués dans le match après prolongations et
tirs aux buts sera de 5. » Winamax : « La victoire lors d'une séance de tirs au but est considérée comme un
but supplémentaire marqué par l'équipe victorieuse. » C'est aussi la règle de Pinnacle. Le code compte ce
but pour tous les marchés « prolongation incluse ».

### Basket

| Bookmaker | Règle officielle | Dans le code |
|---|---|---|
| Winamax | « Les paris sur le basket sont proposés sur la base du temps total du match (temps règlementaire et prolongations éventuelles). Dans certains cas, les prolongations ne sont pas comptabilisées : le cas échéant, Winamax le précisera dans l'intitulé ou l'aide du pari. » | Prolongation incluse, sauf libellé contraire |
| Unibet | Temps réglementaire à défaut de précision (règle générale ci-dessus). Pour les « face à face », « pour certains sports, il sera tenu compte des éventuelles prolongations ». **Vérifié dans l'appli** : « temps réglementaire » est écrit dans l'intitulé quand il s'applique | Temps réglementaire si l'intitulé le dit (non comparé : Pinnacle ne cote le basket que prolongation incluse), sinon prolongation incluse |
| NetBet | Temps réglementaire (règle générale 4.2) ; « En cas d'égalité sur le résultat d'un pari et si cette option n'a pas été proposée par NETBET, tous les paris seront considérés comme nuls. » **Vérifié dans l'appli** : « prolongations incluses » est écrit dans l'intitulé quand elles comptent | Prolongation incluse si l'intitulé le dit (comparé), sinon temps réglementaire (non comparé) |
| PMU | « les prolongations pour départager les équipes en cas d'égalité à la fin du temps réglementaire comptent pour toutes les offres de paris portant sur le match » (règlement du 01/12/2026) | Prolongation incluse |
| Vbet | « Sauf indication contraire, les prolongations sont prises en compte dans le calcul des résultats. » (sauf matchs aller-retour à score cumulé : temps réglementaire) | Prolongation incluse |
| Betclic | « Sauf indication contraire les résultats incluent les prolongations. » (v8.10) | Prolongation incluse |

Deuxième mi-temps et 4e quart-temps : PMU, Betclic, Unibet et OlyBet n'y comptent pas la prolongation ; Pinnacle la
compte dans sa 2e mi-temps. Ces marchés ne sont pas comparés.

### Football américain et baseball

Prolongation (manches supplémentaires au baseball) incluse **chez tous les bookmakers** : vérifié dans les
applis. NetBet l'écrit aussi dans son règlement : « les paris portent sur le résultat final prolongations
incluses, sauf mention contraire dans l'intitulé du pari. » Dans le code : prolongation incluse, sauf
« temps réglementaire » dans l'intitulé ; le 1N2 (avec nul) reste sur le temps réglementaire.

## Tennis

### Tie-break et super tie-break

| Bookmaker | Règle officielle |
|---|---|
| Winamax | « Les éventuels tie-breaks joués au cours d'un match sont considérés comme un jeu. Les éventuels super tie-breaks joués au cours d'un match sont considérés à la fois comme un jeu et comme un set. » |
| NetBet | « Si un match se termine par un Super Tie-Break, le match sera considéré comme ayant été joué en 3 sets. Tout Tie-Break ou Super Tie-Break sera considéré comme un jeu seulement dans le total de jeu du match. » |
| PMU | « un jeu décisif (tie-break) est considéré comme un jeu, quel que soit le nombre de points nécessaires pour gagner ou quel que soit le format du tie-break. » « Tie-break de match » : « considéré comme un set à part entière, ainsi que comme un jeu pour les offres impliquant le total de jeux du match » (01/12/2026) |

Dans le code : un dernier set à 10 points ou plus est un super tie-break, compté comme 1 jeu et 1 set.

### Abandon

| Bookmaker | Règle officielle |
|---|---|
| Winamax | « Sauf mention contraire, tous les paris concernant une phase de jeu en cours au moment de l'abandon ou la disqualification (notamment le vainqueur du match, le score du match en sets...) sont annulés. Ainsi, les paris sur le nombre de jeux […] seront annulés si la valeur seuil proposée par Winamax n'est pas dépassée au moment de l'abandon […]. Par exception, les paris sur le nombre de sets […] sont validés dès lors que le résultat est sûr d'être atteint à la fin d'un set. » |
| Unibet | « tous les paris, portant sur une période de jeu (point, jeu, set) totalement terminée et/ou si la valeur seuil proposée dans le pari est atteinte ou dépassée au moment de l'abandon ou de la disqualification, sont promulgués » |
| NetBet | « seuls les paris dont le résultat est déjà définitivement acquis au moment de l'interruption seront validés […]. Par exemple, pour un pari sur le nombre total de sets (plus ou moins 2.5 sets) : si un joueur abandonne au cours du troisième set, le pari sera annulé (remboursé) » |
| PMU | Vainqueur du match : « Le joueur qui abandonne ou est disqualifié sera considéré comme perdant » si au moins un set a été joué en entier ; avant, remboursé (01/12/2026 ; dans le code depuis le 08/12/2026). Totaux et handicaps : réglés si le résultat est déjà acquis. |

**Garantie Abandon Winamax** (annoncée par @WinamaxSport le 3/1/2026 ; conditions officielles non relues ici) :
simples ATP/WTA, pari « vainqueur » avant-match ; abandon après le 1er set, le pari sur le joueur qui reste est
payé, celui sur le joueur qui abandonne remboursé ; abandon pendant le 1er set, pari annulé. Challengers, doubles
et Cashout exclus.

Dans le code (`_regler_abandon`) :
- Winamax, vainqueur du match, au moins un set terminé et vainqueur connu : gagné pour le joueur qui reste,
  remboursé pour l'autre. Le vainqueur vient d'ESPN (`winner`, simples ATP/WTA seulement : `abandon_vainqueur`
  dans `cotes/resultats.py`, `VAINQUEUR_ABANDON` dans les scores). Sans ESPN (Challenger, ITF, double), remboursé ;
- vainqueur du match (autres bookmakers), handicaps, score exact : remboursés ;
- sets terminés (vainqueur du 1er set…) : maintenus ;
- totaux de jeux : gagnés ou perdus si le seuil est déjà dépassé, sinon remboursés ;
- nombre total de sets : réglé sur « sets terminés + 1 » quand c'est certain, sauf chez NetBet, où il est
  remboursé.

### Forfait avant le match

Un joueur qui déclare forfait avant le premier point : le match n'a pas eu lieu, tous les paris sont remboursés
(Winamax, Unibet, NetBet, PMU). Flashscore l'indique (code 5 ou 9, aucun score, « X - forfait. »). Dans le code, un
enregistrement « annulé » (`cotes/flashscore.py`) rembourse tous les paris du match (`cotes/reglement.py`), deux
heures après l'heure prévue, avec Flashscore seul. Le match peut avoir été avancé ou reculé : jusqu'à 36 h d'écart,
si les deux noms se ressemblent à 0,85 au moins. Un abandon en cours de match (code 8) suit les règles d'abandon
ci-dessus, même quand le détail des sets contredit le score.

## Vérifications faites dans les applis

Betclic, PMU, Unibet (hockey et basket), NetBet (basket), sports US (tous) et Winamax (totaux et handicaps au hockey) : vérifiés par l'utilisateur,
reportés dans les tableaux ci-dessus. Toute nouvelle vérification se traduit par une ligne dans
`REGLE_PAR_DEFAUT` ou `PERIODE_VERIFIEE` (`cotes/pulsescore.py`).
