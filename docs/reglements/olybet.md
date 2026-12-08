# OlyBet

Source : « Règlement des paris sportifs » OlyBet (PDF du site), texte collé par l'utilisateur le 08/12/2026. Texte
complet : [textes/olybet-2026-12-08.txt](textes/olybet-2026-12-08.txt). Même plateforme que Vbet (BetConstruct), mêmes
règles.

## Prolongations

| Sport | Règle | Code |
|---|---|---|
| Hockey | « Sauf indication contraire, tous les paris sur le hockey sur glace sont établis sur la base du temps réglementaire, soit une durée de match de 60 minutes (3 tiers-temps de 20 minutes) à laquelle est ajouté le temps additionnel accordé par l'arbitre pour chaque période, mais excluant les prolongations ou la séance de tirs aux buts » | `TEMPS_REG` (depuis le 08/12/2026 ; avant : `MATCH?`, jamais comparé) ; un intitulé explicite l'emporte |
| Basket | « Sauf indication contraire, les prolongations sont prises en compte dans le calcul des résultats. » | `MATCH` (depuis le 08/12/2026) |
| Basket, mi-temps | « on considère la 1re mi-temps comme l'addition des 2 premiers quart-temps (Q1 et Q2) et la 2ème mi-temps comme l'addition des 2 derniers quart-temps (Q3 et Q4) » | `MT2?` : non comparé (Pinnacle compte la prolongation) |
| Football américain | Vainqueur : « match (prolongations incluses) » ; handicap : « à l'issue de la rencontre (prolongations incluses) » ; totaux : « Les prolongations sont prises en compte » | `MATCH` (`REGLE_PAR_SPORT`) |
| Baseball | « résultats des sites officiels, y compris toutes les manches supplémentaires » | `MATCH` |

## Lignes entières

Basket, handicap : « Les paris sont remboursés en cas d'écart exact ».

## Jeu

OlyBet n'est pas joué (STRATEGIE.md) : ses cotes servent au relevé et au contrôle.
