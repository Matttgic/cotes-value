"""Opportunités automatiques de la page Euria (dépôt Euria, GitHub Pages) : milieux et conversions de freebets.

Calculées à chaque cycle avec les cotes françaises du cycle et les garde-fous des surebets (cotes/surebets.py ›
``candidates`` : cote lue depuis moins de 10 min, match pas commencé, cote proche de sa cote juste, intitulé contrôlé,
match relié à sa rencontre de référence). Écrit ``donnees/euria.json`` ; le site en publie la partie à venir dans
``euria.json`` (même origine que la page Euria, https://matttgic.github.io), que la page lit.

Milieux. « Plus de L1 » chez un bookmaker et « Moins de L2 » chez un autre, L1 < L2 (demi-lignes) ; handicaps :
domicile à h1 et extérieur à h2, h1 > h2 (écart domicile − extérieur entre −h1 et −h2). Les deux paris gagnent si le
résultat tombe entre les deux lignes. Avec les probabilités justes de la référence à chaque ligne, p1 = P(Plus de L1)
et p2 = P(Moins de L2) :

    P(milieu) = p1 + p2 − 1
    espérance = m1 × (c1 × p1 − 1) + m2 × (c2 × p2 − 1)

L'espérance d'un milieu est la somme de celles de ses deux paris. Quand Pinnacle n'a pas l'une des deux lignes, sa
probabilité est estimée (``estime``) : Poisson pour les totaux de buts (football, hockey) à partir de la ligne connue
la plus proche, loi normale ajustée sur au moins deux lignes connues ailleurs (écart-type élargi, ``FACTEUR_SIGMA``).
Mises « équilibrées » (même retour hors du milieu), 100 € au total. Gardés : les deux cotes justes connues, une
probabilité de milieu positive, une espérance d'au moins ``SEUIL_SUIVI``, pas une échelle de lignes alternatives
(``LARGEUR_MAX``) ; tous, même plusieurs par match (paires de lignes différentes), classés par espérance. En value :
espérance positive et chance d'un modèle vérifié (``MODELES_FIABLES`` : deux lignes chez la référence, Poisson, ou ligne
d'une autre référence d'accord avec le pivot, ``TOLERANCE_REFERENCES``). Les paris joueurs (« Plus de » 6,5 rebonds
et « Moins de » 8,5 du même joueur) donnent aussi des milieux (``familles_joueurs``), réglés avec la feuille de match
ESPN des paris joueurs fictifs (``paris_joueurs_a_regler``, ``regler_joueur``).

Conversions de freebets. Pour chaque bookmaker B et chaque issue d'un marché complet (1N2, vainqueur, les deux
équipes marquent, handicaps et totaux à demi-ligne ; 1N2 aussi contre la double chance des deux autres issues), le
freebet joué chez B, les autres issues couvertes aux meilleures cotes françaises du cycle (S = Σ 1/cote de couverture) :

    freebet (mise non rendue) : gain garanti / freebet = (cote − 1) × (1 − S)
    pari remboursé si perdant : gain garanti / mise = cote − 1 − (cote − 0,75) × S   (remboursement compté 75 %)

Les ``CONVERSIONS_PAR_BOOK`` meilleures de chaque calcul, un pari par match, sont publiées ; la page refait les mises
pour le montant saisi. Un marché dont les cotes feraient un surebet suspect (règles de cotes/surebets.py) ou dont les
probabilités justes ne font pas 1 est écarté (``marche_credible``).
"""
from __future__ import annotations

import hashlib
import math
from datetime import datetime, timedelta
from itertools import product
from statistics import NormalDist, median

from . import correspondance as CORR
from . import surebets as SB
from .joueurs import cle_joueur

TOTAL = 100.0
MILIEUX_MAX = 300                 # milieux en value publiés (poids de la page) ; tous sont suivis pour les Stats
# Milieux suivis (réglés, archivés, onglet Stats) jusqu'à cette espérance, en € pour 100 € : les milieux presque en
# value, de tous les sports, servent à choisir plus tard les critères (en value, seuls le basket et la NFL en donnaient
# vraiment). Ils sont marqués « hors value » (en_value faux) : jamais affichés, alertés ni comptés dans le bilan.
SEUIL_SUIVI = -2.0
CONVERSIONS_PAR_BOOK = 8
VALEUR_REMBOURSEMENT = 0.75
# Seuil d'alerte Pushover : descendu de 2 % à 1 % le 04/12/2026 (à 2 %, 0 alerte partie sur les modèles exacts).
SEUIL_ALERTE_MILIEU = 0.01
GARDER_JOURS = 60
EPISODES_MAX = 10000              # milieux pas encore réglés (les réglés partent dans l'archive)
# Archive des milieux réglés, gardée pour toujours (choix des critères de milieux à partir des données) : un fichier
# par mois du match, donnees/euria_regles/AAAA-MM.json. Avant le 25/11, les réglés restaient parmi les 2000 épisodes
# de euria.json et les plus anciens disparaissaient ; le 25/11, un seul fichier euria_regles.json (60 jours), migré.
ARCHIVE_DOSSIER = "euria_regles"
ARCHIVE_ANCIENNE = "euria_regles.json"
REGLES_PUBLIES = 60
# euria-stats.json : tous les milieux réglés, une ligne par milieu (onglet Stats de la page Euria, filtres et
# découpages faits dans le navigateur). Colonnes dans l'ordre de STATS_COLONNES.
STATS_COLONNES = ("debut", "match", "sport", "ligue", "marche", "periode", "largeur", "reference", "bookmakers", "cotes",
                  "esperance", "p_milieu", "estime", "milieu_100", "hors_100", "avance_h", "duree_min",
                  "esperance_derniere", "resultat_100", "tombe", "en_value", "modele", "joueur")
# Chance estimée quand Pinnacle n'a pas l'une des deux lignes : loi de Poisson ajustée sur la ligne connue la plus
# proche (totaux de buts du football ; hockey retiré le 04/12/2026 : 1/2,5 tombés, ROI −16,3 %, buts cage vide / OT),
# sinon loi normale ajustée sur au moins LIGNES_NORMALE_MIN lignes connues du match.
POISSON = {("football", "TOTAL"), ("football", "TOTAL_DOM"), ("football", "TOTAL_EXT")}
POISSON_FIABLES = frozenset({("football", "TOTAL")})   # seul vérifié (04/12 : 45 tombés / 44,8 attendus)
ECART_POISSON_MAX = 2.0           # buts entre la ligne estimée et la ligne connue
ECART_NORMALE_MAX = 1.0           # en écarts-types, hors de l'intervalle des lignes connues
# Audit du 04/12/2026 : le facteur 1,6 / 1,8 du 29/11 ne s'appliquait qu'à la jambe estimée, ce qui inventait 5× à 8×
# trop de probabilité dans les queues tout en écrasant les milieux centrés ; de plus, sur la NBA post-29/11, le sigma
# brut colle déjà aux scores réels (z_sd = 0,94 sur HANDICAP, 0,97 sur TOTAL). Retiré ; remplacé par un ajustement
# z(x) sur au moins LIGNES_NORMALE_MIN lignes, un plancher physique SIGMA_MIN et une différence cohérente S(bas)−S(haut).
FACTEUR_SIGMA: dict[tuple[str, str], float] = {}
LIGNES_NORMALE_MIN = 5
SIGMA_MIN = {("basket", "HANDICAP"): 10.0, ("basket", "TOTAL"): 13.0,
             ("football_americain", "HANDICAP"): 10.0, ("football_americain", "TOTAL"): 9.0,
             ("rugby", "HANDICAP"): 10.0, ("rugby", "TOTAL"): 9.0,
             ("handball", "HANDICAP"): 3.5, ("handball", "TOTAL"): 4.0}
# Modèles dont la chance du milieu s'est vérifiée sur les milieux réglés : les deux lignes chez une référence fiable,
# Poisson sur les totaux de buts du football, ou une autre référence fiable d'accord avec le pivot. Un milieu estimé
# par la loi normale reste suivi (réglé, archivé, onglet Stats) mais n'est pas en value tant qu'il n'est pas vérifié.
MODELES_FIABLES = frozenset({"pinnacle", "poisson", "autre_reference"})
# Références fiables pour la mise en jeu d'un milieu (Polymarket exclu seul et en autre_reference : −11,4 % UPM le 04/12).
REFERENCES_FIABLES = frozenset({"Pinnacle", "Matchbook", "Smarkets", "Betfair"})
# Ligne absente chez la référence du match : sa chance est prise chez une autre référence (bourses Matchbook, Smarkets,
# Betfair, Polymarket ; Pinnacle quand une autre référence sert de pivot), modèle « autre_reference », seulement si les
# deux références ont au moins une ligne en commun et sont d'accord sur chacune à TOLERANCE_REFERENCES près.
TOLERANCE_REFERENCES = 0.03
# Bookmakers lus seulement pour les données (suivi, archive, onglet Stats) : pas de compte chez eux, leurs milieux ne
# sont jamais en value (ni affichés, ni alertés, ni comptés dans le bilan), ni dans les conversions de freebets.
NON_JOUES = SB.NON_JOUES
# Bookmakers exclus du jeu des milieux (Vbet en données seules + OlyBet exclu de la stratégie jouée).
BOOKS_EXCLUS_JEU = NON_JOUES | frozenset({"OlyBet"})
# Filtres de jeu Phase A (04/12/2026) : espérance ≥ 0,5 %, coût hors milieu ≤ 20 €/100 € (faible sensibilité aux
# erreurs de modèle), cote minimale ≥ 1,35 sur chaque jambe.
ESPERANCE_MIN_JEU = 0.5
HORS_MIN_JEU = -20.0
COTE_MIN_JEU = 1.35
# Mise conseillée sur un milieu : ¼ Kelly sur gain binaire (milieu vs hors), plafonné à 10 % de la bankroll ET à
# 1,5 % de risque hors du milieu (cotes/alertes/promos.py).
KELLY_MILIEU = 0.25
PLAFOND_BANKROLL_MILIEU = 0.10
RISQUE_HORS_MAX = 0.015
# Milieux dynamiques (couverture d'un pari HANDICAP/TOTAL déjà pris quand la ligne a bougé en notre faveur) :
# garanti (freeroll) dès hors_100 >= 0 ; sinon couverture +EV si hors_100 >= −12 €, EV >= +1 % et marge couverture ≤ 3 %.
HORS_MIN_DYNAMIQUE = -12.0
ESPERANCE_MIN_DYNAMIQUE = 1.0
ECART_COUVERTURE_MIN = -0.03
# Paris joueurs (points, rebonds, passes… ; cotes/joueurs.py) : mêmes milieux, « Plus de » une ligne et « Moins de »
# une ligne plus haute du même joueur. Ligne absente chez la référence : Poisson seulement pour les statistiques qui
# en sont proches (paris joueurs fictifs réglés au 29/11 : dispersion autour de Poisson 0,9 à 1,1 pour les passes et
# rebonds au basket, les passes et points au hockey ; 1,45 pour les points au basket, pas estimés). Modèle
# « poisson_joueur », pas encore vérifié sur des milieux : suivi, jamais en value.
POISSON_JOUEURS = {("basket", "JOUEUR:Assists"), ("basket", "JOUEUR:Rebounds"), ("hockey", "JOUEUR:Assists"),
                   ("hockey", "JOUEUR:Points")}
UNITES_JOUEUR = {"Points": "points", "Rebounds": "rebonds", "Assists": "passes", "ThreePoints": "paniers à 3 points",
                 "PointsReboundsAssists": "points, rebonds et passes", "Goals": "buts", "ShotsOnGoal": "tirs cadrés"}
# Échelles de lignes alternatives : un milieu de plus de LARGEUR_MAX résultats entiers avec une cote sous COTE_MIN_LARGE
# est écarté (pas suivi). Au 29/11 : 60 % des milieux réglés, 68 % des pertes, 2 900 tombés pour 4 485 attendus.
LARGEUR_MAX = 10
COTE_MIN_LARGE = 1.25
UNITES = {"football": "buts", "hockey": "buts", "handball": "buts", "basket": "points", "football_americain": "points",
          "rugby": "points", "volley": "points", "badminton": "points", "tennis_de_table": "points"}


def _t(s) -> datetime | None:
    return SB._t(s)


def unite(marche: str, sport: str | None) -> str:
    if marche.startswith("JOUEUR:"):
        return UNITES_JOUEUR.get(marche[7:], "")
    if marche.startswith("JEUX_"):
        return "jeux"
    if marche.startswith("SETS_"):
        return "sets"
    return UNITES.get(sport or "", "")


def issues_ligne(marche: str) -> tuple[str, str] | None:
    """(issue qui gagne quand le résultat est haut, quand il est bas) d'un marché à demi-ligne ; None sinon."""
    return ("PLUS", "MOINS") if marche.startswith("JOUEUR:") else SB.DEMI_LIGNE.get(marche)


def bornes(marche: str, ligne_haute: float, ligne_basse: float) -> tuple[float, float]:
    """(bas, haut) du résultat X pour lequel les deux paris gagnent : X = total, ou écart domicile − extérieur pour
    un handicap (domicile à h gagne si X > −h, extérieur à h si X < −h)."""
    if marche.endswith("HANDICAP"):
        return -ligne_haute, -ligne_basse
    return ligne_haute, ligne_basse


# --------------------------------------------------------------------------- milieux

def _poisson_queue(lam: float, x: float) -> float:
    """P(X > x), X de Poisson de moyenne lam, x demi-entier."""
    k_max = math.floor(x)
    terme, cumul = math.exp(-lam), 0.0
    for k in range(k_max + 1):
        if k:
            terme *= lam / k
        cumul += terme
    return max(0.0, 1.0 - cumul)


def _lambda(x: float, p: float) -> float | None:
    """Moyenne de Poisson telle que P(X > x) = p (dichotomie)."""
    if not 0 < p < 1:
        return None
    bas, haut = 1e-6, 200.0
    for _ in range(80):
        mil = (bas + haut) / 2
        if _poisson_queue(mil, x) < p:
            bas = mil
        else:
            haut = mil
    return (bas + haut) / 2


def _survie(sport: str | None, marche: str, connus: dict[float, float]) -> tuple | None:
    """(S, modèle) : S(x) = P(X > x) estimée à partir des points connus {x: P(X > x)} de Pinnacle, avec la règle
    d'éloignement ; modèle = {"modele": "poisson"} ou {"modele": "normale", "mu", "sigma"}. None si on ne peut pas
    estimer."""
    if not connus:
        return None
    if (sport, marche) in POISSON or (sport, marche) in POISSON_JOUEURS:
        def s_poisson(x):
            x0 = min(connus, key=lambda c: (abs(c - x), c))
            if abs(x0 - x) > ECART_POISSON_MAX:
                return None
            lam = _lambda(x0, connus[x0])
            return _poisson_queue(lam, x) if lam else None
        return s_poisson, {"modele": "poisson_joueur" if marche.startswith("JOUEUR:") else "poisson"}
    if len(connus) < LIGNES_NORMALE_MIN or sport in ("football", "hockey"):
        return None                       # trop peu de lignes (winner's curse) ou écart de buts non normal
    N = NormalDist()
    pts = [(x, N.inv_cdf(1 - p)) for x, p in connus.items() if 0 < p < 1]
    if len(pts) < LIGNES_NORMALE_MIN:
        return None
    zm = sum(z for _, z in pts) / len(pts)
    xm = sum(x for x, _ in pts) / len(pts)
    # Régression de z = Φ⁻¹(1 − p) (bruité) sur x (ligne exacte) : évite le biais d'atténuation qui rétrécissait sigma.
    vx = sum((x - xm) ** 2 for x, _ in pts)
    if vx <= 0:
        return None
    pente = sum((x - xm) * (z - zm) for x, z in pts) / vx          # z = (x − mu) / sigma
    if not pente > 0:
        return None
    sigma = 1.0 / pente
    if sigma < SIGMA_MIN.get((sport or "", marche), 0.0):
        return None                                                 # ajustement dégénéré / trop étroit
    mu = xm - sigma * zm
    lo, hi = min(connus), max(connus)
    large = sigma * FACTEUR_SIGMA.get((sport, marche), 1.0)

    def s_normale(x):
        if x < lo - ECART_NORMALE_MAX * sigma or x > hi + ECART_NORMALE_MAX * sigma:   # éloignement : sigma ajusté
            return None
        return 1 - N.cdf((x - mu) / large)
    return s_normale, {"modele": "normale", "mu": round(mu, 2), "sigma": round(large, 2)}


def _connus(lignes: dict, marche: str) -> dict[float, float]:
    """Points connus de la survie S(x) = P(X > x) : X = total (Plus à L gagne si X > L) ou écart domicile −
    extérieur (domicile à h gagne si X > −h)."""
    haut_i, bas_i = issues_ligne(marche)
    out: dict[float, float] = {}
    for ligne, issues in lignes.items():
        x = -ligne if marche.endswith("HANDICAP") else ligne
        for issue, gagne_haut in ((haut_i, True), (bas_i, False)):
            p = next((j["proba_juste"] for j in issues.get(issue) or [] if j.get("proba_juste")), None)
            if p:
                out.setdefault(x, p if gagne_haut else 1 - p)
    return out


def _ordre_reference(nom: str) -> tuple:
    return (SB.ORDRE_REFERENCES.index(nom) if nom in SB.ORDRE_REFERENCES else len(SB.ORDRE_REFERENCES), nom)


def autres_references(index: dict, maintenant: datetime) -> dict[tuple, dict[str, dict]]:
    """Lignes des références qui ne servent pas de pivot au match, dans le sens du pivot : (pivot, rencontre, marché,
    période[, joueur]) -> autre référence -> {ligne: {issue: [{"proba_juste": p}]}} (forme de ``_connus``). Lignes
    fiables de l'association (``comparaison.indexer``, pas au prix prudent), lues depuis moins de ``SB.AGE_MAX``."""
    out: dict[tuple, dict[str, dict]] = {}
    for mid_fr, (nom, mid_ref, inverse) in SB.pivots(index).items():
        for autre, par_match in (index or {}).items():
            if autre == nom or not isinstance(par_match, dict):
                continue
            for r in (par_match.get(mid_fr) or {}).values():
                if not isinstance(r, dict) or r.get("prix_prudent") or not 0 < (r.get("proba_juste") or 0) < 1:
                    continue
                lu = _t(r.get("collecte"))
                if lu is None or abs(maintenant - lu) > SB.AGE_MAX:
                    continue
                x = {k: r.get(k) for k in ("marche", "periode", "ligne", "issue", "joueur", "domicile", "exterieur")}
                if not x["marche"] or not x["issue"]:
                    continue
                if bool(r.get("inverse")) != bool(inverse):         # autre référence -> match français -> pivot
                    x = SB.inverser(x)
                marche, issues = str(x["marche"]), issues_ligne(str(x["marche"]))
                if not issues or x["issue"] not in issues or not SB.demi_ligne(x["ligne"]):
                    continue
                g = (nom, mid_ref, marche, x["periode"],
                     *((cle_joueur(x.get("joueur")),) if marche.startswith("JOUEUR:") else ()))
                (out.setdefault(g, {}).setdefault(autre, {}).setdefault(round(float(x["ligne"]), 2), {})
                 .setdefault(x["issue"], [{"proba_juste": r["proba_juste"]}]))
    return out


def _completer(connus: dict[float, float], par_reference: dict[str, dict], marche: str) -> dict[float, tuple]:
    """Points {x: (P(X > x), référence)} des autres références aux lignes que le pivot n'a pas : seulement une
    référence qui a au moins une ligne commune avec le pivot et s'accorde avec lui sur chacune
    (``TOLERANCE_REFERENCES``)."""
    out: dict[float, tuple] = {}
    for autre in sorted(par_reference, key=_ordre_reference):
        pts = _connus(par_reference[autre], marche)
        communs = set(pts) & set(connus)
        if not communs or max(abs(pts[x] - connus[x]) for x in communs) > TOLERANCE_REFERENCES:
            continue
        for x, p in pts.items():
            if x not in connus:
                out.setdefault(x, (p, autre))
    return out


def _modele_fiable(modele_m: dict, sport: str | None, marche: str, reference: str | None) -> bool:
    """Vrai si le modèle et ses références sont validés pour la mise en jeu (Phase A, 04/12/2026)."""
    nom = modele_m.get("modele")
    if nom not in MODELES_FIABLES or reference not in REFERENCES_FIABLES:
        return False
    if nom == "poisson":
        return (sport, marche) in POISSON_FIABLES
    if nom == "autre_reference":
        autres = [r for r in str(modele_m.get("autre_reference") or "").split("/") if r]
        return bool(autres) and all(r in REFERENCES_FIABLES for r in autres)
    return True


def milieux(familles: dict, matchs: dict, maintenant: datetime, total: float = TOTAL,
            autres: dict | None = None) -> list[dict]:
    """Milieux du cycle, de la meilleure espérance à la moins bonne (``familles`` et ``matchs`` :
    ``surebets.candidates`` et ``familles_joueurs`` ; ``autres`` : ``autres_references``)."""
    groupes: dict[tuple, dict] = {}
    for fam, issues in familles.items():
        nom, mid, marche, periode, ligne = fam[:5]
        if issues_ligne(marche) and SB.demi_ligne(ligne):
            groupes.setdefault((nom, mid, marche, periode, *fam[5:]), {})[ligne] = issues
    meilleurs: dict[tuple, dict] = {}
    for g, lignes in groupes.items():
        nom, mid, marche, periode = g[:4]
        haut_i, bas_i = issues_ligne(marche)            # issue qui gagne quand X est haut (Plus, domicile), bas
        match = matchs.get((nom, mid)) or {}
        connus = _connus(lignes, marche)
        ailleurs = _completer(connus, (autres or {}).get(g) or {}, marche)
        survie, modele_estime = _survie(match.get("sport"), marche, connus) or (None, {})
        for l1, l2 in product(lignes, lignes):
            bas, haut = bornes(marche, l1, l2)
            if not bas < haut:
                continue
            a = SB._meilleures(lignes[l1].get(haut_i) or [])
            b = SB._meilleures(lignes[l2].get(bas_i) or [])
            if not a or not b:
                continue
            a, b = a[0], b[0]
            if math.floor(haut) - math.ceil(bas) + 1 > LARGEUR_MAX and min(a["cote"], b["cote"]) < COTE_MIN_LARGE:
                continue                                 # échelle de lignes alternatives (LARGEUR_MAX)
            # P(Plus de l1) = S(bas), P(Moins de l2) = 1 − S(haut) : le pivot, sinon une autre référence, sinon estimée
            p1 = connus.get(bas)
            p2 = None if haut not in connus else 1 - connus[haut]
            estime, prises = [], {}
            if p1 is None and bas in ailleurs:
                p1, prises[0] = ailleurs[bas]
            if p2 is None and haut in ailleurs:
                p2, prises[1] = 1 - ailleurs[haut][0], ailleurs[haut][1]
            if (p1 is None or p2 is None) and survie:
                if modele_estime.get("modele") == "normale":
                    # Cohérence stricte (bug du 04/12) : p_milieu = S(bas) − S(haut) sur la MÊME courbe normale,
                    # ancré à la jambe connue si une seule est estimée, pour ne jamais inventer de proba fantôme.
                    s_bas, s_haut = survie(bas), survie(haut)
                    if s_bas is None or s_haut is None or s_bas <= s_haut:
                        continue
                    delta = s_bas - s_haut
                    if p1 is None and p2 is None:
                        p1, p2 = s_bas, 1 - s_haut
                        estime.extend([0, 1])
                    elif p1 is None:
                        p1 = 1 - p2 + delta
                        estime.append(0)
                    else:
                        p2 = 1 - p1 + delta
                        estime.append(1)
                    if not (0 < p1 < 1 and 0 < p2 < 1):
                        continue
                else:
                    if p1 is None:
                        s = survie(bas)
                        p1 = s if s is not None and 0 < s < 1 else None
                        estime.append(0)
                    if p2 is None:
                        s = survie(haut)
                        p2 = 1 - s if s is not None and 0 < s < 1 else None
                        estime.append(1)
            if not p1 or not p2:
                continue
            c1, c2 = a["cote"], b["cote"]
            if any(not (SB.ECART_JUSTE_BAS <= c * p - 1 <= SB.ECART_JAMBE_MAX)
                   for i, (c, p) in enumerate(((c1, p1), (c2, p2))) if i in estime or i in prises):
                continue                                 # cote loin de sa cote estimée : mal lue ou modèle faux
            p_milieu = p1 + p2 - 1
            if p_milieu <= 0:
                continue                                 # cotes justes incohérentes entre les deux lignes
            m1 = total * c2 / (c1 + c2)
            m2 = total - m1
            hors = m1 * c1 - total
            esperance = m1 * (c1 * p1 - 1) + m2 * (c2 * p2 - 1)
            if esperance <= SEUIL_SUIVI:
                continue
            if estime:
                modele_m = modele_estime
            elif prises:
                modele_m = {"modele": "autre_reference", "autre_reference": "/".join(sorted(set(prises.values())))}
            else:
                modele_m = {"modele": "pinnacle"}
            cle_m = "|".join(str(x) for x in (*g, l1, l2))
            jambes = []
            for i, (j, ligne, p) in enumerate(((a, l1, p1), (b, l2, p2))):
                j = {**j, "ligne": ligne}
                if i in estime or i in prises:
                    j.update(proba_juste=round(p, 5), cote_juste=round(1 / p, 3), ecart=round(j["cote"] * p - 1, 4),
                             **({"estimee": True} if i in estime else {"reference": prises[i]}))
                jambes.append(j)
            joueur = {"joueur": a.get("joueur") or b.get("joueur"), "cle_joueur": g[4]} if len(g) > 4 else {}
            jouable = not ({a["bookmaker"], b["bookmaker"]} & BOOKS_EXCLUS_JEU)
            en_val = (esperance >= ESPERANCE_MIN_JEU and hors >= HORS_MIN_JEU and min(c1, c2) >= COTE_MIN_JEU
                      and _modele_fiable(modele_m, match.get("sport"), marche, nom) and jouable)
            meilleurs[cle_m] = {
                "id": hashlib.sha1(cle_m.encode()).hexdigest()[:16], "cle": cle_m,
                "detecte": maintenant.isoformat(timespec="seconds"), **match,
                "match": f'{match.get("domicile")} – {match.get("exterieur")}', "reference": nom, "marche": marche,
                "periode": periode, **joueur, "ecart": marche.endswith("HANDICAP"),
                "unite": unite(marche, match.get("sport")),
                "bornes": [bas, haut], "de": math.ceil(bas), "a": math.floor(haut),
                "jambes": jambes, "estime": bool(estime), **modele_m, "lignes_connues": len(connus),
                "p_milieu": round(p_milieu, 4), "p_dessous": round(1 - p1, 4), "p_dessus": round(1 - p2, 4),
                "mises_100": [round(m1, 2), round(m2, 2)], "milieu_100": round(m1 * c1 + m2 * c2 - total, 2),
                "hors_100": round(hors, 2), "esperance_100": round(esperance, 2), "jouable": jouable,
                "en_value": en_val}
    return sorted(meilleurs.values(), key=lambda x: -x["esperance_100"])


def cle_match_milieu(m: dict) -> str:
    """Identifiant de match d'un milieu (dédoublonnage : un seul milieu joué / alerté par match)."""
    cle = str(m.get("cle") or "")
    parties = cle.split("|")
    if len(parties) >= 2 and parties[0] and parties[1]:
        return f"{parties[0]}|{parties[1]}"
    return f'{m.get("reference") or ""}|{m.get("match") or ""}|{m.get("debut") or ""}'


def un_par_match(liste: list[dict]) -> list[dict]:
    """Un seul milieu par match, celui de meilleure espérance."""
    meilleur: dict[str, dict] = {}
    for m in liste:
        k = cle_match_milieu(m)
        if k not in meilleur or (m.get("esperance_100") or -1e9) > (meilleur[k].get("esperance_100") or -1e9):
            meilleur[k] = m
    return sorted(meilleur.values(), key=lambda x: -(x.get("esperance_100") or 0))


def mise_milieu(m: dict, bankroll: float) -> float:
    """Mise totale conseillée sur un milieu : ¼ Kelly sur gain binaire (milieu_100 vs hors_100), plafonnée à
    ``PLAFOND_BANKROLL_MILIEU`` (10 %) de la bankroll et à ``RISQUE_HORS_MAX`` (1,5 %) de perte hors milieu.
    Minimum 10 € si la bankroll est d'au moins 100 €."""
    if not (isinstance(bankroll, (int, float)) and bankroll > 0):
        return 10.0
    ev = float(m.get("esperance_100") or 0) / 100.0
    g = float(m.get("milieu_100") or 0) / 100.0
    perte = -float(m.get("hors_100") or 0) / 100.0
    if perte <= 0:                                         # milieu garanti (freeroll) : plafond bankroll
        frac = PLAFOND_BANKROLL_MILIEU
    elif ev <= 0 or g <= 0:
        return 0.0
    else:
        kelly = KELLY_MILIEU * ev / (g * perte)
        frac = min(kelly, PLAFOND_BANKROLL_MILIEU, RISQUE_HORS_MAX / perte)
    brut = bankroll * frac
    return max(10.0, round(brut)) if bankroll >= 100 else round(brut, 2)


def _match_pari(p: dict, piv: dict, matchs: dict) -> tuple[str, object, bool] | None:
    """Relie un pari ouvert au (pivot, mid_ref, inversé) du cycle : par match_id d'abord, puis par sport/heure/noms."""
    hit = piv.get(p.get("match_id"))
    if hit is not None:
        return hit
    t_p, sp = _t(p.get("debut")), p.get("sport")
    dom, ext = p.get("domicile"), p.get("exterieur")
    if not (t_p and sp and dom and ext):
        return None
    meilleur = None
    for (nom, mid), m in matchs.items():
        if m.get("sport") != sp:
            continue
        t_m = _t(m.get("debut"))
        if t_m is None or abs((t_m - t_p).total_seconds()) > 7200:
            continue
        d_m, e_m = m.get("domicile"), m.get("exterieur")
        if not (d_m and e_m):
            continue
        dir_s = min(CORR.ressemblance(dom, d_m), CORR.ressemblance(ext, e_m))
        inv_s = min(CORR.ressemblance(dom, e_m), CORR.ressemblance(ext, d_m))
        score, inv = (dir_s, False) if dir_s >= inv_s else (inv_s, True)
        if score >= 0.85 and (meilleur is None or score > meilleur[0]):
            meilleur = (score, nom, mid, inv)
    return (meilleur[1], meilleur[2], meilleur[3]) if meilleur else None


def _connus_reference(index: dict, nom: str, mid: object, marche: str, periode: object,
                      connus_familles: dict[float, float]) -> dict[float, float]:
    """Points S(x) = P(X > x) de la référence du match : ceux des familles du cycle, complétés par toutes les lignes
    de la référence dans ``index`` (utile en milieu dynamique quand les bookmakers français ont retiré l'ancienne ligne)."""
    out = dict(connus_familles)
    haut_i, bas_i = issues_ligne(marche)
    for par_cle in (index.get(nom) or {}).values():
        if not isinstance(par_cle, dict):
            continue
        for k, r in par_cle.items():
            if not isinstance(r, dict) or r.get("match_id") != mid or r.get("prix_prudent"):
                continue
            p = r.get("proba_juste")
            if not (isinstance(p, (int, float)) and 0 < p < 1):
                continue
            if not (isinstance(k, tuple) and len(k) >= 4):
                continue
            km, kp, kl, ki = k[0], k[1], k[2], k[3]
            if kp != periode or not SB.demi_ligne(kl):
                continue
            if r.get("inverse"):
                x_inv = SB.inverser({"marche": km, "periode": kp, "ligne": kl, "issue": ki})
                km, kl, ki = x_inv["marche"], x_inv["ligne"], x_inv["issue"]
            if km != marche or ki not in (haut_i, bas_i):
                continue
            x = -float(kl) if marche.endswith("HANDICAP") else float(kl)
            out.setdefault(x, p if ki == haut_i else 1 - p)
    return out


def milieux_dynamiques(paris_ouverts: list[dict], familles: dict, matchs: dict, index: dict,
                       maintenant: datetime, total: float = TOTAL) -> list[dict]:
    """Détecte les couvertures en milieu (« steam middles ») sur des paris HANDICAP/TOTAL déjà pris et à venir :
    quand la ligne a bougé en notre faveur, une couverture chez un autre bookmaker crée soit un milieu garanti
    (``hors_100 >= 0``, freeroll), soit un milieu peu cher et +EV (``hors_100 >= HORS_MIN_DYNAMIQUE``,
    ``esperance_100 >= ESPERANCE_MIN_DYNAMIQUE``, marge de la couverture ≤ 3 %). Un seul meilleur milieu par pari."""
    if not paris_ouverts or not familles:
        return []
    groupes: dict[tuple, dict] = {}
    for fam, issues in familles.items():
        nom, mid, marche, periode, ligne = fam[:5]
        if issues_ligne(marche) and SB.demi_ligne(ligne):
            groupes.setdefault((nom, mid, marche, periode), {})[ligne] = issues
    piv = SB.pivots(index)
    out: list[dict] = []
    for p in paris_ouverts:
        marche = str(p.get("marche") or "")
        issues_m = issues_ligne(marche)
        if not issues_m or marche.startswith("JOUEUR:") or not SB.demi_ligne(p.get("ligne")):
            continue
        debut = _t(p.get("debut"))
        c1 = p.get("cote")
        if debut is None or debut <= maintenant or not isinstance(c1, (int, float)) or isinstance(c1, bool) or c1 <= 1:
            continue
        lien = _match_pari(p, piv, matchs)
        if lien is None:
            continue
        nom, mid, inverse = lien
        pr = SB.inverser(p) if inverse else p
        m_ref, periode, issue_p = str(pr["marche"]), pr.get("periode"), pr.get("issue")
        l_p = round(float(pr["ligne"]), 2)
        haut_i, bas_i = issues_ligne(m_ref)
        if issue_p not in (haut_i, bas_i):
            continue
        lignes = groupes.get((nom, mid, m_ref, periode))
        if not lignes:
            continue
        match = matchs.get((nom, mid)) or {}
        connus = _connus_reference(index, nom, mid, m_ref, periode, _connus(lignes, m_ref))
        survie = (_survie(match.get("sport"), m_ref, connus)[0]
                  if (match.get("sport"), m_ref) in POISSON_FIABLES else None)
        est_haut = issue_p == haut_i
        issue_couv = bas_i if est_haut else haut_i
        meilleur = None
        for l_c, iss_c in lignes.items():
            l1, l2 = (l_p, l_c) if est_haut else (l_c, l_p)
            bas, haut = bornes(m_ref, l1, l2)
            if not bas < haut:
                continue
            cand = [j for j in SB._meilleures(iss_c.get(issue_couv) or [])
                    if j.get("bookmaker") not in BOOKS_EXCLUS_JEU and j.get("bookmaker") != p.get("bookmaker")]
            if not cand:
                continue
            j = cand[0]
            c2 = j["cote"]
            m1_100 = total * c2 / (c1 + c2)
            m2_100 = total - m1_100
            hors = m1_100 * c1 - total
            mil = m1_100 * c1 + m2_100 * c2 - total
            garanti = hors >= -1e-9
            # Probabilités actuelles (modèles fiables uniquement : 2 lignes référence ou Poisson football TOTAL)
            p_haut = connus.get(bas) if bas in connus else (survie(bas) if survie else None)
            s_haut = connus.get(haut) if haut in connus else (survie(haut) if survie else None)
            p_bas = None if s_haut is None else 1 - s_haut
            p1_now, p2_now = (p_haut, p_bas) if est_haut else (p_bas, p_haut)
            p_mil = (p_haut + p_bas - 1) if (p_haut and p_bas and nom in REFERENCES_FIABLES) else None
            if p_mil is not None and p_mil <= 0:
                p_mil = None
            ecart_couv = (c2 * p2_now - 1) if p2_now else j.get("ecart")
            ev_100 = (m1_100 * (c1 * p1_now - 1) + m2_100 * (c2 * p2_now - 1)) if p_mil is not None else None
            if not garanti:
                if (hors < HORS_MIN_DYNAMIQUE or ev_100 is None or ev_100 < ESPERANCE_MIN_DYNAMIQUE
                        or ecart_couv is None or ecart_couv < ECART_COUVERTURE_MIN):
                    continue
            pid = str(p.get("id") or f'{p.get("bookmaker")}|{p.get("match_id")}|{l_p}')
            cle_d = f"dyn|{pid}|{j['bookmaker']}|{l_c}"
            pari_init = {"bookmaker": p.get("bookmaker"), "issue": issue_p, "ligne": l_p, "cote": round(c1, 3),
                         "pari": p.get("pari") or SB.libelle_pari(p), "mise_initiale": p.get("mise_kelly")}
            couv = {**j, "ligne": l_c}
            item = {
                "id": hashlib.sha1(cle_d.encode()).hexdigest()[:16], "cle": cle_d, "pari_id": pid,
                "detecte": maintenant.isoformat(timespec="seconds"), **match,
                "match": f'{match.get("domicile")} – {match.get("exterieur")}', "reference": nom,
                "marche": m_ref, "periode": periode, "ecart": m_ref.endswith("HANDICAP"),
                "unite": unite(m_ref, match.get("sport")), "bornes": [bas, haut],
                "de": math.ceil(bas), "a": math.floor(haut), "garanti": garanti,
                "pari_initial": pari_init, "couverture": couv, "jambes": [pari_init, couv],
                "ratio_couverture": round(c1 / c2, 4), "mises_100": [round(m1_100, 2), round(m2_100, 2)],
                "milieu_100": round(mil, 2), "hors_100": round(hors, 2),
                "p_milieu": round(p_mil, 4) if p_mil is not None else None,
                "esperance_100": round(ev_100, 2) if ev_100 is not None else None,
                "ecart_couverture": round(ecart_couv, 4) if ecart_couv is not None else None}
            cle_tri = (garanti, ev_100 if ev_100 is not None else hors, hors)
            if meilleur is None or cle_tri > meilleur[0]:
                meilleur = (cle_tri, item)
        if meilleur is not None:
            out.append(meilleur[1])
    return sorted(out, key=lambda x: (not x["garanti"], -(x["esperance_100"] if x["esperance_100"] is not None else x["hors_100"])))


def familles_joueurs(francais: list[dict], index: dict, maintenant: datetime,
                     controle: tuple[dict, dict] | None = None) -> tuple[dict, dict]:
    """Familles des paris joueurs à demi-ligne (``surebets.candidates`` les laisse de côté) : (référence, rencontre,
    marché, période, ligne, joueur) -> issue -> jambes ; mêmes garde-fous (``SB._raison``). Un pari joueur ne change
    pas avec le sens du match : seuls les noms des équipes sont mis dans le sens de la référence."""
    piv = SB.pivots(index)
    familles: dict[tuple, dict] = {}
    matchs: dict[tuple, dict] = {}
    for l in francais:
        marche = str(l.get("marche") or "")
        if not marche.startswith("JOUEUR:") or str(l.get("periode") or "").endswith("?") or SB.hors_perimetre_anj(l):
            continue
        joueur = cle_joueur(l.get("joueur"))
        p = piv.get(l.get("match_id"))
        if not joueur or p is None or l.get("issue") not in ("PLUS", "MOINS") or not SB.demi_ligne(l.get("ligne")):
            continue
        nom, mid_ref, inverse = p
        juste = (index.get(nom) or {}).get(l["match_id"], {}).get(SB.cle(l))
        if SB._raison(l, juste, maintenant, controle):
            continue
        fam = (nom, mid_ref, marche, l["periode"], round(float(l["ligne"]), 2), joueur)
        sens = "plus" if l["issue"] == "PLUS" else "moins"
        nombre = f'{float(l["ligne"]):g}'.replace(".", ",")
        pari = f'{l.get("joueur")} : {sens} de {nombre} {unite(marche, l.get("sport"))}'.rstrip()
        familles.setdefault(fam, {}).setdefault(l["issue"], []).append(
            {**SB._jambe(l, l["issue"], juste), "joueur": l.get("joueur"), "pari": pari})
        dom, ext = (l.get("exterieur"), l.get("domicile")) if inverse else (l.get("domicile"), l.get("exterieur"))
        matchs.setdefault((nom, mid_ref), {"sport": l.get("sport"), "ligue": l.get("ligue"), "domicile": dom,
                                           "exterieur": ext, "debut": l.get("debut")})
    return familles, matchs


# --------------------------------------------------------------------------- conversions de freebets

def _par_bookmaker(jambes: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for j in jambes:
        a = out.get(j["bookmaker"])
        if a is None or (j["cote"], j["lu"] or "") > (a["cote"], a["lu"] or ""):
            out[j["bookmaker"]] = j
    return out


def _couvertures(familles: dict, fam: tuple, issue: str, attendues: tuple) -> list[list[dict]]:
    """Façons de couvrir les autres issues aux meilleures cotes : une jambe par issue restante ; pour le 1N2, aussi la
    double chance des deux autres issues."""
    issues = familles[fam]
    out = []
    autres = [SB._meilleures(issues.get(i) or []) for i in attendues if i != issue]
    if all(autres):
        out.append([x[0] for x in autres])
    if fam[2] == "RESULTAT_1N2":
        dc = {"DOM": "DRAW_AWAY", "EXT": "HOME_DRAW", "NUL": "HOME_AWAY"}[issue]
        jambes_dc = SB._meilleures((familles.get((fam[0], fam[1], "DOUBLE_CHANCE", fam[3], None)) or {}).get(dc) or [])
        if jambes_dc:
            out.append([jambes_dc[0]])
    return out


def marche_credible(jambes: list[dict]) -> bool:
    """Mêmes règles que les surebets : un marché dont les cotes feraient un gros surebet est presque toujours mal lu
    (relevé du 16/11/2026 : « Grèce U21 – Islande U21 » chez Unibet, « U21 » pris pour un handicap de +21, cotes
    20 / 17 / 6,7) ; quand toutes les jambes ont une cote juste, leurs probabilités doivent faire 1."""
    if SB.suspicion(jambes, SB.rendement([j["cote"] for j in jambes])):
        return False
    return not SB.verifie(jambes) or abs(sum(j["proba_juste"] for j in jambes) - 1) <= SB.TOLERANCE_PARTITION


def conversions(familles: dict, matchs: dict, maintenant: datetime, par_book: int = CONVERSIONS_PAR_BOOK,
                valeur: float = VALEUR_REMBOURSEMENT) -> dict[str, list[dict]]:
    """Bookmaker -> meilleurs paris pour convertir un freebet ou un pari remboursé si perdant chez lui."""
    tous: dict[str, list[dict]] = {}
    for fam, issues in familles.items():
        nom, mid, marche, periode, ligne = fam
        attendues = SB.TROIS_ISSUES.get(marche) or SB.DEUX_ISSUES.get(marche) or (
            SB.DEMI_LIGNE.get(marche) if SB.demi_ligne(ligne) else None)
        if not attendues or any(i not in issues for i in attendues):
            continue
        match = matchs.get((nom, mid)) or {}
        for issue in attendues:
            options = _couvertures(familles, fam, issue, attendues)
            if not options:
                continue
            for book, jambe in _par_bookmaker(issues[issue]).items():
                valables = [o for o in options if marche_credible([jambe, *o])]
                if not valables:
                    continue
                couverture = min(valables, key=lambda o: sum(1 / j["cote"] for j in o))
                s = sum(1 / j["cote"] for j in couverture)
                c = jambe["cote"]
                tous.setdefault(book, []).append({
                    "bookmaker": book, **{k: match.get(k) for k in ("sport", "ligue", "domicile", "exterieur", "debut")},
                    "match": f'{match.get("domicile")} – {match.get("exterieur")}', "cle_match": f"{nom}|{mid}",
                    "pari": SB.libelle_famille(marche, periode, ligne, match.get("sport")),
                    "jambes": [jambe, *couverture], "somme_couverture": round(s, 5),
                    "conversion": round((c - 1) * (1 - s), 4),
                    "rembourse": round(c - 1 - (c - valeur) * s, 4)})
    out: dict[str, list[dict]] = {}
    for book, liste in tous.items():
        garde: list[dict] = []
        for cle_tri in ("conversion", "rembourse"):
            vus = set()
            for x in sorted(liste, key=lambda x: -x[cle_tri]):
                if x["cle_match"] in vus:
                    continue
                vus.add(x["cle_match"])
                if x not in garde:
                    garde.append(x)
                if len(vus) >= par_book:
                    break
        out[book] = sorted(garde, key=lambda x: -x["conversion"])
    return out


# --------------------------------------------------------------------------- cycle, suivi, publication

def calculer(francais: list[dict], index: dict, maintenant: datetime,
             controle: tuple[dict, dict] | None = None,
             paris_ouverts: list[dict] | None = None) -> dict:
    familles, matchs, _ = SB.candidates(francais, index, maintenant, controle)
    joueurs, matchs_joueurs = familles_joueurs(francais, index, maintenant, controle)
    tous = {**familles, **joueurs}
    return {"milieux": milieux(tous, {**matchs_joueurs, **matchs}, maintenant,
                               autres=autres_references(index, maintenant)),
            "milieux_dynamiques": milieux_dynamiques(paris_ouverts or [], familles, matchs, index, maintenant),
            "conversions": conversions(SB.sans_non_joues(familles), matchs, maintenant)}


def _instantane(m: dict, t: str) -> dict:
    """Ce qui règle un milieu et le décrit dans le bilan : lu à sa première lecture, ou à sa première lecture en value
    s'il était hors value avant (``value_depuis``)."""
    en_value = m.get("en_value", m["esperance_100"] > 0)
    return {"esperance_initiale": m["esperance_100"], "p_milieu_initiale": m["p_milieu"], "estime": bool(m.get("estime")),
            # pour recaler le modèle pari par pari : chance de chaque côté, modèle, lignes de la référence
            **{k: m[k] for k in ("p_dessous", "p_dessus", "modele", "mu", "sigma", "lignes_connues", "autre_reference",
                         "jouable")
               if k in m},
            "en_value": en_value, **({"value_depuis": t} if en_value else {}),
            "bookmakers": sorted({j["bookmaker"] for j in m["jambes"]}),
            "cotes": [j["cote"] for j in m["jambes"]], "lignes": [j["ligne"] for j in m["jambes"]],
            # pour le règlement (bilan) : équipes dans le sens de la référence, issues, mises et résultats prévus
            "domicile": m.get("domicile"), "exterieur": m.get("exterieur"),
            "issues": [j["issue"] for j in m["jambes"]], "mises_100": m["mises_100"],
            "milieu_100": m["milieu_100"], "hors_100": m["hors_100"]}


def en_value(e: dict) -> bool:
    """Milieu en value (affiché, compté dans le bilan) ; les épisodes d'avant le suivi « hors value » l'étaient tous."""
    return bool(e.get("en_value", True))


def suivre(etat: dict | None, actuels: list[dict], maintenant: datetime, archives: set | frozenset = frozenset()) -> list[dict]:
    """Un épisode par milieu (même match, marché, période et lignes) : première et dernière lecture, espérance et
    probabilité du milieu à la première lecture. Les milieux réglés déjà dans l'archive (clés ``archives``) sortent de
    la liste ; les autres réglés y restent. Plafond ``EPISODES_MAX`` sur les seuls milieux pas encore réglés : ceux dont
    le match est le plus ancien partent les premiers."""
    episodes = {e["cle"]: e for e in ((etat or {}).get("episodes_milieux") or [])
                if isinstance(e, dict) and e.get("cle") and not ("resultat_100" in e and e["cle"] in archives)}
    t = maintenant.isoformat(timespec="seconds")
    for m in actuels:
        e = episodes.get(m["cle"])
        value_m = m.get("en_value", m["esperance_100"] > 0)
        if e is None:
            e = episodes[m["cle"]] = {
                "cle": m["cle"], "id": m["id"], "premier": t, "cycles": 0,
                **{k: m.get(k) for k in ("sport", "ligue", "match", "debut", "marche", "periode", "de", "a", "unite",
                                         "reference")},
                **{k: m[k] for k in ("joueur", "cle_joueur") if m.get(k)}, **_instantane(m, t)}
        elif value_m and not e.get("en_value", True) and "resultat_100" not in e:
            e.update(_instantane(m, t))                  # hors value devenu value : réglé aux cotes de la value
        e["dernier"], e["cycles"] = t, e["cycles"] + 1
        e["esperance_derniere"] = m["esperance_100"]
    limite = maintenant - timedelta(days=GARDER_JOURS)
    garde = [e for e in episodes.values() if (_t(e.get("dernier")) or maintenant) >= limite]
    ouverts = [e for e in garde if "resultat_100" not in e]
    if len(ouverts) > EPISODES_MAX:
        # du moins utile au plus utile : commencés depuis plus d'un jour (pas réglables), à venir du plus lointain au
        # plus proche, commencés depuis moins d'un jour (bientôt réglés)
        veille = maintenant - timedelta(days=1)
        d = {id(e): _t(e.get("debut")) or maintenant for e in ouverts}
        def ordre(es):
            vieux = sorted((e for e in es if d[id(e)] < veille), key=lambda e: d[id(e)])
            a_venir = sorted((e for e in es if d[id(e)] > maintenant), key=lambda e: d[id(e)], reverse=True)
            recents = sorted((e for e in es if veille <= d[id(e)] <= maintenant), key=lambda e: d[id(e)])
            return vieux + a_venir + recents
        # les hors value partent avant les milieux en value
        ouverts = (ordre([e for e in ouverts if not en_value(e)]) + ordre([e for e in ouverts if en_value(e)]))[-EPISODES_MAX:]
    garde = [e for e in garde if "resultat_100" in e] + ouverts
    return sorted(garde, key=lambda e: e.get("premier") or "")


def mois(e: dict) -> str:
    """Fichier d'archive d'un milieu réglé : mois du match (AAAA-MM)."""
    return str(e.get("debut") or e.get("premier") or "inconnu")[:7]


def archiver(archives: dict[str, dict], episodes: list[dict], maintenant: datetime) -> tuple[dict[str, dict], int]:
    """Ajoute les milieux réglés de ``episodes`` (une fois par clé) aux archives mensuelles ``archives`` (mois -> doc,
    au moins les mois de ces milieux). Rien n'est jamais retiré. Rend les seuls mois modifiés et le nombre d'ajouts."""
    modifies, n = {}, 0
    for e in episodes:
        if not (isinstance(e, dict) and e.get("cle") and "resultat_100" in e):
            continue
        m = mois(e)
        doc = modifies.get(m) or archives.get(m) or {}
        liste = [x for x in doc.get("episodes") or [] if isinstance(x, dict)]
        if any(x.get("cle") == e["cle"] for x in liste):
            continue
        modifies[m] = {"maj": maintenant.isoformat(timespec="seconds"),
                       "episodes": sorted(liste + [e], key=lambda x: x.get("debut") or "")}
        n += 1
    return modifies, n


def regles_connus(doc: dict | None, archive: list[dict] | None) -> list[dict]:
    """Tous les milieux réglés : l'``archive`` (épisodes de tous les mois), plus ceux de ``euria.json`` pas encore
    archivés (même clé : l'archive)."""
    out = {e["cle"]: e for e in ((doc or {}).get("episodes_milieux") or [])
           if isinstance(e, dict) and e.get("cle") and "resultat_100" in e}
    out.update((e["cle"], e) for e in archive or [] if isinstance(e, dict) and e.get("cle") and "resultat_100" in e)
    return list(out.values())


def bilan(episodes: list[dict], maintenant: datetime, jours: int = 7) -> dict:
    """Milieux vus sur ``jours`` jours : nombre, espérance totale et médiane pour 100 € par milieu, chance médiane du
    milieu. Une espérance, pas un résultat : les milieux ne sont pas réglés."""
    es = [e for e in episodes if (maintenant - (_t(e.get("premier")) or maintenant)) <= timedelta(days=jours)]
    if not es:
        return {"jours": jours, "n": 0}
    return {"jours": jours, "n": len(es), "esperance": round(sum(e["esperance_initiale"] for e in es), 2),
            "esperance_mediane": round(median(e["esperance_initiale"] for e in es), 2),
            "p_milieu_mediane": round(median(e["p_milieu_initiale"] for e in es), 4)}


# --------------------------------------------------------------------------- règlement des milieux (bilan)

def a_regler(episodes: list[dict], maintenant: datetime) -> list[dict]:
    """Milieux commencés et pas encore réglés, au format d'un pari (cotes/reglement.py, cotes/resultats.py) pour
    retrouver le score du match. Les épisodes d'avant l'ajout des issues et des équipes ne sont pas réglables."""
    out = []
    for e in episodes:
        debut = _t(e.get("debut"))
        if "resultat_100" in e or not e.get("issues") or not e.get("domicile") or not e.get("exterieur") \
                or debut is None or debut > maintenant or str(e.get("marche") or "").startswith("JOUEUR:"):
            continue                                     # paris joueurs : feuilles de match (paris_joueurs_a_regler)
        out.append({"id": e["id"], "match_id": f"euria|{e['id']}", "sport": e.get("sport"), "ligue": e.get("ligue"),
                    "domicile": e["domicile"], "exterieur": e["exterieur"], "debut": e["debut"],
                    "marche": e.get("marche"), "periode": e.get("periode"), "statut": "en_cours"})
    return out


STATUTS_JOUEUR = {"gagne": "gagne", "perdu": "perdu", "annule": "rembourse"}


def paris_joueurs_a_regler(episodes: list[dict], maintenant: datetime) -> list[tuple[dict, list[dict]]]:
    """Milieux sur un joueur commencés et pas réglés : (épisode, un pari fictif par jambe au format de
    cotes/props_papier.py, que ``props_papier.regler`` règle avec la feuille de match ESPN)."""
    out = []
    for e in episodes:
        marche, debut = str(e.get("marche") or ""), _t(e.get("debut"))
        if not marche.startswith("JOUEUR:") or "resultat_100" in e or not e.get("cle_joueur") or not e.get("issues") \
                or debut is None or debut > maintenant:
            continue
        out.append((e, [{"statut": "en_cours", "sport": e.get("sport"), "ligue": e.get("ligue"), "debut": e["debut"],
                         "domicile": e.get("domicile"), "exterieur": e.get("exterieur"), "joueur": e.get("joueur"),
                         "cle_joueur": e["cle_joueur"], "marche": marche, "stat": marche[7:],
                         "periode": e.get("periode"), "ligne": ligne, "issue": issue, "cote": cote}
                        for issue, ligne, cote in zip(e["issues"], e["lignes"], e["cotes"])]))
    return out


def regler_joueur(e: dict, jambes: list[dict]) -> bool:
    """Règle un milieu sur un joueur quand ses deux paris fictifs le sont (gagné, perdu ; annulé si le joueur n'a pas
    joué : remboursé), aux mises et cotes de la première lecture. ``score`` : la statistique du joueur."""
    if not jambes or any(j.get("statut") not in STATUTS_JOUEUR for j in jambes):
        return False
    statuts = [STATUTS_JOUEUR[j["statut"]] for j in jambes]
    gains = [m * (c - 1) if st == "gagne" else -m if st == "perdu" else 0.0
             for st, m, c in zip(statuts, e["mises_100"], e["cotes"])]
    valeur = next((j["stat_reelle"] for j in jambes if j.get("stat_reelle") is not None), None)
    e.update(statuts=statuts, resultat_100=round(sum(gains), 2), tombe=all(st == "gagne" for st in statuts),
             score=None if valeur is None else [valeur])
    return True


def bilan_regle(episodes: list[dict], maintenant: datetime, jours: int | None = None) -> dict:
    """Milieux réglés (matchs des ``jours`` derniers jours, ou tous) : ce qu'ils auraient rapporté pour 100 € par
    milieu, comparé à ce qu'ils promettaient (espérance) ; nombre de milieux tombés contre le nombre attendu."""
    es = [e for e in episodes if "resultat_100" in e
          and (jours is None or maintenant - (_t(e.get("debut")) or maintenant) <= timedelta(days=jours))]
    n = len(es)
    out = {"jours": jours, "n": n,
           "en_attente": sum(1 for e in episodes if "resultat_100" not in e and e.get("issues")
                             and (_t(e.get("debut")) or maintenant) <= maintenant)}
    if not n:
        return out
    return {**out, "resultat": round(sum(e["resultat_100"] for e in es), 2),
            "esperance": round(sum(e["esperance_initiale"] for e in es), 2),
            "tombes": sum(1 for e in es if e.get("tombe")),
            "tombes_attendus": round(sum(e["p_milieu_initiale"] for e in es), 2)}


def _heures(a: str | None, b: str | None, par: float) -> float | None:
    ta, tb = _t(a), _t(b)
    return None if ta is None or tb is None else round((tb - ta).total_seconds() / par, 1)


def modele(e: dict) -> str:
    """Modèle de la chance du milieu : enregistré, ou déduit pour les milieux d'avant le 29/11/2026 (pas estimée :
    les deux lignes chez la référence ; estimée : Poisson pour les totaux de buts, loi normale sinon)."""
    if e.get("modele"):
        return e["modele"]
    if not e.get("estime"):
        return "pinnacle"
    return "poisson" if (e.get("sport") in ("football", "hockey")
                         and str(e.get("marche") or "").startswith("TOTAL")) else "normale"


def passe_filtres_jeu(e: dict) -> bool:
    """Vrai si un épisode (historique ou récent) respecte les règles de jeu Phase A du 04/12/2026 : modèle et
    références fiables, bookmakers jouables (hors Vbet/OlyBet), espérance ≥ 0,5 %, perte hors milieu ≤ 20 €/100 €,
    cote minimale ≥ 1,35. Permet de relire proprement le bilan et les Stats sans les anciens milieux biaisés."""
    if not en_value(e):
        return False
    m = modele(e)
    ref = e.get("reference")
    if ref is None and m == "pinnacle":                     # archives d'avant l'enregistrement de la référence
        ref = "Pinnacle"
    if not _modele_fiable({"modele": m, "autre_reference": e.get("autre_reference")},
                          e.get("sport"), str(e.get("marche") or ""), ref):
        return False
    if set(e.get("bookmakers") or []) & BOOKS_EXCLUS_JEU:
        return False
    ev = e.get("esperance_initiale")
    if ev is not None and ev < ESPERANCE_MIN_JEU:
        return False
    hors = e.get("hors_100")
    if hors is not None and hors < HORS_MIN_JEU:
        return False
    cotes = e.get("cotes") or []
    if cotes and min(cotes) < COTE_MIN_JEU:
        return False
    return True


def stats(episodes: list[dict]) -> dict:
    """Fichier ``euria-stats.json`` : chaque milieu réglé, du plus récent au plus ancien, pour l'onglet Stats de la page
    Euria (résultat par sport, type de pari, largeur du milieu, espérance, chance, bookmaker…). ``largeur`` : nombre de
    résultats entiers dans le milieu ; ``avance_h`` : heures entre le premier relevé et le début du match ;
    ``duree_min`` : minutes pendant lesquelles le milieu est resté affiché ; ``milieu_100`` et ``hors_100`` donnent la
    variance de chaque milieu (écart à l'espérance en écarts-types)."""
    lignes = []
    for e in sorted((e for e in episodes if isinstance(e, dict) and "resultat_100" in e),
                    key=lambda e: e.get("debut") or "", reverse=True):
        de, a = e.get("de"), e.get("a")
        x = {**e, "esperance": e.get("esperance_initiale"), "p_milieu": e.get("p_milieu_initiale"),
             "en_value": passe_filtres_jeu(e), "modele": modele(e),
             "largeur": a - de + 1 if isinstance(de, (int, float)) and isinstance(a, (int, float)) else None,
             "avance_h": _heures(e.get("premier"), e.get("debut"), 3600),
             "duree_min": _heures(e.get("premier"), e.get("dernier"), 60), "tombe": bool(e.get("tombe"))}
        lignes.append([x.get(k) for k in STATS_COLONNES])
    return {"colonnes": list(STATS_COLONNES), "lignes": lignes}


def publier(calcul: dict, episodes: list[dict], maintenant: datetime) -> dict:
    """Document ``donnees/euria.json``."""
    value = [m for m in calcul.get("milieux") or [] if m.get("en_value", True)]
    return {"maj": maintenant.isoformat(timespec="seconds"), **calcul, "milieux": value[:MILIEUX_MAX],
            "episodes_milieux": episodes}


def _a_venir(x: dict, maintenant: datetime) -> bool:
    debut = _t(x.get("debut"))
    return debut is not None and debut > maintenant


def _un_par_match_episodes(episodes: list[dict]) -> list[dict]:
    """Un seul épisode par match (celui de meilleure espérance initiale) pour le bilan sans doublons corrélés."""
    meilleur: dict[str, dict] = {}
    for e in episodes:
        k = cle_match_milieu(e)
        if k not in meilleur or (e.get("esperance_initiale") or -1e9) > (meilleur[k].get("esperance_initiale") or -1e9):
            meilleur[k] = e
    return list(meilleur.values())


def publie(doc: dict | None, surebets_publies: dict | None, boosts_publies: dict | None, maintenant: datetime,
           archive: list[dict] | None = None) -> dict:
    """Fichier ``euria.json`` du site, lu par la page Euria : milieux, milieux dynamiques et conversions à venir,
    bilan des milieux (règles Phase A du 04/12, un milieu par match), nombre de surebets et de boosts couverts."""
    doc = doc if isinstance(doc, dict) else {}
    regles = regles_connus(doc, archive)
    ouverts = [x for x in doc.get("episodes_milieux") or []
               if isinstance(x, dict) and x.get("premier") and "resultat_100" not in x and passe_filtres_jeu(x)]
    regles_joues = _un_par_match_episodes([e for e in regles if passe_filtres_jeu(e)])
    episodes = _un_par_match_episodes(ouverts) + regles_joues
    conv = {b: [x for x in liste if isinstance(x, dict) and _a_venir(x, maintenant)]
            for b, liste in (doc.get("conversions") or {}).items() if isinstance(liste, list)}
    sb = [s for s in (surebets_publies or {}).get("actuels") or [] if not s.get("suspect")]
    bc = [c for c in (boosts_publies or {}).get("couverts") or [] if not c.get("suspect")]
    return {"maj": doc.get("maj"), "seuil_alerte_milieu": SEUIL_ALERTE_MILIEU,
            "milieux": [m for m in doc.get("milieux") or [] if isinstance(m, dict) and _a_venir(m, maintenant)],
            "milieux_dynamiques": [m for m in doc.get("milieux_dynamiques") or []
                                   if isinstance(m, dict) and _a_venir(m, maintenant)],
            "conversions": {b: liste for b, liste in sorted(conv.items()) if liste},
            "bilan_milieux": {str(j): bilan(episodes, maintenant, j) for j in (7, 30)},
            "bilan_regle": {str(j or "tout"): bilan_regle(episodes, maintenant, j) for j in (7, 30, None)},
            "regles": [{k: e.get(k) for k in ("id", "sport", "ligue", "match", "joueur", "domicile", "exterieur", "debut",
                                                "marche", "periode", "de", "a", "unite", "bookmakers", "esperance_initiale", "p_milieu_initiale", "estime",
                                                "resultat_100", "tombe", "score")}
                       for e in sorted(regles_joues, key=lambda e: e.get("debut") or "", reverse=True)[:REGLES_PUBLIES]],
            "autres": {"surebets": len(sb), "boosts_couverts": len(bc)}}
