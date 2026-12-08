"""Analyse complète du 08/12/2026 : seuils d'écart au pour cent, mises à l'euro, par sport, bookmaker et référence.

Usage : ``python etudes/analyse_complete.py [--cache DOSSIER] [--sortie rapport.md]``. Lit la branche
``origin/donnees`` (paris.json, archives/, cotes/). Univers : tous les paris réglés (une ligne par référence et cote
française), du 05/10/2026 au jour de la lecture. Une règle joue, pour chaque cote française, la **première**
détection qui la passe (comme « Base · paris uniques »).

Mesures : CLV contre la clôture Pinnacle (``simulation.clv_pinnacle``, clôtures figées retirées), ROI au prix
annoncé et au **prix jouable** (cote française relue 2 et 5 min après la décision dans ``cotes/`` : une cote
disparue ou baissée compte comme telle). Périodes : P1 05/10 – 19/11, P2 20 – 30/11, P3 depuis le 01/12.
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
import math
import pickle
import random
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "scripts"))

import analyse_filtres as af  # noqa: E402
from cotes import simulation, stockage  # noqa: E402

P2, P3 = datetime(2026, 11, 20, tzinfo=timezone.utc), datetime(2026, 12, 1, tzinfo=timezone.utc)
PAYE = {"gagne": None, "perdu": -1.0, "rembourse": 0.0, "demi_gagne": None, "demi_perdu": -0.5}


def heure(s):
    try:
        t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else None


def _fmt(v) -> str:
    return "" if v is None else (f"{v:g}" if isinstance(v, float) else str(v))


def cle_cotes(p: dict) -> str:
    k = "|".join(_fmt(p.get(c)) for c in ("marche", "periode", "ligne", "issue"))
    return k + (f"|{p['joueur']}" if p.get("joueur") else "")


def periode(t: datetime) -> str:
    return "P1" if t < P2 else "P2" if t < P3 else "P3"


def rendement(statut: str, cote: float) -> float | None:
    if statut == "gagne":
        return cote - 1
    if statut == "demi_gagne":
        return (cote - 1) / 2
    return PAYE.get(statut)


def lignes(paris: list[dict]) -> list[dict]:
    n_sources = simulation.compteur_sources(paris)
    out = []
    for p in paris:
        if p.get("statut") not in stockage.STATUTS_REGLES or p.get("gain") is None:
            continue
        t, debut, cote, ecart = simulation._decide_le(p), heure(p.get("debut")), p.get("cote"), p.get("ecart")
        if not t or not debut or not isinstance(cote, (int, float)) or not isinstance(ecart, (int, float)) or cote <= 1:
            continue
        r = rendement(p["statut"], cote)
        if r is None:
            continue
        out.append({
            "t": t, "per": periode(t), "jour": t.date(), "cote": cote, "ecart": ecart, "juste": p.get("cote_juste"),
            "delai": (debut - t).total_seconds() / 3600, "bookmaker": p.get("bookmaker"),
            "reference": p.get("reference"), "sport": p.get("sport"), "marche": p.get("marche"),
            "periode": p.get("periode"), "ligne": p.get("ligne"), "match": p.get("match_id"),
            "sel": (p.get("bookmaker"), p.get("match_id"), p.get("marche"), p.get("periode"), p.get("ligne"),
                    p.get("issue"), p.get("joueur")),
            "cle_cotes": (p.get("bookmaker"), p.get("match_id"), cle_cotes(p)),
            "sources": n_sources(p), "statut": p["statut"], "r": r, "clv": af.clv_pinnacle(p),
            "age_pin": p.get("age_prix_pinnacle_s"), "age_cote": p.get("age_cote_prise_s"),
            "limite": p.get("limite_pinnacle"), "mouvement": p.get("mouvement_pinnacle"),
            "kelly": simulation.mise_conseillee(p),
        })
    return out


def prix_jouables(L: list[dict], delais=(120, 300)) -> None:
    """Ajoute ``c120``, ``c300`` : cote française relue ``delai`` s après la décision (None : disparue ; absente :
    inconnue), d'après l'historique des changements ``cotes/AAAA-MM-JJ.jsonl.gz``."""
    voulus = defaultdict(list)
    for x in L:
        voulus[x["cle_cotes"]].append(x)
    ids = {str(k[1]) for k in voulus}
    noms = subprocess.run(["git", "-C", str(RACINE), "ls-tree", "--name-only", "origin/donnees", "cotes/"],
                          check=True, capture_output=True, text=True).stdout.split()
    series = defaultdict(list)
    for f in sorted(noms):
        brut = subprocess.run(["git", "-C", str(RACINE), "show", f"origin/donnees:{f}"], check=True,
                              capture_output=True).stdout
        with gzip.open(io.BytesIO(brut), "rt") as flux:
            for ligne in flux:
                i = ligne.find('"m":')
                if i < 0:
                    continue
                j = ligne.find(',"k"', i)
                m = ligne[i + 4:j].strip('"')
                if m not in ids:
                    continue
                d = json.loads(ligne)
                cle = (d["b"], d["m"], d.get("k"))
                if cle in voulus:
                    series[cle].append((d["t"], d.get("c")))
    for cle, xs in voulus.items():
        s = sorted(series.get(cle, []))
        for x in xs:
            for dl in delais:
                limite = (x["t"] + timedelta(seconds=dl)).isoformat()
                avant = [c for t, c in s if t <= limite]
                x[f"c{dl}"] = avant[-1] if avant else "?"
                x[f"vu{dl}"] = bool(avant)



# ---------------------------------------------------------------- mesures

def pc(v, d=1) -> str:
    return "–" if v is None else f"{100 * v:+.{d}f} %".replace(".", ",")


def eu(v) -> str:
    return "–" if v is None else f"{v:+.0f} €".replace("-", "−")


def choisir(L: list[dict], f) -> list[dict]:
    """Pour chaque cote française, la première détection qui passe ``f`` (L trié par heure de décision)."""
    vus, out = set(), []
    for x in L:
        if x["sel"] in vus or not f(x):
            continue
        vus.add(x["sel"])
        out.append(x)
    return out


def juste_de(x) -> float:
    return x["cote"] / (1 + x["ecart"])


def au_prix(x: dict, mode: str, seuil: float):
    """(rendement, clv, cote) au prix du mode ; None : pas joué (cote disparue ou sous le seuil) ; « ? » : inconnu."""
    if mode == "annonce":
        return x["r"], x["clv"], x["cote"]
    c = x["c300" if mode == "j5" else "c120"]
    if c == "?":
        return "?"
    if c is None or c / juste_de(x) - 1 < seuil - 1e-9:
        return None
    clv = None if x["clv"] is None else c / x["cote"] * (1 + x["clv"]) - 1
    return rendement(x["statut"], c), clv, c


def kelly(cote: float, ecart: float, sources: int) -> float:
    m = simulation.mise_conseillee({"cote": cote, "ecart": ecart})
    return m * simulation.facteur_sources(sources)


def mesurer(G: list[dict], mode: str = "annonce", seuil: float = 0.03, mise: str = "fixe") -> dict:
    """n, ROI, CLV (moyenne par match, ± 95 %), gain pour 10 € fixes ou en Kelly ⅛ × sources (1 000 €)."""
    n = inconnus = rates = 0
    somme_mise = gain = 0.0
    clv_match = defaultdict(list)
    for x in G:
        v = au_prix(x, mode, seuil)
        if v == "?":
            inconnus += 1
            continue
        if v is None:
            rates += 1
            continue
        r, clv, c = v
        m = 10.0 if mise == "fixe" else kelly(c, c / juste_de(x) - 1, x["sources"])
        if mise == "kelly" and m < simulation.MISE_MIN_JEU:
            continue
        n += 1
        somme_mise += m
        gain += m * r
        if clv is not None:
            clv_match[(x["bookmaker"], x["match"])].append(clv)
    vals = [v for vs in clv_match.values() for v in vs]
    clv = ci = None
    if len(vals) >= 2:
        clv = sum(vals) / len(vals)
        k = len(clv_match)
        if k >= 2:
            et = math.sqrt(sum((sum(vs) - clv * len(vs)) ** 2 for vs in clv_match.values()) * k / (k - 1)) / len(vals)
            ci = 1.96 * et
    return {"n": n, "mise": somme_mise, "gain": gain, "roi": gain / somme_mise if somme_mise else None,
            "clv": clv, "ci": ci, "n_clv": len(vals), "inconnus": inconnus, "rates": rates}


def clv_txt(m: dict) -> str:
    if m["clv"] is None:
        return "–"
    return pc(m["clv"]) + ("" if m["ci"] is None else f" ± {100 * m['ci']:.1f}".replace(".", ","))


def jours(G, per) -> float:
    ts = [x["t"] for x in G if x["per"] == per]
    if per == "P1":
        return 46
    if per == "P2":
        return 11
    return max(1.0, (max((x["t"] for x in G), default=P3) - P3).total_seconds() / 86400) if ts else 8


ENTETE = ("| {nom} | Paris | /jour (P3) | CLV P1 | CLV P2 | CLV P3 | CLV depuis 20/11 | ROI annoncé | "
          "ROI jouable +5 min | Gain 10 € fixes |")


def entete(nom: str) -> list[str]:
    return [ENTETE.format(nom=nom), "|" + "---|" * 10]


def ligne(nom: str, G: list[dict], seuil: float = 0.03, jours_p3: float = 8.0) -> str | None:
    if len(G) < 10:
        return None
    par = {p: mesurer([x for x in G if x["per"] == p]) for p in ("P1", "P2", "P3")}
    recent = mesurer([x for x in G if x["per"] != "P1"])
    tout, j5 = mesurer(G), mesurer(G, "j5", seuil)
    n3 = sum(1 for x in G if x["per"] == "P3")
    return (f"| {nom} | {len(G)} | {n3 / jours_p3:.1f}".replace(".", ",") + f" | {clv_txt(par['P1'])} | {clv_txt(par['P2'])} | "
            f"{clv_txt(par['P3'])} | {clv_txt(recent)} | {pc(tout['roi'])} | {pc(j5['roi'])} ({j5['n']}) | "
            f"{eu(tout['gain'])} |")


def table(titre: str, nom: str, groupes: list[tuple[str, list[dict], float]], jours_p3: float) -> list[str]:
    lignes_ = [l for l in (ligne(n, G, s, jours_p3) for n, G, s in groupes) if l]
    return [f"### {titre}", ""] + entete(nom) + lignes_ + [""] if lignes_ else []


# ---------------------------------------------------------------- simulation de mises

def replay(G: list[dict], mode: str, seuil: float, mise: str) -> dict:
    """Gains par jour (décision), mise moyenne, plus forte baisse du gain cumulé, pour 1 000 €."""
    par_jour, mises, cumul, haut, baisse = defaultdict(float), [], 0.0, 0.0, 0.0
    for x in sorted(G, key=lambda x: x["t"]):
        v = au_prix(x, mode, seuil)
        if v in ("?", None):
            continue
        r, _, c = v
        m = (10.0 if mise == "fixe" else 20.0 if mise == "fixe20" else
             kelly(c, c / juste_de(x) - 1, x["sources"]) * (2 if mise == "kelly4" else 1))
        if mise.startswith("kelly") and m < simulation.MISE_MIN_JEU:
            continue
        mises.append(m)
        par_jour[x["jour"]] += m * r
        cumul += m * r
        haut = max(haut, cumul)
        baisse = min(baisse, cumul - haut)
    return {"par_jour": par_jour, "n": len(mises), "mise_moy": sum(mises) / len(mises) if mises else 0,
            "mise_max": max(mises, default=0), "gain": sum(par_jour.values()), "baisse": baisse}


def bootstrap_mois(par_jour: dict, jours_: list, tirages: int = 4000, graine: int = 8) -> dict:
    """Gain sur 30 jours tirés au hasard (avec remise) parmi ``jours_`` (jours sans pari compris)."""
    rng = random.Random(graine)
    vals = [par_jour.get(j, 0.0) for j in jours_]
    if not vals:
        return {}
    sommes = sorted(sum(rng.choice(vals) for _ in range(30)) for _ in range(tirages))
    return {"moyen": sum(sommes) / tirages, "p_pos": sum(1 for s in sommes if s > 0) / tirages,
            "bas": sommes[int(0.05 * tirages)], "haut": sommes[int(0.95 * tirages)]}


JOUEES = ("Pinnacle", "Polymarket", "Matchbook")


def socle(x) -> bool:
    return x["cote"] <= 5 and 0 < x["delai"] <= 24 and x["ecart"] >= 0.03 - 1e-9


def regle(x, age_max=60, betclic=0.10, ecart=0.04, kelly_min=4.0, sports_exclus=()) -> bool:
    """Règle de jeu (approchée) : celle du site avec ``age_max`` = 120 ; la proposée avec 60."""
    if not (x["cote"] <= 5 and 0 < x["delai"] <= 24 and x["ecart"] >= ecart - 1e-9 and x["reference"] in JOUEES):
        return False
    if x["bookmaker"] in ("OlyBet", "Genybet") or x["sport"] in sports_exclus:
        return False
    if x["bookmaker"] == "Betclic" and x["ecart"] < betclic - 1e-9:
        return False
    if x["bookmaker"] == "Winamax" and x["sources"] < 2:
        return False
    if x["reference"] == "Polymarket" and x["sources"] < 2:
        return False
    if x["reference"] == "Pinnacle" and x["sources"] < 2 and x["age_pin"] is not None and x["age_pin"] > age_max:
        return False
    return kelly(x["cote"], x["ecart"], x["sources"]) >= kelly_min


def tranches(L, base, cle, bornes, fmt, j3):
    G = []
    for lo, hi in zip(bornes, bornes[1:]):
        G.append((fmt(lo, hi), choisir(L, lambda x, lo=lo, hi=hi: base(x) and cle(x) is not None
                                         and lo <= cle(x) < hi), 0.03))
    return G


def seuils(L, base, j3, de=3, a=12):
    return [(f"≥ {s} %", choisir(L, lambda x, s=s: base(x) and x["ecart"] >= s / 100 - 1e-9), s / 100)
            for s in range(de, a + 1)]


def simulations(L, regles: dict, fin) -> list[str]:
    from datetime import date
    out = ["## Simulations en euros (bankroll 1 000 €)", "",
           "« Réalisé » : gain des paris réglés, chance comprise. « Attendu » : mise × CLV (ce que la clôture Pinnacle "
           "dit du prix pris), la meilleure estimation de l'avenir. « Jouable » : au prix relu 5 min après la décision, "
           "pari abandonné si la cote a disparu ou n'a plus l'écart du seuil (seulement les paris dont le prix à +5 min "
           "est connu, depuis le 30/10). 30 jours tirés : 4 000 tirages de 30 jours parmi ceux de la période (jours sans "
           "pari compris), sur le réalisé.", "",
           "| Règle | Depuis | Mise | Prix | Paris (/jour) | Mise moyenne (max) | Réalisé /30 j | Attendu /30 j | "
           "Pire baisse | 30 j tirés : moyenne, P(> 0), 5 %–95 % |", "|" + "---|" * 10]
    for nom, f in regles.items():
        G = choisir(L, f)
        for d0 in (date(2026, 10, 5), date(2026, 11, 20), date(2026, 12, 1)):
            H = [x for x in G if x["jour"] >= d0]
            nj = (fin - d0).days + 1
            jrs = [d0 + timedelta(days=k) for k in range(nj)]
            for mode in ("annonce", "j5"):
                for mise, nom_mise in (("fixe", "10 € fixes"), ("kelly", "Kelly ⅛ × sources"), ("kelly4", "Kelly ¼ × sources")):
                    r = replay(H, mode, 0.04, mise)
                    if not r["n"]:
                        continue
                    b = bootstrap_mois(r["par_jour"], jrs)
                    att = attendu(H, mode, mise) * 30 / nj
                    out.append(f"| {nom} | {d0:%d/%m} | {nom_mise} | {'annoncé' if mode == 'annonce' else '+5 min'} | "
                               f"{r['n']} ({r['n'] / nj:.1f}) | {r['mise_moy']:.1f} € ({r['mise_max']:.0f} €) | ".replace(".", ",") +
                               f"{eu(30 * r['gain'] / nj)} | {eu(att)} | {eu(r['baisse'])} | "
                               f"{eu(b['moyen'])}, {b['p_pos']:.0%}, {eu(b['bas'])} à {eu(b['haut'])} |")
    return out + [""]


def attendu(H, mode, mise) -> float:
    tot = clv_pond = poids = 0.0
    for x in H:
        v = au_prix(x, mode, 0.04)
        if v in ("?", None):
            continue
        _, clv, c = v
        m = 10.0 if mise == "fixe" else kelly(c, c / juste_de(x) - 1, x["sources"]) * (2 if mise == "kelly4" else 1)
        if mise != "fixe" and m < simulation.MISE_MIN_JEU:
            continue
        tot += m
        if clv is not None:
            clv_pond += m * clv
            poids += m
    return tot * (clv_pond / poids) if poids else 0.0


def rapport(L: list[dict]) -> str:
    L = sorted(L, key=lambda x: x["t"])
    fin_t = max(x["t"] for x in L)
    j3 = max(1.0, (fin_t - P3).total_seconds() / 86400)
    pin = lambda x: socle(x) and x["reference"] == "Pinnacle"  # noqa: E731
    out = [f"# Analyse complète : tables (paris réglés du 05/10 au {fin_t:%d/%m/%Y})", "",
           "Généré par `python etudes/analyse_complete.py --cache DOSSIER --sortie FICHIER`. Lecture : "
           "[2026-12-08-analyse-complete.md](2026-12-08-analyse-complete.md). Colonnes : CLV contre la clôture "
           "Pinnacle, moyenne par match ± demi-intervalle à 95 % ; ROI pour une mise fixe ; « jouable +5 min » : ROI au "
           "prix relu 5 min après la décision (nombre de paris dont ce prix est connu) ; « /jour (P3) » : paris par jour "
           "depuis le 01/12. Périodes : P1 05/10 – 19/11, P2 20 – 30/11, P3 01/12 – fin. Socle : cote ≤ 5, écart ≥ 3 %, "
           "au plus 24 h avant le match ; une seule mise par cote française (la première détection retenue).", ""]
    out += ["## 1. Références", ""]
    out += table("Par référence (première détection de chacune)", "Référence",
                 [("Toutes", choisir(L, socle), 0.03)]
                 + [(r, choisir(L, lambda x, r=r: socle(x) and x["reference"] == r), 0.03)
                    for r in ("Pinnacle", "Polymarket", "Matchbook", "Consensus", "Betfair", "Smarkets", "Kalshi")], j3)
    out += table("Nombre de sources (Pinnacle, Polymarket, Matchbook d'accord)", "Sources",
                 [(f"{n} source{'s' if n > 1 else ''}", choisir(L, lambda x, n=n: socle(x) and x["reference"] in JOUEES
                                                                and min(x["sources"], 3) == n), 0.03) for n in (1, 2, 3)], j3)
    out += ["## 2. Seuil d'écart au pour cent (détections Pinnacle)", ""]
    out += table("Écart ≥ X", "Écart", seuils(L, pin, j3, 3, 15), j3)
    out += table("Écart par tranche de 1 %", "Écart",
                 tranches(L, pin, lambda x: x["ecart"] * 100, list(range(3, 16)) + [100],
                          lambda lo, hi: f"{lo}–{hi} %" if hi < 100 else f"≥ {lo} %", j3), j3)
    out += ["## 3. Âge du prix Pinnacle (depuis le 01/11, seule période où il est noté)", ""]
    out += table("Par tranche d'âge", "Âge",
                 tranches(L, pin, lambda x: x["age_pin"], [0, 30, 60, 90, 120, 180, 300, 600, 10 ** 6],
                          lambda lo, hi: f"{lo}–{hi} s" if hi < 10 ** 6 else f"> {lo} s", j3), j3)
    for nom, f in (("≤ 60 s", lambda x: x["age_pin"] is not None and x["age_pin"] <= 60),
                   ("60–120 s", lambda x: x["age_pin"] is not None and 60 < x["age_pin"] <= 120),
                   ("> 120 s", lambda x: x["age_pin"] is not None and x["age_pin"] > 120)):
        out += table(f"Prix Pinnacle {nom} : écart ≥ X", "Écart", seuils(L, lambda x, f=f: pin(x) and f(x), j3, 3, 10), j3)
    out += ["## 4. Par sport : seuil au pour cent (détections Pinnacle)", ""]
    for sp in ("football", "basket", "hockey", "tennis", "volley", "handball", "rugby", "football_americain", "baseball"):
        out += table(f"{sp}", "Écart", seuils(L, lambda x, sp=sp: pin(x) and x["sport"] == sp, j3, 3, 10), j3)
    out += ["## 5. Par bookmaker : seuil au pour cent (détections Pinnacle)", ""]
    for bk in ("PMU", "Betclic", "Unibet", "Winamax", "NetBet", "OlyBet"):
        out += table(bk, "Écart", seuils(L, lambda x, bk=bk: pin(x) and x["bookmaker"] == bk, j3, 3, 12), j3)
    out += table("Winamax selon les sources (toutes références jouées)", "Winamax",
                 [(f"{n} source{'s' if n > 1 else ''}", choisir(L, lambda x, n=n: socle(x) and x["bookmaker"] == "Winamax"
                                                                and x["reference"] in JOUEES
                                                                and min(x["sources"], 2) == n), 0.03) for n in (1, 2)], j3)
    out += ["## 6. Autres dimensions (détections Pinnacle)", ""]
    out += table("Cote", "Cote", tranches(L, pin, lambda x: x["cote"], [1, 1.5, 1.8, 2.2, 3, 4, 5.01],
                                          lambda lo, hi: f"{lo:g}–{min(hi, 5):g}", j3), j3)
    out += table("Délai avant le match", "Délai", tranches(L, pin, lambda x: x["delai"], [0, 1, 3, 6, 12, 24.01],
                                                          lambda lo, hi: f"{lo:g}–{min(hi, 24):g} h", j3), j3)
    for titre, cle in (("Marché", "marche"), ("Partie du match", "periode")):
        vals = sorted({x[cle] for x in L if pin(x)}, key=lambda v: -sum(1 for x in L if pin(x) and x[cle] == v))[:10]
        out += table(titre, titre, [(v, choisir(L, lambda x, v=v, cle=cle: pin(x) and x[cle] == v), 0.03) for v in vals], j3)
    out += table("Mouvement Pinnacle avant la détection", "Mouvement",
                 [(n, choisir(L, lambda x, g=g: pin(x) and x["mouvement"] is not None and g(x["mouvement"])), 0.03)
                  for n, g in (("baisse", lambda m: m < -0.005), ("stable", lambda m: -0.005 <= m <= 0.005),
                               ("hausse", lambda m: m > 0.005))], j3)
    out += table("Âge de la cote française", "Âge", tranches(L, pin, lambda x: x["age_cote"], [0, 60, 120, 300, 10 ** 6],
                                                           lambda lo, hi: f"{lo}–{hi} s" if hi < 10 ** 6 else f"> {lo} s", j3), j3)
    out += table("Limite Pinnacle (mise max)", "Limite", tranches(L, pin, lambda x: x["limite"], [0, 250, 1000, 3000, 10 ** 9],
                                                                lambda lo, hi: f"{lo}–{hi} €" if hi < 10 ** 9 else f"> {lo} €", j3), j3)
    out += ["## 7. Règles de jeu", ""]
    regles = {"Actuelle (prix ≤ 120 s)": lambda x: regle(x, age_max=120), "Proposée (prix ≤ 60 s)": regle,
              "Proposée sans mise minimale": lambda x: regle(x, kelly_min=0),
              "Proposée, écart ≥ 6 %": lambda x: regle(x, ecart=0.06),
              "Proposée sans basket": lambda x: regle(x, sports_exclus=("basket",))}
    out += table("Règles comparées", "Règle", [(n, choisir(L, f), 0.04) for n, f in regles.items()], j3)
    out += table("Âge maximal du prix Pinnacle (paris à une source)", "Âge",
                 [(f"≤ {a} s", choisir(L, lambda x, a=a: regle(x, age_max=a)), 0.04) for a in (30, 45, 60, 90, 120, 180, 300)], j3)
    out += table("Seuil général", "Écart", [(f"≥ {e} %", choisir(L, lambda x, e=e: regle(x, ecart=e / 100)), e / 100)
                                            for e in (3, 4, 5, 6, 7, 8, 10)], j3)
    out += table("Mise minimale (Kelly ⅛ × sources, 1 000 €)", "Mise minimale",
                 [(f"≥ {k} €", choisir(L, lambda x, k=k: regle(x, kelly_min=k)), 0.04) for k in (0, 2, 3, 4, 5, 6, 8)], j3)
    out += table("Seuil Betclic", "Betclic", [(f"≥ {b} %", [x for x in choisir(L, lambda x, b=b: regle(x, betclic=b / 100))
                                                             if x["bookmaker"] == "Betclic"], b / 100)
                                               for b in (4, 5, 6, 7, 8, 9, 10, 12)], j3)
    G = choisir(L, regle)
    for titre, cle, vals in (("Proposée, par sport", "sport", ("football", "basket", "hockey", "tennis", "volley", "rugby")),
                             ("Proposée, par bookmaker", "bookmaker", ("PMU", "Betclic", "Unibet", "Winamax", "NetBet")),
                             ("Proposée, par référence", "reference", JOUEES)):
        out += table(titre, titre.split(", par ")[1].capitalize(), [(v, [x for x in G if x[cle] == v], 0.04) for v in vals], j3)
    out += simulations(L, {"Actuelle (≤ 120 s)": regles["Actuelle (prix ≤ 120 s)"], "Proposée (≤ 60 s)": regle}, fin_t.date())
    out += ["## 8. Barème Kelly ⅛ (1 000 €, une source ; × 2 à deux sources, × 3 à trois)", "",
            "| Cote | " + " | ".join(f"{e} %" for e in (4, 5, 6, 7, 8, 10, 15)) + " |", "|---|" + "---|" * 7]
    for c in (1.5, 1.8, 2.0, 2.5, 3.0, 4.0, 5.0):
        out.append(f"| {c:g} | ".replace(".", ",") + " | ".join(f"{simulation.mise_conseillee({'cote': c, 'ecart': e / 100}):.1f} €".replace(".", ",")
                                              for e in (4, 5, 6, 7, 8, 10, 15)) + " |")
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--sortie", type=Path)
    args = ap.parse_args(argv)
    fichier = args.cache / "lignes.pkl"
    if not fichier.exists():
        paris = af.lire_donnees(None)
        L = lignes(paris)
        prix_jouables(L)
        fichier.write_bytes(pickle.dumps(L))
    L = pickle.loads(fichier.read_bytes())
    texte = rapport(L)
    if args.sortie:
        args.sortie.write_text(texte, encoding="utf-8")
    else:
        print(texte)


if __name__ == "__main__":
    main()
