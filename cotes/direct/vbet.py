"""Cotes Vbet.fr (agréé ANJ) lues sur le WebSocket BetConstruct, au format PulseScore.

Vbet tourne sur la même plateforme « swarm » qu'OlyBet : protocole (``request_session`` puis ``get``), types de
marchés demandés, traduction et contrôle d'écarts sont ceux de cotes/direct/olybet.py. Seuls l'adresse, l'origine,
le site_id et le nom du bookmaker changent (``SITE``).

Paramètres mesurés le 30/11/2026 depuis GitHub Actions (là où tourne la collecte) :

- WebSocket ``wss://swarm-2.vbet.fr`` (répond aussi sur ``wss://eu-swarm-springre.betconstruct.com/`` et
  ``wss://eu-swarm-reverse.betconstruct.com/``), en-tête Origin ``https://www.vbet.fr`` ;
- site_id 277 : ``request_session`` avec ``{"site_id": 277, "language": "fra", "source": 42}`` répond code 0 ;
- ``get`` sur Basketball, types MatchHandicap et MatchTotal : 18 matchs, 289 marchés (plusieurs lignes par match),
  mêmes champs qu'OlyBet (``team1_name``, ``team2_name``, ``market{type, base}``).

Pas de chemin de page de match : le format des pages de vbet.fr n'est pas relevé, le lien ouvre la page d'accueil
(cotes/liens.py). ``SOURCE_VBET`` vaut ``direct`` (défaut) ou ``off``. Comme chez OlyBet, hockey et basket « match
entier » sans mention de prolongation restent en période ``MATCH?`` tant que le règlement n'est pas vérifié
(cotes/pulsescore.py) : la comparaison les ignore.
"""
from __future__ import annotations

import os
from datetime import datetime

from cotes.direct import olybet

SWARM = "wss://swarm-2.vbet.fr"
ORIGINE = "https://www.vbet.fr"
SITE_ID = 277
SITE = olybet.Site("vbet", SWARM, ORIGINE, SITE_ID, chemins=False)
MODES = olybet.MODES
SPORTS = olybet.SPORTS
_echeance = None            # posée par le cycle (cotes/pipeline/collecte.py › source_bornee)


def mode_source() -> str:
    """``direct`` si la variable est absente ou inconnue."""
    valeur = os.environ.get("SOURCE_VBET", "direct").strip().lower()
    return valeur if valeur in MODES else "direct"


def mode() -> str:
    """Même nom que les autres lecteurs (cotes/sources/registre.py) ; `mode_source` reste."""
    return mode_source()


def collecter(sports: set[str] | None = None, heures: float = 36, client=None,
              maintenant: datetime | None = None, echeance=None) -> tuple[list[dict], dict]:
    """Lignes déjà passées par ``pulsescore.traduire`` (bookmaker ``vbet``, source « Vbet »)."""
    return olybet.collecter_site(SITE, sports, heures, client=client, maintenant=maintenant,
                                 echeance=_echeance if echeance is None else echeance)


def controle_prix(lignes: list[dict], references: list[dict], plafond: int = olybet.ECHANTILLON) -> dict:
    """Quelques 1N2 football comparés à PMU et Pinnacle, comme pour OlyBet (cote du bookmaker : ``cote_vbet``)."""
    return olybet.controle_prix(lignes, references, plafond, champ="cote_vbet")
