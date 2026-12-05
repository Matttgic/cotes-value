# Revue du 05/12/2026 : PR de Gemini et courbe qui stagne

Données : branche `donnees` du 05/12/2026 à 00 h 19 UTC (7 716 paris, archives comprises). Paris joués reproduits
comme le site (`AGENTS.md`, point 4) : `motif_hors_jeu` puis `premiers_par_selection`, mise Kelly ⅛ × sources pour
1 000 €. CLV contre la clôture Pinnacle (`clv_finale` ou `clv_pinnacle_propre`). « ± » : demi-largeur de
l'intervalle à 95 %.

## 1. Code des PR #189 à #192 (Gemini)

- **Aucun effet sur les résultats joués** : le bilan recalculé avec le code d'avant et d'après chaque PR est
  identique. Tests : 2 276 réussis.
- **#189** (Unibet, Pinnacle, budgets, surveillance) et **#190** (relais Unibet à Paris) : correct. Le relais
  vérifie le secret et ne joint que `www.unibet.fr`.
- **#191** (journal réel, relais `france-relais`) : correct. Point mineur : `france-relais` suit les redirections
  (`redirect: "follow"`), donc l'hôte final n'est pas revérifié. Le risque est faible, l'appel exige le secret.
- **#192** :
  - L'accélération de `associer` donne les mêmes résultats : les bornes ajoutées sont celles de `quick_ratio`, et
    le garde des radicaux ne perd aucun cas.
  - Le cycle rapide ne saute que des calculs du laboratoire (`redecider` ne touche que les stratégies figées).
  - Genybet est seulement observé (`BOOKMAKERS_SEULEMENT_OBSERVES`), sans effet sur les alertes ni sur le bilan.
- **Oubli corrigé ici** : `STRATEGIE.md` ne mentionnait ni Genybet (observé) ni la coupure des alertes surebets
  (seule « Base · paris uniques » reste cochée dans `pushover_choix.json`).

## 2. La courbe

Bilan au 05/12 : 453 paris réglés, 3 769 € misés, **+704 €** (ROI +18,7 %, CLV +6,44 % ± 1,11 sur 337) avec le
plafond par ticket. Avec le plafond par match : 439 paris, **+571 €** (ROI +16,2 %).

| Période | Paris | Mises | Gain | ROI | CLV | Gain attendu (mise × CLV) |
|---|---:|---:|---:|---:|---:|---:|
| 05/10 – 31/10 | 246 | 1 973 € | +179 € | +9,1 % | +6,6 % ± 1,4 (168) | +136 € |
| 01/11 – 19/11 | 150 | 1 375 € | +446 € | +32,4 % | +8,2 % ± 2,1 (117) | +133 € |
| 20/11 – 04/12 | 57 | 421 € | +79 € | +18,9 % | +2,0 % ± 2,8 (52) | +11 € |
| **Total** | 453 | 3 769 € | **+704 €** | +18,7 % | +6,4 % ± 1,1 (337) | **+278 €** |

| Semaine du | 05/10 | 12/10 | 19/10 | 26/10 | 02/11 | 09/11 | 16/11 | 23/11 | 30/11 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Paris joués | 51 | 80 | 44 | 82 | 75 | 35 | 43 | 27 | 24 |
| Mises | 421 € | 644 € | 372 € | 628 € | 694 € | 277 € | 413 € | 174 € | 146 € |
| Gain | −33 € | +130 € | −35 € | +234 € | +27 € | +50 € | +284 € | +78 € | −32 € |
| CLV des joués | +8,1 % | +6,2 % | +8,9 % | +4,3 % | +7,8 % | +6,2 % | +8,6 % | +5,1 % | −3,1 % (13) |
| CLV de toutes les détections Pinnacle | +5,4 % | +4,5 % | +2,5 % | +0,8 % | +3,7 % | +1,5 % | +2,5 % | +0,1 % | −3,6 % ± 2,1 |

## 3. Pourquoi elle stagne

1. **Le volume a été divisé par 4.** On misait environ 650 € par semaine en octobre et début novembre, contre
   150 € à 170 € depuis le 23/11. Deux causes :
   - les filtres empilés du 20/11 au 04/12 (fraîcheur 5 min, écart ≥ 4 %, Betclic à 10 %, Polymarket seul,
     mise ≥ 4 €, prix Pinnacle de plus de 8 min, sources comptées à la décision) ;
   - moins de détections dans la règle de prise : 51 par jour en octobre, 41 depuis le 20/11.
2. **L'avantage a baissé.** La CLV des paris joués passe de +6 % à +8 % (jusqu'au 19/11) à +2,0 % ± 2,8 depuis le
   20/11, ce qui n'est plus significativement positif. Sur toutes les détections Pinnacle, elle est même négative
   la semaine du 30/11 (−3,6 % ± 2,1). Cette semaine-là, le basket perd 6,9 % ± 3,0 (40 paris) et les handicaps
   6,1 % ± 2,7 (45) ; par bookmaker, PMU perd 5,8 % ± 4,4 et Betclic 2,8 % ± 2,5. La cause n'est pas établie :
   - passage au serveur en direct aux États-Unis, fin novembre ;
   - handicaps basket mal comparés (temps réglementaire ou prolongations, surtout chez Betclic et PMU) ;
   - ou bookmakers qui corrigent plus vite.
3. **Le passé a eu de la chance.** Les +704 € dépassent de 426 € ce que la CLV laissait attendre (+278 €), soit
   environ 2 écarts-types (σ ≈ 199 €). Le 16/11 rapporte à lui seul +189 €. La pente « normale » vaut donc moins de
   la moitié de celle d'octobre et novembre.
4. **La courbe passée est flattée.**
   - Les filtres ont été choisis du 30/11 au 03/12 sur ces mêmes paris.
   - 59 paris joués avant le 20/11 avaient une cote française lue depuis plus de 5 min : ils rapportent +148 €
     (CLV +9 % à +11 %), mais ne seraient plus pris aujourd'hui. Ce sont des cotes sans doute déjà corrigées chez
     le bookmaker.
   - L'âge de la cote est inconnu pour 174 paris d'octobre.

Les filtres font leur travail : chaque groupe écarté a une CLV plus basse que les paris joués. La stratégie n'est
donc pas cassée. Elle est seulement beaucoup plus mince qu'avant, et son avantage actuel n'est pas encore prouvé.

| Écartés (CLV) | 01/11 – 19/11 | 20/11 – 04/12 |
|---|---:|---:|
| Joués | +8,2 % ± 2,0 | +2,0 % ± 3,0 |
| Écart < 4 % | +0,9 % ± 1,3 | −0,3 % ± 1,2 |
| Betclic sous 10 % | −0,1 % ± 2,1 | −2,4 % ± 2,3 |
| Mise < 4 € | +4,2 % ± 3,0 | +1,3 % ± 2,4 |
| Polymarket seul | +1,5 % (9) | −3,6 % ± 4,3 |
| Prix Pinnacle > 8 min | +3,9 % ± 2,9 | −5,7 % ± 5,9 |
| Winamax, 1 source | — | −8,5 % ± 8,1 |

## 4. À quoi s'attendre et quoi faire

- Au rythme actuel (environ 25 paris et 150 € à 170 € misés par semaine pour 1 000 €), une CLV de +2 % à +5 %
  rapporte **3 € à 8 € par semaine**. Une courbe presque plate est donc normale, pas une panne.
- Depuis le choix du 03/12, seulement 8 paris sont réglés (−27 €), ce qui ne juge rien. La CLV varie d'environ
  10 % d'un pari à l'autre : il faut **environ 100 paris avec une CLV mesurée** pour la connaître à ± 2 points,
  soit 4 à 5 semaines.
- **Ne rien changer aux règles d'ici là** : un nouveau filtre choisi sur ces données referait le biais du 03/12.
  Juger sur la CLV des paris joués depuis le 03/12, pas sur le gain.
- **À surveiller ou vérifier**, sans décision pour l'instant :
  - la CLV du basket et des handicaps (définitions temps réglementaire / prolongations) ;
  - la CLV par bookmaker depuis le passage au serveur en direct ;
  - le délai de décision (102 s en médiane).
