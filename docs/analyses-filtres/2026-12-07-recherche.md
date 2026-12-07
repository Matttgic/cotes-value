# Recherche de stratégies du 07/12/2026 : ce que les données permettent

Données : branche `donnees` du 07/12/2026 (7 926 paris, archives comprises ; 635 635 opportunités ; historique des
cotes françaises `cotes/` du 30/10 au 07/12). Univers : détections de la règle de prise (écart ≥ 3 %, cote ≤ 5,
lectures de moins de 5 min, 36 h), un pari par cote française (la première détection de chaque règle testée).
CLV contre la clôture Pinnacle, **moyenne par match** (les échelles de lignes d'un même match ne comptent qu'une
fois) ; « ± » : demi-largeur de l'intervalle à 95 %. Périodes : **P1** 05/10 – 19/11, **P2** 20 – 30/11, **P3**
01 – 07/12 (serveur en direct). « À +2 min » : au prix de la même cote française 2 min après la décision.
Une règle n'est retenue que si elle tient **sur chaque période séparément**.

## En bref

1. **La CLV était faussée près du coup d'envoi.** Une clôture Pinnacle lue moins de 20 min après la détection est
   presque toujours la même copie du cache : sa « CLV » n'est que l'écart annoncé. **Corrigé** : ces clôtures ne
   comptent plus (site, bilans, page Décision). Le segment « moins d'1 h avant le match », seul positif au diagnostic
   du 06/12, était cet artefact.
2. **Rien ne gagne sur l'ensemble depuis le 20/11** : toutes les détections Pinnacle font −0,8 % ± 1,1, −1,2 % au
   prix jouable. Aucune combinaison d'écart, cote, bookmaker, sport, marché, limite ou horaire ne tient sur les trois
   périodes. Un modèle entraîné sur P1 classe correctement P2 + P3, mais son meilleur quart reste à 0 au prix jouable.
3. **Un seul signal tient partout : le prix Pinnacle frais (moins de 60 s).** CLV +1,7 % (P1), +3,0 % (P2), +2,2 %
   (P3), **+2,0 % ± 2,2 au prix jouable** depuis le 20/11, environ 9 détections par jour en décembre. Au-delà de
   2 min, la référence en retard choisit de fausses values (−1,6 % depuis le 20/11, résultats sous la cote juste,
   z = −1,9 sur 789 paris).
4. **À éviter** : la cote française qui vient de monter (−3,5 % depuis le 20/11, négatif sur chaque période), le
   basket (−4,2 %), les values qui disparaissent au relevé suivant (−3,8 % en décembre) et Polymarket seul en
   décembre (matchs mal associés : 12 gagnés pour 31 attendus).
5. **En mises Kelly** (comme le site : ⅛ corrigé × sources, 4 € au moins pour 1 000 €), Kelly mise surtout sur les
   grands écarts. Avec un prix Pinnacle frais, ils sont réels (+11,7 % de CLV au-delà de 7 % depuis le 20/11) ; avec
   un prix ancien, ce sont des retards (−4,9 % entre 5 et 7 %). Depuis le 20/11, 63 % des mises jouées sont allées à
   ces prix anciens.
6. **À quoi s'attendre** : la règle fraîche en Kelly, c'est environ **2,3 paris misés par jour** (écart moyen 7,7 %,
   mise moyenne 9 €), **+30 à +40 € par mois** pour 1 000 € si l'avantage mesuré tient, écart-type ≈ 70 € : 2 mois
   sur 3 positifs, 6 mois positifs 85 à 90 fois sur 100. Les petits écarts frais (71 % des paris) restent sous 4 € et
   ne porteraient que 15 % du gain attendu : plus de paris n'apporterait presque rien.

## 1. La mesure : clôtures figées

Le prix Pinnacle vient d'un cache (Cloudflare, max-age 905 s). Paris Pinnacle, part des clôtures au **même prix
juste** que la détection selon le délai entre la lecture de la détection et celle de la clôture :

| Délai | < 5 min | 5–10 min | 10–15 min | 15–20 min | 20–30 min | 30–60 min | > 1 h |
|---|---:|---:|---:|---:|---:|---:|---:|
| Paris | 185 | 40 | 48 | 44 | 56 | 114 | 1 710 |
| Même prix | 97 % | 90 % | 38 % | 39 % | 14 % | 13 % | 6 % |

Règle (`simulation.cloture_figee`, `CLOTURE_FIGEE_S` = 20 min) : une clôture Pinnacle au même prix (à 0,1 % près)
lue moins de 20 min après la détection ne donne pas de CLV. 175 CLV sur 2 086 sont retirées. Paris joués
(`scripts/bilan_joue.py`) : CLV totale +7,0 % (249) → **+6,8 % (216)** ; semaine du 30/11 : +3,4 % (13) →
**+1,8 % (11)**. Paris joués en décembre : +3,3 % → **+1,4 %**.

Contrôle par les résultats : les paris à moins d'1 h, à la CLV « excellente », ont gagné 162 fois pour 170
attendues à la clôture ; ceux à plus d'1 h sont conformes à la clôture sur chaque période (z = +1,3, −0,8, +0,6).

## 2. Ce qui ne tient pas (CLV corrigée, détections Pinnacle)

| Segment | P1 | P2 | P3 | P2 + P3 | À +2 min | Par jour (P3) |
|---|---:|---:|---:|---:|---:|---:|
| Toutes | +1,9 % ± 0,7 | +0,2 % ± 1,3 | −2,1 % ± 1,9 | −0,8 % ± 1,1 | −1,2 % ± 1,1 | 38 |
| Prix Pinnacle 60–120 s | +1,3 % ± 2,7 | +0,1 % ± 4,5 | −2,1 % ± 3,5 | −1,2 % ± 2,7 | −2,0 % ± 2,8 | 8 |
| Prix Pinnacle ≥ 120 s | +2,0 % ± 1,4 | −0,4 % ± 1,4 | −3,6 % ± 2,7 | −1,6 % ± 1,3 | −1,8 % ± 1,4 | 21 |
| Moins d'1 h avant le match | +1,9 % ± 1,7 | +0,9 % ± 2,6 | −2,4 % ± 3,8 | −0,2 % ± 2,2 | −0,8 % ± 2,2 | 7 |
| Basket | +0,7 % ± 1,7 | −4,1 % ± 2,3 | −4,5 % ± 4,2 | −4,2 % ± 2,2 | −4,8 % ± 2,3 | 13 |
| Cote française qui vient de monter ¹ | −2,8 % ± 2,2 | −1,3 % ± 2,8 | −6,3 % ± 4,1 | −3,5 % ± 2,4 | −3,5 % ± 2,5 | 12 |
| Règle jouée actuelle | +6,1 % ± 1,8 (189) | +1,7 % ± 6,2 (11) | +1,4 % ± 3,3 (11) | +1,6 % ± 3,6 | +0,5 % ± 3,6 | 2,8 |

¹ Dernière variation à la hausse il y a moins de 5 min chez ce bookmaker, ou hausse chez un autre bookmaker
français dans les 15 min (historique `cotes/`). Le marché part contre la sélection ; la référence ne l'a pas encore vu.

Aussi testés, sans effet qui tienne sur les trois périodes : tranches d'écart et de cote, bookmaker, marché,
période, limite et marge Pinnacle, TRJ, mouvement Pinnacle, nombre de références, horaire, écart avec les autres
bookmakers français, ancienneté de la cote française. La règle jouée n'a que 22 CLV mesurées depuis le 20/11 :
elle ne se juge pas encore.

**Confirmation au relevé suivant** (même value revue dans les 6 min) : confirmées +2,7 %, +2,2 %, −0,2 % ;
non confirmées +1,5 %, −1,2 %, **−3,8 %**. Une value qui disparaît était le plus souvent un prix Pinnacle en retard ;
mais attendre la confirmation ne suffit pas à rendre décembre positif.

**Polymarket en décembre** : 73 paris réglés, 12 gagnés pour 31 attendus (z = −4,9). Exemples : « CD Recoleta –
Sportivo Luqueño » (Paraguay) associé à « Deportes Recoleta – San Luis de Quillota » (Chili), « Slovénie F. –
Pays-Bas F. » à « Slovenia – Netherlands ». Polymarket seul est déjà observé (03/12) ; à surveiller comme 2ᵉ source.

## 3. Le signal qui tient : le prix Pinnacle frais

| Prix Pinnacle de moins de 60 s | P1 | P2 | P3 | P2 + P3 |
|---|---:|---:|---:|---:|
| CLV à la détection | +1,7 % ± 2,6 (84) | +3,0 % ± 4,0 (35) | +2,2 % ± 2,1 (39) | +2,6 % ± 2,2 (74) |
| CLV à +1 / +2 / +3 min | | | | +1,9 % / +2,0 % / +1,0 % |
| Sans cote française qui vient de monter | +1,3 % (78) | +3,9 % (31) | +3,1 % ± 2,0 (34) | +3,5 % ± 2,4 (65) |
| Résultats : gagnés / attendus (cote juste) | 50 / 51,6 | 21 / 22,0 | 25 / 27,3 | |
| Paris par jour | | 3,9 | 9,1 | |

- Écart 3–4 % : +1,8 % ± 2,2 (32) ; écart ≥ 4 % : +3,4 % ± 3,4 (42), depuis le 20/11.
- Par bookmaker, depuis le 20/11 : PMU +3,3 % (20), Betclic +1,5 % (38), Unibet +5,0 % (8), Winamax +5,0 % (5).
- La règle jouée en écarte 80 % : écart < 4 %, Betclic sous 10 %, Winamax à une source, mise < 4 €.
- Pourquoi : un prix frais dit où est vraiment le marché ; une value contre un prix ancien est le plus souvent un
  bookmaker français qui a déjà suivi le marché pendant que notre copie de Pinnacle est en retard. Depuis fin
  novembre, les bookmakers français corrigent plus vite : il ne reste presque que ces fausses values.
- Limite : seuil (60 s) choisi après coup sur ces données, comme le 2 min du 06/12. Preuve modérée (z ≈ 2 depuis le
  20/11, non significative sur P1 seule) : à confirmer sur les paris suivants avant d'y mettre de l'argent.

## 4. En mises Kelly

Mises comme le site (`simulation.mises_jouees` : Kelly ⅛ sur l'avantage compté × sources, plafonds de 5 % par ticket
et par match, pari non joué sous 4 € pour 1 000 €). CLV pondérées par la mise, moyennées par match.

**Le barème Kelly ne tient plus que pour les prix frais.** Kelly suppose que l'avantage grandit avec l'écart
(avantage compté : 0,2 % à 3 % d'écart, 1,0 % à 4 %, 2,2 % à 5 %, 4,6 % à 7 %, 8,2 % à 10 %). CLV par tranche
d'écart, détections Pinnacle de la règle de prise, une par cote française :

| Écart | Prix frais, P1 | Prix frais, depuis le 20/11 (+2 min) | Autres prix ¹, P1 | Autres prix ¹, depuis le 20/11 (+2 min) |
|---|---:|---:|---:|---:|
| 3–4 % | +0,3 % ± 3,8 (33) | +1,3 % ± 2,3 (32) | +0,7 % ± 1,1 (407) | −1,5 % ± 1,4 (140) |
| 4–5 % | −0,3 % ± 6,8 (17) | −0,2 % ± 5,8 (16) | +2,1 % ± 1,3 (246) | −1,8 % ± 2,4 (68) |
| 5–7 % | +5,9 % ± 4,9 (17) | +0,9 % ± 4,6 (19) | +2,1 % ± 1,6 (244) | −4,9 % ± 2,8 (62) |
| ≥ 7 % | +9,2 % ± 4,2 (17) | +11,7 % ± 5,2 (7) | +7,2 % ± 2,1 (245) | −1,4 % ± 4,8 (43) |

¹ Prix Pinnacle de 60 s ou plus, ou d'âge inconnu.

- Prix frais : la CLV monte avec l'écart sur chaque période (droite ajustée : −5,8 % + 1,6 × écart depuis le 20/11,
  −7,1 % + 1,9 × écart sur P1, au prix jouable) ; le barème reste juste, un peu prudent au-delà de 7 %.
- Autres prix : depuis le 20/11, négatif à chaque tranche, et un grand écart n'est pas meilleur. Kelly y mise le plus
  sur les plus grands retards de notre copie de Pinnacle.

**Où sont allées les mises de la règle jouée** :

| Règle jouée | Paris | Misé | Gain | CLV | Au prix jouable (+2 min) |
|---|---:|---:|---:|---:|---:|
| P1, autres prix | 306 | 2 497 € (93 %) | +450 € | +8,0 % ± 2,0 (175) | +9,9 % ± 4,9 (53) |
| P1, prix frais | 21 | 181 € (7 %) | +26 € | +8,6 % ± 3,1 (19) | +8,0 % ± 3,6 (19) |
| Depuis le 20/11, autres prix | 22 | 193 € (63 %) | +80 € | +0,5 % ± 2,7 (13) | −0,7 % ± 2,9 (13) |
| Depuis le 20/11, prix frais | 14 | 115 € (37 %) | +4 € | +5,9 % ± 5,6 (9) | +5,1 % ± 5,8 (9) |

Depuis le 26/10, la règle jouée a gagné +551 € pour +174 € attendus au barème (écart-type 174 €, z = +2,2) : la
chance a fait plus que l'avantage.

**La règle fraîche en mises Kelly** (`python scripts/bilan_joue.py --fraiche`) :

- Paris misés (4 € et plus) : 0,7 par jour en P1, 0,9 en P2, **2,3 en P3** (20 € par jour), écart moyen 7,7 %, cote
  moyenne 1,9, mise moyenne 9 €. Sans le minimum de 4 € : 8,8 paris par jour en P3, mais les 71 % de paris sous 4 €
  ne portent que 15 % du gain attendu.
- Depuis le 26/10 : 55 paris, 441 € misés, **−14 €** (+21 € attendus au barème, écart-type 66 € : z = −0,5), CLV
  +7,3 % ± 2,0 (46). Dernière semaine (30/11) : 11 paris, 92 €, −7 €, CLV +6,1 % ± 2,6 (8).

Projection pour 1 000 € au volume de décembre (2,3 paris par jour, ≈ 600 € misés par mois), paris tirés de ceux du
20/11 au 07/12 (26 paris), 20 000 mois et 5 000 semestres simulés :

| Avantage supposé | Avantage moyen | Par mois | Mois positifs | Sur 6 mois | Semestres positifs | Plus grand repli sur 6 mois ² |
|---|---:|---:|---:|---:|---:|---:|
| Aucun | 0 % | 0 € ± 71 | 50 % | +2 € | 51 % | 192 € / 383 € |
| Barème Kelly | +4,8 % | +28 € ± 71 | 65 % | +173 € | 84 % | 140 € / 270 € |
| Droite mesurée (prix frais) | +5,8 % | +35 € ± 71 | 69 % | +207 € | 88 % | 132 € / 259 € |
| CLV Kelly mesurée (+2 min) | +6,4 % | +38 € ± 71 | 70 % | +231 € | 91 % | 128 € / 245 € |

² Médian / dépassé 1 fois sur 20.

- À 10 € fixes (9 paris par jour, +2 %), on attendait +55 € par mois, écart-type ≈ 180 € : Kelly gagne un peu moins
  mais avec 2,5 fois moins de risque.
- Le gain se règle par le capital et la fraction Kelly, pas par le nombre de paris : à 2 000 €, mises, gain,
  écart-type et replis doublent.
- Limite : 26 paris dans le tirage et un seuil de 60 s choisi après coup ; ces chiffres ne valent que si l'avantage
  mesuré tient sur les paris suivants.

## 5. Décisions et suite

1. **Appliqué** : CLV sans les clôtures figées (`simulation.cloture_figee`), partout.
2. **Appliqué** : règle « fraîche » observée, jamais alertée : `python scripts/bilan_joue.py --fraiche` (prix Pinnacle
   < 60 s, règle de prise, bookmakers jouables, un pari par cote française, mises Kelly comme la stratégie jouée).
   Depuis le 26/10 : 55 paris misés, 441 €, −14 €, CLV +7,3 % ± 2,0 (46).
3. **Non appliqué, au choix de l'utilisateur** : jouer la règle fraîche. Critère proposé : la jouer si sa CLV jouable
   reste positive (borne basse au-dessus de 0) sur les paris pris depuis le 07/12, à rejuger vers le 28/12 (environ
   50 paris misés en Kelly). En Kelly, cela revient surtout à ne plus miser sur les prix Pinnacle anciens.
4. **Pour plus de paris réellement bons** : avoir plus souvent un prix Pinnacle frais. Aujourd'hui, seule une
   détection Pinnacle sur 4 l'a. Piste : relire le prix Pinnacle du match juste avant l'alerte, hors cache, et
   n'alerter que si la value tient au prix frais.
