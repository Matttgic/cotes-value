"""Contexte d'un cycle (docs/architecture-cible.md, E3.1) : ce que les étapes se passent, sans variable globale."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass
class Contexte:
    maintenant: datetime
    mode: str                                  # "complet", "test" (ou "reglement" écrit dans le journal)
    donnees: Path
    reprise: Path | None = None                # dernier bon état des références (cache Actions)
    journal: dict = field(default_factory=dict)  # sortie du cycle : etat.json › dernier_cycle
    # collecte
    pinnacle: list = field(default_factory=list)
    polymarket: list = field(default_factory=list)
    francais: list = field(default_factory=list)
    smarkets: list = field(default_factory=list)
    matchbook: list = field(default_factory=list)
    betfair: list = field(default_factory=list)
    references: dict = field(default_factory=dict)       # nom de la référence -> ses lignes (mêmes objets)
    hors_consensus: frozenset = frozenset()
    boosts_lus: object = None                  # lecture des boosts lancée pendant la collecte (Future), ou None
    defis_lus: object = None                   # relecture des défis lancée pendant la collecte (Future), ou None
    # analyse
    index: dict = field(default_factory=dict)             # association : référence -> match français -> lignes
    index_modele: dict = field(default_factory=dict)      # lignes estimées par modèle (cotes/modele_lignes.py)
    etat_controle: dict = field(default_factory=dict)
    suspects: dict = field(default_factory=dict)          # matchs suspects du contrôle des intitulés
    opportunites: list = field(default_factory=list)
    # prise et règlement
    paris: list = field(default_factory=list)
    nouveaux: list = field(default_factory=list)
    regle: bool = False                        # le règlement a eu lieu à ce cycle
