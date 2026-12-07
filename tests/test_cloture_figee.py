"""Clôture figée (07/12/2026) : une clôture Pinnacle lue peu après la détection, au même prix juste, est la copie en
cache de la détection ; elle ne donne pas de CLV."""
from cotes import simulation as S

PARI = {"statut": "gagne", "match_id": "pmu|1", "marche": "RESULTAT_1N2", "periode": "MATCH", "ligne": None,
        "issue": "DOM", "bookmaker": "PMU", "reference": "Pinnacle", "cote": 2.10, "cote_juste": 2.00, "ecart": 0.05,
        "detecte": "2026-12-05T19:30:00+00:00", "lu_reference": "2026-12-05T19:30:00+00:00",
        "debut": "2026-12-05T20:00:00+00:00", "clv": 0.05, "cote_juste_cloture": 2.0,
        "cloture_lue": "2026-12-05T19:45:00+00:00"}


def test_meme_prix_lu_moins_de_20_min_apres_la_detection_ne_mesure_rien():
    assert S.clv_finale(PARI) is None and S.clv_pinnacle(PARI) is None
    assert S.clv_jouable({**PARI, "cote_jouable": 2.05}) is None
    assert S.clv_finale({**PARI, "cote_juste_cloture": 2.0008}) is None          # arrondi : même copie


def test_prix_change_ou_lu_plus_tard_compte():
    change = {**PARI, "cote_juste_cloture": 2.03, "clv": round(2.10 / 2.03 - 1, 4)}
    assert S.clv_finale(change) == change["clv"]
    tard = {**PARI, "detecte": "2026-12-05T19:00:00+00:00", "lu_reference": "2026-12-05T19:00:00+00:00",
            "cloture_lue": "2026-12-05T19:40:00+00:00"}
    assert S.clv_finale(tard) == 0.05


def test_autre_reference_que_pinnacle_garde_sa_propre_cloture():
    p = {**PARI, "reference": "Polymarket"}
    assert S.clv_finale(p) == 0.05


def test_cloture_pinnacle_d_un_pari_d_une_autre_reference():
    p = {**PARI, "reference": "Polymarket", "ecart_pinnacle": 0.05, "cote_juste_cloture_pinnacle": 2.0,
         "cloture_pinnacle_lue": "2026-12-05T19:45:00+00:00"}
    assert S.clv_pinnacle_propre(p) is None                                       # 2,10 / 1,05 = 2,00 : figée
    assert S.clv_pinnacle_propre({**p, "cote_juste_cloture_pinnacle": 1.95}) is not None
    assert S.clv_pinnacle_propre({**p, "ecart_pinnacle": None}) is not None       # inconnu : rien n'est retiré


def test_valeurs_manquantes_ne_retirent_rien():
    assert S.cloture_figee(None, 2.0, "2026-12-05T19:45:00+00:00", 2.0) is False
    assert S.cloture_figee("2026-12-05T19:30:00+00:00", None, "2026-12-05T19:45:00+00:00", 2.0) is False
    assert S.cloture_figee("2026-12-05T19:30:00+00:00", 2.0, "2026-12-05T19:45:00+00:00", 2.0) is True
