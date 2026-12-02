"""Harmonisation des marchés spéciaux Pinnacle vers le vocabulaire commun des bookmakers.

Vocabulaire commun (clé de comparaison = marché, période, ligne, issue) :
- RESULTAT_1N2 (DOM, NUL, EXT), VAINQUEUR (DOM, EXT), DRAW_NO_BET (DOM, EXT)
- DOUBLE_CHANCE (HOME_DRAW, HOME_AWAY, DRAW_AWAY)
- HANDICAP (ligne = handicap du domicile ; DOM, EXT), HANDICAP_3 (handicap européen : DOM, NUL, EXT)
- TOTAL, TOTAL_DOM, TOTAL_EXT (PLUS, MOINS) ; préfixes CORNERS_, JEUX_, SETS_
- BOTH_TEAMS_TO_SCORE (YES, NO), CORRECT_SCORE (« 2-1 », domicile en premier),
  HALF_TIME_FULL_TIME (« DOM/NUL »…), RESULTAT_TOTAL (ligne ; « DOM/PLUS »…), RESULTAT_BTTS (« NUL/YES »…)
Périodes : MATCH, MT1, MT2, P1-P3 et TEMPS_REG (hockey), QT1-QT4, SET1, SET2.
"""
from __future__ import annotations

import re


def _equipe(nom: str, dom: str, ext: str) -> str | None:
    n = (nom or "").strip().lower()
    if n in ("draw", "nul", "x"):
        return "NUL"
    if n == (dom or "").lower():
        return "DOM"
    if n == (ext or "").lower():
        return "EXT"
    return None


def harmoniser_pinnacle(lignes: list[dict]) -> list[dict]:
    """Convertit les « SPECIAL:… » de Pinnacle ; les marchés non convertibles sont retirés."""
    out = []
    for l in lignes:
        m = l["marche"]
        if not m.startswith("SPECIAL:"):
            out.append(l)
            continue
        nom, dom, ext, issue = m[8:], l["domicile"], l["exterieur"], l["issue"]
        nv = None
        if nom == "Both Teams To Score?":
            nv = ("BOTH_TEAMS_TO_SCORE", None, {"Yes": "YES", "No": "NO"}.get(issue))
        elif nom == "Draw No Bet":
            i = issue if issue in ("DOM", "EXT") else _equipe(issue, dom, ext)
            nv = ("DRAW_NO_BET", None, i if i in ("DOM", "EXT") else None)
        elif nom == "Double Chance":
            parts = [p.strip() for p in re.split(r"\s+Or\s+", issue or "")]
            codes = [_equipe(p, dom, ext) for p in parts]
            if len(codes) == 2 and None not in codes:
                a, b = sorted(codes, key=["DOM", "NUL", "EXT"].index)
                nv = ("DOUBLE_CHANCE", None, {("DOM", "NUL"): "HOME_DRAW", ("DOM", "EXT"): "HOME_AWAY",
                                              ("NUL", "EXT"): "DRAW_AWAY"}.get((a, b)))
        elif nom == "Half-Time/Full-Time":
            parts = (issue or "").split(" - ")
            if len(parts) == 2:
                a, b = _equipe(parts[0], dom, ext), _equipe(parts[1], dom, ext)
                nv = ("HALF_TIME_FULL_TIME", None, f"{a}/{b}" if a and b else None)
        elif nom.startswith("3-Way Handicap DOM"):
            h = re.search(r"([-+]?\d+(?:\.\d+)?)$", nom)
            if h:
                if (issue or "").startswith("Draw"):
                    i = "NUL"
                else:
                    i = _equipe(re.sub(r"\s*\([-+]?\d+(?:\.\d+)?\)\s*$", "", issue or ""), dom, ext)
                nv = ("HANDICAP_3", float(h.group(1)), i)
        elif nom == "Correct Score":
            s = re.match(r"^(.*) (\d+), (.*) (\d+)$", issue or "")
            if s:
                gauche, droite = s.group(1).lower(), s.group(3).lower()
                domicile, exterieur = (dom or "").lower(), (ext or "").lower()
                if gauche == domicile and droite == exterieur:
                    nv = ("CORRECT_SCORE", None, f"{s.group(2)}-{s.group(4)}")
                elif gauche == exterieur and droite == domicile:
                    nv = ("CORRECT_SCORE", None, f"{s.group(4)}-{s.group(2)}")
        if nv and nv[2]:
            out.append({**l, "marche": nv[0], "ligne": nv[1], "issue": nv[2]})
    return deriver_double_chance(out)


DOUBLE_CHANCE = {"HOME_DRAW": ("DOM", "NUL"), "HOME_AWAY": ("DOM", "EXT"), "DRAW_AWAY": ("NUL", "EXT")}


def deriver_double_chance(lignes: list[dict]) -> list[dict]:
    """Double chance d'une référence recalculée depuis son 1N2 (1X = 1 + X…), à la place de la sienne.

    Les trois issues d'une double chance se recouvrent (leurs probabilités font 2 au total) : retirer la
    marge comme sur un marché ordinaire les diviserait par deux. Le 1N2 est aussi plus liquide."""
    groupes: dict[tuple, dict[str, dict]] = {}
    for l in lignes:
        if l["marche"] == "RESULTAT_1N2" and l.get("proba_juste"):
            groupes.setdefault((l["match_id"], l["periode"], l.get("cle_marche")), {})[l["issue"]] = l
    out = [l for l in lignes if l["marche"] != "DOUBLE_CHANCE"]
    for (mid, per, cm), g in groupes.items():
        if set(g) != {"DOM", "NUL", "EXT"}:
            continue
        for issue, (a, b) in DOUBLE_CHANCE.items():
            p = g[a]["proba_juste"] + g[b]["proba_juste"]
            base = g[a]
            nv = {**base, "marche": "DOUBLE_CHANCE", "ligne": None, "issue": issue, "proba_juste": round(p, 6),
                  "cote_juste": round(1 / p, 4), "cote": None, "cle_marche": f"{cm}|dc"}
            for champ in ("ecart_achat_vente",):          # fiabilité : la moins bonne des deux issues
                if champ in base:
                    nv[champ] = max(g[a].get(champ) or 0, g[b].get(champ) or 0)
            if "liquidite" in base:
                nv["liquidite"] = min(g[a].get("liquidite") or 0, g[b].get("liquidite") or 0)
            out.append(nv)
    return out + deriver_combines_double_chance(lignes)


def deriver_combines_double_chance(lignes: list[dict]) -> list[dict]:
    """« Lyon ou nul et plus de 2,5 buts », « l'une des équipes gagne et les deux équipes marquent »… (PMU, Betclic),
    calculés depuis les combinés à six issues de la référence (Betfair) : somme de deux issues, comme la double
    chance depuis le 1N2 (02/12/2026). Issue « HOME_DRAW/PLUS », « HOME_AWAY/YES »…"""
    groupes: dict[tuple, dict[str, dict]] = {}
    for l in lignes:
        if l["marche"] in ("RESULTAT_TOTAL", "RESULTAT_BTTS") and l.get("proba_juste") and "/" in str(l["issue"]):
            qui, cond = l["issue"].split("/", 1)
            groupes.setdefault((l["match_id"], l["marche"], l["periode"], l.get("ligne"), l.get("cle_marche"), cond),
                               {})[qui] = l
    out = []
    for (_, _, _, _, cm, cond), g in groupes.items():
        if not {"DOM", "NUL", "EXT"} <= set(g):
            continue
        for issue, (a, b) in DOUBLE_CHANCE.items():
            p = g[a]["proba_juste"] + g[b]["proba_juste"]
            if not 0 < p < 1:
                continue
            nv = {**g[a], "issue": f"{issue}/{cond}", "proba_juste": round(p, 6), "cote_juste": round(1 / p, 4),
                  "cote": None, "cle_marche": f"{cm}|dc"}
            if "ecart_achat_vente" in g[a]:
                nv["ecart_achat_vente"] = max(g[a].get("ecart_achat_vente") or 0, g[b].get("ecart_achat_vente") or 0)
            if "liquidite" in g[a]:
                nv["liquidite"] = min(g[a].get("liquidite") or 0, g[b].get("liquidite") or 0)
            out.append(nv)
    return out


def cle(l: dict) -> tuple:
    """Clé de comparaison d'une cote (indépendante de la source).

    Les marchés ``JOUEUR:`` ajoutent le joueur normalisé : deux joueurs à la même ligne
    ne sont pas le même pari. Les autres marchés gardent la clé à quatre champs.
    """
    ligne = l.get("ligne")
    base = (l["marche"], l["periode"], None if ligne is None else round(float(ligne), 2), l["issue"])
    if str(l.get("marche") or "").startswith("JOUEUR:"):
        from .joueurs import cle_joueur
        return (*base, cle_joueur(l.get("joueur")))
    return base


def inverser(l: dict) -> dict:
    """Même cote vue avec domicile et extérieur échangés (sources dont l'ordre diffère)."""
    swap = {"DOM": "EXT", "EXT": "DOM", "HOME_DRAW": "DRAW_AWAY", "DRAW_AWAY": "HOME_DRAW"}
    issue = l["issue"]
    if l["marche"] == "CORRECT_SCORE" and "-" in issue:
        a, b = issue.split("-")
        issue = f"{b}-{a}"
    elif l["marche"] == "HALF_TIME_FULL_TIME" and "/" in issue:
        issue = "/".join(swap.get(x, x) for x in issue.split("/"))
    elif l["marche"] in ("RESULTAT_TOTAL", "RESULTAT_BTTS") and "/" in issue:
        a, b = issue.split("/", 1)
        issue = f"{swap.get(a, a)}/{b}"
    else:
        issue = swap.get(issue, issue)
    marche = l["marche"]
    if marche.endswith("TOTAL_DOM"):
        marche = marche[:-3] + "EXT"
    elif marche.endswith("TOTAL_EXT"):
        marche = marche[:-3] + "DOM"
    ligne = l.get("ligne")
    if marche.endswith("HANDICAP") or marche == "HANDICAP_3":
        ligne = -ligne if ligne is not None else None
    return {**l, "domicile": l["exterieur"], "exterieur": l["domicile"], "marche": marche, "issue": issue,
            "ligne": ligne}
