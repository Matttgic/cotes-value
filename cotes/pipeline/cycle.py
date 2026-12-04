"""Cycle complet (déplacé de scripts/cycle.py, E6.1) : arguments et enchaînement des étapes sur un même Contexte,
collecte → analyse → prise → règlement → sauvegarde, puis le site. `python -m cotes cycle` et `scripts/cycle.py`
l'appellent."""
from __future__ import annotations

import argparse
import json
import os
import time
from contextlib import contextmanager
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from cotes.pipeline import reglement
from cotes.pipeline.analyse import analyser, annexes
from cotes.pipeline.collecte import collecter
from cotes.pipeline.contexte import Contexte
from cotes.pipeline.prise import prendre
from cotes.pipeline.sauvegarde import reecrire_journal, sauvegarder


def arguments(argv: list[str] | None = None) -> argparse.Namespace:
    a = argparse.ArgumentParser(prog="cycle")
    a.add_argument("--mode", choices=["complet", "test"], default=os.environ.get("MODE_COLLECTE", "complet"))
    a.add_argument("--donnees", default="donnees")
    a.add_argument("--site", default="site")
    a.add_argument("--sans-site", action="store_true",
                   help="Sauvegarder la collecte avant le chemin rapide d'alertes ; site construit ensuite")
    a.add_argument("--reglement", choices=["auto", "oui", "non"], default=os.environ.get("REGLEMENT", "auto"),
                   help="auto = si le dernier règlement date d'au moins REGLEMENT_MINUTES")
    a.add_argument("--reprise", default=os.environ.get("REPRISE_CHEMIN", ""),
                   help="Dernier bon état des références (gzip, hors branche « donnees ») ; vide = aucune reprise")
    a.add_argument("--seulement-reglement", action="store_true",
                   help="Régler les paris sans interroger les cotes ni créer de nouveaux paris")
    a.add_argument("--alertes", default="",
                   help="Serveur : envoyer les alertes dans ce processus juste après la sauvegarde (flux écrit dans ce "
                        "fichier), puis les étapes annexes ; vide = comme avant (alertes lancées à part)")
    return a.parse_args(argv)


def executer(args: argparse.Namespace, construire_site: Callable | None = None) -> int:
    """Enchaîne les étapes ; ``construire_site(donnees, sortie)`` construit le site (cotes/site par défaut)."""
    if construire_site is None:
        from cotes.site.construction import construire as construire_site
    donnees = Path(args.donnees)
    maintenant = datetime.now(timezone.utc)
    journal = {"debut": maintenant.isoformat(timespec="seconds"), "mode": args.mode, "etapes": {}}
    phases = journal["phases"] = _phases_serveur()

    ctx = Contexte(maintenant=maintenant, mode=args.mode, donnees=donnees,
                   reprise=Path(args.reprise) if args.reprise else None, journal=journal)
    if args.seulement_reglement:
        # Cycle indépendant : aucune collecte ni placement de paris (cotes/pipeline/reglement.py).
        reglement.regler_seul(ctx, args.reglement)
        if not args.sans_site:          # serveur en direct : le site est construit par site.yml
            construire_site(donnees, Path(args.site))
        print(json.dumps({"mode": "reglement", "resultats": journal.get("resultats"), "theodds": journal.get("theodds"),
                          "etapes": journal.get("etapes", {})}, ensure_ascii=False))
        return 0

    # 1-2. collecte : références, bookmakers français, bourses, dérive (cotes/pipeline/collecte.py)
    with _chrono(phases, "collecte"):
        collecter(ctx)
    # 3. analyse : association, contrôle des intitulés, comparaison, props, mouvement (cotes/pipeline/analyse.py)
    with _chrono(phases, "analyse"):
        analyser(ctx, annexes_apres=bool(args.alertes) or bool(journal.get("cycle_rapide")))
    # 4. prise : placement, décisions figées, Qwen, suivi des prix et de la clôture (cotes/pipeline/prise.py)
    with _chrono(phases, "prise"):
        prendre(ctx)
    # La collecte reprend le règlement si le workflow horaire a été retardé.
    with _chrono(phases, "reglement"):
        reglement.regler(ctx, args.reglement)
    # 5. sauvegarde (cotes/pipeline/sauvegarde.py)
    with _chrono(phases, "sauvegarde"):
        sauvegarder(ctx)
    if args.alertes:
        # Serveur (02/12/2026) : l'alerte part ici, sans attendre les étapes annexes (historique des références,
        # props, Euria, défis : ~6 s) ni un second processus (~2 s de démarrage et de relecture).
        with _chrono(phases, "alertes"):
            alertes_du_cycle(donnees, Path(args.alertes), journal)
        echecs_avant = len(journal.get("echecs", []))
        if not journal.get("cycle_rapide"):
            with _chrono(phases, "annexes"):
                annexes(ctx)
        reecrire_journal(ctx, echecs_avant)

    # 6. site
    if not args.sans_site:
        construire_site(donnees, Path(args.site))
    print(json.dumps({k: journal[k] for k in ("mode", "cotes", "matchs_francais", "opportunites", "nouveaux_paris",
                                               "controle", "etapes")}, ensure_ascii=False, indent=1))
    return 0


@contextmanager
def _chrono(phases: dict, nom: str):
    """Durée d'une phase du cycle, en secondes, dans ``journal["phases"]`` (etat.json), même si elle échoue."""
    t = time.monotonic()
    try:
        yield
    finally:
        phases[nom] = round(time.monotonic() - t, 1)


def _phases_serveur() -> dict:
    """Serveur en direct (scripts/serveur_direct.py) : du lancement du processus au début du cycle (Python et
    imports), et durée hors cycle du tour précédent (enregistrement, attente…). Mesures du 04/12/2026 : un cycle
    toutes les 179 s en médiane, dont environ 40 s hors de « debut » → « fin »."""
    out = {}
    try:
        out["demarrage"] = round(time.time() - float(os.environ["CYCLE_LANCE_A"]), 1)
    except (KeyError, ValueError):
        pass
    try:
        out["hors_cycle_precedent"] = round(float(os.environ["HORS_CYCLE_PRECEDENT_S"]), 1)
    except (KeyError, ValueError):
        pass
    return out


def alertes_du_cycle(donnees: Path, flux: Path, journal: dict) -> None:
    """Comme ``python -m cotes alertes --donnees … --flux …`` ; jamais de levée (l'échec est noté pour la page Santé)."""
    from cotes.alertes import envoi
    try:
        bilan = envoi.envoyer_et_journaliser(donnees, flux)
        if not bilan.get("ok"):
            envoi.signaler_echec(donnees, bilan.get("erreur") or "Envoi des alertes Chrome en échec")
        journal["alertes_du_cycle"] = {"ok": bool(bilan.get("ok"))}
    except Exception as e:  # noqa: BLE001 - une alerte ratée ne fait pas tomber le cycle
        envoi.signaler_echec(donnees, e)
        journal["alertes_du_cycle"] = {"ok": False, "erreur": type(e).__name__}


def main(argv: list[str] | None = None, construire_site: Callable | None = None) -> int:
    return executer(arguments(argv), construire_site)
