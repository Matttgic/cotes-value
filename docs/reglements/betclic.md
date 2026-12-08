# Betclic

Source : règlement des paris sportifs Betclic FR (Betclic Enterprises Limited), **v8.10 du 23/11/2026**, lu le
08/12/2026. Texte complet : [textes/betclic-fr-2026-11-23.txt](textes/betclic-fr-2026-11-23.txt) (sections
« BASKETBALL », « HOCKEY SUR GLACE », « FOOTBALL AMERICAIN », « BASEBALL / SOFTBALL », « TENNIS »). Le PDF
« BetclicCi » est celui de Betclic Côte d'Ivoire : il ne sert pas.

## Prolongations

| Sport | Règle (v8.10) | Code |
|---|---|---|
| Hockey | « L'intitulé du Pari définit la période de jeu. Par défaut en l'absence d'indication contraire, le pari est proposé sur le temps réglementaire du match soit 60 (soixante) minutes. Les prolongations et les séances de tirs au but ne sont pas prises en compte dans la validation des résultats, sauf indication contraire. » | `TEMPS_REG` (depuis le 08/12/2026 ; avant : `MATCH`, d'après l'appli) |
| Hockey, vainqueur | « Vainqueur du match » : « Il s'agit du résultat à la fin du match, incluant les prolongations éventuelles et tirs au but. » | `MATCH` (`PERIODE_VERIFIEE`) |
| Hockey, handicap | « Seuls les buts marqués dans le temps réglementaire sont pris en compte. Les prolongations éventuelles ne sont pas prises en compte, même pour les matchs de championnat américain. » Écart exact : « tous les paris seront annulés et remboursés ». | `TEMPS_REG` (±1,5 et plus : sans effet, `MATCH`) |
| Hockey, totaux | « Selon l'intitulé du pari, le pari sera valable soit uniquement sur le temps réglementaire, soit inclura les prolongations et les tirs au but (En cas de tirs au but, la séance de tirs au but compte pour un but supplémentaire). » Intitulés lus le 08/12/2026 : « (tps rég.) » ou « (prolong. & pen. inclus) », toujours écrits. | selon l'intitulé |
| Hockey, score exact, les deux marquent, marge | temps réglementaire, « hors prolongations éventuelles et séance de tirs au but » | `TEMPS_REG` |
| Hockey, 3e période | « Les paris sur la 3ème période n'incluent pas les Prolongations. » | `P3` |
| Basket | « Sauf indication contraire les résultats incluent les prolongations. » Vainqueur : « incluant les prolongations éventuelles » ; écart : « Les prolongations éventuelles sont prises en compte. » | `MATCH` |
| Basket, 2e mi-temps et 4e quart-temps | « Les paris sur les derniers quart-temps et les derniers mi-temps d'un match n'incluent pas les Prolongations. » | `MT2?`, `QT4?` : non comparés (Pinnacle compte la prolongation dans sa 2e mi-temps) |
| Football américain | « Tous les paris incluent les prolongations, à l'exception des paris « Mi-temps / Fin de match », des paris « Joueurs / Touchdown » dans le cadre des compétitions de la National Collegiate Athletic Association (NCAA) et de manière générale sauf indication contraire. » Résultat du match (3 issues) : « Les prolongations éventuelles ne sont pas prises en compte. » | `MATCH` ; 1N2 = `TEMPS_REG` |
| Baseball | « Sauf indication contraire les paris incluent les manches supplémentaires. » Résultat du match : « Les manches supplémentaires ne sont pas inclues ». | `MATCH` ; 1N2 = `TEMPS_REG` |

« L'équipe possède 3 buts d'avance ou gagne le match (temps règlementaire) » : marché à part (`AVANCE_OU_GAGNE`,
`cotes/direct/betclic.py`), jamais confondu avec le vainqueur.

## Lignes entières

Basket : « Les paris sur le nombre total de points (plus/moins) sont annulés si le score final du match est égal au
montant proposé et qu'aucune cote n'est proposée pour ce résultat. » Hockey, handicap : écart exact, « annulés et
remboursés ».

## Tennis

Abandon : « interrompu avant son terme suite à un abandon ou une disqualification, tous les paris sur le match seront
annulés (sauf » ceux déjà décidés). « Le tie-break est considéré comme un jeu, alors que les « super tie-breaks » et
« tie-breaks des champions » sont à la fois considérés comme un jeu et comme un set. »
