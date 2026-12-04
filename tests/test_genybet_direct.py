"""Genybet.fr via france-relais (cotes/direct/genybet.py) : mode, relais, Nuxt, observation seule. Aucun réseau."""
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from cotes import liens, regle_principale, simulation
from cotes.direct import genybet
from cotes.pipeline.collecte import OBSERVATION_CYCLE_RAPIDE

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
RELAIS = ("https://proj.supabase.co/functions/v1/france-relais", "sec-fr", "eu-west-3")


def _html_nuxt(events: list, liens_comp: list | None = None) -> str:
    corps = {
        "state": {
            "UFWSClient": {"components": {
                "sport_page_featured": {"data": {"last_minutes": {"events": events}}},
                "sport_page_all": {"data": {
                    "topCompetitions": {"links": liens_comp or []},
                    "azCategories": {"categories": []},
                }},
            }},
        }
    }
    return f"<script>window.__NUXT__=(function(){{return {json.dumps(corps)}}}());</script>"


def _event(eid, home, away, start="2026-12-04T20:45:00.000+01:00"):
    return {
        "id": eid, "state": "prematch", "start": start, "competitionLabel": "Ligue 1",
        "actors": [{"label": home, "type": "home"}, {"label": away, "type": "away"}],
        "markets": [
            {"selection_order_type": "1x2", "order": "1x2", "bets": [{
                "label": "Qui va gagner le match ?",
                "selections": [
                    {"label": home, "odds": 1.95},
                    {"label": "Nul", "odds": 3.50},
                    {"label": away, "odds": 3.80},
                ],
            }]},
        ],
    }


def test_mode_et_relais():
    assert genybet.relais({}) is None
    assert genybet.relais({"FRANCE_RELAIS_URL": "http://bad/fn", "FRANCE_RELAIS_SECRET": "x"}) is None
    env_ok = {"FRANCE_RELAIS_URL": RELAIS[0], "FRANCE_RELAIS_SECRET": RELAIS[1]}
    assert genybet.relais(env_ok) == RELAIS
    assert genybet.mode_source({}) == "off"
    assert genybet.mode_source(env_ok) == "direct"
    assert genybet.mode_source({**env_ok, "SOURCE_GENYBET": "off"}) == "off"
    assert "genybet" in OBSERVATION_CYCLE_RAPIDE


def test_collecte_via_relais_et_rotation():
    appels = []
    html = _html_nuxt([_event(9001, "Lyon", "Nice")], liens_comp=["/football/france/ligue-1"])

    class Session:
        def post(self, url, json=None, headers=None, timeout=None):
            appels.append((url, json, headers))
            return SimpleNamespace(
                status_code=200,
                json=lambda: {"status": 200, "corps": html, "url_finale": json["url"], "serveur": "volt-adc"},
            )

    lignes, meta = genybet.collecter(
        {"football"}, heures=36, session=Session(), pause=(0, 0),
        maintenant=NOW, reserve={}, relais_cfg=RELAIS,
    )
    assert meta["ok"] is True
    assert meta["matchs"] == 1
    assert len(lignes) == 3
    assert all(l["bookmaker"] == "genybet" and l["source"] == "Genybet" for l in lignes)
    assert appels[0][0] == RELAIS[0]
    assert appels[0][1] == {"methode": "GET", "url": "https://sport.genybet.fr/football"}
    assert appels[0][2]["x-secret"] == RELAIS[1]
    assert appels[0][2]["x-region"] == "eu-west-3"
    assert isinstance(meta.get("reserve"), dict) and meta["reserve"]["lignes"]


def test_erreur_relais_ne_fuite_ni_url_ni_secret():
    class SessionErreur:
        def post(self, url, json=None, headers=None, timeout=None):
            raise RuntimeError(f"boom {url} {headers['x-secret']}")

    lignes, meta = genybet.collecter(
        {"football"}, heures=36, session=SessionErreur(), pause=(0, 0),
        maintenant=NOW, relais_cfg=RELAIS,
    )
    assert lignes == []
    assert meta["erreurs"] == ["réseau relais"]
    texte = json.dumps(meta)
    assert RELAIS[0] not in texte and RELAIS[1] not in texte


def test_genybet_observation_seule_et_lien():
    pari = {
        "reference": "Pinnacle", "bookmaker": "Genybet", "sport": "football",
        "marche": "RESULTAT_1N2", "periode": "MATCH", "issue": "DOM",
        "match_id": "genybet|9001", "cote": 2.10, "ecart": 0.15, "mise": 10.0,
        "detecte": NOW.isoformat(), "debut": (NOW + timedelta(hours=6)).isoformat(),
    }
    assert simulation.motif_hors_regle(pari, 36.0) is None
    assert simulation.motif_hors_jeu(pari, sources=3) == "Genybet (observé)"
    assert simulation.observe(pari, sources=3) is True
    assert regle_principale.motif_refus(pari) == "bookmaker"
    assert liens.lien_match(pari) == "https://sport.genybet.fr/evenement/9001"
