"""Unibet.fr via l'API LVS : fixtures, aucun appel réseau, jeton jamais journalisé."""
import json
from datetime import datetime, timezone

from cotes.direct import unibet

MAINTENANT = datetime(2026, 10, 18, 12, tzinfo=timezone.utc)
JETON = "JETON-TEST-NE-PAS-LOGUER"
HTML = (
    '<html><script id="serverApp-state">'
    + json.dumps({"HsToken": {"hsToken": JETON}, "Ept": {"ept": [
        {"code": "FOOT", "id": 240}, {"code": "FORM", "id": 1300},
    ]}})
    + "</script></html>"
)


class Reponse:
    def __init__(self, status=200, data=None, headers=None, text="SECRET_CORPS"):
        self.status_code = status
        self._data = data if data is not None else {}
        self.headers = headers or {}
        self.text = text

    def json(self):
        if isinstance(self._data, Exception):
            raise self._data
        return self._data


class Page:
    def __init__(self, html=HTML, status=200):
        self.html = html
        self.status = status
        self.urls = []

    def get(self, url, timeout=30, headers=None):
        self.urls.append(url)
        return Reponse(self.status, text=self.html)


class Session:
    def __init__(self, plan):
        self.plan = list(plan)
        self.urls = []
        self.jetons = []

    def get(self, url, timeout=30, headers=None):
        self.urls.append(url)
        self.jetons.append((headers or {}).get("X-LVS-HSToken"))
        statut, data, entetes = self.plan.pop(0)
        return Reponse(statut, data, entetes)


def _event(cle, home, away, start, pdesc="Ligue 1", etype="G"):
    return cle, {
        "a": home, "b": away, "start": start, "pdesc": pdesc, "eType": etype,
        "desc": f"{home} vs {away}", "path": {"League": pdesc, "Category": "France", "Sport": "Football"},
    }


def _issue(cle, parent, desc, prix, pos=1):
    return cle, {"parent": parent, "desc": desc, "price": prix, "pos": pos}


def test_fixture_traduit_les_marches_compares_et_renouvelle_le_jeton(monkeypatch):
    monkeypatch.setattr(unibet, "MARCHES", {"football": ((1, 100), (994001025, 100))})
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    e, ev = _event("e1", "Angers", "Marseille", "2610182000")
    hors, hors_ev = _event("e9", "Lyon", "Nice", "2610200500")
    boost, boost_ev = _event("e8", "Lens", "Lille", "2610181800", pdesc="Cotes Boostées L1")
    page = {
        e: ev, hors: hors_ev, boost: boost_ev,
        "e7": {"a": "Vainqueur", "b": None, "eType": "R", "start": "2610182000", "desc": "Vainqueur"},
        "m1": {"parent": e, "desc": "1 N 2", "style": "WIN_DRAW_WIN", "period": "90 Mins", "markettypeId": 1},
        "m9": {"parent": e, "desc": "Nombre de corners", "style": "TWO_OUTCOME_LONG", "period": "90 Mins"},
        **dict([
            _issue("o1", "m1", "Angers", "2,10", 1),
            _issue("o2", "m1", "N", "3,40", 2),
            _issue("o3", "m1", "Marseille", "3,20", 3),
            _issue("o4", "m9", "Plus 9,5", "1,80", 1),
            _issue("o5", "m9", "Moins 9,5", "1,90", 2),
        ]),
    }
    totaux = {
        e: ev,
        "m2": {"parent": e, "desc": "Plus / Moins 2.5 But(s)", "style": "PROPOSITION",
               "period": "90 Mins", "markettypeId": 994001025},
        **dict([
            _issue("o6", "m2", "Plus 2,5", "1,85", 1),
            _issue("o7", "m2", "Moins 2,5", "1,95", 2),
        ]),
    }
    session = Session([
        (200, {"items": page, "numberOfEvents": 1}, {"X-Lvs-Hstoken": "JETON-RENOUVELE"}),
        (200, {"items": totaux, "numberOfEvents": 1}, {}),
    ])
    lignes, meta = unibet.collecter(
        {"football"}, 36, session=session, page=Page(), pause=(0, 0), maintenant=MAINTENANT)
    assert meta["ok"] and meta["matchs"] == 1
    assert session.jetons == [JETON, "JETON-RENOUVELE"]
    assert JETON not in json.dumps(meta) and "JETON-RENOUVELE" not in json.dumps(meta)
    assert "SECRET_CORPS" not in json.dumps(meta)
    assert all(l["bookmaker"] == "unibet-fr" and l["source"] == "Unibet" for l in lignes)
    cles = {(l["domicile"], l["marche"], l["issue"], l["ligne"], l["cote"]) for l in lignes}
    assert ("Angers", "RESULTAT_1N2", "DOM", None, 2.1) in cles
    assert ("Angers", "RESULTAT_1N2", "NUL", None, 3.4) in cles
    assert ("Angers", "TOTAL", "PLUS", 2.5, 1.85) in cles
    assert {l["lien"] for l in lignes} == {"/paris-football/france/ligue-1/1/angers-vs-marseille"}
    assert not any(l["domicile"] == "Lyon" or l["domicile"] == "Lens" for l in lignes)
    assert not any("corner" in (l.get("libelle") or "").lower() for l in lignes)
    assert "marketTypeId=1" in session.urls[0] and "periodId=100" in session.urls[0]
    assert "formule" not in "".join(session.urls)


def test_handicap_double_chance_et_mi_temps():
    home, away = "Angers", "Marseille"
    handicap = unibet.marche_depuis("m", {
        "desc": "Face à Face Handicap [-0,5]", "style": "TWO_OUTCOME_LONG", "period": "90 Mins",
        "outcomes": [
            {"desc": "Angers [-0,5]", "price": "1,90"},
            {"desc": "Marseille [+0,5]", "price": "1,90"},
        ],
    }, home, away)
    assert handicap["canonicalMarket"] == "ASIAN_HANDICAP"
    assert {s["canonicalOutcome"]: s["line"] for s in handicap["selections"]} == {"HOME": -0.5, "AWAY": 0.5}
    europeen = unibet.marche_depuis("m", {
        "desc": "1 N 2 Handicap [-1]", "style": "WIN_DRAW_WIN_HANDICAP", "period": "90 Mins",
        "outcomes": [
            {"desc": "Angers [-1]", "price": "3,10"},
            {"desc": "N [-1]", "price": "3,40"},
            {"desc": "Marseille [+1]", "price": "2,05"},
        ],
    }, home, away)
    assert europeen["canonicalMarket"] == "EUROPEAN_HANDICAP"
    assert {s["canonicalOutcome"] for s in europeen["selections"]} == {"HOME", "DRAW", "AWAY"}
    double = unibet.marche_depuis("m", {
        "desc": "Double Chance", "style": "THREE_TEAMS_PRESENT", "period": "90 Mins",
        "outcomes": [
            {"desc": "Angers / N", "price": "1,25"},
            {"desc": "N / Marseille", "price": "1,40"},
            {"desc": "Angers / Marseille", "price": "1,30"},
        ],
    }, home, away)
    assert {s["canonicalOutcome"] for s in double["selections"]} == {"HOME_DRAW", "DRAW_AWAY", "HOME_AWAY"}
    mt = unibet.marche_depuis("m", {
        "desc": "Mi-temps / Fin de match", "style": "HALF_TIME_FULL_TIME", "period": "90 Mins",
        "outcomes": [
            {"desc": "Angers - Angers", "price": "4,50"},
            {"desc": "N - Marseille", "price": "6,00"},
        ],
    }, home, away)
    assert mt["selections"][0]["rawName"] == "Angers/Angers"
    demi = unibet.marche_depuis("m", {
        "desc": "1 N 2", "style": "WIN_DRAW_WIN", "period": "1ère Mi-temps",
        "outcomes": [
            {"desc": "Angers", "price": "2,80"},
            {"desc": "N", "price": "2,10"},
            {"desc": "Marseille", "price": "3,00"},
        ],
    }, home, away)
    assert "1ère Mi-temps" in demi["rawName"]
    cache = unibet.marche_depuis("m", {
        "desc": "1 N 2", "style": "WIN_DRAW_WIN", "period": "90 Mins",
        "outcomes": [
            {"desc": "Angers", "price": "2,00", "flags": ["hidden"]},
            {"desc": "N", "price": "3,00", "flags": ["suspended"]},
            {"desc": "Marseille", "price": "3,00"},
        ],
    }, home, away)
    assert cache is None
    assert unibet.marche_depuis("m", {
        "desc": "Buteur", "style": "TWO_TEAMS_PRESENT", "period": "90 Mins",
        "outcomes": [{"desc": "Oui", "price": "1,50"}, {"desc": "Non", "price": "2,40"}],
    }, home, away) is None


def test_erreur_http_ne_journalise_pas_le_corps(monkeypatch):
    monkeypatch.setattr(unibet, "MARCHES", {"football": ((1, 100),)})
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    session = Session([(500, {"secret": JETON}, {})] * 3)
    lignes, meta = unibet.collecter(
        {"football"}, 36, session=session, page=Page(), pause=(0, 0), maintenant=MAINTENANT)
    assert lignes == [] and meta["ok"] is False
    assert meta["erreurs"] == ["HTTP 500"]
    assert JETON not in json.dumps(meta) and "SECRET" not in json.dumps(meta)


def test_sports_vides_ne_contactent_pas_le_reseau():
    class Boom:
        def get(self, *args, **kwargs):
            raise AssertionError("réseau")

    lignes, meta = unibet.collecter(set(), session=Boom(), page=Boom(), maintenant=MAINTENANT)
    assert lignes == [] and meta == {"ok": True, "erreurs": [], "requetes": 0, "matchs": 0}


def test_jeton_absent(monkeypatch):
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    lignes, meta = unibet.collecter(
        {"football"}, 36, session=Session([]), page=Page("<html></html>"), maintenant=MAINTENANT)
    assert lignes == [] and meta["ok"] is False and meta["erreurs"] == ["jeton absent"]


def _collecte(items, heures=36, echeance=None, radar=None, plan=None):
    if plan is None:
        plan = [(200, {"items": items, "numberOfEvents": 1}, {})]
    session = Session(plan)
    lignes, meta = unibet.collecter(
        {"football"}, heures, session=session, page=Page(), pause=(0, 0),
        maintenant=MAINTENANT, echeance=echeance, radar=radar)
    return session, lignes, meta


def test_horizon_court_garde_la_periode_principale(monkeypatch):
    monkeypatch.setattr(unibet, "MARCHES", {"football": ((1, 100), (1, 102), (605, 100))})
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    session, _, meta = _collecte({}, heures=6, plan=[(200, {"items": {}, "numberOfEvents": 0}, {})] * 3)
    assert meta["ok"] is False or meta["requetes"] == 2
    periodes = " ".join(session.urls)
    assert "periodId=102" not in periodes
    assert session.urls[0].count("marketTypeId=1") == 1
    assert any("marketTypeId=605" in u for u in session.urls)
    assert len(session.urls) == 2


def test_radar_ignore_un_sport_sans_match(monkeypatch):
    monkeypatch.setattr(unibet, "MARCHES", {"football": ((1, 100), (605, 100))})
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    e, ev = _event("e1", "Angers", "Marseille", "2610182000")
    session, lignes, _ = _collecte(
        {e: ev}, radar=[{"sport": "football", "domicile": "Nice", "exterieur": "Rennes",
                         "debut": "2026-10-18T20:00:00Z"}])
    assert len(session.urls) == 1 and "marketTypeId=605" not in session.urls[0]
    assert lignes == []
    vide, _, _ = _collecte({}, radar=[{"sport": "tennis", "domicile": "Sinner", "exterieur": "Alcaraz",
                                       "debut": "2026-10-18T20:00:00Z"}])
    assert vide.urls == []


def test_radar_poursuit_les_marches_du_match(monkeypatch):
    monkeypatch.setattr(unibet, "MARCHES", {"football": ((1, 100), (605, 100))})
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    e, ev = _event("e1", "Angers", "Marseille", "2610182000")
    session, _, _ = _collecte(
        {e: ev}, radar=[{"sport": "football", "domicile": "Angers", "exterieur": "Marseille",
                         "debut": "2026-10-18T20:00:00Z"}],
        plan=[(200, {"items": {e: ev}, "numberOfEvents": 1}, {})] * 2)
    assert len(session.urls) == 2
    assert "marketTypeId=605" in session.urls[1]


def test_budget_rend_les_cotes_deja_lues(monkeypatch):
    monkeypatch.setattr(unibet, "MARCHES", {"football": ((1, 100), (605, 100))})
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    e, ev = _event("e1", "Angers", "Marseille", "2610182000")
    offre = {
        e: ev,
        "m1": {"parent": e, "desc": "1 N 2", "style": "WIN_DRAW_WIN", "period": "90 Mins"},
        **dict([
            _issue("o1", "m1", "Angers", "2,10"),
            _issue("o2", "m1", "N", "3,40"),
            _issue("o3", "m1", "Marseille", "3,20"),
        ]),
    }

    class Budget:
        def __init__(self):
            self.n = 0

        def ok(self):
            return self.n < 1

        def reste(self):
            return 20.0 if self.ok() else 0.0      # 8 s sont gardées pour traduire (unibet.MARGE_FIN_S)

        def timeout(self, plafond):
            return 4

    budget = Budget()

    class UneSession(Session):
        def get(self, url, timeout=30, headers=None):
            budget.n += 1
            return super().get(url, timeout=timeout, headers=headers)

    session = UneSession([(200, {"items": offre, "numberOfEvents": 1}, {})] * 4)
    lignes, meta = unibet.collecter(
        {"football"}, 36, session=session, page=Page(), pause=(0, 0),
        maintenant=MAINTENANT, echeance=budget)
    assert len(session.urls) == 1
    assert meta["matchs"] == 1 and any(l["cote"] == 2.1 for l in lignes)
    assert "budget" in meta["erreurs"]
    assert JETON not in json.dumps(meta)




def test_total_d_equipe_dont_le_nom_porte_un_nombre():
    # 20/10/2026 : « PHI 76ers 112,5 » donnait la ligne 76, « HV71 1,5 » la ligne 71.
    def offre(desc, periode="Match"):
        return {"desc": desc, "period": periode, "outcomes": [
            {"desc": "Plus de", "price": "1.80"}, {"desc": "Moins de", "price": "1.95"}]}
    m = unibet.marche_depuis("m1", offre("Plus / Moins Point(s) - PHI 76ers 112,5 - Match"),
                             "PHI 76ers", "Boston Celtics")
    assert m["canonicalMarket"] == "HOME_OVER_UNDER" and {x["line"] for x in m["selections"]} == {112.5}
    m = unibet.marche_depuis("m2", offre("Plus / Moins But(s) - HV71 1,5 - Temps Réglementaire"),
                             "HV71", "Frolunda")
    assert m["canonicalMarket"] == "HOME_OVER_UNDER" and {x["line"] for x in m["selections"]} == {1.5}
    m = unibet.marche_depuis("m3", offre("Plus / Moins Point(s) - PHI 76ers 57,5 - 1ère Mi-temps"),
                             "Boston Celtics", "PHI 76ers")
    assert m["canonicalMarket"] == "AWAY_OVER_UNDER" and {x["line"] for x in m["selections"]} == {57.5}


def test_la_lecture_s_arrete_avant_la_fin_du_budget_pour_laisser_le_temps_de_traduire(monkeypatch):
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)

    class Budget:
        def ok(self):
            return True

        def reste(self):
            return unibet.MARGE_FIN_S + 2.0         # moins que la marge de fin des appels (3 s) une fois réduite

    session = Session([(200, {"items": {}, "numberOfEvents": 0}, {})] * 4)
    lignes, meta = unibet.collecter({"football"}, 36, session=session, page=Page(), pause=(0, 0),
                                    maintenant=MAINTENANT, echeance=Budget())
    assert session.urls == [] and "budget" in meta["erreurs"]


def test_accueil_refuse_une_fois_puis_accepte_ne_perd_pas_le_cycle(monkeypatch):
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)

    class PageCapricieuse(Page):
        def get(self, url, timeout=30, headers=None):
            self.urls.append(url)
            return Reponse(403 if len(self.urls) == 1 else 200, text=self.html)

    page = PageCapricieuse()
    session = Session([(200, {"items": {}, "numberOfEvents": 0}, {})] * 60)
    lignes, meta = unibet.collecter({"football"}, 36, session=session, page=page, pause=(0, 0),
                                    maintenant=MAINTENANT)
    assert len(page.urls) == 2 and not any("accueil" in e for e in meta["erreurs"])


def test_accueil_refuse_deux_fois_est_note_et_rend_la_memoire(monkeypatch):
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    page = Page(status=403)
    memoire = {"lignes": [{"match_id": "unibet-fr|1", "cote": 2.0}], "curseur": 3}
    lignes, meta = unibet.collecter({"football"}, 36, session=Session([]), page=page, pause=(0, 0),
                                    maintenant=MAINTENANT, reserve=memoire)
    assert len(page.urls) == 4 and meta["erreurs"] == ["accueil HTTP 403"] and meta["ok"] is False   # 2 pages × 2
    assert lignes == memoire["lignes"] and meta["reserve"] is memoire


def test_page_football_d_abord_accueil_en_secours(monkeypatch):
    """Sonde du 04/12/2026 : l'accueil refusé (403 DataDome), la page football donne le jeton et les sports."""
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)

    class AccueilRefuse(Page):
        def get(self, url, timeout=30, headers=None):
            self.urls.append(url)
            return Reponse(403 if url == unibet.ACCUEIL else 200, text=self.html)

    page = AccueilRefuse()
    session = Session([(200, {"items": {}, "numberOfEvents": 0}, {})] * 60)
    _, meta = unibet.collecter({"football"}, 36, session=session, page=page, pause=(0, 0), maintenant=MAINTENANT)
    assert page.urls == ["https://www.unibet.fr/sport/football"] and not any("accueil" in e for e in meta["erreurs"])

    class FootballSansJeton(Page):
        def get(self, url, timeout=30, headers=None):
            self.urls.append(url)
            return Reponse(200, text=self.html if url == unibet.ACCUEIL else "<html></html>")

    page = FootballSansJeton()
    _, meta = unibet.collecter({"football"}, 36, session=session, page=page, pause=(0, 0), maintenant=MAINTENANT)
    assert page.urls[:2] == list(unibet.PAGES_JETON) and not any("accueil" in e or "jeton" in e for e in meta["erreurs"])


def test_accueil_change_d_empreinte_quand_datadome_refuse(monkeypatch):
    """DataDome refuse Chrome sur l'accueil depuis le 8/11/2026 : on essaie les empreintes dans l'ordre."""
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    essayees = []

    def page(empreinte="safari"):
        essayees.append(empreinte)
        return Page(status=403) if empreinte == "safari" else Page()

    monkeypatch.setattr(unibet, "_page_chrome", page)
    session = Session([(200, {"items": {}, "numberOfEvents": 0}, {})] * 60)
    _, meta = unibet.collecter({"football"}, 36, session=session, pause=(0, 0), maintenant=MAINTENANT)
    assert essayees == ["safari", "firefox"] and not any("accueil" in e for e in meta["erreurs"])
    assert unibet.EMPREINTES[:2] == ("safari", "firefox") and "chrome" not in unibet.EMPREINTES[:2]


def test_accueil_refuse_sur_les_trois_empreintes_second_tour_apres_pause(monkeypatch):
    """Refus DataDome passager (101 cycles du 15 au 24/11/2026) : second tour Safari puis Firefox après 6 s."""
    pauses = []
    monkeypatch.setattr(unibet.time, "sleep", lambda s: pauses.append(s))
    essayees = []

    def page(empreinte="safari"):
        essayees.append(empreinte)
        return Page(status=403) if len(essayees) <= 3 else Page()

    monkeypatch.setattr(unibet, "_page_chrome", page)
    session = Session([(200, {"items": {}, "numberOfEvents": 0}, {})] * 60)
    _, meta = unibet.collecter({"football"}, 36, session=session, pause=(0, 0), maintenant=MAINTENANT)
    assert essayees == ["safari", "firefox", "chrome", "safari"] and not any("accueil" in e for e in meta["erreurs"])
    assert pauses[:3] == [1.0, 1.0, unibet.PAUSE_SECOND_TOUR_S]


def test_accueil_toujours_refuse_cinq_essais_puis_abandon(monkeypatch):
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    essayees = []

    def page(empreinte="safari"):
        essayees.append(empreinte)
        return Page(status=403)

    monkeypatch.setattr(unibet, "_page_chrome", page)
    _, meta = unibet.collecter({"football"}, 36, session=Session([]), pause=(0, 0), maintenant=MAINTENANT)
    assert essayees == ["safari", "firefox", "chrome", "safari", "firefox"]
    assert meta["erreurs"] == ["accueil HTTP 403"] and meta["ok"] is False


def test_budget_epuise_la_rotation_reprend_au_premier_filtre_non_lu(monkeypatch):
    """20/11/2026 : un cycle sur quatre s'arrêtait sur « budget » au milieu de la tranche ; le curseur avançait
    quand même de 20 et les filtres non lus attendaient un tour complet (~19 min) : leurs marchés sortaient de la
    fenêtre de 15 min et la dérive les voyait disparaître."""
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)

    class Budget:
        def __init__(self, n):
            self.n, self.limite = 0, n

        def ok(self):
            return self.n < self.limite

        def reste(self):
            return 20.0 if self.ok() else 0.0

        def timeout(self, plafond):
            return 4

    def cycle(limite, curseur):
        budget = Budget(limite)

        class UneSession(Session):
            def get(self, url, timeout=30, headers=None):
                budget.n += 1
                return super().get(url, timeout=timeout, headers=headers)

        session = UneSession([(200, {"items": {}, "numberOfEvents": 0}, {})] * 60)
        _, meta = unibet.collecter({"football"}, 36, session=session, page=Page(), pause=(0, 0),
                                   maintenant=MAINTENANT, echeance=budget, concurrence=1,
                                   reserve={"lignes": [], "curseur": curseur})
        return meta["reserve"]["curseur"], len(session.urls)

    n = len(unibet._filtres("football", 36)) - 1
    assert cycle(1 + 5, 4) == (9, 6)                          # marché principal + 5 secondaires lus sur 20
    k = min(unibet._SECONDAIRES_PAR_CYCLE, n)
    assert cycle(1000, 4) == ((4 + k) % n, 1 + k)


def test_le_tour_des_marches_secondaires_tient_dans_la_fenetre_de_15_minutes():
    """20/11/2026 : 7 props sur 20 places laissaient 13 secondaires par cycle, un tour en ~20 min (> 15 min)."""
    secondaires = sum(max(0, len(unibet._filtres(s, 36)) - 1) for s in set(unibet.SPORTS.values()))
    tours = -(-secondaires // unibet._SECONDAIRES_PAR_CYCLE)
    assert tours * 5 < 15                                     # cycles de ~5 min sous la fenêtre de 15 min


def test_le_curseur_suit_la_cle_du_filtre_quand_la_liste_change(monkeypatch):
    """Un sport absent de l'accueil un cycle décale la liste des secondaires : le curseur suit la clé du filtre."""
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    filtres = unibet._filtres("football", 36)[1:]
    cible = list((("football",) + tuple(filtres[5])))
    session = Session([(200, {"items": {}, "numberOfEvents": 0}, {})] * 80)
    _, meta = unibet.collecter({"football"}, 36, session=session, page=Page(), pause=(0, 0),
                               maintenant=MAINTENANT, concurrence=1,
                               reserve={"lignes": [], "curseur": 0, "curseur_cle": cible})
    n = len(filtres)
    k = min(unibet._SECONDAIRES_PAR_CYCLE, n)
    assert meta["rotation"] == {"secondaires": n, "depart": 5, "lances": k, "props": 0, "requetes": k}
    assert meta["reserve"]["curseur"] == (5 + k) % n
    assert meta["reserve"]["curseur_cle"] == list(("football",) + tuple(filtres[(5 + k) % n]))


def test_un_filtre_coupe_par_l_echeance_avant_la_fin_n_est_pas_compte_comme_lu():
    """20/11/2026, 13 h : des filtres lancés en fin de tranche s'arrêtaient sans lire une page et le curseur les
    passait ; 55 = 28 + 27, la même fin de tranche était coupée à chaque tour."""
    class Fin:
        def ok(self):
            return False

    client = unibet.Client(Session([]), Page(), (0, 0))
    assert unibet._lire_filtre(client, 1, "football", {"events": {}}, 100, 1, echeance=Fin()) is False
    assert "budget" in client.erreurs


def test_un_appel_refuse_faute_de_temps_ne_compte_pas_le_filtre_comme_lu():
    """Le client refuse un appel à moins de 3 s de l'échéance alors qu'elle est encore « ok » : filtre à relire."""
    class Presque:
        def ok(self):
            return True

        def reste(self):
            return unibet._MARGE_S - 1

    client = unibet.Client(Session([]), Page(), (0, 0), echeance=Presque())
    assert unibet._lire_filtre(client, 1, "football", {"events": {}}, 100, 1, echeance=Presque()) is False


class SessionSansFin(Session):
    """Chaque page rend 50 nouveaux matchs proches et une page suivante : le plafond de pages décide seul."""
    def __init__(self):
        super().__init__([])
        self.n = 0

    def get(self, url, timeout=30, headers=None):
        self.urls.append(url)
        items = {}
        for _ in range(50):
            self.n += 1
            cle, ev = _event(f"e{self.n}", f"A{self.n}", f"B{self.n}", "2026-10-18T14:00:00Z")
            items[cle] = ev
        return Reponse(200, {"items": items, "numberOfEvents": 10_000, "nextEventId": f"e{self.n + 1}"}, {})


def test_un_filtre_arrete_par_le_plafond_de_pages_compte_comme_lu(monkeypatch):
    """Un filtre qui atteint son plafond de pages rendait None : la rotation le croyait coupé par le budget."""
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    client = unibet.Client(SessionSansFin(), Page(), (0, 0))
    assert client.ouvrir()
    sac = {"events": {}, "markets": {}, "outcomes": {}}
    assert unibet._lire_filtre(client, 240, "football", sac, 605, 100, pages_max=3) is True
    assert len(sac["events"]) == 150


def test_les_marches_secondaires_s_arretent_a_leur_plafond_de_pages(monkeypatch):
    """21/11/2026 : 16 pages par secondaire foot, 6 filtres par cycle sur 28, un tour en ~24 min (> 15 min)."""
    monkeypatch.setattr(unibet.time, "sleep", lambda s: None)
    session = SessionSansFin()
    _, meta = unibet.collecter({"football"}, 36, session=session, page=Page(), pause=(0, 0),
                               maintenant=MAINTENANT, concurrence=1, reserve={"lignes": [], "curseur": 0})
    n = len(unibet._filtres("football", 36)) - 1
    k = min(unibet._SECONDAIRES_PAR_CYCLE, n)
    rotation = meta["rotation"]
    assert rotation["lances"] == k and rotation["requetes"] == k * unibet._PAGES_SECONDAIRES
    assert len(session.urls) == unibet._PAGES_MAX + k * unibet._PAGES_SECONDAIRES   # le principal garde 16 pages


def test_volley_sets_et_points_ne_se_melangent_pas():
    """« Plus / Moins Set(s) 3,5 » est un total de sets, pas de points (sinon faux milieu 3,5 sets / 129,5 points)."""
    from cotes.pulsescore import traduire
    home, away = "Cisterna", "Conegliano"
    points = unibet.marche_depuis("m1", {
        "desc": "Plus / Moins Point(s) 135,5", "style": "TWO_OUTCOME_LONG", "period": "Match",
        "outcomes": [{"desc": "Plus de 135,5", "price": "1,85"}, {"desc": "Moins de 135,5", "price": "1,85"}]},
        home, away)
    sets = unibet.marche_depuis("m2", {
        "desc": "Plus / Moins Set(s) 3,5", "style": "TWO_OUTCOME_LONG", "period": "Match",
        "outcomes": [{"desc": "Plus de 3,5", "price": "1,60"}, {"desc": "Moins de 3,5", "price": "2,20"}]},
        home, away)
    assert points["canonicalMarket"] == "OVER_UNDER" and sets["canonicalMarket"] == "TOTAL_SETS"
    ev = {"id": "e1", "home": home, "away": away, "start": "2026-11-23T10:00:00Z", "league": "Serie A",
          "markets": [points, sets]}
    lignes = traduire(ev, "unibet-fr", "volley", "2026-11-22T12:00:00+00:00")
    assert {(l["marche"], l["ligne"]) for l in lignes} == {("TOTAL", 135.5), ("SETS_TOTAL", 3.5)}


def test_volley_nfl_handball_lisent_totaux_et_handicaps():
    assert {(3046, 142), (994056013, 142), (3080, 142)} <= set(unibet.MARCHES["volley"])
    assert {(188, 119), (10091, 119)} <= set(unibet.MARCHES["football_americain"])
    assert {(3050, 1131), (994031010, 1131)} <= set(unibet.MARCHES["handball"])
    assert (3061, 1195) in unibet.MARCHES["basket"]
    basket = unibet.marche_depuis("m", {
        "desc": "Face à Face Handicap Points [+4,5]", "style": "TWO_OUTCOME_LONG", "period": "Match",
        "outcomes": [{"desc": "Cairns [+4,5]", "price": "1,85"}, {"desc": "SE Melbourne [-4,5]", "price": "1,90"}],
    }, "Cairns", "SE Melbourne")
    assert basket["canonicalMarket"] == "ASIAN_HANDICAP"
    assert {s["canonicalOutcome"]: s["line"] for s in basket["selections"]} == {"HOME": 4.5, "AWAY": -4.5}


def test_handicap_en_points_du_volley_separe_du_handicap_en_sets():
    """Pinnacle cote le handicap du volley en sets (±1,5) : un écart de points devient POINTS_HANDICAP."""
    from cotes.pulsescore import traduire
    points = unibet.marche_depuis("m", {
        "desc": "Face à Face Handicap Points", "style": "TWO_OUTCOME_LONG", "period": "Match",
        "outcomes": [{"desc": "A [+2,5]", "price": "1,90"}, {"desc": "B [-2,5]", "price": "1,85"}]}, "A", "B")
    ev = {"eventId": 1, "home": "A", "away": "B", "markets": [points]}
    lignes = traduire(ev, "unibet-fr", "volley", "2026-11-22T12:00:00+00:00")
    assert {(l["marche"], l["ligne"]) for l in lignes} == {("POINTS_HANDICAP", 2.5)}
    basket = traduire(ev, "unibet-fr", "basket", "2026-11-22T12:00:00+00:00")
    assert {l["marche"] for l in basket} == {"HANDICAP"}


def test_handicap_basket_sous_la_periode_temps_reglementaire_compte_la_prolongation():
    """« Face à Face Handicap Points » (période 1195 « Temps réglementaire ») est comparé au handicap match entier."""
    from cotes.pulsescore import periode_match
    assert periode_match("unibet-fr", "basket", "HANDICAP",
                         "Face à Face Handicap Points [-5,5] - Temps réglementaire", -5.5) == "MATCH"
    assert periode_match("unibet-fr", "basket", "HANDICAP_3", "1 N 2 Handicap [+10] - Temps réglementaire", 10) \
        == "TEMPS_REG"
