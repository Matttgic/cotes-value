"""Analyse des filtres de prise (scripts/analyse_filtres.py) : périodes de choix et de validation, note prudente."""
from datetime import datetime, timedelta, timezone

from scripts import analyse_filtres as af

T0 = datetime(2026, 11, 1, 12, tzinfo=timezone.utc)


def pari(i: int, jours: float, ecart: float, gagne: bool, bookmaker: str = "PMU", cote: float = 2.0) -> dict:
    t = T0 + timedelta(days=jours)
    debut = t + timedelta(hours=3)
    return {"id": f"p{i}", "detecte": t.isoformat(), "debut": debut.isoformat(), "bookmaker": bookmaker,
            "reference": "Pinnacle", "match_id": f"m{i}", "marche": "VAINQUEUR", "periode": "match", "issue": "1",
            "sport": "football", "cote": cote, "ecart": ecart, "mise": 10.0,
            "statut": "gagne" if gagne else "perdu", "gain": 10.0 * (cote - 1) if gagne else -10.0,
            "cote_juste_cloture": cote / (1 + ecart / 2), "clv": ecart / 2, "cloture_lue": (debut - timedelta(minutes=10)).isoformat()}


def test_tranches_triables_et_lisibles():
    assert af.tranche(3.5, (4, 5, 6, 10), " %") == "01. moins de 4 %"
    assert af.tranche(4.0, (4, 5, 6, 10), " %") == "02. 4–5 %"
    assert af.tranche(12, (4, 5, 6, 10), " %") == "05. 10 % et plus"
    assert af.tranche(1.7, (1.5, 2, 3), "") == "02. 1,5–2"


def test_socle_de_la_regle_et_exclus():
    paris = [pari(1, 0, 0.05, True), pari(2, 0, 0.02, True), pari(3, 0, 0.05, True, cote=6.0),
             pari(4, 0, 0.05, True, bookmaker="Winamax"), {**pari(5, 0, 0.05, True), "statut": "en_cours", "gain": None}]
    L = af.lignes(paris)
    assert [x["bookmaker"] for x in L] == ["PMU"]               # écart < 3 %, cote > 5, Winamax et non réglé : dehors
    assert L[0]["mise"] > 0 and abs(L[0]["gain"] - L[0]["mise"]) < 1e-9     # gain à la mise Kelly (cote 2 : + mise)
    assert abs(L[0]["clv"] - 0.025) < 1e-9


def test_validation_jamais_utilisee_pour_choisir_et_regle_actuelle_en_tete():
    paris = [pari(i, i * 0.1, 0.03 + 0.01 * (i % 5), i % 3 != 0) for i in range(400)]
    rapport = af.analyser(paris, validation_jours=10)
    assert ("**Règle jouée** · écart 4 % et plus · cote 1,00–5,00 · au plus 36 h avant · sans Betclic · sans Polymarket "
            "seul") in rapport
    choix = sum(1 for p in paris if datetime.fromisoformat(p["detecte"]) < T0 + timedelta(days=39.9 - 10))
    assert f"({choix} paris)" in rapport and f"({400 - choix} paris, jamais regardés pour choisir)" in rapport
    assert "| Écart annoncé | Choix : paris | Gain | ROI | CLV |" in rapport


def test_note_prudente():
    s = {"n": 100, "mise": 700.0, "roi": 0.10, "clv": 0.04, "clv_bas": 0.01}
    assert abs(af.note(s, 1.0) - 700 * 0.04) < 1e-9           # min(CLV, ROI)
    assert af.note({**s, "clv_bas": -0.001}, 1.0) is None       # CLV pas sûrement positive : jamais proposée
    assert af.note({**s, "n": 20}, 1.0) is None


def test_audit_complet_sections_et_mises():
    paris = [pari(i, i * 0.1, 0.04 + 0.01 * (i % 8), i % 3 != 0) for i in range(400)]
    rapport = af.auditer(paris, validation_jours=10)
    for titre in ("## 1. Chaque critère", "## 2. Retraits conseillés", "## 3. Élargir ?", "## 4. Winamax",
                  "## 5. Mises : laquelle ?", "| **Kelly ⅛ (actuelle)** |"):
        assert titre in rapport
    x = {"ecart": 0.10, "cote": 2.0, "sources": 3}
    assert abs(af.part_misee(x, 1 / 8, True) - 3 * 0.0815 / 8) < 1e-9       # ⅛ de Kelly sur l'avantage corrigé × 3
    assert af.part_misee({**x, "cote": 1.05}, 1 / 2, False) == 0.05         # garde-fou : 5 % au plus
    L = af.lignes_toutes(paris)
    sans, plein = af.simuler(L, 1 / 8, True, part_avantage=0.0), af.simuler(L, 1 / 2, True, part_avantage=0.0)
    assert sans["moitie"] <= plein["moitie"]                                # sans avantage, miser plus = plus de risque
