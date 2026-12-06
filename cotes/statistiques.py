"""Outils statistiques des pages Décision et du bilan (sans numpy : calculés à chaque construction du site).

Repris du protocole de validation des stratégies (cotes/protocole.py, retiré avec le laboratoire le 06/12/2026).
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime

from .reglement import GAIN
from .temps import instant as heure


def regles_avant(rows: list[dict], cutoff: datetime) -> list[dict]:
    """Paris réglés connus avant ``cutoff`` (réglés après leur détection)."""
    return [p for p in rows if p.get("statut") in GAIN and heure(p.get("regle_le"))
            and heure(p["detecte"]) <= heure(p["regle_le"]) < cutoff]


def _beta_incomplete(a: float, b: float, x: float) -> float:
    """Fonction bêta incomplète régularisée (fraction continue de Lentz)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    if x > (a + 1) / (a + b + 2):
        return 1 - _beta_incomplete(b, a, 1 - x)
    devant = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))
    petit = 1e-300
    c, d = 1.0, 1 - (a + b) * x / (a + 1)
    d = 1 / (d if abs(d) > petit else petit)
    h = d
    for m in range(1, 500):
        for num in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
                    -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1 + num * d
            d = 1 / (d if abs(d) > petit else petit)
            c = 1 + num / c
            c = c if abs(c) > petit else petit
            h *= d * c
        if abs(d * c - 1) < 1e-14:
            break
    return devant * h / a


def p_student(t: float, ddl: float) -> float:
    """P(T ≥ t) pour une loi de Student à ``ddl`` degrés de liberté."""
    queue = 0.5 * _beta_incomplete(ddl / 2, 0.5, ddl / (ddl + t * t))
    return queue if t >= 0 else 1 - queue


def moyenne_par_match(valeurs: list[float], matchs: list) -> dict:
    """Moyenne par pari et son erreur type quand les paris d'un même match varient ensemble (même estimateur que
    scripts/avantage_reel.rapport). ``t`` et ``p`` (unilatérale, moyenne > 0) absents sous deux matchs."""
    n = len(valeurs)
    m = sum(valeurs) / n
    somme, compte = defaultdict(float), defaultdict(int)
    for v, c in zip(valeurs, matchs):
        somme[c] += v
        compte[c] += 1
    k = len(somme)
    out = {"n": n, "matchs": k, "moyenne": m, "erreur_type": None, "t": None, "p": None}
    if k >= 2:
        et = math.sqrt(sum((somme[c] - m * compte[c]) ** 2 for c in somme) * k / (k - 1)) / n
        if et > 0:
            out.update(erreur_type=et, t=m / et, p=p_student(m / et, k - 1))
    return out


def clv_pinnacle(paris: list[dict]) -> dict[int, float]:
    """CLV des paris réglés contre la clôture Pinnacle : celle du pari si Pinnacle est sa référence, sinon celle du
    même pari (même bookmaker, match, marché, issue) repéré aussi par Pinnacle, recalculée à la cote du pari, sinon
    la clôture Pinnacle lue sur le pari lui-même (``cote_juste_cloture_pinnacle``, enregistrée depuis le 16/11/2026)."""
    from .simulation import cle_selection, clv_finale, clv_pinnacle_propre
    juste: dict[tuple, tuple[str, float]] = {}
    for p in paris:
        if p.get("reference") == "Pinnacle" and clv_finale(p) is not None and p.get("match_id"):
            lu, k = p["cloture_lue"], cle_selection(p)
            if k not in juste or lu > juste[k][0]:
                juste[k] = (lu, p["cote_juste_cloture"])
    out = {}
    for p in paris:
        if p.get("statut") not in GAIN:
            continue
        if p.get("reference") == "Pinnacle":
            c = clv_finale(p)
            if c is not None:
                out[id(p)] = c
        elif p.get("match_id") and cle_selection(p) in juste:
            out[id(p)] = p["cote"] / juste[cle_selection(p)][1] - 1
        elif (c := clv_pinnacle_propre(p)) is not None:       # clôture Pinnacle lue sur le pari (depuis le 16/11/2026)
            out[id(p)] = c
    return out


def benjamini_hochberg(pvals: list[float]) -> list[float]:
    """q-values de Benjamini-Hochberg, même ordre que ``pvals``. Monotones en partant de la plus grande."""
    m = len(pvals)
    if m == 0:
        return []
    ordre = sorted(range(m), key=lambda i: (pvals[i], i))
    brut = [0.0] * m
    for rang, i in enumerate(ordre, start=1):
        brut[i] = pvals[i] * m / rang
    q = [0.0] * m
    courant = 1.0
    for i in reversed(ordre):
        courant = min(courant, brut[i])
        q[i] = min(1.0, courant)
    return q
