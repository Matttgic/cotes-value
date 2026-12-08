# Matchbook

Source : règles du site, **jamais lues**.

Dans le code (`cotes/direct/matchbook.py`, 08/12/2026) : seuls les marchés dont le nom fixe la période sont lus.
- Football, tennis : comme avant (`MARCHES_NOM`).
- Basket, football américain : « Moneyline » = prolongation incluse ; « Match Odds » (avec nul) = temps réglementaire ;
  « Half-time Result » = 1re mi-temps ; totaux et handicaps du match.
- Hockey : « Moneyline » et « Match Odds » seulement (« Half-time Result » ignoré).
Ces trois sports sont **observés** quand Matchbook est seul à repérer la cote (`simulation.SPORTS_MATCHBOOK_VERIFIES`).

## À lire

- Basket, hockey, football américain : totaux et handicaps du match, prolongation incluse ? (hypothèse du code :
  oui pour le basket et le football américain, comme Pinnacle). À confirmer avant de les jouer seuls.
