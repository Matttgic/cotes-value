"""Export complet, clôtures et segments par référence."""
from cotes.notifications import selections_bases
from cotes.simulation import segments
from scripts import site_web
from tests.outils_paris import pari


def test_catalogue_complet_prix_clv_et_strategies_exacts():
    rows=[pari(str(i),statut="perdu",gain=-10,regle_le="2026-10-15T14:00:00Z",clv=.9)
          for i in range(650)]
    # La CLV courante ne doit pas se transformer en CLV de clôture sans preuve.
    data=site_web.catalogue_paris(rows,selections_bases(rows))
    copies=[dict(zip(data["champs"],r)) for r in data["lignes"]]
    assert len(copies) == 650 and all(p["clv"] is None for p in copies)
    assert copies[0]["cote"] == 2.1 and copies[0]["simulation"] == "D"
    assert all({"base_uniques", "base_pinnacle"} <= set(p["strategies"]) for p in copies)


def test_segments_reference_dedup_et_depliage():
    rows=[]
    for i in range(40):
        p=pari(str(i),reference="Pinnacle" if i%2 else "Betfair",cote=2.0 if i%4<2 else 2.1,
               cote_juste=1.9,statut="gagne",gain=10 if i%4<2 else 11)
        rows.append(p)
        rows.append({**p,"id":"dup"+str(i),"reference":"Polymarket","detecte":"2026-10-15T09:01:00Z"})
    resultat=segments(rows)
    pin=next(s for s in resultat if s.get("reference")=="Pinnacle" and "tranche" not in s)
    assert pin["n"] == 20 and pin["gains"] == 210
    assert all(s["n"] >= 10 for s in resultat)
    assert not any(s.get("reference")=="Polymarket" for s in resultat)
    compact=site_web.paris_des_segments(rows)
    assert len(compact)==40
    assert sum(x[11]==pin["reference"] for x in compact)==pin["n"]
    futur=[{**p,"statut":"en_cours","debut":"2099-10-15T12:00:00Z"} for p in rows]
    assert sum(x[11]=="Pinnacle" for x in site_web.paris_a_venir_des_segments(futur))==20


def test_analyses_reutilise_les_uniques_du_bilan_et_les_mises_enregistrees():
    premier=pari('premier',match_id='meme-match',mise=20,detecte='2026-10-15T09:00:00Z')
    autre=pari('autre-reference',match_id='meme-match',reference='Betfair',detecte='2026-10-15T09:01:00Z')
    data=site_web.catalogue_paris([autre,premier],{})
    rows=[dict(zip(data['champs'],r)) for r in data['lignes']]
    assert [p['id'] for p in rows if p['unique_bilan']] == ['premier']
    assert next(p['mise'] for p in rows if p['id']=='premier') == 20


def test_attendu_et_variance_du_gain_cumule():
    from cotes.simulation import attendu_et_variance
    # attendu : 10 × (2,2 / 2 − 1) = 1 ; variance : 22² × ½ × ½ ; sans cote juste : probabilité 1 / cote
    assert attendu_et_variance({"cote": 2.2, "cote_juste": 2.0}, 10) == (10 * (2.2 / 2.0 - 1), 22 ** 2 * .25)
    assert attendu_et_variance({"cote": 2.0, "cote_juste": None}, 10) == (0.0, 100.0)
    assert attendu_et_variance({"cote": 1.0}, 10) == (0.0, 0.0)
