# Vbet

Source : règlement général des paris sportifs, <https://www.vbet.fr/reglement-general-des-paris-sportifs-proposes>,
sections basket, hockey, football américain lues le 30/11/2026 depuis GitHub Actions (`scripts/sonde_bookmakers.py`).
Vbet est lu sans paris simulés (`comparaison.SANS_PARIS`).

| Sport | Règle | Code |
|---|---|---|
| Hockey | « Sauf indication contraire, tous les paris sur le hockey sur glace sont établis sur la base du temps réglementaire, soit une durée de match de 60 minutes […] mais excluant les prolongations ou la séance de tirs aux buts. » | `TEMPS_REG` |
| Basket | « Sauf indication contraire, les prolongations sont prises en compte dans le calcul des résultats. » (sauf matchs aller-retour à score cumulé : temps réglementaire) | `MATCH` |

## À lire

- Basket et football américain : 2e mi-temps et 4e quart-temps (`MT2?`, `QT4?`).
