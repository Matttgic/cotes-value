"""Alertes Chrome (déplacé de scripts/envoyer_notifications.py, E5.1) : lecture des paris et flux des alertes,
même sélection que le site. L'envoi au service (`transmettre`) reste dans le script."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path


def lire_paris(donnees: Path) -> list[dict]:
    """``paris.json`` tel qu'écrit par le cycle. Lu une seule fois par passage (8 Mo) : la sélection, Pushover et
    le webhook ne font que lire ces objets, aucun ne les modifie."""
    return json.loads((donnees / "paris.json").read_text())


def preparer(donnees: Path, maintenant: datetime | None = None, retenues: list | None = None,
             paris_bruts: list[dict] | None = None) -> dict:
    """Même sélection que le site, sans attendre sa génération ni les résultats."""
    from cotes import stockage
    from cotes.notifications import flux, selections_bases
    from cotes.simulation import compteur_sources, observe
    # Paris seulement observés (écart < 4 %, Betclic sous 10 %, Winamax d'une source, 24 à 36 h avant le match :
    # simulation.observe) : jamais alertés.
    tous = stockage.fusionner_paris(lire_paris(donnees) if paris_bruts is None else paris_bruts,
                                    stockage.lire_archives(donnees))
    n_sources = compteur_sources(tous)
    paris = [p for p in tous if not observe(p, n_sources(p))]
    actuelles = json.loads((donnees / "opportunites_actuelles.json").read_text())
    return flux(actuelles, paris, selections_bases(paris), maintenant, retenues=retenues, paris_sources=tous)
