"""Régressions d’intégrité : horaires réels, catégories et carnet."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import pytest
from cotes import comparaison, simulation
from cotes.correspondance import ressemblance


def pari(n=1, quand="2026-10-15T10:00:00+00:00"):
    t = datetime.fromisoformat(quand)
    return {
        "id": str(n), "reference": "Pinnacle", "bookmaker": "Betclic",
        "sport": "basket", "marche": "VAINQUEUR", "periode": "MATCH",
        "issue": "DOM", "ligne": None, "match_id": "betclic|1",
        "detecte": t.isoformat(), "debut": (t + timedelta(hours=2)).isoformat(),
        "lu_reference": (t - timedelta(minutes=3)).isoformat(),
        "cote": 1.8, "cote_juste": 1.72,
        "ecart": round(1.8 / 1.72 - 1, 4),
        "preuve_prise": {
            "match_id_reference": 123,
            "controle": {"statut": "conforme"},
        },
    }


NOW = datetime(2026,10,17,2,tzinfo=timezone.utc)


def candidat(n=1, **kwargs):
    p=pari(n, NOW.isoformat())
    p.update(simulation='C', domicile='Athinaikos (F)', exterieur='Panseraikos (F)',
             pari='Athinaikos', mise=10,statut='en_cours',gain=None,
             decide_le=NOW.isoformat(),lot_decision=NOW.isoformat())
    p['preuve_prise']['ressemblance_noms']=.99
    p.update(kwargs)
    return p


@pytest.mark.parametrize('a,b', [('France U19','France U21'), ('Club II','Club U21'),
                                 ('Club B','Club Reserves'), ('France U-19','France U21'),
                                 ('Club II','Club (I)'), ('Club B','Club équipe première')])
def test_categories_contradictoires_sont_bloquantes(a,b):
    assert ressemblance(a,b)==0
    assert ressemblance(b,a)==0
    assert ressemblance('France U21','France U21')==1
    assert ressemblance('France','France U21')==.85


def test_placement_apres_debut_pendant_collecte_et_marge_30_secondes():
    p=candidat();p.update(match_id_reference=123,controle={'statut':'conforme'})
    for secondes, accepte in [(-60,False),(0,False),(29,False),(30,False),(31,True)]:
        o={**p,'debut':(NOW+timedelta(seconds=secondes)).isoformat()}
        rows=[];nouveaux=simulation.placer([o],rows,NOW)
        assert bool(nouveaux)==accepte
        if accepte:
            assert nouveaux[0]['decide_le']==NOW.isoformat(timespec='microseconds')
    assert not simulation.placer([{**p,'debut':'invalide'}],[],NOW)


def test_cloture_lue_avant_depart_integree_apres_traitement_long():
    p=candidat(debut=NOW.isoformat(),cloture_lue=(NOW-timedelta(minutes=20)).isoformat())
    lu=(NOW-timedelta(minutes=1)).isoformat()
    key=(p['match_id'],simulation.cle(p))
    simulation.suivre_cloture([p],{key:{'Pinnacle':(.6,lu)}},NOW+timedelta(minutes=20))
    assert p['cloture_lue']==lu and p['clv']==.08
    before=deepcopy(p)
    for t in [(NOW+timedelta(seconds=1)).isoformat(), (NOW-timedelta(minutes=2)).isoformat()]:
        simulation.suivre_cloture([p],{key:{'Pinnacle':(.8,t)}},NOW+timedelta(minutes=20))
        assert p==before


def test_betfair_carnet_croise_et_cotes_invalides_refuses():
    base={'cle_marche':'a','marche':'VAINQUEUR','periode':'MATCH','match_id':'o1',
          'source':'orbitxch','sport':'basket','ligne':None}
    def ligne(issue,achat,vente):
        return {**base,'issue':issue,'achat':[{'price':achat,'liquidity':100}],
                'vente':[{'price':vente,'liquidity':100}]}
    for achat, vente in [(2.1,2.0),(1,2),(0,2),('bad',2),(float('nan'),2)]:
        assert comparaison.reference_echange([ligne('DOM',achat,vente),ligne('EXT',2,2.02)],'Smarkets')==[]
    assert comparaison.reference_echange([ligne('DOM',2,2.02),ligne('EXT',2,2.02)],'Smarkets')
    assert not comparaison._fiable('Betfair',{'proba_juste':.5,'liquidite':100,'ecart_achat_vente':-.01})


def test_evenements_et_clv_ponderent_les_matchs_pas_le_nombre_de_tickets():
    rows=[candidat(str(i),statut='gagne',gain=8,regle_le='2026-10-17T05:00:00Z',
                    clv=.1,cloture_lue='2026-10-17T03:50:00Z') for i in range(3)]
    autre=candidat('autre',match_id='pmu|2',bookmaker='PMU',domicile='Autre club',
                   exterieur='Autre adversaire',statut='perdu',gain=-10,
                   regle_le='2026-10-17T05:00:00Z',clv=-.1,cloture_lue='2026-10-17T03:50:00Z')
    autre['preuve_prise']=deepcopy(autre['preuve_prise']);autre['preuve_prise']['match_id_reference']=999
    b=simulation.bilan(rows+[autre])['C|Toutes']
    assert b['regles']==4 and b['evenements_regles']==2
    assert b['clv_moyenne']==.05 and abs(b['clv_evenement'])<1e-12 and b['clv_evenements_n']==2
