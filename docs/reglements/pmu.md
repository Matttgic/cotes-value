# PMU

Source : règlement des paris sportifs, **version du 05/07/2022** (PDF lu le 05/10/2026). PMU a changé de plateforme
depuis : règlement actuel **à lire**.

| Sport | Règle (2022) | Code |
|---|---|---|
| Hockey | Prolongation incluse en NHL et AHL, temps réglementaire ailleurs. Vérifié dans l'appli : « Prol. et t.a.b. inc. » est écrit quand la prolongation compte | `TEMPS_REG`, sauf « Prol. et t.a.b. inc. » |
| Basket | « tous les paris […] sont sur la base du temps réglementaire de 40 minutes […] ainsi que des prolongations le cas échéant » (idem 48 minutes en NBA) | `MATCH` |
| Tennis | « un jeu décisif (tie-break) est considéré comme un jeu. Dans l'éventualité d'un jeu décisif pour le gain de la partie (super tie-break), cela sera considéré comme un set à part entière. » Abandon : « Si un match ayant débuté ne va pas à son terme ou s'il se termine sur un abandon ou une disqualification d'un joueur, les paris seront annulés, sauf si leur résultat est déjà entériné sans équivoque […]. » | `cotes/reglement.py` |

## À lire

- Règlement actuel (après le changement de plateforme) : tout ce qui précède est à confirmer.
- Basket et football américain : 2e mi-temps et 4e quart-temps (`MT2?`, `QT4?`).
