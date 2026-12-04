"""Revue du 04/12/2026 (docs/analyses-filtres/2026-12-04-revue.md) : références jouées seules comptées comme sources,
sans regard vers l'avenir, prix Pinnacle de plus de 8 min observé en une source, plafonds de mise par ticket et
par match."""
from datetime import datetime, timedelta, timezone

from cotes.simulation import (AGE_PINNACLE_MAX_S, cle_match, compteur_sources, mise_conseillee, mise_jouee,
                              mises_jouees, motif_hors_jeu)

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
    assert cle_match(a) == cle_match(b) != cle_match(c)
    m = mises_jouees([b, c, a], lambda p: 1)
    assert m[id(a)] == mise_conseillee(a) and m[id(b)] == round(50 - mise_conseillee(a), 2)
    assert m[id(c)] == mise_conseillee(c)
    d = pari(4, cote=1.3, ecart=0.12, match_id="pmu|3")
    assert mises_jouees([a, b, d], lambda p: 1)[id(d)] == 0.0      # match au plafond : plus rien


def test_plafonds_des_alertes_en_direct():
    from cotes.alertes import bankroll as B
    ouvertes = {"x": {"mise": 30.0, "match": cle_match(BASE)}, "ancienne": {"mise": 40.0}}
    a = {"id": "a", "mise_kelly": 34.0, "mises": 3, "debut": BASE["debut"], "match_reference": "A - B"}
    b = {"id": "b", "mise_kelly": 34.0, "mises": 1, "debut": BASE["debut"], "match_reference": "C - D"}
    c = {**a, "id": "c", "mises": 1}
    d = {**a, "id": "d"}
    promo = {"id": "s", "type": "surebet"}
    out = B.plafonner([a, b, c, d, promo], 1000.0, ouvertes)
    assert [x["id"] for x in out] == ["a", "b", "c", "s"]          # d : match au plafond, ne part pas
    assert out[0]["mise_kelly"] == 6.0 and out[0]["plafonnee"]       # 50 − 30 engagés = 20 € : 3 × 6 €
    assert out[1] is b                                               # 34 € sous les plafonds : inchangée
    assert out[2]["mise_kelly"] == 2.0                               # reste 2 € sur le match
    deux_mille = B.plafonner([{**b, "mises": 3}], 2000.0, {})[0]    # ticket : 5 % de 2 000 € = 100 €, 3 × 33 €
    assert deux_mille["mise_kelly"] == 16.5 and round(deux_mille["mise_kelly"] * 2) == 33
    e = {"ouvertes": {}, "mise_sur": 1000.0}
    B.noter(e, out[:1], T)
    assert e["ouvertes"]["a"] == {**e["ouvertes"]["a"], "mise": 18.0, "match": cle_match(BASE)}
