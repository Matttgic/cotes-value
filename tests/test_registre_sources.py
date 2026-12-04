"""Registre des sources (cotes/sources/registre.py, E2.1) : mêmes valeurs que scripts/cycle.py."""
import pytest

from cotes import pinnacle, polymarket, smarkets
from cotes.direct import genybet, matchbook, netbet, olybet, vbet, winamax
from cotes.sources import registre
from scripts import cycle


# Valeurs de scripts/cycle.py avant E2.2 (BUDGETS, MEMOIRES, exclusions de index_controle), recopiées ici ;
# Vbet (30/11/2026) : mêmes réglages qu'OlyBet, après NetBet. Winamax : 100 s depuis le 2/12/2026 (serveur américain) ;
# Betfair : 70 s (relais en Irlande, lu en parallèle). Pinnacle 65 s, Polymarket 45 s et NetBet 50 s depuis le 4/12/2026.
# Genybet (04/12/2026) : relais Paris france-relais, 50 s, mémoire genybet, observation seule.
BUDGETS_15_11 = {"pinnacle": 65, "polymarket": 45, "pmu_direct": 75, "winamax_direct": 100, "unibet_direct": 80,
                 "olybet": 40, "netbet": 50, "vbet": 40, "genybet": 50, "betclic_direct": 80, "smarkets": 60,
                 "matchbook": 25, "betfair": 70, "draftkings": 20, "fanduel": 40}
MEMOIRES_15_11 = {"pmu_direct": "pmu", "unibet_direct": "unibet", "betclic_direct": "betclic", "netbet": "netbet",
                  "genybet": "genybet"}


def test_budgets_identiques_au_cycle():
    assert registre.budgets() == cycle.BUDGETS == BUDGETS_15_11
    assert list(cycle.BUDGETS) == list(BUDGETS_15_11)


def test_memoires_identiques_au_cycle():
    assert registre.memoires() == cycle.MEMOIRES == MEMOIRES_15_11


def test_exclusions_du_controle_identiques():
    assert registre.hors_controle() == {"Smarkets", "Matchbook", "Betfair"}


@pytest.mark.parametrize("drapeau", ["", "oui"])
def test_hors_consensus_identique(monkeypatch, drapeau):
    monkeypatch.setenv("SMARKETS_DANS_DECISION", drapeau)
    assert registre.hors_consensus() == smarkets.hors_consensus() | matchbook.hors_consensus()


def test_noms_uniques_roles_connus():
    noms = [s.nom for s in registre.SOURCES]
    assert len(noms) == len(set(noms))
    assert {s.role for s in registre.SOURCES} <= set(registre.ROLES)
    assert [s.nom for s in registre.francais()] == ["pmu_direct", "winamax_direct", "unibet_direct", "olybet",
                                                     "netbet", "vbet", "genybet", "betclic_direct"]
    assert [s.nom for s in registre.SOURCES if s.attend_radar] == ["unibet_direct"]


def test_lire_suit_le_module_au_moment_de_l_appel(monkeypatch):
    monkeypatch.setattr(winamax, "collecter", lambda *a, **k: ("remplacé", a, k))
    assert registre.source("winamax_direct").lire({"football"}, 12, maintenant=1) == ("remplacé", ({"football"}, 12),
                                                                                       {"maintenant": 1})


def test_modes(monkeypatch):
    for nom in ("SOURCE_OLYBET", "SOURCE_VBET", "SOURCE_GENYBET", "FRANCE_RELAIS_URL", "FRANCE_RELAIS_SECRET",
                "SOURCE_MATCHBOOK", "SMARKETS_COLLECTE"):
        monkeypatch.delenv(nom, raising=False)
    assert registre.source("pinnacle").mode() == "direct"
    assert registre.source("olybet").mode() == "direct"
    assert registre.source("vbet").mode() == "direct"
    assert registre.source("genybet").mode() == "off"
    assert registre.source("smarkets").mode() == "off"
    monkeypatch.setenv("SOURCE_OLYBET", "off")
    monkeypatch.setenv("SOURCE_VBET", "off")
    monkeypatch.setenv("FRANCE_RELAIS_URL", "https://proj.supabase.co/functions/v1/france-relais")
    monkeypatch.setenv("FRANCE_RELAIS_SECRET", "sec")
    monkeypatch.setenv("SMARKETS_COLLECTE", "oui")
    assert registre.source("olybet").mode() == "off"
    assert registre.source("vbet").mode() == "off"
    assert registre.source("genybet").mode() == "direct"
    assert registre.source("smarkets").mode() == "direct"


@pytest.mark.parametrize("module,nom", [(pinnacle, "pinnacle"), (polymarket, "polymarket")])
def test_adaptateur_lignes_meta(monkeypatch, module, nom):
    def collecter(*a, **k):
        module.ERREURS.clear()
        return [{"cote": 2.0}]

    monkeypatch.setattr(module, "collecter", collecter)
    lignes, meta = registre.source(nom).lire()
    assert lignes == [{"cote": 2.0}] and meta["ok"] is True and meta["erreurs"] == [] and meta["lignes"] == 1

    def en_panne(*a, **k):
        module.ERREURS.append("HTTP 503")
        return None

    monkeypatch.setattr(module, "collecter", en_panne)
    lignes, meta = registre.source(nom).lire()
    assert lignes == [] and meta["ok"] is False and meta["erreurs"] == ["HTTP 503"]
    module.ERREURS.clear()


@pytest.mark.parametrize("module,variable", [(olybet, "SOURCE_OLYBET"), (netbet, "SOURCE_NETBET"),
                                             (vbet, "SOURCE_VBET"), (genybet, "SOURCE_GENYBET")])
def test_mode_alias_de_mode_source(monkeypatch, module, variable):
    for valeur in ("", "off", "direct", "inconnu"):
        monkeypatch.setenv(variable, valeur)
        assert module.mode() == module.mode_source()


ARGS_15_11 = {   # appels lancer(...) de collecter_prematch avant E2.4 : (sports, heures), options
    "pmu_direct": ("tous", {"reserve", "concurrence"}),
    "winamax_direct": ("tous", {"maintenant"}),
    "betclic_direct": ("tous", {"maintenant", "reserve"}),
    "olybet": ("football", set()),
    "netbet": ("football", {"reserve"}),
    "vbet": ("football", set()),
    "genybet": ("football", {"reserve"}),
}


@pytest.mark.parametrize("mode,heures", [("complet", 36), ("test", 12)])
def test_lancement_des_bookmakers_identique(monkeypatch, mode, heures):
    from datetime import datetime, timezone
    appels = {}

    def enregistreur(nom):
        def collecter(sports, h, **options):
            appels[nom] = (set(sports), h, options)
            return [], {"ok": True, "erreurs": [], "requetes": 0}
        return collecter

    for s in registre.francais():
        monkeypatch.setattr(s.module, "collecter", enregistreur(s.nom))
    for variable in ("SOURCE_OLYBET", "SOURCE_NETBET", "SOURCE_VBET", "SOURCE_GENYBET"):
        monkeypatch.setenv(variable, "direct")
    monkeypatch.setenv("FRANCE_RELAIS_URL", "https://proj.supabase.co/functions/v1/france-relais")
    monkeypatch.setenv("FRANCE_RELAIS_SECRET", "sec")
    for variable in ("SOURCE_FANDUEL", "SOURCE_DRAFTKINGS"):
        monkeypatch.setenv(variable, "off")
    debut = "2026-10-17T12:00:00Z"
    refs = [{"sport": s, "debut": debut, "bookmaker": "pinnacle", "match_id": s, "marche": "VAINQUEUR"}
            for s in ("football", "tennis")]
    monkeypatch.setattr(cycle.pinnacle, "collecter", lambda *a, **k: refs)
    monkeypatch.setattr(cycle.polymarket, "collecter", lambda *a, **k: [])
    monkeypatch.setattr("cotes.pipeline.collecte.harmoniser_pinnacle", lambda x: x)
    monkeypatch.setattr(cycle.pinnacle_secours, "disponible", lambda: False)
    cycle.collecter_prematch(mode, datetime(2026, 10, 17, 6, tzinfo=timezone.utc), {"etapes": {}})
    for nom, (sports, options) in ARGS_15_11.items():
        attendus = {"football"} if sports == "football" and mode == "test" else {"football", "tennis"}
        assert appels[nom][0] == attendus and appels[nom][1] == heures, nom
        assert set(appels[nom][2]) == options, nom
    assert appels["pmu_direct"][2]["concurrence"] == 2
    assert set(appels["unibet_direct"][2]) == {"maintenant", "concurrence", "radar", "reserve"}
    assert [s.nom for s in registre.ordre_de_lancement()] == list(ARGS_15_11)
