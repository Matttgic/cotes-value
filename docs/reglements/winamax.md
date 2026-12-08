# Winamax

Source : règlement des paris sportifs, <https://www.winamax.fr/cgu-paris-sportifs> (un PDF
`reglement-des-paris-sportifs-06_08_2024.pdf` est lié en bas de page, non lu).
- 05/10/2026 : lu en entier (citations de `docs/reglements.md`).
- 08/12/2026 : relu en entier par un outil de lecture (page de 303 623 caractères). Le PDF lié renvoie 403 depuis les
  serveurs de la session (CloudFront, hors de France) : à déposer si besoin.

## Prolongations

| Sport | Règle | Code |
|---|---|---|
| Hockey | « Les paris sur le hockey sur glace sont proposés par défaut sur la base du temps règlementaire. Dans certains cas, les prolongations sont comptabilisées : le cas échéant, Winamax le précisera dans l'intitulé ou l'aide du pari. » Tirs au but : « La victoire lors d'une séance de tirs au but est considérée comme un but supplémentaire marqué par l'équipe victorieuse. » | `TEMPS_REG` ; exceptions vérifiées sur le site et l'appli : « Nombre de buts » du match et vainqueur à 2 issues = prolongation incluse, totaux par équipe = temps réglementaire (`PERIODE_VERIFIEE`), handicap ±0,5 = prolongation incluse (`HANDICAP_DEMI_PROLONGATION`) |
| Basket | « Les paris sur le basket sont proposés sur la base du temps total du match (temps règlementaire et prolongations éventuelles). Dans certains cas, les prolongations ne sont pas comptabilisées : le cas échéant, Winamax le précisera dans l'intitulé ou l'aide du pari. » [résumé, 08/12] « Toute prolongation sera considérée comme l'équivalent d'un quart-temps. » (relu le 08/12/2026) Total de points, écart et total par équipe : prolongations incluses. | `MATCH` |
| Football américain | « sur la base du temps total du match (temps règlementaire et prolongations éventuelles) » ; « Le temps réglementaire est de 60 minutes, soit 4 quart-temps / périodes de 15 minutes chacune. » ; « La période de prolongation est considérée comme un quart-temps. » Vainqueur : « Le match nul n'est pas proposé étant donné la prise en compte des éventuelles prolongations à l'issue du match. » Résultat du match : « Ce type de pari détermine le vainqueur à l'issue du temps règlementaire. » Mi-temps/fin de match : « les éventuelles prolongations ne sont pas prises en compte. » Total de points : « Pour ce type de pari, les prolongations éventuelles sont prises en compte. » Écart de points : « Sur ce type de pari, les prolongations sont prises en compte. » Total de touchdowns et field goals : « les prolongations éventuelles ne sont pas prises en compte. » (lu le 08/12/2026) | `MATCH` (`REGLE_PAR_SPORT`) ; 1N2 = `TEMPS_REG` |
| Hockey, totaux, totaux par équipe, handicap | « (prolongations et tirs au but éventuels inclus ou non selon les précisions du pari) » (08/12/2026) | voir la ligne hockey |
| Football | « sur la base du temps règlementaire (temps additionnel inclus) » (08/12/2026) | `MATCH` = temps réglementaire |
| Baseball | « Les paris sur les matchs de baseball sont proposés par défaut avec les éventuelles manches supplémentaires. » (08/12/2026) | `MATCH` |
| Handball | « Toute prolongation sera considérée comme l'équivalent d'une mi-temps. » Vainqueur du match : « (prolongations et tirs au but éventuels inclus) ». (08/12/2026) | `MATCH` = temps réglementaire (football, handball, rugby) ; le vainqueur à 2 issues du handball n'est pas un marché comparé |

## Tennis

« Les éventuels tie-breaks joués au cours d'un match sont considérés comme un jeu. Les éventuels super tie-breaks joués
au cours d'un match sont considérés à la fois comme un jeu et comme un set. » Abandon : voir `docs/reglements.md`
(Garantie Abandon comprise).

## Annulation

« En cas d'annulation, un pari sera considéré comme gagnant avec une cote de 1,00 : les mises correspondantes seront donc
remboursées. » (08/12/2026)

## À lire

- Basket et football américain : la **2e mi-temps** et le **4e quart-temps** comptent-ils la prolongation ? Le texte du
  quart-temps dit seulement « Seuls les points marqués pendant le quart temps spécifié sont pris en compte pour déterminer
  le résultat » ; puisque la prolongation « est considérée comme un quart-temps », elle ne serait **pas** dans le 4e.
  Non tranché mot pour mot : `MT2?` et `QT4?` restent non comparés.
- Lignes entières et quarts de ligne : rien dans la page relue en entier le 08/12/2026.
