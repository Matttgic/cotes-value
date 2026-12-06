"""Tests de l'optimisation de correspondance.associer et de l'allègement de prise.prendre en cycle rapide."""
from __future__ import annotations

from datetime import datetime, timezone

from cotes import correspondance as corr
from cotes.pipeline import prise
from cotes.pipeline.contexte import Contexte


def test_ressemblance_prep_identique_a_ressemblance():
    paires = [
        ("Paris Saint-Germain", "PSG"),
        ("Real Sociedad B", "Real Sociedad II"),
        ("Real Sociedad B", "Real Sociedad First Team"),
        ("D. Vekic", "Donna Vekic"),
        ("Stade Aurillacois", "Aurillac"),
        ("Nilufer Bld.", "Nilufer Belediyespor"),
        ("Arsenal", "Juventus"),
        ("Lyon (F)", "Lyon"),
        ("Italy U21", "Italie (21)"),
    ]
    for a, b in paires:
        pa, pb = corr._preparer_nom(a), corr._preparer_nom(b)
        exact = corr.ressemblance(a, b)
        assert corr._ressemblance_prep(pa, pb, 0.0) == exact
        for seuil in (0.3, 0.6):
            borne = corr._ressemblance_prep(pa, pb, seuil)
            if exact >= seuil:
                assert borne == exact
            else:
                assert borne < seuil


def test_prise_cycle_rapide_saute_winamax_suivi(monkeypatch, tmp_path):
    now = datetime(2026, 12, 4, 20, 0, tzinfo=timezone.utc)
    appels = []
    monkeypatch.setattr(prise, "charger_paris", lambda d, j: [])
    monkeypatch.setattr(prise.simulation, "placer", lambda o, p, exclus=None: [])
    monkeypatch.setattr(prise.simulation, "suivre_prix", lambda p, f: None)
    monkeypatch.setattr(prise.simulation, "suivre_cloture", lambda p, j, prudentes=None: None)
    monkeypatch.setattr(prise.comparaison, "cotes_justes_depuis", lambda *a, **k: {})
    monkeypatch.setattr(prise, "suivre_winamax", lambda *a, **k: appels.append("winamax"))
    monkeypatch.setattr("cotes.origine.annoter", lambda *a, **k: {})

    # Cycle rapide : pas de suivi de Winamax
    ctx_r = Contexte(maintenant=now, mode="complet", donnees=tmp_path,
                     journal={"debut": now.isoformat(), "etapes": {}, "cycle_rapide": True})
    ctx_r.opportunites, ctx_r.francais, ctx_r.index, ctx_r.hors_consensus = [], [], {}, set()
    prise.prendre(ctx_r)
    assert appels == []

    # Cycle complet : le suivi de Winamax tourne
    ctx_c = Contexte(maintenant=now, mode="complet", donnees=tmp_path,
                     journal={"debut": now.isoformat(), "etapes": {}, "cycle_rapide": False})
    ctx_c.opportunites, ctx_c.francais, ctx_c.index, ctx_c.hors_consensus = [], [], {}, set()
    prise.prendre(ctx_c)
    assert appels == ["winamax"]
