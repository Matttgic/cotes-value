"""Règle de prise figée du 14/11/2026 (cotes/regle_principale.py) : appliquée à la prise et à tous les bilans du site."""
from datetime import datetime, timezone

import pytest

from cotes.simulation import motif_hors_regle, placer

BASE = {"reference": "Pinnacle", "bookmaker": "PMU", "sport": "football", "marche": "RESULTAT_1N2", "cote": 2.2,
        "ecart": 0.04, "detecte": "2026-11-20T10:00:00+00:00", "debut": "2026-11-20T18:00:00+00:00"}


def test_motifs():
    assert motif_hors_regle(BASE) is None
    assert motif_hors_regle({**BASE, "cote": 5.01}) == "cote > 5"
    assert motif_hors_regle({**BASE, "cote": 5.0}) is None
    assert motif_hors_regle({**BASE, "ecart": 0.0299}) == "écart < 3 %"
    assert motif_hors_regle({**BASE, "ecart": 0.03}) is None
    assert motif_hors_regle({**BASE, "bookmaker": "Winamax"}) == "Winamax"            # avant sa reprise du 1/12
    assert motif_hors_regle({**BASE, "bookmaker": "Winamax", "detecte": "2026-12-01T18:00:00+00:00",
                             "debut": "2026-12-01T20:00:00+00:00"}) is None
    assert motif_hors_regle({**BASE, "bookmaker": "Winamax", "detecte": None}) == "Winamax"
    assert motif_hors_regle({**BASE, "bookmaker": "OlyBet"}) == "OlyBet"
    assert motif_hors_regle({**BASE, "sport": "volley"}) is None                 # exclusions du 19/11 retirées
    assert motif_hors_regle({**BASE, "sport": "basket", "marche": "TOTAL"}) is None
    assert motif_hors_regle({**BASE, "sport": "basket", "marche": "TOTAL_DOM"}) is None
    assert motif_hors_regle({**BASE, "debut": "2026-11-21T10:00:00+00:00"}) is None          # 24 h pile
    assert motif_hors_regle({**BASE, "debut": "2026-11-21T10:00:01+00:00"}) == "plus de 24 h avant le match"
    assert motif_hors_regle({"cote": None, "ecart": None}) is None                           # rien de mesuré : gardé


def test_placer_ne_prend_plus_les_paris_hors_regle():
    maintenant = datetime(2026, 11, 20, 10, tzinfo=timezone.utc)
    o = {**BASE, "detecte": maintenant.isoformat(), "lu_reference": maintenant.isoformat(), "match_id": "pmu|1",
         "domicile": "A", "exterieur": "B", "periode": "MATCH", "ligne": None, "issue": "1", "pari": "A",
         "cote_juste": 2.2 / 1.04}
    assert placer([{**o, "bookmaker": "Winamax"}], [], maintenant) == []
    assert len(placer([{**o, "sport": "volley"}], [], maintenant)) == 1
    # 24 à 36 h avant le match : pris et joué depuis le 3/12 (hors règle figée à 24 h) ; au-delà de 36 h : pas pris.
    from cotes.simulation import motif_hors_jeu, observe
    loin = placer([{**o, "debut": "2026-11-21T12:00:00+00:00"}], [], maintenant)
    assert len(loin) == 1 and not observe(loin[0]) and motif_hors_jeu(loin[0]) is None
    assert motif_hors_regle(loin[0]) == "plus de 24 h avant le match"
    assert motif_hors_jeu({**loin[0], "debut": "2026-11-21T22:01:00+00:00"}) == "plus de 36 h avant le match"
    assert placer([{**o, "debut": "2026-11-21T22:01:00+00:00"}], [], maintenant) == []
    assert [p["bookmaker"] for p in placer([o], [], maintenant)] == ["PMU"]


def test_regle_jouee_ecart_4_et_betclic_observe():
    from cotes.simulation import motif_hors_jeu, observe
    apres = {**BASE, "detecte": "2026-12-01T10:00:00+00:00", "debut": "2026-12-01T18:00:00+00:00",
             "ecart": 0.05, "bookmaker": "PMU"}
    assert motif_hors_jeu(apres) is None and not observe(apres)
    assert motif_hors_jeu({**apres, "ecart": 0.0399}) == "écart < 4 % (observé)"
    assert motif_hors_jeu({**apres, "ecart": 0.04}) is None
    assert motif_hors_jeu({**apres, "bookmaker": "Betclic"}) == "Betclic (observé)"
    assert observe({**apres, "bookmaker": "Betclic"}) and not observe({**apres, "bookmaker": "Winamax"})
    assert motif_hors_jeu({**apres, "bookmaker": "Winamax"}) == "Winamax"              # hors règle avant sa reprise
    avant = {**apres, "detecte": "2026-11-29T10:00:00+00:00", "debut": "2026-11-29T18:00:00+00:00"}
    assert motif_hors_jeu({**avant, "ecart": 0.035}) == "écart < 4 % (observé)"        # même règle pour le passé


def test_jeu_du_1_12_betclic_a_10_pourcent_et_winamax_a_2_sources():
    from cotes.simulation import compteur_sources, motif_hors_jeu, observe
    apres = {**BASE, "detecte": "2026-12-02T10:00:00+00:00", "debut": "2026-12-02T18:00:00+00:00", "ecart": 0.05}
    betclic = {**apres, "bookmaker": "Betclic"}
    assert motif_hors_jeu(betclic) == "Betclic (observé)" and observe(betclic)
    assert motif_hors_jeu({**betclic, "ecart": 0.0999}) == "Betclic (observé)"
    assert motif_hors_jeu({**betclic, "ecart": 0.10}) is None and not observe({**betclic, "ecart": 0.10})
    avant = {**betclic, "ecart": 0.12, "detecte": "2026-12-01T10:00:00+00:00", "debut": "2026-12-01T18:00:00+00:00"}
    assert motif_hors_jeu(avant) is None                                     # même règle pour le passé
    winamax = {**apres, "bookmaker": "Winamax"}
    assert motif_hors_jeu(winamax) == "Winamax, 1 source (observé)" and observe(winamax)
    assert motif_hors_jeu(winamax, 1) == "Winamax, 1 source (observé)"
    assert motif_hors_jeu(winamax, 2) is None and not observe(winamax, 3)
    assert motif_hors_jeu({**winamax, "ecart": 0.035}, 2) == "écart < 4 % (observé)"
    cle = {"match_id": "w|1", "marche": "RESULTAT_1N2", "periode": "MATCH", "ligne": None, "issue": "1"}
    paris = [{**winamax, **cle, "reference": "Pinnacle"}, {**winamax, **cle, "reference": "Polymarket"},
             {**winamax, **cle, "issue": "2", "reference": "Pinnacle"}, {**winamax, "reference": "Pinnacle"}]
    n = compteur_sources(paris)
    assert [n(p) for p in paris] == [2, 2, 1, 1]


def test_placer_reprend_winamax_apres_le_1_12():
    maintenant = datetime(2026, 12, 2, 10, tzinfo=timezone.utc)
    o = {**BASE, "bookmaker": "Winamax", "detecte": maintenant.isoformat(), "lu_reference": maintenant.isoformat(),
         "debut": "2026-12-02T18:00:00+00:00", "match_id": "winamax|1", "domicile": "A", "exterieur": "B",
         "periode": "MATCH", "ligne": None, "issue": "1", "pari": "A", "cote_juste": 2.2 / 1.05, "ecart": 0.05}
    assert [p["bookmaker"] for p in placer([o], [], maintenant)] == ["Winamax"]


def test_betfair_reference_observee_apres_le_30_11():
    from cotes.simulation import motif_hors_jeu, observe
    apres = {**BASE, "detecte": "2026-12-02T10:00:00+00:00", "debut": "2026-12-02T18:00:00+00:00", "ecart": 0.05}
    assert motif_hors_jeu({**apres, "reference": "Betfair"}) == "référence Betfair (observé)"
    assert observe({**apres, "reference": "Betfair"}) and motif_hors_jeu(apres) is None
    octobre = {**BASE, "reference": "Betfair", "detecte": "2026-10-10T10:00:00+00:00",
               "debut": "2026-10-10T18:00:00+00:00"}
    assert motif_hors_jeu(octobre) == "référence Betfair (observé)"           # même règle pour le passé


def test_polymarket_seul_observe():
    from cotes.simulation import motif_hors_jeu, observe
    apres = {**BASE, "reference": "Polymarket", "detecte": "2026-12-04T10:00:00+00:00",
             "debut": "2026-12-04T18:00:00+00:00", "ecart": 0.08}
    assert motif_hors_jeu(apres) == "Polymarket seul (observé)" and observe(apres)
    assert motif_hors_jeu(apres, 1) == "Polymarket seul (observé)"
    assert motif_hors_jeu(apres, 2) is None and not observe(apres, 2)          # confirmé par une 2ᵉ référence : joué
    assert motif_hors_jeu({**apres, "reference": "Pinnacle"}) is None          # Pinnacle seul reste joué
    avant = {**apres, "detecte": "2026-11-02T10:00:00+00:00", "debut": "2026-11-02T18:00:00+00:00"}
    assert motif_hors_jeu(avant) == "Polymarket seul (observé)"                 # même règle pour le passé


@pytest.mark.regle_mise
def test_mise_minimale_4_euros_pour_1000():
    from cotes.simulation import MISE_MIN_JEU, mise_conseillee, motif_hors_jeu
    p = {**BASE, "detecte": "2026-12-04T10:00:00+00:00", "debut": "2026-12-04T18:00:00+00:00", "cote": 2.0}
    petit, gros = {**p, "ecart": 0.05}, {**p, "ecart": 0.10}
    assert MISE_MIN_JEU == 4.0 and mise_conseillee(petit) < 4 <= mise_conseillee(gros)
    assert motif_hors_jeu(petit) == "mise < 4 € (observé)" and motif_hors_jeu(gros) is None
    assert motif_hors_jeu(petit, 2) is None                     # 2 sources : mise doublée, au-dessus de 4 €


def test_matchbook_nouveaux_sports_seul_observe():
    """Matchbook en basket, hockey, football américain (lus depuis le 08/12/2026) : observé seul, joué à 2 références."""
    from cotes.simulation import motif_hors_jeu
    p = {**BASE, "reference": "Matchbook", "detecte": "2026-12-09T10:00:00+00:00",
         "debut": "2026-12-09T18:00:00+00:00", "ecart": 0.08, "sport": "basket"}
    assert motif_hors_jeu(p) == "Matchbook basket seul (observé)"
    assert motif_hors_jeu(p, 2) is None
    assert motif_hors_jeu({**p, "sport": "football"}) is None                 # football et tennis : comme avant
