# NetBet

Source : règlement des paris sportifs et règles BetBuilder, netbet.fr, lus en entier le 05/10/2026.

| Sport | Règle | Code |
|---|---|---|
| Général | « Dans tous les sports qui adoptent un certain temps de jeu, le résultat qui fait foi est celui qui est établi après le temps de jeu normal (ou temps réglementaire) […]. Les prolongations ou séance de tirs au but n'auront aucune influence sur l'issue des paris sauf dans les cas contraires mentionnés sur le site. » | — |
| Hockey | Règle générale ; tirs au but : « France - Allemagne 2-2 à la fin des prolongations. La France remporte la séance de tirs aux buts. Le score final sera donc de 3-2 pour la France. Le nombre de buts marqués dans le match après prolongations et tirs aux buts sera de 5. » | `TEMPS_REG` sauf intitulé |
| Basket | Règle générale ; « En cas d'égalité sur le résultat d'un pari et si cette option n'a pas été proposée par NETBET, tous les paris seront considérés comme nuls. » Vérifié dans l'appli : « prolongations incluses » est écrit quand elles comptent | `MATCH` si l'intitulé le dit, sinon `TEMPS_REG` (non comparé : Pinnacle ne cote le basket que prolongation incluse) |
| Football américain | « les paris portent sur le résultat final prolongations incluses, sauf mention contraire dans l'intitulé du pari. » | `MATCH` |
| Tennis | « Si un match se termine par un Super Tie-Break, le match sera considéré comme ayant été joué en 3 sets. Tout Tie-Break ou Super Tie-Break sera considéré comme un jeu seulement dans le total de jeu du match. » Abandon : « seuls les paris dont le résultat est déjà définitivement acquis au moment de l'interruption seront validés […] » | `cotes/reglement.py` (nombre de sets remboursé) |

BetBuilder (prolongation incluse) : ne concerne que les paris BetBuilder, non simulés.

## À lire

- Basket et football américain : 2e mi-temps et 4e quart-temps (`MT2?`, `QT4?`).
- Pages de match : NetBet est lu sur ses pages de sport et de compétition (`cotes/direct/netbet.py`), pas match par
  match ; la lecture des pages de match n'a pas pu être écrite ni testée depuis la session Claude du 08/12/2026
  (lecture des sites de paris refusée).
