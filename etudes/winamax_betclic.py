"""Winamax et Betclic : où leurs values tiennent-elles ? Et combien de temps une value reste-t-elle jouable ?

Étude du 1/12/2026 (docs/analyses-filtres/2026-12-01-winamax-betclic.md). Usage :

    python etudes/winamax_betclic.py --donnees DOSSIER [--sortie rapport.md]

``DOSSIER`` : la branche « donnees » (paris.json, archives/, cotes/ pour la durée de vie). Paris uniques réglés (un par
cote française, premier repéré), socle de la règle (cote ≤ 5, écart ≥ 3 %, au plus 24 h avant le match), mise des
alertes (Kelly ⅛ × sources, 1 000 €), comme ``scripts/analyse_filtres.py``. Chaque groupe est coupé en deux moitiés
dans le temps : une piste n'est retenue que si la CLV est positive sur les deux.
"""
from __future__ import annotations

import argparse
import gzip
import json
import statistics
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "scripts"))

import analyse_filtres as af  # noqa: E402
from cotes import simulation, stockage  # noqa: E402

BOOKMAKERS = ("PMU", "Betclic", "Unibet", "NetBet", "Winamax", "OlyBet")
FILTRES = (
    ("socle", lambda x: True),
    ("écart ≥ 10 %", lambda x: x["ecart"] >= 0.10 - 1e-9),
    ("2 sources et plus", lambda x: x["sources"] >= 2),
    ("écart ≥ 10 % ou 2 sources", lambda x: x["ecart"] >= 0.10 - 1e-9 or x["sources"] >= 2),
    ("écart ≥ 6 %", lambda x: x["ecart"] >= 0.06 - 1e-9),
    ("écart 4–10 %, 1 source", lambda x: 0.04 - 1e-9 <= x["ecart"] < 0.10 and x["sources"] < 2),
)
DIMENSIONS = (
    ("Sport", lambda x: x["sport"]),
    ("Marché", lambda x: x["marche"]),
    ("Sport × marché", lambda x: f'{x["sport"]} · {x["marche"]}'),
    ("Partie du match", lambda x: x["periode"]),
    ("Référence", lambda x: x["reference"]),
    ("Écart annoncé", lambda x: af.tranche(100 * x["ecart"], (4, 5, 6, 10), " %")),
    ("Cote", lambda x: af.tranche(x["cote"], (1.5, 2, 3), "")),
    ("Délai avant le match", lambda x: af.tranche(x["delai"], (1, 3, 6, 12), " h")),
    ("Sources", lambda x: f'{min(x["sources"], 3)} source{"s" if x["sources"] > 1 else ""}'),
)


def pc(v) -> str:
    return "–" if v is None else f"{100 * v:+.1f} %".replace(".", ",")


def ligne(nom: str, G: list[dict]) -> str:
    G = sorted(G, key=lambda x: x["t"])
    milieu = G[len(G) // 2]["t"]
    s, a, b = af.stats(G), af.stats([x for x in G if x["t"] < milieu]), af.stats([x for x in G if x["t"] >= milieu])
    return (f"| {nom} | {s['n']} | {s['gain']:+.0f} € | {pc(s['roi'])} | {pc(s['clv'])} | {pc(s['clv_bas'])} | "
            f"{pc(a['roi'])} / {pc(a['clv'])} | {pc(b['roi'])} / {pc(b['clv'])} |")


ENTETE = ["| Groupe | Paris | Gain | ROI | CLV | CLV basse (95 %) | 1ʳᵉ moitié ROI / CLV | 2ᵉ moitié ROI / CLV |",
          "|---|---|---|---|---|---|---|---|"]


def filtres(L: list[dict]) -> list[str]:
    out = ["## Filtres simples, par bookmaker", ""] + ENTETE
    for bk in BOOKMAKERS:
        B = [x for x in L if x["bookmaker"] == bk]
        for nom, f in FILTRES:
            G = [x for x in B if f(x)]
            if len(G) >= 5:
                out.append(ligne(f"{bk} · {nom}", G))
    return out


def segments(L: list[dict], bk: str, min_n: int) -> list[str]:
    B = [x for x in L if x["bookmaker"] == bk]
    if not B:
        return []
    out = [f"## {bk} : {len(B)} paris, du {min(x['t'] for x in B):%d/%m} au {max(x['t'] for x in B):%d/%m}", ""]
    for titre, k in DIMENSIONS:
        groupes = defaultdict(list)
        for x in B:
            groupes[k(x)].append(x)
        lignes = [ligne(str(g), v) for g, v in sorted(groupes.items(), key=lambda kv: -len(kv[1])) if len(v) >= min_n]
        if lignes:
            out += [f"### {titre}", ""] + ENTETE + lignes + [""]
    return out


def duree_de_vie(paris: list[dict], donnees: Path, depuis: str) -> list[str]:
    """Délai entre la détection et la première baisse (ou disparition) de la cote française, d'après cotes/."""
    premiers = simulation.premiers_par_selection(paris)
    fmt = lambda v: "" if v is None else (f"{v:g}" if isinstance(v, float) else str(v))  # noqa: E731
    voulus = defaultdict(list)
    for p in paris:
        if (id(p) in premiers and (p.get("detecte") or "") >= depuis and (p.get("cote") or 99) <= 5
                and (p.get("ecart") or 0) >= 0.04):
            k = "|".join(fmt(p.get(c)) for c in ("marche", "periode", "ligne", "issue"))
            voulus[(p["bookmaker"], p["match_id"], k)].append(p)
    series = defaultdict(list)
    for f in sorted((donnees / "cotes").glob("*.jsonl.gz")):
        if f.name[:10] < depuis[:10]:
            continue
        with gzip.open(f, "rt") as flux:
            for brut in flux:
                d = json.loads(brut)
                if "k" in d and (d["b"], d["m"], d["k"]) in voulus:
                    series[(d["b"], d["m"], d["k"])].append((d["t"], d["c"]))
    if not series:
        return []
    h = datetime.fromisoformat
    vies, par_tranche = defaultdict(list), defaultdict(list)
    for k, ps in voulus.items():
        serie = sorted(series.get(k, []))
        for p in ps:
            baisse = next((t for t, c in serie if t > p["detecte"] and (c is None or c < p["cote"] - 1e-9)), None)
            vie = (h(baisse) - h(p["detecte"])).total_seconds() / 60 if baisse else None
            vies[p["bookmaker"]].append(vie)
            if (p.get("gain") is not None and p.get("statut") in stockage.STATUTS_REGLES
                    and p["bookmaker"] not in ("Winamax", "OlyBet")):
                tr = ("a. baisse en 5 min" if vie is not None and vie <= 5 else
                      "b. 5 à 10 min" if vie is not None and vie <= 10 else
                      "c. 10 à 30 min" if vie is not None and vie <= 30 else "d. plus de 30 min ou jamais")
                par_tranche[tr].append(p)
    out = [f"## Durée de vie des values (écart ≥ 4 %, cote ≤ 5, repérées depuis le {depuis[8:10]}/{depuis[5:7]})", "",
           "| Bookmaker | Values | Baisse en 5 min | en 10 min | en 30 min | Délai médian quand elle baisse |",
           "|---|---|---|---|---|---|"]
    for bk, v in sorted(vies.items(), key=lambda kv: -len(kv[1])):
        if len(v) < 10:
            continue
        part = lambda m: sum(1 for x in v if x is not None and x <= m) / len(v)  # noqa: E731
        baisses = [x for x in v if x is not None]
        med = f"{statistics.median(baisses):.0f} min" if baisses else "–"
        out.append(f"| {bk} | {len(v)} | {part(5):.0%} | {part(10):.0%} | {part(30):.0%} | {med} |")
    out += ["", "Résultat selon la durée de vie (paris réglés, hors Winamax et OlyBet, mise fixe de 10 €) :", "",
            "| La cote a baissé | Paris | ROI | CLV |", "|---|---|---|---|"]
    for tr, v in sorted(par_tranche.items()):
        mise, gain = sum(p.get("mise") or 10 for p in v), sum(p["gain"] for p in v)
        c = [x for x in (af.clv_pinnacle(p) for p in v) if x is not None]
        out.append(f"| {tr[3:]} | {len(v)} | {pc(gain / mise)} | {pc(sum(c) / len(c) if c else None)} |")
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--donnees", type=Path, required=True)
    ap.add_argument("--sortie", type=Path)
    ap.add_argument("--min", type=int, default=15, help="paris minimum par ligne de segment")
    ap.add_argument("--vie-depuis", default="2026-11-01")
    args = ap.parse_args(argv)
    paris = af.lire_donnees(args.donnees)
    L = [x for x in af.lignes_toutes(paris) if x["socle"]]
    texte = filtres(L) + [""]
    for bk in ("Winamax", "Betclic"):
        texte += segments(L, bk, args.min)
    texte += duree_de_vie(paris, args.donnees, args.vie_depuis)
    sortie = "\n".join(texte) + "\n"
    if args.sortie:
        args.sortie.write_text(sortie, encoding="utf-8")
    else:
        print(sortie)


if __name__ == "__main__":
    main()
