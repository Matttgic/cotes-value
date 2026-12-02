"""Betfair Exchange : lecture des réponses réelles du 08/11/2026 (FC Koln v Leverkusen, IP finlandaise).

betfair_catalogue.json : réponse ``byevent`` (catalogue, sans prix), raccourcie. betfair_bymarket.json : réponse
``bymarket`` réduite au meilleur prix de chaque côté, valeurs inchangées.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cotes.direct import betfair as bf

ICI = Path(__file__).parent / "fixtures"
CATALOGUE = json.loads((ICI / "betfair_catalogue.json").read_text())
PRIX = json.loads((ICI / "betfair_bymarket.json").read_text())
AVANT = datetime(2026, 11, 8, 13, 35, tzinfo=timezone.utc)
RECHERCHE = {"attachments": {"events": {"36241102": {"eventId": 36241102, "name": "FC Koln v Leverkusen",
                                                     "competitionId": 59}},
                             "competitions": {"59": {"competitionId": 59, "name": "German Bundesliga"}}}}
MARQUE = "corps-interdit"


class Rep:
    def __init__(self, code, doc=None, text=MARQUE):
        self.status_code, self._doc, self.text = code, doc, text

    def json(self):
        if self._doc is None:
            raise ValueError
        return self._doc


class Session:
    """Répond selon l'adresse ; garde chaque appel (méthode, adresse, paramètres)."""

    def __init__(self, reponses):
        self.reponses, self.appels = reponses, []

    def request(self, methode, url, params=None, json=None, timeout=None, headers=None):
        self.appels.append((methode, url, dict(params or {})))
        for cle, rep in self.reponses.items():
            if url.endswith(cle):
                return rep(params) if callable(rep) else rep
        return Rep(404)


def _prix_demandes(params):
    """Comme Betfair : seulement les marchés demandés (``marketIds``)."""
    ids = set(params["marketIds"].split(","))
    doc = json.loads(json.dumps(PRIX))
    for et in doc["eventTypes"]:
        for ev in et["eventNodes"]:
            ev["marketNodes"] = [m for m in ev["marketNodes"] if str(m["marketId"]) in ids]
    return Rep(200, doc)


def _session():
    return Session({"/search": Rep(200, RECHERCHE), "/byevent": Rep(200, CATALOGUE), "/bymarket": _prix_demandes})


def _tous_lus():
    """Catalogue de chaque sport lu à l'instant : aucun relu au cycle."""
    return {sp: __import__("time").monotonic() for sp in bf.SPORTS.values()}


def _collecter(session, cache=None, maintenant=AVANT, **kw):
    return bf.collecter({"football"}, session=session, maintenant=maintenant, pause=(0, 0),
                        environ={"SOURCE_BETFAIR": "direct"}, catalogue={} if cache is None else cache, **kw)


def test_regles_des_types_de_marche():
    assert bf.regle("MATCH_ODDS", "football") == ("RESULTAT_1N2", "MATCH", None)
    assert bf.regle("OVER_UNDER_25", "football") == ("TOTAL", "MATCH", 2.5)
    assert bf.regle("FIRST_HALF_GOALS_15", "football") == ("TOTAL", "MT1", 1.5)
    assert bf.regle("TEAM_B_OVER_UNDER_05", "football") == ("TOTAL_EXT", "MATCH", 0.5)
    for ignore in ("OVER_UNDER_25_CARDS", "OVER_UNDER_85_CORNR", "TO_SCORE", "DOUBLE_CHANCE", "CORRECT_SCORE2"):
        assert bf.regle(ignore, "football") is None
    assert bf.regle("MATCH_ODDS", "tennis") == ("VAINQUEUR", "MATCH", None)
    assert bf.regle("OVER_UNDER_25", "tennis") is None


def test_mode_par_defaut_selon_la_machine():
    assert bf.mode({}) == "off"                                  # GitHub Actions : IP américaine, refusée
    assert bf.mode({"SERVEUR_DIRECT": "oui"}) == "direct"
    assert bf.mode({"SERVEUR_DIRECT": "oui", "SOURCE_BETFAIR": "shadow"}) == "shadow"
    assert bf.mode({"SOURCE_BETFAIR": "nimporte"}) == "off"
    lignes, info = bf.collecter(environ={})
    assert lignes == [] and info["mode"] == "off" and info["requetes"] == 0


def test_catalogue_garde_les_marches_lus():
    marches = bf.marches_du_catalogue(CATALOGUE, "football", AVANT, 36)
    noms = {m["id"] for m in marches}
    assert "1.264536998" in noms and "1.264537047" in noms      # Match Odds, Asian Handicap
    assert "1.264537000" not in noms                            # double chance : recalculée depuis le 1N2
    assert all(m["debut"] == datetime(2026, 11, 8, 14, 30, tzinfo=timezone.utc) for m in marches)
    assert bf.marches_du_catalogue(CATALOGUE, "football", datetime(2026, 11, 8, 14, 31, tzinfo=timezone.utc), 36) == []


def test_lignes_brutes_resultat_et_handicap():
    lignes = bf.lignes_brutes(PRIX, "football", AVANT, ligues={"36241102": "German Bundesliga"})
    koln = next(l for l in lignes if l["marche"] == "RESULTAT_1N2" and l["periode"] == "MATCH" and l["issue"] == "DOM")
    assert koln["domicile"] == "FC Koln" and koln["exterieur"] == "Leverkusen" and koln["ligue"] == "German Bundesliga"
    assert koln["achat"] == [{"price": 4.6, "liquidity": 845.93}] and koln["vente"] == [{"price": 4.7, "liquidity": 674.79}]
    assert koln["match_id"] == "betfair|36241102" and koln["source"] == "Betfair"
    assert {l["issue"] for l in lignes if l["marche"] == "RESULTAT_1N2" and l["periode"] == "MT1"} == {"DOM", "NUL", "EXT"}
    assert not [l for l in lignes if l["marche"] == "DOUBLE_CHANCE"]
    # handicap asiatique : la ligne est celle du domicile, pour les deux issues
    h = {(l["issue"], l["ligne"]): l for l in lignes if l["marche"] == "HANDICAP"}
    assert h[("DOM", -0.5)]["achat"][0]["price"] == 4.6 and h[("EXT", -0.5)]["achat"][0]["price"] == 1.27
    assert h[("DOM", 0.75)]["vente"][0]["price"] == 1.95 and h[("EXT", 0.75)]["vente"][0]["price"] == 2.09
    assert h[("DOM", -4.0)]["vente"] == [] and h[("EXT", -4.0)]["achat"] == []     # carnet d'un seul côté
    totaux = {(l["periode"], l["ligne"], l["issue"]) for l in lignes if l["marche"] == "TOTAL"}
    assert totaux == {("MATCH", 2.5, "PLUS"), ("MATCH", 2.5, "MOINS"), ("MT1", 1.5, "PLUS"), ("MT1", 1.5, "MOINS")}
    assert {l["issue"] for l in lignes if l["marche"] == "BOTH_TEAMS_TO_SCORE"} == {"YES", "NO"}
    assert {l["issue"] for l in lignes if l["marche"] == "DRAW_NO_BET"} == {"DOM", "EXT"}


def test_marche_en_direct_ou_suspendu_ignore():
    doc = json.loads(json.dumps(PRIX))
    ms = doc["eventTypes"][0]["eventNodes"][0]["marketNodes"]
    ms[3]["state"]["inplay"] = True                             # Match Odds
    ms[0]["state"]["status"] = "SUSPENDED"                      # Half Time
    lignes = bf.lignes_brutes(doc, "football", AVANT)
    assert not [l for l in lignes if l["marche"] == "RESULTAT_1N2"]
    assert bf.lignes_brutes(PRIX, "football", datetime(2026, 11, 8, 14, 30, tzinfo=timezone.utc)) == []


def test_issues_score_exact_mi_temps_fin_et_goal_lines():
    assert bf._issue("CORRECT_SCORE", "2 - 1", "A", "B") == "2-1"
    assert bf._issue("CORRECT_SCORE", "Any Other Home Win", "A", "B") is None
    assert bf._issue("HALF_TIME_FULL_TIME", "FC Koln/Draw", "FC Koln", "Leverkusen") == "DOM/NUL"
    assert bf._issue("DRAW_NO_BET", "The Draw", "A", "B") is None
    doc = {"eventTypes": [{"eventNodes": [{"eventId": 1, "event": {"eventName": "A v B"}, "marketNodes": [{
        "marketId": "1.2", "state": {"status": "OPEN", "inplay": False},
        "description": {"marketType": "ALT_TOTAL_GOALS", "bettingType": "ASIAN_HANDICAP_DOUBLE_LINE",
                        "marketTime": "2026-11-08T14:30:00.000Z"},
        "runners": [{"handicap": h, "description": {"runnerName": n},
                     "exchange": {"availableToBack": [{"price": 1.9, "size": 10}],
                                  "availableToLay": [{"price": 1.95, "size": 10}]}}
                    for h in (2.25, 2.5) for n in ("Under", "Over")]}]}]}]}
    lignes = bf.lignes_brutes(doc, "football", AVANT)
    assert {(l["ligne"], l["issue"]) for l in lignes} == {(2.25, "MOINS"), (2.25, "PLUS")}   # 2.5 : déjà en O/U 2.5


def test_collecter_cote_juste_et_cache_du_catalogue():
    s, cache = _session(), {}
    lignes, info = _collecter(s, cache)
    # deux appels de prix : le Match Odds (prioritaire) d'abord, puis le reste
    assert info["ok"] and info["erreurs"] == [] and info["requetes"] == 4 and info["matchs"] == 1
    assert [a[1].rsplit("/", 1)[1] for a in s.appels] == ["search", "byevent", "bymarket", "bymarket"]
    assert all(a[2]["_ak"] == bf.AK_CONNUE for a in s.appels)
    un_n_deux = [l for l in lignes if l["marche"] == "RESULTAT_1N2" and l["periode"] == "MATCH"]
    # milieu back/lay ; somme 0,9996 < 1, donc pas renormalisée (reference_echange ne gonfle jamais)
    assert len(un_n_deux) == 3 and 0.99 < sum(l["proba_juste"] for l in un_n_deux) <= 1
    koln = next(l for l in un_n_deux if l["issue"] == "DOM")
    assert abs(koln["proba_juste"] - (1 / 4.6 + 1 / 4.7) / 2) < 1e-6
    assert all(l["source"] == "Betfair" for l in lignes)
    assert {l["marche"] for l in lignes if l["marche"] == "DOUBLE_CHANCE"}      # recalculée depuis le 1N2
    assert not [l for l in lignes if l["marche"] == "HANDICAP" and l["ligne"] == -4.0]   # carnet incomplet
    # cycle suivant : catalogue gardé, seuls les prix sont relus
    s2 = _session()
    _collecter(s2, cache)
    assert [a[1].rsplit("/", 1)[1] for a in s2.appels] == ["bymarket", "bymarket"]


def test_403_coupe_la_lecture_sans_journaliser_le_corps():
    s = Session({"/search": Rep(403, text="<title>Restricted</title>")})
    lignes, info = _collecter(s)
    assert lignes == [] and not info["ok"] and info["erreurs"] == ["HTTP 403"] and info["requetes"] == 1
    assert MARQUE not in json.dumps(info) and "Restricted" not in json.dumps(info)


def test_401_relit_la_cle_dans_la_page():
    def recherche(params):
        return Rep(200, RECHERCHE) if params["_ak"] == "NouvelleCle12345" else Rep(401)
    s = Session({"/search": recherche, "/exchange/plus/": Rep(200, text='x.js?_ak=NouvelleCle12345"'),
                 "/byevent": Rep(200, CATALOGUE), "/bymarket": Rep(200, PRIX)})
    lignes, info = _collecter(s)
    assert info["ok"] and lignes
    assert s.appels[-1][2]["_ak"] == "NouvelleCle12345"


def test_evenements_trouves_secours():
    assert bf.evenements_trouves(RECHERCHE) == ["36241102"]
    assert bf.evenements_trouves({"results": [{"values": [{"key": {"eventId": 36241102}},
                                                          {"key": {"eventId": "36267103"}}]}]}) == ["36241102", "36267103"]
    assert bf.evenements_trouves(None) == []


def test_cycle_betfair_eteint_hors_serveur(monkeypatch):
    from scripts import cycle
    monkeypatch.delenv("SOURCE_BETFAIR", raising=False)
    monkeypatch.delenv("SERVEUR_DIRECT", raising=False)
    journal = {"etapes": {}}
    assert cycle.appliquer_betfair({"football"}, 36, AVANT, journal) == []
    assert journal["etapes"]["betfair"]["desactive"] is True and journal["betfair"]["mode"] == "off"


def test_cycle_betfair_direct_et_shadow(monkeypatch):
    from scripts import cycle
    lu = [{"marche": "RESULTAT_1N2", "issue": "DOM", "proba_juste": 0.2}]
    monkeypatch.setattr(bf, "collecter", lambda *a, **k: (lu, {"ok": True, "requetes": 1, "erreurs": [],
                                                              "matchs": 1, "mode": bf.mode()}))
    monkeypatch.setenv("SOURCE_BETFAIR", "direct")
    journal = {"etapes": {}}
    assert cycle.appliquer_betfair({"football"}, 36, AVANT, journal) == lu
    assert journal["betfair"]["lignes"] == 1 and journal["betfair"]["ok"] is True
    monkeypatch.setenv("SOURCE_BETFAIR", "shadow")
    journal = {"etapes": {}}
    assert cycle.appliquer_betfair({"football"}, 36, AVANT, journal) == []
    assert journal["etapes"]["betfair"]["shadow"] is True


def test_cycle_betfair_lance_au_depart_et_hors_controle():
    import inspect
    from scripts import cycle
    src = inspect.getsource(cycle.collecter)          # étape collecte depuis E3.5 (cotes/pipeline/collecte.py)
    assert src.index("futur_bf = pool_mb.submit(appliquer_betfair") < src.index("collecter_prematch(mode")
    assert 'references["Betfair"] = bf_lignes' in src
    # association et contrôle dans l'étape analyse depuis E3.3 (cotes/pipeline/analyse.py), après la collecte
    analyse = inspect.getsource(cycle.analyser)
    main = inspect.getsource(cycle.pipeline_cycle.executer)   # enchaînement de main() depuis E6.1
    assert main.index("collecter(ctx)") < main.index("analyser(ctx")
    assert "comparaison.indexer" in analyse
    # pas dans le contrôle de conformité (liste du registre des sources depuis E2.2)
    assert "not in registre_sources.hors_controle()" in analyse
    assert "Betfair" in cycle.registre_sources.hors_controle()


RELAIS = {"BETFAIR_RELAIS_URL": "https://x.supabase.co/functions/v1/betfair-relais", "BETFAIR_RELAIS_SECRET": "s"}


def test_relais_configure_rend_betfair_actif_partout():
    assert bf.relais({}) is None
    assert bf.relais({**RELAIS, "BETFAIR_RELAIS_URL": "http://x"}) is None             # https exigé
    assert bf.relais({**RELAIS, "BETFAIR_RELAIS_SECRET": " "}) is None
    assert bf.relais(RELAIS) == (RELAIS["BETFAIR_RELAIS_URL"], "s", "eu-west-1")
    assert bf.relais({**RELAIS, "BETFAIR_RELAIS_REGION": "eu-north-1"})[2] == "eu-north-1"
    assert bf.mode(RELAIS) == "direct" and bf.mode({**RELAIS, "SOURCE_BETFAIR": "off"}) == "off"
    assert isinstance(bf._session(RELAIS), bf.SessionRelais)


class Poste:
    def __init__(self, code, doc):
        self.code, self.doc, self.appels = code, doc, []

    def post(self, url, json=None, headers=None, timeout=None):
        self.appels.append((url, json, headers))
        return Rep(self.code, self.doc)


def test_session_relais_transmet_l_appel_et_rend_la_reponse_de_betfair():
    poste = Poste(200, {"status": 200, "corps": '{"a": 1}'})
    s = bf.SessionRelais(RELAIS["BETFAIR_RELAIS_URL"], "s", "eu-west-1", session=poste)
    r = s.request("POST", bf.RECHERCHE, params={"_ak": "k"}, json={"q": 1})
    assert r.status_code == 200 and r.json() == {"a": 1}
    url, corps, entetes = poste.appels[0]
    assert url == RELAIS["BETFAIR_RELAIS_URL"]
    assert corps == {"methode": "POST", "url": bf.RECHERCHE, "params": {"_ak": "k"}, "corps": {"q": 1}}
    assert entetes["x-secret"] == "s" and entetes["x-region"] == "eu-west-1"
    assert bf.SessionRelais("u", "s", "r", session=Poste(200, {"status": 403, "corps": "x"})).request(
        "GET", bf.PAGE).status_code == 403                                          # refus de Betfair, tel quel


def test_relais_refuse_coupe_la_lecture_et_le_dit():
    s = bf.SessionRelais("u", "s", "r", session=Poste(401, None))
    client = bf.Client(s, pause=(0, 0))
    assert client.appel("GET", bf.LECTURE + "/bymarket") is None
    assert client.bloque and client.erreurs == ["relais HTTP 401"] and client.requetes == 1
    assert client.appel("GET", bf.LECTURE + "/bymarket") is None and client.requetes == 1


def test_trop_de_marches_redecoupe_et_retient_la_taille():
    trop = Rep(400, None, text='{"detail":{"ExchangeReadOnlyException":{"errorCode":"TOO_MUCH_DATA"}}}')
    tailles = []

    def prix(params):
        n = len(params["marketIds"].split(","))
        tailles.append(n)
        return trop if n > 10 else Rep(200, PRIX)

    session = Session({"/search": Rep(200, RECHERCHE), "/byevent": Rep(200, CATALOGUE), "/bymarket": prix})
    cache = {}
    marches = [{"id": f"1.{i}", "debut": AVANT + timedelta(hours=1), "sport": "football"} for i in range(25)]
    cache.update(lus=_tous_lus(), heures=36, marches=marches, ligues={})
    lignes, info = bf.collecter(session=session, maintenant=AVANT, environ={"SOURCE_BETFAIR": "direct"},
                                catalogue=cache, pause=(0, 0))
    assert tailles[:3] == [25, 20, 10] and cache["taille_prix"] == 10
    assert "TOO_MUCH_DATA" not in info["erreurs"] and not any(e.startswith("HTTP") for e in info["erreurs"])
    assert [n for n in tailles if n <= 10] == [10, 10, 5]                  # 25 marchés : 10 + 10 + 5


def test_marches_prioritaires_lus_d_abord_pour_tous_les_matchs():
    marches = bf.marches_du_catalogue(CATALOGUE, "football", AVANT, 36)
    prio = {m["id"]: m["prio"] for m in marches}
    assert prio["1.264536998"] == 0 and prio["1.264537047"] == 1          # Match Odds, puis Asian Handicap
    demandes = []

    def prix(params):
        demandes.append(params["marketIds"].split(","))
        return Rep(200, PRIX)

    session = Session({"/bymarket": prix})
    t0 = AVANT + timedelta(hours=1)
    cache = {"lus": _tous_lus(), "heures": 36, "ligues": {}, "taille_prix": 2,
             "marches": [{"id": "1.proche-ah", "debut": t0, "sport": "football", "prio": 1},
                         {"id": "1.proche-1n2", "debut": t0, "sport": "football", "prio": 0},
                         {"id": "1.loin-combi", "debut": t0 + timedelta(hours=9), "sport": "football", "prio": 0},
                         {"id": "1.set", "debut": t0 + timedelta(hours=2), "sport": "tennis", "prio": 0}]}
    bf.collecter(None, session=session, maintenant=AVANT, pause=(0, 0), environ={"SOURCE_BETFAIR": "direct"},
                 catalogue=cache)
    assert demandes == [["1.proche-1n2", "1.loin-combi"], ["1.set"], ["1.proche-ah"]]


def test_appels_plafonnes_par_cycle_catalogue_compris(monkeypatch):
    monkeypatch.setattr(bf, "APPELS_MAX", 3)
    s = _session()
    _collecter(s)                                                          # catalogue relu : 2 appels, reste 1
    assert [a[1].rsplit("/", 1)[1] for a in s.appels] == ["search", "byevent", "bymarket"]
    session = Session({"/bymarket": Rep(200, PRIX)})
    t0 = AVANT + timedelta(hours=1)
    cache = {"lus": _tous_lus(), "heures": 36, "ligues": {}, "taille_prix": 1,
             "marches": [{"id": f"1.{s}{i}", "debut": t0, "sport": s, "prio": 0}
                         for s in ("football", "tennis") for i in range(3)]}
    bf.collecter(None, session=session, maintenant=AVANT, pause=(0, 0), environ={"SOURCE_BETFAIR": "direct"},
                 catalogue=cache)
    assert len(session.appels) == 3                                         # 30 par sport avant


def test_catalogue_garde_sur_disque_d_un_processus_a_l_autre(monkeypatch, tmp_path):
    monkeypatch.setenv("MEMOIRE_CHEMIN", str(tmp_path))
    monkeypatch.setattr(bf, "_catalogue", {})
    env = {"SOURCE_BETFAIR": "direct"}
    s = _session()
    bf.collecter({"football"}, session=s, maintenant=AVANT, pause=(0, 0), environ=env)
    assert [a[1].rsplit("/", 1)[1] for a in s.appels] == ["search", "byevent", "bymarket", "bymarket"]
    assert (tmp_path / "betfair_catalogue.json.gz").exists()
    monkeypatch.setattr(bf, "_catalogue", {})                               # cycle suivant : nouveau processus
    s2 = _session()
    lignes, info = bf.collecter({"football"}, session=s2, maintenant=AVANT, pause=(0, 0), environ=env)
    assert [a[1].rsplit("/", 1)[1] for a in s2.appels] == ["bymarket", "bymarket"] and lignes and info["ok"]
    # plus vieux que CATALOGUE_S : servi, mais à relire ; plus vieux que CATALOGUE_GARDE_MAX_S : jeté
    plus_tard = datetime.now(timezone.utc) + timedelta(seconds=bf.CATALOGUE_S + 1)
    t = __import__("time").monotonic()
    assert t - bf.catalogue_garde(plus_tard)["lus"]["football"] >= bf.CATALOGUE_S
    assert bf.catalogue_garde(plus_tard + timedelta(seconds=bf.CATALOGUE_GARDE_MAX_S)) == {}
    garde = bf.catalogue_garde()
    assert garde["heures"] == 36 and list(garde["lus"]) == ["football"] and garde["marches"]


def test_catalogue_garde_absent_ou_illisible(monkeypatch, tmp_path):
    monkeypatch.delenv("MEMOIRE_CHEMIN", raising=False)
    assert bf.catalogue_garde() == {}
    bf.garder_catalogue({"marches": [{"id": "1", "debut": AVANT, "sport": "football"}], "lus": {"football": 0.0},
                     "heures": 36})                                     # hors serveur : rien écrit
    monkeypatch.setenv("MEMOIRE_CHEMIN", str(tmp_path))
    (tmp_path / "betfair_catalogue.json.gz").write_bytes(b"pas du gzip")
    assert bf.catalogue_garde() == {}


def test_catalogue_lu_en_partie_relu_au_cycle_suivant():
    appels = []

    def catalogue(params):
        appels.append(1)
        return Rep(200, CATALOGUE) if len(appels) == 1 else Rep(404)

    s = Session({"/search": Rep(200, {"attachments": {"events": {str(i): {"eventId": i} for i in range(11)}}}),
                 "/byevent": catalogue, "/bymarket": _prix_demandes})
    cache = {}
    lignes, _ = _collecter(s, cache)
    assert lignes                                                          # servi à ce cycle
    s2 = _session()
    _collecter(s2, cache)
    assert [a[1].rsplit("/", 1)[1] for a in s2.appels][:2] == ["search", "byevent"]


def test_un_seul_sport_relu_par_cycle_le_plus_ancien_d_abord():
    s, cache = _session(), {}
    bf.collecter(None, session=s, maintenant=AVANT, pause=(0, 0), environ={"SOURCE_BETFAIR": "direct"}, catalogue=cache)
    recherches = [a for a in s.appels if a[1].endswith("/search")]
    assert len(recherches) == 1 and list(cache["lus"]) == ["football"]          # jamais lu : dans l'ordre de SPORTS
    s2 = _session()
    bf.collecter(None, session=s2, maintenant=AVANT, pause=(0, 0), environ={"SOURCE_BETFAIR": "direct"},
                 catalogue=cache)
    assert list(cache["lus"]) == ["football", "basket"]                        # football gardé, basket lu
    assert {m["sport"] for m in cache["marches"]} == {"football", "basket"}


def test_autres_sports_vainqueur_ou_1n2_du_temps_reglementaire():
    assert bf.regle("MATCH_ODDS", "hockey") == ("VAINQUEUR", "MATCH", None)
    assert bf.regle("OVER_UNDER_25", "basket") is None
    assert bf._equipes("Boston Celtics @ Miami Heat") == ("Miami Heat", "Boston Celtics")
    assert bf._equipes("Lyon v Paris") == ("Lyon", "Paris")

    def doc(nom, coureurs):
        return {"eventTypes": [{"eventNodes": [{"eventId": 9, "event": {"eventName": nom},
                "marketNodes": [{"marketId": "1.9", "state": {"status": "OPEN", "inplay": False},
                                 "description": {"marketType": "MATCH_ODDS", "marketName": "Match Odds",
                                                 "marketTime": "2026-11-08T18:00:00.000Z"},
                                 "runners": [{"description": {"runnerName": c}, "state": {"status": "ACTIVE"},
                                              "exchange": {"availableToBack": [{"price": 2.0, "size": 10}],
                                                           "availableToLay": [{"price": 2.1, "size": 10}]}}
                                             for c in coureurs]}]}]}]}
    trois = bf.lignes_brutes(doc("Rouen v Grenoble", ["Rouen", "Grenoble", "The Draw"]), "hockey", AVANT)
    assert {(l["marche"], l["periode"], l["issue"]) for l in trois} == {
        ("RESULTAT_1N2", "TEMPS_REG", "DOM"), ("RESULTAT_1N2", "TEMPS_REG", "EXT"), ("RESULTAT_1N2", "TEMPS_REG", "NUL")}
    deux = bf.lignes_brutes(doc("Boston Celtics @ Miami Heat", ["Boston Celtics", "Miami Heat"]), "basket", AVANT)
    assert {(l["marche"], l["periode"], l["issue"], l["domicile"]) for l in deux} == {
        ("VAINQUEUR", "MATCH", "DOM", "Miami Heat"), ("VAINQUEUR", "MATCH", "EXT", "Miami Heat")}


def test_types_non_lus_des_autres_sports_releves():
    from cotes import inconnus
    inconnus.vider()
    cat = {"eventTypes": [{"eventNodes": [{"marketNodes": [
        {"marketId": "1.1", "description": {"marketType": "MATCH_ODDS", "marketName": "Match Odds",
                                            "marketTime": "2026-11-08T18:00:00.000Z"}},
        {"marketId": "1.2", "description": {"marketType": "TOTAL_POINTS", "marketName": "Total Points",
                                            "marketTime": "2026-11-08T18:00:00.000Z"}}]}]}]}
    marches = bf.marches_du_catalogue(cat, "basket", AVANT, 36)
    assert [m["id"] for m in marches] == ["1.1"] and marches[0]["prio"] == 0
    assert inconnus.vider() == {"betfair": {"basket | TOTAL_POINTS | Total Points": 1}}
    bf.marches_du_catalogue(cat, "football", AVANT, 36)                       # football : rien de relevé
    assert inconnus.vider() == {}


def test_basket_handicaps_et_totaux_de_points_toutes_les_lignes():
    from cotes import inconnus
    assert bf.regle("HANDICAP", "basket") == ("HANDICAP", "MATCH", None)
    assert bf.regle("COMBINED_TOTAL", "basket") == ("TOTAL", "MATCH", None)
    assert bf.regle("HANDICAP", "hockey") is None                             # rien relevé : pas ajouté

    def marche(id_, type_, nom, coureurs):
        return {"marketId": id_, "state": {"status": "OPEN", "inplay": False},
                "description": {"marketType": type_, "marketName": nom, "bettingType": "ASIAN_HANDICAP_DOUBLE_LINE",
                                "marketTime": "2026-11-08T18:00:00.000Z"},
                "runners": [{"handicap": h, "description": {"runnerName": n}, "state": {"status": "ACTIVE"},
                             "exchange": {"availableToBack": [{"price": 1.9, "size": 10}],
                                          "availableToLay": [{"price": 1.95, "size": 10}]}} for n, h in coureurs]}
    doc = {"eventTypes": [{"eventNodes": [{"eventId": 9, "event": {"eventName": "Boston Celtics @ Miami Heat"},
           "marketNodes": [
               marche("1.1", "HANDICAP", "Handicap", [("Miami Heat", -4.5), ("Boston Celtics", 4.5),
                                                      ("Miami Heat", -5.5), ("Boston Celtics", 5.5)]),
               marche("1.2", "COMBINED_TOTAL", "Total Points", [("Over", 220.5), ("Under", 220.5),
                                                                ("Over", 221.5), ("Under", 221.5)])]}]}]}
    lignes = bf.lignes_brutes(doc, "basket", AVANT)
    assert {(l["issue"], l["ligne"]) for l in lignes if l["marche"] == "HANDICAP"} == {
        ("DOM", -4.5), ("EXT", -4.5), ("DOM", -5.5), ("EXT", -5.5)}               # ligne du domicile (Miami)
    assert {(l["issue"], l["ligne"]) for l in lignes if l["marche"] == "TOTAL"} == {
        ("PLUS", 220.5), ("MOINS", 220.5), ("PLUS", 221.5), ("MOINS", 221.5)}     # x.5 gardés hors football
    assert {l["periode"] for l in lignes} == {"MATCH"}
    # format inattendu (aucune ligne par issue) : rien d'inventé, relevé
    inconnus.vider()
    for r in doc["eventTypes"][0]["eventNodes"][0]["marketNodes"][1]["runners"]:
        r["handicap"] = 0
    lignes = bf.lignes_brutes(doc, "basket", AVANT)
    assert not [l for l in lignes if l["marche"] == "TOTAL"]
    assert inconnus.vider() == {"betfair": {"basket | COMBINED_TOTAL | sans ligne": 1}}
