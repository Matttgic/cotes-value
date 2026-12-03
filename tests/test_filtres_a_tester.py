"""TRJ, limite Pinnacle, mouvement de Pinnacle et mise Kelly : mesures descriptives, jamais des critères de prise."""
from datetime import datetime, timedelta, timezone

import pytest

from cotes import mouvement
from cotes.comparaison import comparer, taux_retour
from cotes.marches import cle
from cotes.simulation import bilan, bilan_filtres, mise_kelly
from tests.test_controle import ligne


def test_taux_retour_marche_complet_seulement():
    assert taux_retour([{"issue": "PLUS", "cote": 1.9}, {"issue": "MOINS", "cote": 1.9}]) == pytest.approx(.95)
    assert taux_retour([{"issue": "PLUS", "cote": 1.9}]) is None                     # marché incomplet
    assert taux_retour([{"issue": "PLUS", "cote": 1.9}, {"issue": "PLUS", "cote": 1.9}]) is None
    assert taux_retour([{"issue": "PLUS", "cote": 1.9}, {"issue": "MOINS", "cote": 1.0}]) is None
    trois = [{"issue": i, "cote": 3.0} for i in ("DOM", "NUL", "EXT")]
    assert taux_retour(trois) == 1.0
    assert taux_retour([{"issue": i, "cote": 1.5} for i in ("HOME_DRAW", "HOME_AWAY", "DRAW_AWAY")]) is None


def test_comparer_note_trj_et_limite_pinnacle():
    fr = [ligne(cote=2.4, issue="PLUS"), ligne(cote=1.5, issue="MOINS")]
    index = {"Pinnacle": {"m1": {}}}
    for l in fr:
        p = .5 if l["issue"] == "PLUS" else .5
        index["Pinnacle"]["m1"][cle(l)] = {**l, "proba_juste": p, "cote": 2.0, "mise_max": 1500.0,
                                           "marge_pinnacle": .03}
    o = [x for x in comparer(fr, {"Pinnacle": []}, index=index) if x["issue"] == "PLUS"][0]
    assert o["trj_bookmaker"] == pytest.approx(1 / (1 / 2.4 + 1 / 1.5), abs=1e-4)
    assert o["limite_pinnacle"] == 1500.0 and o["marge_pinnacle"] == .03


def test_mouvement_ancre_mesure_apres_dix_minutes_et_se_renouvelle():
    t0 = datetime(2026, 10, 25, 12, 0, tzinfo=timezone.utc)
    ancres = {}
    assert mouvement.mettre_a_jour(ancres, {"a": .50, "b": .40}, t0) == {}
    assert mouvement.mettre_a_jour(ancres, {"a": .55}, t0 + timedelta(minutes=5)) == {}      # trop court
    assert "b" not in ancres                                                                  # ligne disparue oubliée
    m = mouvement.mettre_a_jour(ancres, {"a": .55}, t0 + timedelta(minutes=20))
    assert m["a"] == (.1, 1200)                                                               # p +10 % en 20 min
    mouvement.mettre_a_jour(ancres, {"a": .56}, t0 + timedelta(minutes=61))
    assert ancres["a"][0] == .56                                                              # ancre renouvelée


def test_mouvement_annote_sans_lever_si_chemin_absent(tmp_path):
    assert mouvement.annoter([], {}, None, datetime.now(timezone.utc)) == {"actif": False}
    r = mouvement.annoter([], {}, tmp_path / "x" / "ancres.json.gz", datetime.now(timezone.utc))
    assert r["actif"] and r["ancres"] == 0


def test_mise_kelly_fractionnee_et_plafonnee():
    assert mise_kelly({"cote": 2.0, "ecart": .04}) == 10.0           # 1000 × ¼ × 0,04 / 1
    assert mise_kelly({"cote": 3.0, "ecart": .10}) == 12.5
    assert mise_kelly({"cote": 1.5, "ecart": .20}) == 20.0           # plafond 2 % de 1000 €
    assert mise_kelly({"cote": 2.0, "ecart": None}) == 0.0 and mise_kelly({"cote": 1.0, "ecart": .1}) == 0.0


BASE = {"simulation": "A", "mise": 10, "reference": "Pinnacle", "marche": "VAINQUEUR", "periode": "MATCH",
        "ligne": None, "joueur": None, "cote": 2.0, "ecart": .04, "bookmaker": "PMU", "issue": "DOM",
        "detecte": "2026-10-07T15:00:00+00:00", "debut": "2026-10-07T18:00:00+00:00",
        "cloture_lue": "2026-10-07T17:50:00+00:00"}


def test_bilan_kelly_proportionnel_au_gain():
    gagne = {**BASE, "match_id": "w|1", "statut": "gagne", "gain": 10.0, "clv": .05}
    perdu = {**BASE, "match_id": "w|2", "statut": "perdu", "gain": -10.0, "clv": -.01, "cote": 3.0, "ecart": .10}
    b = bilan([gagne, perdu])["A|Pinnacle"]
    # mise des alertes (Kelly ⅛ corrigé) : 125 × 1,01 % / 1 = 1,26 € ; 125 × 8,15 % / 2 = 5,09 €
    assert b["mises_kelly"] == pytest.approx(6.35)
    assert b["gains_kelly"] == pytest.approx(1.26 - 5.09)             # gain réel × mise Kelly / mise fixe
    assert b["roi_kelly"] == round(-3.83 / 6.35, 4)


def test_bilan_filtres_tranches_et_anciens_paris_exclus():
    a = {**BASE, "match_id": "w|1", "statut": "gagne", "gain": 10.0, "clv": .05, "trj_bookmaker": .95,
         "limite_pinnacle": 1500.0, "mouvement_pinnacle": .03}
    b = {**BASE, "match_id": "w|2", "statut": "perdu", "gain": -10.0, "clv": -.02, "trj_bookmaker": .90,
         "limite_pinnacle": 200.0, "mouvement_pinnacle": -.02}
    ancien = {**BASE, "match_id": "w|3", "statut": "gagne", "gain": 10.0, "clv": .05}          # sans mesure
    f = bilan_filtres([a, b, ancien])
    trj = {t["tranche"]: t for t in f["trj"]["tranches"]}
    assert f["trj"]["n_mesures"] == 2
    assert trj["94 – 96 %"]["n"] == 1 and trj["94 – 96 %"]["gains"] == 10.0 and trj["94 – 96 %"]["clv_positifs"] == 1
    assert trj["< 92 %"]["roi"] == -1.0
    lim = {t["tranche"]: t for t in f["limite"]["tranches"]}
    assert lim["1 000 – 2 999 €"]["n"] == 1 and lim["< 300 €"]["n"] == 1
    mou = {t["tranche"]: t for t in f["mouvement"]["tranches"]}
    assert mou["Cote Pinnacle en baisse ≥ 2 %"]["n"] == 1 and mou["Cote Pinnacle en hausse"]["n"] == 1


def test_marge_pinnacle_estimee_retrouve_la_vraie_marge_a_deux_issues():
    from cotes.marge import marge, proba_justes
    from cotes.simulation import marge_pinnacle_estimee
    for cotes in ([1.80, 2.10], [1.45, 3.10], [2.0, 2.0]):
        pj = proba_justes(cotes)[0]
        p = {"reference": "Pinnacle", "marche": "TOTAL", "cote_reference": cotes[0], "cote_juste": round(1 / pj, 3)}
        assert marge_pinnacle_estimee(p) == pytest.approx(marge(cotes), abs=.003)
    assert marge_pinnacle_estimee({"reference": "Pinnacle", "marche": "RESULTAT_1N2", "cote_reference": 2.0,
                                   "cote_juste": 2.1}) is None                                   # trois issues
    assert marge_pinnacle_estimee({"reference": "Polymarket", "marche": "TOTAL", "cote_reference": 2.0,
                                   "cote_juste": 2.1}) is None


def test_bilan_filtres_marge_estimee_sur_ancien_pari():
    ancien = {**BASE, "match_id": "w|9", "marche": "TOTAL", "statut": "gagne", "gain": 10.0, "clv": .05,
              "cote_reference": 1.80, "cote_juste": 1.91}
    f = bilan_filtres([ancien])["marge"]
    assert f["n_mesures"] == 1 and f["n_estimees"] == 1
    assert sum(t["n"] for t in f["tranches"]) == 1


def test_alerte_porte_la_mise_kelly_dans_le_texte_pushover_et_l_ordre():
    from cotes.notifications import champs_valeur
    from scripts.envoyer_notifications import message_ntfy
    champs = champs_valeur({"cote": 2.0, "ecart": .04, "cote_juste": 1.92, "pari": "x"})
    assert champs["mise_kelly"] == 1.26               # Kelly 1/8 sur l'avantage compté : 2 × 0,63 € (docs/historique/strategie-mises.md)
    titre, corps = message_ntfy({"bookmaker": "PMU", "sport": "football", "cote": 2.0, "pari": "x", "domicile": "A",
                                 "exterieur": "B", "debut": "2026-10-26T18:00:00Z", **champs})
    assert "Mise Kelly 1/8 corrigé : 2 €" in corps
    assert "Mise Kelly" not in message_ntfy({"bookmaker": "PMU", "cote": 2.0, "pari": "x",
                                             "debut": "2026-10-26T18:00:00Z"})[1]


def test_alerte_ecartee_pour_cote_trop_ancienne_est_journalisee_sans_changer_le_flux():
    from cotes.notifications import flux
    from tests.test_notifications import selection
    from tests.test_theodds import NOW
    p = selection()
    ancien = {**p, "collecte_recue": "2026-01-01T00:00:00Z"}            # lue bien avant : cote trop ancienne
    retenues = []
    sans = flux([ancien], [p], {"strategie": {id(p)}}, NOW)
    avec = flux([ancien], [p], {"strategie": {id(p)}}, NOW, retenues=retenues)
    assert sans == avec and avec["alertes"] == []                         # le flux transmis ne change pas
    assert all(r["raison"] == "cote trop ancienne" and r["age_cote_min"] > 5 for r in retenues)


def test_pari_enregistre_l_age_de_la_cote_a_la_decision():
    from cotes.simulation import _age_s
    from datetime import datetime, timezone
    d = datetime(2026, 10, 25, 17, 39, 52, tzinfo=timezone.utc)
    assert _age_s("2026-10-25T17:27:59+00:00", d) == 713
    assert _age_s(None, d) is None and _age_s("n'importe quoi", d) is None


def test_bilan_par_type_de_marche_isole_les_longues_cotes():
    """Score exact et mi-temps/fin à part des marchés classiques ; aucune mesure « estimée »."""
    base = {"statut": "perdu", "mise": 10, "gain": -10, "cote": 20.0, "ecart": .1, "reference": "Pinnacle",
            "bookmaker": "Betclic", "sport": "football", "periode": "MATCH", "ligne": None, "joueur": None,
            "detecte": "2026-10-20T10:00:00+00:00", "debut": "2026-10-20T18:00:00+00:00"}
    paris = [{**base, "id": "a", "match_id": "m1", "marche": "CORRECT_SCORE", "issue": "2-1"},
             {**base, "id": "b", "match_id": "m2", "marche": "HALF_TIME_FULL_TIME", "issue": "DOM/DOM"},
             {**base, "id": "c", "match_id": "m3", "marche": "RESULTAT_1N2", "issue": "DOM", "cote": 2.0,
              "statut": "gagne", "gain": 10}]
    f = bilan_filtres(paris)["famille"]
    assert f["n_mesures"] == 3 and f["n_estimees"] == 0
    lignes = {l["tranche"]: l for l in f["tranches"]}
    assert lignes["Marchés classiques"]["roi"] == 1.0
    assert lignes["Score exact"]["roi"] == lignes["Mi-temps / fin de match"]["roi"] == -1.0


def test_intervalle_de_confiance_du_roi_depuis_les_sommes_additives():
    """Sommes publiées par le serveur, puis icRoi du site : à mises égales, ROI ± 1,96 × écart-type / √n."""
    import json
    import re
    import shutil
    import statistics
    import subprocess
    from pathlib import Path
    base = {"mise": 10, "cote": 2.0, "reference": "Pinnacle", "bookmaker": "PMU", "sport": "football",
            "marche": "RESULTAT_1N2", "periode": "MATCH", "ligne": None, "joueur": None, "simulation": "A",
            "detecte": "2026-10-20T10:00:00+00:00", "debut": "2026-10-20T18:00:00+00:00"}
    gains = [10, -10, 10, 10, -10, -10, 10, 10]
    paris = [{**base, "id": f"p{i}", "match_id": f"m{i}", "issue": "DOM",
              "statut": "gagne" if g > 0 else "perdu", "gain": g} for i, g in enumerate(gains)]
    b = bilan(paris)["A|Pinnacle"]
    assert (b["g2"], b["gm"], b["m2"]) == (800.0, 200.0, 800.0)
    node = shutil.which("node")
    if not node:
        return
    src = (Path(__file__).resolve().parents[1] / "web/modele.html").read_text(encoding="utf-8")
    fonction = re.search(r"function icRoi\(b\) \{[\s\S]*?\n\}", src)[0]
    sortie = subprocess.run([node, "-e", fonction + f"; console.log(JSON.stringify(icRoi({json.dumps(b)})))"],
                            capture_output=True, text=True, check=True).stdout
    bas, haut = json.loads(sortie)
    r = [g / 10 for g in gains]
    demi = 1.96 * statistics.stdev(r) / len(r) ** .5
    assert bas == pytest.approx(statistics.mean(r) - demi) and haut == pytest.approx(statistics.mean(r) + demi)
