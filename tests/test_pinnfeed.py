"""PinnFeed (07/12/2026) : prix Pinnacle plus frais que la copie en cache, gardé marché par marché s'il est plus récent."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from cotes import pinnacle, pinnfeed

MAINTENANT = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)


def evenement(eid=1640275337, sport=29, debut="2026-12-07T20:00:00Z", **marches_en_plus):
    marches = [
        {"id": "m1", "eventId": eid, "key": "s;0;m", "type": "moneyline", "period": 0, "main": True,
         "maxStake": 1500, "outcomes": [{"name": "home", "american": 105, "decimal": 2.05},
                                        {"name": "draw", "american": 240, "decimal": 3.4},
                                        {"name": "away", "american": 270, "decimal": 3.7}]},
        {"id": "m2", "eventId": eid, "key": "s;0;ou;2.5", "type": "total", "period": 0, "line": 2.5, "main": True,
         "outcomes": [{"name": "over", "decimal": 1.95, "points": 2.5}, {"name": "under", "decimal": 1.95, "points": 2.5}]},
        {"id": "m3", "eventId": eid, "key": "s;0;s;-0.5", "type": "spread", "period": 0, "line": -0.5, "main": True,
         "outcomes": [{"name": "home", "american": 105, "points": -0.5}, {"name": "away", "american": -115, "points": 0.5}]},
    ]
    return {"id": eid, "sportId": sport, "sport": "soccer", "league": {"id": 1, "name": "France - Ligue 1"},
            "home": "Lens", "away": "Lille", "startTime": debut, "live": False, "parentId": None, "units": "Regular",
            "markets": marches}


def test_conversion_au_format_pinnacle():
    lignes = pinnfeed.lignes_evenements([evenement()], "2026-12-07T14:59:30Z", "2026-12-07T15:00:00+00:00")
    par = {(l["marche"], l["issue"]): l for l in lignes}
    assert set(par) == {("RESULTAT_1N2", "DOM"), ("RESULTAT_1N2", "NUL"), ("RESULTAT_1N2", "EXT"),
                        ("TOTAL", "PLUS"), ("TOTAL", "MOINS"), ("HANDICAP", "DOM"), ("HANDICAP", "EXT")}
    dom = par[("RESULTAT_1N2", "DOM")]
    assert dom["match_id"] == 1640275337 and dom["sport"] == "football" and dom["periode"] == "MATCH"
    assert dom["domicile"] == "Lens" and dom["ligue"] == "France - Ligue 1" and dom["debut"].startswith("2026-12-07T20:00")
    assert dom["cote"] == 2.05 and dom["flux"] == "pinnfeed" and dom["source"] == "pinnacle" and dom["mise_max"] == 1500
    assert 0 < dom["proba_juste"] < 1 / 2.05 + 0.05
    assert par[("TOTAL", "PLUS")]["ligne"] == 2.5 and par[("TOTAL", "PLUS")]["cote"] == 1.95
    assert par[("HANDICAP", "EXT")]["ligne"] == -0.5                       # ligne = handicap du domicile


def test_en_direct_special_et_prix_manquant_ignores():
    ev = evenement()
    ev["markets"][1]["outcomes"][1]["decimal"] = None
    assert {l["marche"] for l in pinnfeed.lignes_evenements([ev], "2026-12-07T14:59:30Z", "x")} == {"RESULTAT_1N2", "HANDICAP"}
    assert pinnfeed.lignes_evenements([{**evenement(), "live": True}], "2026-12-07T14:59:30Z", "x") == []
    assert pinnfeed.lignes_evenements([{**evenement(), "special": {"a": 1}}], "2026-12-07T14:59:30Z", "x") == []
    erreurs = list(pinnacle.ERREURS)
    pinnfeed.lignes_evenements([{**evenement(), "sportId": 999}], "2026-12-07T14:59:30Z", "x")
    assert pinnacle.ERREURS == erreurs


def ligne_directe(marche, issue, cote, age, ligne=None, recue="2026-12-07T15:00:00+00:00"):
    return {"source": "pinnacle", "match_id": 1640275337, "marche": marche, "periode": "MATCH", "ligne": ligne,
            "issue": issue, "cote": cote, "age_cache_s": age, "collecte_recue": recue, "debut": "2026-12-07T20:00:00Z"}


def test_fusion_garde_le_prix_le_plus_frais_par_marche():
    pf = pinnfeed.lignes_evenements([evenement()], "2026-12-07T14:59:30Z", "2026-12-07T15:00:00+00:00")
    direct = ([ligne_directe("RESULTAT_1N2", i, c, 600) for i, c in (("DOM", 2.2), ("NUL", 3.3), ("EXT", 3.5))]
              + [ligne_directe("TOTAL", i, 1.9, 10, 2.5) for i in ("PLUS", "MOINS")]
              + [ligne_directe("TOTAL", i, 1.9, 600, 3.5) for i in ("PLUS", "MOINS")])
    out, resume = pinnfeed.fusionner(direct, pf, MAINTENANT)
    par = {(l["marche"], l.get("ligne"), l["issue"]): l for l in out}
    assert par[("RESULTAT_1N2", None, "DOM")]["flux"] == "pinnfeed"           # 30 s contre 10 min
    assert par[("RESULTAT_1N2", None, "DOM")]["age_cache_s"] == 30
    assert "flux" not in par[("TOTAL", 2.5, "PLUS")]                          # le direct (10 s) est plus frais
    assert "flux" not in par[("TOTAL", 3.5, "PLUS")]                          # absent de PinnFeed : direct gardé
    assert par[("HANDICAP", -0.5, "DOM")]["flux"] == "pinnfeed"               # absent du direct : PinnFeed
    assert len(out) == 3 + 2 + 2 + 2
    assert resume["marches_pinnfeed"] == 2 and resume["marches_lus"] == 3


def test_fusion_garde_competition_et_equipes_du_direct():
    """Le 1N2 repris de PinnFeed reste dans la compétition de la lecture directe (fausse dérive du 08/12/2026)."""
    ev = {**evenement(), "league": {"id": 1, "name": "Ligue 1 France"}, "home": "RC Lens"}
    pf = pinnfeed.lignes_evenements([ev], "2026-12-07T14:59:30Z", "2026-12-07T15:00:00+00:00")
    direct = [{**ligne_directe("TOTAL", i, 1.9, 600, 3.5), "ligue": "France - Ligue 1", "domicile": "Lens",
               "exterieur": "Lille"} for i in ("PLUS", "MOINS")]
    out, _ = pinnfeed.fusionner(direct, pf, MAINTENANT)
    un_n_deux = [l for l in out if l["marche"] == "RESULTAT_1N2"]
    assert len(un_n_deux) == 3 and {l["flux"] for l in un_n_deux} == {"pinnfeed"}
    assert {(l["ligue"], l["domicile"], l["exterieur"]) for l in out} == {("France - Ligue 1", "Lens", "Lille")}
    seul, _ = pinnfeed.fusionner([], pinnfeed.lignes_evenements([ev], "2026-12-07T14:59:30Z", "x"), MAINTENANT)
    assert {l["ligue"] for l in seul} == {"Ligue 1 France"}          # sans lecture directe : celle de PinnFeed


def test_age_direct_compte_le_temps_ecoule_depuis_la_lecture():
    pf = pinnfeed.lignes_evenements([evenement()], "2026-12-07T14:58:00Z", "x")            # 120 s
    direct = [ligne_directe("RESULTAT_1N2", i, 2.2, 30, recue="2026-12-07T14:57:00+00:00")  # 30 + 180 s
              for i in ("DOM", "NUL", "EXT")]
    out, _ = pinnfeed.fusionner(direct, pf, MAINTENANT)
    assert {l.get("flux") for l in out if l["marche"] == "RESULTAT_1N2"} == {"pinnfeed"}


class Reponse:
    def __init__(self, doc, status=200, headers=None):
        self.doc, self.status_code, self.headers = doc, status, headers or {}

    def json(self):
        return self.doc


class Session:
    def __init__(self, reponses):
        self.reponses, self.appels = list(reponses), []

    def get(self, url, headers=None, params=None, timeout=None):
        self.appels.append((url, dict(params or {}), dict(headers or {})))
        return self.reponses.pop(0)


@pytest.fixture
def cle(monkeypatch):
    monkeypatch.setenv("PINNFEED_KEY", "ps_live_test")
    monkeypatch.setenv("PINNFEED_SPORTS", "football")
    monkeypatch.setenv("PINNFEED_ESPACEMENT_S", "0")
    monkeypatch.delenv("PINNFEED_PAUSE_S", raising=False)
    monkeypatch.delenv("PINNFEED_LIMITE_JOUR", raising=False)


def test_sans_cle_rien_n_est_lu(monkeypatch, tmp_path):
    monkeypatch.delenv("PINNFEED_KEY", raising=False)
    monkeypatch.delenv("PINNFEED_API_KEY", raising=False)
    assert not pinnfeed.disponible() and pinnfeed.collecter(MAINTENANT, tmp_path, Session([])) == []


def test_lecture_pause_puis_rejeu(cle, tmp_path):
    doc = {"asOf": "2026-12-07T14:59:30Z", "count": 1, "offset": 0, "limit": 1000, "events": [evenement()]}
    s = Session([Reponse(doc, headers={"X-RateLimit-Remaining": "999"})])
    lignes = pinnfeed.collecter(MAINTENANT, tmp_path, s)
    url, params, headers = s.appels[0]
    assert url == "https://pinnfeed.io/v1/odds" and headers["x-api-key"] == "ps_live_test"
    assert params["sport"] == "soccer" and params["main"] == "true" and params["live"] == "prematch"
    assert len(lignes) == 7 and pinnfeed.RESUME["lus"] == ["soccer"] and pinnfeed.RESUME["quota_restant"] == "999"
    etat = json.loads((tmp_path / "pinnfeed.json").read_text())
    assert etat["requetes"] == 1 and etat["lus"]["soccer"].startswith("2026-12-07T15:00")
    # 60 s plus tard (pause de 180 s) : aucune requête, le dernier passage est rejoué
    s2 = Session([])
    lignes2 = pinnfeed.collecter(MAINTENANT + timedelta(seconds=60), tmp_path, s2)
    assert s2.appels == [] and len(lignes2) == 7 and pinnfeed.RESUME["rejoues"] == ["soccer"]
    # plus d'une heure après asOf : le dernier passage n'est plus rejoué
    assert pinnfeed.collecter(MAINTENANT + timedelta(hours=2), tmp_path, Session([Reponse({}, 500)])) == []


def test_quota_du_jour_et_erreur_http(cle, tmp_path, monkeypatch):
    monkeypatch.setenv("PINNFEED_LIMITE_JOUR", "1")
    (tmp_path / "pinnfeed.json").write_text(json.dumps({"jour": "2026-12-07", "requetes": 1, "lus": {}}))
    s = Session([])
    assert pinnfeed.collecter(MAINTENANT, tmp_path, s) == [] and s.appels == []
    assert "quota du jour atteint" in pinnfeed.ERREURS
    monkeypatch.setenv("PINNFEED_LIMITE_JOUR", "0")
    s = Session([Reponse({"error": "rate_limited"}, 429)])
    assert pinnfeed.collecter(MAINTENANT, tmp_path, s) == [] and pinnfeed.ERREURS == ["soccer : HTTP 429 (rate_limited)"]


def test_pages_suivantes(cle, tmp_path, monkeypatch):
    monkeypatch.setattr(pinnfeed, "PAGE", 1)
    p1 = {"asOf": "2026-12-07T14:59:30Z", "count": 2, "events": [evenement()]}
    p2 = {"asOf": "2026-12-07T14:59:31Z", "count": 2, "events": [evenement(eid=7)]}
    s = Session([Reponse(p1), Reponse(p2)])
    lignes = pinnfeed.collecter(MAINTENANT, tmp_path, s)
    assert [a[1]["offset"] for a in s.appels] == [0, 1] and {l["match_id"] for l in lignes} == {1640275337, 7}


def test_sports_demandes(monkeypatch):
    monkeypatch.setenv("PINNFEED_SPORTS", "football, basket,volley,handball,inconnu")
    assert pinnfeed.slugs() == ["soccer", "basketball", "volleyball-handball"]


def test_refus_ip_et_sport_hors_offre(cle, tmp_path, monkeypatch):
    monkeypatch.setenv("PINNFEED_SPORTS", "football,basket")
    hors_offre = Reponse({"error": {"code": "sport_not_in_plan"}}, 403)
    s = Session([Reponse({"asOf": "2026-12-07T14:59:30Z", "count": 1, "events": [evenement()]}), hors_offre])
    assert len(pinnfeed.collecter(MAINTENANT, tmp_path, s)) == 7 and len(s.appels) == 2
    assert pinnfeed.ERREURS == ["basketball : HTTP 403 (sport_not_in_plan)"]
    # le basket n'est plus redemandé de la journée, le football si
    s = Session([Reponse({"error": {"code": "ip_limit", "retryAfterMs": 3_600_000}}, 403)])
    pinnfeed.collecter(MAINTENANT + timedelta(minutes=5), tmp_path, s)
    assert [a[1]["sport"] for a in s.appels] == ["soccer"]
    etat = json.loads((tmp_path / "pinnfeed.json").read_text())
    assert etat["motif"] == "ip_limit" and etat["bloque_jusqu"].startswith("2026-12-07T16:05")
    # pendant l'attente : aucune requête, le dernier passage reste rejoué
    s = Session([])
    lignes = pinnfeed.collecter(MAINTENANT + timedelta(minutes=30), tmp_path, s)
    assert s.appels == [] and len(lignes) == 7 and "refusé (ip_limit)" in pinnfeed.ERREURS[0]


def test_plafond_de_bande_passante_etale_les_lectures(cle, tmp_path):
    """Refus « bandwidth_quota » (08/12/2026, 251 requêtes à 9 h UTC) : le lendemain, la pause étale ce budget sur 24 h."""
    (tmp_path / "pinnfeed.json").write_text(json.dumps({"jour": "2026-12-07", "requetes": 250, "lus": {}}))
    s = Session([Reponse({"error": {"code": "bandwidth_quota", "retryAfterMs": 30_000_000}}, 429)])
    pinnfeed.collecter(MAINTENANT, tmp_path, s)
    etat = json.loads((tmp_path / "pinnfeed.json").read_text())
    assert etat["plafond_requetes"] == 251 and etat["motif"] == "bandwidth_quota"
    # le lendemain : plafond gardé, pause = 86 400 / (0,9 × 251) ≈ 382 s au lieu de 92
    lendemain = MAINTENANT + timedelta(days=1)
    doc = {"asOf": "2026-12-08T14:59:30Z", "count": 1, "events": [evenement()]}
    s = Session([Reponse(doc)])
    pinnfeed.collecter(lendemain, tmp_path, s)
    assert len(s.appels) == 1 and pinnfeed.RESUME["pause_s"] == 382
    s = Session([])
    pinnfeed.collecter(lendemain + timedelta(seconds=300), tmp_path, s)
    assert s.appels == []
    s = Session([Reponse(doc)])
    pinnfeed.collecter(lendemain + timedelta(seconds=400), tmp_path, s)
    assert len(s.appels) == 1
    assert json.loads((tmp_path / "pinnfeed.json").read_text())["plafond_requetes"] == 251


def test_pause_effective_sans_plafond():
    assert pinnfeed.pause_effective(92, {}, 1) == 92
    assert pinnfeed.pause_effective(600, {"plafond_requetes": 1000}, 1) == 600
