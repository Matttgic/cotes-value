# Betclic

Source : règlement des paris sportifs, **jamais lu** : le site refuse toute lecture automatique (403 depuis les
serveurs américains, CloudFront ; 08/12/2026, même refus).

## Vérifié dans l'appli (par l'utilisateur)

| Sport | Constat | Code |
|---|---|---|
| Hockey | Sans mention entre parenthèses, la prolongation compte (vainqueur, totaux) ; « (tps rég.) » = temps réglementaire | `MATCH`, sauf « tps rég. » |
| Basket | Sans mention entre parenthèses, la prolongation compte (vainqueur, total de points) | `MATCH` |
| Football américain, baseball | Prolongation incluse | `MATCH` |

## À lire (texte du règlement à fournir)

- Basket et football américain : 2e mi-temps et 4e quart-temps, prolongation incluse ou non (`MT2?`, `QT4?`).
- Hockey : handicaps ±0,5 et totaux par équipe.
- Lignes entières et quarts de ligne.
