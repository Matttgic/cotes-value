"""Vbet (swarm BetConstruct, même lecteur qu'OlyBet) : session, nom du bookmaker, lignes, cycle. Aucun réseau."""
import json
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest

from cotes import derive, inconnus, pulsescore
from cotes.delai import Echeance
from cotes.direct import olybet, vbet
from cotes.liens import lien_info
from cotes.sources import registre

VRAI_SWARM = olybet.Swarm       # pris à l'import, avant le garde-fou de tests/conftest.py

FIXTURE = json.loads(Path("tests/fixtures/swarm_olybet.json").read_text())
NOW = datetime(2026, 10, 18, 12, tzinfo=timezone.utc)
VIDE = {"ok": True, "erreurs": [], "requetes": 0, "matchs": 0}


def _issue(type_, nom, prix, base):
    return {"type": type_, "name": nom, "price": prix, "base": base}


# Forme relevée le 30/11/2026 sur Vbet (basket, MatchHandicap / MatchTotal, plusieurs lignes par match) ;
# équipes, compétition et cotes d'exemple.
BASKET = {"code": 0, "data": {"data": {"sport": {"3": {"alias": "Basketball", "region": {"5": {
    "alias": "France", "competition": {"30": {"id": 30, "name": "Betclic Élite", "game": {"77": {
        "id": 77, "team1_name": "Paris Basketball", "team2_name": "ASVEL",
        "start_ts": int(NOW.timestamp()) + 8 * 3600, "is_started": False}}}}}}}}}}}
BASKET_MARCHES = {"code": 0, "data": {"data": {"game": {"77": {"id": 77, "market": {
    "1": {"id": 1, "type": "MatchHandicap", "name": "Handicap", "base": -4.5, "event": {
        "a": _issue("Home", "Paris Basketball", 1.9, -4.5), "b": _issue("Away", "ASVEL", 1.9, 4.5)}},
    "2": {"id": 2, "type": "MatchHandicap", "name": "Handicap", "base": -6.5, "event": {
        "a": _issue("Home", "Paris Basketball", 2.2, -6.5), "b": _issue("Away", "ASVEL", 1.65, 6.5)}},
    "3": {"id": 3, "type": "MatchTotal", "name": "Total de points", "base": 160.5, "event": {
        "a": _issue("Over", "Plus de (160.5)", 1.85, 160.5), "b": _issue("Under", "Moins de (160.5)", 1.95, 160.5)}},
    "4": {"id": 4, "type": "MatchTotal", "name": "Total de points", "base": 164.5, "event": {
        "a": _issue("Over", "Plus de (164.5)", 2.05, 164.5), "b": _issue("Under", "Moins de (164.5)", 1.75, 164.5)}},
}}}}}}


class Faux:
    """Client swarm injecté (même doublure que tests/test_olybet_direct.py)."""

    def __init__(self, docs):
        self.docs = list(docs)
        self.params = []
        self.requetes = 0
        self.erreurs = []

    def appel(self, commande, params):
        self.requetes += 1
        self.params.append((commande, params))
        if commande == "request_session":
            return {"code": 0, "data": {}}
        return self.docs.pop(0) if self.docs else {"code": 0, "data": {"data": {}}}

    def fermer(self):
        raise AssertionError("le client injecté ne doit pas être fermé")


@pytest.fixture
def faux_curl(monkeypatch):
    """Le vrai ``Swarm`` sur un faux curl_cffi : adresse, en-têtes et messages envoyés relevés, réponses par ``rid``."""
    vu = {"connexions": [], "envoyes": [], "fermes": []}

    class Ws:
        def __init__(self, docs):
            self.docs, self.file = list(docs), []

        def send_str(self, texte):
            message = json.loads(texte)
            vu["envoyes"].append(message)
            if message["command"] == "request_session":
                reponse = {"code": 0, "data": {}}
            else:
                reponse = self.docs.pop(0) if self.docs else {"code": 0, "data": {"data": {}}}
            self.file.append(json.dumps({**reponse, "rid": message["rid"]}))

        def recv_str(self):
            return self.file.pop(0)

        def close(self):
            vu["fermes"].append("ws")

    class Session:
        def __init__(self, impersonate=None):
            vu["impersonate"] = impersonate

        def ws_connect(self, adresse, headers=None, timeout=None):
            vu["connexions"].append({"adresse": adresse, "headers": headers, "timeout": timeout})
            return Ws(vu.get("docs") or [])

        def close(self):
            vu["fermes"].append("session")

    requetes = types.ModuleType("curl_cffi.requests")
    requetes.Session = Session
    monkeypatch.setitem(sys.modules, "curl_cffi", types.ModuleType("curl_cffi"))
    monkeypatch.setitem(sys.modules, "curl_cffi.requests", requetes)
    monkeypatch.setattr(olybet, "Swarm", VRAI_SWARM)
    return vu


def test_session_site_277_origine_vbet_et_lignes_vbet(faux_curl):
    faux_curl["docs"] = [BASKET, BASKET_MARCHES]
    lignes, meta = vbet.collecter({"basket"}, heures=36, maintenant=NOW)
    assert meta == {"ok": True, "erreurs": [], "requetes": 3, "matchs": 1}
    assert faux_curl["connexions"] == [{"adresse": "wss://swarm-2.vbet.fr",
                                        "headers": {"Origin": "https://www.vbet.fr"}, "timeout": 40}]
    assert faux_curl["impersonate"] == "chrome"
    premier = faux_curl["envoyes"][0]
    assert premier["command"] == "request_session"
    assert premier["params"] == {"site_id": 277, "language": "fra", "source": 42}
    assert faux_curl["fermes"] == ["ws", "session"]
    assert lignes and {l["bookmaker"] for l in lignes} == {"vbet"}
    assert {l["source"] for l in lignes} == {"Vbet"}
    assert {l["match_id"] for l in lignes} == {"vbet|77"}


def test_olybet_garde_son_adresse_et_son_site(faux_curl):
    lignes, meta = olybet.collecter({"football"}, heures=36, maintenant=NOW)
    assert faux_curl["connexions"][0]["adresse"] == "wss://eu-swarm-reverse.betconstruct.com/"
    assert faux_curl["connexions"][0]["headers"] == {"Origin": "https://sports.olybet.fr"}
    assert faux_curl["envoyes"][0]["params"]["site_id"] == 18769041
    assert lignes == [] and meta["ok"] is True


def test_basket_plusieurs_lignes_par_match_sans_chemin():
    client = Faux([BASKET, BASKET_MARCHES])
    lignes, meta = vbet.collecter({"basket"}, heures=36, client=client, maintenant=NOW)
    assert meta["ok"] and meta["matchs"] == 1
    assert sorted({l["ligne"] for l in lignes if l["marche"] == "HANDICAP" and l["issue"] == "DOM"}) == [-6.5, -4.5]
    assert sorted({l["ligne"] for l in lignes if l["marche"] == "TOTAL"}) == [160.5, 164.5]
    assert next(l["cote"] for l in lignes if l["marche"] == "TOTAL" and l["ligne"] == 164.5
                and l["issue"] == "PLUS") == 2.05
    # règlement de Vbet (lu le 30/11) : au basket, la prolongation compte sauf mention ; OlyBet reste hors comparaison
    assert {l["periode"] for l in lignes} == {"MATCH"}
    assert pulsescore.REGLE_PAR_DEFAUT[("vbet", "hockey")] == "TEMPS_REG"
    # format des pages de match vbet.fr non relevé : pas de chemin, alors qu'OlyBet en a un
    assert {l["lien"] for l in lignes} == {None}
    oly, _ = olybet.collecter({"basket"}, heures=36, client=Faux([BASKET, BASKET_MARCHES]), maintenant=NOW)
    assert {l["lien"] for l in oly} == {"/sportsbook/pre-match/match/Basketball/France/30/77"}
    demandes = [p for c, p in client.params if c == "get" and "market" in p.get("what", {})]
    assert {"MatchHandicap", "MatchTotal"} <= set(demandes[0]["where"]["market"]["type"]["@in"])


def test_football_meme_traduction_qu_olybet():
    def sans_nom(l):
        return {k: v for k, v in l.items() if k not in ("bookmaker", "source", "match_id", "cle_marche", "lien")}

    lignes, meta = vbet.collecter({"football"}, heures=36, client=Faux([FIXTURE["liste"], FIXTURE["marches"]]),
                                  maintenant=NOW)
    oly, _ = olybet.collecter({"football"}, heures=36, client=Faux([FIXTURE["liste"], FIXTURE["marches"]]),
                              maintenant=NOW)
    assert meta["ok"] and lignes
    assert [sans_nom(l) for l in lignes] == [sans_nom(l) for l in oly]
    assert {l["cle_marche"].split("|")[0] for l in lignes} == {"vbet"}
    dom = next(l for l in lignes if l["marche"] == "RESULTAT_1N2" and l["issue"] == "DOM" and l["periode"] == "MATCH")
    assert dom["cote"] == 1.17 and dom["match_id"] == "vbet|501"


def test_marche_inconnu_note_sous_vbet():
    inconnus.vider()
    marches = {"code": 0, "data": {"data": {"game": {"77": {"id": 77, "market": {
        "9": {"id": 9, "type": "Inconnu", "name": "Vainqueur du 3e quart", "event": {}}}}}}}}
    vbet.collecter({"basket"}, heures=36, client=Faux([BASKET, marches]), maintenant=NOW)
    assert inconnus.vider() == {"vbet": {"Vainqueur du #e quart": 1}}


def test_echeance_propre_au_lecteur(monkeypatch):
    """Lu en parallèle d'OlyBet : Vbet suit sa propre échéance, jamais celle d'OlyBet."""
    monkeypatch.setattr(olybet, "_echeance", Echeance(0))
    monkeypatch.setattr(vbet, "_echeance", None)
    lignes, meta = vbet.collecter({"basket"}, heures=36, client=Faux([BASKET, BASKET_MARCHES]), maintenant=NOW)
    assert lignes and meta["erreurs"] == []
    monkeypatch.setattr(vbet, "_echeance", Echeance(0))
    lignes, meta = vbet.collecter({"basket"}, heures=36, client=Faux([BASKET, BASKET_MARCHES]), maintenant=NOW)
    assert lignes == [] and meta["erreurs"] == ["budget"]


def test_mode_source(monkeypatch):
    monkeypatch.delenv("SOURCE_VBET", raising=False)
    assert vbet.mode_source() == "direct" == vbet.mode()
    for valeur, attendu in (("off", "off"), (" OFF ", "off"), ("direct", "direct"), ("shadow", "direct")):
        monkeypatch.setenv("SOURCE_VBET", valeur)
        assert vbet.mode_source() == attendu == vbet.mode()


def test_enregistre_comme_olybet():
    s, o = registre.source("vbet"), registre.source("olybet")
    assert (s.role, s.budget_s, s.memoire, s.sports_test, s.dans_controle) == (
        o.role, o.budget_s, o.memoire, o.sports_test, o.dans_controle)
    assert s.module is vbet
    assert pulsescore.NOMS["vbet"] == "Vbet"
    assert derive.ETAPES["vbet"] == "vbet" and derive.NOMS["vbet"] == "Vbet"
    assert derive.FIGEES_MIN["vbet"] == derive.FIGEES_MIN["olybet"]


@pytest.mark.parametrize("sport", ["football", "basket", "curling"])
def test_lien_page_d_accueil(sport):
    pari = {"bookmaker": "Vbet", "match_id": "vbet|77", "sport": sport, "statut": "en_cours"}
    assert lien_info(pari) == ("https://www.vbet.fr", True)
    # un chemin relevé ailleurs n'est pas inventé en page de match
    assert lien_info({**pari, "lien": "https://www.olybet.fr/sportsbook/pre-match/match/Soccer/France/1/77"}) == (
        "https://www.vbet.fr", True)


def test_controle_prix_cote_vbet():
    base = {"sport": "football", "marche": "RESULTAT_1N2", "issue": "DOM", "periode": "MATCH",
            "debut": "2026-10-18T20:00:00Z", "domicile": "Sporting CP", "exterieur": "Academico Viseu"}
    lignes = [{**base, "match_id": "vbet|1", "cote": 1.17, "bookmaker": "vbet", "source": "Vbet"}]
    refs = [{**base, "match_id": "pmu|1", "cote": 1.20, "bookmaker": "pmu", "source": "PMU"},
            {**base, "match_id": "pin|1", "cote": 2.00, "source": "pinnacle"}]
    rapport = vbet.controle_prix(lignes, refs)
    assert rapport["examines"] == 2
    assert [(a["source"], a["cote_vbet"]) for a in rapport["aberrants"]] == [("Pinnacle", 1.17)]
    assert lignes[0]["cote"] == 1.17


def _cycle_sans_reseau(monkeypatch, vbet_collecter):
    from scripts import cycle
    for nom in ("pmu_direct", "winamax_direct", "unibet_direct", "betclic_direct", "netbet_direct", "olybet_direct"):
        monkeypatch.setattr(getattr(cycle, nom), "collecter", lambda *a, **k: ([], dict(VIDE)))
    monkeypatch.setattr(cycle.vbet_direct, "collecter", vbet_collecter)
    for variable in ("SOURCE_OLYBET", "SOURCE_NETBET", "SOURCE_VBET"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setattr(cycle.pinnacle, "collecter", lambda: [{
        "sport": "football", "debut": "2026-10-18T20:00:00Z", "source": "pinnacle",
        "domicile": "Sporting CP", "exterieur": "Academico Viseu", "cote": 1.20,
        "marche": "RESULTAT_1N2", "periode": "MATCH", "issue": "DOM", "match_id": "pin|1"}])
    monkeypatch.setattr(cycle.polymarket, "collecter", lambda *a: [])
    monkeypatch.setattr("cotes.pipeline.collecte.harmoniser_pinnacle", lambda x: x)
    return cycle


def test_cycle_ajoute_vbet_par_defaut(monkeypatch):
    appels = []

    def lire(sports, heures, **options):
        appels.append((set(sports), heures, options))
        return ([{"bookmaker": "vbet", "source": "Vbet", "sport": "football", "match_id": "vbet|1",
                  "domicile": "Sporting CP", "exterieur": "Academico Viseu", "debut": "2026-10-18T20:00:00Z",
                  "marche": "RESULTAT_1N2", "periode": "MATCH", "issue": "DOM", "cote": 1.18}],
                {"ok": True, "erreurs": [], "requetes": 2, "matchs": 1})

    cycle = _cycle_sans_reseau(monkeypatch, lire)
    journal = {"etapes": {}}
    _, _, lignes = cycle.collecter_prematch("complet", NOW, journal)
    assert appels == [({"football"}, 36, {})]
    assert journal["vbet_source"] == "direct"
    assert [l["bookmaker"] for l in lignes if l["bookmaker"] == "vbet"] == ["vbet"]
    assert journal["vbet_controle"]["examines"] == 1 and journal["vbet_controle"]["aberrants"] == []
    assert journal["vbet_controle"]["comparaisons"][0]["cote_vbet"] == 1.18
    assert journal["etapes"]["vbet"]["ok"] is True
    assert journal["olybet_source"] == "direct" and "olybet_controle" in journal


def test_cycle_sans_vbet_si_off(monkeypatch):
    def interdit(*a, **k):
        raise AssertionError("Vbet coupé : aucune lecture")

    cycle = _cycle_sans_reseau(monkeypatch, interdit)
    monkeypatch.setenv("SOURCE_VBET", "off")
    journal = {"etapes": {}}
    _, _, lignes = cycle.collecter_prematch("complet", NOW, journal)
    assert journal["vbet_source"] == "off"
    assert "vbet" not in journal["etapes"] and "vbet_controle" not in journal
    assert not any(l.get("bookmaker") == "vbet" for l in lignes)


def test_vbet_sans_paris_mais_dans_les_milieux():
    """Vbet sert aux surebets et aux milieux d'Euria, pas aux paris : les stratégies figées n'ont pas été mesurées
    avec lui (cotes/comparaison.py › SANS_PARIS)."""
    from cotes import comparaison, euria
    from cotes import surebets as SB
    maintenant = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    iso = maintenant.isoformat(timespec="seconds")
    base = {"sport": "football", "ligue": "Ligue 1", "domicile": "Lyon", "exterieur": "Lille", "match_id": "vbet|1",
            "debut": "2026-11-30T20:00:00+00:00", "collecte": iso, "marche": "TOTAL", "periode": "MATCH",
            "libelle": "Total", "lien": None}
    vb = [{**base, "source": "Vbet", "bookmaker": "vbet", "ligne": 2.5, "issue": "PLUS", "cote": 1.95}]
    ref = {"Pinnacle": {"vbet|1": {("TOTAL", "MATCH", 2.5, "PLUS"): {"match_id": 9, "inverse": False,
                                                                     "proba_juste": 0.55, "collecte": iso}}}}
    assert comparaison.comparer(vb, {"Pinnacle": []}, index=ref) == []
    autre = [{**vb[0], "source": "Betclic", "bookmaker": "betclic"}]
    assert len(comparaison.comparer(autre, {"Pinnacle": []}, index=ref)) == 1     # même cote ailleurs : un pari
    familles, _, _ = SB.candidates(vb, ref, maintenant)
    assert [j["bookmaker"] for js in familles.values() for j in js.get("PLUS", [])] == ["Vbet"]
    assert "Vbet" in comparaison.SANS_PARIS and euria.NON_JOUES == SB.NON_JOUES == {"Vbet"}
    # pas de compte chez Vbet : jamais dans un surebet ni une conversion de freebet
    assert all(not js.get("PLUS") for js in SB.sans_non_joues(familles).values())
