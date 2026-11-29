"""Milieux d'Euria réglés : rendement, chance tombée contre chance prévue, écart-type de la loi normale. Lecture seule.

Usage : python etudes/milieux_euria.py --donnees CHEMIN [--tous]
CHEMIN = branche « donnees » extraite (lit euria_regles/*.json). Sans dépendance. Conclusions : docs/milieux-euria.md.

Les milieux d'un même match se règlent sur le même score : les écarts (z) sont regroupés par match et le bilan est
aussi donné avec un seul milieu par match (le meilleur). « Facteur » : écart-type des scores réels autour de la loi
normale du modèle, en écarts-types du modèle (1 si elle est juste ; à multiplier dans FACTEUR_SIGMA sinon). Il est
calculé avec la moyenne et l'écart-type enregistrés (milieux d'après le 29/11/2026), sinon ajustés sur les chances des
milieux du match. Matchs entiers, handicaps et totaux seulement. Sans --tous : milieux en value seulement pour le
bilan, tous pour le facteur.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist, pstdev

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cotes import euria as E  # noqa: E402

N = NormalDist()


def charger(donnees: Path) -> list[dict]:
    out = {}
    for f in sorted((donnees / E.ARCHIVE_DOSSIER).glob("*.json")):
        for e in json.loads(f.read_text()).get("episodes") or []:
            if isinstance(e, dict) and "resultat_100" in e and e.get("cle"):
                out[e["cle"]] = e
    return list(out.values())


def match(e: dict) -> str:
    return "|".join(e["cle"].split("|")[:2])


def bilan(es: list[dict]) -> dict:
    par_match = defaultdict(float)
    for e in es:
        par_match[match(e)] += e["resultat_100"] - e["esperance_initiale"]
    se = math.sqrt(sum(v * v for v in par_match.values()))
    r, att = sum(e["resultat_100"] for e in es), sum(e["esperance_initiale"] for e in es)
    return {"milieux": len(es), "matchs": len(par_match), "rendement_%": round(r / len(es), 2) if es else None,
            "attendu_%": round(att / len(es), 2) if es else None, "tombes": sum(1 for e in es if e.get("tombe")),
            "tombes_attendus": round(sum(e["p_milieu_initiale"] for e in es), 1),
            "z_par_match": round((r - att) / se, 2) if se else None}


def un_par_match(es: list[dict]) -> list[dict]:
    meilleur = {}
    for e in es:
        m = match(e)
        if m not in meilleur or e["esperance_initiale"] > meilleur[m]["esperance_initiale"]:
            meilleur[m] = e
    return list(meilleur.values())


def resultat(e: dict) -> float | None:
    s = e.get("score")
    if not (isinstance(s, (list, tuple)) and len(s) == 2):
        return None
    return s[0] - s[1] if e["marche"] == "HANDICAP" else s[0] + s[1]


def _ajuste(es: list[dict]) -> tuple[float, float] | None:
    """(mu, sigma) dont la loi normale redonne le mieux les chances des milieux du match (grille)."""
    pts = [(e["de"] - 0.5, e["a"] + 0.5, e["p_milieu_initiale"]) for e in es]
    c = sorted((b + h) / 2 for b, h, _ in pts)[len(pts) // 2]
    best = None
    for i in range(-50, 51):
        mu = c + i / 2
        for j in range(4, 81):
            s = j / 2
            err = sum((N.cdf((h - mu) / s) - N.cdf((b - mu) / s) - p) ** 2 for b, h, p in pts)
            if best is None or err < best[0]:
                best = (err, mu, s)
    return (best[1], best[2]) if best and math.sqrt(best[0] / len(pts)) < 0.05 else None


def facteurs(es: list[dict]) -> dict:
    """(sport, marché) -> écart-type des z (un par match) et nombre de matchs."""
    groupes = defaultdict(list)
    for e in es:
        if e.get("periode") == "MATCH" and e.get("marche") in ("HANDICAP", "TOTAL") and E.modele(e) == "normale":
            groupes[(e.get("sport"), e["marche"], match(e))].append(e)
    z = defaultdict(list)
    for (sport, marche, _), g in groupes.items():
        x = resultat(g[0])
        if x is None:
            continue
        avec = [e for e in g if e.get("sigma")]
        if avec:
            mu, s = avec[-1]["mu"], avec[-1]["sigma"]
        elif len(g) >= 4 and (ms := _ajuste(g)):
            mu, s = ms
        else:
            continue
        z[f"{sport} {marche}"].append((x - mu) / s)
    return {k: {"matchs": len(v), "facteur": round(pstdev(v), 2) if len(v) > 2 else None} for k, v in sorted(z.items())}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--donnees", type=Path, required=True)
    ap.add_argument("--tous", action="store_true", help="bilan de tous les milieux suivis, pas seulement en value")
    a = ap.parse_args()
    tous = charger(a.donnees)
    es = tous if a.tous else [e for e in tous if E.en_value(e)]
    groupes = defaultdict(list)
    for e in es:
        groupes[("modèle", E.modele(e))].append(e)
        groupes[("sport", f'{e.get("sport")} {e.get("marche")}')].append(e)
    print(json.dumps({
        "bilan": bilan(es), "un_par_match": bilan(un_par_match(es)),
        "par": {f"{k} {v}": bilan(g) for (k, v), g in sorted(groupes.items()) if len({match(e) for e in g}) >= 3},
        "facteur_sigma_restant": facteurs(tous)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
