"""Chronométrage des phases du cycle (04/12/2026) : où passent les ~3 min d'un cycle du serveur en direct."""
import time

from cotes.pipeline import cycle


def test_phases_du_serveur_et_chrono(monkeypatch):
    monkeypatch.setenv("CYCLE_LANCE_A", f"{time.time() - 4:.3f}")
    monkeypatch.setenv("HORS_CYCLE_PRECEDENT_S", "37.24")
    phases = cycle._phases_serveur()
    assert 3.9 <= phases["demarrage"] <= 6 and phases["hors_cycle_precedent"] == 37.2
    monkeypatch.delenv("CYCLE_LANCE_A")
    monkeypatch.setenv("HORS_CYCLE_PRECEDENT_S", "?")
    assert cycle._phases_serveur() == {}                       # GitHub Actions : rien
    try:
        with cycle._chrono(phases, "collecte"):
            raise RuntimeError
    except RuntimeError:
        pass
    assert phases["collecte"] >= 0                               # notée même en cas d'échec
