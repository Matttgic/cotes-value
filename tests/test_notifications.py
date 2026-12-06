import pytest
import io
import json
from datetime import timedelta

from cotes.notifications import flux
from scripts.envoyer_notifications import transmettre
from tests.test_theodds import NOW, pari

from pathlib import Path

RACINE_SUPABASE = Path(__file__).resolve().parent.parent / "supabase/functions/cv-notifications"


def selection(**kw):
    return pari(detecte=(NOW-timedelta(minutes=3)).isoformat(), debut=(NOW+timedelta(hours=2)).isoformat(),
                reference="Pinnacle", pari="Paris Basketball vainqueur", **kw)


def test_flux_meme_prise_prix_et_plusieurs_strategies_sans_doublon():
    p=selection(); o=dict(p)
    b=flux([o,{**o,"reference":"Matchbook"}],[p],{"strategie":{id(p)},"claude_prudent":{id(p)}},NOW)
    assert len(b['alertes'])==1
    a=b['alertes'][0]
    assert a['strategies']==['claude_prudent','strategie']
    assert a['validations']['strategie']==p['detecte']
    assert a['sources']==['Matchbook','Pinnacle']        # deux références sur la même cote : mise × 2
    # Betfair (seulement observé) et une opportunité hors règle (écart < 3 %) ne comptent pas comme source
    b=flux([o,{**o,"reference":"Betfair"},{**o,"reference":"Polymarket","ecart":0.021}],[p],{"strategie":{id(p)}},NOW)
    assert b['alertes'][0]['sources']==['Pinnacle']
    assert not flux([{**o,'cote':2.01}],[p],{'strategie':{id(p)}},NOW)['alertes']
    assert not flux([o],[p],{'strategie':set()},NOW)['alertes']


def test_strategies_exclues_sans_alerte():
    p=selection(); o=dict(p)
    ids={"strategie":{id(p)},"claude_prudent":{id(p)}}
    assert flux([o],[p],ids,NOW,exclues={"strategie"})['alertes'][0]['strategies']==['claude_prudent']
    assert not flux([o],[p],ids,NOW,exclues={"strategie","claude_prudent"})['alertes']


def test_flux_exclut_anciens_matches_commences_et_suspects():
    p=selection(); ids={'strategie':{id(p)}}
    for o in ({**p,'suspect':True},{**p,'debut':NOW.isoformat()}):
        assert not flux([o],[p],ids,NOW)['alertes']
    p['detecte']=(NOW-timedelta(minutes=16)).isoformat()
    assert not flux([p],[p],ids,NOW)['alertes']


def test_date_de_validation_reste_propre_a_chaque_strategie():
    p=selection(); q={**p,'id':'autre','detecte':NOW.isoformat(),'reference':'Betfair'}
    b=flux([p],[p,q],{'strategie':{id(p)},'gemini':{id(q)}},NOW)['alertes'][0]
    assert b['validations']['strategie']==p['detecte']
    assert b['validations']['gemini']==q['detecte']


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


def test_regles_du_laboratoire_alertent_avec_le_nom_de_la_page_strategies(monkeypatch):
    from cotes import notifications as N
    p = selection(); o = dict(p)
    a = flux([o], [p], {"labo:PIN-1.3-2-e2-h36": {id(p)}}, NOW)["alertes"][0]
    assert a["strategies"] == ["labo:PIN-1.3-2-e2-h36"] and a["labels"] == ["Pinnacle 2"]
    assert N.NOMS["labo:PIN-1.3-2-e2-h12"] == "Pinnacle 1" and N.NOMS["labo:POL-1.3-2-e2-h12"] == "Polymarket 1"
    assert N.DETAILS["labo:PIN-1.3-2-e2-h36"] == "Cotes 1,30–2,00 · edge ≥ 2 % · ≤ 36 h avant le match"
    vus = []
    monkeypatch.setattr(N, "selectionner", lambda paris, r, depuis: vus.append((r.id, depuis)) or [p])
    assert N.selections_labo([p])["labo:PIN-1.3-2-e2-h36"] == {id(p)}
    assert len(vus) == 24 and {d for _, d in vus} == {N.DEBUT_SUIVI}


# --- webhook Pinnacle 2 -----------------------------------------------------------------------------------------
PIN2 = "labo:PIN-1.3-2-e2-h36"
URL_WEBHOOK_TEST = "https://hooks.example.test/chemin-secret?token=jeton-dans-l-url"
CLE_WEBHOOK_TEST = "cle-webhook-secrete"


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
    p = {**selection(bookmaker="PMU", ecart=0.08, cote_juste=1.85), "reference": "Matchbook"}
    bf = {**p, "reference": "Betfair", "ecart": 0.021, "cote_juste": 1.96}
    a = flux([dict(p), bf], [p], {"strategie": {id(p)}}, NOW)["alertes"][0]
    assert a["ecart"] == 0.08 and a["cote_juste"] == 1.85 and a["sources"] == ["Matchbook"]
    # sans référence décideuse parmi les lues : Pinnacle, puis le plus grand écart
    pin = {**p, "reference": "Pinnacle", "ecart": 0.05, "cote_juste": 1.90}
    poly = {**p, "reference": "Polymarket", "ecart": 0.07, "cote_juste": 1.87}
    q = {**p, "reference": "Smarkets"}
    for ordre in ([poly, pin], [pin, poly]):
        assert flux(ordre, [q], {"strategie": {id(q)}}, NOW)["alertes"][0]["cote_juste"] == 1.90


@pytest.mark.regle_betclic
def test_regle_de_jeu_reverifiee_a_l_envoi_sur_le_prix_du_moment():
    maintenant = NOW.replace(month=12, day=2)
    def prise(**kw):
        return pari(**{"detecte": (maintenant-timedelta(minutes=2)).isoformat(), "debut": (maintenant+timedelta(hours=2)).isoformat(),
                       "reference": "Pinnacle", "pari": "Paris Basketball vainqueur", "bookmaker": "PMU", "ecart": 0.06, **kw})
    p = prise()
    assert flux([dict(p)], [p], {"strategie": {id(p)}}, maintenant)["alertes"]
    # le pari a été décidé à 6 %, mais l'écart du moment est retombé à 3 % : plus d'alerte
    assert not flux([{**p, "ecart": 0.03}], [p], {"strategie": {id(p)}}, maintenant)["alertes"]
    # Betclic sous 10 %, Winamax d'une seule source, référence observée : pas d'alerte
    for kw in ({"bookmaker": "Betclic"}, {"bookmaker": "Winamax"}):
        q = prise(**kw)
        assert not flux([dict(q)], [q], {"strategie": {id(q)}}, maintenant)["alertes"]
    w = prise(bookmaker="Winamax")
    deux = [dict(w), {**w, "reference": "Matchbook"}]
    assert flux(deux, [w], {"strategie": {id(w)}}, maintenant)["alertes"]
    assert not flux([dict(w), {**w, "reference": "Betfair"}], [w], {"strategie": {id(w)}}, maintenant)["alertes"]


def test_charge_utile_champs_convenus_et_debut_en_utc():
    from scripts.envoyer_notifications import charge_utile
    p = prise_pin2()
    a = flux([dict(p)], [p], {PIN2: {id(p)}}, NOW)["alertes"][0]
    c = charge_utile({**a, "debut": "2026-10-20T19:00:00+02:00"})
    assert set(c) == {"id", "match", "ligue", "debut", "marche", "selection", "bookmaker", "cote", "cote_min",
                      "cote_juste", "cote_pinnacle", "ecart", "recheck"}
    assert c["debut"] == "2026-10-20T17:00:00Z" and c["recheck"] is False and c["bookmaker"] == "Betclic"


def test_seules_les_alertes_pinnacle_2_non_envoyees_partent():
    from scripts.envoyer_notifications import alertes_webhook
    p, q = prise_pin2(), prise_pin2(id="q", match_id="autre", pari="Autre")
    f = flux([dict(p), dict(q)], [p, q], {PIN2: {id(p)}, "strategie": {id(q)}}, NOW)
    assert [a["selection"] for a in alertes_webhook(f, [], {}, NOW)] == ["Galatasaray SK -7,5"]
    assert alertes_webhook(f, [], {f["alertes"][0]["id"]: "x", f["alertes"][1]["id"]: "x"}, NOW) == []


def test_post_un_par_alerte_avec_la_cle_et_sans_fuite_dans_le_resultat():
    from scripts.envoyer_notifications import poster_webhook
    appels = []

    class Reponse:
        status = 204

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def ouvrir_ok(req, timeout):
        appels.append((req, timeout))
        return Reponse()

    env = {"ALERTE_WEBHOOK_URL": URL_WEBHOOK_TEST, "ALERTE_WEBHOOK_KEY": CLE_WEBHOOK_TEST}
    alertes = [{"id": "a" * 64, "match": "A – B", "cote": 1.9}, {"id": "b" * 64, "match": "C – D", "cote": 2.0}]
    r = poster_webhook(alertes, env, ouvrir_ok)
    assert r["envoyees"] == ["a" * 64, "b" * 64] and r["echecs"] == 0 and r["actif"]
    assert len(appels) == 2 and all(t <= 10 for _, t in appels)
    req = appels[0][0]
    assert req.get_method() == "POST" and req.full_url == URL_WEBHOOK_TEST
    assert req.get_header("X-api-key") == CLE_WEBHOOK_TEST and json.loads(req.data)["id"] == "a" * 64
    assert URL_WEBHOOK_TEST not in json.dumps(r) and CLE_WEBHOOK_TEST not in json.dumps(r)
    env2 = {**env, "ALERTE_WEBHOOK_CLE_ENTETE": "Authorization"}
    appels.clear()
    poster_webhook(alertes[:1], env2, ouvrir_ok)
    assert appels[0][0].get_header("Authorization") == CLE_WEBHOOK_TEST


def test_post_erreurs_journalisees_sans_bloquer_ni_fuiter():
    from urllib.error import HTTPError, URLError
    from scripts.envoyer_notifications import poster_webhook
    env = {"ALERTE_WEBHOOK_URL": URL_WEBHOOK_TEST, "ALERTE_WEBHOOK_KEY": CLE_WEBHOOK_TEST}
    alertes = [{"id": c * 64, "cote": 2.0} for c in "abc"]
    pannes = iter([HTTPError(URL_WEBHOOK_TEST, 500, "x " + CLE_WEBHOOK_TEST, {}, None), URLError(URL_WEBHOOK_TEST + CLE_WEBHOOK_TEST), TimeoutError(URL_WEBHOOK_TEST)])

    def ouvrir(req, timeout):
        raise next(pannes)

    r = poster_webhook(alertes, env, ouvrir)
    assert r["envoyees"] == [] and r["echecs"] == 3 and "HTTP 500" in r["erreurs"]
    assert URL_WEBHOOK_TEST not in json.dumps(r) and CLE_WEBHOOK_TEST not in json.dumps(r) and "jeton" not in json.dumps(r)
    assert poster_webhook(alertes, {}, ouvrir)["actif"] is False                                   # pas d'URL : rien
    assert poster_webhook(alertes, {"ALERTE_WEBHOOK_URL": "http://x.test"}, ouvrir)["actif"] is False   # https obligatoire
    horloge = iter([0, 0, 100, 100, 100])
    r = poster_webhook(alertes, env, lambda *a, **k: (_ for _ in ()).throw(OSError()), horloge=lambda: next(horloge))
    assert "budget de temps atteint" in r["erreurs"]


def test_paris_redecides_repris_meme_apres_15_minutes_tant_que_le_match_n_a_pas_commence():
    from cotes.notifications import alertes_recheck
    base = prise_pin2(detecte=(NOW - timedelta(hours=1)).isoformat(), debut=(NOW + timedelta(hours=20)).isoformat(),
                      selections_figees={PIN2: {}}, redecision_lecture_posterieure=NOW.isoformat())
    a, = alertes_recheck([base], PIN2, NOW)
    assert a["recheck"] is True and a["strategies"] == [PIN2] and a["cote_min"] == round(1.835 * 1.04, 3)
    assert a["ligue"] == "Euroligue" and a["cote_pinnacle"] == 1.80 and a["ecart"] == .0516
    assert not alertes_recheck([{**base, "debut": (NOW - timedelta(minutes=1)).isoformat()}], PIN2, NOW)
    assert not alertes_recheck([{**base, "statut": "a_regler"}], PIN2, NOW)
    assert not alertes_recheck([{**base, "selections_figees": {}}], PIN2, NOW)
    assert not alertes_recheck([{k: v for k, v in base.items() if k != "redecision_lecture_posterieure"}], PIN2, NOW)
    assert not alertes_recheck([{**base, "redecision_ajoutees": ["labo:autre"]}], PIN2, NOW)
    assert alertes_recheck([{**base, "redecision_ajoutees": [PIN2]}], PIN2, NOW)


def test_webhook_pinnacle_2_memorise_les_id_et_ne_bloque_jamais(tmp_path, monkeypatch):
    from scripts import envoyer_notifications as E
    p = prise_pin2(detecte=(NOW - timedelta(hours=1)).isoformat(), debut=(NOW + timedelta(hours=20)).isoformat(),
                   selections_figees={PIN2: {}}, redecision_lecture_posterieure=NOW.isoformat(), statut="en_cours")
    (tmp_path / "paris.json").write_text(json.dumps([p]))
    envoyees = []
    monkeypatch.setenv("ALERTE_WEBHOOK_URL", URL_WEBHOOK_TEST)
    monkeypatch.setattr(E, "poster_webhook", lambda al, *a, **k: envoyees.extend(al) or
                        {"actif": True, "envoyees": [x["id"] for x in al], "echecs": 0, "erreurs": []})
    monkeypatch.setattr(E, "datetime", type("D", (E.datetime,), {"now": staticmethod(lambda tz=None: NOW)}))
    r = E.webhook_pinnacle2(tmp_path, {"alertes": []})
    assert r["envoyees"] == 1 and r["recheck"] == 1 and len(envoyees) == 1
    assert list(json.loads((tmp_path / E.ENVOYES).read_text())) == [envoyees[0]["id"]]
    assert E.webhook_pinnacle2(tmp_path, {"alertes": []})["envoyees"] == 0 and len(envoyees) == 1      # pas de doublon
    (tmp_path / "paris.json").write_text("{illisible")
    assert E.webhook_pinnacle2(tmp_path, {"alertes": []})["envoyees"] == 0                            # erreur avalée


# --- ntfy.sh ----------------------------------------------------------------------------------------------------
def _alerte_ntfy(**kw):
    return {"id": "n" * 64, "match": "Galatasaray SK – Strasbourg", "ligue": "Ligue des Champions",
            "debut": "2026-10-20T17:00:00Z", "marche": "HANDICAP", "selection": "Galatasaray SK -7,5",
            "bookmaker": "Betclic", "cote": 1.93, "cote_min": 1.872, "cote_juste": 1.835, "cote_pinnacle": 1.80,
            "ecart": .0516, "recheck": False, "sport": "basket", "domicile": "Galatasaray SK",
            "exterieur": "Strasbourg", "match_id": "winamax|68932762",
            "lien": "https://www.winamax.fr/paris-sportifs/match/68932762", **kw}


class _Rep:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_ntfy_texte_brut_titre_priorite_et_tags_sans_cle():
    import email.header
    from scripts.envoyer_notifications import est_ntfy, message_ntfy, poster_webhook
    assert est_ntfy("https://ntfy.sh/mon-canal") and est_ntfy("https://www.ntfy.sh/x")
    assert not est_ntfy("https://ntfy.sh.autre.test/x") and not est_ntfy("https://hooks.example.test/ntfy.sh")
    titre, corps = message_ntfy(_alerte_ntfy())
    assert titre == "Betclic – Basket"
    assert corps == ("Galatasaray SK – Strasbourg\nGalatasaray SK -7,5 @ 1,93 (min 1,88)\nmar. 20/10 19h00")
    assert message_ntfy(_alerte_ntfy(recheck=True))[1] == corps                   # rien d'autre
    assert "Ligue" not in corps and "edge" not in corps
    assert message_ntfy(_alerte_ntfy(age_prix_secondes=660))[1] == corps + "\nPrix relevé il y a 11 min"
    assert message_ntfy(_alerte_ntfy(age_prix_secondes=120))[1] == corps
    assert "http" not in corps and message_ntfy(_alerte_ntfy(lien=None))[1] == corps     # pas de lien dans le texte
    assert message_ntfy(_alerte_ntfy(cote_min=1.87))[1].split("\n")[1].endswith("(min 1,87)")
    appels = []
    r = poster_webhook([_alerte_ntfy()], {"ALERTE_WEBHOOK_URL": "https://ntfy.sh/mon-canal"},
                       lambda req, timeout: appels.append((req, timeout)) or _Rep())
    assert r["envoyees"] == ["n" * 64] and r["echecs"] == 0
    req, timeout = appels[0]
    assert timeout <= 10 and req.full_url == "https://ntfy.sh/mon-canal"
    en_tetes = {k.lower(): v for k, v in req.header_items()}
    assert en_tetes["priority"] == "high" and en_tetes["tags"] == "moneybag"
    assert en_tetes["content-type"].startswith("text/plain")
    assert str(email.header.make_header(email.header.decode_header(en_tetes["title"]))) == titre
    en_tetes["title"].encode("latin-1")                      # valide pour http.client
    assert en_tetes["click"] == "https://www.winamax.fr/paris-sportifs/match/68932762"
    assert req.data.decode() == corps and "x-api-key" not in en_tetes and "authorization" not in en_tetes
    assert "mon-canal" not in json.dumps(r)


def test_ntfy_avec_cle_envoie_l_en_tete_choisi_et_autre_url_reste_en_json():
    from scripts.envoyer_notifications import poster_webhook
    appels = []
    ouvrir = lambda req, timeout: appels.append(req) or _Rep()
    env = {"ALERTE_WEBHOOK_URL": "https://ntfy.sh/prive", "ALERTE_WEBHOOK_KEY": "Bearer tk_secret",
           "ALERTE_WEBHOOK_CLE_ENTETE": "Authorization"}
    poster_webhook([_alerte_ntfy()], env, ouvrir)
    assert appels[0].get_header("Authorization") == "Bearer tk_secret"
    poster_webhook([_alerte_ntfy()], {"ALERTE_WEBHOOK_URL": "https://hooks.example.test/x"}, ouvrir)
    autre = appels[1]
    assert autre.get_header("Content-type") == "application/json" and json.loads(autre.data)["id"] == "n" * 64
    assert autre.get_header("Title") is None and autre.get_header("X-api-key") is None       # clé absente : rien


def test_ntfy_erreurs_sans_fuite_et_pas_de_doublon(tmp_path, monkeypatch):
    from urllib.error import HTTPError
    from scripts import envoyer_notifications as E
    env = {"ALERTE_WEBHOOK_URL": "https://ntfy.sh/canal-secret-123"}

    def refus(req, timeout):
        raise HTTPError("https://ntfy.sh/canal-secret-123", 429, "trop", {}, None)

    r = E.poster_webhook([_alerte_ntfy()], env, refus)
    assert r["echecs"] == 1 and r["erreurs"] == ["HTTP 429"] and "canal-secret-123" not in json.dumps(r)
    # la mémoire des id est la même qu'en JSON : un envoi réussi n'est pas renvoyé
    p = prise_pin2(detecte=(NOW - timedelta(hours=1)).isoformat(), debut=(NOW + timedelta(hours=20)).isoformat(),
                   selections_figees={PIN2: {}}, redecision_lecture_posterieure=NOW.isoformat())
    (tmp_path / "paris.json").write_text(json.dumps([p]))
    monkeypatch.setenv("ALERTE_WEBHOOK_URL", "https://ntfy.sh/canal-secret-123")
    envoyes = []
    monkeypatch.setattr(E, "poster_webhook", lambda al, *a, **k: envoyes.extend(al) or
                        {"actif": True, "envoyees": [x["id"] for x in al], "echecs": 0, "erreurs": []})
    monkeypatch.setattr(E, "datetime", type("D", (E.datetime,), {"now": staticmethod(lambda tz=None: NOW)}))
    assert E.webhook_pinnacle2(tmp_path, {"alertes": []})["envoyees"] == 1
    assert E.webhook_pinnacle2(tmp_path, {"alertes": []})["envoyees"] == 0 and len(envoyes) == 1


def test_webhook_envoie_tous_les_bookmakers(monkeypatch):
    from scripts.envoyer_notifications import alertes_webhook
    monkeypatch.setenv("ALERTE_WEBHOOK_BOOKMAKERS", "Betclic")                    # ancienne variable : ignorée
    betclic, pmu = prise_pin2(), prise_pin2(id="pmu", match_id="pmu|1", bookmaker="PMU", pari="Autre")
    f = flux([dict(betclic), dict(pmu)], [betclic, pmu], {PIN2: {id(betclic), id(pmu)}}, NOW)
    assert {a["bookmaker"] for a in alertes_webhook(f, [], {}, NOW)} == {"Betclic", "PMU"}
    vieux = dict(detecte=(NOW - timedelta(hours=1)).isoformat(), debut=(NOW + timedelta(hours=20)).isoformat(),
                 selections_figees={PIN2: {}}, redecision_lecture_posterieure=NOW.isoformat())
    recheck = [prise_pin2(**vieux), prise_pin2(id="r2", match_id="winamax|2", bookmaker="Winamax", pari="Z", **vieux)]
    assert {a["bookmaker"] for a in alertes_webhook({"alertes": []}, recheck, {}, NOW)} == {"Betclic", "Winamax"}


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
    assert set(N.BASES) == {"base_uniques", *("base_" + r.lower() for r in REFERENCES)}
    for cle in N.BASES:
        assert re.fullmatch(regex, cle), cle                # aucun redéploiement de la fonction nécessaire
        assert N.NOMS[cle].startswith("Base · ") and N.DETAILS[cle].endswith("toutes tranches")
    assert N.NOMS["base_pinnacle"] == "Base · Pinnacle" and N.NOMS["base_uniques"] == "Base · paris uniques"


def test_selections_bases_suivent_la_reference_et_les_paris_uniques_depuis_le_suivi():
    from cotes.laboratoire import DEBUT_SUIVI, heure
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


def test_alerte_d_une_base_sans_effet_sur_la_convergence():
    p = selection()
    a = flux([dict(p)], [p], {"base_pinnacle": {id(p)}, "base_uniques": {id(p)}}, NOW)["alertes"][0]
    assert a["strategies"] == ["base_pinnacle", "base_uniques"]
    assert a["labels"] == ["Base · Pinnacle", "Base · paris uniques"]
    assert "convergence" not in a["strategies"]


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
