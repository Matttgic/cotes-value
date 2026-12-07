"""Cote jouable (cote relue ~3 min après la décision), CLV à ce prix et cote minimale au seuil de jeu (06/12/2026)."""
import pytest

from cotes import simulation as S

PARI = {"statut": "en_cours", "match_id": "pmu|1", "marche": "RESULTAT_1N2", "periode": "MATCH", "ligne": None,
        "issue": "DOM", "bookmaker": "PMU", "reference": "Pinnacle", "cote": 2.10, "cote_juste": 2.00,
        "detecte": "2026-12-05T10:00:00+00:00", "decide_le": "2026-12-05T10:01:00+00:00",
        "debut": "2026-12-05T20:00:00+00:00"}


def ligne(t: str, cote: float) -> dict:
    return {"match_id": "pmu|1", "marche": "RESULTAT_1N2", "periode": "MATCH", "ligne": None, "issue": "DOM",
            "collecte": t, "cote": cote}


def test_cote_jouable_au_premier_releve_3_min_apres_la_decision_et_une_seule_fois():
    p = dict(PARI)
    S.suivre_prix([p], [ligne("2026-12-05T10:03:00+00:00", 2.08)])           # 2 min après : trop tôt
    assert "cote_jouable" not in p and p["prix_revu"] == 2.08
    S.suivre_prix([p], [ligne("2026-12-05T10:04:30+00:00", 2.05)])           # 3 min 30 après
    assert (p["cote_jouable"], p["cote_jouable_le"]) == (2.05, "2026-12-05T10:04:30+00:00")
    S.suivre_prix([p], [ligne("2026-12-05T10:08:00+00:00", 1.95)])           # gardée telle quelle
    assert p["cote_jouable"] == 2.05 and p["prix_revu"] == 1.95


def test_cote_jouable_inconnue_au_dela_de_15_min():
    p = dict(PARI)
    S.suivre_prix([p], [ligne("2026-12-05T10:20:00+00:00", 2.05)])
    assert "cote_jouable" not in p and p["prix_revu"] == 2.05


def test_clv_jouable_contre_la_meme_cloture_pinnacle():
    p = {**PARI, "statut": "gagne", "cote_jouable": 2.05, "clv": 0.05, "cloture_lue": "2026-12-05T19:50:00+00:00"}
    # clôture juste = 2,10 / 1,05 = 2,00 ; au prix jouable 2,05 : +2,5 %
    assert S.clv_pinnacle(p) == 0.05 and S.clv_jouable(p) == pytest.approx(0.025)
    assert S.clv_jouable({**p, "cote_jouable": None}) is None
    autre = {**p, "reference": "Polymarket", "cote_juste_cloture_pinnacle": 2.0,
             "cloture_pinnacle_lue": "2026-12-05T19:50:00+00:00"}
    assert S.clv_jouable(autre) == pytest.approx(0.025)


def test_jouable_au_prix_selon_l_ecart_de_jeu():
    assert S.jouable_au_prix({**PARI, "cote_jouable": 2.08}) is True        # 2,00 × 1,04
    assert S.jouable_au_prix({**PARI, "cote_jouable": 2.07}) is False
    assert S.jouable_au_prix(PARI) is None


def test_cote_min_jeu():
    assert S.cote_min_jeu(2.0, "PMU") == 2.08
    assert S.cote_min_jeu(1.2, "PMU") == 1.30                                # plancher
    assert S.cote_min_jeu(None, "PMU") is None and S.cote_min_jeu(0.9, "PMU") is None


@pytest.mark.regle_betclic
def test_cote_min_jeu_betclic():
    assert S.ecart_min_jeu("Betclic") == 0.10 and S.cote_min_jeu(2.0, "Betclic") == 2.2


def test_bilan_joue_par_semaine():
    from scripts import bilan_joue
    p = {**PARI, "statut": "gagne", "mise": 10.0, "gain": 11.0, "cote_jouable": 2.09, "clv": 0.05,
         "cloture_lue": "2026-12-05T19:50:00+00:00"}
    bas = {**p, "cote_jouable": 2.05}                                       # sous 2,08 : hors seuil
    (s,) = bilan_joue.semaines([p, bas], {id(p): 8.0, id(bas): 4.0}, 1000.0)
    assert (s["semaine"], s["paris"], s["mises"], s["hors_seuil"]) == ("2026-11-30", 2, 12.0, 1)
    assert s["gain"] == pytest.approx(13.2) and s["jouable"] == [pytest.approx(0.045)]
    assert bilan_joue.moyenne([]) == "—" and bilan_joue.moyenne([0.01]) == "+1,0 % (1)"


@pytest.mark.regle_mise
def test_regle_fraiche_observee():
    from scripts import bilan_joue
    frais = {**PARI, "statut": "gagne", "ecart": 0.05, "age_prix_pinnacle_s": 40}
    double = {**frais, "detecte": "2026-12-05T10:05:00+00:00"}                # même cote française, plus tard
    ancien = {**frais, "match_id": "pmu|2", "age_prix_pinnacle_s": 90}
    geny = {**frais, "match_id": "pmu|3", "bookmaker": "Genybet"}
    poly = {**frais, "match_id": "pmu|4", "reference": "Polymarket"}
    grand = {**frais, "match_id": "pmu|5", "ecart": 0.10}
    joues, mises = bilan_joue.paris_frais([frais, double, ancien, geny, poly, grand])
    assert joues == [frais, grand]
    assert mises == {id(frais): 0.0, id(grand): 9.26}     # Kelly ⅛ : 2,49 € (sous 4 €) ; 125 × 8,15 % / 1,10
    assert bilan_joue.jouable_frais({**frais, "cote_jouable": 2.06}) is True    # 2,00 × 1,03
    assert bilan_joue.jouable_frais({**frais, "cote_jouable": 2.05}) is False
    assert bilan_joue.jouable_frais(frais) is None
