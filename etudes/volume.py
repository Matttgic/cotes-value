"""Volume de paris : ce qui le limite et ce que des prix Pinnacle plus frais y changeraient (08/12/2026).

Deux sources :
- les paris réglés (cache ``lignes.pkl`` d'``etudes/analyse_complete.py``) : la règle jouée (prix ≤ 60 s), un filtre
  relâché à la fois (cote, délai, heure, mise), CLV par période et gain attendu (mise × CLV) ;
- les détections brutes ``opportunites/AAAA-MM-JJ.jsonl.gz`` de la branche ``donnees`` (dossier ``--opportunites``) :
  les cotes françaises dans la règle sauf l'âge du prix Pinnacle, fraîches ou bloquées par l'âge, la CLV des
  bloquées quand un pari a été pris, la durée de vie des vraies values.

Usage : ``python etudes/volume.py --cache DOSSIER --opportunites DOSSIER [--sortie FICHIER]``.
"""
from __future__ import annotations

import argparse
import gzip
import json
import pickle
import re
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

from cotes import simulation
from etudes import analyse_complete as ac

J3 = 8.0                     # jours de P3 (01–08/12)
DEBUT_RECENT = date(2026, 11, 20)
FIN = date(2026, 12, 8)
COPIE_PINNACLE_S = 905       # max-age de l'API invitée : notre copie a de 0 à 15 min
REPRISE_WINAMAX = datetime.fromisoformat("2026-12-01T18:00:00+00:00")


def regle(x, cote_max=5, delai_max=36, kelly_min=4.0, age_max=60, ecart=0.04) -> bool:
    """Règle jouée (approchée) sur une ligne de ``analyse_complete.lignes``."""
    if not (x["cote"] <= cote_max and 0 < x["delai"] <= delai_max and x["ecart"] >= ecart - 1e-9
            and x["reference"] in ac.JOUEES):
        return False
    if x["bookmaker"] in ("OlyBet", "Genybet"):
        return False
    if x["bookmaker"] == "Betclic" and x["ecart"] < 0.10 - 1e-9:
        return False
    if x["bookmaker"] == "Winamax" and x["sources"] < 2:
        return False
    if x["reference"] == "Polymarket" and x["sources"] < 2:
        return False
    if x["reference"] == "Pinnacle" and x["sources"] < 2 and x["age_pin"] is not None and x["age_pin"] > age_max:
        return False
    return ac.kelly(x["cote"], x["ecart"], x["sources"]) >= kelly_min


def _tranches(L, f, cle, bornes, fmt="{lo:g}–{hi:g}"):
    return [(fmt.format(lo=lo, hi=hi).replace(".", ","),
             ac.choisir(L, lambda x, lo=lo, hi=hi: f(x) and cle(x) is not None and lo <= cle(x) < hi))
            for lo, hi in zip(bornes, bornes[1:])]


def _bloc(titre, groupes) -> list[str]:
    out = [f"### {titre}", ""] + ac.entete("Tranche")
    out += [r for nom, G in groupes if (r := ac.ligne(nom, G, 0.04, J3))]
    return out + [""]


def partie_paris(L) -> list[str]:
    out = ["## 1. Seuils, un filtre relâché à la fois (paris réglés)", "",
           f"Paris de cote > 5 : {sum(x['cote'] > 5 for x in L)}, tous avant le 20/11 (plafond à 5 depuis le 11/11).", ""]
    out += _bloc("Cote (plafond levé à 10)", _tranches(L, lambda x: regle(x, cote_max=10), lambda x: x["cote"],
                                                      [1.0, 1.3, 1.5, 1.7, 2.0, 2.5, 3.0, 4.0, 5.0, 7.0, 10.01]))
    out += _bloc("Cote, sans mise minimale (plafond 10)",
                 _tranches(L, lambda x: regle(x, cote_max=10, kelly_min=0), lambda x: x["cote"],
                           [1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 7.0, 10.01]))
    out += _bloc("Délai avant le match (h)", _tranches(L, regle, lambda x: x["delai"], [0, 1, 3, 6, 12, 24, 36.01]))
    out += _bloc("Heure de détection (UTC)", _tranches(L, regle, lambda x: x["t"].hour,
                                                       [0, 6, 9, 12, 15, 18, 21, 24], "{lo:g}–{hi:g} h"))
    out += _bloc("Mise Kelly ⅛ × sources (sans minimum)",
                 _tranches(L, lambda x: regle(x, kelly_min=0), lambda x: ac.kelly(x["cote"], x["ecart"], x["sources"]),
                           [0, 1, 2, 3, 4, 6, 8, 12, 100], "{lo:g}–{hi:g} €"))
    out += ["### Leviers de volume", "",
            "| Variante | Paris | /jour (P3) | CLV P3 | CLV depuis 20/11 | Attendu Kelly ⅛ /30 j depuis 20/11 |",
            "|---|---|---|---|---|---|"]
    nj = (FIN - DEBUT_RECENT).days + 1
    for nom, f in [("Jouée (36 h, cote ≤ 5, 4 €, prix ≤ 60 s)", regle),
                   ("24 h au lieu de 36 h", lambda x: regle(x, delai_max=24)),
                   ("cote ≤ 10", lambda x: regle(x, cote_max=10)),
                   ("écart ≥ 3 %", lambda x: regle(x, ecart=0.03)),
                   ("mise ≥ 2 €", lambda x: regle(x, kelly_min=2)),
                   ("sans mise minimale", lambda x: regle(x, kelly_min=0)),
                   ("prix ≤ 120 s", lambda x: regle(x, age_max=120)),
                   ("prix ≤ 120 s, sans mise minimale", lambda x: regle(x, age_max=120, kelly_min=0))]:
        G = ac.choisir(L, f)
        p3 = [x for x in G if x["per"] == "P3"]
        att = ac.attendu([x for x in G if x["jour"] >= DEBUT_RECENT], "annonce", "kelly") * 30 / nj
        out.append(f"| {nom} | {len(G)} | {len(p3) / J3:.1f}".replace(".", ",") +
                   f" | {ac.clv_txt(ac.mesurer(p3))} | {ac.clv_txt(ac.mesurer([x for x in G if x['per'] != 'P1']))} "
                   f"| {ac.eu(att)} |")
    return out + [""]


def _heure(s):
    try:
        s = re.sub(r"\.\d+(?=Z|[+-]\d\d:\d\d$)", "", s)       # « 2026-12-07T02:07:00.0000000Z »
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def charger_detections(dossier: Path) -> list[dict]:
    rows = []
    for f in sorted(dossier.glob("2026-*.jsonl.gz")):
        for ligne in gzip.open(f, "rt"):
            r = json.loads(ligne)
            if r.get("reference") not in ac.JOUEES + ("Consensus",):
                continue
            t, debut = _heure(r.get("detecte")), _heure(r.get("debut"))
            if not t or not debut:
                continue
            rows.append({"t": t, "jour": t.date(), "debut": debut, "cycle": r.get("cycle_id"),
                         "sel": tuple(r.get(k) for k in ("bookmaker", "match_id", "marche", "periode", "ligne",
                                                         "issue", "joueur")),
                         "bk": r.get("bookmaker"), "sport": r.get("sport"), "ref": r.get("reference"),
                         "cote": r.get("cote"), "ecart": r.get("ecart"), "age": r.get("age_prix_pinnacle_s"),
                         "flux": r.get("flux_pinnacle"), "pariable": r.get("pariable")})
    refs = defaultdict(set)              # sources : références jouées qui voient la même cote dans le même cycle
    for r in rows:
        if r["ref"] in ac.JOUEES:
            refs[(r["sel"], r["cycle"])].add(r["ref"])
    for r in rows:
        r["n"] = len(refs[(r["sel"], r["cycle"])]) or (1 if r["ref"] != "Consensus" else 0)
    return rows


def dans_regle_sauf_age(r) -> bool:
    c, e = r["cote"], r["ecart"]
    if not isinstance(c, (int, float)) or not isinstance(e, (int, float)) or c > 5 or e < 0.04 - 1e-9:
        return False
    d = (r["debut"] - r["t"]).total_seconds() / 3600
    if not 0 < d <= 36 or r["bk"] in ("OlyBet", "Genybet") or r["ref"] != "Pinnacle" or r["pariable"] is False:
        return False
    if r["bk"] == "Betclic" and e < 0.10 - 1e-9:
        return False
    if r["bk"] == "Winamax" and (r["n"] < 2 or r["t"] < REPRISE_WINAMAX):
        return False
    return simulation.mise_conseillee({"cote": c, "ecart": e}) * simulation.facteur_sources(r["n"]) >= 4.0


def frais(r, lim=60) -> bool:
    return r["n"] >= 2 or (r["age"] is not None and r["age"] <= lim)


def partie_detections(rows, L) -> list[str]:
    dec = [r for r in rows if r["jour"].month == 12]
    out = ["## 2. Âge du prix Pinnacle : ce qu'il bloque (détections brutes, 01–08/12)", "",
           "### Âge du prix Pinnacle à la détection", "",
           "| Sport | Détections | ≤ 30 s | ≤ 60 s | ≤ 120 s | Médiane |", "|---|---|---|---|---|---|"]
    for s in ("football", "basket", "hockey", "volley", "handball"):
        A = sorted(r["age"] for r in dec if r["sport"] == s and r["ref"] == "Pinnacle" and r["age"] is not None)
        if A:
            out.append(f"| {s} | {len(A)} | {sum(a <= 30 for a in A) / len(A):.0%} | {sum(a <= 60 for a in A) / len(A):.0%}"
                       f" | {sum(a <= 120 for a in A) / len(A):.0%} | {A[len(A) // 2]} s |")
    A = sorted(r["age"] for r in rows if r["flux"] == "pinnfeed" and r["age"] is not None)
    if A:
        out.append(f"| PinnFeed gratuit (football) | {len(A)} | {sum(a <= 30 for a in A) / len(A):.0%} | "
                   f"{sum(a <= 60 for a in A) / len(A):.0%} | {sum(a <= 120 for a in A) / len(A):.0%} | {A[len(A) // 2]} s |")
    out.append("")

    paris = defaultdict(list)
    for x in L:
        paris[x["sel"]].append(x)
    sel = defaultdict(list)
    for r in dec:
        if dans_regle_sauf_age(r):
            sel[r["sel"]].append(r)
    frais_match = defaultdict(list)
    for r in rows:
        if r["ref"] == "Pinnacle" and r["age"] is not None and r["age"] <= 60:
            frais_match[r["sel"][1]].append(r["t"])
    tous = defaultdict(list)
    for r in rows:
        if r["ref"] == "Pinnacle" and (r["ecart"] or 0) >= 0.03:
            tous[r["sel"]].append(r["t"])
    cas_ordre = ("fraîche dès la 1re détection", "vieille, puis confirmée par un prix frais",
                 "bloquée : prix frais du match relu ensuite, value disparue", "bloquée : jamais relue fraîche")
    stat, clv, sport_bloque, vies = Counter(), defaultdict(list), Counter(), []
    for k, G in sel.items():
        G.sort(key=lambda r: r["t"])
        if any(frais(r) for r in G):
            cas = cas_ordre[0] if frais(G[0]) else cas_ordre[1]
            T = sorted(tous[k])
            vies.append((T[-1] - T[0]).total_seconds() / 60 if T else 0.0)
        else:
            fin = G[-1]["t"]
            relu = any(t > fin and (t - fin).total_seconds() < 3600 for t in frais_match.get(k[1], []))
            cas = cas_ordre[2] if relu else cas_ordre[3]
            sport_bloque[G[0]["sport"]] += 1
        stat[cas] += 1
        stat[(cas, "pris")] += k in paris
        v = [x["clv"] for x in paris.get(k, [])[:1] if x["clv"] is not None]
        clv[cas] += v
    out += ["### Cotes françaises dans la règle sauf l'âge (un compte par cote)", "",
            "| Cas | Cotes | /jour | Pari pris | CLV des paris pris |", "|---|---|---|---|---|"]
    for c in cas_ordre:
        v = clv[c]
        m = ac.pc(sum(v) / len(v)) if v else "–"
        out.append(f"| {c} | {stat[c]} | {stat[c] / J3:.1f}".replace(".", ",") + f" | {stat[(c, 'pris')]} | {m} ({len(v)}) |")
    out += ["", "Bloquées par sport : " + ", ".join(f"{s} {n}" for s, n in sport_bloque.most_common()) + ".", ""]
    vies.sort()
    n = len(vies)
    if n:
        p = sum(min(1.0, (v * 60 + 60) / COPIE_PINNACLE_S) for v in vies) / n
        out += ["### Durée de vie des vraies values (cotes vues avec un prix frais)", "",
                f"{n} cotes : durée médiane {vies[n // 2]:.0f} min, ≤ 2 min {sum(v <= 2 for v in vies) / n:.0%}, "
                f"≤ 5 min {sum(v <= 5 for v in vies) / n:.0%}. Avec notre copie de 0 à 15 min, une value de durée V est "
                f"vue avec un prix ≤ 60 s une fois sur (V + 60 s) / 905 s : {p:.0%} des vraies values sont vues, "
                f"soit un facteur {1 / p:.1f}".replace(".", ",") + f" avec un prix toujours frais (modèle, borne haute).", ""]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--opportunites", type=Path, required=True)
    ap.add_argument("--sortie", type=Path)
    a = ap.parse_args(argv)
    L = pickle.loads((a.cache / "lignes.pkl").read_bytes())
    texte = "\n".join(["# Volume : tables (08/12/2026)", "",
                       "Généré par `python etudes/volume.py`. Lecture : [2026-12-08-volume.md](2026-12-08-volume.md). "
                       "Colonnes comme dans [2026-12-08-analyse-complete-tables.md](2026-12-08-analyse-complete-tables.md).",
                       ""] + partie_paris(L) + partie_detections(charger_detections(a.opportunites), L))
    if a.sortie:
        a.sortie.write_text(texte, encoding="utf-8")
    else:
        print(texte)


if __name__ == "__main__":
    main()
