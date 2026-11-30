"""Analyse des filtres de prise, à relancer tous les 10 jours : quels critères donneraient le meilleur équilibre entre
CLV, ROI, gain et nombre de paris ?

Usage : ``python scripts/analyse_filtres.py [--donnees DOSSIER] [--validation-jours 15] [--sortie rapport.md]``.
Sans ``--donnees``, ``paris.json`` et ``archives/`` sont lus sur la branche ``origin/donnees`` (``git fetch`` avant).

Méthode, pour ne pas choisir la combinaison la plus chanceuse :
- Paris : un par cote française (premier repéré), réglés, dans le socle de la règle actuelle (cote ≤ 5, écart ≥ 3 %,
  au plus 24 h avant le match), hors Winamax et OlyBet (plus de paris depuis le 19/11, rien pour les valider).
- Mise : celle des alertes, Kelly ⅛ corrigé × nombre de sources (3 au plus), pour 1 000 € de bankroll.
- Deux périodes : **choix** (tout sauf les derniers jours) et **validation** (les ``--validation-jours`` derniers jours,
  jamais regardés pour choisir). Une règle n'est proposée que si elle tient aussi en validation.
- Note d'une règle : mise par semaine × min(CLV, ROI) sur la période de choix, avec la borne basse à 95 % de la CLV
  (par match) au-dessus de zéro. Le min punit une CLV haute qui ne rapporte pas (gros écarts mal mesurés) comme un
  ROI de chance sans CLV. Classement par tranche de volume (paris par jour), pour choisir son rythme.
Rien n'est appliqué : le rapport propose, l'utilisateur décide.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from cotes import mises, simulation, stockage  # noqa: E402
from cotes.laboratoire import heure  # noqa: E402

EXCLUS = ("Winamax", "OlyBet")
Z95 = 1.96
GRILLE = {
    "ecart_min": (0.03, 0.04, 0.05, 0.06),
    "ecart_max": (math.inf, 0.10, 0.07),
    "cote_min": (1.0, 1.4, 1.7),
    "cote_max": (5.0, 4.0, 3.0, 2.5),
    "delai_max_h": (24.0, 12.0, 6.0, 2.0),
    "bookmakers": ("tous", "sans Betclic", "PMU seul"),
    "reference": ("toutes", "Pinnacle"),
    "sources_min": (1, 2),
}
ACTUELLE = {"ecart_min": 0.03, "ecart_max": math.inf, "cote_min": 1.0, "cote_max": 5.0, "delai_max_h": 24.0,
            "bookmakers": "tous", "reference": "toutes", "sources_min": 1}
TRANCHES = (("≈ 2 à 5 par jour", 2, 5), ("≈ 5 à 10 par jour", 5, 10), ("≈ 10 à 20 par jour", 10, 20),
            ("plus de 20 par jour", 20, math.inf))


def lire_donnees(dossier: Path | None) -> list[dict]:
    """Tous les paris (actifs et archivés) d'un dossier « donnees », ou de la branche origin/donnees."""
    if dossier is None:
        tmp = Path(tempfile.mkdtemp(prefix="donnees-"))
        (tmp / "archives").mkdir()
        montrer = lambda f: subprocess.run(["git", "-C", str(RACINE), "show", f"origin/donnees:{f}"],  # noqa: E731
                                           check=True, capture_output=True).stdout
        (tmp / "paris.json").write_bytes(montrer("paris.json"))
        noms = subprocess.run(["git", "-C", str(RACINE), "ls-tree", "--name-only", "origin/donnees", "archives/"],
                              check=True, capture_output=True, text=True).stdout.split()
        for f in noms:
            (tmp / f).write_bytes(montrer(f))
        dossier = tmp
    return stockage.fusionner_paris(json.loads((dossier / "paris.json").read_text(encoding="utf-8")),
                                    stockage.lire_archives(dossier))


def clv_pinnacle(p: dict) -> float | None:
    """CLV contre la clôture Pinnacle (30 min avant le match au plus), comme le suivi de Winamax."""
    return simulation.clv_finale(p) if p.get("reference") == "Pinnacle" else simulation.clv_pinnacle_propre(p)


def tranche(v: float, bornes: tuple, unite: str) -> str:
    """Libellé de la tranche de ``v`` (bornes basses incluses), triable : « 04. 4–5 % », « 05. 10 % et plus »."""
    f = lambda x: f"{x:g}".replace(".", ",")  # noqa: E731
    for i, b in enumerate(bornes):
        if v < b:
            return f"{i + 1:02d}. " + (f"moins de {f(b)}{unite}" if i == 0 else f"{f(bornes[i - 1])}–{f(b)}{unite}")
    return f"{len(bornes) + 1:02d}. {f(bornes[-1])}{unite} et plus"


def lignes(paris: list[dict]) -> list[dict]:
    """Paris retenus pour l'analyse, réduits aux champs utiles ; mise des alertes pour 1 000 €."""
    socle = []
    for p in paris:
        t, debut, cote, ecart = heure(p.get("detecte")), heure(p.get("debut")), p.get("cote"), p.get("ecart")
        if (not t or not debut or not isinstance(cote, (int, float)) or not isinstance(ecart, (int, float))
                or p.get("bookmaker") in EXCLUS):
            continue
        delai = (debut - t).total_seconds() / 3600
        if cote <= 5.0 and round(ecart, 6) >= 0.03 and 0 < delai <= 24.0:
            socle.append((p, t, delai))
    sources = simulation.sources_par_selection([p for p, _, _ in socle])
    premiers = simulation.premiers_par_selection([p for p, _, _ in socle])
    out = []
    for p, t, delai in socle:
        if id(p) not in premiers or p.get("gain") is None or p.get("statut") not in stockage.STATUTS_REGLES:
            continue
        n_src = len(sources.get(simulation.cle_selection_unique(p), ()))
        mise = mises.mise_du_mode("kelly", p) * simulation.facteur_sources(n_src)
        out.append({"t": t, "delai": delai, "cote": p["cote"], "ecart": p["ecart"], "bookmaker": p["bookmaker"],
                    "reference": p.get("reference"), "sources": n_src, "sport": p.get("sport"),
                    "marche": p.get("marche"), "match": p.get("match_id") or p.get("id"), "mise": mise,
                    "tranche_ecart": tranche(100 * p["ecart"], (4, 5, 6, 10), " %"),
                    "tranche_cote": tranche(p["cote"], (1.5, 2, 3), ""),
                    "tranche_delai": tranche(delai, (1, 3, 6, 12), " h"),
                    "gain": p["gain"] / (p.get("mise") or simulation.MISE) * mise, "clv": clv_pinnacle(p)})
    return out


class Tableau:
    """Colonnes numpy d'une période, pour noter des milliers de règles vite."""

    def __init__(self, L: list[dict], semaines: float):
        import numpy as np
        self.np, self.semaines, self.n = np, max(semaines, 1 / 7), len(L)
        col = lambda k: np.array([x[k] for x in L], dtype=float)  # noqa: E731
        self.cote, self.ecart, self.delai, self.mise, self.gain = (col(k) for k in ("cote", "ecart", "delai", "mise",
                                                                                     "gain"))
        self.sources = col("sources")
        self.clv = np.array([np.nan if x["clv"] is None else x["clv"] for x in L], dtype=float)
        self.book = np.array([x["bookmaker"] for x in L], dtype=object)
        self.pinnacle = np.array([x["reference"] == "Pinnacle" for x in L])
        ids = {m: i for i, m in enumerate(dict.fromkeys(x["match"] for x in L))}
        self.match = np.array([ids[x["match"]] for x in L], dtype=int)

    def masque(self, r: dict):
        np = self.np
        m = ((self.ecart >= r["ecart_min"] - 1e-9) & (self.ecart < r["ecart_max"]) & (self.cote >= r["cote_min"])
             & (self.cote <= r["cote_max"]) & (self.delai <= r["delai_max_h"]) & (self.sources >= r["sources_min"]))
        if r["bookmakers"] == "sans Betclic":
            m &= self.book != "Betclic"
        elif r["bookmakers"] == "PMU seul":
            m &= self.book == "PMU"
        if r["reference"] == "Pinnacle":
            m &= self.pinnacle
        return m & np.ones(self.n, dtype=bool)

    def mesurer(self, r: dict) -> dict:
        np, m = self.np, self.masque(r)
        n = int(m.sum())
        out = {"n": n, "par_jour": n / (7 * self.semaines), "mise": 0.0, "gain": 0.0, "roi": None, "clv": None,
               "clv_bas": None, "clv_n": 0, "matchs": 0}
        if not n:
            return out
        mise, gain = float(self.mise[m].sum()), float(self.gain[m].sum())
        out.update(mise=mise, gain=gain, roi=gain / mise if mise else None)
        a = m & ~np.isnan(self.clv)
        k = int(a.sum())
        if k >= 2:
            v, g = self.clv[a], self.match[a]
            moy = float(v.mean())
            somme, compte = np.bincount(g, weights=v), np.bincount(g)
            utiles = compte > 0
            nm = int(utiles.sum())
            et = (math.sqrt(float(((somme[utiles] - moy * compte[utiles]) ** 2).sum()) * nm / (nm - 1)) / k
                  if nm >= 2 else None)
            out.update(clv=moy, clv_n=k, matchs=nm, clv_bas=moy - Z95 * et if et else None)
        return out


def note(s: dict, semaines: float) -> float | None:
    """Gain prudent par semaine : mise par semaine × min(CLV, ROI) ; None si la CLV n'est pas sûrement positive."""
    if s["clv_bas"] is None or s["clv_bas"] <= 0 or s["roi"] is None or s["n"] < 30:
        return None
    return s["mise"] / semaines * min(s["clv"], s["roi"])


def texte_regle(r: dict) -> str:
    morceaux = [f"écart {100 * r['ecart_min']:.0f}" + (f"–{100 * r['ecart_max']:.0f} %" if r["ecart_max"] < 1
                                                        else " % et plus"),
                f"cote {r['cote_min']:.2f}–{r['cote_max']:.2f}".replace(".", ","),
                f"au plus {r['delai_max_h']:.0f} h avant"]
    if r["bookmakers"] != "tous":
        morceaux.append(r["bookmakers"])
    if r["reference"] != "toutes":
        morceaux.append("référence Pinnacle seule")
    if r["sources_min"] > 1:
        morceaux.append(f"{r['sources_min']} sources ou plus")
    return " · ".join(morceaux)


def pc(x, d=1) -> str:
    return "—" if x is None else f"{100 * x:+.{d}f} %".replace(".", ",")


def eu(x) -> str:
    return f"{x:+.0f} €"


def ligne_table(nom: str, a: dict, b: dict, sa: float, sb: float) -> str:
    return (f"| {nom} | {a['par_jour']:.1f} | {pc(a['roi'])} | {pc(a['clv'])} | {eu(a['gain'] / sa)} | "
            f"{b['par_jour']:.1f} | {pc(b['roi'])} | {pc(b['clv'])} | {eu(b['gain'] / sb)} |")


def diagnostic(L: list[dict], cle: str, debut_b: datetime, min_n: int = 40) -> list[str]:
    """Gain, ROI et CLV par valeur d'un champ (tranche, bookmaker, sport, marché), sur les deux périodes : rien n'est
    choisi ici. Les tranches gardent leur ordre, le reste est trié par nombre de paris."""
    from collections import defaultdict
    groupes = defaultdict(list)
    for x in L:
        groupes[x[cle]].append(x)
    ordre = (lambda kv: kv[0]) if cle.startswith("tranche") else (lambda kv: -len(kv[1]))
    out = []
    for k, G in sorted(groupes.items(), key=ordre):
        if len(G) < min_n:
            continue
        cells = []
        for P in ([x for x in G if x["t"] < debut_b], [x for x in G if x["t"] >= debut_b]):
            mise, gain = sum(x["mise"] for x in P), sum(x["gain"] for x in P)
            clvs = [x["clv"] for x in P if x["clv"] is not None]
            cells += [str(len(P)), eu(gain), pc(gain / mise if mise else None),
                      pc(sum(clvs) / len(clvs) if clvs else None)]
        nom = k[4:] if cle.startswith("tranche") else k
        out.append(f"| {nom} | " + " | ".join(cells) + " |")
    return out


def analyser(paris: list[dict], validation_jours: int = 15, maintenant: datetime | None = None) -> str:
    L = lignes(paris)
    if not L:
        return "Aucun pari réglé à analyser."
    maintenant = maintenant or max(x["t"] for x in L)
    debut_b = maintenant - timedelta(days=validation_jours)
    A = [x for x in L if x["t"] < debut_b]
    B = [x for x in L if x["t"] >= debut_b]
    sa = max((debut_b - min(x["t"] for x in L)).total_seconds() / 604800, 1 / 7)
    sb = max(validation_jours / 7, 1 / 7)
    TA, TB = Tableau(A, sa), Tableau(B, sb)
    regles = [dict(zip(GRILLE, v)) for v in itertools.product(*GRILLE.values()) if v[0] < v[1]]
    notes = []
    for r in regles:
        a = TA.mesurer(r)
        s = note(a, sa)
        if s is not None:
            notes.append((s, r, a))
    notes.sort(key=lambda x: -x[0])
    act_a, act_b = TA.mesurer(ACTUELLE), TB.mesurer(ACTUELLE)
    j = lambda t: t.astimezone(timezone(timedelta(hours=1))).strftime("%d/%m")  # noqa: E731
    out = [f"# Analyse des filtres de prise · paris réglés jusqu’au {j(maintenant)}",
           "",
           f"Paris uniques réglés, mise des alertes (Kelly ⅛ corrigé × sources, 1 000 € de bankroll). "
           f"**Choix** : {j(min(x['t'] for x in L))} → {j(debut_b)} ({len(A)} paris). "
           f"**Validation** : {j(debut_b)} → {j(maintenant)} ({len(B)} paris, jamais regardés pour choisir). "
           f"{len(regles)} règles essayées.",
           "",
           "Gain : euros par semaine. Une règle est proposée si sa CLV est sûrement positive sur le choix ; elle n'est "
           "à adopter que si la validation va dans le même sens (CLV et ROI positifs).",
           "",
           "| Règle | Choix : paris/jour | ROI | CLV | Gain/sem. | Validation : paris/jour | ROI | CLV | Gain/sem. |",
           "|---|---|---|---|---|---|---|---|---|",
           ligne_table("**Règle actuelle** · " + texte_regle(ACTUELLE), act_a, act_b, sa, sb)]
    for nom, lo, hi in TRANCHES:
        dans = [x for x in notes if lo <= x[2]["par_jour"] < hi][:3]
        for i, (_, r, a) in enumerate(dans):
            b = TB.mesurer(r)
            tient = b["n"] >= 10 and (b["clv"] or 0) > 0 and (b["roi"] or 0) > 0
            out.append(ligne_table(f"{nom} n°{i + 1}{' ✅' if tient else ' ❌'} · {texte_regle(r)}", a, b, sa, sb))
    out += ["", "✅ : CLV et ROI positifs en validation (10 paris au moins). ❌ : ne tient pas, à ne pas adopter.",
            "", "## Repères (rien n'est choisi sur ces lignes)", ""]
    for cle, titre in (("tranche_ecart", "Écart annoncé"), ("tranche_cote", "Cote"), ("tranche_delai", "Délai avant match"),
                       ("bookmaker", "Bookmaker"), ("sport", "Sport"), ("marche", "Marché")):
        out += [f"| {titre} | Choix : paris | Gain | ROI | CLV | Validation : paris | Gain | ROI | CLV |",
                "|---|---|---|---|---|---|---|---|---|", *diagnostic(L, cle, debut_b), ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--donnees", type=Path, default=None)
    ap.add_argument("--validation-jours", type=int, default=15)
    ap.add_argument("--sortie", type=Path, default=None)
    args = ap.parse_args(argv)
    rapport = analyser(lire_donnees(args.donnees), args.validation_jours)
    if args.sortie:
        args.sortie.write_text(rapport + "\n", encoding="utf-8")
    print(rapport)


if __name__ == "__main__":
    main()
