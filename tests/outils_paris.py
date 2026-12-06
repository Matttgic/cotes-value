"""Paris de test partagés (repris des tests des stratégies du laboratoire, retirées le 06/12/2026)."""


def pari(pid="alpha", **kw):
    """Pari Pinnacle sur Betclic, match relié et prouvé (identifiants distincts par ``pid``)."""
    p = {"id": pid, "match_id": "winamax|"+pid, "bookmaker": "Betclic", "reference": "Pinnacle",
         "sport": "football", "ligue": "France Ligue 1", "domicile": "Paris "+pid,
         "exterieur": "Lyon "+pid, "match_reference": "Paris "+pid+" - Lyon "+pid,
         "simulation": "D", "detecte": "2026-10-15T09:00:00Z", "debut": "2026-10-15T12:00:00Z",
         "lu_reference": "2026-10-15T08:59:00Z", "cote": 2.1, "cote_juste": 2, "ecart": .05,
         "marche": "VAINQUEUR", "periode": "MATCH", "ligne": None, "issue": "DOM",
         "pari": "Victoire domicile", "mise": 10, "statut": "en_cours", "gain": None,
         "preuve_prise": {"match_id_reference": pid, "ressemblance_noms": .95,
                          "controle": {"statut": "conforme"}}}
    return {**p, **kw}


def pari_total(mid="m1", **changes):
    """Pari « plus de 2,5 buts » Pinnacle sur Betclic, le 14/10/2026."""
    p = {"id": mid, "match_id": "winamax|" + mid, "reference": "Pinnacle", "simulation": "D",
         "bookmaker": "Betclic", "sport": "football", "ligue": "Ligue 1", "domicile": "Paris",
         "exterieur": "Lyon", "marche": "TOTAL", "periode": "MATCH", "ligne": 2.5, "issue": "PLUS",
         "pari": "Plus de 2,5 buts", "detecte": "2026-10-14T10:00:00+00:00",
         "debut": "2026-10-14T13:00:00+00:00", "lu_reference": "2026-10-14T09:57:00+00:00",
         "cote": 2.1, "cote_juste": 2.0, "ecart": .05, "mise": 10.0,
         "statut": "en_cours", "gain": None, "clv": None,
         "preuve_prise": {"match_id_reference": mid, "ressemblance_noms": .9,
                          "controle": {"statut": "conforme", "n": 100}}}
    return {**p, **changes}


def pari_winamax(pid, detection, debut, statut):
    """Pari Pinnacle sur Winamax, cote 1,75 (juste 1,68), gain 7,50 € s'il est gagné."""
    cote, juste = 1.75, 1.68
    return {
        "id": pid, "simulation": "C", "reference": "Pinnacle",
        "bookmaker": "Winamax", "sport": "football", "marche": "VAINQUEUR",
        "periode": "MATCH", "issue": "DOM", "ligne": None,
        "match_id": "w|" + pid, "domicile": "A", "exterieur": "B",
        "detecte": detection, "debut": debut, "lu_reference": detection,
        "cote": cote, "cote_juste": juste, "ecart": cote/juste - 1,
        "statut": statut, "gain": 7.5 if statut == "gagne" else None,
        "pari": "A", "mise": 10,
        "preuve_prise": {
            "match_id_reference": pid, "ressemblance_noms": .95,
            "controle": {"statut": "conforme"}
        }
    }
