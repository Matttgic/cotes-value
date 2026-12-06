# Diagnostic du 06/12/2026 : pourquoi la stratégie ne gagne plus

Données : branche `donnees` du 06/12/2026 à 22 h 51 UTC (7 926 paris, archives comprises) et historique des cotes
françaises (`cotes/`, du 10/11 au 06/12). Paris joués reproduits comme le site (`AGENTS.md`, point 4,
`scripts/bilan_joue.py`). CLV : contre la clôture Pinnacle (`simulation.clv_pinnacle`). « ± » : demi-largeur de
l'intervalle à 95 %. Périodes : **P1** du 05/10 au 19/11, **P2** du 20 au 30/11, **P3** du 01 au 06/12.

## En bref

1. **L'avantage a disparu, pour tous les bookmakers, sports et tranches d'écart.** Sur toutes les détections de la
   règle de prise, la CLV passe de +3,1 % (P1) à +0,8 % (P2) puis −2,3 % ± 1,3 (P3). Ce n'est pas un effet des filtres.
2. **Le prix qu'on peut vraiment jouer est pire que la CLV affichée.** En décembre, la cote française baisse dans
   16 % des cas 4 min après la détection, 29 % à 6 min, 44 % à 10 min. Chaque minute de retard coûte environ 0,5 point
   de CLV.
3. **Les paris joués depuis le 20/11** (66 avec une CLV mesurée) : CLV +2,1 % à la détection, environ +0,8 % au prix
   relu 3 min après la décision. Ce n'est pas distinguable de zéro : la stratégie est à peu près à l'équilibre.
4. **Le passé était flatté** : chance (+426 € au-dessus de la CLV, revue du 05/12), filtres choisis sur ces paris, et
   une bonne part de l'avantage d'octobre venait de cotes françaises lues depuis plus de 5 min.
5. **Corrigé ici** : la cote minimale des alertes gardait 2 % d'écart alors que la règle joue à 4 % (Betclic 10 %).
   Elle garde désormais l'écart de jeu. La cote relue 3 min après la décision est enregistrée (`cote_jouable`) pour
   juger la stratégie au prix réellement jouable.
6. **Le laboratoire (~100 stratégies) n'a aucune stratégie qui batte la clôture depuis son gel du 20/11.**

## 1. L'avantage s'effondre partout

Toutes les détections de la règle de prise (36 h), une par cote française, réglées :

| | P1 | P2 | P3 |
|---|---:|---:|---:|
| CLV moyenne | +3,1 % ± 0,6 (1 346) | +0,8 % ± 1,1 (287) | −2,3 % ± 1,3 (272) |
| CLV médiane | +3,7 % | +2,8 % | −0,6 % |
| Paris qui battent la clôture | 68 % | 61 % | 48 % |
| ROI à mise fixe | +4,2 % | +6,5 % | −14,2 % ± 12,2 |
| Gagnés / attendus par la cote juste | 1 129 / 1 177 | 176 / 180 | 136 / 164 |

Référence Pinnacle, écart ≥ 4 % : **+4,6 %** ± 0,9 en octobre, **+3,7 %** ± 1,2 du 01 au 19/11, **+1,2 %** ± 1,7 du
20 au 30/11, **−1,8 %** ± 2,1 en décembre. La baisse touche PMU, Betclic, Unibet et NetBet, le basket, le football et
le hockey.

Par tranche d'écart, l'avantage était croissant avant le 20/11 ; il n'existe plus nulle part depuis :

| Écart annoncé | 3–4 % | 4–5 % | 5–7 % | 7–10 % | ≥ 10 % |
|---|---:|---:|---:|---:|---:|
| 05/10 – 19/11 | +1,0 % | +2,1 % | +2,7 % | +5,4 % | +11,6 % |
| 20/11 – 06/12 | −0,6 % | −0,9 % | −1,8 % | +0,7 % ± 3,1 | +0,0 % ± 5,3 |

## 2. Ce que coûte le retard

Prix de la même cote française relu après la détection (historique `cotes/`), CLV à ce prix :

| Après la détection | 0 | 2 min | 4 min | 6 min | 10 min | 20 min |
|---|---:|---:|---:|---:|---:|---:|
| Cotes déjà baissées (P3) | 0 % | 6 % | 16 % | 29 % | 44 % | 52 % |
| CLV au prix disponible (P3) | −2,3 % | −2,9 % | −3,4 % | −4,4 % | −5,7 % | −6,5 % |
| CLV au prix disponible (10/11 – 06/12) | +0,5 % | +0,3 % | +0,1 % | −1,0 % | −2,0 % | −3,5 % |

Paris joués, prix relu après la **décision** (l'alerte part à la décision) :

| | À la décision | +3 min | +5 min | +8 min |
|---|---:|---:|---:|---:|
| 10/11 – 19/11 (47) | +9,3 % | +7,9 % | +6,0 % | +5,1 % |
| 20/11 – 30/11 (39) | +3,7 % | +2,8 % | +2,7 % | +2,8 % |
| 01/12 – 06/12 (27) | −0,3 % | −2,2 % | −3,1 % | −5,4 % |

Le serveur fait déjà un cycle par minute environ (médiane 62 s sur les 200 derniers cycles) : la décision arrive
environ 80 s après le début du cycle. Le temps qui reste, c'est surtout celui entre la notification et la mise.

## 3. Pourquoi : une référence en retard choisit les mauvais paris

Le prix Pinnacle vient d'un cache public (jusqu'à 15 min). Choisir les cotes françaises au-dessus de Pinnacle choisit
aussi les moments où Pinnacle est en retard. On le voit à la dérive de la cote juste Pinnacle entre la détection et la
clôture, contre notre sélection (paris Pinnacle) :

| Âge du prix Pinnacle | < 1 min | 1–3 min | 3–5 min | 5–8 min | > 8 min |
|---|---:|---:|---:|---:|---:|
| P1 | 2,0 % | 2,1 % | 2,5 % | 5,1 % | 5,8 % |
| P2 + P3 | 2,3 % | 5,7 % | 6,2 % | 6,0 % | 8,5 % |

Plus le prix de référence est vieux, plus l'écart annoncé est « faux ». Et depuis fin novembre, les bookmakers
français corrigent plus vite : ce qui reste est surtout du bruit. Autres signes :

- 14 % des cotes françaises **montent** après la détection en P3 (le marché part contre nous) : CLV −17 %.
- En P1, les paris sur une cote française lue depuis plus de 5 min avaient +4,7 % de CLV, ceux sur une cote fraîche
  (moins de 5 min) environ +1,6 %. Une part de l'avantage passé était sur des prix probablement déjà disparus.

Rien de tout cela ne vient d'une panne : la CLV mesurée avec `clv_finale` et la clôture lue de 2 à 4 min avant le
match restent comparables d'une période à l'autre.

## 4. Les filtres testés (aucun appliqué, sauf la cote minimale)

| Idée | Résultat | Décision |
|---|---|---|
| Cote minimale au seuil de jeu (4 %, Betclic 10 %) au lieu de 2 % | Au prix relu 3 min après la décision : +1,7 % (316) si l'écart de jeu tient, −2,7 % (204) sinon, négatif sur chaque période | **Appliqué** (raison de structure : la règle doit tenir au prix pris) |
| Prix Pinnacle ≤ 3 min | Dérive plus faible, mais 15 paris joués en P3 | Non : trop peu de paris pour juger |
| Moins d'1 h avant le match | Seul segment positif sur les 3 périodes (Pinnacle : +4,4 %, +3,6 %, +2,3 %), mais −1,3 % au prix relu en P3 | À suivre, pas appliqué |
| Prix Pinnacle plus récent que la cote française | +0,3 % contre −3,0 % en P3, l'inverse en P1 | Non |
| Cote française qui vient de monter | −1,0 % contre +1,3 % (stable) au total, pas sur chaque période | Non |
| Confirmation au cycle suivant | Utile en P1 et P2, pas en P3 (−1,9 %) | Non |
| Disjoncteur sur la CLV glissante des 50 derniers paris joués | Ne se serait jamais déclenché (+2,3 % au 06/12) | Non |

Les choisir sur ces mêmes paris referait le biais du 03/12.

## 5. Le laboratoire

Depuis le gel du 20/11, sur les ~100 stratégies : aucune CLV significativement positive. Les meilleures (règles
Polymarket du laboratoire, +4 à +8 %) ont 5 à 35 CLV mesurées, ce qu'on attend du hasard sur 100 stratégies. La
« Stratégie » de base fait −1,0 % ± 1,2 (212), l'« Optimisée 19/11 » −1,3 % ± 1,1 (369), la fusion recommandée
+1,1 % ± 1,7 (117). 21 fusions et 4 défis n'ont aucun pari.

## 6. Que faire

1. **Ne jamais jouer sous la cote minimale** de l'alerte (corrigée ici) ; jouer dans la minute ou laisser passer.
2. **Juger la stratégie sur la CLV jouable** (`python scripts/bilan_joue.py`, colonne « CLV jouable ») : il faut
   environ 100 paris joués avec une CLV jouable mesurée, soit 3 à 4 semaines.
3. **Mise** : la simulation enregistre tous les paris, joués ou non ; mesurer ne demande pas de miser. Tant que la
   CLV jouable n'est pas positive, miser ne rapporte rien en espérance. Recommandation : couper les alertes (décocher
   « Base · paris uniques ») ou miser la moitié, jusqu'à preuve.
4. **Pistes pour retrouver un avantage** (à développer et tester depuis le serveur) :
   - relire le prix Pinnacle du match juste avant l'alerte, hors cache, comme Unibet (la dérive le montre : la
     référence en retard choisit les mauvais paris) ;
   - comparer chaque bookmaker dès sa lecture finie au lieu d'attendre la fin de la collecte (30 à 60 s gagnées) ;
   - suivre à part les paris à moins d'1 h du match.
