"""Bilan de la stratégie jouée, semaine par semaine : paris, mises, gain, CLV et CLV jouable.

Usage : ``python scripts/bilan_joue.py [--donnees DOSSIER] [--bankroll 1000]``. Sans ``--donnees``, ``paris.json`` et
``archives/`` sont lus sur la branche ``origin/donnees`` (``git fetch origin donnees`` avant).

Paris joués comme le site (AGENTS.md, point 4) : ``motif_hors_jeu`` avec les sources connues à la décision, un pari par
cote française (``premiers_par_selection``), mise ``mises_jouees`` (Kelly ⅛ corrigé × sources, plafonds par ticket et
par match). CLV : contre la clôture Pinnacle (``simulation.clv_pinnacle``). CLV jouable : au prix relu 3 min après la
décision (``simulation.clv_jouable``, paris pris depuis le 06/12/2026) ; « hors seuil » : cote jouable passée sous la
cote minimale de jeu (pari qu'on n'aurait pas joué). « ± » : demi-largeur de l'intervalle à 95 %.
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "scripts"))

from cotes import simulation as S  # noqa: E402

REGLES = ("gagne", "perdu", "demi_gagne", "demi_perdu", "rembourse")


def moyenne(xs: list[float]) -> str:
    """« +1,2 % ± 3,4 (n) », ou « — »."""
    n = len(xs)
    if not n:
        return "—"
    m = sum(xs) / n
    if n < 2:
        return f"{100 * m:+.1f} % ({n})".replace(".", ",")
    sd = (sum((x - m) ** 2 for x in xs) / (n - 1)) ** 0.5
    return f"{100 * m:+.1f} % ± {196 * sd / n ** 0.5:.1f} ({n})".replace(".", ",")


def paris_joues(tous: list[dict]) -> tuple[list[dict], dict[int, float]]:
    """Paris joués (un par cote française) et leur mise pour 1 000 € (``mises_jouees``)."""
    sources = S.compteur_sources(tous)
    candidats = [p for p in tous if S.motif_hors_jeu(p, sources(p)) is None]
    uniques = S.premiers_par_selection(candidats)
    joues = [p for p in candidats if id(p) in uniques]
    return joues, S.mises_jouees(joues, sources)


def semaines(joues: list[dict], mises: dict[int, float], bankroll: float) -> list[dict]:
    """Une ligne par semaine (lundi), paris réglés et joués (mise > 0)."""
    par = defaultdict(lambda: {"paris": 0, "mises": 0.0, "gain": 0.0, "clv": [], "jouable": [], "hors_seuil": 0})
    for p in joues:
        m = mises[id(p)] * bankroll / S.KELLY_BANKROLL_CONSEIL
        if p.get("statut") not in REGLES or m <= 0 or not p.get("mise"):
            continue
        t = S._heure(p.get("detecte"))
        s = par[(t - timedelta(days=t.weekday())).date().isoformat()]
        s["paris"] += 1
        s["mises"] += m
        s["gain"] += (p.get("gain") or 0) / p["mise"] * m
        c = S.clv_pinnacle(p)
        if c is not None:
            s["clv"].append(c)
        j = S.clv_jouable(p)
        if j is not None:
            if S.jouable_au_prix(p) is False:
                s["hors_seuil"] += 1
            else:
                s["jouable"].append(j)
    return [{"semaine": k, **v} for k, v in sorted(par.items())]


def main(argv: list[str] | None = None) -> int:
    from analyse_filtres import lire_donnees
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--donnees", type=Path)
    a.add_argument("--bankroll", type=float, default=1000.0)
    args = a.parse_args(argv)
    joues, mises = paris_joues(lire_donnees(args.donnees))
    lignes = semaines(joues, mises, args.bankroll)
    print("| Semaine du | Paris | Mises | Gain | CLV | CLV jouable | Hors seuil |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    total = {"paris": 0, "mises": 0.0, "gain": 0.0, "clv": [], "jouable": [], "hors_seuil": 0}
    for s in lignes:
        print(f"| {s['semaine']} | {s['paris']} | {s['mises']:.0f} € | {s['gain']:+.0f} € | {moyenne(s['clv'])} | "
              f"{moyenne(s['jouable'])} | {s['hors_seuil']} |")
        for k in ("paris", "mises", "gain", "hors_seuil"):
            total[k] += s[k]
        total["clv"] += s["clv"]
        total["jouable"] += s["jouable"]
    roi = total["gain"] / total["mises"] if total["mises"] else 0
    print(f"| **Total** | {total['paris']} | {total['mises']:.0f} € | {total['gain']:+.0f} € (ROI {f'{100 * roi:+.1f}'.replace('.', ',')} %) | "
          f"{moyenne(total['clv'])} | {moyenne(total['jouable'])} | {total['hors_seuil']} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
