import pytest
import io
import json
from datetime import timedelta

from cotes.notifications import flux
from scripts.envoyer_notifications import transmettre
from tests.test_theodds import NOW, pari

from pathlib import Path

PIN2 = "base_pinnacle"
RACINE_SUPABASE = Path(__file__).resolve().parent.parent / "supabase/functions/cv-notifications"


def selection(**kw):
    return pari(detecte=(NOW-timedelta(minutes=3)).isoformat(), debut=(NOW+timedelta(hours=2)).isoformat(),
                reference="Pinnacle", pari="Paris Basketball vainqueur", **kw)


def test_flux_meme_prise_prix_et_plusieurs_strategies_sans_doublon():
    p=selection(); o=dict(p)
    b=flux([o,{**o,"reference":"Matchbook"}],[p],{"base_uniques":{id(p)},"base_pinnacle":{id(p)}},NOW)
    assert len(b['alertes'])==1
    a=b['alertes'][0]
    assert a['strategies']==['base_pinnacle','base_uniques']
    assert a['validations']['base_uniques']==p['detecte']
    assert a['sources']==['Matchbook','Pinnacle']        # deux références sur la même cote : mise × 2
    # Betfair (seulement observé) et une opportunité hors règle (écart < 3 %) ne comptent pas comme source
    b=flux([o,{**o,"reference":"Betfair"},{**o,"reference":"Polymarket","ecart":0.021}],[p],{"base_uniques":{id(p)}},NOW)
    assert b['alertes'][0]['sources']==['Pinnacle']
    assert not flux([{**o,'cote':2.01}],[p],{'base_uniques':{id(p)}},NOW)['alertes']
    assert not flux([o],[p],{'base_uniques':set()},NOW)['alertes']


def test_strategies_exclues_sans_alerte():
    p=selection(); o=dict(p)
    ids={"base_uniques":{id(p)},"base_pinnacle":{id(p)}}
    assert flux([o],[p],ids,NOW,exclues={"base_uniques"})['alertes'][0]['strategies']==['base_pinnacle']
    assert not flux([o],[p],ids,NOW,exclues={"base_uniques","base_pinnacle"})['alertes']


def test_flux_exclut_anciens_matches_commences_et_suspects():
    p=selection(); ids={'base_uniques':{id(p)}}
    for o in ({**p,'suspect':True},{**p,'debut':NOW.isoformat()}):
        assert not flux([o],[p],ids,NOW)['alertes']
    p['detecte']=(NOW-timedelta(minutes=16)).isoformat()
    assert not flux([p],[p],ids,NOW)['alertes']


def test_date_de_validation_reste_propre_a_chaque_strategie():
    p=selection(); q={**p,'id':'autre','detecte':NOW.isoformat(),'reference':'Betfair'}
    b=flux([p],[p,q],{'base_uniques':{id(p)},'base_polymarket':{id(q)}},NOW)['alertes'][0]
    assert b['validations']['base_uniques']==p['detecte']
    assert b['validations']['base_polymarket']==q['detecte']


def test_identite_github_et_aucun_secret_dans_le_diagnostic():
    appels=[]
    def ouvrir(req,timeout):
        appels.append(req)
        return io.BytesIO(json.dumps({'value':'jeton-secret'} if len(appels)==1 else
             {'ok':True,'sent':0,'devices':0,'subscription':'secret-interdit'}).encode())
    env={'ACTIONS_ID_TOKEN_REQUEST_URL':'https://example.test/token?x=1',
         'ACTIONS_ID_TOKEN_REQUEST_TOKEN':'identite-secrete'}
    r=transmettre({'alertes':[]},env,ouvrir)
    assert r=={'ok':True,'sent':0,'devices':0}
    assert 'audience=cotes-value-notifications' in appels[0].full_url
    assert appels[1].get_header('Authorization')=='Bearer jeton-secret'
    assert 'secret' not in json.dumps(r)
    assert not transmettre({},env={})['ok']


def prise_pin2(**kw):
    base = dict(detecte=(NOW-timedelta(minutes=3)).isoformat(), debut=(NOW+timedelta(hours=2)).isoformat(),
                reference="Pinnacle", pari="Galatasaray SK -7,5", cote=1.93, cote_juste=1.835, cote_reference=1.80,
                ecart=.0516, bookmaker="Betclic", marche="HANDICAP")
    return pari(**{**base, **kw})


def test_alerte_porte_edge_cotes_ligue_et_cote_min():
    p = prise_pin2()
    a = flux([dict(p)], [p], {PIN2: {id(p)}}, NOW)["alertes"][0]
    assert (a["ecart"], a["cote_juste"], a["cote_pinnacle"], a["ligue"]) == (.0516, 1.835, 1.80, "Euroligue")
    assert a["cote_min"] == round(1.835 * 1.04, 3) and a["marche"] == "HANDICAP" and a["selection"] == "Galatasaray SK -7,5"
    bas = prise_pin2(cote_juste=1.20)
    assert flux([dict(bas)], [bas], {PIN2: {id(bas)}}, NOW)["alertes"][0]["cote_min"] == 1.30      # plancher


def test_meme_prise_vue_par_deux_references_garde_les_valeurs_de_pinnacle():
    p = prise_pin2()
    poly = {**p, "reference": "Polymarket", "cote_juste": 1.70, "cote_reference": None}
    for ordre in ([dict(p), poly], [poly, dict(p)]):
        a = flux(ordre, [p], {PIN2: {id(p)}}, NOW)["alertes"][0]
        assert a["cote_juste"] == 1.835 and a["cote_pinnacle"] == 1.80


def test_valeurs_de_la_reference_qui_a_decide_le_pari_pas_de_la_derniere_lue():
    # Audit du 02/12/2026 : pari Matchbook à 8 %, puis Betfair à 2,1 % sur la même cote PMU (tri par écart décroissant).
    # football : Matchbook seul reste joué (basket observé seul depuis le 08/12/2026)
    p = {**selection(bookmaker="PMU", ecart=0.08, cote_juste=1.85, sport="football"), "reference": "Matchbook"}
    bf = {**p, "reference": "Betfair", "ecart": 0.021, "cote_juste": 1.96}
    a = flux([dict(p), bf], [p], {"base_uniques": {id(p)}}, NOW)["alertes"][0]
    assert a["ecart"] == 0.08 and a["cote_juste"] == 1.85 and a["sources"] == ["Matchbook"]
    # sans référence décideuse parmi les lues : Pinnacle, puis le plus grand écart
    pin = {**p, "reference": "Pinnacle", "ecart": 0.05, "cote_juste": 1.90}
    poly = {**p, "reference": "Polymarket", "ecart": 0.07, "cote_juste": 1.87}
    q = {**p, "reference": "Smarkets"}
    for ordre in ([poly, pin], [pin, poly]):
        assert flux(ordre, [q], {"base_uniques": {id(q)}}, NOW)["alertes"][0]["cote_juste"] == 1.90


@pytest.mark.regle_betclic
def test_regle_de_jeu_reverifiee_a_l_envoi_sur_le_prix_du_moment():
    maintenant = NOW.replace(month=12, day=2)
    def prise(**kw):
        return pari(**{"detecte": (maintenant-timedelta(minutes=2)).isoformat(), "debut": (maintenant+timedelta(hours=2)).isoformat(),
                       "reference": "Pinnacle", "pari": "Paris Basketball vainqueur", "bookmaker": "PMU", "ecart": 0.06, **kw})
    p = prise()
    assert flux([dict(p)], [p], {"base_uniques": {id(p)}}, maintenant)["alertes"]
    # le pari a été décidé à 6 %, mais l'écart du moment est retombé à 3 % : plus d'alerte
    assert not flux([{**p, "ecart": 0.03}], [p], {"base_uniques": {id(p)}}, maintenant)["alertes"]
    # Betclic sous 10 %, Winamax d'une seule source, référence observée : pas d'alerte
    for kw in ({"bookmaker": "Betclic"}, {"bookmaker": "Winamax"}):
        q = prise(**kw)
        assert not flux([dict(q)], [q], {"base_uniques": {id(q)}}, maintenant)["alertes"]
    w = prise(bookmaker="Winamax")
    deux = [dict(w), {**w, "reference": "Matchbook"}]
    assert flux(deux, [w], {"base_uniques": {id(w)}}, maintenant)["alertes"]
    assert not flux([dict(w), {**w, "reference": "Betfair"}], [w], {"base_uniques": {id(w)}}, maintenant)["alertes"]


def test_alerte_porte_equipes_sport_et_lien():
    # Winamax repris le 01/12/2026 et joué à 2 sources : alerte de décembre, vue par Pinnacle et Matchbook.
    dec = NOW.replace(month=12, day=2)
    p = prise_pin2(match_id="winamax|68932762", bookmaker="Winamax", lien="/paris-sportifs/match/68932762",
                   detecte=(dec-timedelta(minutes=3)).isoformat(), debut=(dec+timedelta(hours=2)).isoformat())
    a = flux([dict(p), {**p, "reference": "Matchbook"}], [p], {PIN2: {id(p)}}, dec)["alertes"][0]
    assert a["lien"] == "https://www.winamax.fr/paris-sportifs/match/68932762"
    assert a["domicile"] == p["domicile"] and a["exterieur"] == p["exterieur"] and a["sport"] == p["sport"]


def test_liens_par_bookmaker():
    """Formats vérifiés le 25/10/2026 sur de vrais matchs (titre de la page = les deux équipes)."""
    from cotes.liens import completer_liens, lien_info, lien_match
    base = {"domicile": "Paris SG", "exterieur": "Lyon", "sport": "football", "ligue": "Ligue 1"}
    # identifiant seul : Winamax, PMU (redirige vers la page du match), NetBet
    assert lien_match({**base, "bookmaker": "Winamax", "match_id": "winamax|73265464"}) == \
        "https://www.winamax.fr/paris-sportifs/match/73265464"
    assert lien_match({**base, "bookmaker": "PMU", "match_id": "pmu|1027973885",
                       "lien": "/sport/ancien/1027973885"}) == "https://www.pmu.fr/sport/event/1027973885"
    assert lien_match({**base, "bookmaker": "NetBet", "match_id": "netbet|12230833"}) == \
        "https://www.netbet.fr/evenement/12230833"
    # Betclic : chemin relevé par la collecte, sinon construit (le site ne lit que -m<id>)
    assert lien_match({**base, "bookmaker": "Betclic", "match_id": "betclic|1249813184126976",
                       "lien": "/football-sfootball/espagne-laliga-c7/barcelone-real-madrid-m1249813184126976"}) == \
        "https://www.betclic.fr/football-sfootball/espagne-laliga-c7/barcelone-real-madrid-m1249813184126976"
    assert lien_info({**base, "bookmaker": "Betclic", "match_id": "betclic|1244", "sport": "hockey"}) == \
        ("https://www.betclic.fr/hockey-sur-glace-sice_hockey/ligue-1-c1/paris-sg-lyon-m1244", False)
    # Unibet et OlyBet : seul le chemin relevé par la collecte est exact ; sinon page du sport, annoncée
    assert lien_info({**base, "bookmaker": "Unibet", "match_id": "unibet-fr|3388199",
                      "lien": "/paris-football/france/ligue-1-mcdonalds/3388199/paris-sg-vs-lyon"}) == \
        ("https://www.unibet.fr/paris-football/france/ligue-1-mcdonalds/3388199/paris-sg-vs-lyon", False)
    assert lien_info({**base, "bookmaker": "Unibet", "match_id": "unibet-fr|1", "sport": "hockey"}) == \
        ("https://www.unibet.fr/paris-hockey-sur-glace", True)
    assert lien_info({**base, "bookmaker": "Unibet", "match_id": "unibet-fr|1", "sport": "curling"}) == \
        ("https://www.unibet.fr/paris-tous-sports", True)
    assert lien_info({**base, "bookmaker": "OlyBet", "match_id": "olybet|31196570", "sport": "basket",
                      "lien": "/sportsbook/pre-match/match/Basketball/North%20America/756/31196570"}) == \
        ("https://www.olybet.fr/sportsbook/pre-match/match/Basketball/North%20America/756/31196570", False)
    assert lien_info({**base, "bookmaker": "OlyBet", "match_id": "olybet|31111875"}) == \
        ("https://www.olybet.fr/sportsbook/pre-match/match/Soccer", True)
    # jamais de recherche Google ; un chemin relevé pour un autre match n'est pas pris
    assert "google" not in lien_match({**base, "bookmaker": "Unibet", "match_id": "unibet-fr|1",
                                       "lien": "https://www.google.com/search?q=site%3Awww.unibet.fr+PSG"})
    assert lien_info({**base, "bookmaker": "Unibet", "match_id": "unibet-fr|1", "lien": "/paris-football/a/b/999/x"})[1]
    assert lien_match({"bookmaker": "Inconnu", "lien": "/x"}) is None
    lien_match({**base, "bookmaker": "Unibet", "match_id": "unibet-fr|1", "lien": "/é/1"}).encode("latin-1")
    # completer_liens : lien absolu, drapeau de repli posé puis retiré quand le chemin exact arrive
    paris = [{**base, "bookmaker": "Winamax", "match_id": "winamax|5", "lien": "/paris-sportifs/match/5"},
             {**base, "bookmaker": "Unibet", "match_id": "unibet-fr|9"}]
    assert completer_liens(paris) == 2 and paris[0]["lien"].endswith("/match/5") and paris[1]["lien_repli"] is True
    assert completer_liens(paris) == 0
    paris[1]["lien"] = "/paris-football/france/ligue-1-mcdonalds/9/paris-sg-vs-lyon"
    assert completer_liens(paris) == 1 and "lien_repli" not in paris[1]


def test_match_lointain_prix_de_la_derniere_lecture_et_fenetre_depuis_la_decision():
    # PMU à plus de 6 h : relu toutes les 20 min ; prix de 11 min, pari décidé il y a 1 min (Pinnacle arrivé après).
    p = pari(detecte=(NOW-timedelta(minutes=11)).isoformat(), debut=(NOW+timedelta(hours=9)).isoformat(),
             reference="Pinnacle", pari="Moins de 2,5 buts", bookmaker="PMU", decide_le=(NOW-timedelta(minutes=1)).isoformat())
    ids = {PIN2: {id(p)}}
    a = flux([dict(p)], [p], ids, NOW)["alertes"]
    assert len(a) == 1 and a[0]["age_prix_secondes"] == 660
    assert a[0]["validations"][PIN2] == p["decide_le"]
    # même prix de 11 min mais match proche (relu à chaque cycle) : écarté
    proche = {**p, "debut": (NOW+timedelta(hours=2)).isoformat()}
    assert not flux([dict(proche)], [proche], {PIN2: {id(proche)}}, NOW)["alertes"]
    # au-delà du rythme de la source : écarté
    vieux = {**p, "detecte": (NOW-timedelta(minutes=26)).isoformat()}
    assert not flux([dict(vieux)], [vieux], {PIN2: {id(vieux)}}, NOW)["alertes"]


def test_match_proche_prix_de_7_min_accepte_chez_les_bookmakers_lents_seulement():
    # Mac.Tel Aviv – Paris (29/10) : total Unibet relu en rotation, cote de 7 min quand Pinnacle arrive, match dans 2 h.
    def alerte(bookmaker, minutes):
        p = pari(detecte=(NOW-timedelta(minutes=minutes)).isoformat(), debut=(NOW+timedelta(hours=2)).isoformat(),
                 reference="Pinnacle", pari="Plus de 185,5 points", bookmaker=bookmaker, decide_le=(NOW-timedelta(minutes=1)).isoformat())
        return flux([dict(p)], [p], {PIN2: {id(p)}}, NOW)["alertes"]
    assert len(alerte("Unibet", 7)) == 1 and len(alerte("PMU", 9)) == 1 and len(alerte("Betclic", 7)) == 1
    assert not alerte("Winamax", 7)                      # lu à chaque cycle : 5 min suffisent
    assert not alerte("Unibet", 11)                      # au-delà de 10 min : écarté


# --- Bases du Bilan cochables en notification -----------------------------------------------------------------------

def test_bases_du_bilan_ont_un_nom_un_detail_et_une_cle_acceptee_par_le_service():
    import re
    from cotes import notifications as N
    from cotes.simulation import REFERENCES
    regex = (RACINE_SUPABASE / "core.mjs").read_text(encoding="utf-8").split("CLE_STRATEGIE = /", 1)[1].split("/;", 1)[0]
    assert set(N.BASES) == {"base_uniques", *(N.cle_base(r) for r in REFERENCES)}
    assert N.cle_base("Modèle") == "base_modele"
    for cle in N.BASES:
        assert re.fullmatch(regex, cle), cle                # aucun redéploiement de la fonction nécessaire
        assert N.NOMS[cle].startswith("Base · ") and N.DETAILS[cle].endswith("toutes tranches")
    assert N.NOMS["base_pinnacle"] == "Base · Pinnacle" and N.NOMS["base_uniques"] == "Base · paris uniques"


def test_selections_bases_suivent_la_reference_et_les_paris_uniques_depuis_le_suivi():
    from cotes.notifications import DEBUT_SUIVI, heure
    from cotes.notifications import selections_bases
    apres = (heure(DEBUT_SUIVI) + timedelta(days=1)).isoformat()
    p = pari(id="a", reference="Pinnacle", detecte=apres, bookmaker="Winamax")
    q = pari(id="b", reference="Polymarket", detecte=(heure(DEBUT_SUIVI) + timedelta(days=1, minutes=5)).isoformat(),
             bookmaker="Winamax")                           # même cote française, vue plus tard : pas « unique »
    r = pari(id="c", reference="Consensus", match_id="winamax|2", detecte=(heure(DEBUT_SUIVI) - timedelta(hours=1)).isoformat())
    s = selections_bases([p, q, r])
    assert s["base_pinnacle"] == {id(p)} and s["base_polymarket"] == {id(q)}
    assert s["base_uniques"] == {id(p)}
    assert s["base_consensus"] == set()                     # avant le début du suivi, comme le classement


def test_alerte_d_une_base_porte_son_nom():
    p = selection()
    a = flux([dict(p)], [p], {"base_pinnacle": {id(p)}, "base_uniques": {id(p)}}, NOW)["alertes"][0]
    assert a["strategies"] == ["base_pinnacle", "base_uniques"]
    assert a["labels"] == ["Base · Pinnacle", "Base · paris uniques"]


def test_preparer_ajoute_les_bases_aux_alertes(tmp_path):
    from scripts.envoyer_notifications import preparer
    p = selection(bookmaker="PMU", id="x1")
    (tmp_path / "paris.json").write_text(json.dumps([p]))
    (tmp_path / "opportunites_actuelles.json").write_text(json.dumps([{**p, "collecte_recue": p["detecte"]}]))
    alertes = preparer(tmp_path, NOW)["alertes"]
    assert alertes and {"base_pinnacle", "base_uniques"} <= set(alertes[0]["strategies"])


def test_sources_comptees_comme_au_bilan():
    # Relecture du 04/12/2026 : une 1ʳᵉ référence observée (absente de ``paris``, plus dans le relevé) compte comme au
    # bilan (``paris_sources``) ; un écart de 2 % (hors règle de prise) ne compte pas.
    p = prise_pin2()
    mb = {**p, "reference": "Matchbook", "ecart": 0.035}
    bas = {**p, "reference": "Polymarket", "ecart": 0.02}
    a = flux([dict(p)], [p], {PIN2: {id(p)}}, NOW, paris_sources=[p, mb, bas])["alertes"][0]
    assert a["sources"] == ["Matchbook", "Pinnacle"]
    assert flux([dict(p)], [p], {PIN2: {id(p)}}, NOW)["alertes"][0]["sources"] == ["Pinnacle"]
