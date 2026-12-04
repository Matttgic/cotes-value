"""Revue du 04/12/2026 (docs/analyses-filtres/2026-12-04-revue.md) : références jouées seules comptées comme sources,
sans regard vers l'avenir, prix Pinnacle de plus de 8 min observé en une source, plafonds de mise par ticket et
par match."""
from datetime import datetime, timedelta, timezone

import pytest

from cotes.simulation import (AGE_PINNACLE_MAX_S, cles_match, compteur_sources, groupes_match, mise_conseillee,
                              mise_jouee, mises_jouees, motif_hors_jeu, nombre_sources)

T = datetime(2026, 12, 4, 10, tzinfo=timezone.utc)
BASE = {"reference": "Pinnacle", "bookmaker": "PMU", "sport": "football", "marche": "RESULTAT_1N2", "cote": 2.2,
        "ecart": 0.08, "detecte": T.isoformat(), "debut": (T + timedelta(hours=8)).isoformat(),
        "match_id": "pmu|1", "periode": "MATCH", "ligne": None, "issue": "1", "match_reference": "A - B"}


def pari(minutes=0, **kw):
    return {**BASE, "detecte": (T + timedelta(minutes=minutes)).isoformat(), **kw}


def test_consensus_n_est_pas_une_source():
    paris = [pari(reference="Pinnacle"), pari(reference="Polymarket"), pari(reference="Consensus")]
    n = compteur_sources(paris)
    assert [n(p) for p in paris] == [2, 2, 2]                 # avant : 3 (mise × 3 pour 2 vraies références)
    poly = [pari(reference="Polymarket"), pari(reference="Consensus")]
    n = compteur_sources(poly)
    assert n(poly[0]) == 1 and motif_hors_jeu(poly[0], n(poly[0])) == "Polymarket seul (observé)"
    # relecture du 04/12 : Polymarket seul ne rend pas non plus le Consensus jouable
    assert n(poly[1]) == 0 and motif_hors_jeu(poly[1], 0) == "Consensus sans référence jouée (observé)"
    assert nombre_sources("Consensus", {"Polymarket"}) == 0 and nombre_sources("Consensus", {"Matchbook"}) == 1
    assert nombre_sources("Polymarket", ()) == 1 and nombre_sources("Pinnacle", {"Polymarket", "Betfair"}) == 2
    seul = pari(reference="Consensus")
    assert compteur_sources([seul])(seul) == 0
    assert motif_hors_jeu(seul, 0) == "Consensus sans référence jouée (observé)"
    assert motif_hors_jeu(seul, 1) is None


def test_smarkets_et_kalshi_observes():
    for ref in ("Smarkets", "Kalshi", "Betfair"):
        p = pari(reference=ref)
        assert motif_hors_jeu(p) == f"référence {ref} (observé)"
        paris = [pari(reference="Pinnacle", bookmaker="Winamax"), pari(reference=ref, bookmaker="Winamax")]
        assert compteur_sources(paris)(paris[0]) == 1          # n'ouvre pas Winamax


def test_source_hors_regle_de_prise_non_comptee():
    # relecture du 04/12 : un écart de 2 % (anciennes règles) doublait la mise au bilan, pas en direct
    w = [pari(reference="Pinnacle", bookmaker="Winamax"), pari(reference="Matchbook", bookmaker="Winamax", ecart=0.02)]
    assert compteur_sources(w)(w[0]) == 1
    # observé (écart 3–4 %) mais dans la règle de prise, ou pris plus de 36 h avant le match : compté
    w[1] = pari(-60 * 20, reference="Matchbook", bookmaker="Winamax", ecart=0.035)
    assert compteur_sources(w)(w[0]) == 2


def test_prix_pinnacle_de_plus_de_8_min_observe_en_une_source():
    vieux = pari(age_prix_pinnacle_s=AGE_PINNACLE_MAX_S + 1)
    assert AGE_PINNACLE_MAX_S == 480
    assert motif_hors_jeu(vieux) == "prix Pinnacle de plus de 8 min (observé)"
    assert motif_hors_jeu({**vieux, "age_prix_pinnacle_s": AGE_PINNACLE_MAX_S}) is None
    assert motif_hors_jeu({**vieux, "age_prix_pinnacle_s": None}) is None      # anciens paris : âge inconnu
    assert motif_hors_jeu(vieux, 2) is None                                    # confirmé par une 2ᵉ référence
    assert motif_hors_jeu({**vieux, "reference": "Matchbook"}) is None         # âge de Pinnacle, pas de Matchbook
    assert motif_hors_jeu({**vieux, "reference": "Consensus"}) == "prix Pinnacle de plus de 8 min (observé)"


def test_sources_sans_regard_vers_l_avenir():
    # Pinnacle seul jouable tout de suite : la 2ᵉ référence arrivée 5 min plus tard ne double pas la mise (l'alerte
    # est déjà partie à une mise).
    paris = [pari(reference="Pinnacle"), pari(5, reference="Matchbook")]
    n = compteur_sources(paris)
    assert n(paris[0]) == 1 and n(paris[1]) == 2
    # Winamax d'une source : l'alerte attend la 2ᵉ référence 15 min au plus.
    w = [pari(reference="Pinnacle", bookmaker="Winamax"), pari(10, reference="Matchbook", bookmaker="Winamax")]
    assert compteur_sources(w)(w[0]) == 2
    tard = [w[0], pari(16, reference="Matchbook", bookmaker="Winamax")]
    n = compteur_sources(tard)
    assert n(tard[0]) == 1 and motif_hors_jeu(tard[0], n(tard[0])) == "Winamax, 1 source (observé)"
    # référence arrivée avant : comptée
    avant = [pari(-60, reference="Polymarket"), pari(reference="Pinnacle")]
    assert compteur_sources(avant)(avant[1]) == 2
    # heure de décision (decide_le) plutôt que première lecture
    decide = [pari(reference="Pinnacle", bookmaker="Winamax", decide_le=(T + timedelta(minutes=20)).isoformat()),
              pari(30, reference="Matchbook", bookmaker="Winamax")]
    assert compteur_sources(decide)(decide[0]) == 2


def test_plafond_par_ticket():
    p = pari(cote=1.3, ecart=0.12)                                # Kelly ⅛ : 1000/8 × 8,15 % / 0,3 ≈ 34 €
    assert 30 < mise_conseillee(p) < 50
    assert mise_jouee(p, 1) == mise_conseillee(p)
    assert mise_jouee(p, 3) == 50.0                               # 5 % de 1 000 € après × sources


def test_plafond_par_match_tous_bookmakers():
    a = pari(cote=1.3, ecart=0.12)
    b = pari(2, cote=1.3, ecart=0.12, bookmaker="Unibet", match_id="unibet|9", match_reference="a - b")
    c = pari(3, cote=1.3, ecart=0.12, match_id="pmu|2", match_reference="C - D")
    g = groupes_match([a, b, c])
    assert cles_match(a)[0] == cles_match(b)[0] and g[id(a)] == g[id(b)] != g[id(c)]
    m = mises_jouees([b, c, a], lambda p: 1)
    assert m[id(a)] == mise_conseillee(a) and m[id(b)] == round(50 - mise_conseillee(a), 2)
    assert m[id(c)] == mise_conseillee(c)
    d = pari(4, cote=1.3, ecart=0.12, match_id="pmu|3")
    assert mises_jouees([a, b, d], lambda p: 1)[id(d)] == 0.0      # match au plafond : plus rien


def test_meme_match_nomme_autrement_par_une_autre_reference():
    # relecture du 04/12 : « west. sydney » chez l'une, « western sydney wanderers » chez l'autre, même match PMU
    a = pari(cote=1.3, ecart=0.12, match_reference="Sydney FC - West. Sydney")
    b = pari(1, cote=1.3, ecart=0.12, reference="Polymarket", match_reference="Sydney FC - Western Sydney Wanderers")
    c = pari(2, cote=1.3, ecart=0.12, bookmaker="Unibet", match_id="unibet|5",
             match_reference="Sydney FC - Western Sydney Wanderers")
    g = groupes_match([a, b, c])
    assert g[id(a)] == g[id(b)] == g[id(c)]                        # par le match PMU, puis par le nom Polymarket
    m = mises_jouees([a, b, c], lambda p: 1)
    assert sum(m.values()) <= 50


@pytest.mark.regle_mise
def test_reste_sous_la_mise_minimale_non_joue():
    # relecture du 04/12 : Canada – Guatemala (16/11) gardait un pari à 0,89 €
    x = pari(cote=1.25, ecart=0.15)                                 # 40,75 €
    y = pari(1, cote=2.2, ecart=0.08, issue="2")                    # 6,05 € : reste 9,25 €, joué en entier
    z = pari(2, cote=1.3, ecart=0.12, issue="X")                    # reste 3,20 €, sous 4 € : non joué
    m = mises_jouees([x, y, z], lambda p: 1)
    assert (m[id(x)], m[id(y)], m[id(z)]) == (40.75, 6.05, 0.0)


@pytest.mark.regle_mise
def test_plafonds_des_alertes_en_direct():
    from cotes.alertes import bankroll as B
    ancienne_cle = cles_match(BASE)[0]                               # clé texte des alertes d'avant le 05/12
    ouvertes = {"x": {"mise": 30.0, "match": ancienne_cle}, "ancienne": {"mise": 40.0}}
    a = {"id": "a", "mise_kelly": 34.0, "mises": 3, "debut": BASE["debut"], "match_reference": "A - B"}
    b = {"id": "b", "mise_kelly": 34.0, "mises": 1, "debut": BASE["debut"], "match_reference": "C - D"}
    c = {**a, "id": "c", "mises": 1}
    d = {**a, "id": "d"}
    promo = {"id": "s", "type": "surebet"}
    out = B.plafonner([a, b, c, d, promo], 1000.0, ouvertes)
    assert [x["id"] for x in out] == ["a", "b", "s"]               # c : reste 2 €, sous 4 € ; d : match au plafond
    assert out[0]["mise_kelly"] == 6.0 and out[0]["plafonnee"]       # 50 − 30 engagés = 20 € : 3 × 6 €
    assert out[1] is b                                               # 34 € sous les plafonds : inchangée
    deux_mille = B.plafonner([{**b, "mises": 3}], 2000.0, {})[0]    # ticket : 5 % de 2 000 € = 100 €, 3 × 33 €
    assert deux_mille["mise_kelly"] == 16.5 and round(deux_mille["mise_kelly"] * 2) == 33
    e = {"ouvertes": {}, "mise_sur": 1000.0}
    B.noter(e, out[:1], T)
    assert e["ouvertes"]["a"] == {**e["ouvertes"]["a"], "mise": 18.0, "match": [ancienne_cle]}
    # même match PMU, nom différent chez la référence : le plafond le voit par l'identifiant du bookmaker
    autre = {"id": "z", "mise_kelly": 34.0, "mises": 1, "debut": BASE["debut"], "match_reference": "A - B FC",
             "bookmaker": "PMU", "match_id": "pmu|1"}
    deja = {"y": {"mise": 48.0, "match": list(cles_match(BASE))}}
    assert B.plafonner([autre], 1000.0, deja) == []
