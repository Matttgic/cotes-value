"""Alertes à jouer en premier (audit du 30/11) : écart ≥ 10 % ou 2 sources et plus ; ordre et texte seulement."""
from cotes.alertes.pushover import alertes_pushover
from cotes.alertes.webhook import message_ntfy
from cotes.simulation import raison_priorite

A = {"id": "a", "strategies": ["base_uniques"], "labels": ["Base"], "bookmaker": "PMU", "sport": "football",
     "domicile": "A", "exterieur": "B", "debut": "2026-12-01T19:00:00+00:00", "pari": "A", "cote": 2.1,
     "ecart": 0.05, "sources": ["Pinnacle"]}


def test_raison_priorite():
    assert raison_priorite(0.10, 1) == "écart de 10 %" and raison_priorite(0.123, 1) == "écart de 12 %"
    assert raison_priorite(0.0999, 1) is None and raison_priorite(None, 0) is None
    assert raison_priorite(0.05, 2) == "repéré par 2 sources"


def test_titre_et_ligne_seulement_pour_les_prioritaires():
    titre, corps = message_ntfy(A)
    assert titre == "PMU – Football" and "⭐" not in corps
    titre, corps = message_ntfy({**A, "ecart": 0.11})
    assert titre == "⭐ PMU – Football" and corps.startswith("⭐ À jouer en premier : écart de 11 %")
    titre, corps = message_ntfy({**A, "sources": ["Pinnacle", "Polymarket"]})
    assert titre.startswith("⭐") and "repéré par 2 sources" in corps


def test_prioritaires_envoyees_d_abord_ordre_garde_sinon():
    flux = {"alertes": [{**A, "id": "n1"}, {**A, "id": "p1", "ecart": 0.12}, {**A, "id": "n2"},
                        {**A, "id": "p2", "sources": ["Pinnacle", "Betfair"]}]}
    out = alertes_pushover(flux, [], {}, {"base_uniques"})
    assert [a["id"] for a in out] == ["p1", "p2", "n1", "n2"]
