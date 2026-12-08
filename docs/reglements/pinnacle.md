# Pinnacle

Source : règles de paris, <https://www.pinnacle.com/en/future/betting-rules> : **non lu en entier** (le 08/12/2026, nom
de domaine refusé par le réseau de la session, puis lecture des sites de paris refusée).

Extrait obtenu par une recherche le 08/12/2026, sur une copie **ancienne** de la page (à vérifier sur la version
actuelle) : basket, « Bets on the Game and 2nd-Half periods include all overtimes played in their result. »

Dans le code : Pinnacle cote hockey, basket et football américain en deux versions (temps réglementaire et prolongation
incluse) ; la période vient de l'API (`cotes/pinnfeed.py`, `cotes/pinnacle.py`), pas d'une règle déduite.

## À lire

- 4e quart-temps (basket, football américain) : prolongation incluse ou non ? Avec la 2e mi-temps (prolongation
  incluse chez Pinnacle), c'est ce qui permettrait de comparer `MT2?`/`QT4?` chez les bookmakers dont la règle est lue.
- Hockey : périodes, tirs au but dans les totaux prolongation incluse.
