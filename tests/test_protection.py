"""Chaque bloc protégé isolé pendant la construction du site (cotes/protection.py)."""
import pytest

from cotes.protection import calculer, proteger_strategies
from tests.outils_site import donnees_site


def _boum(*_a, **_k):
    raise ZeroDivisionError("division par zéro")


def test_hors_site_l_erreur_remonte():
    # Le cycle ne doit jamais figer un faux refus : l'erreur arrête le cycle, comme avant.
    with pytest.raises(ZeroDivisionError):
        calculer("x", _boum)


def test_dans_le_site_l_erreur_est_notee_une_fois(capsys):
    with proteger_strategies() as echecs:
        assert calculer("grok_1", _boum) == set()
        assert calculer("grok_1", _boum) == set()
        assert calculer("liste", _boum, list) == []
        assert calculer("ok", lambda: {1}) == {1}
    assert set(echecs) == {"grok_1", "liste"}
    assert echecs["grok_1"]["etape"] == "stratégie grok_1"
    assert "ZeroDivisionError" in echecs["grok_1"]["message"]
    assert capsys.readouterr().out.count("::warning") == 2
    with pytest.raises(ZeroDivisionError):      # contexte refermé : comportement normal
        calculer("x", _boum)


def test_le_site_se_construit_malgre_un_bloc_en_erreur(tmp_path, monkeypatch):
    import json
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import site_web
    from cotes import decision
    monkeypatch.setattr(decision, "construire", _boum)
    paris = [{"id": f"p{i}", "simulation": "A", "reference": "Pinnacle", "match_id": f"m{i}", "marche": "TOTAL",
              "periode": "MATCH", "ligne": 2.5, "issue": "PLUS", "detecte": f"2026-10-01T10:{i:02d}",
              "statut": "en_cours", "cote": 2.0, "bookmaker": "Betclic", "sport": "football", "mise": 10,
              "gain": None, "clv": None} for i in range(3)]
    (tmp_path / "paris.json").write_text(json.dumps(paris), encoding="utf-8")
    html = site_web.construire(tmp_path, tmp_path / "site").read_text(encoding="utf-8")
    d = donnees_site(html)
    etapes = {e["etape"] for e in d["etat"]["echecs_recents"]["liste"]}
    assert "stratégie décision" in etapes and d["decision"] == {}
    assert d["bilan"]["A|Toutes"]["en_cours"] == 3
