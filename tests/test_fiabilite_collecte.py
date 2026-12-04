"""Tests fiabilité collecte, 2 cadences et surveillance (Unibet, A, B, C, D — 04/12/2026)."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from cotes import comparaison, correspondance, derive, pinnacle as P, surveillance
from cotes.delai import Echeance
from cotes.direct import betclic, netbet, unibet
from cotes.pipeline import collecte
from scripts import serveur_direct as SD

T0 = datetime(2026, 12, 4, 20, 0, tzinfo=timezone.utc)
JETON = "JETON-TEST-PERSISTANCE"
HTML_OK = (
    '<html><script id="serverApp-state">'
    + json.dumps({"HsToken": {"hsToken": JETON}, "Ept": {"ept": [{"code": "FOOT", "id": 240}]}})
    + "</script></html>"
)


class _Rep:
    def __init__(self, status=200, data=None, headers=None, text=""):
        self.status_code = status
        self._data = data if data is not None else {}
        self.headers = headers or {}
        self.text = text

    def json(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Page:
    def __init__(self, html=HTML_OK, status=200):
        self.html, self.status, self.urls = html, status, []

    def get(self, url, timeout=30, headers=None):
        self.urls.append(url)
        return _Rep(self.status, text=self.html)


class _Session:
    def __init__(self, plan):
        self.plan, self.urls, self.jetons = list(plan), [], []

    def get(self, url, timeout=30, headers=None):
        self.urls.append(url)
        self.jetons.append((headers or {}).get("X-LVS-HSToken"))
        statut, data, entetes = self.plan.pop(0)
        return _Rep(statut, data, entetes)


def _unibet_items():
    return {
        "e1": {"a": "Lens", "b": "Lille", "start": "2612052000", "pdesc": "Ligue 1", "eType": "G",
               "desc": "Lens vs Lille", "path": {"League": "Ligue 1", "Category": "France", "Sport": "Football"}},
        "m1": {"parent": "e1", "desc": "1 N 2", "style": "WIN_DRAW_WIN", "period": "90 Mins", "markettypeId": 1},
        "o1": {"parent": "m1", "desc": "Lens", "price": "2,10", "pos": 1},
        "o2": {"parent": "m1", "desc": "N", "price": "3,30", "pos": 2},
        "o3": {"parent": "m1", "desc": "Lille", "price": "3,40", "pos": 3},
    }


# --- Unibet : persistance du jeton, réouverture sur 401/403 et bug 200 sans jeton ---

def test_unibet_reutilise_le_jeton_en_reserve_sans_appeler_les_pages_html(monkeypatch):
    monkeypatch.setattr(unibet, "MARCHES", {"football": ((1, 100),)})
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)

    class PageInterdite:
        def get(self, *a, **k):
            raise AssertionError("page HTML appelée malgré un jeton frais en réserve")

    reserve = {"lignes": [], "curseur": 0, "jeton": "JETON-MEM", "noeuds": {"FOOT": 240},
               "jeton_le": (T0 - timedelta(minutes=3)).isoformat(timespec="seconds")}
    session = _Session([(200, {"items": _unibet_items(), "numberOfEvents": 1},
                         {"X-Lvs-Hstoken": "JETON-SUIVANT"})])
    lignes, meta = unibet.collecter({"football"}, 36, session=session, page=PageInterdite(),
                                    pause=(0, 0), maintenant=T0, reserve=reserve)
    assert meta["ok"] is True and meta["jeton_reutilise"] is True and len(lignes) == 3
    assert session.jetons == ["JETON-MEM"]
    assert meta["reserve"]["jeton"] == "JETON-SUIVANT"
    assert meta["reserve"]["noeuds"] == {"FOOT": 240}
    assert meta["reserve"]["jeton_le"] == T0.isoformat(timespec="seconds")


def test_unibet_rafraichit_une_seule_fois_le_jeton_sur_401_puis_reussit(monkeypatch):
    monkeypatch.setattr(unibet, "MARCHES", {"football": ((1, 100),)})
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    page = _Page()
    reserve = {"lignes": [], "curseur": 0, "jeton": "JETON-EXPIRE", "noeuds": {"FOOT": 240},
               "jeton_le": (T0 - timedelta(minutes=10)).isoformat(timespec="seconds")}
    session = _Session([
        (401, {}, {}),
        (200, {"items": _unibet_items(), "numberOfEvents": 1}, {"X-Lvs-Hstoken": "JETON-NEUF"}),
    ])
    lignes, meta = unibet.collecter({"football"}, 36, session=session, page=page,
                                    pause=(0, 0), maintenant=T0, reserve=reserve)
    assert meta["ok"] is True and len(lignes) == 3
    assert len(page.urls) == 1
    assert session.jetons == ["JETON-EXPIRE", JETON]
    assert meta["reserve"]["jeton"] == "JETON-NEUF"


def test_unibet_jeton_rejete_et_html_403_passe_en_repli_et_oublie_le_jeton(monkeypatch):
    monkeypatch.setattr(unibet, "MARCHES", {"football": ((1, 100),)})
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    page = _Page(status=403)
    reserve = {"lignes": [{"match_id": "unibet-fr|1", "cote": 2.0}], "curseur": 0,
               "jeton": "JETON-MORT", "noeuds": {"FOOT": 240},
               "jeton_le": (T0 - timedelta(minutes=5)).isoformat(timespec="seconds")}
    session = _Session([(403, {}, {})])
    lignes, meta = unibet.collecter({"football"}, 36, session=session, page=page,
                                    pause=(0, 0), maintenant=T0, reserve=reserve)
    assert meta["ok"] is False and meta["repli_brut"] is True
    assert "accueil HTTP 403" in meta["erreurs"]
    assert "jeton" not in meta["reserve"] and lignes == reserve["lignes"]


def test_unibet_ouvrir_essaie_l_empreinte_suivante_sur_http_200_sans_jeton(monkeypatch):
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    essayees = []

    def page(empreinte="safari"):
        essayees.append(empreinte)
        return _Page(html="<html>challenge datadome</html>", status=200) if empreinte == "safari" else _Page()

    monkeypatch.setattr(unibet, "_page_chrome", page)
    client = unibet.Client(_Session([]), pause=(0, 0))
    assert client.ouvrir() is True
    assert essayees == ["safari", "firefox"] and client.jeton == JETON


def test_unibet_noter_refus_compte_aussi_jeton_absent():
    etat = collecte.noter_refus_unibet({}, {"ok": False, "erreurs": ["jeton absent"]}, T0)
    assert etat["refus"] == 1


# --- A : Pinnacle (HEAD limité aux sports majeurs, marge, _lignes_special) ---

def test_pinnacle_complement_ignore_sports_mineurs_et_budget_bas(monkeypatch):
    heads = []
    monkeypatch.setattr(P._http, "head", lambda url, **k: heads.append(url) or _Rep(200, headers={"cf-cache-status": "HIT", "Age": "10"}))
    monkeypatch.setattr(P, "_choix_coupe", False)
    monkeypatch.setattr(P, "_bloque", False)
    monkeypatch.setattr(P, "_ortho_refusees", set())
    monkeypatch.setattr(P, "_echeance_active", None)
    assert P._choisir_complement(9, 400) is None and heads == []            # curling : pas de sonde complément
    assert P._choisir_complement(28, 400) is None and heads == []           # snooker : pas de sonde complément
    monkeypatch.setattr(P, "_echeance_active", Echeance(P.COMPLEMENT_MARGE_S - 1))
    assert P._choisir_complement(29, 400) is None and heads == []           # budget trop bas : pas de sonde


def test_pinnacle_lignes_special_separe_les_points_et_valide_les_prix():
    P.ERREURS.clear()
    parent = {"id": 1, "startTime": "2026-12-05T20:00:00Z", "league": {"name": "L1"},
              "participants": [{"alignment": "home", "name": "Lens"}, {"alignment": "away", "name": "Lille"}]}
    mu = {"id": 10, "parentId": 1, "type": "special",
          "special": {"category": "Team Props", "description": "Lens Total Shots"},
          "participants": [{"id": 100, "name": "Over"}, {"id": 101, "name": "Under"}]}
    mk = {"key": "s1"}
    base = {"source": "pinnacle", "sport": "football", "collecte": T0.isoformat(),
            "collecte_debut": T0.isoformat(), "collecte_recue": T0.isoformat(),
            "mise_max": 500.0, "age_cache_s": 30, "cote_perimee": False}
    prix = [
        {"participantId": 100, "points": 4.5, "price": -110},
        {"participantId": 101, "points": 4.5, "price": -110},
        {"participantId": 100, "points": 5.5, "price": 120},
        {"participantId": 101, "points": 5.5, "price": -150},
    ]
    lignes = P._lignes_special(mu, mk, prix, {1: parent}, base)
    assert len(lignes) == 4 and len({l["cle_marche"] for l in lignes}) == 2
    P._ajouter_proba_justes(lignes)
    assert P.ERREURS == [] and all(l["proba_juste"] is not None for l in lignes)
    # prix invalide ou participant inconnu : rejeté proprement sans bruit d'alerte
    assert P._lignes_special(mu, mk, [{"participantId": 999, "price": -110}], {1: parent}, base) == []
    assert P._lignes_special(mu, mk, [{"participantId": 100, "price": 0}], {1: parent}, base) == []


# --- B : Budgets & marges ---

def test_budgets_et_marges_revus():
    assert collecte.BUDGETS["pinnacle"] == 65
    assert collecte.BUDGETS["polymarket"] == 45
    assert collecte.BUDGETS["netbet"] == 50
    assert collecte.MARGE_PINNACLE_S == 10.0
    assert collecte.MARGE_POLYMARKET_S == 5.0
    assert betclic._CONCURRENCE == 5
    assert netbet._MARGE_S == 6.0


# --- C : Cycle rapide, association optimisée, MAJ_CODE_S ---

def test_cycle_rapide_saute_les_sources_d_observation_et_garde_les_sources_jouees(monkeypatch):
    monkeypatch.setenv("CYCLE_RAPIDE", "oui")
    appels = []

    def tracer(nom):
        def f(*a, **k):
            appels.append(nom)
            return [], {"ok": True, "erreurs": [], "requetes": 0, "matchs": 0}
        return f

    monkeypatch.setattr(collecte.pinnacle, "collecter", lambda: [
        {"sport": "football", "debut": "2026-12-05T12:00:00Z", "match_id": "p1", "domicile": "A", "exterieur": "B",
         "marche": "VAINQUEUR", "periode": "MATCH", "ligne": None, "issue": "DOM", "cote": 2.0, "proba_juste": 0.5}])
    monkeypatch.setattr(collecte, "harmoniser_pinnacle", lambda x: x)
    monkeypatch.setattr(collecte.polymarket, "collecter", lambda *a: [])
    for nom, mod in (("pmu", collecte.registre_sources.source("pmu_direct").module),
                     ("winamax", collecte.registre_sources.source("winamax_direct").module),
                     ("unibet", collecte.unibet_direct),
                     ("betclic", collecte.registre_sources.source("betclic_direct").module),
                     ("netbet", collecte.netbet_direct),
                     ("olybet", collecte.olybet_direct),
                     ("vbet", collecte.vbet_direct),
                     ("fanduel", collecte.fanduel_direct),
                     ("draftkings", collecte.draftkings_direct)):
        monkeypatch.setattr(mod, "collecter", tracer(nom))
    j = {"etapes": {}}
    collecte.collecter_prematch("complet", T0, j)
    assert set(appels) == {"pmu", "winamax", "unibet", "betclic", "netbet"}
    for saute in ("olybet", "vbet", "fanduel", "draftkings"):
        assert j["etapes"][saute]["desactive"] is True and j["etapes"][saute]["cycle_rapide"] is True


def test_association_dedoublonne_les_matchs_sans_changer_le_resultat():
    lignes_fr = [
        {"match_id": "pmu|1", "sport": "football", "source": "pmu", "domicile": "Lens", "exterieur": "Lille",
         "debut": "invalide", "marche": "VAINQUEUR", "periode": "MATCH", "ligne": None, "issue": "DOM", "cote": 2.1},
        {"match_id": "pmu|1", "sport": "football", "source": "pmu", "domicile": "Lens", "exterieur": "Lille",
         "debut": "2026-12-05T20:00:00Z", "marche": "VAINQUEUR", "periode": "MATCH", "ligne": None, "issue": "DOM", "cote": 2.1},
        {"match_id": "pmu|1", "sport": "football", "source": "pmu", "domicile": "Lens", "exterieur": "Lille",
         "debut": "2026-12-05T20:00:00Z", "marche": "VAINQUEUR", "periode": "MATCH", "ligne": None, "issue": "EXT", "cote": 1.8},
    ]
    pin = [
        {"match_id": "pin|9", "sport": "football", "source": "pinnacle", "domicile": "Lens", "exterieur": "Lille",
         "debut": "2026-12-05T20:00:00Z", "marche": "VAINQUEUR", "periode": "MATCH", "ligne": None, "issue": "DOM",
         "cote": 2.0, "proba_juste": 0.5, "marge_pinnacle": 0.03, "cote_perimee": False},
    ]
    assert list(correspondance.matchs_de(lignes_fr[1:])) == ["pmu|1"]
    idx = comparaison.indexer(lignes_fr, {"Pinnacle": pin})
    assert "pmu|1" in idx["Pinnacle"]


def test_serveur_direct_maj_code_10_min_et_cycle_complet_5_min():
    assert SD.MAJ_CODE_S == 600
    assert SD.CYCLE_COMPLET_S == 300


# --- D : Dérive sans bruit sur sources observées + Pushover sur pannes prolongées ---

def test_derive_ignore_smarkets_et_olybet_pour_pushover_et_incidents(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMOIRE_CHEMIN", str(tmp_path / "memoire"))
    env = {"PUSHOVER_APP_TOKEN": "jeton", "PUSHOVER_USER_KEY": "cle"}
    envois = []
    ouvrir = lambda req, timeout=0: envois.append(req.data.decode()) or _Rep(200)

    def serie(n):
        return [{"bookmaker": "smarkets", "sport": "football", "match_id": f"s|{i}", "marche": "RESULTAT_1N2",
                 "periode": "MATCH", "ligne": None, "issue": x, "cote": 2.0, "joueur": None}
                for i in range(n) for x in ("DOM", "NUL", "EXT")]

    etapes = {"smarkets": {"ok": True}}
    res = None
    for i, n in enumerate([40] * 14 + [10] * 6):
        m = derive.mesures_du_cycle(etapes, {"smarkets": serie(n)}, {})
        res = derive.mettre_a_jour(tmp_path, m, T0 + timedelta(minutes=5 * i), env, ouvrir)
    assert "smarkets" in res["constats"]                   # toujours suivi pour diagnostic
    assert res["etapes"] == {}                             # pas d'incident sur la page Santé
    assert res["alerte_envoyee"] is False and envois == [] # aucun spam Pushover


def test_surveillance_alerte_pushover_sur_panne_prolongee_critique_et_retour(tmp_path, monkeypatch):
    monkeypatch.setattr(surveillance, "SEUIL_CYCLES", 10)  # cadence serveur 1 min
    env = {"PUSHOVER_APP_TOKEN": "jeton", "PUSHOVER_USER_KEY": "cle"}
    envois = []
    ouvrir = lambda req, timeout=0: envois.append(req.data.decode()) or _Rep(200)
    panne_pin = {"pinnacle": {"ok": False, "erreurs": ["budget dépassé"]},
                 "olybet": {"ok": False, "erreurs": ["HTTP 503"]}}
    r1 = surveillance.surveiller(tmp_path, panne_pin, T0, env=env, ouvrir=ouvrir)
    assert r1["messages"] == [] and envois == []
    # 16 min plus tard (seulement 2 cycles, sous SEUIL_CYCLES=10) : Pinnacle atteint son seuil horloge (15 min)
    r2 = surveillance.surveiller(tmp_path, panne_pin, T0 + timedelta(minutes=16), env=env, ouvrir=ouvrir)
    assert r2["messages"] == ["Pinnacle en panne"] and r2.get("pushover_envoyees") == 1
    assert len(envois) == 1 and "Pinnacle+en+panne" in envois[0]
    # OlyBet (non joué) même après 10 cycles ne déclenche pas Pushover
    for i in range(2, 11):
        surveillance.surveiller(tmp_path, {"pinnacle": {"ok": False, "erreurs": ["budget dépassé"]},
                                           "olybet": {"ok": False, "erreurs": ["HTTP 503"]}},
                                T0 + timedelta(minutes=16 + i), env=env, ouvrir=ouvrir)
    assert len(envois) == 1                                # pas d'alerte Pushover pour OlyBet
    # Rétablissement de Pinnacle : notifié une fois sur Pushover
    r3 = surveillance.surveiller(tmp_path, {"pinnacle": {"ok": True}, "olybet": {"ok": True}},
                                 T0 + timedelta(minutes=30), env=env, ouvrir=ouvrir)
    assert "Pinnacle rétablie" in r3["messages"] and len(envois) == 2
