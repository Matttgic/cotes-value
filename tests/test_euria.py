"""Page Euria : milieux en value et conversions de freebets calculés à chaque cycle (cotes/euria.py)."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from cotes import euria as E
from cotes import surebets as SB
from cotes.pipeline import reglement as PR

T = datetime(2026, 11, 16, 12, 0, tzinfo=timezone.utc)
ISO = T.isoformat(timespec="seconds")
DEBUT = (T + timedelta(hours=3)).isoformat(timespec="seconds")


def _l(book, mid, marche, issue, cote, ligne=None, dom="Lakers", ext="Celtics", sport="basket"):
    return {"source": book, "bookmaker": book.lower(), "match_id": f"{book.lower()}|{mid}", "sport": sport,
            "ligue": "NBA", "domicile": dom, "exterieur": ext, "debut": DEBUT, "collecte": ISO, "marche": marche,
            "periode": "MATCH", "ligne": ligne, "issue": issue, "cote": cote, "libelle": marche, "lien": None}


def _ref(probas: dict, inverse=False, mid=88):
    return {k: {"match_id": mid, "inverse": inverse, "proba_juste": p, "collecte": ISO} for k, p in probas.items()}


def _cle(marche, ligne, issue):
    return (marche, "MATCH", ligne, issue)


# Totaux : Plus de 210,5 chez Winamax, Moins de 213,5 chez Betclic. Pinnacle : P(Plus 210,5) = 55 %, P(Plus 213,5) = 47 %.
TOTAUX = [_l("Winamax", 1, "TOTAL", "PLUS", 1.95, 210.5), _l("Winamax", 1, "TOTAL", "MOINS", 1.80, 210.5),
          _l("Betclic", 2, "TOTAL", "PLUS", 1.80, 213.5), _l("Betclic", 2, "TOTAL", "MOINS", 2.00, 213.5)]
J_TOTAUX = {_cle("TOTAL", 210.5, "PLUS"): 0.55, _cle("TOTAL", 210.5, "MOINS"): 0.45,
            _cle("TOTAL", 213.5, "PLUS"): 0.47, _cle("TOTAL", 213.5, "MOINS"): 0.53}
# Handicaps : Lakers −3,5 chez Winamax ; Betclic écrit le match à l'envers (Celtics +6,5 = Lakers −6,5 côté extérieur).
HANDICAPS = [_l("Winamax", 1, "HANDICAP", "DOM", 2.10, -3.5),
             _l("Betclic", 2, "HANDICAP", "DOM", 1.95, 6.5, dom="Celtics", ext="Lakers")]


def _index(lignes_winamax: dict, lignes_betclic: dict, betclic_inverse=False):
    return {"Pinnacle": {"winamax|1": _ref(lignes_winamax), "betclic|2": _ref(lignes_betclic, inverse=betclic_inverse)}}


def _calcul(fr, index):
    familles, matchs, _ = SB.candidates(fr, index, T)
    return familles, matchs


def test_milieu_sur_les_totaux():
    """Plus de 210,5 à 1,95 et Moins de 213,5 à 2,00 : milieu de 211 à 213 points, 8 % de chances d'après Pinnacle."""
    out = E.milieux(*_calcul(TOTAUX, _index(J_TOTAUX, J_TOTAUX)), T)
    assert len(out) == 1
    m = out[0]
    assert [(j["bookmaker"], j["issue"], j["ligne"], j["cote"]) for j in m["jambes"]] == [
        ("Winamax", "PLUS", 210.5, 1.95), ("Betclic", "MOINS", 213.5, 2.0)]
    assert (m["de"], m["a"], m["ecart"], m["unite"]) == (211, 213, False, "points")
    assert m["p_milieu"] == pytest.approx(0.08) and m["p_dessous"] == pytest.approx(0.45)
    m1 = 100 * 2.0 / 3.95
    assert m["mises_100"] == [pytest.approx(m1, abs=0.01), pytest.approx(100 - m1, abs=0.01)]
    assert m["esperance_100"] == pytest.approx(m1 * (1.95 * 0.55 - 1) + (100 - m1) * (2.0 * 0.53 - 1), abs=0.01)
    assert m["milieu_100"] == pytest.approx(97.47, abs=0.01) and m["hors_100"] == pytest.approx(-1.27, abs=0.01)
    assert m["match"] == "Lakers – Celtics" and m["reference"] == "Pinnacle"
    assert (m["modele"], m["lignes_connues"], m["en_value"]) == ("pinnacle", 2, True)


def test_milieu_sur_les_handicaps_et_match_ecrit_a_l_envers():
    """Lakers −3,5 (Winamax) et Celtics +6,5 (Betclic, match écrit à l'envers) : les deux gagnent si les Lakers
    gagnent de 4 à 6 points."""
    jw = {_cle("HANDICAP", -3.5, "DOM"): 0.50}
    jb = {_cle("HANDICAP", 6.5, "DOM"): 0.58}                   # dans le sens de Betclic : Celtics +6,5
    m = E.milieux(*_calcul(HANDICAPS, _index(jw, jb, betclic_inverse=True)), T)[0]
    assert [(j["bookmaker"], j["issue"], j["ligne"]) for j in m["jambes"]] == [("Winamax", "DOM", -3.5),
                                                                               ("Betclic", "EXT", -6.5)]
    assert (m["de"], m["a"], m["ecart"], m["bornes"]) == (4, 6, True, [3.5, 6.5])
    assert m["p_milieu"] == pytest.approx(0.08) and m["esperance_100"] > 0


def test_pas_de_milieu_sans_value_ni_cote_juste():
    perdant = [{**l, "cote": round(l["cote"] - 0.30, 2)} for l in TOTAUX]   # deux jambes loin sous leur cote juste
    assert E.milieux(*_calcul(perdant, _index(J_TOTAUX, J_TOTAUX)), T) == []
    presque = [{**l, "cote": round(l["cote"] - 0.15, 2)} for l in TOTAUX]   # −1,5 € pour 100 € : suivi, hors value
    assert [m["en_value"] for m in E.milieux(*_calcul(presque, _index(J_TOTAUX, J_TOTAUX)), T)] == [False]
    sans = {k: v for k, v in J_TOTAUX.items() if k[2] != 213.5}
    assert E.milieux(*_calcul(TOTAUX, _index(sans, sans)), T) == []


def test_tous_les_milieux_en_value_d_un_match_classes_par_esperance():
    fr = [*TOTAUX, _l("Unibet", 3, "TOTAL", "MOINS", 2.05, 212.5)]
    j = {**J_TOTAUX, _cle("TOTAL", 212.5, "MOINS"): 0.50, _cle("TOTAL", 212.5, "PLUS"): 0.50}
    index = _index(J_TOTAUX, J_TOTAUX)
    index["Pinnacle"]["unibet|3"] = _ref(j)
    out = E.milieux(*_calcul(fr, index), T)
    assert len(out) >= 2 and len({m["cle"] for m in out}) == len(out)
    assert out[0]["jambes"][1]["ligne"] == 213.5                            # 8 % de milieu et +6,6 % : le meilleur
    assert all(m["esperance_100"] > 0 for m in out)
    assert [m["esperance_100"] for m in out] == sorted((m["esperance_100"] for m in out), reverse=True)


# 1N2 de football : Pinnacle 48 / 28 / 24 %. Unibet écrit Lille – Lens (à l'envers).
N2 = "RESULTAT_1N2"
FOOT = [_l("Winamax", 1, N2, "DOM", 1.95, dom="Lens", ext="Lille", sport="football"),
        _l("Winamax", 1, N2, "NUL", 3.40, dom="Lens", ext="Lille", sport="football"),
        _l("Winamax", 1, N2, "EXT", 3.90, dom="Lens", ext="Lille", sport="football"),
        _l("Betclic", 2, N2, "DOM", 1.98, dom="Lens", ext="Lille", sport="football"),
        _l("Betclic", 2, N2, "NUL", 3.60, dom="Lens", ext="Lille", sport="football"),
        _l("Betclic", 2, N2, "EXT", 4.10, dom="Lens", ext="Lille", sport="football"),
        _l("Betclic", 2, "DOUBLE_CHANCE", "DRAW_AWAY", 1.85, dom="Lens", ext="Lille", sport="football"),
        _l("Unibet", 3, N2, "DOM", 4.50, dom="Lille", ext="Lens", sport="football")]


def _index_foot():
    sens = {_cle(N2, None, "DOM"): 0.48, _cle(N2, None, "NUL"): 0.28, _cle(N2, None, "EXT"): 0.24,
            _cle("DOUBLE_CHANCE", None, "DRAW_AWAY"): 0.52}
    envers = {_cle(N2, None, "DOM"): 0.24, _cle(N2, None, "NUL"): 0.28, _cle(N2, None, "EXT"): 0.48}
    return {"Pinnacle": {"winamax|1": _ref(sens), "betclic|2": _ref(sens), "unibet|3": _ref(envers, inverse=True)}}


def test_conversions_par_bookmaker():
    """Freebet Winamax : le nul à 3,40, couvert par Lens à 1,98 et Lille à 4,50 : 2,40 × (1 − 0,727) = 65 %."""
    conv = E.conversions(*_calcul(FOOT, _index_foot()), T)
    assert sorted(conv) == ["Betclic", "Unibet", "Winamax"]
    w = conv["Winamax"]
    assert len(w) == 1                                           # un pari par match
    assert [(j["bookmaker"], j["issue"], j["cote"]) for j in w[0]["jambes"]] == [
        ("Winamax", "NUL", 3.4), ("Betclic", "DOM", 1.98), ("Unibet", "EXT", 4.5)]
    assert w[0]["conversion"] == pytest.approx(2.4 * (1 - 1 / 1.98 - 1 / 4.5), abs=1e-4)
    assert w[0]["rembourse"] == pytest.approx(2.4 - 2.65 * (1 / 1.98 + 1 / 4.5), abs=1e-4)
    u = conv["Unibet"][0]
    assert u["jambes"][0]["issue"] == "EXT" and u["conversion"] == pytest.approx(3.5 * (1 - 1 / 1.98 - 1 / 3.6), abs=1e-4)
    assert u["pari"] == "1N2" and u["match"] == "Lens – Lille"


def test_conversion_par_la_double_chance_quand_elle_paie_mieux():
    """Freebet Winamax sur Lens : « nul ou Lille » à 2,20 (1/2,20 = 0,455) couvre mieux que nul + Lille (0,522)."""
    fr = [l for l in FOOT if l["source"] == "Betclic" or (l["source"] == "Winamax" and l["issue"] == "DOM")]
    fr = [l if l["marche"] != "DOUBLE_CHANCE" else {**l, "cote": 2.20} for l in fr]
    idx = _index_foot()
    idx["Pinnacle"]["betclic|2"][_cle("DOUBLE_CHANCE", None, "DRAW_AWAY")]["proba_juste"] = 0.50
    w = E.conversions(*_calcul(fr, idx), T)["Winamax"][0]
    assert [(j["issue"], j["cote"]) for j in w["jambes"]] == [("DOM", 1.95), ("DRAW_AWAY", 2.2)]


def test_cycle_suivi_alerte_et_message(tmp_path):
    from cotes.alertes import promos
    from cotes.alertes.pushover import message_pushover
    from cotes.pipeline.analyse import euria_du_cycle
    idx = _index(J_TOTAUX, J_TOTAUX)
    assert euria_du_cycle(tmp_path, TOTAUX, idx, None, {}, maintenant=T) == {"milieux": 1, "hors_value": 0,
                                                                          "conversions": 2, "archives": 0}
    euria_du_cycle(tmp_path, TOTAUX, idx, None, {}, maintenant=T + timedelta(minutes=5))
    doc = json.loads((tmp_path / "euria.json").read_text())
    assert doc["episodes_milieux"][0]["cycles"] == 2 and len(doc["milieux"]) == 1
    maintenant = T + timedelta(minutes=6)
    a = promos.alertes(tmp_path, {}, {"milieux"}, maintenant)
    assert [x["type"] for x in a] == ["milieu"]
    assert promos.alertes(tmp_path, {a[0]["id"]: ISO}, {"milieux"}, maintenant) == []
    assert promos.alertes(tmp_path, {}, {"surebets"}, maintenant) == []
    assert promos.alertes_milieux(doc, {}, maintenant, seuil=0.07) == []          # espérance 6,6 % sous 7 %
    m = message_pushover(a[0], env={"PUSHOVER_BANKROLL": "1000"}, maintenant=maintenant)
    assert m["title"].startswith("Milieu +6,6 % · Lakers – Celtics")
    assert "Winamax : " in m["message"] and "→ 51 €" in m["message"] and "Milieu (211 à 213 points)" in m["message"]
    assert "Chance du milieu 8,0 %" in m["message"]
    journal = {}
    assert "erreur" in euria_du_cycle(tmp_path, None, idx, None, journal, maintenant=T)
    assert journal["echecs"][0]["etape"] == "euria"


def test_bilan_et_fichier_publie():
    calcul = E.calculer(TOTAUX, _index(J_TOTAUX, J_TOTAUX), T)
    eps = E.suivre({}, calcul["milieux"], T)
    doc = E.publier(calcul, eps, T)
    d = E.publie(doc, {"actuels": [{"suspect": None}, {"suspect": "x"}]}, {"couverts": []}, T + timedelta(minutes=5))
    assert len(d["milieux"]) == 1 and d["autres"] == {"surebets": 1, "boosts_couverts": 0}
    assert d["bilan_milieux"]["7"]["n"] == 1 and d["bilan_milieux"]["7"]["esperance"] == pytest.approx(6.63, abs=0.01)
    assert set(d["conversions"]) == {"Betclic", "Winamax"}
    assert E.publie(doc, None, None, T + timedelta(hours=4))["milieux"] == []           # match commencé
    assert E.publie(None, None, None, T)["milieux"] == []


def test_le_site_publie_euria_json(tmp_path):
    from cotes.site.construction import construire
    calcul = E.calculer(TOTAUX, _index(J_TOTAUX, J_TOTAUX), T)
    (tmp_path / "euria.json").write_text(json.dumps(E.publier(calcul, E.suivre({}, calcul["milieux"], T), T)))
    construire(tmp_path, tmp_path / "site", T + timedelta(minutes=5))
    d = json.loads((tmp_path / "site" / "euria.json").read_text())
    assert len(d["milieux"]) == 1 and set(d["conversions"]) == {"Betclic", "Winamax"} and d["maj"] == ISO


def test_marche_mal_lu_ecarte_des_conversions():
    """Relevé du 16/11 : « Grèce U21 – Islande U21 » chez Unibet, « U21 » lu comme un handicap de +21 ; cotes
    20 / 17 / 6,7 (somme des 1/cote 0,26 : faux surebet de 287 %), sans cote juste. Rien n'est proposé."""
    kw = dict(dom="Grèce U21", ext="Islande U21", sport="football")
    fr = [_l("Unibet", 7, "HANDICAP_3", i, c, ligne=21, **kw) for i, c in (("DOM", 6.7), ("NUL", 17.0), ("EXT", 20.0))]
    idx = {"Pinnacle": {"unibet|7": _ref({_cle("RESULTAT_1N2", None, "DOM"): 0.5}, mid=99)}}
    assert E.conversions(*_calcul(fr, idx), T) == {}
    # probabilités justes qui ne font pas 1 (48 + 28 + 40 %) : marché incohérent, écarté aussi
    assert not E.marche_credible([{"cote": 2.0, "proba_juste": 0.48}, {"cote": 3.5, "proba_juste": 0.28},
                                  {"cote": 2.6, "proba_juste": 0.40}])
    assert E.marche_credible([{"cote": 1.95, "proba_juste": 0.48}, {"cote": 3.4, "proba_juste": 0.28},
                              {"cote": 3.9, "proba_juste": 0.24}])


def test_milieux_regles_pour_le_bilan():
    """Après le match : chaque pari du milieu est réglé aux cotes de la première lecture, le bilan compare le résultat
    à l'espérance. 212 points : milieu tombé ; 220 : hors du milieu."""
    calcul = {"milieux": E.milieux(*_calcul(TOTAUX, _index(J_TOTAUX, J_TOTAUX)), T), "conversions": {}}
    eps = E.suivre({}, calcul["milieux"], T)
    assert E.a_regler(eps, T) == []                                                    # pas encore commencé
    apres = T + timedelta(hours=6)
    (p,) = E.a_regler(eps, apres)
    assert (p["domicile"], p["exterieur"], p["sport"], p["statut"]) == ("Lakers", "Celtics", "basket", "en_cours")
    e = eps[0]
    assert PR.regler_episode(e, {"score": (110, 102), "periodes": [], "libelles": []})
    assert e["tombe"] and e["statuts"] == ["gagne", "gagne"] and e["resultat_100"] == pytest.approx(97.47, abs=0.02)
    assert E.a_regler(eps, apres) == []
    autre = {**e, "id": "b", "cle": "b"}
    for k in ("resultat_100", "tombe", "statuts", "score"):
        autre.pop(k)
    assert PR.regler_episode(autre, {"score": (120, 100), "periodes": [], "libelles": []})
    assert not autre["tombe"] and autre["resultat_100"] == pytest.approx(-1.27, abs=0.02)
    b = E.bilan_regle([e, autre], apres)
    assert b["n"] == 2 and b["tombes"] == 1 and b["tombes_attendus"] == pytest.approx(0.16)
    assert b["resultat"] == pytest.approx(96.2, abs=0.05) and b["esperance"] == pytest.approx(13.26, abs=0.02)
    d = E.publie(E.publier(calcul, [e, autre], apres), None, None, apres)
    assert d["bilan_regle"]["tout"]["n"] == 2 and len(d["regles"]) == 2 and d["regles"][0]["score"] == [110, 102]


def test_stats_tous_les_milieux_regles(tmp_path):
    """euria-stats.json : une ligne par milieu réglé (plus récent d'abord), colonnes nommées, largeur du milieu,
    avance sur le match, référence ; les milieux pas encore réglés n'y sont pas."""
    calcul = {"milieux": E.milieux(*_calcul(TOTAUX, _index(J_TOTAUX, J_TOTAUX)), T), "conversions": {}}
    (e,) = E.suivre({}, calcul["milieux"], T)
    vide = E.stats([e])
    assert vide == {"colonnes": list(E.STATS_COLONNES), "lignes": []}
    assert PR.regler_episode(e, {"score": (110, 102), "periodes": [], "libelles": []})
    s = E.stats([e, {"premier": "x"}])
    (ligne,) = s["lignes"]
    x = dict(zip(s["colonnes"], ligne))
    assert x["sport"] == "basket" and x["marche"] == e["marche"] and x["tombe"] is True and x["match"] == e["match"]
    assert x["largeur"] == e["a"] - e["de"] + 1 and x["resultat_100"] == e["resultat_100"]
    assert x["esperance"] == e["esperance_initiale"] and x["p_milieu"] == e["p_milieu_initiale"]
    assert x["reference"] == e["reference"] and x["avance_h"] > 0 and x["duree_min"] == 0
    assert x["modele"] == e["modele"] == "pinnacle" and e["lignes_connues"] == 2
    assert (e["p_dessous"], e["p_dessus"]) == (pytest.approx(0.45), pytest.approx(0.47))
    from cotes.site.construction import construire
    (tmp_path / "euria.json").write_text(json.dumps(E.publier(calcul, [e], T)))
    construire(tmp_path, tmp_path / "site", T + timedelta(hours=6))
    d = json.loads((tmp_path / "site" / "euria-stats.json").read_text())
    assert d["colonnes"] == list(E.STATS_COLONNES) and len(d["lignes"]) == 1


def test_ancien_milieu_sans_issues_pas_reglable():
    calcul = {"milieux": E.milieux(*_calcul(TOTAUX, _index(J_TOTAUX, J_TOTAUX)), T)}
    e = E.suivre({}, calcul["milieux"], T)[0]
    e.pop("issues")
    assert E.a_regler([e], T + timedelta(hours=6)) == []


def test_reglement_du_cycle_regle_les_milieux(tmp_path):
    """Étape règlement : le score validé par deux sources règle le milieu et réécrit euria.json."""
    from cotes import resultats as RES
    calcul = {"milieux": E.milieux(*_calcul(TOTAUX, _index(J_TOTAUX, J_TOTAUX)), T), "conversions": {}}
    doc = E.publier(calcul, E.suivre({}, calcul["milieux"], T), T)
    apres = T + timedelta(hours=6)
    milieux = E.a_regler(doc["episodes_milieux"], apres)
    enr = [{"source": s, "sport": "basket", "domicile": "Lakers", "exterieur": "Celtics", "debut": DEBUT,
            "score": (110, 102), "periodes": [], "libelles": [], "corners": None} for s in ("espn", "livescore")]
    assert RES.consensus(milieux[0], enr, apres)
    assert PR._regler_milieux(tmp_path, doc, milieux, enr, apres) == {"a_regler": 1, "regles": 1}
    lu = json.loads((tmp_path / "euria.json").read_text())
    assert lu["episodes_milieux"][0]["tombe"] is True


AUTRE = {_cle("VAINQUEUR", None, "DOM"): 0.5}               # match relié à Pinnacle, sans la ligne cherchée


def test_chance_estimee_par_poisson_quand_pinnacle_n_a_qu_une_ligne():
    """Football : Pinnacle n'a que 2,5 buts (Plus 55 %). Moins de 3,5 estimé par Poisson ajusté sur 2,5."""
    fr = [_l("Betclic", 1, "TOTAL", "PLUS", 1.90, 2.5, sport="football"),
          _l("PMU", 2, "TOTAL", "MOINS", 1.45, 3.5, sport="football")]
    j = {_cle("TOTAL", 2.5, "PLUS"): 0.55, _cle("TOTAL", 2.5, "MOINS"): 0.45}
    index = {"Pinnacle": {"betclic|1": _ref(j), "pmu|2": _ref(AUTRE)}}
    m = E.milieux(*_calcul(fr, index), T)[0]
    lam = E._lambda(2.5, 0.55)
    p2 = 1 - E._poisson_queue(lam, 3.5)
    assert m["estime"] is True and m["jambes"][1]["estimee"] is True and "estimee" not in m["jambes"][0]
    assert m["p_milieu"] == pytest.approx(0.55 + p2 - 1, abs=1e-4)
    assert (m["de"], m["a"]) == (3, 3)
    assert m["modele"] == "poisson" and m["en_value"] is (m["esperance_100"] > 0)
    loin = [fr[0], _l("PMU", 2, "TOTAL", "MOINS", 1.10, 5.5, sport="football")]     # 3 buts de la ligne connue
    assert E.milieux(*_calcul(loin, index), T) == []


def test_chance_estimee_par_loi_normale_coherente_sur_cinq_lignes():
    """Basket : moins de LIGNES_NORMALE_MIN (5) lignes → pas d'estimation (anti winner's curse). Sur 5 lignes avec
    sigma >= SIGMA_MIN : régression z(x) sans FACTEUR_SIGMA, p_milieu cohérent S(bas) − S(haut) sur la même courbe,
    suivi mais jamais en value (hors MODELES_FIABLES)."""
    from statistics import NormalDist
    # 2 lignes seulement : pas d'estimation normale
    fr2 = [*TOTAUX[:3], _l("Betclic", 2, "TOTAL", "MOINS", 1.80, 213.5), _l("Unibet", 3, "TOTAL", "MOINS", 1.95, 214.5)]
    idx2 = _index(J_TOTAUX, J_TOTAUX)
    idx2["Pinnacle"]["unibet|3"] = _ref(AUTRE)
    assert all(not m.get("estime") for m in E.milieux(*_calcul(fr2, idx2), T))
    # 5 lignes connues sur une vraie normale N(212, 16) : Moins de 215,5 estimé
    N = NormalDist(212.0, 16.0)
    lignes_pin = [206.5, 209.5, 211.5, 213.5, 214.5]
    j5 = {}
    fr5 = []
    for x in lignes_pin:
        p_plus = round(1 - N.cdf(x), 5)
        j5[_cle("TOTAL", x, "PLUS")] = p_plus
        j5[_cle("TOTAL", x, "MOINS")] = round(1 - p_plus, 5)
        fr5.append(_l("Winamax", 1, "TOTAL", "PLUS", round(1 / p_plus * 0.96, 2), x))
        fr5.append(_l("Betclic", 2, "TOTAL", "MOINS", round(1 / (1 - p_plus) * 0.96, 2), x))
    # On booste Plus 209,5 et on ajoute Moins 215,5 (absent chez Pinnacle)
    fr5[2] = _l("Winamax", 1, "TOTAL", "PLUS", 1.90, 209.5)
    fr5.append(_l("Unibet", 3, "TOTAL", "MOINS", 1.80, 215.5))
    idx5 = _index(j5, j5)
    idx5["Pinnacle"]["unibet|3"] = _ref(AUTRE)
    out = [m for m in E.milieux(*_calcul(fr5, idx5), T) if m["jambes"][1]["ligne"] == 215.5 and m["jambes"][0]["ligne"] == 209.5]
    assert len(out) == 1
    m = out[0]
    assert m["modele"] == "normale" and m["estime"] is True and m["en_value"] is False
    assert m["mu"] == pytest.approx(212.0, abs=0.2) and m["sigma"] == pytest.approx(16.0, abs=0.2)
    assert m["p_milieu"] == pytest.approx(N.cdf(215.5) - N.cdf(209.5), abs=0.002)
    # Sigma effondré (< SIGMA_MIN) : rejeté
    N_petit = NormalDist(212.0, 6.0)
    assert E._survie("basket", "TOTAL", {x: 1 - N_petit.cdf(x) for x in lignes_pin}) is None


def test_echelle_de_lignes_alternatives_ecartee():
    """Plus de 200,5 à 1,13 : avec Moins de 212,5 (12 résultats, une cote sous 1,25) écarté du suivi ; avec Moins de
    210,5 (10 résultats) suivi mais hors jeu (cote < COTE_MIN_JEU et hors_100 < HORS_MIN_JEU)."""
    fr = [_l("Winamax", 1, "TOTAL", "PLUS", 1.13, 200.5), _l("Betclic", 2, "TOTAL", "MOINS", 1.85, 212.5),
          _l("Unibet", 3, "TOTAL", "MOINS", 2.04, 210.5)]
    j = {_cle("TOTAL", 200.5, "PLUS"): 0.90, _cle("TOTAL", 200.5, "MOINS"): 0.10,
         _cle("TOTAL", 212.5, "PLUS"): 0.45, _cle("TOTAL", 212.5, "MOINS"): 0.55,
         _cle("TOTAL", 210.5, "PLUS"): 0.50, _cle("TOTAL", 210.5, "MOINS"): 0.50}
    index = {"Pinnacle": {f"{b}|{i}": _ref(j) for i, b in enumerate(("winamax", "betclic", "unibet"), 1)}}
    out = E.milieux(*_calcul(fr, index), T)
    assert [(m["de"], m["a"]) for m in out] == [(201, 210)] and out[0]["en_value"] is False


def test_modele_des_anciens_milieux():
    assert E.modele({"modele": "normale", "estime": False}) == "normale"
    assert E.modele({"estime": False}) == E.modele({}) == "pinnacle"
    assert E.modele({"estime": True, "sport": "football", "marche": "TOTAL"}) == "poisson"
    assert E.modele({"estime": True, "sport": "basket", "marche": "HANDICAP"}) == "normale"


def test_cote_loin_de_sa_cote_estimee_ecartee():
    fr = [_l("Betclic", 1, "TOTAL", "PLUS", 1.90, 2.5, sport="football"),
          _l("PMU", 2, "TOTAL", "MOINS", 3.00, 3.5, sport="football")]               # ~1,5 attendu : mal lue
    j = {_cle("TOTAL", 2.5, "PLUS"): 0.55, _cle("TOTAL", 2.5, "MOINS"): 0.45}
    index = {"Pinnacle": {"betclic|1": _ref(j), "pmu|2": _ref(AUTRE)}}
    assert E.milieux(*_calcul(fr, index), T) == []


def test_milieux_regles_archives_pour_toujours(tmp_path):
    """25/11 : les réglés restaient parmi les 2000 épisodes de euria.json et disparaissaient du bilan et des Stats quand
    de nouveaux milieux arrivaient. Ils passent dans euria_regles/AAAA-MM.json (mois du match), jamais retirés ;
    l'ancienne archive d'un seul fichier (euria_regles.json) est versée dans les mois puis supprimée."""
    from cotes.pipeline.analyse import euria_du_cycle
    from cotes.site.construction import construire
    idx = _index(J_TOTAUX, J_TOTAUX)
    euria_du_cycle(tmp_path, TOTAUX, idx, None, {}, maintenant=T)
    doc = json.loads((tmp_path / "euria.json").read_text())
    (e,) = doc["episodes_milieux"]
    assert PR.regler_episode(e, {"score": (110, 102), "periodes": [], "libelles": []})
    (tmp_path / "euria.json").write_text(json.dumps(doc))
    ancien = {**e, "cle": "ancien", "id": "ancien", "debut": "2026-10-03T18:00:00+00:00"}
    (tmp_path / "euria_regles.json").write_text(json.dumps({"episodes": [ancien]}))
    apres = T + timedelta(hours=6)
    construire(tmp_path, tmp_path / "site", apres)                       # avant la migration : déjà lue
    assert json.loads((tmp_path / "site" / "euria.json").read_text())["bilan_regle"]["tout"]["n"] == 2
    assert euria_du_cycle(tmp_path, [], idx, None, {}, maintenant=apres)["archives"] == 2
    assert json.loads((tmp_path / "euria.json").read_text())["episodes_milieux"] == []
    assert not (tmp_path / "euria_regles.json").exists()
    nov = json.loads((tmp_path / "euria_regles" / "2026-11.json").read_text())["episodes"]
    octo = json.loads((tmp_path / "euria_regles" / "2026-10.json").read_text())["episodes"]
    assert [x["cle"] for x in nov] == [e["cle"]] and nov[0]["tombe"] is True and [x["cle"] for x in octo] == ["ancien"]
    assert euria_du_cycle(tmp_path, [], idx, None, {}, maintenant=apres)["archives"] == 0     # une fois par clé
    construire(tmp_path, tmp_path / "site", apres + timedelta(days=400))          # rien ne sort de l'archive
    site = json.loads((tmp_path / "site" / "euria.json").read_text())
    assert site["bilan_regle"]["tout"]["n"] == 2 and len(site["regles"]) == 2
    assert len(json.loads((tmp_path / "site" / "euria-stats.json").read_text())["lignes"]) == 2
    # réglé pas encore archivé : gardé dans euria.json et compté une seule fois
    assert len(E.regles_connus({"episodes_milieux": [e]}, nov)) == 1
    assert E.suivre({"episodes_milieux": [e]}, [], apres) == [e]


def test_tous_les_milieux_suivis_300_publies(monkeypatch):
    calcul = E.calculer(TOTAUX, _index(J_TOTAUX, J_TOTAUX), T)
    m = calcul["milieux"][0]
    calcul["milieux"] = [{**m, "cle": f"k{i}", "id": f"k{i}"} for i in range(3)]
    monkeypatch.setattr(E, "MILIEUX_MAX", 2)
    eps = E.suivre({}, calcul["milieux"], T)
    doc = E.publier(calcul, eps, T)
    assert len(doc["milieux"]) == 2 and len(doc["episodes_milieux"]) == 3


def test_plafond_sur_les_seuls_milieux_pas_encore_regles(monkeypatch):
    monkeypatch.setattr(E, "EPISODES_MAX", 2)
    def ep(cle, debut, regle=False):
        x = {"cle": cle, "premier": ISO, "dernier": ISO, "debut": debut}
        return {**x, "resultat_100": 1.0} if regle else x
    eps = [ep("r", "2026-01-01T00:00:00+00:00", True), ep("a", "2026-01-02T00:00:00+00:00"),
           ep("b", "2026-01-04T00:00:00+00:00"), ep("c", "2026-01-03T00:00:00+00:00")]
    garde = E.suivre({"episodes_milieux": eps}, [], T)
    assert sorted(x["cle"] for x in garde) == ["b", "c", "r"]           # « a » : match le plus ancien
    assert sorted(x["cle"] for x in E.suivre({"episodes_milieux": eps}, [], T, {"r"})) == ["b", "c"]
    # à venir : le plus lointain part avant un match commencé depuis moins d'un jour (bientôt réglé)
    eps = [ep("loin", "2026-11-20T00:00:00+00:00"), ep("proche", "2026-11-16T15:00:00+00:00"),
           ep("en_cours", "2026-11-16T10:00:00+00:00")]
    assert sorted(x["cle"] for x in E.suivre({"episodes_milieux": eps}, [], T)) == ["en_cours", "proche"]


# Moins de 213,5 à 1,75 chez Betclic (juste : 1,89) : espérance −0,39 € pour 100 €, milieu « hors value ».
PRESQUE = [_l("Winamax", 1, "TOTAL", "PLUS", 1.95, 210.5), _l("Betclic", 2, "TOTAL", "MOINS", 1.75, 213.5)]


def test_milieux_presque_en_value_suivis_hors_value(tmp_path):
    """Jusqu'à −2 € pour 100 € (SEUIL_SUIVI), les milieux sont suivis, réglés, archivés et dans les Stats, marqués hors
    value ; jamais affichés, alertés ni comptés dans le bilan de la page. Devenu value, un milieu est réglé aux cotes
    de sa première lecture en value."""
    from cotes.alertes import promos
    from cotes.pipeline.analyse import euria_du_cycle
    idx = _index(J_TOTAUX, J_TOTAUX)
    (m,) = E.milieux(*_calcul(PRESQUE, idx), T)
    assert m["esperance_100"] == pytest.approx(-0.39, abs=0.01) and m["en_value"] is False
    assert euria_du_cycle(tmp_path, PRESQUE, idx, None, {}, maintenant=T) == {
        "milieux": 0, "hors_value": 1, "conversions": 0, "archives": 0}
    doc = json.loads((tmp_path / "euria.json").read_text())
    (e,) = doc["episodes_milieux"]
    assert doc["milieux"] == [] and e["en_value"] is False and "value_depuis" not in e
    assert promos.alertes(tmp_path, {}, {"milieux"}, T + timedelta(minutes=1)) == []
    d = E.publie(doc, None, None, T)
    assert d["bilan_milieux"]["7"]["n"] == 0 and d["bilan_regle"]["tout"]["en_attente"] == 0
    # réglé : dans les Stats (en_value faux), pas dans le bilan
    assert PR.regler_episode(e, {"score": (110, 102), "periodes": [], "libelles": []})
    s = E.stats([e])
    assert dict(zip(s["colonnes"], s["lignes"][0]))["en_value"] is False
    d = E.publie({"episodes_milieux": [e]}, None, None, T + timedelta(hours=6))
    assert d["bilan_regle"]["tout"]["n"] == 0 and d["regles"] == []
    # hors value puis value : instantané de la value (cotes, espérance), première lecture gardée
    (v,) = E.milieux(*_calcul(TOTAUX, idx), T)
    (h,) = E.suivre({}, [m], T)
    (x,) = E.suivre({"episodes_milieux": [h]}, [v], T + timedelta(minutes=5))
    assert x["en_value"] is True and x["esperance_initiale"] == v["esperance_100"] and x["cotes"] == [1.95, 2.0]
    assert x["premier"] == ISO and x["value_depuis"] == (T + timedelta(minutes=5)).isoformat(timespec="seconds")
    (y,) = E.suivre({"episodes_milieux": [x]}, [m], T + timedelta(minutes=10))      # repasse hors value : gardé
    assert y["en_value"] is True and y["esperance_derniere"] == m["esperance_100"]


def test_plafond_hors_value_d_abord(monkeypatch):
    monkeypatch.setattr(E, "EPISODES_MAX", 1)
    a_venir = "2026-11-17T00:00:00+00:00"
    eps = [{"cle": "v", "premier": ISO, "dernier": ISO, "debut": a_venir, "en_value": True},
           {"cle": "h", "premier": ISO, "dernier": ISO, "debut": "2026-11-16T15:00:00+00:00", "en_value": False}]
    assert [x["cle"] for x in E.suivre({"episodes_milieux": eps}, [], T)] == ["v"]


def _ref_lignes(probas: dict, inverse=False, mid=7, **champs):
    """Lignes d'une référence comme l'index les garde : la ligne de la référence (son sens), sous la clé du match
    français."""
    return {k: {"marche": k[0], "periode": k[1], "ligne": k[2], "issue": k[3], "match_id": mid, "inverse": inverse,
                "proba_juste": p, "collecte": ISO, "domicile": "Lakers", "exterieur": "Celtics", **champs}
            for k, p in probas.items()}


def test_ligne_prise_chez_une_autre_reference():
    """Pinnacle n'a que 210,5 ; Matchbook a 210,5 (d'accord à 1 point près) et 213,5 : la chance de Moins de 213,5
    vient de Matchbook, milieu en value. Désaccord de plus de 3 points sur la ligne commune : Matchbook écarté."""
    pin = {k: v for k, v in J_TOTAUX.items() if k[2] == 210.5}
    mb = {**J_TOTAUX, _cle("TOTAL", 210.5, "PLUS"): 0.56, _cle("TOTAL", 210.5, "MOINS"): 0.44}
    index = {"Pinnacle": {"winamax|1": _ref(pin), "betclic|2": _ref(pin)},
             "Matchbook": {"winamax|1": _ref_lignes(mb), "betclic|2": _ref_lignes(mb)}}
    (m,) = E.calculer(TOTAUX, index, T)["milieux"]
    assert (m["modele"], m["autre_reference"], m["en_value"], m["estime"]) == ("autre_reference", "Matchbook", True, False)
    assert m["p_milieu"] == pytest.approx(0.55 + 0.53 - 1) and m["jambes"][1]["reference"] == "Matchbook"
    assert m["jambes"][1]["proba_juste"] == pytest.approx(0.53)
    loin = {**mb, _cle("TOTAL", 210.5, "PLUS"): 0.60, _cle("TOTAL", 210.5, "MOINS"): 0.40}
    index["Matchbook"] = {"winamax|1": _ref_lignes(loin), "betclic|2": _ref_lignes(loin)}
    assert E.calculer(TOTAUX, index, T)["milieux"] == []
    vieux = {k: {**v, "collecte": (T - timedelta(minutes=11)).isoformat()} for k, v in _ref_lignes(mb).items()}
    index["Matchbook"] = {"winamax|1": vieux, "betclic|2": vieux}                       # lue il y a plus de 10 min
    assert E.calculer(TOTAUX, index, T)["milieux"] == []


def test_autre_reference_ecrite_a_l_envers():
    """Matchbook écrit « Celtics – Lakers » : Celtics −2,5 chez lui = Celtics (extérieur) à +2,5 dans le sens du pivot."""
    index = {"Pinnacle": {"winamax|1": _ref({_cle("HANDICAP", -3.5, "DOM"): 0.5})},
             "Matchbook": {"winamax|1": {_cle("HANDICAP", 2.5, "EXT"): {
                 "marche": "HANDICAP", "periode": "MATCH", "ligne": -2.5, "issue": "DOM", "match_id": 7, "inverse": True,
                 "proba_juste": 0.4, "collecte": ISO, "domicile": "Celtics", "exterieur": "Lakers"}}}}
    assert E.autres_references(index, T) == {("Pinnacle", 88, "HANDICAP", "MATCH"): {
        "Matchbook": {2.5: {"EXT": [{"proba_juste": 0.4}]}}}}


def _lj(book, mid, issue, cote, ligne, joueur="I. Zubac", stat="Rebounds"):
    return {**_l(book, mid, f"JOUEUR:{stat}", issue, cote, ligne), "joueur": joueur}


def test_milieu_sur_un_joueur():
    """Zubac : Plus de 6,5 rebonds (Winamax) et Moins de 8,5 (Unibet). Pinnacle n'a que 6,5 : 8,5 estimée par Poisson
    (suivi, pas en value) ; Pinnacle a les deux lignes : en value."""
    from cotes.joueurs import cle_joueur
    cj = cle_joueur("I. Zubac")
    def k(ligne, issue):
        return ("JOUEUR:Rebounds", "MATCH", ligne, issue, cj)
    fr = [_lj("Winamax", 1, "PLUS", 1.75, 6.5), _lj("Unibet", 3, "MOINS", 1.55, 8.5)]
    une = {k(6.5, "PLUS"): 0.60, k(6.5, "MOINS"): 0.40}
    index = {"Pinnacle": {"winamax|1": _ref(une), "unibet|3": _ref(une)}}
    (m,) = E.calculer(fr, index, T)["milieux"]
    p2 = 1 - E._poisson_queue(E._lambda(6.5, 0.60), 8.5)
    assert (m["modele"], m["en_value"], m["joueur"], m["cle_joueur"], m["unite"]) == (
        "poisson_joueur", False, "I. Zubac", cj, "rebonds")
    assert (m["de"], m["a"]) == (7, 8) and m["p_milieu"] == pytest.approx(0.60 + p2 - 1, abs=1e-4)
    assert [j["pari"] for j in m["jambes"]] == ["I. Zubac : plus de 6,5 rebonds", "I. Zubac : moins de 8,5 rebonds"]
    deux = {**une, k(8.5, "PLUS"): 0.36, k(8.5, "MOINS"): 0.64}
    index = {"Pinnacle": {"winamax|1": _ref(deux), "unibet|3": _ref(deux)}}
    (m,) = E.calculer(fr, index, T)["milieux"]
    assert (m["modele"], m["en_value"], m["p_milieu"]) == ("pinnacle", True, pytest.approx(0.24))
    autre = [_lj("Unibet", 3, "MOINS", 1.55, 8.5, joueur="Kawhi Leonard")]            # autre joueur : pas de milieu
    assert E.calculer([fr[0], *autre], index, T)["milieux"] == []
    # suivi puis réglé par la feuille de match (paris fictifs de cotes/props_papier.py)
    (e,) = E.suivre({}, [m], T)
    assert (e["joueur"], e["cle_joueur"]) == ("I. Zubac", cj)
    apres = T + timedelta(hours=6)
    assert E.a_regler([e], apres) == []
    ((x, jambes),) = E.paris_joueurs_a_regler([e], apres)
    assert x is e and [(j["issue"], j["ligne"], j["stat"]) for j in jambes] == [("PLUS", 6.5, "Rebounds"),
                                                                              ("MOINS", 8.5, "Rebounds")]
    assert not E.regler_joueur(e, jambes) and "resultat_100" not in e
    for j in jambes:
        j.update(statut="gagne", stat_reelle=7)
    assert E.regler_joueur(e, jambes) and e["tombe"] is True and e["score"] == [7]
    assert e["resultat_100"] == pytest.approx(e["milieu_100"], abs=0.02)
    assert E.paris_joueurs_a_regler([e], apres) == []
    s = dict(zip(E.STATS_COLONNES, E.stats([e])["lignes"][0]))
    assert s["joueur"] == "I. Zubac" and s["modele"] == "pinnacle"


def test_milieu_avec_un_pari_vbet_suivi_jamais_en_value():
    """Vbet est lu pour les données seulement (NON_JOUES) : le milieu est suivi mais jamais affiché ni alerté."""
    fr = [TOTAUX[0], _l("Vbet", 2, "TOTAL", "MOINS", 2.00, 213.5)]
    index = _index(J_TOTAUX, J_TOTAUX)
    index["Pinnacle"]["vbet|2"] = _ref(J_TOTAUX)
    (m,) = E.milieux(*_calcul(fr, index), T)
    assert m["esperance_100"] > 0 and (m["jouable"], m["en_value"]) == (False, False)
    (e,) = E.suivre({}, [m], T)
    assert e["jouable"] is False and e["en_value"] is False
    (m,) = E.milieux(*_calcul(TOTAUX, _index(J_TOTAUX, J_TOTAUX)), T)
    assert (m["jouable"], m["en_value"]) == (True, True)


def test_filtres_phase_a_jeu():
    """Phase A (04/12) : OlyBet exclu du jeu, Polymarket exclu (pivot ou autre_reference), hockey retiré de Poisson,
    football TOTAL_DOM suivi mais hors jeu, espérance < 0,5 % hors jeu."""
    # OlyBet : suivi mais pas en_value
    fr_oly = [TOTAUX[0], _l("OlyBet", 2, "TOTAL", "MOINS", 2.00, 213.5)]
    idx_oly = {"Pinnacle": {"winamax|1": _ref(J_TOTAUX), "olybet|2": _ref(J_TOTAUX)}}
    (m,) = E.milieux(*_calcul(fr_oly, idx_oly), T)
    assert (m["jouable"], m["en_value"]) == (False, False)
    # Polymarket seul : suivi mais pas en_value
    idx_poly = {"Polymarket": {"winamax|1": _ref(J_TOTAUX), "betclic|2": _ref(J_TOTAUX)}}
    (m,) = E.milieux(*_calcul(TOTAUX, idx_poly), T)
    assert m["modele"] == "pinnacle" and m["en_value"] is False
    # Polymarket en autre_reference : suivi mais pas en_value
    pin = {k: v for k, v in J_TOTAUX.items() if k[2] == 210.5}
    idx_ar = {"Pinnacle": {"winamax|1": _ref(pin), "betclic|2": _ref(pin)},
              "Polymarket": {"winamax|1": _ref_lignes(J_TOTAUX), "betclic|2": _ref_lignes(J_TOTAUX)}}
    (m,) = E.calculer(TOTAUX, idx_ar, T)["milieux"]
    assert (m["modele"], m["autre_reference"], m["en_value"]) == ("autre_reference", "Polymarket", False)
    # Hockey TOTAL : plus estimé par Poisson
    fr_h = [_l("Betclic", 1, "TOTAL", "PLUS", 1.90, 5.5, sport="hockey"),
            _l("PMU", 2, "TOTAL", "MOINS", 1.55, 6.5, sport="hockey")]
    idx_h = {"Pinnacle": {"betclic|1": _ref({_cle("TOTAL", 5.5, "PLUS"): 0.55, _cle("TOTAL", 5.5, "MOINS"): 0.45}),
                          "pmu|2": _ref(AUTRE)}}
    assert E.milieux(*_calcul(fr_h, idx_h), T) == []
    # Football TOTAL_DOM : estimé par Poisson mais pas en_value (seul football TOTAL est validé)
    fr_dom = [_l("Betclic", 1, "TOTAL_DOM", "PLUS", 1.90, 1.5, sport="football"),
              _l("PMU", 2, "TOTAL_DOM", "MOINS", 1.50, 2.5, sport="football")]
    idx_dom = {"Pinnacle": {"betclic|1": _ref({_cle("TOTAL_DOM", 1.5, "PLUS"): 0.55, _cle("TOTAL_DOM", 1.5, "MOINS"): 0.45}),
                            "pmu|2": _ref(AUTRE)}}
    (m,) = E.milieux(*_calcul(fr_dom, idx_dom), T)
    assert m["modele"] == "poisson" and m["en_value"] is False


def test_mise_milieu_kelly_et_plafonds():
    """Mise ¼ Kelly plafonnée à 10 % de la bankroll et à 1,5 % de perte hors milieu."""
    # Freeroll (hors >= 0) -> plafond 10 % BR = 100 €
    assert E.mise_milieu({"esperance_100": 5.0, "milieu_100": 102.0, "hors_100": 1.0}, 1000) == 100
    # Peu cher (hors = −4 €, EV = +2 %, milieu = +96 %) : ¼ Kelly = 13 % -> plafonné à 10 % = 100 €
    assert E.mise_milieu({"esperance_100": 2.0, "milieu_100": 96.0, "hors_100": -4.0}, 1000) == 100
    # Moyen (hors = −10 €, EV = +2 %, milieu = +90 %) : ¼ Kelly = 5,56 % = 56 € (risque hors 5,60 € <= 15 €)
    assert E.mise_milieu({"esperance_100": 2.0, "milieu_100": 90.0, "hors_100": -10.0}, 1000) == 56
    # Cher avec grosse EV (hors = −35 €, EV = +5 %, milieu = +50 %) : plafond risque hors 1,5 % / 0,35 = 4,29 % = 43 €
    assert E.mise_milieu({"esperance_100": 5.0, "milieu_100": 50.0, "hors_100": -35.0}, 1000) == 43


def test_alerte_un_seul_milieu_par_match_et_seuil_1_pct():
    """alertes_milieux : seuil 1 % par défaut, un seul milieu (le meilleur) par match, bloqué si le match a déjà été alerté."""
    from cotes.alertes import promos
    fr = [*TOTAUX, _l("Unibet", 3, "TOTAL", "MOINS", 2.05, 212.5)]
    j = {**J_TOTAUX, _cle("TOTAL", 212.5, "MOINS"): 0.50, _cle("TOTAL", 212.5, "PLUS"): 0.50}
    idx = _index(J_TOTAUX, J_TOTAUX)
    idx["Pinnacle"]["unibet|3"] = _ref(j)
    calcul = E.calculer(fr, idx, T)
    assert len(calcul["milieux"]) >= 2
    doc = E.publier(calcul, E.suivre({}, calcul["milieux"], T), T)
    a = promos.alertes_milieux(doc, {}, T + timedelta(minutes=2))
    assert len(a) == 1 and a[0]["jambes"][1]["ligne"] == 213.5                  # le meilleur du match
    # Match déjà alerté sur une autre paire de lignes : aucune 2e alerte sur le même match
    assert promos.alertes_milieux(doc, {f'milieu:Pinnacle|88|TOTAL|MATCH|210.5|212.5|{ISO}': ISO},
                                  T + timedelta(minutes=2)) == []


def test_milieux_dynamiques_garanti_et_ev_positif(tmp_path):
    """Couverture en milieu sur un pari HANDICAP/TOTAL déjà pris : freeroll garanti (hors >= 0), couverture +EV,
    rejet même bookmaker / OlyBet / couverture trop margée, et alerte Pushover dédiée."""
    from cotes.alertes import promos
    from cotes.alertes.pushover import message_pushover
    # 1. Freeroll garanti : pari initial Winamax Plus 210,5 @ 2,05, Betclic propose Moins 213,5 @ 2,05
    fr = [_l("Betclic", 2, "TOTAL", "MOINS", 2.05, 213.5),
          _l("Winamax", 1, "TOTAL", "MOINS", 2.15, 213.5),                       # même bookmaker -> ignoré
          _l("OlyBet", 4, "TOTAL", "MOINS", 2.20, 213.5)]                        # OlyBet -> ignoré
    idx = {"Pinnacle": {"betclic|2": _ref(J_TOTAUX), "winamax|1": _ref(J_TOTAUX), "olybet|4": _ref(J_TOTAUX)}}
    pari_init = {"id": "p1", "bookmaker": "Winamax", "match_id": "winamax|1", "sport": "basket",
                 "domicile": "Lakers", "exterieur": "Celtics", "debut": DEBUT, "marche": "TOTAL",
                 "periode": "MATCH", "ligne": 210.5, "issue": "PLUS", "cote": 2.05, "statut": "en_cours",
                 "mise_kelly": 25.0}
    calcul = E.calculer(fr, idx, T, paris_ouverts=[pari_init])
    (d,) = calcul["milieux_dynamiques"]
    assert d["garanti"] is True and d["couverture"]["bookmaker"] == "Betclic"
    assert (d["de"], d["a"]) == (211, 213) and d["hors_100"] == pytest.approx(2.5, abs=0.05)
    assert d["milieu_100"] == pytest.approx(105.0, abs=0.1) and d["ratio_couverture"] == pytest.approx(1.0)
    # Alerte Pushover + message
    doc = E.publier(calcul, [], T)
    (tmp_path / "euria.json").write_text(json.dumps(doc))
    a = promos.alertes(tmp_path, {}, {"milieux"}, T + timedelta(minutes=2))
    assert [x["type"] for x in a] == ["milieu_dynamique"]
    msg = message_pushover(a[0], env={"PUSHOVER_BANKROLL": "1000"}, maintenant=T + timedelta(minutes=2))
    assert msg["title"].startswith("Milieu garanti +2,5 % · Lakers – Celtics")
    assert "Pari pris : Winamax" in msg["message"] and "Couverture : Betclic" in msg["message"] and "garanti." in msg["message"]
    assert promos.alertes(tmp_path, {a[0]["id"]: ISO}, {"milieux"}, T + timedelta(minutes=2)) == []
    # 2. Couverture non garantie mais peu chère +EV (hors = −2,5 €, EV > 1 %, marge couverture >= −3 %)
    fr_ev = [_l("Betclic", 2, "TOTAL", "MOINS", 1.88, 213.5)]                     # juste 1/0,53 = 1,887 -> ecart = −0,36 %
    pari_ev = {**pari_init, "id": "p2", "cote": 2.02, "match_id": "inconnu|99"}   # teste aussi le repli par noms d'équipes
    idx_ev = {"Pinnacle": {"betclic|2": _ref(J_TOTAUX)}}
    (d2,) = E.calculer(fr_ev, idx_ev, T, paris_ouverts=[pari_ev])["milieux_dynamiques"]
    assert d2["garanti"] is False and d2["hors_100"] > E.HORS_MIN_DYNAMIQUE and d2["esperance_100"] >= E.ESPERANCE_MIN_DYNAMIQUE
    msg2 = message_pushover({**d2, "type": "milieu_dynamique"}, env={"PUSHOVER_BANKROLL": "1000"}, maintenant=T)
    assert msg2["title"].startswith("Couverture milieu +")
    # 3. Couverture trop margée (ecart < −3 %) et non garantie -> ignorée
    fr_marge = [_l("Betclic", 2, "TOTAL", "MOINS", 1.75, 213.5)]                  # ecart = −7,25 %
    assert E.calculer(fr_marge, idx_ev, T, paris_ouverts=[pari_ev])["milieux_dynamiques"] == []


def test_bilan_et_stats_relus_avec_filtres_phase_a():
    """publie() et stats() relisent les archives avec les règles Phase A et un seul milieu par match : un ancien
    milieu normal biaisé ou une cote < 1,35 sort du bilan et passe hors value dans les Stats."""
    bon1 = {"cle": "Pinnacle|88|TOTAL|MATCH|210.5|213.5", "id": "a1", "premier": ISO, "debut": DEBUT,
            "sport": "basket", "marche": "TOTAL", "periode": "MATCH", "de": 211, "a": 213, "reference": "Pinnacle",
            "bookmakers": ["Betclic", "Winamax"], "cotes": [1.95, 2.0], "esperance_initiale": 6.0,
            "p_milieu_initiale": 0.08, "hors_100": -1.27, "milieu_100": 97.47, "resultat_100": 97.47,
            "tombe": True, "estime": False, "en_value": True}
    bon2_meme_match = {**bon1, "cle": "Pinnacle|88|TOTAL|MATCH|210.5|212.5", "id": "a2", "esperance_initiale": 2.0}
    vieux_normal = {**bon1, "cle": "Pinnacle|99|HANDICAP|MATCH|-5.5|-2.5", "id": "n1", "estime": True, "en_value": True}
    cote_basse = {**bon1, "cle": "Pinnacle|77|TOTAL|MATCH|200.5|210.5", "id": "c1", "cotes": [1.15, 2.0], "hors_100": -25.0}
    d = E.publie({}, None, None, T + timedelta(hours=6), archive=[bon1, bon2_meme_match, vieux_normal, cote_basse])
    assert d["bilan_regle"]["tout"]["n"] == 1 and d["regles"][0]["id"] == "a1"
    s = E.stats([bon1, vieux_normal, cote_basse])
    par_id = {dict(zip(s["colonnes"], l))["esperance"] if False else i: dict(zip(s["colonnes"], l))["en_value"]
              for i, l in enumerate(s["lignes"])}
    assert sum(par_id.values()) == 1


