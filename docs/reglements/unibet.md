# Unibet

Source : règlement des paris sportifs FDJ Online (Unibet est dans le groupe FDJ United), applicable au 29/09/2026, PDF lu
en entier le 05/10/2026.

| Sport | Règle | Code |
|---|---|---|
| Général | « A défaut d'être précisée, la période à prendre en compte est le temps réglementaire. » ; face-à-face et handicaps : « pour certains sports, il sera tenu compte des éventuelles prolongations » | — |
| Hockey | Vérifié dans l'appli : « temps réglementaire » est écrit dans l'intitulé quand il s'applique ; totaux par équipe = temps réglementaire ; total du match constaté sur le temps réglementaire (3 476 cotes, 5-6/10/2026) | `MATCH` sauf intitulé ; `PERIODE_VERIFIEE`, `PERIODE_CONSTATEE` |
| Basket | Vérifié dans l'appli : idem ; « Face à Face Handicap Points », rangé sous « Temps réglementaire », compte la prolongation (confirmé le 22/11/2026) | `MATCH` ; `PERIODE_FORCEE` |
| Tennis | Abandon : « tous les paris, portant sur une période de jeu (point, jeu, set) totalement terminée et/ou si la valeur seuil proposée dans le pari est atteinte ou dépassée au moment de l'abandon ou de la disqualification, sont promulgués » | `cotes/reglement.py` |

## À lire

- Basket et football américain : 2e mi-temps et 4e quart-temps (`MT2?`, `QT4?`).
- Relire le PDF à chaque nouvelle version (date d'application en première page).
