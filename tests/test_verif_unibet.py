"""Revérification Unibet juste avant l'envoi Pushover (cotes/alertes/verif_unibet.py, 06/12/2026)."""
import json
from datetime import datetime, timedelta, timezone

from cotes.alertes import verif_unibet as V
from scripts import envoyer_notifications as E

NOW = datetime(2026, 12, 6, 11, 0, tzinfo=timezone.utc)
LIEN = "https://www.unibet.fr/paris-football/serbie/d1-serbie/3404318/mladost-lucani-vs-fk-zemun"
ENV = {"PUSHOVER_APP_TOKEN": "tok", "PUSHOVER_USER_KEY": "user", "PUSHOVER_STRATEGIES": "base_uniques"}


def _issue(desc, prix, **kw):
    return {"description": desc, "price": prix, "hidden": False, "suspended": False, **kw}


def page(nul="3,10", plus25="1,90", ident=3404318, **kw_nul):
    """Page de match réduite : 1 N 2 et Plus / Moins 2.5, au format de « serverApp-state »."""
    ev = {"id": ident, "opponentA": {"label": "Mladost Lucani"}, "opponentB": {"label": "FK Zemun"},
          "parsedStart": "2026-12-06T14:00:00.000Z", "groupedMarkets": [
              {"markets": [{"id": 1, "description": "1 N 2", "period": "90 Mins", "style": "WIN_DRAW_WIN",
                            "outcomes": [_issue("Mladost Lucani", "1,78"), _issue("N", nul, **kw_nul),
                                         _issue("FK Zemun", "3,65")]}]},
              {"markets": [{"id": 2, "description": "Plus / Moins 2.5 But(s)", "period": "90 Mins",
                            "style": "PROPOSITION",
                            "outcomes": [_issue("Plus 2.5", plus25), _issue("Moins 2.5", "1,62")]}]}]}
    etat = {"EventsDetail": {"marketFilters": [], "events": [ev]}}
    return 200, f'<html><script id="serverApp-state" type="application/json">{json.dumps(etat)}</script></html>'


GONE = (410, '<html><script id="serverApp-state" type="application/json">{"EventsDetail":{"events":[]}}</script>')


def pari(**kw):
    return {"id": "p1", "bookmaker": "Unibet", "match_id": "unibet-fr|3404318", "sport": "football",
            "marche": "RESULTAT_1N2", "periode": "MATCH", "ligne": None, "issue": "NUL", "joueur": None,
            "cote": 3.2, "lien": LIEN, **kw}


def alerte(**kw):
    return {"id": "a" * 64, "strategies": ["base_uniques"], "labels": ["Base · paris uniques"], "bookmaker": "Unibet", "sport": "football",
            "match_id": "unibet-fr|3404318", "pari_id": "p1", "match": "Mladost Lucani – FK Zemun",
            "pari": "Match nul", "cote": 3.2, "cote_juste": 2.9, "cote_min": 2.958, "ecart": 0.1034, "mise_kelly": 6.0,
            "lien": LIEN, "debut": (NOW + timedelta(hours=3)).isoformat(), **kw}


def lecteur(*reponses):
    lus = []

    def lire(url):
        lus.append(url)
        r = reponses[min(len(lus), len(reponses)) - 1]
        if isinstance(r, Exception):
            raise r
        return r
    return lire, lus


def test_traduction_identique_a_la_collecte():
    lignes = V.lignes_evenement(V.evenements_page(*page())[0], "football", NOW.isoformat())
    cles = {(l["marche"], l["periode"], l["ligne"], l["issue"]): l["cote"] for l in lignes}
    assert cles[("RESULTAT_1N2", "MATCH", None, "NUL")] == 3.1
    assert cles[("TOTAL", "MATCH", 2.5, "PLUS")] == 1.9
    assert all(l["match_id"] == "unibet-fr|3404318" for l in lignes)


def test_match_retire_retenu():
    lire, lus = lecteur(GONE)
    envoyer, retenues = V.filtrer([alerte()], [pari()], NOW, lire)
    assert envoyer == [] and retenues[0]["motif"] == "match retiré" and lus == [LIEN]


def test_cote_sous_le_minimum_retenue():
    lire, _ = lecteur(page(nul="2,90"))
    envoyer, retenues = V.filtrer([alerte()], [pari()], NOW, lire)
    assert envoyer == [] and retenues[0]["motif"] == "cote baissée" and retenues[0]["cote_relue"] == 2.9


def test_cote_retiree_ou_suspendue_retenue():
    for p in (page(suspended=True), page(nul=None)):
        lire, _ = lecteur(p)
        envoyer, retenues = V.filtrer([alerte()], [pari()], NOW, lire)
        assert envoyer == [] and retenues[0]["motif"] == "cote retirée"


def test_cote_relue_envoyee_avec_ecart_et_mise_recalcules():
    lire, _ = lecteur(page(nul="3,05"))
    envoyer, retenues = V.filtrer([alerte()], [pari()], NOW, lire)
    a = envoyer[0]
    assert retenues == [] and a["cote"] == 3.05 and a["cote_alerte"] == 3.2
    assert a["ecart"] == round(3.05 / 2.9 - 1, 4) and a["mise_kelly"] < 6.0
    lire, _ = lecteur(page(nul="3,20"))                  # cote inchangée : alerte intacte
    assert V.filtrer([alerte()], [pari()], NOW, lire)[0] == [alerte()]


def test_dans_le_doute_l_alerte_part_telle_quelle():
    for rep in (ConnectionError("réseau"), (403, "bloqué"), (200, "<html>page sans état</html>")):
        lire, _ = lecteur(rep)
        assert V.filtrer([alerte()], [pari()], NOW, lire) == ([alerte()], [])
    lire, lus = lecteur(GONE)                         # lien de repli, pari introuvable : aucune lecture
    assert V.filtrer([alerte(lien_repli=True)], [pari()], NOW, lire) == ([alerte(lien_repli=True)], [])
    assert V.filtrer([alerte()], [], NOW, lire) == ([alerte()], []) and lus == []


def test_autres_alertes_intactes_et_page_lue_une_fois():
    winamax = {"id": "w", "bookmaker": "Winamax", "match_id": "winamax|1", "cote": 2.0}
    surebet = {"id": "s", "type": "surebet", "match_id": "unibet-fr|3404318"}
    deux = [alerte(cote_min=3.15), alerte(id="b" * 64, pari_id="p2", pari="Plus de 2,5 buts", cote=1.9, cote_min=1.8)]
    paris = [pari(), pari(id="p2", marche="TOTAL", ligne=2.5, issue="PLUS", cote=1.9)]
    lire, lus = lecteur(page())
    envoyer, retenues = V.filtrer([winamax, *deux, surebet], paris, NOW, lire)
    assert [a["id"] for a in envoyer] == ["w", "b" * 64, "s"] and retenues[0]["id"] == "a" * 64
    assert lus == [LIEN]


def test_plafond_de_pages():
    alertes = [alerte(id=str(i) * 64, lien=f"{LIEN}?{i}") for i in range(V.MAX_PAGES + 2)]
    lire, lus = lecteur(GONE)
    envoyer, retenues = V.filtrer(alertes, [pari()], NOW, lire)
    assert len(lus) == V.MAX_PAGES and len(retenues) == V.MAX_PAGES and len(envoyer) == 2


def test_cycle_pushover_n_envoie_ni_ne_note_l_alerte_retenue(tmp_path, monkeypatch):
    (tmp_path / "paris.json").write_text(json.dumps([pari()]))
    postees = []
    monkeypatch.setattr(E, "poster_pushover", lambda al, env=None, ouvrir=None, horloge=None, **k:
                        postees.extend(al) or {"envoyees": [a["id"] for a in al], "echecs": 0, "erreurs": [],
                                               "actif": True})
    vraie = V.filtrer
    monkeypatch.setattr(V, "filtrer", lambda al, paris, maintenant=None: vraie(al, paris, maintenant,
                                                                               lecteur(GONE)[0]))
    bilan = E.pushover(tmp_path, {"alertes": [alerte()]}, ENV)
    assert postees == [] and bilan["retenues_unibet"][0]["motif"] == "match retiré"
    envoyes = json.loads((tmp_path / E.PUSHOVER_ENVOYES).read_text())
    assert "a" * 64 not in envoyes
