"""Analyse des filtres de prise, à relancer tous les 10 jours : quels critères donneraient le meilleur équilibre entre
CLV, ROI, gain et nombre de paris ?

Usage : ``python scripts/analyse_filtres.py [--donnees DOSSIER] [--validation-jours 15] [--sortie rapport.md]
[--audit audit.md]`` (``--audit`` : audit complet en plus, voir plus bas).
Sans ``--donnees``, ``paris.json`` et ``archives/`` sont lus sur la branche ``origin/donnees`` (``git fetch`` avant).

Méthode, pour ne pas choisir la combinaison la plus chanceuse :
- Paris : un par cote française (premier repéré), réglés, dans le socle de la règle actuelle (cote ≤ 5, écart ≥ 3 %,
  au plus 36 h avant le match), hors Winamax et OlyBet (plus de paris depuis le 19/11, rien pour les valider).
- Mise : celle des alertes, Kelly ⅛ corrigé × nombre de sources (3 au plus), 5 % par ticket, pour 1 000 € de bankroll.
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
from cotes.temps import instant as heure  # noqa: E402

EXCLUS = ("Winamax", "OlyBet")
Z95 = 1.96
GRILLE = {
    "ecart_min": (0.03, 0.04, 0.05, 0.06),
    "ecart_max": (math.inf, 0.10, 0.07),
    "cote_min": (1.0, 1.4, 1.7),
    "cote_max": (5.0, 4.0, 3.0, 2.5),
    "delai_max_h": (36.0, 24.0, 12.0, 6.0, 2.0),
    "bookmakers": ("tous", "sans Betclic", "PMU seul"),
    "reference": ("toutes", "sans Polymarket seul", "Pinnacle"),
    "sources_min": (1, 2),
}
# Règle jouée depuis le 30/11 (cotes/simulation.py, motif_hors_jeu) ; les paris écartés (écart 3–4 %, Betclic) restent
# pris et réglés : la grille peut toujours les remettre.
# Polymarket seul observé, 24 à 36 h joués et mise ≥ 4 € depuis le 3/12 (docs/analyses-filtres/2026-12-03-filtres.md).
ACTUELLE = {"ecart_min": 0.04, "ecart_max": math.inf, "cote_min": 1.0, "cote_max": 5.0, "delai_max_h": 36.0,
            "bookmakers": "sans Betclic", "reference": "sans Polymarket seul", "sources_min": 1, "mise_min": 4.0}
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


# Plafond par ticket pour 1 000 € (simulation.mise_jouee, 04/12/2026).
PLAFOND = simulation.KELLY_BANKROLL_CONSEIL * simulation.PLAFOND_TICKET


def lignes(paris: list[dict]) -> list[dict]:
    """Paris retenus pour l'analyse, réduits aux champs utiles ; mise des alertes pour 1 000 €."""
    socle = []
    for p in paris:
        t, debut, cote, ecart = heure(p.get("detecte")), heure(p.get("debut")), p.get("cote"), p.get("ecart")
        if (not t or not debut or not isinstance(cote, (int, float)) or not isinstance(ecart, (int, float))
                or p.get("bookmaker") in EXCLUS):
            continue
        delai = (debut - t).total_seconds() / 3600
        if cote <= 5.0 and round(ecart, 6) >= 0.03 and 0 < delai <= simulation.AVANCE_MAX_JEU_H:
            socle.append((p, t, delai))
    # Sources comme le bilan et les alertes (relecture du 04/12/2026) : références jouées connues à la décision.
    n_sources = simulation.compteur_sources(paris)
    premiers = simulation.premiers_par_selection([p for p, _, _ in socle])
    out = []
    for p, t, delai in socle:
        if id(p) not in premiers or p.get("gain") is None or p.get("statut") not in stockage.STATUTS_REGLES:
            continue
        n_src = n_sources(p)
        mise = min(mises.mise_du_mode("kelly", p) * simulation.facteur_sources(n_src), PLAFOND)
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
        self.poly_seul = np.array([x["reference"] == "Polymarket" and x["sources"] < 2 for x in L])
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
        elif r["reference"] == "sans Polymarket seul":
            m &= ~self.poly_seul
        if r.get("mise_min"):
            m &= self.mise >= r["mise_min"] - 1e-9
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
    if r["reference"] == "Pinnacle":
        morceaux.append("référence Pinnacle seule")
    elif r["reference"] == "sans Polymarket seul":
        morceaux.append("sans Polymarket seul")
    if r.get("mise_min"):
        morceaux.append(f"mise ≥ {r['mise_min']:g} €")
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
           ligne_table("**Règle jouée** · " + texte_regle(ACTUELLE), act_a, act_b, sa, sb)]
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


# ================================================================================================= audit complet
# Base : l'option jouée depuis le 30/11 (règle de prise, écart ≥ 4 %, sans Betclic). Chaque critère est découpé en
# tranches sur les deux périodes ; un retrait n'est conseillé que si la tranche perd (ROI) **et** ne bat pas la
# clôture (CLV ≤ 0) sur les deux. Volets à part : élargir (écart 2–3 %, plus de 24 h, cote > 5, Winamax, OlyBet, sur
# les paris d'avant le 19/11), Winamax en détail, et mises (rejeu de l'historique, simulation de 6 mois : risque de
# perdre la moitié de la bankroll).
from collections import defaultdict  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

PARIS = ZoneInfo("Europe/Paris")
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
SANS = ("Betclic", "Winamax", "OlyBet")
ECART_MIN = 0.04


def lignes_toutes(paris: list[dict]) -> list[dict]:
    """Tous les paris uniques réglés (premier repéré par cote française), avec la mise des alertes et les champs
    d'audit. ``socle`` : dans la règle actuelle (cote ≤ 5, écart ≥ 3 %, 0 < délai ≤ 24 h)."""
    n_sources = simulation.compteur_sources(paris)     # comme le bilan (relecture du 04/12/2026)
    premiers = simulation.premiers_par_selection(paris)
    out = []
    for p in paris:
        if id(p) not in premiers or p.get("gain") is None or p.get("statut") not in stockage.STATUTS_REGLES:
            continue
        t, debut, cote, ecart = heure(p.get("detecte")), heure(p.get("debut")), p.get("cote"), p.get("ecart")
        if not t or not debut or not isinstance(cote, (int, float)) or not isinstance(ecart, (int, float)) or cote <= 1:
            continue
        delai = (debut - t).total_seconds() / 3600
        n_src = n_sources(p)
        base = mises.mise_du_mode("kelly", p)
        local = t.astimezone(PARIS)
        out.append({
            "t": t, "cote": cote, "ecart": ecart, "delai": delai, "bookmaker": p.get("bookmaker"),
            "reference": p.get("reference"), "sport": p.get("sport"), "marche": p.get("marche"),
            "periode": p.get("periode"), "match": p.get("match_id") or p.get("id"), "sources": n_src,
            "mise_base": base, "mise": min(base * simulation.facteur_sources(n_src), PLAFOND),
            "rendement": p["gain"] / (p.get("mise") or simulation.MISE), "clv": clv_pinnacle(p),
            "age_pinnacle": p.get("age_prix_pinnacle_s"), "age_cote": p.get("age_cote_prise_s"),
            "limite": p.get("limite_pinnacle"), "marge": p.get("marge_pinnacle"),
            "mouvement": p.get("mouvement_pinnacle"), "trj": p.get("trj_bookmaker"),
            "heure": local.hour, "jour": local.weekday(),
            "socle": cote <= 5.0 and round(ecart, 6) >= 0.03 and 0 < delai <= 24.0,
        })
    for x in out:
        x["gain"] = x["rendement"] * x["mise"]
    return out


def option4(x: dict) -> bool:
    return x["socle"] and x["ecart"] >= ECART_MIN - 1e-9 and x["bookmaker"] not in SANS


def stats(L: list[dict]) -> dict:
    mise, gain = sum(x["mise"] for x in L), sum(x["gain"] for x in L)
    c = [(x["clv"], x["match"]) for x in L if x["clv"] is not None]
    clv = bas = None
    if len(c) >= 2:
        clv = sum(v for v, _ in c) / len(c)
        somme, compte = defaultdict(float), defaultdict(int)
        for v, m in c:
            somme[m] += v
            compte[m] += 1
        k = len(somme)
        if k >= 2:
            et = math.sqrt(sum((somme[m] - clv * compte[m]) ** 2 for m in somme) * k / (k - 1)) / len(c)
            bas = clv - 1.96 * et
    return {"n": len(L), "mise": mise, "gain": gain, "roi": gain / mise if mise else None, "clv": clv,
            "clv_bas": bas, "clv_n": len(c)}


DIMENSIONS = (
    ("Écart annoncé", lambda x: tranche(100 * x["ecart"], (5, 6, 7, 10, 15), " %")),
    ("Cote", lambda x: tranche(x["cote"], (1.5, 1.8, 2.2, 3, 4), "")),
    ("Délai avant le match", lambda x: tranche(x["delai"], (0.5, 1, 3, 6, 12), " h")),
    ("Âge du prix Pinnacle", lambda x: None if x["age_pinnacle"] is None else
     tranche(x["age_pinnacle"] / 60, (0.5, 1, 2, 3, 5), " min")),
    ("Âge de la cote française", lambda x: None if x["age_cote"] is None else
     tranche(x["age_cote"] / 60, (1, 2, 5, 10), " min")),
    ("Sport", lambda x: x["sport"]),
    ("Marché", lambda x: x["marche"]),
    ("Partie du match", lambda x: x["periode"]),
    ("Référence", lambda x: x["reference"]),
    ("Nombre de sources", lambda x: f"{min(x['sources'], 3)} source{'s' if x['sources'] > 1 else ''}"),
    ("Bookmaker", lambda x: x["bookmaker"]),
    ("Heure de détection (Paris)", lambda x: tranche(x["heure"], (6, 12, 15, 18, 21), " h")),
    ("Jour de détection", lambda x: f"{x['jour']}. {JOURS[x['jour']]}"),
    ("Liquidité Pinnacle (mise max)", lambda x: None if x["limite"] is None else
     tranche(x["limite"], (100, 250, 500, 1000, 3000), " €")),
    ("Marge Pinnacle", lambda x: None if x["marge"] is None else tranche(100 * x["marge"], (4, 5, 6, 8), " %")),
    ("Mouvement Pinnacle avant détection", lambda x: None if x["mouvement"] is None else
     ("1. baisse" if x["mouvement"] < -0.005 else "2. stable" if x["mouvement"] <= 0.005 else "3. hausse")),
    ("TRJ du bookmaker", lambda x: None if x["trj"] is None else tranche(100 * x["trj"], (88, 90, 92, 94), " %")),
)


def nom_tranche(k) -> str:
    s = str(k)
    return s.split(". ", 1)[1] if ". " in s[:4] else s


def table_dimension(L: list[dict], cle, debut_b, min_n: int = 25) -> tuple[list[str], list[tuple]]:
    """Lignes d'un critère (choix | validation) et retraits conseillés : tranches qui perdent et ne battent pas la
    clôture sur les deux périodes."""
    groupes = defaultdict(list)
    for x in L:
        k = cle(x)
        if k is not None:
            groupes[k].append(x)
    trie = sorted(groupes.items(), key=lambda kv: str(kv[0]) if ". " in str(kv[0])[:4] else -len(kv[1]))
    lignes, retraits = [], []
    for k, G in trie:
        a, b = stats([x for x in G if x["t"] < debut_b]), stats([x for x in G if x["t"] >= debut_b])
        if a["n"] + b["n"] < min_n:
            continue
        perd = all(s["n"] >= 15 and (s["roi"] or 0) < 0 and (s["clv"] is None or s["clv"] <= 0) for s in (a, b))
        if perd:
            retraits.append((nom_tranche(k), a, b))
        lignes.append(f"| {nom_tranche(k)}{' ⛔' if perd else ''} | {a['n']} | {eu(a['gain'])} | {pc(a['roi'])} | "
                      f"{pc(a['clv'])} | {b['n']} | {eu(b['gain'])} | {pc(b['roi'])} | {pc(b['clv'])} |")
    return lignes, retraits


def moities(L: list[dict]) -> tuple[list[dict], list[dict]]:
    L = sorted(L, key=lambda x: x["t"])
    return L[: len(L) // 2], L[len(L) // 2:]


def ligne_moities(nom: str, L: list[dict]) -> str:
    a, b = (stats(m) for m in moities(L))
    return (f"| {nom} | {a['n']} | {pc(a['roi'])} | {pc(a['clv'])} | {b['n']} | {pc(b['roi'])} | {pc(b['clv'])} |")


# ------------------------------------------------------------------------------------------------------------ mises
MODES = (("Kelly 1/16", 1 / 16, True), ("**Kelly ⅛ (actuelle)**", 1 / 8, True), ("Kelly 1/6", 1 / 6, True),
         ("Kelly ¼", 1 / 4, True), ("Kelly ½", 1 / 2, True), ("Kelly ⅛ sans × sources", 1 / 8, False),
         ("Fixe 1 % de la bankroll", None, True))


def part_misee(x: dict, fraction: float | None, avec_sources: bool) -> float:
    """Part de la bankroll misée sur un pari : Kelly fractionné sur l'avantage corrigé, 5 % au plus, × sources."""
    if fraction is None:
        f = 0.01
    else:
        f = min(fraction * simulation.avantage_compte(x["ecart"]) / (x["cote"] - 1), simulation.KELLY_PLAFOND_CONSEIL)
        f = f or 0.001                                            # repli d'1 € pour 1 000 €, comme les bilans
    return f * (simulation.facteur_sources(x["sources"]) if avec_sources else 1)


def base_de_mise(b, base):
    """Bankroll de mise des alertes (cotes/alertes/bankroll.py) : baisse tout de suite quand la bankroll passe 10 %
    sous elle, monte par paliers de +20 % quand la bankroll atteint le palier suivant. Marche aussi sur des tableaux."""
    import numpy as np
    from cotes.alertes.bankroll import BAISSE, PALIER
    b, base = np.asarray(b, dtype=float), np.asarray(base, dtype=float)
    sauts = np.floor(np.log(np.maximum(b / base, 1e-12)) / np.log(PALIER))
    return np.where(b < base * BAISSE, b, np.where(sauts >= 1, base * PALIER ** sauts, base))


def rejouer(L: list[dict], fraction, avec_sources, paliers: bool = True) -> dict:
    """Historique rejoué dans l'ordre. Mise sur la bankroll de mise des alertes (paliers de +20 %, baisse sous 90 %),
    ou sur la bankroll du moment à chaque pari (``paliers=False``)."""
    b, base, haut, pire = 1000.0, 1000.0, 1000.0, 0.0
    for x in sorted(L, key=lambda x: x["t"]):
        b += (base if paliers else b) * part_misee(x, fraction, avec_sources) * x["rendement"]
        base = float(base_de_mise(b, base))
        haut = max(haut, b)
        pire = max(pire, 1 - b / haut)
    return {"final": b, "baisse": pire}


def simuler(L: list[dict], fraction, avec_sources, jours: int = 182, essais: int = 2000, part_avantage: float = 1.0,
            graine: int = 1, paliers: bool = True) -> dict:
    """6 mois tirés au hasard parmi les paris de la règle, au même rythme. Probabilité réelle : celle de la cote de
    clôture (avantage = CLV du pari, ou CLV moyenne s'il n'est pas mesuré), × ``part_avantage`` (1 : avantage réel,
    0 : aucun avantage). Rend la bankroll médiane, le risque de perdre la moitié à un moment et de finir en perte."""
    import numpy as np
    rng = np.random.default_rng(graine)
    duree = max((max(x["t"] for x in L) - min(x["t"] for x in L)).days, 1)
    n = int(len(L) / duree * jours)
    clvs = [x["clv"] for x in L if x["clv"] is not None]
    moyenne = sum(clvs) / len(clvs) if clvs else 0.0
    cote = np.array([x["cote"] for x in L])
    avantage = np.array([(x["clv"] if x["clv"] is not None else moyenne) for x in L]) * part_avantage
    proba = np.clip((1 + avantage) / cote, 0.001, 0.999)
    part = np.array([part_misee(x, fraction, avec_sources) for x in L])
    b, haut, moitie = np.full(essais, 1000.0), np.full(essais, 1000.0), np.zeros(essais, dtype=bool)
    base = np.full(essais, 1000.0)
    for _ in range(n):
        i = rng.integers(0, len(L), essais)
        gagne = rng.random(essais) < proba[i]
        b += (base if paliers else b) * part[i] * np.where(gagne, cote[i] - 1, -1.0)
        base = base_de_mise(b, base)
        haut = np.maximum(haut, b)
        moitie |= b <= haut / 2
    p10, p90 = np.percentile(b, [10, 90])
    return {"mediane": float(np.median(b)), "p10": float(p10), "p90": float(p90), "moitie": float(moitie.mean()),
            "perte": float((b < 1000).mean()), "paris": n}


# ----------------------------------------------------------------------------------------------------------- rapport
def auditer(paris: list[dict], validation_jours: int = 15, winamax_suivi: list | None = None) -> str:
    T = lignes_toutes(paris)
    O = [x for x in T if option4(x)]
    fin = max(x["t"] for x in T)
    debut_b = fin - timedelta(days=validation_jours)
    j = lambda t: t.astimezone(PARIS).strftime("%d/%m")  # noqa: E731
    sa, sb = stats([x for x in O if x["t"] < debut_b]), stats([x for x in O if x["t"] >= debut_b])
    out = [f"# Audit complet · paris réglés jusqu’au {j(fin)}", "",
           f"Base : règle actuelle, écart ≥ 4 %, sans Betclic (option 4 du 30/11). Mise des alertes : Kelly ⅛ corrigé "
           f"× sources, 1 000 €. **Choix** : jusqu’au {j(debut_b)} ({sa['n']} paris, {eu(sa['gain'])}, ROI "
           f"{pc(sa['roi'])}, CLV {pc(sa['clv'])}). **Validation** : depuis le {j(debut_b)} ({sb['n']} paris, "
           f"{eu(sb['gain'])}, ROI {pc(sb['roi'])}, CLV {pc(sb['clv'])}).", "",
           "⛔ : la tranche perd **et** ne bat pas la clôture sur les deux périodes : à retirer. Sans ⛔, rien n'est "
           "assez sûr pour changer la règle.", ""]
    tous_retraits = []
    out.append("## 1. Chaque critère, tranche par tranche")
    for titre, cle in DIMENSIONS:
        lignes, retraits = table_dimension(O, cle, debut_b)
        tous_retraits += [(titre, *r) for r in retraits]
        if lignes:
            out += ["", f"### {titre}", "", "| Tranche | Choix : paris | Gain | ROI | CLV | Validation : paris | Gain | "
                    "ROI | CLV |", "|---|---|---|---|---|---|---|---|---|", *lignes]
    out += ["", "## 2. Retraits conseillés", ""]
    if tous_retraits:
        out += [f"- **{t} : {k}** — choix {a['n']} paris, {eu(a['gain'])}, CLV {pc(a['clv'])} ; validation {b['n']} "
                f"paris, {eu(b['gain'])}, CLV {pc(b['clv'])}." for t, k, a, b in tous_retraits]
    else:
        out.append("Aucun : aucune tranche ne perd sur les deux périodes à la fois.")

    avant = [x for x in T if x["t"] < heure("2026-11-19T08:00:00+00:00")]
    base_avant = lambda x: x["bookmaker"] not in SANS and x["cote"] <= 5 and 0 < x["delai"] <= 24  # noqa: E731
    out += ["", "## 3. Élargir ? (en deux moitiés : paris d'avant le 19/11, plus les observés depuis le 30/11)", "",
            "| Ajout | 1re moitié : paris | ROI | CLV | 2e moitié : paris | ROI | CLV |", "|---|---|---|---|---|---|---|",
            ligne_moities("Écart 2 à 3 %", [x for x in avant if base_avant(x) and 0.02 <= x["ecart"] < 0.03]),
            ligne_moities("Écart 3 à 4 %", [x for x in avant if base_avant(x) and 0.03 <= x["ecart"] < 0.04]),
            ligne_moities("Plus de 24 h avant (observés depuis le 30/11)",
                          [x for x in T if x["bookmaker"] not in SANS and x["cote"] <= 5 and x["ecart"] >= ECART_MIN
                           and x["delai"] > 24]),
            ligne_moities("Cote de 5 à 10", [x for x in avant if x["bookmaker"] not in SANS and 5 < x["cote"] <= 10
                                             and x["ecart"] >= ECART_MIN and 0 < x["delai"] <= 24]),
            *[ligne_moities(b, [x for x in avant if x["bookmaker"] == b and x["cote"] <= 5 and x["ecart"] >= ECART_MIN
                                and 0 < x["delai"] <= 24]) for b in ("Betclic", "Winamax", "OlyBet")]]

    W = [x for x in T if x["bookmaker"] == "Winamax" and x["cote"] <= 5 and x["ecart"] >= 0.03 and 0 < x["delai"] <= 24]
    out += ["", "## 4. Winamax : une tranche qui battrait la clôture ?", "",
            f"{len(W)} paris Winamax (jusqu’au 18/11), en deux moitiés. ✅ : CLV positive sur les deux moitiés "
            "(25 paris au moins chacune).", ""]
    trouve = []
    for titre, cle in DIMENSIONS:
        groupes = defaultdict(list)
        for x in W:
            k = cle(x)
            if k is not None:
                groupes[k].append(x)
        for k, G in groupes.items():
            a, b = (stats(m) for m in moities(G))
            if a["clv_n"] >= 25 and b["clv_n"] >= 25 and a["clv"] > 0 and b["clv"] > 0:
                trouve.append(f"| {titre} : {nom_tranche(k)} ✅ | {a['n']} | {pc(a['roi'])} | {pc(a['clv'])} | "
                              f"{b['n']} | {pc(b['roi'])} | {pc(b['clv'])} |")
    out += ["| Winamax | 1re moitié : paris | ROI | CLV | 2e moitié : paris | ROI | CLV |", "|---|---|---|---|---|---|---|",
            ligne_moities("Tout Winamax", W), *trouve]
    if winamax_suivi is not None:
        from cotes import winamax_suivi as ws
        bw = ws.bilan(winamax_suivi)
        ic = bw.get("ic95") or [None, None]
        out += ["", f"Suivi sans pari depuis le {bw['depuis']} : {bw['n']} CLV mesurées ({bw['matchs']} matchs), "
                    f"moyenne {pc(bw['moyenne'])} [{pc(ic[0])} ; {pc(ic[1])}]."]

    out += ["", "## 5. Mises : laquelle ?", "",
            "Mise sur la bankroll de mise des alertes : elle monte par paliers de +20 % (1 000 → 1 200 → 1 440 €…) et "
            "baisse dès que la bankroll passe 10 % sous elle. Rejeu : les paris de la base dans l'ordre. Simulation : 6 mois "
            "au même rythme, 2 000 essais ; « avantage réel » = la CLV mesurée, « moitié » = la moitié de la CLV, "
            "« aucun » = pas d'avantage. Risque : perdre la moitié de la bankroll à un moment des 6 mois.", "",
            "| Mise | Rejeu : bankroll finale | Pire baisse | 6 mois, avantage réel : médiane | Risque ½ | "
            "Avantage moitié : médiane | Risque ½ | Aucun avantage : médiane | Risque ½ |",
            "|---|---|---|---|---|---|---|---|---|"]
    modes = (*MODES, ("Kelly ⅛, mise recalculée à chaque pari (sans paliers)", 1 / 8, True, False))
    for nom, f, src, *opt in modes:
        pal = opt[0] if opt else True
        r = rejouer(O, f, src, paliers=pal)
        s1, s2, s0 = (simuler(O, f, src, part_avantage=k, paliers=pal) for k in (1.0, 0.5, 0.0))
        out.append(f"| {nom} | {r['final']:.0f} € | {100 * r['baisse']:.0f} % | {s1['mediane']:.0f} € | "
                   f"{100 * s1['moitie']:.1f} % | {s2['mediane']:.0f} € | {100 * s2['moitie']:.1f} % | "
                   f"{s0['mediane']:.0f} € | {100 * s0['moitie']:.1f} % |")
    return "\n".join(out)



def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--donnees", type=Path, default=None)
    ap.add_argument("--validation-jours", type=int, default=15)
    ap.add_argument("--sortie", type=Path, default=None)
    ap.add_argument("--audit", type=Path, default=None, help="écrit aussi l'audit complet dans ce fichier")
    args = ap.parse_args(argv)
    paris = lire_donnees(args.donnees)
    rapport = analyser(paris, args.validation_jours)
    if args.sortie:
        args.sortie.write_text(rapport + "\n", encoding="utf-8")
    print(rapport)
    if args.audit:
        try:
            suivi = (json.loads((args.donnees / "winamax_suivi.json").read_text(encoding="utf-8")) if args.donnees else
                     json.loads(subprocess.run(["git", "-C", str(RACINE), "show", "origin/donnees:winamax_suivi.json"],
                                               check=True, capture_output=True).stdout))
        except (OSError, ValueError, subprocess.CalledProcessError):
            suivi = None
        args.audit.write_text(auditer(paris, args.validation_jours, suivi) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
