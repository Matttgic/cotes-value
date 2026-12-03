# Laboratoire et anciennes stratégies (historique)

> **Archivé.** Ces stratégies sont suivies ou ont été suivies pour comparaison : **aucune n'est la stratégie jouée**.
> Stratégie jouée : [STRATEGIE.md](../../STRATEGIE.md). Texte retiré du README le 04/12/2026, tel quel.

### ChatGPT v1

**ChatGPT v1** suit une stratégie expérimentale indépendante à compter du
14/10/2026 à 05:15 (Paris) : Pinnacle sans marge, cotes 1,50–3,00, edge 3–12 %,
première détection entre 15 min et 6 h du match, une mise fictive de 10 € par match,
cinq nouvelles mises maximum par jour. « Les paris » de sa fiche (Bilan › Stratégies) donne
ses sélections. Aucun appel API supplémentaire.

[Règles, audit historique défavorable et limites](strategie-chatgpt.md).

## Stratégies retirées

Plus de prise ni d'alerte, masquées sur la page Stratégies (« Afficher › Retirées » pour leur historique) :
4 Claude Défi le 19/11, puis 18 stratégies le 27/11/2026 : ROI négatif avec au moins 100 paris réglés (dont Claude
rejeu, JULES EDGE v1 et v2, Gemini Argon, Convergence ≥ 3) ou plus aucun pari (Grok 4 et 5, Optimisée + Polymarket,
Qwen). Le 27/11 à 18 h, jugées sur la CLV : ChatGPT v1, Grok 2, Opus Favoris et Cœur value retirées (CLV sous celle
de la règle principale, même au mieux) ; Claude Défi 4 réactivée (CLV +10,4 %, seule confirmée hors échantillon).
Liste, chiffres et leçons : [docs/historique/strategies-retirees.md](strategies-retirees.md) (`cotes/pauses.py`,
`RETIREES`). Règles d'origine : [Qwen](strategie-qwen.md), [Jules v1](strategie-jules.md),
[Jules v2](strategie-jules-v2.md).

## M3 MultiSport Value (analyse historique)

**Stratégies → M3 · MultiSport** présente un nouveau comparateur expérimental :
basket, baseball et handball ; Pinnacle/Betfair/Polymarket ; vainqueur,
handicap, total du match et total équipe extérieure ; cotes 1,30–3,00,
edge 2–12 %, contrôle conforme et référence fraîche. Sur le relevé figé
du 7 au 13/10, **69 paris réglés, +310,70 € à 10 € fictifs** (ROI +45,03 %),
contre +214,70 € pour le rejeu Claude. **Les règles M3 ont été choisies
après avoir vu les résultats : ce n'est pas une validation indépendante.**
Plusieurs sélections du même match sont corrélées ; aucune rentabilité future
ne peut être déduite de ce chiffre.

Les nouvelles sélections M3 sont suivies uniquement à partir du **15/10/2026**
sur le site, avec un panneau qui affiche les matchs et les paris sélectionnés.
Voir [règles et limites](strategie-m3.md) et
[rapport chiffré](strategie-m3.json).

## Filtres à tester et mise Kelly (Bilan)

Mesures prises à l'enregistrement du pari, **descriptives, jamais appliquées** : TRJ du marché chez le bookmaker
français (`comparaison.taux_retour`), limite de mise de Pinnacle (liquidité du marché sharp) et mouvement de la cote
juste de Pinnacle sur 10 à 60 minutes (`cotes/mouvement.py`, ancres gardées dans le cache Actions à côté de la
reprise). Le pari garde aussi l'âge réel du prix Pinnacle (`age_prix_pinnacle_s`, en-tête `Age` du cache Cloudflare) :
`lu_reference` n'est que l'heure de notre lecture. Seul le mouvement sert aussi de **garde-fou** : une cote Pinnacle de
référence strictement inchangée depuis 10 minutes ou plus (copie de cache figée) rend l'opportunité suspecte
(« cote Pinnacle figée »), pour Pinnacle et pour le Consensus qui la contient. Le Bilan compare le ROI et la CLV par tranche (`simulation.bilan_filtres`). Les anciens paris n'ont pas ces
mesures : les tranches se remplissent au fil des nouveaux paris. Le Bilan montre aussi une mise **Kelly ¼** (bankroll
fictive 1 000 €, 2 % maximum) calculée sur les mêmes paris, à côté des 10 € fixes, ainsi que la part des paris qui
battent la clôture et le profil horaire des détections par bookmaker. Il montre enfin le ROI avec une **mise plafonnée par match** (10, 20 et 30 €, `simulation.bilan_plafond`) : plusieurs paris d'un même match sont corrélés, et un ROI qui ne tient que sans plafond repose sur quelques matchs chargés.

## Claude Opus · Valeur solide (et trois déclinaisons)

Stratégies de Claude, suivies dès le **3/11/2026 à 00:00 UTC**, figées au lancement. Valeur solide : références sharp lues depuis
≤ 180 s, Betclic, Unibet, PMU ou NetBet, cote 1,60–3,50, écart 4–15 %, match dans les 12 h, ni score exact ni
mi-temps/fin. Choisie sur la construction (7–22/10), validée une seule fois (23/10–2/11 : 136 paris, ROI +2,9 %,
CLV +4,2 %). Déclinaisons plus ciblées : Favoris réguliers (cote 1,60–2,20), Hors football, Handicaps.
[Méthode, candidates et limites](strategie-claude-opus.md).

## Claude Signal · Double avis et Prix frais

Deux stratégies de Claude, suivies dès le **12/11/2026 à 00:00 UTC**, figées au lancement. Double avis : Pinnacle et
Polymarket donnent chacun au moins 2 % sur la même cote française. Prix frais : prix Pinnacle de moins de 400 s, sans
mouvement contraire. Cote 1,30–5,00, écart 2–15 %, tous les bookmakers sauf OlyBet. Rejeu du 18/10 au 10/11 : CLV par
match +3,1 % (96 matchs) et +2,0 % (228 matchs), contre +0,3 % sans le signal. Seuils fixés en regardant ces
périodes : pas une validation indépendante. [Mesures et limites](strategie-claude-signal.md).

## Claude · PMU régulier
Stratégie de Claude, suivie dès le **13/11/2026 à 02:00 UTC**, figée au lancement : PMU, référence Pinnacle ou
Polymarket, cote 1,50–3,00, écart 2–7 %, ni score exact ni mi-temps/fin. PMU est le seul bookmaker dont la CLV par
match reste positive sur les trois tiers du 10/10 au 12/11 (+0,7 %, 756 matchs). Choisie parmi 102 sous-ensembles :
pas une validation. [Mesures et limites](strategie-claude-pmu.md).

## Claude · Drop Pinnacle
Stratégie « dropping odds » de Claude, suivie dès le **18/11/2026 à 05:00 UTC**, figée au lancement et inscrite au
protocole : Pinnacle seul, probabilité juste de Pinnacle en hausse d'au moins 3 % sur 10 à 60 min (cote en chute),
cote 1,40–4,00, écart 2–10 %, tous les bookmakers sauf OlyBet. Limite : la cote Pinnacle peut avoir jusqu'à 15 min
de retard (cache). [Règle, origine et limites](strategie-claude-drop.md).

## Claude · Drop z-score

Variante de Drop Pinnacle, suivie dès le 18/11/2026 à 8 h : même règle, plus une chute inhabituelle pour son marché (z-score ≥ 2 face aux mouvements Pinnacle du même type de marché). Détails : [docs/historique/strategie-claude-drop.md](strategie-claude-drop.md).

## Optimisée 19/11

Suivie dès le 19/11/2026 à 18 h, issue de l'analyse de tous les paris
([docs/historique/analyse-paris-19-11.md](analyse-paris-19-11.md)) : cote ≤ 5, écart ≥ 3 %, sans Winamax ni OlyBet, sans
volley ni total au basket, au plus 24 h avant le match, une mise par cote. Variante « + Polymarket » : Pinnacle
seulement, Polymarket voit aussi un écart ≥ 5 %. Les notifications proposent depuis le même jour une mise Kelly 1/8
sur l'avantage compté, calculée sur une bankroll automatique (`cotes/alertes/bankroll.py`). **La même règle s'applique à la prise et à tous les bilans du site**, comme le plafond de cote
du 11/11 (`simulation.motif_hors_regle`) : les anciens paris hors règle sont archivés dans `hors_plafond.json`.
Depuis le 30/11, seuls les écarts ≥ 4 % sont joués (les autres sont « observés » : pris, réglés, ni alertés ni
comptés). Depuis le 1/12 à 18 h UTC, Betclic est joué à écart ≥ 10 % et Winamax est repris, joué s'il est repéré par
2 sources ou plus ([analyse du 1/12](../analyses-filtres/2026-12-01-winamax-betclic.md)).
[Règle, chiffres et limites](../strategie-optimisee.md).

## Néon 1, 2 et 3

Règles de Néon (rapport du 19/11/2026), suivies dès le 20/11/2026 à 1 h, sans rejeu : PMU, Betclic ou Unibet,
cote ≤ 4, au plus 24 h avant le match (Néon 2 : 12 h), un seul pari par match. Néon 1 (Socle) : Pinnacle, Betfair ou Matchbook,
écart 4–25 %. Néon 2 (Sniper) : mêmes références, écart 6–25 %. Néon 3 (Consensus) : référence Consensus, écart 2,5–25 %.
[Règles, chiffres de validation et limites](strategie-neon.md).
## Avis d'analyste

Chaque fiche de stratégie porte un verdict (« Fiable », « Prometteur mais pas prouvé », « Chance ou yo-yo », « Trop
tôt pour juger »), ce qu'il faut en faire, et six questions cochées : assez de recul, gain, gain qui ne tient pas à
la chance, cotes qui battent la clôture, régularité, indépendance des grosses cotes (`cotes/analyste.py`). « Fiable »
= six oui. La probabilité que le gain soit un hasard est calculée sans tirage à partir de 30 matchs (point-selle,
même résultat que 10 000 rééchantillons à 0,25 point près) : la construction du site est passée de 54 s à 10 s.

## Note des stratégies sur 100

**Stratégies → Classer par « Note /100 »** (tri par défaut). Version 2 (8/11/2026) : calculée **par match**
(plusieurs paris sur un même match comptent pour un seul match) : rentabilité prudente /25, robustesse /20 (ROI sans
les meilleurs matchs, part du meilleur match), valeur (CLV par match) /25, régularité /15, solidité /15.
[Formule et lecture](notation-strategies.md).

## Stratégies recommandées

En haut de **Stratégies** : les **Recommandées**, liste stable revue tous les 7 jours (critères version 2 du
16/11/2026 : ≥ 50 matchs, clôture Pinnacle connue pour ≥ 50 % des paris, CLV Pinnacle positive après correction de
Holm sur toutes les stratégies, rendement pas nettement sous la CLV, ROI positif, pas de doublon ; classées par borne
basse de la CLV ; une recommandée ne sort que si elle échoue un critère ou est dépassée de 0,5 point), chacune avec sa date
d'entrée et son résultat depuis. Puis les **Fusions**, stratégies à part aux membres figés : Fusion 1 réunit les trois
recommandées du 8/11/2026 (un pari par match, suivie depuis le 8/11/2026 à 9 h) ; à chaque révision qui change la
liste, une nouvelle fusion (Fusion 2, 3…) est créée automatiquement avec les recommandées du jour. [Critères, choix et limites](../recommandees.md).

## Fiabilité des cotes justes selon la cote

[Étude de calibration](../etude-longues-cotes.md) (2/11/2026, 3 689 paris uniques réglés) : jusqu'à une cote de 5,
les cotes justes sont exactes à quelques pour cent près ; au-delà, elles surestiment la probabilité de gain
d'environ moitié (score exact, mi-temps/fin et cotes classiques de 5 à 10).


## Ajouter une stratégie

**Gelé depuis le 20/11/2026** : plus aucune stratégie ni inscription au protocole. Seule la règle principale est
jugée ([docs/regle-principale.md](../regle-principale.md)) ; `tests/test_regle_principale.py` bloque le registre.

1. **Un fichier** `cotes/strategie_x.py` : le dictionnaire de la règle (`cle`, `nom`, `court`, `debut`, `version`,
   `mise`, `regles`) et son sélecteur décoré par `@figer_selecteur("x")` (`cotes/decisions.py`), qui fige chaque
   décision à la prise.
2. **Son entrée** : l'ajouter à `VARIANTES` et calculer sa sélection dans `selections_prudentes`
   (`cotes/strategies_prudentes.py`, comme Claude · PMU régulier). Le registre `cotes/strategies/registre.py` la
   reprend tout seul (cases des notifications, sélections du site) ; une nouvelle famille s'y déclare avec sa doc
   (`DOCS_FAMILLES`).
3. **Sa doc** `docs/strategie-x.md` : règles, date de lancement, ce que le rejeu ne prouve pas.
4. **Son inscription au protocole**, avant toute prise :
   `python scripts/protocole.py --inscrire x --donnees donnees` (`docs/protocole.md`).

Les cinq fichiers sous empreinte (`strategie_jules_v2.py`, `strategie_commune.py`, `strategie_jules.py`,
`correspondance.py`, `decisions.py`) ne se modifient pas ; une règle lancée ne change plus (`tests/test_protocole.py`).

## Laboratoire de comparaison

**Stratégies** affiche les 36 règles, Claude et ChatGPT V1 dans un tableau triable
avec effectifs, réussite, ROI, gains, pertes, gain net et graphique comparatif.
Le laboratoire détaillé reste accessible sous ce tableau. Il compare 36 règles avec un découpage chronologique et
suit leurs nouvelles sélections à partir du 14/10/2026 à 14 h (Paris).
Aucune candidate ne satisfait le protocole initial : aucune rentabilité future
n'est annoncée. La V1 reste un témoin expérimental, pas une stratégie validée.
Les simulations se recoupent et leurs mises ne s'additionnent pas.

[Résultats et limites](comparaison-strategies.md) ·
[Protocole figé](../protocole-comparaison.md) ·
[Notebook exécuté](../../notebooks/comparaison-strategies.ipynb).

## Gemini Argon

[Critères et audit de Gemini Argon V1](strategie-gemini.md), suivie depuis
le 14 octobre à 20 h (Paris), dans Bilan, Stratégies et Paris. Rentabilité non démontrée.

## Eden

**Bilan → Eden** et **Stratégies → Eden** suivent les nouvelles détections depuis
le **19 octobre 2026 à 20 h (Paris)**. Pinnacle et Polymarket, cotes 1,30–2,00,
edge 2–12 %, 30 minutes à 24 heures avant le match, une mise fictive de 10 €
par bookmaker français et par match. Le rejeu est positif sur la validation et
sur le test du 17–19 octobre. Cela ne démontre pas une rentabilité future.
[Règles et limites](strategie-eden.md).

