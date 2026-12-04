"""Relais Supabase Unibet (Paris eu-west-3) : configuration, jeton, repli direct, /lvs-api optionnel et sécurité."""
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from cotes import securite
from cotes.direct import unibet

RACINE = Path(__file__).resolve().parents[1]
T0 = datetime(2026, 12, 4, 21, 0, tzinfo=timezone.utc)
RELAIS_ENV = {
    "UNIBET_RELAIS_URL": "https://projet.supabase.co/functions/v1/unibet-relais",
    "UNIBET_RELAIS_SECRET": "secret-unibet-paris-42",
}


class _Rep:
    def __init__(self, status=200, data=None, headers=None, text=""):
        self.status_code = status
        self._data = data if data is not None else {}
        self.headers = headers or {}
        self.text = text

    def json(self):
        return self._data


def _items():
    return {
        "e1": {"a": "Lens", "b": "Lille", "start": "2612052000", "pdesc": "Ligue 1", "eType": "G",
               "desc": "Lens vs Lille", "path": {"League": "Ligue 1", "Category": "France", "Sport": "Football"}},
        "m1": {"parent": "e1", "desc": "1 N 2", "style": "WIN_DRAW_WIN", "period": "90 Mins", "markettypeId": 1},
        "o1": {"parent": "m1", "desc": "Lens", "price": "2,10", "pos": 1},
        "o2": {"parent": "m1", "desc": "N", "price": "3,30", "pos": 2},
        "o3": {"parent": "m1", "desc": "Lille", "price": "3,40", "pos": 3},
    }


def test_relais_exige_https_et_secret_et_utilise_paris_par_defaut():
    assert unibet.relais({}) is None
    assert unibet.relais({**RELAIS_ENV, "UNIBET_RELAIS_URL": "http://x.test/f"}) is None
    assert unibet.relais({**RELAIS_ENV, "UNIBET_RELAIS_SECRET": "   "}) is None
    assert unibet.relais(RELAIS_ENV) == (RELAIS_ENV["UNIBET_RELAIS_URL"], RELAIS_ENV["UNIBET_RELAIS_SECRET"], "eu-west-3")
    assert unibet.relais({**RELAIS_ENV, "UNIBET_RELAIS_REGION": "eu-west-1"})[2] == "eu-west-1"
    assert unibet.relais_api_actif({}) is False
    assert unibet.relais_api_actif({"UNIBET_RELAIS_API": "oui"}) is True


def test_ouvrir_par_relais_paris_evite_curl_cffi_et_ne_journalise_aucun_secret(monkeypatch):
    for k, v in RELAIS_ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("UNIBET_RELAIS_API", raising=False)
    monkeypatch.setattr(unibet, "MARCHES", {"football": ((1, 100),)})
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    monkeypatch.setattr(unibet, "_page_chrome", lambda *a, **k: (_ for _ in ()).throw(AssertionError("curl_cffi appelé")))

    postes = []
    gets = []

    class SessionRelais:
        def post(self, url, json=None, headers=None, timeout=None):
            postes.append((url, json, headers))
            return _Rep(200, {"status": 200, "jeton": "JETON-PARIS", "noeuds": {"FOOT": 240, "FORM": 999}})

        def get(self, url, headers=None, timeout=None):
            gets.append((url, headers))
            return _Rep(200, {"items": _items(), "numberOfEvents": 1}, {"X-Lvs-Hstoken": "JETON-APRES"})

    lignes, meta = unibet.collecter({"football"}, 36, session=SessionRelais(), pause=(0, 0), maintenant=T0)
    assert meta["ok"] is True and len(lignes) == 3
    assert len(postes) == 1
    assert postes[0][0] == RELAIS_ENV["UNIBET_RELAIS_URL"]
    assert postes[0][1] == {"action": "jeton"}
    assert postes[0][2]["x-region"] == "eu-west-3"
    assert postes[0][2]["x-secret"] == RELAIS_ENV["UNIBET_RELAIS_SECRET"]
    assert len(gets) == 1 and gets[0][1]["X-LVS-HSToken"] == "JETON-PARIS"
    dump = json.dumps(meta)
    for secret in ("JETON-PARIS", "JETON-APRES", RELAIS_ENV["UNIBET_RELAIS_SECRET"], RELAIS_ENV["UNIBET_RELAIS_URL"]):
        assert secret not in dump


def test_relais_en_echec_bascule_en_repli_direct_et_note_401(monkeypatch):
    for k, v in RELAIS_ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)

    html_direct = (
        '<script id="serverApp-state">'
        + json.dumps({"HsToken": {"hsToken": "JETON-DIRECT"}, "Ept": {"ept": [{"code": "FOOT", "id": 240}]}})
        + "</script>"
    )

    class PageDirecte:
        def get(self, url, timeout=30, headers=None):
            return _Rep(200, text=html_direct)

    monkeypatch.setattr(unibet, "_page_chrome", lambda *a, **k: PageDirecte())

    class Session401:
        def post(self, *a, **k):
            return _Rep(401, text="non autorise")

    c = unibet.Client(session=Session401(), pause=(0, 0))
    assert c.ouvrir() is True
    assert c.jeton == "JETON-DIRECT" and "relais HTTP 401" in c.erreurs


def test_mode_relais_api_relaie_lvs_api_et_renouvelle_le_jeton(monkeypatch):
    for k, v in RELAIS_ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("UNIBET_RELAIS_API", "oui")
    monkeypatch.setattr(unibet, "MARCHES", {"football": ((1, 100),)})
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)

    appels = []

    class SessionApiRelais:
        def post(self, url, json=None, headers=None, timeout=None):
            appels.append(json)
            if json.get("action") == "jeton":
                return _Rep(200, {"status": 200, "jeton": "J1", "noeuds": {"FOOT": 240}})
            return _Rep(200, {"status": 200, "corps": __import__("json").dumps({"items": _items(), "numberOfEvents": 1}),
                              "jeton": "J2"})

        def get(self, *a, **k):
            raise AssertionError("GET direct appelé alors que UNIBET_RELAIS_API=oui")

    lignes, meta = unibet.collecter({"football"}, 36, session=SessionApiRelais(), pause=(0, 0), maintenant=T0,
                                    reserve={"lignes": []})
    assert meta["ok"] is True and len(lignes) == 3
    assert [a["action"] for a in appels] == ["jeton", "api"]
    assert appels[1]["chemin"] == "next/50/p240" and appels[1]["jeton"] == "J1"
    assert meta["reserve"]["jeton"] == "J2"


def test_securite_bloque_unibet_relais_secret_et_config_coherente():
    with pytest.raises(ValueError, match="secret configuré"):
        securite.verifier_public({"msg": "fuite secret-unibet-paris-42"}, env=RELAIS_ENV)
    toml = (RACINE / "supabase" / "config.toml").read_text(encoding="utf-8")
    assert "[functions.unibet-relais]" in toml
    env_ex = (RACINE / "serveur" / "env.exemple").read_text(encoding="utf-8")
    for var in ("UNIBET_RELAIS_URL=", "UNIBET_RELAIS_SECRET=", "UNIBET_RELAIS_REGION=eu-west-3"):
        assert var in env_ex
