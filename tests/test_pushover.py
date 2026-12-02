"""Pushover : alertes des stratégies cochées, le pari en texte et le lien du match dessous."""
import io
import json
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs

from scripts import envoyer_notifications as E

NOW = datetime(2026, 10, 25, 12, 0, tzinfo=timezone.utc)
ENV = {"PUSHOVER_APP_TOKEN": "tok-secret", "PUSHOVER_USER_KEY": "user-secret", "PUSHOVER_STRATEGIES": "eden, labo:PIN-1.3-2-e2-h36"}


def alerte(ident="a" * 64, strategies=("eden",), **kw):
    return {"id": ident, "strategies": list(strategies), "labels": ["Eden"], "bookmaker": "Winamax", "sport": "football",
            "domicile": "Lens", "exterieur": "Lille", "match": "Lens – Lille", "selection": "Lens", "cote": 2.1,
            "cote_min": 1.995, "debut": (NOW + timedelta(hours=3)).isoformat(),
            "lien": "https://www.winamax.fr/paris-sportifs/match/68932762", **kw}


class Rep:
    def __init__(self, corps=None, status=200):
        self.status = status
        self._c = json.dumps(corps if corps is not None else {"status": 1}).encode()

    def __enter__(self): return self
    def __exit__(self, *a): pass
    def read(self, *a): return self._c


def test_les_cles_cochees_sont_lues_et_les_inconnues_signalees():
    assert E.strategies_pushover({"PUSHOVER_STRATEGIES": "eden, labo:PIN-1.3-2-e2-h36 jules,faute"}) == \
        ({"eden", "labo:PIN-1.3-2-e2-h36", "jules"}, ["faute"])
    assert E.strategies_pushover({}) == (set(), [])


def test_message_le_pari_puis_le_lien_cliquable_dessous():
    m = E.message_pushover(alerte(), ENV, NOW)
    assert m["title"] == "Winamax – Football"
    assert m["message"].startswith("Lens – Lille\nLens @ 2,10 (min 2,00)") and m["message"].endswith("Eden")
    assert m["url"] == "https://www.winamax.fr/paris-sportifs/match/68932762" and m["url_title"] == "Ouvrir le match chez Winamax"
    repli = E.message_pushover(alerte(bookmaker="Unibet", lien="https://www.unibet.fr/paris-football", lien_repli=True), ENV, NOW)
    assert repli["url"] == "https://www.unibet.fr/paris-football"
    assert repli["url_title"] == "Page du sport chez Unibet (match à chercher)"
    assert m["ttl"] == 3 * 3600 and m["priority"] == 0                       # reste jusqu'au coup d'envoi ; heures calmes respectées
    loin = E.message_pushover(alerte(debut=(NOW + timedelta(hours=40)).isoformat()), ENV, NOW)
    assert loin["ttl"] == 86400                                              # plafonné à 24 h
    court = E.message_pushover(alerte(debut=(NOW + timedelta(minutes=20)).isoformat()), ENV, NOW)
    assert court["ttl"] == 1200


def test_sans_lien_sur_ou_priorite_invalide():
    assert "url" not in E.message_pushover(alerte(lien="http://x.test/"), ENV, NOW)
    assert "url" not in E.message_pushover(alerte(lien=None), ENV, NOW)
    for valeur, attendu in (("1", 1), ("-1", -1), ("2", 0), ("abc", 0), ("", 0)):
        assert E.message_pushover(alerte(), {**ENV, "PUSHOVER_PRIORITY": valeur}, NOW)["priority"] == attendu


def test_seules_les_strategies_cochees_et_les_nouvelles_alertes_partent():
    flux = {"alertes": [alerte("1" * 64, ["eden"]), alerte("2" * 64, ["jules"]), alerte("3" * 64, ["eden", "jules"])]}
    sortie = E.alertes_pushover(flux, [], {"3" * 64: "2026-10-25T11:00:00+00:00"}, {"eden"}, NOW)
    assert [a["id"] for a in sortie] == ["1" * 64]


def test_premier_passage_ne_rejoue_pas_les_re_decisions_anciennes(monkeypatch):
    ancien = alerte("9" * 64, [E.PIN2], recheck=True)
    monkeypatch.setattr("cotes.notifications.alertes_recheck", lambda *a, **k: [ancien])
    envoyes = {}
    assert E.alertes_pushover({"alertes": [alerte()]}, [], envoyes, {E.PIN2, "eden"}, NOW, amorcage=True)[0]["id"] == "a" * 64
    assert envoyes == {"9" * 64: ""}                                        # mémorisée sans envoi
    assert [a["id"] for a in E.alertes_pushover({"alertes": []}, [], {}, {E.PIN2}, NOW, amorcage=False)] == ["9" * 64]


def test_poster_envoie_en_formulaire_et_ne_fuit_ni_jeton_ni_cle():
    vus = []

    def ouvrir(req, timeout):
        vus.append((req.full_url, parse_qs(req.data.decode()), timeout))
        return Rep()
    bilan = E.poster_pushover([alerte()], ENV, ouvrir)
    url, champs, timeout = vus[0]
    assert url == E.PUSHOVER_URL and timeout <= 10 and champs["token"] == ["tok-secret"] and champs["user"] == ["user-secret"]
    assert champs["url"] == ["https://www.winamax.fr/paris-sportifs/match/68932762"]
    assert bilan["envoyees"] == ["a" * 64] and "secret" not in json.dumps(bilan)


def test_erreurs_sans_fuite_et_quota_arrete_la_suite():
    appels = []

    def refus(req, timeout):
        appels.append(1)
        raise HTTPError(E.PUSHOVER_URL, 429, "quota", {}, io.BytesIO(b"tok-secret"))
    bilan = E.poster_pushover([alerte(str(i) * 64) for i in range(5)], ENV, refus)
    assert len(appels) == 1 and bilan["echecs"] == 1 and bilan["erreurs"] == ["HTTP 429"]
    assert "secret" not in json.dumps(bilan)
    inactif = E.poster_pushover([alerte()], {"PUSHOVER_APP_TOKEN": "x"}, lambda *a, **k: 1 / 0)
    assert inactif["actif"] is False
    refus_api = E.poster_pushover([alerte()], ENV, lambda req, timeout: Rep({"status": 0, "errors": ["secret"]}))
    assert refus_api["envoyees"] == [] and refus_api["echecs"] == 1 and "secret" not in json.dumps(refus_api)


def test_cycle_complet_memorise_les_envois_et_ne_renvoie_pas(tmp_path, monkeypatch):
    (tmp_path / "paris.json").write_text("[]")
    envoyes = []
    monkeypatch.setattr(E, "urlopen", lambda req, timeout: envoyes.append(parse_qs(req.data.decode())) or Rep())
    monkeypatch.setattr(E, "poster_pushover", lambda al, env=None, ouvrir=None, horloge=None, **k:
                        {"envoyees": [a["id"] for a in al], "echecs": 0, "erreurs": [], "actif": True})
    flux = {"alertes": [alerte(strategies=["eden"])]}
    premier = E.pushover(tmp_path, flux, ENV)
    assert premier["envoyees"] == 1 and premier["actif"] is True
    assert E.pushover(tmp_path, flux, ENV)["envoyees"] == 0
    assert E.pushover(tmp_path, flux, {**ENV, "PUSHOVER_STRATEGIES": ""})["actif"] is False
    assert E.pushover(tmp_path, flux, {})["actif"] is False
    assert "inconnues" in E.pushover(tmp_path, flux, {**ENV, "PUSHOVER_STRATEGIES": "eden faute"})


# --- Stratégies cochées sur le site (lues auprès du service de notifications) ---

GITHUB = {"ACTIONS_ID_TOKEN_REQUEST_URL": "https://token.actions.test/x?a=1", "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "jeton-gh"}


def faux_service(cles, vus=None, echec_service=None):
    def ouvrir(req, timeout):
        if vus is not None:
            vus.append((req.full_url, dict(req.header_items()), req.data))
        if "token.actions" in req.full_url:
            return Rep({"value": "jeton-oidc"})
        if echec_service:
            raise echec_service
        return Rep({"strategies": cles})
    return ouvrir


def test_cases_du_site_lues_avec_l_identite_github():
    vus = []
    cles = E.strategies_du_site(GITHUB, faux_service(["eden", "labo:PIN-1.3-2-e2-h36"], vus))
    assert cles == ["eden", "labo:PIN-1.3-2-e2-h36"]
    assert vus[0][0].startswith("https://token.actions.test/x?a=1&audience=cotes-value-notifications")
    assert vus[1][0] == E.API + "/strategies" and vus[1][2] == b"{}" and vus[1][1]["Authorization"] == "Bearer jeton-oidc"


def test_service_injoignable_ou_pas_encore_deploye_donne_none():
    erreur = HTTPError(E.API, 404, "inconnue", {}, None)
    assert E.strategies_du_site(GITHUB, faux_service([], echec_service=erreur)) is None
    assert E.strategies_du_site({}, faux_service(["eden"])) is None                       # pas d'identité GitHub
    assert E.strategies_du_site(GITHUB, lambda req, timeout: Rep({"strategies": "x"})) is None


def test_serveur_sans_identite_github_lit_le_choix_pushover_public():
    vus = []
    def ouvrir(req, timeout):
        vus.append((req.full_url, dict(req.header_items()), req.data))
        return Rep({"defini": True, "strategies": ["base_pinnacle", "eden", 3]})
    serveur = {"SERVEUR_DIRECT": "oui"}
    assert E.strategies_du_site(serveur, ouvrir) == ["base_pinnacle", "eden"]
    url, entetes, corps = vus[0]
    assert url == E.API + "/pushover-lire" and corps == b"{}" and "Authorization" not in entetes
    assert entetes["Origin"] == "https://matttgic.github.io"          # lecture libre, réservée à l'origine du site
    assert E.choix_pushover({**serveur, "PUSHOVER_STRATEGIES": ""}, ouvrir) == ({"base_pinnacle", "eden"}, [], "site")
    # aucun choix enregistré, réponse inattendue ou service muet : rien d'inventé
    assert E.strategies_du_site(serveur, lambda req, timeout: Rep({"defini": False, "strategies": []})) is None
    assert E.strategies_du_site(serveur, lambda req, timeout: Rep({"defini": True, "strategies": "x"})) is None
    def muet(req, timeout):
        raise URLError("hors ligne")
    assert E.strategies_du_site(serveur, muet) is None
    # ni GitHub ni serveur (tests, poste local) : aucun appel
    assert E.strategies_du_site({}, lambda *a, **k: 1 / 0) is None


def test_variable_remplie_prime_sinon_les_cases_du_site():
    appels = []
    ouvrir = lambda req, timeout: (appels.append(1), faux_service(["eden", "inconnue", "jules"])(req, timeout))[1]
    env = {**GITHUB, "PUSHOVER_STRATEGIES": "m3, faute"}
    assert E.choix_pushover(env, ouvrir) == ({"m3"}, ["faute"], "variable") and not appels
    for vide in ("", "auto", " AUTO "):
        choisies, inconnues, source = E.choix_pushover({**GITHUB, "PUSHOVER_STRATEGIES": vide}, ouvrir)
        assert (choisies, source) == ({"eden", "jules"}, "site")                          # clés inconnues écartées
    assert E.choix_pushover({"PUSHOVER_STRATEGIES": ""}, ouvrir) == (set(), [], "site indisponible")


def test_cycle_utilise_les_cases_du_site_et_n_appelle_rien_sans_secrets(tmp_path, monkeypatch):
    (tmp_path / "paris.json").write_text("[]")
    monkeypatch.setattr(E, "strategies_du_site", lambda env=None, ouvrir=None: ["eden"])
    monkeypatch.setattr(E, "poster_pushover", lambda al, env=None, ouvrir=None, horloge=None, **k:
                        {"envoyees": [a["id"] for a in al], "echecs": 0, "erreurs": [], "actif": True})
    secrets = {"PUSHOVER_APP_TOKEN": "t", "PUSHOVER_USER_KEY": "u"}
    flux = {"alertes": [alerte(strategies=["eden"]), alerte("2" * 64, ["jules"])]}
    bilan = E.pushover(tmp_path, flux, secrets)
    assert bilan["source"] == "site" and bilan["strategies"] == 1 and bilan["envoyees"] == 1
    monkeypatch.setattr(E, "strategies_du_site", lambda *a, **k: 1 / 0)
    assert E.pushover(tmp_path, flux, {})["source"] == "secrets absents"


def test_message_liste_toutes_les_strategies_avec_leur_nombre():
    from scripts.envoyer_notifications import message_pushover
    a = {**alerte("x", ["labo:A", "labo:B"]), "labels": ["Pinnacle 1", "Pinnacle 2", "Polymarket 5", "Eden"]}
    msg = message_pushover(a)["message"]
    assert msg.endswith("4 stratégies : Pinnacle 1, Pinnacle 2, Polymarket 5, Eden")
    assert "1 stratégie : Eden" in message_pushover({**a, "labels": ["Eden"]})["message"]


def test_seules_les_strategies_cochees_sont_nommees():
    a = {**alerte("z" * 64, ["eden", "m3", "jules"]), "labels": ["Eden", "M3", "Jules v1"]}
    sortie = E.alertes_pushover({"alertes": [a]}, [], {}, {"eden", "jules"})
    assert sortie[0]["labels"] == ["Eden", "Jules v1"]
    assert "2 stratégies : Eden, Jules v1" in E.message_pushover(sortie[0])["message"]


def test_mise_kelly_selon_bankroll_et_plus_de_ligne_macrodroid():
    a = alerte(mise_kelly=12.34)
    m = E.message_pushover(a, ENV, NOW)["message"]
    assert "Mise Kelly 1/8 corrigé : 13 €" in m and m.endswith("\n1 stratégie : Eden")    # 12,34 arrondi à l'euro supérieur
    moitie = E.message_pushover(a, {**ENV, "PUSHOVER_BANKROLL": "500"}, NOW)["message"]
    assert "Mise Kelly 1/8 corrigé : 7 €" in moitie                                       # 12,34 × 500/1000 = 6,17 -> 7
    assert E.message_pushover(a, {**ENV, "PUSHOVER_BANKROLL": "abc"}, NOW)["message"] == m      # valeur absurde : défaut
    for env in (ENV, {**ENV, "PUSHOVER_LIGNE_MACRO": "oui"}):
        for x in (a, alerte(mise_kelly=5, lien_repli=True)):
            corps = E.message_pushover(x, env, NOW)["message"]
            assert "STAKE" not in corps and "URL:" not in corps and "MIN:" not in corps
    assert not hasattr(E, "ligne_macro")


def test_methode_claude_cote_minimale_et_mise_deja_calculees():
    a = alerte(strategies=("claude_humain",), cote=2.10, cote_juste=1.95)
    msg = E.message_pushover(a, env={"PUSHOVER_BANKROLL": "1500"})["message"]
    assert "Méthode Claude : jouer si cote ≥ 2,01 · mise 15 €" in msg      # 1,95 × 1,03 = 2,0085 -> 2,01
    assert "Méthode Claude" not in E.message_pushover(alerte(cote_juste=1.95), env={})["message"]
    assert "mise 10 €" in E.message_pushover(a, env={})["message"]          # bankroll par défaut 1 000 €


def test_mise_arrondie_a_l_euro_superieur():
    from cotes.recap_jouables import mise_arrondie
    assert [mise_arrondie(x) for x in (8.74, 9.01, 9.0, 0.3, 20)] == [9, 10, 9, 1, 20]
    assert mise_arrondie(0) is None and mise_arrondie(None) is None


def test_meme_pari_pour_plusieurs_strategies_cochees_affiche_la_mise_totale():
    flux = {"alertes": [alerte(strategies=("eden", "labo:PIN-1.3-2-e2-h36", "autre"),
                               labels=["Eden", "Labo", "Autre"], mise_kelly=8.74)]}
    a = E.alertes_pushover(flux, [], {}, {"eden", "labo:PIN-1.3-2-e2-h36"}, NOW)[0]
    assert a["mises"] == 2
    m = E.message_pushover(a, ENV, NOW)["message"]
    assert "Mise totale Kelly 1/8 corrigé : 18 € (2 × 9 €)" in m and "STAKE" not in m
    seul = E.message_pushover({**a, "mises": 1}, ENV, NOW)["message"]
    assert "Mise Kelly 1/8 corrigé : 9 €" in seul and "totale" not in seul
    sans = E.message_pushover({**a, "mise_kelly": None, "mises": 3}, ENV, NOW)["message"]
    assert "Mise totale : 30 € (3 × 10 €)" in sans                              # 10 € par défaut, comme suivi.js
    assert "Mise totale : 60 € (3 × 20 €)" in E.message_pushover(
        {**a, "mise_kelly": None, "mises": 3}, {**ENV, "PUSHOVER_BANKROLL": "2000"}, NOW)["message"]


def test_pari_repere_par_plusieurs_sources_mise_multipliee_trois_au_plus():
    """Mise × nombre de références qui repèrent la cote (cotes/simulation.py › facteur_sources), 3 au plus."""
    flux = {"alertes": [alerte(strategies=("eden",), labels=["Eden"], mise_kelly=8.74,
                               sources=["Pinnacle", "Polymarket"])]}
    a = E.alertes_pushover(flux, [], {}, {"eden"}, NOW)[0]
    assert a["mises"] == 2
    m = E.message_pushover(a, ENV, NOW)["message"]
    assert "Repéré par 2 sources : Pinnacle, Polymarket" in m and "(2 × 9 €)" in m
    cinq = {"alertes": [alerte(strategies=("eden",), labels=["Eden"], sources=list("ABCDE"))]}
    assert E.alertes_pushover(cinq, [], {}, {"eden"}, NOW)[0]["mises"] == 3


def test_site_injoignable_dernier_choix_connu_de_moins_de_7_jours(tmp_path, monkeypatch):
    t = datetime(2026, 12, 2, 10, tzinfo=timezone.utc)
    secrets = {"PUSHOVER_APP_TOKEN": "t", "PUSHOVER_USER_KEY": "u"}
    monkeypatch.setattr(E, "strategies_du_site", lambda env=None, ouvrir=None: ["eden"])
    assert E.choix_pushover(secrets, donnees=tmp_path, maintenant=t) == ({"eden"}, [], "site")
    monkeypatch.setattr(E, "strategies_du_site", lambda env=None, ouvrir=None: None)
    assert E.choix_pushover(secrets, donnees=tmp_path, maintenant=t + timedelta(days=1)) == (
        {"eden"}, [], "dernier choix connu")
    assert E.choix_pushover(secrets, donnees=tmp_path, maintenant=t + timedelta(days=8))[2] == "site indisponible"
    assert E.choix_pushover(secrets, maintenant=t)[2] == "site indisponible"            # sans dossier : comme avant


def test_envoi_memorise_un_par_un_et_memoire_illisible_sans_rafale(tmp_path, monkeypatch):
    (tmp_path / "paris.json").write_text("[]")
    vus = []

    def poster(al, env=None, ouvrir=None, horloge=None, apres_envoi=None):
        for a in al:
            apres_envoi(a["id"])
            vus.append(json.loads((tmp_path / E.PUSHOVER_ENVOYES).read_text()))
        return {"envoyees": [a["id"] for a in al], "echecs": 0, "erreurs": [], "actif": True}

    monkeypatch.setattr(E, "poster_pushover", poster)
    flux = {"alertes": [alerte(strategies=["eden"]), alerte("2" * 64, ["eden"])]}
    assert E.pushover(tmp_path, flux, ENV)["envoyees"] == 2
    assert "a" * 64 in vus[0] and "2" * 64 in vus[1]          # écrit après chaque envoi, pas seulement à la fin
    (tmp_path / E.PUSHOVER_ENVOYES).write_text("{illisible")
    vus.clear()
    bilan = E.pushover(tmp_path, {"alertes": [alerte("3" * 64, ["eden"])]}, ENV)
    assert bilan["envoyees"] == 0 and vus == [] and "illisible" in " ".join(bilan["erreurs"])
    assert json.loads((tmp_path / E.PUSHOVER_ENVOYES).read_text())["3" * 64] == ""


def test_raison_du_refus_pushover_gardee_sans_jeton_ni_cle():
    corps = {"user": "invalid", "errors": ["message cannot be longer than 1024 characters",
                                          f"jeton {ENV['PUSHOVER_APP_TOKEN']} refusé"], "status": 0}

    def refus(req, timeout):
        raise HTTPError(E.PUSHOVER_URL, 400, "Bad Request", {}, io.BytesIO(json.dumps(corps).encode()))
    bilan = E.poster_pushover([alerte()], ENV, refus)
    assert bilan["echecs"] == 1 and bilan["erreurs"][0].startswith("HTTP 400 : message cannot be longer than 1024")
    assert ENV["PUSHOVER_APP_TOKEN"] not in json.dumps(bilan)
