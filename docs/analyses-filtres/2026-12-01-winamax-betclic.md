# Winamax et Betclic, cotes déjà baissées · 1/12/2026

Paris uniques réglés du 5/10 au 30/11 (socle : cote ≤ 5, écart ≥ 3 %, au plus 24 h avant le match), mise des
alertes. Chaque groupe est coupé en deux moitiés dans le temps : on ne retient que ce qui tient sur les deux.
Script : `python etudes/winamax_betclic.py --donnees DOSSIER` (tables complètes plus bas).

## Décisions appliquées (paris repérés depuis le 1/12 à 18 h UTC, `cotes/simulation.py`)

| Bookmaker | Joué si | Paris | ROI 1ʳᵉ / 2ᵉ moitié | CLV 1ʳᵉ / 2ᵉ moitié | Le reste |
|---|---|---|---|---|---|
| Betclic | écart ≥ 10 % | 64 | +6,6 % / +9,1 % | +13,7 % / +10,3 % | observé (CLV +1,6 %, ROI −7,7 % en 2ᵉ moitié) |
| Winamax | 2 sources ou plus | 33 | +52 % / +87 % | +5,6 % / +10,0 % | observé (1 source : CLV −0,5 %) |

- Winamax est **repris** : ses paris sont de nouveau pris et réglés, et joués seulement à 2 sources. Ceux d'avant
  restent hors règle. Suivi neuf (`winamax_suivi.json`, depuis le 26/11) : 2 sources CLV +2,4 % (6), 1 source −1,9 % (25).
- Atout de Winamax : ses values **durent** (12 % baissent en 10 min, délai médian 79 min) contre 38 % chez PMU.
- Échantillons petits (64 et 33 paris) : à revoir à la prochaine analyse des filtres.
- Rien de spécifique à un sport ou un marché ne tient sur les deux moitiés chez Winamax ou Betclic (voir tables) :
  le signal est l'écart et le nombre de sources, pas le sport.

## Pourquoi les alertes du 1/12 étaient déjà baissées

Les alertes partent vite : 1 à 2 min après la lecture de la cote. Mais PMU a corrigé 7 des 10 alertes du jour
**2 à 3 min après l'envoi** (lu au relevé suivant, 5 min après le premier).

Depuis le 1/11, une value PMU sur cinq baisse dans les 5 min, quatre sur dix dans les 10 min. Rien de nouveau :
la collecte GitHub tourne toutes les 5 min, donc une alerte a souvent déjà 2 à 5 min de retard quand elle arrive.

Les values qui disparaissent en moins de 10 min font l'essentiel du gain simulé. Celles qui durent plus de 10 min
(les seules qu'on a le temps de jouer) ont un ROI de −6 % à −10 % depuis le 1/11, pour une CLV de +2 à +4 %. Le
bilan simulé surestime donc le gain réellement jouable.

Pistes, de la plus utile à la moins utile :

1. **Serveur en direct** ([serveur-direct.md](../serveur-direct.md), environ 6 €/mois) : un cycle par minute au lieu
   de 5, alerte 1 à 2 min après le prix. Pas en service aujourd'hui (aucun `serveur_direct.json`).
2. Jouer **dans la minute** les alertes PMU, ou ne pas les jouer : la relance « cote baissée / plus jouable » arrive
   au cycle suivant.
3. Mesurer le gain **réellement jouable** : ne compter que les paris dont la cote tient encore 5 à 10 min. À ajouter
   à l'analyse des filtres.

## Pistes pour élargir (plus de bookmakers, plus de marchés)

- **Betsson, Genybet** : agréés ANJ, répondent 403 hors de France ([milieux-euria.md](../milieux-euria.md)). Un
  serveur en France (pas Hetzner, qui est en Allemagne ou Finlande) pourrait les lire. À sonder depuis une IP française.
- **bet365** : 403 Cloudflare depuis le 30/11, instable. **Feelingbet** : connexion coupée. **PokerStars** : adresse
  à revoir. **Bwin** : fermé. **Parions Sport, ZEbet** : déjà lus via Unibet.
- **Marchés** : les marchés inconnus relevés (`marches_inconnus.json`) sont surtout des combinés (résultat et buts,
  double chance buteur) que Pinnacle ne cote pas : rien à gagner sans référence. Les props joueurs NBA et NHL
  (FanDuel, DraftKings) restent la piste de marché la plus large.

## Tables complètes

### Filtres simples, par bookmaker

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| PMU · socle | 991 | +466 € | +12,7 % | +3,6 % | +2,6 % | +13,0 % / +3,9 % | +12,4 % / +3,4 % |
| PMU · écart ≥ 10 % | 95 | +278 € | +29,6 % | +13,3 % | +10,1 % | +34,4 % / +12,4 % | +26,0 % / +14,2 % |
| PMU · 2 sources et plus | 181 | +344 € | +27,5 % | +7,3 % | +4,6 % | +11,4 % / +6,3 % | +41,8 % / +7,9 % |
| PMU · écart ≥ 10 % ou 2 sources | 256 | +417 € | +22,8 % | +8,3 % | +6,2 % | +19,5 % / +7,8 % | +26,0 % / +8,7 % |
| PMU · écart ≥ 6 % | 261 | +334 € | +16,1 % | +7,5 % | +5,2 % | +20,5 % / +7,1 % | +12,0 % / +7,9 % |
| PMU · écart 4–10 %, 1 source | 417 | +83 € | +5,3 % | +2,6 % | +1,4 % | +9,3 % / +3,5 % | +1,1 % / +1,9 % |
| Betclic · socle | 746 | -35 € | -1,1 % | +2,2 % | +0,7 % | +9,3 % / +4,0 % | -10,2 % / +0,6 % |
| Betclic · écart ≥ 10 % | 64 | +44 € | +7,9 % | +11,8 % | +7,3 % | +6,6 % / +13,7 % | +9,1 % / +10,3 % |
| Betclic · 2 sources et plus | 74 | -51 € | -7,8 % | +6,7 % | +1,6 % | -10,9 % / +4,7 % | -5,6 % / +8,1 % |
| Betclic · écart ≥ 10 % ou 2 sources | 130 | -80 € | -7,2 % | +9,2 % | +5,7 % | -6,3 % / +9,4 % | -8,0 % / +9,1 % |
| Betclic · écart ≥ 6 % | 235 | -29 € | -1,5 % | +5,7 % | +2,8 % | +12,0 % / +8,5 % | -12,0 % / +2,8 % |
| Betclic · écart 4–10 %, 1 source | 374 | +42 € | +2,3 % | +1,6 % | -0,3 % | +15,0 % / +3,8 % | -7,7 % / -0,8 % |
| Unibet · socle | 225 | +160 € | +17,1 % | +2,8 % | +0,0 % | +13,8 % / +4,5 % | +21,7 % / +1,6 % |
| Unibet · écart ≥ 10 % | 28 | +80 € | +31,0 % | +11,3 % | +2,6 % | +47,5 % / – | +11,1 % / +11,7 % |
| Unibet · 2 sources et plus | 29 | +156 € | +99,5 % | +3,6 % | -0,5 % | +117,1 % / +3,6 % | +82,8 % / +3,6 % |
| Unibet · écart ≥ 10 % ou 2 sources | 53 | +172 € | +45,9 % | +5,0 % | +1,0 % | +51,5 % / +4,3 % | +40,7 % / +5,4 % |
| Unibet · écart ≥ 6 % | 75 | +144 € | +23,5 % | +5,5 % | +1,4 % | +29,1 % / +4,8 % | +16,7 % / +6,0 % |
| Unibet · écart 4–10 %, 1 source | 98 | -24 € | -4,8 % | +3,2 % | -0,7 % | -9,4 % / +6,4 % | +1,2 % / -0,3 % |
| NetBet · socle | 64 | +65 € | +19,8 % | +3,4 % | -1,1 % | +14,3 % / +0,8 % | +27,9 % / +4,8 % |
| NetBet · écart ≥ 10 % | 9 | +42 € | +31,8 % | +18,8 % | +9,5 % | +84,7 % / +8,5 % | -5,6 % / +25,6 % |
| NetBet · 2 sources et plus | 23 | +52 € | +28,8 % | +8,8 % | +1,6 % | -5,0 % / +14,2 % | +68,6 % / +5,7 % |
| NetBet · écart ≥ 10 % ou 2 sources | 28 | +73 € | +30,7 % | +10,6 % | +4,3 % | +4,9 % / +14,0 % | +71,1 % / +8,7 % |
| NetBet · écart ≥ 6 % | 26 | +96 € | +37,6 % | +8,5 % | +3,6 % | +15,4 % / +11,5 % | +71,8 % / +6,3 % |
| NetBet · écart 4–10 %, 1 source | 25 | -8 € | -8,8 % | -1,6 % | -6,7 % | +16,9 % / -3,6 % | -30,6 % / -0,8 % |
| Winamax · socle | 295 | +192 € | +12,4 % | +0,1 % | -2,3 % | +1,1 % / +2,5 % | +26,9 % / -1,6 % |
| Winamax · écart ≥ 10 % | 47 | +107 € | +22,1 % | +2,2 % | -5,7 % | -7,2 % / +10,2 % | +66,2 % / -3,7 % |
| Winamax · 2 sources et plus | 33 | +187 € | +65,3 % | +7,8 % | +4,3 % | +51,5 % / +5,6 % | +86,5 % / +10,0 % |
| Winamax · écart ≥ 10 % ou 2 sources | 71 | +205 € | +33,7 % | +4,1 % | -1,4 % | +19,7 % / +8,8 % | +50,5 % / -0,6 % |
| Winamax · écart ≥ 6 % | 118 | +146 € | +12,6 % | +0,7 % | -3,2 % | -1,4 % / +5,4 % | +30,9 % / -2,7 % |
| Winamax · écart 4–10 %, 1 source | 144 | -20 € | -2,3 % | -2,5 % | -5,1 % | -12,1 % / +1,1 % | +8,2 % / -4,5 % |
| OlyBet · socle | 141 | -66 € | -10,2 % | -4,7 % | -8,4 % | -11,1 % / -0,7 % | -9,0 % / -8,2 % |
| OlyBet · écart ≥ 10 % | 27 | -22 € | -8,2 % | +4,9 % | -5,8 % | -53,0 % / +5,4 % | +33,2 % / +3,1 % |
| OlyBet · 2 sources et plus | 9 | -27 € | -50,6 % | +8,8 % | -2,7 % | -82,5 % / +17,3 % | -26,9 % / +0,4 % |
| OlyBet · écart ≥ 10 % ou 2 sources | 35 | -29 € | -9,7 % | +5,9 % | -2,1 % | -21,7 % / +5,6 % | +6,8 % / +6,4 % |
| OlyBet · écart ≥ 6 % | 61 | -61 € | -12,3 % | -1,0 % | -7,2 % | -9,3 % / +3,1 % | -15,2 % / -4,9 % |
| OlyBet · écart 4–10 %, 1 source | 66 | -29 € | -9,1 % | -6,2 % | -9,8 % | +2,5 % / -2,8 % | -19,5 % / -8,8 % |

### Winamax : 295 paris, du 05/10 au 18/11

#### Sport

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| basket | 92 | +48 € | +13,1 % | -2,3 % | -7,6 % | -9,2 % / -1,9 % | +39,1 % / -2,6 % |
| football | 87 | +165 € | +41,8 % | -1,8 % | -5,4 % | +16,3 % / -1,1 % | +61,8 % / -2,6 % |
| hockey | 48 | -16 € | -5,0 % | +0,5 % | -6,9 % | -15,0 % / – | +15,1 % / +0,5 % |
| volley | 43 | -34 € | -10,2 % | +4,7 % | +2,4 % | -16,4 % / +4,0 % | -5,5 % / +5,2 % |
| tennis | 15 | +19 € | +20,1 % | – | – | +43,3 % / – | +1,9 % / – |

#### Marché

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| HANDICAP | 90 | -6 € | -1,2 % | +2,6 % | -1,1 % | -31,9 % / +4,6 % | +45,4 % / +0,5 % |
| VAINQUEUR | 81 | +26 € | +4,5 % | +0,4 % | -6,0 % | +4,6 % / +3,3 % | +4,4 % / +0,1 % |
| RESULTAT_1N2 | 50 | +94 € | +77,0 % | -0,5 % | -4,0 % | +36,1 % / -1,5 % | +114,2 % / +0,2 % |
| TOTAL | 50 | -2 € | -1,3 % | -4,3 % | -7,2 % | -11,1 % / -2,2 % | +7,6 % / -5,7 % |

#### Sport × marché

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| basket · HANDICAP | 46 | +38 € | +20,7 % | -0,2 % | -7,7 % | -33,3 % / -4,0 % | +65,2 % / +3,3 % |
| football · RESULTAT_1N2 | 43 | +96 € | +87,8 % | -0,3 % | -4,5 % | +94,2 % / -2,0 % | +83,9 % / +1,3 % |
| hockey · VAINQUEUR | 38 | -6 € | -2,1 % | +1,2 % | -9,6 % | -23,6 % / – | +15,9 % / +1,2 % |
| volley · HANDICAP | 30 | -36 € | -14,6 % | +5,5 % | +2,6 % | -19,1 % / +4,6 % | -10,9 % / +6,5 % |
| basket · TOTAL | 29 | -5 € | -4,8 % | -4,8 % | -8,3 % | -14,0 % / -2,7 % | -0,8 % / -6,7 % |
| basket · VAINQUEUR | 17 | +14 € | +17,4 % | -2,1 % | -16,8 % | -7,1 % / -5,5 % | +31,0 % / -0,9 % |
| football · TOTAL | 16 | +6 € | +11,5 % | -6,6 % | -14,3 % | -48,0 % / -5,8 % | +39,5 % / -7,4 % |

#### Partie du match

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| MATCH | 264 | +200 € | +13,9 % | +0,6 % | -2,0 % | +1,6 % / +3,0 % | +30,0 % / -1,2 % |
| MT1 | 21 | +1 € | +1,2 % | -5,2 % | -10,7 % | -13,1 % / -6,1 % | +14,2 % / -4,4 % |

#### Référence

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| Pinnacle | 201 | +103 € | +11,4 % | +0,0 % | -2,4 % | -7,7 % / +2,4 % | +33,5 % / -2,1 % |
| Kalshi | 37 | +13 € | +4,2 % | – | – | -16,0 % / – | +17,7 % / – |
| Polymarket | 35 | +44 € | +21,4 % | – | – | +25,5 % / – | +17,0 % / – |

#### Écart annoncé

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| 01. moins de 4 % | 88 | +13 € | +16,0 % | +2,5 % | -1,5 % | +32,3 % / +1,3 % | +2,7 % / +3,4 % |
| 04. 6–10 % | 71 | +39 € | +5,8 % | -0,1 % | -4,1 % | -3,7 % / +3,6 % | +16,0 % / -2,0 % |
| 02. 4–5 % | 51 | +2 € | +1,5 % | -2,5 % | -6,1 % | +6,3 % / +1,0 % | -3,1 % / -4,8 % |
| 05. 10 % et plus | 47 | +107 € | +22,1 % | +2,2 % | -5,7 % | -7,2 % / +10,2 % | +66,2 % / -3,7 % |
| 03. 5–6 % | 38 | +30 € | +19,1 % | -3,4 % | -8,7 % | +18,3 % / -3,2 % | +20,5 % / -3,6 % |

#### Cote

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| 02. 1,5–2 | 137 | -19 € | -2,6 % | -0,3 % | -2,9 % | -8,3 % / +2,3 % | +5,4 % / -2,0 % |
| 03. 2–3 | 79 | +43 € | +12,0 % | +0,5 % | -4,7 % | -4,3 % / -0,1 % | +28,3 % / +0,8 % |
| 04. 3 et plus | 53 | +106 € | +78,9 % | +1,3 % | -3,0 % | -14,3 % / +6,1 % | +168,9 % / -2,0 % |
| 01. moins de 1,5 | 26 | +62 € | +19,8 % | -0,9 % | -6,1 % | +37,2 % / – | +4,5 % / -1,0 % |

#### Délai avant le match

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| 04. 6–12 h | 90 | -28 € | -6,2 % | +0,2 % | -5,1 % | -23,5 % / -1,2 % | +10,4 % / +1,3 % |
| 05. 12 h et plus | 80 | +122 € | +25,1 % | +1,8 % | -1,8 % | +10,3 % / +1,8 % | +47,4 % / +1,9 % |
| 01. moins de 1 h | 54 | +140 € | +54,5 % | -1,6 % | -5,7 % | +6,9 % / +0,6 % | +106,4 % / -3,7 % |
| 02. 1–3 h | 37 | -4 € | -2,0 % | -1,4 % | -8,1 % | -42,3 % / +6,4 % | +33,7 % / -3,2 % |
| 03. 3–6 h | 34 | -38 € | -25,5 % | +1,8 % | -3,6 % | -29,9 % / +5,2 % | -14,1 % / -1,9 % |

#### Sources

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| 1 source | 262 | +5 € | +0,4 % | -0,5 % | -3,0 % | -16,8 % / +2,1 % | +21,0 % / -2,4 % |
| 2 sources | 19 | +106 € | +58,9 % | +8,6 % | +2,2 % | +76,0 % / +2,4 % | +31,7 % / +12,7 % |

### Betclic : 746 paris, du 05/10 au 30/11

#### Sport

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| basket | 361 | +32 € | +1,9 % | +2,9 % | +0,5 % | +10,2 % / +7,9 % | -7,4 % / -1,2 % |
| football | 147 | -77 € | -13,7 % | +0,0 % | -3,5 % | -5,1 % / +1,6 % | -21,0 % / -1,1 % |
| hockey | 77 | +43 € | +18,2 % | +2,7 % | -1,3 % | +36,4 % / +4,6 % | +5,0 % / +0,6 % |
| rugby | 46 | -14 € | -7,9 % | +5,6 % | +2,4 % | -23,3 % / +5,7 % | +7,5 % / +5,6 % |
| volley | 43 | -2 € | -1,0 % | -1,3 % | -4,0 % | +8,2 % / -3,7 % | -20,3 % / +0,6 % |
| tennis | 29 | -3 € | -1,6 % | +1,0 % | -7,3 % | -12,0 % / -5,9 % | +19,4 % / +6,6 % |
| handball | 21 | -18 € | -23,8 % | +3,2 % | +0,9 % | -56,4 % / +3,9 % | +1,5 % / +2,5 % |

#### Marché

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| HANDICAP | 252 | -105 € | -10,0 % | +4,0 % | +1,2 % | +2,9 % / +8,2 % | -28,4 % / -0,8 % |
| TOTAL | 177 | -28 € | -4,3 % | +2,0 % | -0,3 % | +5,9 % / +5,4 % | -12,5 % / +0,1 % |
| VAINQUEUR | 125 | +90 € | +10,9 % | +0,4 % | -1,6 % | +18,8 % / +0,6 % | +2,9 % / +0,2 % |
| RESULTAT_1N2 | 94 | +10 € | +3,4 % | +0,5 % | -3,1 % | +1,6 % / +3,6 % | +5,7 % / -2,4 % |
| TOTAL_EXT | 24 | -27 € | -30,8 % | -0,2 % | -7,5 % | -47,0 % / +4,9 % | -8,2 % / -5,3 % |
| DRAW_NO_BET | 15 | +10 € | +16,7 % | +7,9 % | -0,4 % | +16,6 % / +11,2 % | +16,9 % / +5,7 % |

#### Sport × marché

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| basket · HANDICAP | 170 | -77 € | -10,0 % | +6,1 % | +2,2 % | +24,7 % / +9,2 % | -40,6 % / +2,0 % |
| basket · TOTAL | 96 | +26 € | +7,7 % | -0,6 % | -3,4 % | +22,6 % / +3,8 % | -1,9 % / -2,3 % |
| basket · VAINQUEUR | 78 | +79 € | +14,5 % | +1,5 % | -1,0 % | +21,3 % / +3,2 % | +7,2 % / +0,1 % |
| football · RESULTAT_1N2 | 58 | -8 € | -3,7 % | -1,4 % | -6,4 % | -0,7 % / -0,2 % | -8,1 % / -2,4 % |
| rugby · TOTAL | 41 | -17 € | -10,2 % | +6,6 % | +3,6 % | -14,2 % / +6,9 % | -6,3 % / +6,4 % |
| hockey · RESULTAT_1N2 | 36 | +18 € | +18,6 % | +2,2 % | -3,1 % | +7,4 % / +6,5 % | +29,4 % / -2,3 % |
| volley · VAINQUEUR | 26 | +11 € | +7,5 % | -2,2 % | -6,2 % | +2,4 % / -6,7 % | +11,1 % / +1,8 % |
| football · HANDICAP | 23 | -30 € | -35,3 % | -4,6 % | -17,3 % | -31,6 % / -9,8 % | -44,2 % / -2,3 % |
| hockey · HANDICAP | 18 | +19 € | +39,6 % | +2,4 % | -3,1 % | +20,4 % / +2,9 % | +50,9 % / +2,2 % |
| volley · HANDICAP | 17 | -13 € | -28,7 % | -0,2 % | -3,2 % | +59,9 % / +1,1 % | -100,0 % / -1,5 % |
| football · TOTAL | 15 | -3 € | -4,8 % | -7,9 % | -12,5 % | +35,6 % / – | -21,6 % / -9,5 % |
| football · DRAW_NO_BET | 15 | +10 € | +16,7 % | +7,9 % | -0,4 % | +16,6 % / +11,2 % | +16,9 % / +5,7 % |

#### Partie du match

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| MATCH | 564 | -5 € | -0,2 % | +2,3 % | +0,4 % | +7,5 % / +4,7 % | -7,2 % / +0,0 % |
| MT1 | 101 | -46 € | -9,9 % | +1,0 % | -0,8 % | -11,6 % / +2,2 % | -8,9 % / +0,1 % |
| TEMPS_REG | 69 | +33 € | +16,4 % | +3,1 % | -0,9 % | +22,4 % / +4,9 % | +11,7 % / +1,2 % |

#### Référence

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| Pinnacle | 581 | -13 € | -0,5 % | +2,2 % | +0,7 % | +7,1 % / +4,3 % | -7,1 % / +0,2 % |
| Polymarket | 117 | -73 € | -12,3 % | +0,9 % | -3,4 % | +7,7 % / – | -30,7 % / +0,9 % |
| Betfair | 21 | +6 € | +8,8 % | – | – | +19,4 % / – | -23,9 % / – |

#### Écart annoncé

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| 01. moins de 4 % | 265 | -0 € | -0,2 % | +0,7 % | -1,0 % | +5,9 % / +2,1 % | -5,2 % / -0,4 % |
| 04. 6–10 % | 171 | -73 € | -5,2 % | +3,9 % | +0,9 % | +11,6 % / +6,3 % | -17,7 % / +1,0 % |
| 02. 4–5 % | 149 | +11 € | +2,2 % | +1,0 % | -1,2 % | +10,6 % / +3,6 % | -4,6 % / -1,1 % |
| 03. 5–6 % | 97 | -16 € | -3,5 % | +0,1 % | -2,7 % | -6,0 % / -0,0 % | -1,2 % / +0,4 % |
| 05. 10 % et plus | 64 | +44 € | +7,9 % | +11,8 % | +7,3 % | +6,6 % / +13,7 % | +9,1 % / +10,3 % |

#### Cote

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| 03. 2–3 | 300 | -96 € | -8,6 % | +4,2 % | +1,7 % | +2,3 % / +5,7 % | -19,3 % / +2,8 % |
| 02. 1,5–2 | 270 | +81 € | +7,3 % | -0,0 % | -1,7 % | +21,0 % / +2,3 % | -6,0 % / -2,0 % |
| 01. moins de 1,5 | 101 | -10 € | -1,3 % | +1,2 % | +0,1 % | +5,5 % / +1,4 % | -7,5 % / +0,9 % |
| 04. 3 et plus | 75 | -9 € | -5,1 % | +4,6 % | -0,8 % | +9,9 % / +8,3 % | -19,3 % / +0,2 % |

#### Délai avant le match

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| 04. 6–12 h | 248 | -52 € | -4,3 % | +3,6 % | +0,1 % | -3,7 % / +8,7 % | -5,0 % / -0,2 % |
| 01. moins de 1 h | 145 | -68 € | -9,9 % | +4,1 % | +2,1 % | +1,6 % / +5,8 % | -22,1 % / +2,7 % |
| 05. 12 h et plus | 132 | -14 € | -2,5 % | -1,5 % | -5,4 % | +10,0 % / +2,9 % | -12,9 % / -5,3 % |
| 02. 1–3 h | 127 | +8 € | +1,7 % | +2,3 % | +0,3 % | +32,9 % / +3,1 % | -23,3 % / +1,7 % |
| 03. 3–6 h | 94 | +90 € | +28,3 % | +0,3 % | -2,4 % | +19,6 % / +2,4 % | +37,7 % / -1,4 % |

#### Sources

| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |
|---|---|---|---|---|---|---|---|
| 1 source | 672 | +17 € | +0,7 % | +1,8 % | +0,3 % | +14,0 % / +3,9 % | -11,6 % / -0,2 % |
| 3 sources | 43 | -55 € | -12,0 % | +6,2 % | +0,1 % | -10,2 % / +3,7 % | -12,9 % / +8,0 % |
| 2 sources | 31 | +4 € | +1,7 % | +7,8 % | +1,4 % | -11,6 % / +6,9 % | +23,0 % / +8,5 % |

### Durée de vie des values (écart ≥ 4 %, cote ≤ 5, repérées depuis le 01/11)

| Bookmaker | Values | Baisse en 5 min | en 10 min | en 30 min | Délai médian quand elle baisse |
|---|---|---|---|---|---|
| PMU | 441 | 21% | 38% | 52% | 14 min |
| Betclic | 264 | 19% | 23% | 57% | 14 min |
| Winamax | 77 | 9% | 12% | 18% | 79 min |
| OlyBet | 56 | 14% | 14% | 21% | 5 min |
| Unibet | 43 | 7% | 14% | 35% | 19 min |
| NetBet | 37 | 5% | 30% | 68% | 14 min |

Résultat selon la durée de vie (paris réglés, hors Winamax et OlyBet, mise fixe de 10 €) :

| La cote a baissé | Paris | ROI | CLV |
|---|---|---|---|
| baisse en 5 min | 134 | +18,9 % | +1,4 % |
| 5 à 10 min | 96 | +26,7 % | +6,6 % |
| 10 à 30 min | 174 | -6,4 % | +3,9 % |
| plus de 30 min ou jamais | 344 | -10,1 % | +1,7 % |
