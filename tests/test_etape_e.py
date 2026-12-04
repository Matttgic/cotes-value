"""Tests de l'étape E : annexes sautées en cycle rapide (E4), mise dans les liens Pushover (E3),
et relais Paris Genybet/Betsson (E2)."""
from __future__ import annotations

import argparse
from pathlib import Path
from types import SimpleNamespace

import pytest

from cotes import securite
from cotes.alertes import pushover
from cotes.pipeline import cycle as cycle_mod
from scripts import sonde_bookmakers


def _args_cycle(tmp_path: Path, alertes: str = "") -> argparse.Namespace:
    return argparse.Namespace(
        mode="complet",
        donnees=str(tmp_path / "donnees"),
        site=str(tmp_path / "site"),
        sans_site=True,
        reglement="non",
        reprise="",
        seulement_reglement=False,
        alertes=alertes,
    )


def test_cycle_rapide_saute_annexes(monkeypatch, tmp_path):
    """E4 : un cycle rapide avec --alertes saute annexes(ctx), un cycle complet les exécute."""
    appels = []

    def simuler(rapide: bool):
        appels.clear()

        def faux_collecter(ctx):
            ctx.journal["cycle_rapide"] = rapide
            ctx.journal["cotes"] = 0
            ctx.journal["matchs_francais"] = 0
            ctx.journal["opportunites"] = 0
            ctx.journal["nouveaux_paris"] = 0
            ctx.journal["controle"] = {}

        def faux_analyser(ctx, annexes_apres=False):
            appels.append(("analyser", annexes_apres))

        monkeypatch.setattr(cycle_mod, "collecter", faux_collecter)
        monkeypatch.setattr(cycle_mod, "analyser", faux_analyser)
        monkeypatch.setattr(cycle_mod, "prendre", lambda ctx: None)
        monkeypatch.setattr(cycle_mod.reglement, "regler", lambda ctx, r: None)
        monkeypatch.setattr(cycle_mod, "sauvegarder", lambda ctx: None)
        monkeypatch.setattr(cycle_mod, "alertes_du_cycle", lambda d, p, j: None)
        monkeypatch.setattr(cycle_mod, "annexes", lambda ctx: appels.append(("annexes", True)))
        monkeypatch.setattr(cycle_mod, "reecrire_journal", lambda ctx, n: None)

        assert cycle_mod.executer(_args_cycle(tmp_path, alertes=str(tmp_path / "alertes.json")),
                                  construire_site=lambda *a: None) == 0

    simuler(rapide=True)
    assert appels == [("analyser", True)]

    simuler(rapide=False)
    assert appels == [("analyser", True), ("annexes", True)]


def test_cycle_rapide_sans_alertes_passe_annexes_apres(monkeypatch, tmp_path):
    """E4 : même sans --alertes, un cycle rapide ne lance pas les annexes dans analyser()."""
    vu = []

    def faux_collecter(ctx):
        ctx.journal["cycle_rapide"] = True
        for k in ("cotes", "matchs_francais", "opportunites", "nouveaux_paris"):
            ctx.journal[k] = 0
        ctx.journal["controle"] = {}

    monkeypatch.setattr(cycle_mod, "collecter", faux_collecter)
    monkeypatch.setattr(cycle_mod, "analyser", lambda ctx, annexes_apres=False: vu.append(annexes_apres))
    monkeypatch.setattr(cycle_mod, "prendre", lambda ctx: None)
    monkeypatch.setattr(cycle_mod.reglement, "regler", lambda ctx, r: None)
    monkeypatch.setattr(cycle_mod, "sauvegarder", lambda ctx: None)

    assert cycle_mod.executer(_args_cycle(tmp_path, alertes=""), construire_site=lambda *a: None) == 0
    assert vu == [True]


def test_pushover_liens_journal_inclut_mise():
    """E3 : les liens Pushover pré-remplissent la mise Kelly pour Joué et Plafonné uniquement."""
    avec_mise = pushover.liens_journal({"pari_id": "abc123", "cote": 2.15, "mise_kelly": 24.5})
    assert "#notifications?journal=abc123&r=joue&cote=2.15&mise=24.50" in avec_mise
    assert "#notifications?journal=abc123&r=plafonne&cote=2.15&mise=24.50" in avec_mise
    assert "#notifications?journal=abc123&r=refuse&cote=2.15\"" in avec_mise
    assert "#notifications?journal=abc123&r=disparu&cote=2.15\"" in avec_mise

    sans_mise = pushover.liens_journal({"pari_id": "abc123", "cote": 2.15})
    assert "#notifications?journal=abc123&r=joue&cote=2.15\"" in sans_mise
    assert "&mise=" not in sans_mise


def test_sonde_bookmakers_sans_parions_sport():
    noms = [nom for nom, _ in sonde_bookmakers.SITES]
    assert "Parions Sport en ligne" not in noms
    assert "Genybet" in noms
    assert "Betsson" in noms


def test_relais_france_lecture_env():
    assert sonde_bookmakers.relais_france({}) is None
    assert sonde_bookmakers.relais_france({
        "FRANCE_RELAIS_URL": "http://insecure.test/fn",
        "FRANCE_RELAIS_SECRET": "sec",
    }) is None
    assert sonde_bookmakers.relais_france({
        "FRANCE_RELAIS_URL": "https://x.supabase.co/functions/v1/france-relais",
        "FRANCE_RELAIS_SECRET": "sec-test",
    }) == ("https://x.supabase.co/functions/v1/france-relais", "sec-test", "eu-west-3")
    assert sonde_bookmakers.relais_france({
        "FRANCE_RELAIS_URL": "https://x.supabase.co/functions/v1/france-relais",
        "FRANCE_RELAIS_SECRET": "sec-test",
        "FRANCE_RELAIS_REGION": "eu-west-1",
    }) == ("https://x.supabase.co/functions/v1/france-relais", "sec-test", "eu-west-1")


def test_analyser_genybet_html_decode_nuxt():
    """E2 : le décodeur Nuxt de NetBet sait extraire les matchs/marchés d'une page Genybet SportNCo."""
    html = (
        '<script>window.__NUXT__=(function(a,b){return {'
        'state:{UFWSClient:{components:{'
        'sport_page_featured:{data:{top_bets:{events:[{'
        'id:42,state:"prematch",competitionLabel:"Ligue 1",start:"2026-12-05T20:00:00Z",'
        'actors:[{type:"home",label:"PSG"},{type:"away",label:"OM"}],'
        'markets:[{order:1,selection_order_type:"1x2",bets:[{label:"Résultat du match",'
        'selections:[{label:"PSG",odds:1.85},{label:"N",odds:3.6},{label:"OM",odds:4.2}]}]}]'
        '}]}}},'
        'sport_page_all:{data:{topCompetitions:{links:[{url:"/football/france/ligue-1",events:9}]}}}'
        '}}}}})("x","y")</script>'
    )
    res = sonde_bookmakers.analyser_genybet_html(html, "football")
    assert res["nuxt"] is True
    assert res["evenements"] == 1
    assert res["marches"] == 1
    assert res["competitions"] == 1
    assert "PSG - OM" in (res["exemple"] or "")

    vide = sonde_bookmakers.analyser_genybet_html("<html>pas de nuxt</html>", "football")
    assert vide["nuxt"] is False
    assert vide["evenements"] == 0


def test_sonde_relais_paris_appelle_genybet_et_betsson(capsys):
    secret = "mon-secret-france-relais-123456"
    appels = []

    class FausseSession:
        def post(self, url, json=None, headers=None, timeout=None):
            appels.append((url, json, headers))
            cible = json["url"]
            if "genybet" in cible:
                corps = (
                    '<script>window.__NUXT__=(function(){return {state:{UFWSClient:{components:{'
                    'sport_page_all:{data:{topCompetitions:{links:[{url:"/football/l1",events:5}]}}}'
                    '}}}}})()</script>'
                )
                return SimpleNamespace(
                    status_code=200,
                    json=lambda: {"status": 200, "corps": corps, "url_finale": cible, "serveur": "nginx"},
                )
            return SimpleNamespace(
                status_code=200,
                json=lambda: {"status": 200, "corps": '{"ok":true}', "url_finale": cible, "serveur": "cloudflare"},
            )

    res = sonde_bookmakers.sonde_relais_paris(
        session=FausseSession(),
        relais=("https://proj.supabase.co/functions/v1/france-relais", secret, "eu-west-3"),
    )
    sortie = capsys.readouterr().out
    assert secret not in sortie
    assert res["ok"] is True
    assert res["genybet"]["football"]["status"] == 200
    assert res["genybet"]["football"]["nuxt"] is True
    assert res["genybet"]["football"]["competitions"] == 1
    assert res["betsson"]["accueil"]["status"] == 200
    assert res["betsson"]["api"]["status"] == 200
    assert len(appels) == 4
    assert all(h["x-region"] == "eu-west-3" and h["x-secret"] == secret for _, _, h in appels)
    assert appels[3][1]["methode"] == "POST"


def test_france_relais_securite_et_configuration():
    """E2 : FRANCE_RELAIS_SECRET est bloqué à la publication, config.toml et env.exemple sont à jour."""
    secret = "secret-france-relais-super-long"
    with pytest.raises(ValueError, match="secret configuré"):
        securite.verifier_public({"texte": f"fuite {secret}"}, env={"FRANCE_RELAIS_SECRET": secret})

    racine = Path(__file__).resolve().parents[1]
    toml = (racine / "supabase" / "config.toml").read_text(encoding="utf-8")
    assert "[functions.france-relais]" in toml
    assert "verify_jwt = false" in toml.split("[functions.france-relais]", 1)[1]

    exemple = (racine / "serveur" / "env.exemple").read_text(encoding="utf-8")
    for var in ("FRANCE_RELAIS_URL=", "FRANCE_RELAIS_SECRET=", "FRANCE_RELAIS_REGION="):
        assert var in exemple
