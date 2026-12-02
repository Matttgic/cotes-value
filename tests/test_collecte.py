

def test_unibet_refuse_trois_fois_un_essai_par_quart_d_heure():
    from datetime import datetime, timedelta, timezone
    from cotes.pipeline import collecte as C
    t = datetime(2026, 12, 2, 1, tzinfo=timezone.utc)
    refus = {"ok": False, "erreurs": ["accueil HTTP 403"]}
    etat = {}
    for i in range(3):
        assert not C.unibet_en_pause(etat, t)
        etat = C.noter_refus_unibet(etat, refus, t)
    assert etat["refus"] == 3 and C.unibet_en_pause(etat, t + timedelta(minutes=14))
    assert not C.unibet_en_pause(etat, t + timedelta(minutes=16))            # nouvel essai
    assert C.noter_refus_unibet(etat, {"ok": True, "erreurs": []}, t)["refus"] == 0


def test_repli_unibet_filtre_par_age_et_matchs_commences():
    from datetime import datetime, timedelta, timezone
    from cotes.direct import unibet
    from cotes.pipeline import collecte as C
    t = datetime(2026, 12, 2, 1, tzinfo=timezone.utc)
    iso = lambda d: (t + d).isoformat()
    bloc = {"lignes": [{"match_id": 1, "debut": iso(timedelta(hours=2)), "collecte": iso(-timedelta(minutes=5))},
                       {"match_id": 2, "debut": iso(timedelta(hours=2)), "collecte": iso(-timedelta(hours=2))},
                       {"match_id": 3, "debut": iso(-timedelta(minutes=5)), "collecte": iso(-timedelta(minutes=5))}]}
    lignes, meta = unibet._avec_reserve(None, {"ok": False, "erreurs": ["accueil HTTP 403"]}, bloc)
    assert meta["repli_brut"] and len(lignes) == 3                  # le lecteur rend tout, le cycle filtre
    gardees, m = C.repli_reserve(meta["reserve"], t)
    assert [l["match_id"] for l in gardees] == [1] and m["repli"] == 1
