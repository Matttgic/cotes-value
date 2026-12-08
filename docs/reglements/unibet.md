# Unibet

Source : règlement pour l'offre de paris sportifs de FDJ Online Gaming and Betting France (Unibet), **applicable à
compter du 04/12/2026**, PDF déposé par l'utilisateur, lu le 08/12/2026. Texte complet :
[textes/unibet-2026-12-04.txt](textes/unibet-2026-12-04.txt) (art. 4.2 : périodes ; 2.3.1.40 et 2.3.1.41 : face à
face et handicaps). Version précédente lue : 29/09/2026 (05/10/2026).

## Périodes (art. 4.2)

- « Pour un pari portant sur le temps règlementaire, celui à la fin du temps réglementaire incluant les éventuels arrêts
  de jeu ou temps additionnels accordés par l'instance d'arbitrage, mais n'incluant pas les éventuelles prolongations ou
  séance de tirs au but. »
- « Pour un pari Football portant sur la période « match », celui à la fin du temps réglementaire incluant les éventuels
  arrêts de jeu ou temps additionnels accordés par l'instance d'arbitrage et incluant les éventuelles prolongations et
  séances de tirs au but ». Idem rugby et hockey sur glace.
- « Pour un pari Football portant sur la période « 90mn », celui à la fin de la période « 90mn » […] mais n'incluant pas
  les éventuelles prolongations ou séance de tirs au but. » Idem rugby « 80mn ».
- Basket, mi-temps : « du 3ème quart-temps à la fin du quatrième quart-temps, pour la 2ème mi-temps ».

Football, vérifié le 08/12/2026 sur 6 881 cotes « match » : toutes sont en « 90 Mins » (aucune période « match »
collectée), donc `MATCH` = temps réglementaire est juste. Une ligne de football Unibet sur la période « match »
(prolongations incluses) ne doit **pas** être comparée au 1N2 ; à surveiller si elle apparaît.

| Sport | Règle | Code |
|---|---|---|
| Hockey | Période « match » : prolongations et tirs au but inclus (art. 4.2). Vérifié dans l'appli : « temps réglementaire » est écrit dans l'intitulé quand il s'applique ; totaux par équipe = temps réglementaire ; total du match constaté sur le temps réglementaire (3 476 cotes, 5-6/10/2026) | `MATCH` sauf intitulé ; `PERIODE_VERIFIEE`, `PERIODE_CONSTATEE` |
| Basket | Vérifié dans l'appli : idem ; « Face à Face Handicap Points », rangé sous « Temps réglementaire », compte la prolongation (confirmé le 22/11/2026) | `MATCH` ; `PERIODE_FORCEE` |
| Basket, 2e mi-temps | Q3 + Q4 (définition des périodes, p. 4), sans la prolongation | `MT2?` : non comparé (Pinnacle compte la prolongation) |
| Tennis | Abandon : « tous les paris, portant sur une période de jeu (point, jeu, set) totalement terminée et/ou si la valeur seuil proposée dans le pari est atteinte ou dépassée au moment de l'abandon ou de la disqualification, sont promulgués » | `cotes/reglement.py` |

## À lire

- 4e quart-temps du basket et 2e mi-temps du football américain : prolongation incluse ou non, pas écrit mot pour mot.
- Relire le PDF à chaque nouvelle version (date d'application en première page).
