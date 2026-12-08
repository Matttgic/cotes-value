# Analyse complète du 08/12/2026 : seuils, mises, sports, règle

Données : branche `donnees` du 08/12/2026, paris réglés du 05/10 au 08/12 (archives comprises), historique des cotes
françaises `cotes/` (depuis le 30/10) pour le prix jouable. Un pari par cote française : la première détection qui
passe la règle étudiée. CLV contre la clôture Pinnacle, sans les clôtures figées, **moyenne par match** ; « ± » :
demi-largeur de l'intervalle à 95 %. Périodes : **P1** 05/10 – 19/11, **P2** 20 – 30/11, **P3** 01 – 08/12 (serveur
en direct). « Jouable » : la même cote relue 5 min après la décision (pari abandonné si elle a disparu ou baissé).

Toutes les tables, au pour cent et à l'euro : [2026-12-08-analyse-complete-tables.md](2026-12-08-analyse-complete-tables.md)
(`python etudes/analyse_complete.py --cache DOSSIER --sortie FICHIER`).

## En bref

1. **Aucun seuil d'écart ne gagne seul.** Toutes les détections Pinnacle : CLV +2,3 % (P1), 0 % (P2), −2,6 % (P3) ;
   −1,2 % ± 1,2 depuis le 20/11. Monter le seuil (4, 5, 6, 8, 10 %) ne rend positive aucune période récente.
2. **Chercher la « meilleure » règle dans les données ne prédit pas décembre.** 12 319 règles mesurées (écart, cote,
   sport, marché, bookmaker, délai, âge des prix, sources, limite) : les 10, 25 et 50 meilleures sur P1 + P2 font en
   P3 −2,0 %, −0,9 % et −2,3 %, à peine mieux que l'ensemble (−2,6 %). Une règle trouvée ainsi serait de la chance.
3. **Deux signaux tiennent sur chaque période, et ils s'expliquent :**
   - **prix Pinnacle frais.** À moins de 60 s, écart ≥ 4 % : +5,1 / +2,1 / +2,7 %. De 60 à 120 s : −3,7 % depuis le
     20/11. Au-delà de 120 s : −2,4 %. Un prix vieux d'une minute a souvent déjà bougé : l'« écart » n'existe plus.
   - **plusieurs références d'accord.** 2 sources : +8,0 / +1,7 / +0,2 % ; 3 sources : +14,9 / – / +2,6 %.
4. **Règle recommandée : la règle jouée, avec un prix Pinnacle de 60 s au plus (au lieu de 120 s)** pour les paris à
   une source. Depuis le 20/11 : CLV +3,5 % ± 2,9 contre +1,8 % ± 3,0 ; P3 +3,3 % ± 1,9 contre +1,9 % ± 2,7. Coût :
   1,8 alerte par jour au lieu de 2,3.
5. **En euros, l'avantage est réel mais petit.** Kelly ⅛ × sources, 1 000 € : **+15 € attendus par mois** (CLV)
   depuis le 20/11, +30 € en Kelly ¼. Les +124 à +175 € réalisés sur la même période sont surtout de la chance
   (27 à 35 paris).

## Seuils au pour cent

Détections Pinnacle, CLV depuis le 20/11 par tranche d'écart : 3–4 % −0,8, 4–5 % −1,4, 5–6 % −1,8, 6–7 % −3,7,
7–8 % −0,6, 8–9 % +2,6 ± 5,8, 9–10 % +5,6 ± 15,5. Rien n'est significatif ; les grands écarts sont rares (moins
d'un par jour) et souvent des erreurs de marché.

Dans la règle recommandée, le seuil compte peu : ≥ 3 % +3,5 %, ≥ 4 % +3,5 %, ≥ 5 % +3,4 %, ≥ 6 % +4,7 %
(1,0 pari par jour), ≥ 8 % +3,6 %. **Garder 4 %.**

Âge maximal du prix Pinnacle (CLV depuis le 20/11) : 30 s +2,1 %, 45 s +2,6 %, **60 s +3,5 %**, 90 s +2,5 %,
120 s +1,8 %, 180 s +2,3 %, 300 s +0,3 %. Le maximum est à 60 s.

## Par sport

Toutes détections Pinnacle, écart ≥ 4 %, CLV depuis le 20/11 :

| Sport | Paris | CLV | Lecture |
|---|---|---|---|
| football | 352 | −1,7 % ± 5,3 | négatif seul, le meilleur avec un prix frais |
| basket | 413 | −3,3 % ± 3,1 | le plus mauvais : Pinnacle bouge vite |
| hockey | 173 | 0,0 % ± 3,0 | neutre |
| volley | 146 | −0,3 % ± 2,9 | neutre |
| handball | 65 | −1,8 % ± 5,5 | trop peu |
| rugby, tennis | 57, 36 | +5,7 %, −0,5 % | trop peu |

Dans la règle recommandée : **football +5,4 % ± 5,9** depuis le 20/11 (P3 +6,3 % ± 1,6, ROI jouable +51 %), basket
+1,6 % ± 2,9 (ROI jouable −5 %). Sans le basket : +4,8 %, mais 0,8 pari par jour. **Garder le basket** : il reste
positif en CLV, et l'écarter diviserait le volume par deux.

## Par bookmaker

- **Betclic : garder 10 %.** À 4 %, CLV positive dans la règle recommandée (+5,2 % ± 5,9), mais le prix ne tient
  pas : ROI jouable −16 % (40 paris). Il ne redevient positif qu'à partir de 8–9 %. Toutes détections : −1,4 %.
- **Winamax à une source : rester exclu.** CLV −3,0 % ± 4,5 depuis le 20/11 (285 paris) ; son ROI de +8,9 % vient
  de la chance.
- PMU −1,9 %, Unibet +0,1 %, NetBet +1,2 % (toutes détections ≥ 4 %, depuis le 20/11) : aucun ne gagne sans prix frais.
  OlyBet −26 % de ROI : déjà écarté.

## Mises

La mise minimale de 4 € (Kelly ⅛ × sources) sert de filtre : elle ne garde que les avantages comptés assez grands.
CLV depuis le 20/11 : sans minimum +2,4 % (3,1 paris par jour), 2 € +2,3 %, 3 € +1,8 %, **4 € +3,5 %** (1,8 par
jour), 6 € +4,0 %, 8 € +6,0 % (1,0 par jour). **Garder 4 €.**

Simulations, bankroll 1 000 € (par mois de 30 jours) :

| Règle | Depuis | Mise | Paris /jour | Réalisé | Attendu | Pire baisse |
|---|---|---|---|---|---|---|
| Jouée (≤ 120 s) | 05/10 | Kelly ⅛ | 4,5 | +285 € | +88 € | −93 € |
| Recommandée (≤ 60 s) | 05/10 | Kelly ⅛ | 4,2 | +258 € | +88 € | −99 € |
| Jouée (≤ 120 s) | 20/11 | Kelly ⅛ | 1,8 | +175 € | +13 € | −28 € |
| Recommandée (≤ 60 s) | 20/11 | Kelly ⅛ | 1,4 | +124 € | +15 € | −36 € |
| Recommandée (≤ 60 s) | 20/11 | Kelly ¼ | 1,4 | +249 € | +30 € | −71 € |
| Recommandée (≤ 60 s), +5 min | 20/11 | Kelly ⅛ | 1,2 | +129 € | +16 € | −35 € |

Barème Kelly ⅛ (une source ; × 2 à deux sources, × 3 à trois) : cote 2,0 → 4 % 1,3 €, 5 % 2,7 €, 6 % 4,3 €,
7 % 5,8 €, 8 % 7,3 €, 10 % et plus 10,2 € ; cote 1,5 → 2,5 / 5,5 / 8,5 / 11,6 / 14,5 / 20,4 €. Passer en Kelly ¼
double l'attendu et la pire baisse ; à n'envisager que si la CLV reste positive un mois de plus.

## Limites

- Depuis le 20/11, la règle recommandée compte 27 paris : son ± 2,9 inclut presque 0. C'est la meilleure règle
  défendable, pas une preuve.
- L'âge du prix Pinnacle n'est noté que depuis le 01/11.
- Le prix jouable avant le 01/12 vient de relevés toutes les 5 min : il est approximatif.

## Levier de volume

Le volume dépend des prix frais. PinnFeed gratuit (football seul) épuise son quota vers 9 h UTC ; l'offre payante
(49 $ par mois) donnerait des prix frais toute la journée, mais à +15–30 € attendus par mois, elle ne se paierait
que si le volume de paris frais triplait.
