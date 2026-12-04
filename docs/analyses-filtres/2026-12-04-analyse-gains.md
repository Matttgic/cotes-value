# Analyse complète & propositions pour maximiser les gains · 04/12/2026

> **Destinataire** : document de travail complet destiné à être soumis à Claude (revue critique, vérification sur les données et décision d'implémentation).
> **Périmètre analysé** : [STRATEGIE.md](../../STRATEGIE.md), la documentation active (`docs/`, `docs/analyses-filtres/`), le code de production (`cotes/simulation.py`, `cotes/notifications.py`, `cotes/alertes/pushover.py`, `cotes/alertes/bankroll.py`, `cotes/pinnacle.py`, `cotes/sources/registre.py`, `cotes/regle_principale.py`, `scripts/serveur_direct.py`) et la branche `donnees` au commit **`83e9f44`** (**04/12/2026 à 16 h 28 UTC**).
> **Volume de données** : **7 692 paris** fusionnés (`paris.json` : 2 896 actifs + `archives/paris-*.json.gz` : 4 796 archivés), ainsi que `bankroll.json`, `etat.json`, `serveur_direct.json`, `sante_incidents.json`, `sante_historique.json`, `winamax_suivi.json`, `props_papier.json`, `boosts.json`, `boosts_resultats.json`, `surebets.json` et `euria_regles/`.

---

## 0. Résumé exécutif

La stratégie jouée aujourd'hui (`motif_hors_jeu` + `premiers_par_selection`, mise `mise_conseillee × facteur_sources`, bankroll 1 000 €) affiche **614 paris réglés** du 05/10 au 04/12/2026 pour **+1 025,7 € (ROI +17,5 %, CLV Pinnacle +6,43 % `[+5,0 ; +7,9]`)**. Comme le rappelle `STRATEGIE.md`, ce bilan rétroactif est **optimiste** (les filtres du 30/11 au 03/12 ont été choisis dessus ; seuls 3 paris réglés sont postérieurs au 03/12 18 h).

**Constat critique sur la dernière semaine (27/11 → 04/12) :**
1. La **règle témoin gelée du 14/11** (`cotes/regle_principale.py`), prouvée au 26/11 (CLV +2,92 %, `p = 0,001`), a chuté à **CLV +0,93 % `[-0,64 ; +2,49]` (`p = 0,122`, `prouve = False`)** sur 646 réglés.
2. Sur la **stratégie jouée**, la semaine du **30/11 → 04/12** tombe à **CLV −5,36 %** (25 paris, −26,7 €), et Pinnacle seul à **−7,91 %**.
3. La **bankroll automatique Pushover** (`bankroll.json`, démarrée le 19/11 à 1 000 €) est à **1 182,76 € (+182,76 €)**, mais les 300 derniers paris de l'historique ne font que **+53,96 € sur 1 415 € (+3,81 % de ROI)**, avec des journées lourdes les 02/12 (−72,15 €) et 03/12 (−31,00 €).

**Diagnostic** : l'avantage sur les prix frais n'a pas disparu. La dégradation récente vient principalement de **2 bugs concrets en production**, et le potentiel de croissance composée est bridé par **3 inefficiences structurelles** :

| Priorité | Diagnostic | Proposition | Effet attendu |
|---|---|---|---|
| **P0** | **Bug fraîcheur Pinnacle** : `_lectures_fraiches` ne vérifie pas `age_prix_pinnacle_s`. 62 % des paris joués cette semaine avaient un cache Pinnacle > 8 min (**CLV −10,3 %**). | Bloquer `age_prix_pinnacle_s > 300` (5 min) dans `motif_hors_jeu` (au moins en 1 source) + monter le budget Pinnacle de 45 s à 60 s. | CLV globale **+6,43 % → +7,28 %** ; CLV post-15/11 **+5,3 % → +8,0 %**. |
| **P0** | **Bug `Consensus` et `Smarkets` dans `compteur_sources` et `notifications.flux`** : `Consensus` compte comme une source indépendante → contourne *Polymarket seul* (**ROI −19,5 %, CLV −5,5 %**), ouvre Winamax à 1 vraie source et triple la mise quand 2 vraies sources concordent. | Ne compter que les références réelles jouées (`Pinnacle`, `Polymarket`, `Matchbook`) dans `compteur_sources` et `notifications.flux` ; mettre `Consensus` et `Smarkets` hors jeu. | Coupe des paris à EV négative et supprime un sur-levier caché (× 1,5 à × 2). |
| **P1** | **Sizing Kelly mal calibré + absence de plafond par match** : `AVANTAGE_COMPTE` confond 1 source et 2+ sources ; `MISE_MIN_JEU = 4 €` jette 47 paris à 2+ sources (**ROI +38,1 %, CLV +4,35 %**) ; exposition observée jusqu'à **19,3 % de la bankroll sur un même match** et **9,3 % sur un seul pari**. | Deux courbes d'edge calibrées (1 vs 2+ sources réelles), suppression du `< 4 €` sur 2+ sources (plancher 0,3 %), **plafond dur 3,5 %/ticket et 5 %/match** dans `bankroll.py`, **Kelly 1/6 continu** (ou 1/8 si profil prudent). | En Monte Carlo honnête sur 6 mois : **+42 % de gain médian** (+1 334 € vs +936 €) avec un risque de DD ≥ 50 % **divisé par 11** (`1,2 %` vs `13,6 %`). |
| **P1** | **Latence d'exécution & 403 Unibet/Pinnacle** : le serveur direct tourne toutes les **173 s** en médiane (pas 60 s), `age_cote_prise_s` reste à **98 s** (52 % des cotes baissent au relevé suivant), et **Unibet a 214 pannes 403** en 7 jours depuis le serveur US. | Espacer les sources non jouées (`OlyBet`, `Vbet`, `FanDuel`, `Smarkets`, `Betfair`) à 1 cycle sur 5 pour ramener le cycle critique sous 60 s ; relais IP française pour **Unibet** (puis **Genybet / Betsson**). | Réduit le slippage réel sur PMU/NetBet et récupère le 2ᵉ meilleur bookmaker (Unibet). |
| **P2** | **Dépendance PMU (86 % des gains) & nouveaux flux** : fort risque de limitation PMU ; pistes annexes à trier objectivement. | Couper les alertes **Surebets** (0 vérifié ≥ 1 % en 21 j) ; garder **Boosts Winamax** (+11,3 %) en petit complément ; suivre **Betfair** (2ᵉ source), **Props NBA/NHL** (`≥ 4 %` : CLV +5,9 %) et **Winamax `≥ 10 %`** (durée de vie 79 min). | Protège la longévité des comptes et élargit le volume d'EV+. |

---

## 1. État des lieux chiffré (au 04/12/2026, commit `donnees` `83e9f44`)

### 1.1 Stratégie jouée actuelle : global, périodes et semaine par semaine

Reproduction exacte de `STRATEGIE.md` : `motif_hors_jeu(p, compteur_sources(tous_paris)(p)) is None`, puis `premiers_par_selection`, mise `mise_conseillee(p) × facteur_sources(sources)` pour 1 000 €.

| Période | Paris | Mises | Gain | ROI (Kelly) | ROI (10 €) | CLV Pinnacle (pondérée, m) | Écart moy. | Cote moy. |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| **TOTAL (05/10 → 04/12)** | **614** | 5 857 € | **+1 025,7 €** | **+17,5 %** | +14,5 % | **+6,43 %** (w=+7,51 %, 412) | 8,9 % | 2,17 |
| 1. Avant gel (`≤ 14/11`) | 492 | 4 774 € | +591,8 € | +12,4 % | +10,7 % | +6,81 % (w=+7,61 %, 307) | 9,0 % | 2,14 |
| 2. `15/11 → 29/11` | 97 | 833 € | +460,6 € | +55,3 % | +39,3 % | +7,37 % (w=+8,95 %, 88) | 8,7 % | 2,34 |
| **3. `30/11 → 03/12`** | **24** | 241 € | **−36,9 €** | **−15,3 %** | −11,3 % | **−4,57 %** (w=−0,40 %, 16) | 9,6 % | 2,21 |
| 4. Depuis `03/12 18 h` (neuf) | 3 | 20 € | +5,6 € | +27,3 % | +1,7 % | −25,01 % (3) | 11,9 % | 2,64 |

Semaine par semaine :

| Semaine (lundi) | Paris | Mises | Gain | ROI (Kelly) | CLV Pinnacle (m) | Pinnacle 1 src : n · CLV (m) |
|---|---:|---:|---:|---:|---|---|
| `2026-10-05` | 69 | 708 € | −50,0 € | −7,1 % | +6,98 % (33) | 37 · +6,63 % (23) |
| `2026-10-12` | 107 | 1 011 € | +247,6 € | +24,5 % | +6,92 % (56) | 58 · +4,81 % (37) |
| `2026-10-19` | 65 | 710 € | +114,3 € | +16,1 % | +8,74 % (40) | 39 · +9,15 % (32) |
| `2026-10-26` | 101 | 800 € | +233,6 € | +29,2 % | +4,78 % (66) | 66 · +3,47 % (51) |
| `2026-11-02` | 92 | 1 029 € | −14,4 € | −1,4 % | +7,99 % (70) | 53 · +8,17 % (50) |
| `2026-11-09` | 62 | 550 € | +62,4 € | +11,3 % | +5,21 % (46) | 38 · +6,58 % (35) |
| `2026-11-16` | 65 | 596 € | +342,1 € | +57,4 % | +9,11 % (57) | 26 · +1,69 % (25) |
| `2026-11-23` | 28 | 202 € | +116,9 € | +57,8 % | +5,13 % (27) | 24 · +4,36 % (23) |
| **`2026-11-30`** | **25** | **250 €** | **−26,7 €** | **−10,7 %** | **−5,36 % (17)** | **15 · −7,91 % (11)** |

### 1.2 Règle témoin gelée (`cotes/regle_principale.py`) : pourquoi elle a décroché depuis le 27/11

Évaluation exacte par `regle_principale.construire` sur les paris détectés depuis le `15/11/2026` :
- **Global (`15/11 → 04/12`)** : 646 réglés (378 matchs), gain +260,1 €, ROI +4,03 % `[-9,21 ; +17,26]`, **CLV Pinnacle +0,93 % `[-0,64 ; +2,49]`** (520 mesures, 80,5 %), `p = 0,122`, **`prouve = False`** (contre +2,92 % `p = 0,001` à l'audit du 26/11).

Décomposition de la chute sur la période récente (`27/11 → 04/12`) :

| Sous-ensemble de la règle témoin (14/11) | Réglés | ROI (10 €) | CLV Pinnacle (m) |
|---|---:|---:|---:|
| `15/11 → 26/11` (période de l'audit) | 401 | +8,8 % | **+2,46 %** (332) |
| `27/11 → 04/12` (8 derniers jours, ensemble) | 245 | −3,8 % | **−1,77 %** (188) |
| ↳ **Pinnacle `age_prix_pinnacle_s ≤ 300 s`** | **96** | **+17,4 %** | **+1,38 %** (86) |
| ↳ **Pinnacle `age_prix_pinnacle_s > 300 s`** | **64** | **−13,7 %** | **−4,83 %** (45) |
| ↳ **Polymarket** | **72** | **−29,4 %** | **−5,33 %** (47) |
| ↳ **Betclic** | **78** | −1,9 % | **−3,66 %** (62) |
| ↳ PMU + Unibet + NetBet (toutes références confondues) | 167 | −4,8 % | −0,84 % (126) |

**Conclusion clé** : les paris pris sur un **prix Pinnacle frais (≤ 5 min)** restent positifs (+17,4 % ROI, +1,38 % CLV même sur la règle large à 3 % avec Betclic). La chute vient massivement de **Pinnacle > 5 min**, de **Polymarket seul** et de **Betclic**.

### 1.3 Ventilation de la stratégie jouée par bookmaker, sport, marché, cote et délai

| Bookmaker (joués) | Paris | Mises | Gain | ROI (Kelly) | ROI (10 €) | CLV Pinnacle (m) |
|---|---:|---:|---:|---:|---:|---:|
| **PMU** | **425** (69 %) | 3 793 € | **+885,3 €** (86 %) | +23,3 % | +20,8 % | +6,41 % (304) |
| **Unibet** | 94 | 950 € | +99,2 € | +10,4 % | +5,2 % | +4,33 % (49) |
| **NetBet** | 35 | 354 € | +92,8 € | +26,2 % | +18,7 % | +7,96 % (22) |
| **Betclic** (≥ 10 %) | 60 | 759 € | **−51,6 €** | **−6,8 %** | −18,2 % | +8,43 % (37) |

| Délai avant match | Paris | Gain | ROI (Kelly) | CLV Pinnacle (m) | | Cote | Paris | Gain | ROI (Kelly) | CLV Pinnacle (m) |
|---|---:|---:|---:|---:|---|---|---:|---:|---:|---:|
| 0 – 1 h | 88 | +34,4 € | +4,5 % | +6,47 % (80) | | 1,01 – 1,50 | 69 | +178,2 € | +17,9 % | +3,30 % (45) |
| 1 – 3 h | 67 | +150,6 € | +25,7 % | +7,53 % (46) | | 1,51 – 2,00 | 235 | +309,4 € | +13,2 % | +4,11 % (160) |
| 3 – 6 h | 50 | −39,5 € | −10,6 % | +2,83 % (32) | | 2,01 – 3,00 | 245 | +342,4 € | +16,6 % | +8,15 % (173) |
| 6 – 12 h | 135 | +386,0 € | +26,5 % | +8,55 % (90) | | 3,01 – 5,00 | 65 | +195,7 € | +43,6 % | +12,74 % (34) |
| 12 – 24 h | 125 | +218,2 € | +18,7 % | +6,40 % (64) | | | | | | |
| 24 – 36 h | 149 | +276,0 € | +18,2 % | +5,15 % (100) | | | | | | |

---

## 2. Les deux bugs de production à corriger en priorité (P0)

### 2.1 Bug #1 : le filtre « fraîcheur 5 min » ne contrôle PAS l'âge du cache Pinnacle (`age_prix_pinnacle_s`)

**Code concerné** :
- `cotes/simulation.py`, `_lectures_fraiches` (lignes 325–348) : vérifie `(decision - t) <= FRAICHEUR_PRISE_MIN * 60` (5 min) sur `lu_reference`, qui est l'horodatage de la lecture HTTP par le script, **pas** l'âge réel du prix dans le cache Cloudflare Pinnacle (`age_prix_pinnacle_s`).
- `cotes/pinnacle.py` (lignes 150–178) : laisse passer des prix jusqu'à `PINNACLE_AGE_MAX_MIN = 10` min (< 2 h du match) et `PINNACLE_AGE_MAX_LOIN_MIN = 16` min (> 2 h du match).

**Preuve sur tous les paris Pinnacle règle 36 h (n = 1 014) et sur les paris joués de la semaine du 30/11 :**

| `age_prix_pinnacle_s` | Tous Pinnacle 36 h : n | ROI 10 € | CLV Pinnacle (m) | CLV `< 20/11` (m) | CLV `≥ 20/11` (m) | Joués `≥ 30/11` : n · CLV (m) |
|---|---:|---:|---:|---:|---:|---|
| **0 – 1 min** | 171 | **+9,2 %** | **+2,83 %** (149) | +3,21 % (91) | +2,24 % (58) | 1 · **+3,01 %** (1) |
| **1 – 3 min** | 254 | **+5,3 %** | **+2,66 %** (225) | +4,52 % (147) | −0,83 % (78) | 4 · **+7,50 %** (4) |
| **3 – 5 min** | 227 | −3,0 % | **+2,21 %** (195) | +3,27 % (120) | +0,51 % (75) | 2 · **+4,64 %** (1) |
| **5 – 8 min** | 132 | −1,5 % | +0,84 % (117) | +0,83 % (66) | +0,85 % (51) | 2 · **−17,97 %** (2) |
| **> 8 min** | 230 | **−5,1 %** | **−0,60 %** (183) | +0,73 % (118) | **−3,01 %** (65) | **15** · **−10,31 %** (9) |

**Exemples concrets pris cette semaine à cause de cette faille :**
- `2026-12-03 23:02` · PMU · *FC Dila Gori – FC Spaeri* (DNB) : `ageP = 661 s` (11 min), `cote = 2,65`, `cj = 2,38` → clôture **6,91**, **CLV −61,7 %**.
- `2026-12-04 08:47` · NetBet · *FC Meshakhte – FC Gagra* (Handicap) : `ageP = 595 s` (10 min), `cote = 2,05`, `cj = 1,80` → clôture **2,50**, **CLV −18,0 %**.
- `2026-12-03 07:04` · PMU · *Kortrijk – Spirou* (Vainqueur) : `ageP = 476 s` (8 min), `cote = 1,93`, `cj = 1,71` → déjà à **2,59**.

De plus, sur l'ensemble des paris Pinnacle récents, **36,8 %** (semaine du 30/11) ont `ageP > 5 min` et **28,4 %** ont `ageP > 8 min` ; et dans le dernier cycle `etat.json`, Pinnacle a dépassé son budget de 45 s (`budget dépassé`, 84 pannes depuis le 28/11) et basculé en `reprise` (8 309 lignes reprises vieillies).

**Proposition P0.1** :
- Dans `cotes/simulation.py` › `motif_hors_jeu`, rejeter (en « observé ») tout pari Pinnacle dont `age_prix_pinnacle_s > 300` (5 min), sauf éventuellement s'il est confirmé par une 2ᵉ référence réelle fraîche.
- Porter le budget Pinnacle dans `cotes/sources/registre.py` de `45 s` à `60 s` pour limiter les bascules en `reprise`.

---

### 2.2 Bug #2 : `Consensus` (et `Smarkets`) comptés comme sources indépendantes dans `compteur_sources` et `notifications.flux`

**Code concerné** :
- `cotes/simulation.py` lignes 116 & 150–154 : `REFERENCES_OBSERVEES = ("Betfair",)` ; `compteur_sources` compte toutes les références non présentes dans `REFERENCES_OBSERVEES`.
- `cotes/notifications.py` lignes 153–157 : même logique pour les alertes Pushover.

Or :
1. **`Consensus`** est la moyenne mathématique de Pinnacle et Polymarket — **pas une référence indépendante**.
2. **`Smarkets`** est documenté « hors décision » dans `README.md`, mais n'est pas dans `REFERENCES_OBSERVEES` (un pari `Smarkets + Matchbook` a encore été joué le `02/12 08:27` sur PMU).

**Preuve sur les 614 paris joués :**

| Combinaison de sources vue par `compteur_sources` | Paris | Mises | Gain | ROI | CLV Pinnacle (m) | Problème |
|---|---:|---:|---:|---:|---:|---|
| `('Pinnacle',)` | 356 | 2 682 € | +179,7 € | +6,7 % | +5,21 % (287) | OK (1 source) |
| **`('Consensus', 'Pinnacle', 'Polymarket')`** | **97** | **1 271 €** | +219,3 € | +17,3 % | +7,74 % (57) | **2 vraies sources → mise × 3** au lieu de × 2 |
| `('Consensus', 'Matchbook', 'Pinnacle', 'Polymarket')` | 35 | 419 € | +128,4 € | +30,6 % | +15,95 % (25) | 3 vraies sources (plafonné à 3) |
| **`('Consensus', 'Pinnacle')`** | **19** | **212 €** | +108,5 € | +51,2 % | +5,35 % (17) | **1 seule vraie source > 3 % → mise × 2** et **ouvre Winamax** |
| **`('Consensus', 'Polymarket')`** | **10** | **149 €** | **−29,2 €** | **−19,5 %** | **−5,50 % (4)** | **Contourne « Polymarket seul »** + **mise × 2** (ex. Betclic `02/12 17:00`, CLV −14,1 %) |
| `('Consensus',)` | 2 | 14 € | −13,7 € | −100,0 % | — | Aucune vraie source > seuil (ex. Unibet `04/12 04:01`) |
| `('Smarkets',)` | 16 | 249 € | +121,4 € | +48,7 % | — | Référence censée être hors décision |
| `('Kalshi',)` | 20 | 184 € | −17,5 € | −9,5 % | — | Ancienne référence arrêtée (bilan rétroactif pollué) |

**Remarque méthodologique additionnelle (lookahead dans les bilans)** : sur les 187 paris à 2+ références réelles, la 2ᵉ référence est apparue dans les 5 minutes dans 151 cas (81 %), mais **plus de 5 min après dans 36 cas (19 %)**, dont 23 cas à > 15 min et 15 cas à > 1 h. Dans les bilans rétroactifs, `compteur_sources` compte toutes les références qui ont fini par détecter la cote avant le match (lookahead), alors qu'en direct `notifications.flux` ne connaît que les références déjà détectées au moment de l'alerte.

**Proposition P0.2** :
- Définir explicitement `REFERENCES_REELLES_JOUEES = frozenset({"Pinnacle", "Polymarket", "Matchbook"})` (extensible à `Betfair` s'il est validé).
- Dans `compteur_sources` et `notifications.flux`, ne compter que les références de `REFERENCES_REELLES_JOUEES`, et exclure du jeu `Consensus`, `Smarkets` et `Kalshi` (en les gardant observés si besoin).

---

### 2.3 Comparaison chiffrée des variantes de filtres (avec IC 95 % bootstrap par match)

| Variante (05/10 → 04/12, mise Kelly actuelle, 1 000 €) | Paris (/j) | Gain | ROI | CLV Pinnacle `[IC 95 % match]` | `< 15/11` (ROI / CLV) | `≥ 15/11` (n · ROI / CLV) |
|---|---:|---:|---:|---|---|---|
| **0. Prod actuelle** (avec bugs) | 614 (10,2) | +1 026 € | +17,5 % | +6,43 % `[+5,0 ; +7,9]` | +12,4 % / +6,8 % | 122 · +40,1 % / +5,3 % |
| **1. Références réelles seules** (sans Consensus/Smarkets/Kalshi) | 502 (8,4) | +743 € | +17,8 % | +6,45 % `[+5,0 ; +7,9]` | +11,9 % / +6,8 % | 110 · +38,1 % / +5,5 % |
| **2. + `age_prix_pinnacle_s ≤ 300 s` (5 min)** | **422 (7,0)** | **+743 €** | **+20,7 %** | **+7,28 % `[+5,9 ; +8,7]`** | +12,4 % / +7,1 % | **68 · +62,1 % / +8,0 %** |
| 3. + `age_prix_pinnacle_s ≤ 480 s` (8 min) | 447 (7,5) | +729 € | +19,5 % | +6,83 % `[+5,5 ; +8,1]` | +12,3 % / +6,9 % | 84 · +49,9 % / +6,5 % |
| 4. Variante 2 sans `MISE_MIN_JEU = 4 €` | 803 (13,4) | +776 € | +17,6 % | +5,32 % `[+4,1 ; +6,5]` | +11,5 % / +5,0 % | 137 · +47,0 % / +6,7 % |
| 5. Variante 2 + Betclic coupé totalement | 374 (6,2) | +789 € | +25,3 % | +6,85 % `[+5,4 ; +8,2]` | +17,5 % / +6,6 % | 64 · +60,0 % / +8,0 % |
| 6. Variante 2 + `écart < 15 %` en 1 source | 392 (6,5) | +825 € | +24,6 % | +6,74 % `[+5,3 ; +8,2]` | +15,8 % / +6,5 % | 66 · +66,5 % / +7,7 % |
| 7. Variante 2 + (2+ sources OU `écart ≥ 7 %`) | 390 (6,5) | +695 € | +22,6 % | +8,55 % `[+6,7 ; +10,4]` | +12,7 % / +7,6 % | 69 · +68,0 % / +12,0 % |
| 8. Variante 2 + 2+ sources uniquement | 154 (2,6) | +522 € | +39,3 % | +8,21 % `[+4,9 ; +11,6]` | +20,4 % / +5,2 % | 46 · +81,3 % / +12,3 % |

---

## 3. Optimisation des mises (P1) : calibration par sources + plafond par match

Maximiser les gains à long terme consiste à maximiser la croissance géométrique $\mathbb{E}[\ln(B_t)]$ sous contrainte de drawdown tolérable. L'analyse du pool propre (`ageP ≤ 300 s`, références réelles seules) met en évidence **trois leviers forts**.

### 3.1 `AVANTAGE_COMPTE` confond deux populations d'espérance très différente

Mesure sur le pool propre (sans le filtre `MISE_MIN_JEU = 4 €`, IC 95 % bootstrap par match) :

| Sources réelles | Écart annoncé | Paris | CLV Pinnacle `[IC 95 %]` (m) | ROI 10 € | `AVANTAGE_COMPTE` actuel | Courbe calibrée proposée |
|---|---|---:|---|---:|---:|---:|
| **1 source** | 4 – 5 % | 222 | **+2,78 %** `[+1,3 ; +4,2]` (176) | +13,8 % | 1,59 % | **1,5 %** (à 4 %) |
| **1 source** | 5 – 7 % | 191 | **+2,55 %** `[+0,8 ; +4,5]` (152) | +0,0 % | 3,37 % | **2,0 %** (à 5 %) |
| **1 source** | 7 – 10 % | 116 | **+5,63 %** `[+3,3 ; +8,6]` (89) | +15,7 % | 6,08 % | **4,8 %** (à 7 %) |
| **1 source** | 10 % et + | 120 | **+11,59 %** `[+9,4 ; +13,7]` (95) | −1,8 %* | 8,15 % | **8,0 %** (plafond ≥ 10 %) |
| **2+ sources** | 4 – 5 % | 49 | **+4,20 %** `[−0,2 ; +9,0]` (30) | **+33,3 %** | 1,56 % (×2 = 3,1 %) | **4,5 %** (à 4 %) |
| **2+ sources** | 5 – 7 % | 38 | **+5,87 %** `[+1,0 ; +11,4]` (23) | **+13,4 %** | 3,21 % | **6,0 %** (à 5 %) |
| **2+ sources** | 7 – 10 % | 28 | **+10,38 %** `[+5,9 ; +14,9]` (14) | **+51,1 %** | 6,07 % | **9,0 %** (à 7 %) |
| **2+ sources** | 10 % et + | 39 | **+16,21 %** `[+9,9 ; +24,1]` (18) | **+63,3 %** | 8,15 % | **11,0 %** (plafond ≥ 10 %) |

*\*Note sur les `écart ≥ 15 %` en 1 source (n = 47) : 18 gagnés pour 25,5 attendus à la prise (23,3 à la clôture), dont 19 sur **Betclic**. Plafonner l'avantage compté à 8 % en 1 source (sans re-couper sur le ROI) évite de sur-miser sur les anomalies extrêmes.*

### 3.2 `MISE_MIN_JEU = 4 €` jette des paris très rentables à 2+ sources

Sur les paris écartés par `mise < 4 €` (avec références réelles) :
- **1 source réelle** : 425 paris, 963 € misés, **−42,1 € (ROI −4,4 %, CLV +2,59 %)** → coupure justifiée.
- **2+ sources réelles** : 47 paris, 120 € misés, **+45,8 € (ROI +38,1 %, CLV +4,35 %)** → **pertes d'opportunité pures**, dues surtout aux cotes 2,50 – 5,00 où le facteur $1/(c-1)$ abaisse la mise Kelly.

Avec la courbe calibrée 2+ sources et un plancher abaissé à **0,3 % de la bankroll** (3 € pour 1 000 €), ces paris sont récupérés automatiquement.

### 3.3 Risque caché : concentration par match jusqu'à 19,3 % de la bankroll

Sur les 614 paris joués (411 matchs uniques, ratio 1,49 pari/match) :
- Distribution du nombre de paris par match : `{1: 297, 2: 75, 3: 20, 4: 10, 5: 1, 6: 3, 7: 2, 9: 1, 10: 1, 11: 1}`.
- Exposition par match pour 1 000 € : médiane 8,5 €, p90 = 26,9 €, p95 = 39,6 €, **max = 193,1 € (19,3 %)** !
  - *Canada – Guatemala* (16/11) : **11 paris, 193,1 €** (+209,2 €)
  - *Sydney FC – West. Sydney* (14/10) : **9 paris, 156,2 €** (+30,8 €)
  - *Indiana Pacers – Atlanta Hawks* (02/11) : **4 paris, 137,0 €** (−42,8 €)
  - *FC Tokyo – Kashiwa Reysol* (20/10) : **7 paris, 93,5 €** (+46,7 €)
  - *FC Séoul – Incheon United* (01/11) : **10 paris, 93,4 €** (+143,7 €)
- De plus, `mise_conseillee` plafonne à 5 % **avant** `× facteur_sources`, produisant des tickets unitaires jusqu'à **92,6 € (9,3 % de la bankroll)**.

### 3.4 Simulation Monte Carlo honnête (6 mois, groupement par match, $\rho = 0,6$, départ 1 000 €)

Chaque pari est simulé avec son **edge empirique propre** (incluant la pénalité réelle des Pinnacle > 5 min : +0,8 % entre 5–8 min, −0,6 % au-delà de 8 min, et −4 % sur Polymarket+Consensus dans la prod), corrélation intra-match par copule gaussienne ($\rho = 0,6$), sur 4 scénarios de réalisation de la CLV (**100 %**, **70 %** = slippage 30 %, **50 %**, et **0 %** sans avantage) :

| Stratégie (départ 1 000 €, 6 mois) | Paris/j | **100 % CLV** : médiane (p10) | DD ≥ 30 % / ≥ 50 % | **70 % CLV** : médiane (DD50) | **50 % CLV** : médiane (DD50) | **0 % edge** : DD50 |
|---|---:|---|---:|---:|---:|---:|
| **0. Prod actuelle** (stale + Consensus, 1/8 × src, paliers, sans cap match) | 10,2 | 1 936 € (1 007 €) | 76,8 % / **13,6 %** | 1 697 € (22,4 %) | 1 288 € (31,2 %) | 62,0 % |
| **1. Clean** (`age ≤ 5 m`, sans Consensus) · 1/8 × src, sans cap match | 6,9 | 1 942 € (1 257 €) | 25,2 % / 2,4 % | 1 566 € (4,8 %) | 1 357 € (7,2 %) | 32,4 % |
| **2. Clean + Kelly 1/8 calibré**, **cap 5 %/match**, continu | 9,2 | **1 974 €** (1 305 €) | **12,4 % / 0,0 %** | 1 541 € (0,0 %) | 1 374 € (2,0 %) | **14,0 %** |
| **3. Clean + Kelly 1/6 calibré**, **cap 5 %/match**, continu *(Recommandé)* | 10,9 | **2 334 €** (1 342 €) | **36,0 % / 1,2 %** | **1 829 €** (6,4 %) | **1 525 €** (10,4 %) | **35,2 %** |
| **4. Clean + Kelly 1/5 calibré**, **cap 5 %/match**, continu *(Agressif)* | 11,6 | **2 900 €** (1 434 €) | 51,6 % / 3,6 % | 1 832 € (10,8 %) | 1 528 € (17,6 %) | 47,6 % |
| **5. Clean + Kelly 1/4 calibré**, **cap 5 %/match**, continu | 12,3 | 3 005 € (1 369 €) | 75,2 % / 8,8 % | 2 119 € (20,4 %) | 1 398 € (34,0 %) | 70,4 % |

**Enseignement majeur** :
- Le plafond par match à 5 % + la suppression du double comptage `Consensus` + la calibration 1/2+ sources **réduisent tellement la variance** qu'on peut passer de Kelly 1/8 à **Kelly 1/6 continu** tout en obtenant simultanément **+42 % de gain médian sur 6 mois** (+1 334 € vs +936 €) **et 11× moins de risque de perdre la moitié de la bankroll** (`1,2 %` vs `13,6 %`, et `6,4 %` vs `22,4 %` avec 30 % de slippage).
- En pratique, le plafond de 5 % par match est simple à implémenter dans `cotes/alertes/bankroll.py` : `ouvertes` garde déjà les paris en cours ; il suffit d'y ajouter l'identifiant d'événement et de borner la mise conseillée de chaque nouvelle alerte à `max(0, 0.05 * bankroll - engage_sur_ce_match)`.

---

## 4. Infrastructure & exécution réelle (P1)

### 4.1 Le serveur direct tourne toutes les 3 minutes (pas 1 minute)

- `serveur_direct.json` est actif (`actif: true`, 365 cycles), mais sur les 200 derniers cycles d'`etat.json`, l'intervalle entre cycles est de **173 s en médiane** (min 138 s, max 305 s).
- L'âge médian de la cote française au moment de la décision (`age_cote_prise_s`) est de **98 s** (p90 : **160 s**) depuis le 02/12, contre 115 s (p90 : 170 s) sous GitHub Actions — un gain réel d'à peine 17 secondes.
- Sur les 87 paris joués depuis le 20/11, **52 % (45/87)** ont déjà baissé (`prix_revu < cote`) au relevé suivant (28 stables, 14 en hausse). Or `2026-12-01-winamax-betclic.md` a montré que **les values qui baissent en moins de 10 min génèrent l'essentiel du gain simulé**.

**Décomposition du dernier cycle (119 s, `etat.json`) :**

| Étape | Durée | Statut / Utilité dans la stratégie jouée |
|---|---:|---|
| `winamax_direct` | 68,7 s | Joué uniquement à 2+ sources |
| `pmu_direct` | 56,0 s | **Critique** (86 % des gains) |
| `betfair` | 45,1 s | Observé uniquement (jamais joué) |
| `pinnacle` | 45,1 s | **Critique — `budget dépassé`** → bascule en `reprise` (8 309 lignes) |
| `betclic_direct` | 42,8 s | Joué uniquement ≥ 10 % |
| `netbet` | 37,5 s | Joué (26 % ROI) |
| `polymarket` | 27,1 s | **Critique** (2ᵉ référence) |
| `association` | 15,0 s | Tourne sur 233 304 lignes (dont OlyBet & Vbet) |
| `fanduel` | 14,7 s | Props uniquement (jamais joué) |
| `olybet` | 12,9 s | Exclu du jeu |
| `vbet` | 10,9 s | Aucun compte (jamais joué) |
| `matchbook` | 6,6 s | **Critique** (3ᵉ référence) |

### 4.2 Incidents 7 jours (`sante_historique.json`, depuis le 28/11)

- **Unibet : 214 pannes `accueil HTTP 403`** (le serveur US Contabo est presque bloqué en continu). On perd en pratique le **2ᵉ bookmaker le plus rentable** (+99,2 €, +10,4 % ROI).
- **Pinnacle : 84 pannes + 130 alertes** (`HTTP 403`, `budget dépassé`, `marché rejeté`).

### 4.3 Propositions infrastructure

1. **Boucle rapide dédiée au jeu** : sur le serveur direct, ne relire `OlyBet`, `Vbet`, `FanDuel`, `Smarkets` et `Betfair` qu'1 cycle sur 5 (toutes les ~5 min), et porter le budget `pinnacle` à **60 s**. Objectif : ramener le cycle critique à **50–65 s** et `age_cote_prise_s` sous 45 s.
2. **Relais / IP française** (petit VPS FR ≈ 4–6 €/mois ou fonction Edge Paris) pour débloquer **Unibet** immédiatement, puis sonder **Genybet** et **Betsson** (agréés ANJ, actuellement 403 hors de France).
3. **Mesurer le taux de capture réel** en cliquant les liens du journal réel (`Joué · Refusé · Plafonné · Disparu` déjà présents dans `cotes/alertes/pushover.py`) sur 2–3 semaines.

---

## 5. Risque de limitation & tri des pistes annexes (P2)

- **Risque PMU** : PMU porte **69 % des paris et 86 % des gains** (et ~⅓ des litiges de limitation ANJ, `docs/durer.md`). Plafonner à 5 %/match (et éviter les rafales de 5–11 paris sur le même match) + débloquer Unibet + ajouter Genybet/Betsson est vital pour la durabilité des gains.

| Flux annexe | Données mesurées au 04/12/2026 | Recommandation |
|---|---|---|
| **Props joueurs NBA/NHL** (`props_papier.json`) | 148 réglés, CLV **+3,23 %** ; sur **`écart ≥ 4 %` (n = 57)** : **ROI +10,5 %, CLV +5,9 %** (`4–7 %` : +10,8 % / +3,43 % ; `≥ 7 %` : +9,4 % / +15,05 %). | **Meilleure piste d'élargissement** (hors PMU : Winamax + Unibet). Poursuivre en papier jusqu'à ~250 réglés puis envisager `écart ≥ 5 %` en Kelly 1/8. |
| **Winamax** (`winamax_suivi.json`) | 69 CLV depuis le 26/11 : moyenne **+4,69 %** (médiane +1,88 %), tirée par `≥ 10 %` (+24,5 %, n = 7). Values durables (**médiane 79 min** vs 14 min sur PMU). | Garder à **2 vraies sources** (sans `Consensus`) aujourd'hui ; surveiller `≥ 10 %` en 1 source (encore trop petit : n = 7). |
| **Betfair** (relais Irlande) | Actif depuis le 02/12 (6 323 lignes, 277 matchs/cycle). 5 réglés récents, 4 CLV Pinnacle. | Garder en observation jusqu'à ~80 CLV Pinnacle ; le tester en priorité comme **2ᵉ référence confirmant Pinnacle**. |
| **Cotes boostées** (`boosts_resultats.json`) | 81 réglés, 1 755 € misés, +33,8 € (+1,9 % ROI). **Winamax : +115 € / +11,3 % (51 boosts)** ; Unibet : −71,2 € / −9,8 % (29 boosts). | Petit complément rentable **uniquement sur Winamax** (value vérifiée ≥ 3–5 %). |
| **Surebets** (`surebets.json`) | 21 jours : 35 épisodes, 13 vérifiés, **0 vérifié ≥ 1 %** (ex. +0,48 %). | **Décocher des alertes Pushover** : rendement négligeable pour fort risque de limitation et d'exécution. |
| **Milieux d'Euria** (`euria_regles/`) | Depuis le correctif du 29/11, seulement **6 milieux en value** en décembre. | Volume négligeable ; laisser tourner passivement. |

---

## 6. Points précis à faire challenger par Claude

Pour obtenir l'avis le plus utile de Claude, voici les 6 questions où un second regard critique est précieux :

1. **Seuil `age_prix_pinnacle_s` : 300 s (5 min) ou 480 s (8 min) ?** Et faut-il l'appliquer uniquement en 1 source ou aussi en 2+ sources (où la 2ᵉ référence fraîche confirme déjà le prix) ? Comment améliorer la fraîcheur en amont côté `pinnacle-rechauffe` / `ORTHO_COMPLEMENT` plutôt que de perdre ~16 % du volume ?
2. **Correction `Consensus` / `Smarkets`** : confirmer dans le code que `compteur_sources` (pour `site_web.py` et `motif_hors_jeu`) et `notifications.flux` (pour Pushover) doivent n'accepter que `Pinnacle`, `Polymarket`, `Matchbook`, et vérifier l'impact éventuel sur les tests unitaires existants (`tests/test_simulation.py`, `tests/test_notifications.py`, `tests/test_regle_principale.py`).
3. **Biais rétroactif (lookahead) de `compteur_sources`** : 19 % des paris multi-sources reçoivent leur 2ᵉ référence plus de 5 min après la 1ʳᵉ détection. Le bilan rétroactif surestime donc légèrement la part de paris 2+ sources réellement alertés à × 2 en direct. Faut-il mesurer `compteur_sources` en temps réel (dans une fenêtre de ±5 min autour de la 1ʳᵉ détection) dans les prochaines études ?
4. **Betclic `≥ 10 %`** : 60 paris joués, CLV **+8,43 %** mais ROI **−6,8 %** (et −18,2 % en mises fixes), avec 19 des 47 paris `≥ 15 %` en 1 source. Faut-il le conserver tel quel (la CLV dit oui, le ROI est du bruit sur 60 paris) ou l'exiger aussi à 2 sources ?
5. **Sizing : Kelly 1/6 vs 1/8 calibré + plafond 5 %/match + mode continu vs paliers +20 % / −10 %** : est-ce pertinent de changer le sizing maintenant alors que la stratégie filtrée du 03/12 n'a pas encore de validation hors échantillon, ou vaut-il mieux appliquer **d'abord P0 (bugs) + plafond 5 %/match en Kelly 1/8**, puis passer à 1/6 une fois ~150 paris propres réglés avec CLV confirmée ?
6. **Architecture serveur direct** : quelle est la manière la plus propre dans `cotes/pipeline/collecte.py` / `scripts/serveur_direct.py` de découpler la collecte rapide (Pinnacle + Polymarket + Matchbook + PMU + Unibet + NetBet + Betclic + Winamax) des sources d'observation (OlyBet, Vbet, FanDuel, Smarkets, Betfair) sans casser les tests de `test_registre_sources.py` ni la détection de dérive (`cotes/derive.py`) ?
