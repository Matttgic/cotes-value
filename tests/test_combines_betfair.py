"""Combinés « résultat et total », « résultat et les deux équipes marquent » et score exact en sets : cotés par
Betfair (Match Odds and Over/Under, Match Odds and BTTS, Set Betting), lus chez Betclic (02/12/2026)."""
from cotes import comparaison, controle, marches, reglement
from cotes.direct import betclic, betfair
from cotes.pulsescore import traduire

T = "2026-12-02T10:00:00+00:00"
DEBUT = "2026-12-03T18:00:00+00:00"


def _betclic(nom, sels, sport="football", dom="Lyon", ext="Nice"):
    mk = {"nom": nom, "selections": [{"nom": n, "cote": c} for n, c in sels]}
    ev = {"eventId": "1", "home": dom, "away": ext, "startTime": DEBUT,
          "markets": betclic.marches_pulse(mk, dom, ext, sport)}
    return traduire(ev, "betclic", sport, T)


def _betfair(type_marche, issues, sport="football", dom="Lyon", ext="Nice"):
    interne, periode, ligne = betfair.regle(type_marche, sport)
    brut = [{"source": "betfair", "bookmaker": "betfair", "sport": sport, "match_id": "bf|1", "domicile": dom,
             "exterieur": ext, "debut": DEBUT, "collecte": T, "cle_marche": "betfair|1", "marche": interne,
             "periode": periode, "ligne": ligne, "issue": betfair._issue(interne, nom, dom, ext),
             "achat": [{"price": a, "liquidity": 50}], "vente": [{"price": v, "liquidity": 50}]}
            for nom, a, v in issues]
    assert all(l["issue"] for l in brut)
    return comparaison.reference_echange(brut, "Betfair")


def test_resultat_et_total_de_bout_en_bout():
    ref = _betfair("MATCH_ODDS_AND_OU_25", [("Lyon/Over 2.5 Goals", 3.0, 3.1), ("Lyon/Under 2.5 Goals", 4.6, 4.8),
                                            ("The Draw/Over 2.5 Goals", 14, 15), ("The Draw/Under 2.5 Goals", 4.4, 4.5),
                                            ("Nice/Over 2.5 Goals", 6.0, 6.2), ("Nice/Under 2.5 Goals", 9.0, 9.4)])
    fr = _betclic("Résultat & Nombre total de buts", [("Lyon & Plus de 2,5 buts", 3.9), ("Lyon & Moins de 2,5 buts", 4.1),
                                                     ("Nul & Moins de 2,5 buts", 3.9)])
    assert {(l["marche"], l["ligne"], l["issue"]) for l in fr} == {
        ("RESULTAT_TOTAL", 2.5, "DOM/PLUS"), ("RESULTAT_TOTAL", 2.5, "DOM/MOINS"), ("RESULTAT_TOTAL", 2.5, "NUL/MOINS")}
    ops = comparaison.comparer([l for l in fr if l["issue"] == "DOM/PLUS"], {"Betfair": ref})
    assert len(ops) == 1 and ops[0]["reference"] == "Betfair" and ops[0]["ecart"] > 0.1
    assert comparaison.libelle_pari(ops[0]).startswith("Lyon et plus de 2,5 buts")
    p = {"marche": "RESULTAT_TOTAL", "periode": "MATCH", "issue": "DOM/PLUS", "ligne": 2.5}
    assert reglement.regler(p, {"MATCH": (2, 1)}) == "gagne"
    assert reglement.regler(p, {"MATCH": (1, 0)}) == "perdu"
    assert reglement.regler(p, {"MATCH": (1, 2)}) == "perdu"
    assert reglement.regler({**p, "issue": "NUL/MOINS"}, {"MATCH": (1, 1)}) == "gagne"
    inv = marches.inverser({"marche": "RESULTAT_TOTAL", "issue": "DOM/PLUS", "ligne": 2.5, "periode": "MATCH",
                            "domicile": "Lyon", "exterieur": "Nice"})
    assert inv["issue"] == "EXT/PLUS"


def test_resultat_et_les_deux_equipes_marquent():
    ref = _betfair("MATCH_ODDS_AND_BTTS", [("Lyon/Yes", 4.0, 4.2), ("Lyon/No", 3.2, 3.3), ("The Draw/Yes", 5.0, 5.2),
                                           ("The Draw/No", 9.0, 9.4), ("Nice/Yes", 7.0, 7.4), ("Nice/No", 8.0, 8.6)])
    p = {l["issue"]: l["proba_juste"] for l in ref}
    assert {"DOM/YES", "DOM/NO", "NUL/YES", "NUL/NO", "EXT/YES", "EXT/NO"} <= set(p)
    # « Lyon ou nul et les deux équipes marquent » = Lyon/oui + nul/oui (PMU, Betclic double chance)
    assert abs(p["HOME_DRAW/YES"] - (p["DOM/YES"] + p["NUL/YES"])) < 1e-6 and "HOME_AWAY/NO" in p
    fr = _betclic("Résultat & les 2 équipes marquent", [("Lyon & Oui", 5.2), ("Lyon & Non", 3.0),
                                                       ("Nice et les 2 équipes ne marquent pas", 7.0)])
    assert {l["issue"] for l in fr} == {"DOM/YES", "DOM/NO", "EXT/NO"}
    ops = comparaison.comparer(fr, {"Betfair": ref})
    assert [o["issue"] for o in ops] == ["DOM/YES"]
    assert "les deux équipes marquent : oui" in comparaison.libelle_pari(ops[0])
    p = {"marche": "RESULTAT_BTTS", "periode": "MATCH", "issue": "DOM/YES", "ligne": None}
    assert reglement.regler(p, {"MATCH": (2, 1)}) == "gagne"
    assert reglement.regler(p, {"MATCH": (1, 0)}) == "perdu"


def test_score_exact_en_sets_au_tennis():
    ref = _betfair("SET_BETTING", [("2 - 0", 2.2, 2.3), ("2 - 1", 4.4, 4.6), ("1 - 2", 5.5, 5.8), ("0 - 2", 4.0, 4.2)],
                   "tennis", "Sinner", "Alcaraz")
    fr = _betclic("Score Final Sets", [("Sinner 2-0", 2.5), ("Sinner 2-1", 4.2), ("Alcaraz 2-1", 5.4), ("Alcaraz 2-0", 3.9)],
                  "tennis", "Sinner", "Alcaraz")
    assert {(l["marche"], l["issue"]) for l in fr} == {("CORRECT_SCORE", s) for s in ("2-0", "2-1", "1-2", "0-2")}
    assert [o["issue"] for o in comparaison.comparer(fr, {"Betfair": ref})] == ["2-0"]
    p = {"marche": "CORRECT_SCORE", "periode": "MATCH", "issue": "2-1", "ligne": None, "sport": "tennis"}
    assert reglement.regler(p, {"MATCH": (2, 1)}) == "gagne"
    assert reglement.regler(p, {"MATCH": (2, 0)}) == "perdu"


def test_controle_des_intitules_par_les_bourses_pour_ces_seuls_marches():
    ref = _betfair("MATCH_ODDS_AND_BTTS", [("Lyon/Yes", 4.0, 4.2), ("Lyon/No", 3.2, 3.3), ("The Draw/Yes", 5.0, 5.2),
                                           ("The Draw/No", 9.0, 9.4), ("Nice/Yes", 7.0, 7.4), ("Nice/No", 8.0, 8.6)])
    fr = _betclic("Résultat & les 2 équipes marquent", [("Lyon & Oui", 3.6), ("Lyon & Non", 3.0)])
    index = comparaison.indexer(fr, {"Betfair": ref})
    assert controle.mesurer(fr, {}, secours=index) and not controle.mesurer(fr, {})
    autre = [{**fr[0], "marche": "RESULTAT_1N2", "issue": "DOM"}]          # marché coté par Pinnacle : pas de secours
    assert not controle.mesurer(autre, {}, secours=index)


def _pmu(libelle, dom="Arsenal", ext="Brighton"):
    from cotes.direct import pmu
    off = {"eventId": 1, "criterion": {"label": libelle, "englishLabel": ""}, "betOfferType": {"englishName": "Yes/No"},
           "outcomes": [{"label": "Oui", "type": "OT_YES", "odds": 2600, "status": "OPEN"},
                        {"label": "Non", "type": "OT_NO", "odds": 1450, "status": "OPEN"}]}
    e = pmu.evenement_depuis({"id": 1, "homeName": dom, "awayName": ext}, [off])
    ev = {"eventId": "1", "home": dom, "away": ext, "startTime": DEBUT, "markets": e["markets"] if e else []}
    return [(l["marche"], l["ligne"], l["issue"]) for l in traduire(ev, "pmu", "football", T)]


def test_combines_pmu_seul_le_oui_a_son_equivalent():
    assert _pmu("Arsenal gagne et les deux équipes marquent") == [("RESULTAT_BTTS", None, "DOM/YES")]
    assert _pmu("Brighton gagne ou match nul et plus de 2,5 buts dans le match") == [
        ("RESULTAT_TOTAL", 2.5, "DRAW_AWAY/PLUS")]
    assert _pmu("L'une des équipes gagne et les deux équipes marquent") == [("RESULTAT_BTTS", None, "HOME_AWAY/YES")]
    assert _pmu("L'une des équipes gagne et plus de 3,5 buts dans le match") == [("RESULTAT_TOTAL", 3.5, "HOME_AWAY/PLUS")]
    assert _pmu("Chelsea gagne et les deux équipes marquent") == []                # autre équipe : ignoré
    assert _pmu("Arsenal gagne au moins l'une des mi-temps") == []


def test_double_chance_et_combine_betclic_regle_et_libelle():
    fr = _betclic("Double chance & les deux équipes marquent", [("Lyon ou Nul & Oui", 2.9), ("Lyon ou Nice & Non", 2.2)])
    assert {l["issue"] for l in fr} == {"HOME_DRAW/YES", "HOME_AWAY/NO"}
    fr = _betclic("Double chance & nombre de buts", [("Lyon ou Nul & Plus de 2,5 buts", 2.4), ("Nul ou Nice & Moins de 2,5", 2.6)])
    assert {(l["ligne"], l["issue"]) for l in fr} == {(2.5, "HOME_DRAW/PLUS"), (2.5, "DRAW_AWAY/MOINS")}
    p = {"marche": "RESULTAT_TOTAL", "periode": "MATCH", "issue": "HOME_DRAW/PLUS", "ligne": 2.5,
         "domicile": "Lyon", "exterieur": "Nice"}
    assert reglement.regler(p, {"MATCH": (2, 2)}) == "gagne" and reglement.regler(p, {"MATCH": (1, 2)}) == "perdu"
    assert reglement.regler({**p, "issue": "HOME_AWAY/PLUS"}, {"MATCH": (2, 2)}) == "perdu"
    assert comparaison.libelle_pari(p).startswith("Lyon ou nul et plus de 2,5 buts")
    assert marches.inverser(p)["issue"] == "DRAW_AWAY/PLUS"
    assert comparaison.libelle_pari({"marche": "HANDICAP", "periode": "MATCH", "issue": "DOM", "ligne": -1.5,
                                     "domicile": "Lyon", "exterieur": "Nice"}).startswith("Lyon -1,5")


def test_formats_betclic_releves_le_2_12():
    fr = _betclic("Double chance & nombre de buts", [("Young Boys / FC Bâle & + de 2,5", 2.1), ("Young Boys / Nul & - de 2,5", 2.4),
                                                    ("Nul / FC Bâle & + de 3,5", 4.0)], "football", "Young Boys", "FC Bâle")
    # une ligne à une seule issue (3,5) n'est pas un marché : écartée
    assert {(l["ligne"], l["issue"]) for l in fr} == {(2.5, "HOME_AWAY/PLUS"), (2.5, "HOME_DRAW/MOINS")}
    fr = _betclic("Double chance & les deux équipes marquent", [("Young Boys / FC Bâle & Oui", 2.0), ("Young Boys / Nul & Non", 2.4)],
                  "football", "Young Boys", "FC Bâle")
    assert {l["issue"] for l in fr} == {"HOME_AWAY/YES", "HOME_DRAW/NO"}
    fr = _betclic("Résultat & les 2 équipes marquent", [("Victoire de Dortmund et les 2 équipes marquent (t. rég)", 3.5),
                                                       ("Match nul et les 2 équipes marquent (t. rég)", 4.4),
                                                       ("J. Burkardt décisif (t. rég)", 2.0)], "football", "Dortmund", "Mainz")
    assert {l["issue"] for l in fr} == {"DOM/YES", "NUL/YES"}
