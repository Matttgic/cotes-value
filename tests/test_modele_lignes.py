"""Cote juste estimée des lignes que Pinnacle ne cote pas (cotes/modele_lignes.py, 08/12/2026)."""
from cotes import comparaison, euria, modele_lignes
from cotes.simulation import REFERENCES_OBSERVEES, motif_hors_jeu

LU = "2026-12-08T10:00:00+00:00"
DEBUT = "2026-12-08T20:00:00+00:00"


def _pin(marche: str, lignes: dict[float, float], periode: str = "TEMPS_REG", sport: str = "football",
         haut: str = "PLUS", bas: str = "MOINS") -> dict:
    """{clé: ligne Pinnacle} : {ligne: P(issue haute)}."""
    out = {}
    for ligne, p in lignes.items():
        for issue, q in ((haut, p), (bas, 1 - p)):
            out[(marche, periode, ligne, issue)] = {
                "proba_juste": q, "collecte": LU, "domicile": "A", "exterieur": "B", "match_id": 9,
                "inverse": False, "score_association": 1.0, "sport": sport, "debut": DEBUT, "age_cache_s": 30}
    return out


def _fr(marche: str, ligne: float, issue: str, cote: float = 2.0, sport: str = "football",
        periode: str = "TEMPS_REG") -> dict:
    return {"source": "Winamax", "match_id": "m1", "sport": sport, "marche": marche, "periode": periode,
            "ligne": ligne, "issue": issue, "cote": cote, "collecte": LU, "debut": DEBUT,
            "domicile": "A", "exterieur": "B"}


def test_total_football_par_poisson():
    index = {"Pinnacle": {"m1": _pin("TOTAL", {2.5: 0.55})}}
    est, resume = modele_lignes.estimer(index, [_fr("TOTAL", 3.5, "PLUS"), _fr("TOTAL", 3.5, "MOINS")])
    plus, moins = est["m1"][("TOTAL", "TEMPS_REG", 3.5, "PLUS")], est["m1"][("TOTAL", "TEMPS_REG", 3.5, "MOINS")]
    attendu = euria._poisson_queue(euria._lambda(2.5, 0.55), 3.5)
    assert abs(plus["proba_juste"] - attendu) < 1e-6 and 0.2 < attendu < 0.4
    assert abs(plus["proba_juste"] + moins["proba_juste"] - 1) < 1e-5
    assert plus["source"] == "Modèle" and plus["modele"] == "poisson" and plus["lignes_pinnacle"] == [2.5]
    assert plus["collecte"] == LU and plus["match_id"] == 9
    assert resume == {"lignes": 2, "par_modele": {"poisson": 2}, "matchs": 1}
    assert "Modèle" not in index                                    # l'index partagé n'est pas modifié


def test_ligne_deja_cotee_par_une_reference_ignoree():
    index = {"Pinnacle": {"m1": _pin("TOTAL", {2.5: 0.55})},
             "Matchbook": {"m1": {("TOTAL", "TEMPS_REG", 3.5, "PLUS"): {"proba_juste": 0.3, "collecte": LU}}}}
    est, _ = modele_lignes.estimer(index, [_fr("TOTAL", 3.5, "PLUS"), _fr("TOTAL", 2.5, "PLUS")])
    assert est == {}                       # 3,5 : Matchbook la cote ; 2,5 : Pinnacle la cote


def test_exclusions():
    pin = {"Pinnacle": {"m1": {**_pin("TOTAL", {2.5: 0.55}),
                               **_pin("HANDICAP", {-0.5: 0.6}, haut="DOM", bas="EXT")}}}
    lignes = [_fr("TOTAL", 3.0, "PLUS"),                          # ligne entière : remboursement possible
              _fr("TOTAL", 5.5, "PLUS"),                          # trop loin de 2,5 (plus de 2 buts)
              _fr("HANDICAP", -1.5, "DOM"),                       # handicap du football : pas de modèle
              _fr("TOTAL", 3.5, "PLUS", sport="hockey"),          # hockey exclu
              _fr("TOTAL", 3.5, "PLUS", periode="MT1")]           # période que Pinnacle ne cote pas
    assert modele_lignes.estimer(pin, lignes)[0] == {}
    assert modele_lignes.estimer({}, [_fr("TOTAL", 3.5, "PLUS")])[0] == {}   # match sans Pinnacle


def test_basket_par_loi_normale_et_moins_de_cinq_lignes():
    # Total de basket : moyenne 220, écart-type 15 (P(X > L) = 1 − Φ((L − 220) / 15)).
    from statistics import NormalDist
    N = NormalDist(220, 15)
    lignes = {L: 1 - N.cdf(L) for L in (210.5, 215.5, 220.5, 225.5, 230.5)}
    index = {"Pinnacle": {"m1": _pin("TOTAL", lignes, sport="basket")}}
    est, _ = modele_lignes.estimer(index, [_fr("TOTAL", 223.5, "PLUS", sport="basket")])
    r = est["m1"][("TOTAL", "TEMPS_REG", 223.5, "PLUS")]
    assert r["modele"] == "normale" and abs(r["proba_juste"] - (1 - N.cdf(223.5))) < 0.005
    peu = {"Pinnacle": {"m1": _pin("TOTAL", dict(list(lignes.items())[:4]), sport="basket")}}
    assert modele_lignes.estimer(peu, [_fr("TOTAL", 223.5, "PLUS", sport="basket")])[0] == {}


def test_handicap_basket_sens_francais():
    from statistics import NormalDist
    N = NormalDist(5, 12)                  # écart domicile − extérieur
    # domicile à h gagne si X > −h : P(DOM, h) = 1 − Φ(−h)
    lignes = {h: 1 - N.cdf(-h) for h in (-10.5, -7.5, -4.5, -1.5, 2.5)}
    index = {"Pinnacle": {"m1": _pin("HANDICAP", lignes, sport="basket", haut="DOM", bas="EXT")}}
    est, _ = modele_lignes.estimer(index, [_fr("HANDICAP", -5.5, "DOM", sport="basket"),
                                           _fr("HANDICAP", -5.5, "EXT", sport="basket")])
    dom = est["m1"][("HANDICAP", "TEMPS_REG", -5.5, "DOM")]["proba_juste"]
    ext = est["m1"][("HANDICAP", "TEMPS_REG", -5.5, "EXT")]["proba_juste"]
    assert abs(dom - (1 - N.cdf(5.5))) < 0.005 and abs(dom + ext - 1) < 1e-5


def test_comparaison_donne_un_pari_modele_observe():
    pin = _pin("TOTAL", {2.5: 0.55})
    francais = [_fr("TOTAL", 3.5, "PLUS", cote=3.6)]
    index = {"Pinnacle": {"m1": pin}}
    est, _ = modele_lignes.estimer(index, francais)
    opps = comparaison.comparer(francais, {"Pinnacle": [], "Modèle": []}, index={**index, "Modèle": est},
                                hors_consensus={"Modèle"})
    assert [o["reference"] for o in opps] == ["Modèle"]
    o = opps[0]
    assert o["ecart"] > 0.04 and o["cote_reference"] is None and not o.get("sources")
    assert "Modèle" in REFERENCES_OBSERVEES
    assert motif_hors_jeu({**o, "detecte": LU, "debut": DEBUT}, 0) is not None
