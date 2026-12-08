from cotes.correspondance import ressemblance
from cotes.marches import cle, harmoniser_pinnacle, inverser
from cotes.pulsescore import periode, traduire


def ev(markets, home="Lens", away="Lille"):
    return {"eventId": "1", "home": home, "away": away, "league": "L1", "startTime": "2030-01-01T20:00:00Z",
            "markets": markets}


def sel(o, raw, odds, line=None):
    return {"canonicalOutcome": o, "rawName": raw, "odds": odds, "line": line, "isActive": True}


def test_handicap_ligne_du_domicile_sur_les_deux_issues():          # Winamax, NetBet, Betclic
    m = {"canonicalMarket": "ASIAN_HANDICAP", "period": "FULL_TIME", "rawName": "Écart de buts (handicap)",
         "selections": [sel("HOME", "Lens -1.5", 3.1, -1.5), sel("AWAY", "Lille +1.5", 1.35, -1.5)]}
    L = traduire(ev([m]), "winamax", "football", "t")
    assert [(l["ligne"], l["issue"]) for l in L] == [(-1.5, "DOM"), (-1.5, "EXT")]


def test_handicap_ligne_propre_a_chaque_issue():                     # PMU
    m = {"canonicalMarket": "ASIAN_HANDICAP", "period": "FULL_TIME", "rawName": "Handicap",
         "selections": [sel("HOME", "Lens", 2.0, -0.5), sel("AWAY", "Lille", 1.8, 0.5)]}
    assert {l["ligne"] for l in traduire(ev([m]), "pmu", "football", "t")} == {-0.5}


def test_handicap_dans_le_libelle():                                 # Unibet
    m = {"canonicalMarket": "ASIAN_HANDICAP", "period": "FULL_TIME", "rawName": "Face à Face Handicap [-1,5]",
         "selections": [sel("HOME", "Lens [-1,5]", 3.5), sel("AWAY", "Lille [+1,5]", 1.12)]}
    assert {l["ligne"] for l in traduire(ev([m]), "unibet-fr", "football", "t")} == {-1.5}


def test_periode_ecrite_dans_le_libelle_et_cas_ambigus():
    assert periode("football", "FULL_TIME", "Mi-temps - Nombre de buts") == "MT1"
    assert periode("football", "SECOND_HALF", "2nd Half Total Goals") == "MT2"
    assert periode("hockey", "FIRST_HALF", "1ère période - Total de buts") == "P1"
    assert periode("basketball", "FIRST_QUARTER", "1er quart-temps - Nombre de points") == "QT1"
    assert periode("football", "SECOND_HALF", "Résultat") is None       # période non écrite : ignoré


def test_breaks_au_tennis_ignores():
    m = {"canonicalMarket": "OVER_UNDER", "period": "FULL_TIME", "rawName": "Nombre total de breaks",
         "selections": [sel("OVER", "+ de 5,5", 1.8, 5.5), sel("UNDER", "- de 5,5", 1.9, 5.5)]}
    assert traduire(ev([m], "A", "B"), "betclic", "tennis", "t") == []


def test_hockey_prolongation():
    tot = {"canonicalMarket": "OVER_UNDER", "period": "FULL_TIME", "rawName": "Nombre total de buts (tps rég.)",
           "selections": [sel("OVER", "+ de 5,5", 1.9, 5.5), sel("UNDER", "- de 5,5", 1.9, 5.5)]}
    tot2 = {**tot, "rawName": "Nombre de buts"}
    dc = {"canonicalMarket": "DOUBLE_CHANCE", "period": "FULL_TIME", "rawName": "Double chance",
          "selections": [sel("HOME_DRAW", "A ou nul", 1.3), sel("DRAW_AWAY", "B ou nul", 1.6)]}
    assert {l["periode"] for l in traduire(ev([tot]), "betclic", "hockey", "t")} == {"TEMPS_REG"}
    # Winamax : nombre de buts prolongations incluses (vérifié sur le site)
    assert {l["periode"] for l in traduire(ev([tot2]), "winamax", "hockey", "t")} == {"MATCH"}
    # PMU (règlement du 01/12/2026) : prolongation et tirs au but inclus sauf période précisée
    assert {l["periode"] for l in traduire(ev([tot2]), "pmu", "hockey", "t")} == {"MATCH"}
    # OlyBet : hockey sur le temps réglementaire, basket prolongations incluses (règlement)
    assert {l["periode"] for l in traduire(ev([tot2]), "olybet", "hockey", "t")} == {"TEMPS_REG"}
    assert {l["periode"] for l in traduire(ev([tot2]), "olybet", "basket", "t")} == {"MATCH"}
    tot3 = {**tot, "rawName": "Nombre de buts (Prol. et t.a.b. inc.)"}
    assert {l["periode"] for l in traduire(ev([tot3]), "pmu", "hockey", "t")} == {"MATCH"}
    # Betclic (règlement v8.10) : temps réglementaire sauf mention ; vainqueur à 2 issues prolongation incluse
    assert {l["periode"] for l in traduire(ev([tot2]), "betclic", "hockey", "t")} == {"TEMPS_REG"}
    vq = {"canonicalMarket": "MATCH_RESULT", "period": "FULL_TIME", "rawName": "Vainqueur du match",
          "selections": [sel("HOME", "A", 1.6), sel("AWAY", "B", 2.3)]}
    assert {l["periode"] for l in traduire(ev([vq]), "betclic", "hockey", "t")} == {"MATCH"}
    assert {l["periode"] for l in traduire(ev([dc]), "winamax", "hockey", "t")} == {"TEMPS_REG"}
    # Unibet : « Temps réglementaire » écrit dans l'intitulé, sinon prolongation incluse
    tot4 = {**tot, "rawName": "Nombre total de buts - Temps Réglementaire"}
    assert {l["periode"] for l in traduire(ev([tot4]), "unibet-fr", "hockey", "t")} == {"TEMPS_REG"}
    assert {l["periode"] for l in traduire(ev([tot2]), "unibet-fr", "hockey", "t")} == {"TEMPS_REG"}   # constaté sur les cotes
    # Unibet et Winamax : total par équipe sur le temps réglementaire même sans mention (vérifié dans l'appli)
    eq = {"canonicalMarket": "HOME_OVER_UNDER", "period": "FULL_TIME", "rawName": "Plus / Moins But(s) - Lens 2.5",
          "selections": [sel("OVER", "Plus de 2.5", 2.1, 2.5), sel("UNDER", "Moins de 2.5", 1.7, 2.5)]}
    assert {l["periode"] for l in traduire(ev([eq]), "unibet-fr", "hockey", "t")} == {"TEMPS_REG"}
    assert {l["periode"] for l in traduire(ev([eq]), "winamax", "hockey", "t")} == {"TEMPS_REG"}
    assert {l["periode"] for l in traduire(ev([tot2]), "unibet-fr", "basket", "t")} == {"MATCH"}
    assert {l["periode"] for l in traduire(ev([tot4]), "unibet-fr", "basket", "t")} == {"TEMPS_REG"}
    # NetBet : « prolongations incluses » écrit dans l'intitulé, sinon temps réglementaire
    tot5 = {**tot, "rawName": "Nombre total de points (Prolongation(s) incluse(s))"}
    assert {l["periode"] for l in traduire(ev([tot5]), "netbet", "basket", "t")} == {"MATCH"}
    assert {l["periode"] for l in traduire(ev([tot2]), "netbet", "basket", "t")} == {"TEMPS_REG"}
    # sports US : prolongation incluse partout
    for bm in ("winamax", "betclic", "unibet-fr", "pmu", "netbet"):
        for sp in ("football_americain", "baseball"):
            assert {l["periode"] for l in traduire(ev([tot2]), bm, sp, "t")} == {"MATCH"}


def test_resultat_avec_nul_prolongations_incluses():
    """Winamax, baseball 12.1.3 : « résultat d'un match (prolongations incluses) », 1, N ou 2. Un intitulé explicite
    l'emporte sur la règle des marchés avec nul (sinon comparé au 1N2 des 9 manches)."""
    def res(nom):
        return {"canonicalMarket": "MATCH_RESULT", "period": "FULL_TIME", "rawName": nom,
                "selections": [sel("HOME", "A", 1.9), sel("DRAW", "Nul", 25.0), sel("AWAY", "B", 2.0)]}
    def per(nom, sport="baseball"):
        return {l["periode"] for l in traduire(ev([res(nom)]), "winamax", sport, "t")}
    assert per("Résultat (prolongations incluses)") == {"MATCH"}
    assert per("Résultat (hors prolongations)") == {"TEMPS_REG"}
    assert per("Résultat") == {"TEMPS_REG"}
    assert per("Résultat (prolongations non incluses)") == {"TEMPS_REG"}
    assert per("Résultat - les prolongations ne sont pas incluses") == {"TEMPS_REG"}
    assert per("Résultat (prolongations incluses)", "football_americain") == {"MATCH"}


def test_handicap_hockey_prolongation_sans_effet():
    def hc(ligne):
        return {"canonicalMarket": "ASIAN_HANDICAP", "period": "FULL_TIME", "rawName": "Handicap",
                "selections": [sel("HOME", "A", 2.0, ligne), sel("AWAY", "B", 1.8, ligne)]}
    # ±1,5 : la prolongation ne donne qu'un but d'écart, même règlement -> comparable à Pinnacle (match entier)
    assert {l["periode"] for l in traduire(ev([hc(-1.5)]), "winamax", "hockey", "t")} == {"MATCH"}
    # ±0,5 : la prolongation change tout -> règle du bookmaker (NetBet : temps réglementaire ; PMU : prolongation)
    assert {l["periode"] for l in traduire(ev([hc(-0.5)]), "netbet", "hockey", "t")} == {"TEMPS_REG"}
    assert {l["periode"] for l in traduire(ev([hc(-0.5)]), "pmu", "hockey", "t")} == {"MATCH"}
    # Winamax : son handicap ±0,5 a les cotes de son vainqueur prolongation incluse (archive des 12-14/11/2026 :
    # 1,90 / 1,60 sur Björklöven – Örebro pour les deux marchés, 1N2 des 60 minutes à 2,50 / 3,65 / 2,05)
    assert {l["periode"] for l in traduire(ev([hc(-0.5)]), "winamax", "hockey", "t")} == {"MATCH"}
    assert {l["periode"] for l in traduire(ev([hc(0.5)]), "winamax", "hockey", "t")} == {"MATCH"}
    assert {l["periode"] for l in traduire(ev([hc(-1.0)]), "winamax", "hockey", "t")} == {"TEMPS_REG"}
    tr = {"canonicalMarket": "ASIAN_HANDICAP", "period": "FULL_TIME", "rawName": "Handicap (temps réglementaire)",
          "selections": [sel("HOME", "A", 2.0, -0.5), sel("AWAY", "B", 1.8, -0.5)]}
    assert {l["periode"] for l in traduire(ev([tr]), "winamax", "hockey", "t")} == {"TEMPS_REG"}


def test_pinnacle_specials():
    base = {"domicile": "Lens", "exterieur": "Lille", "periode": "MATCH", "ligne": None}
    L = harmoniser_pinnacle([
        {**base, "marche": "SPECIAL:Correct Score", "issue": "Lens 2, Lille 1"},
        {**base, "marche": "SPECIAL:Double Chance", "issue": "Draw Or Lille"},
        {**base, "marche": "SPECIAL:Half-Time/Full-Time", "issue": "Draw - Lens"},
        {**base, "marche": "SPECIAL:3-Way Handicap DOM -1", "issue": "Draw - (Lens -1)"},
        {**base, "marche": "SPECIAL:Winning Margin", "issue": "Lens By 1"},
    ])
    assert [(l["marche"], l["ligne"], l["issue"]) for l in L] == [
        ("CORRECT_SCORE", None, "2-1"),                 # double chance : recalculée depuis le 1N2
        ("HALF_TIME_FULL_TIME", None, "NUL/DOM"), ("HANDICAP_3", -1.0, "NUL")]


def test_pinnacle_dnb_score_inverse_et_handicap_decimal():
    base = {"domicile": "Lens", "exterieur": "Lille", "periode": "MATCH", "ligne": None}
    L = harmoniser_pinnacle([
        {**base, "marche": "SPECIAL:Draw No Bet", "issue": "Lens"},
        {**base, "marche": "SPECIAL:Correct Score", "issue": "Lille 1, Lens 2"},
        {**base, "marche": "SPECIAL:3-Way Handicap DOM -1.5", "issue": "Lens (-1.5)"},
        {**base, "marche": "SPECIAL:3-Way Handicap DOM -1.5", "issue": "Draw (Lens -1.5)"},
    ])
    assert [(l["marche"], l["ligne"], l["issue"]) for l in L] == [
        ("DRAW_NO_BET", None, "DOM"),
        ("CORRECT_SCORE", None, "2-1"),
        ("HANDICAP_3", -1.5, "DOM"),
        ("HANDICAP_3", -1.5, "NUL"),
    ]


def test_double_chance_depuis_le_1n2():
    from cotes.marches import deriver_double_chance
    base = {"match_id": "p1", "periode": "MATCH", "marche": "RESULTAT_1N2", "ligne": None, "cle_marche": "k",
            "marge_pinnacle": 0.03}
    L = deriver_double_chance([{**base, "issue": "DOM", "proba_juste": 0.5}, {**base, "issue": "NUL", "proba_juste": 0.3},
                               {**base, "issue": "EXT", "proba_juste": 0.2},
                               {**base, "marche": "DOUBLE_CHANCE", "issue": "HOME_DRAW", "proba_juste": 0.4}])
    dc = {l["issue"]: l["proba_juste"] for l in L if l["marche"] == "DOUBLE_CHANCE"}
    assert dc == {"HOME_DRAW": 0.8, "HOME_AWAY": 0.7, "DRAW_AWAY": 0.5}


def test_inversion_domicile_exterieur():
    l = {"domicile": "A", "exterieur": "B", "marche": "HANDICAP", "periode": "MATCH", "ligne": -1.5, "issue": "DOM"}
    assert cle(inverser(l)) == ("HANDICAP", "MATCH", 1.5, "EXT")
    s = {**l, "marche": "CORRECT_SCORE", "ligne": None, "issue": "2-0"}
    assert cle(inverser(s)) == ("CORRECT_SCORE", "MATCH", None, "0-2")


def test_noms():
    assert ressemblance("Italie (UN)", "Italy") >= 0.85
    assert ressemblance("D. Vekic", "Donna Vekic") >= 0.85
    assert ressemblance("Llaneros F.C.", "Llaneros") == 1.0
    assert ressemblance("Cordoue", "Cordoba") == 1.0
    assert ressemblance("Lens", "Lille") < 0.6


def test_statistiques_et_manches_partielles_ignorees():
    tirs = {"canonicalMarket": "HOME_OVER_UNDER", "period": "FULL_TIME", "rawName": "Plus / Moins Tirs cadrés - Lens",
            "selections": [sel("OVER", "Plus de 1,5", 1.1, 1.5), sel("UNDER", "Moins de 1,5", 7.5, 1.5)]}
    assert traduire(ev([tirs]), "unibet-fr", "football", "t") == []
    serie = {"canonicalMarket": "ASIAN_HANDICAP", "period": "FULL_TIME", "rawName": "Handicap - Series Outcome",
             "selections": [sel("HOME", "A", 6.15, -1.5), sel("AWAY", "B", 1.1, -1.5)]}
    manches3 = {**serie, "rawName": "Handicap - First 3 Innings"}
    manches5 = {**serie, "rawName": "Handicap - First 5 Innings"}
    assert traduire(ev([serie, manches3]), "pmu", "baseball", "t") == []
    assert {l["periode"] for l in traduire(ev([manches5]), "pmu", "baseball", "t")} == {"5_MANCHES"}
    tab = {"canonicalMarket": "MATCH_RESULT", "period": "FULL_TIME",
           "rawName": "Vainqueur (prolongations et tirs au but inclus)",
           "selections": [sel("HOME", "A", 1.8), sel("AWAY", "B", 2.0)]}
    assert len(traduire(ev([tab]), "betclic", "hockey", "t")) == 2      # « tirs au but » n'est pas une stat


def test_marqueur_u21_de_la_ligue_pinnacle():
    from cotes.correspondance import avec_marqueurs_ligue
    pin = avec_marqueurs_ligue("France", "UEFA - U21 Euro Championship Qualifiers")
    assert ressemblance("France U21", pin) == 1.0
    assert ressemblance("France", pin) < 1.0



def test_ordre_inverse_face_a_pinnacle():
    from datetime import datetime, timezone
    from cotes.correspondance import associer
    t = datetime(2026, 10, 6, 23, 0, tzinfo=timezone.utc)
    fr = {"n1": {"match_id": "n1", "sport": "hockey", "domicile": "New York Islanders", "exterieur": "New York Rangers",
                 "debut": t, "approx": False, "ordre_incertain": False}}
    ref = {"p1": {"match_id": "p1", "sport": "hockey", "domicile": "New York Rangers", "exterieur": "New York Islanders",
                  "debut": t, "approx": False, "ordre_incertain": False}}
    assert associer(fr, ref)["n1"][:2] == ("p1", True)


def test_double_rencontre_le_meme_jour():
    # revue externe (8.6) : deux matchs des mêmes équipes le même jour (baseball) ; à noms égaux, l'heure
    # la plus proche l'emporte, pas le premier match rencontré
    from cotes.correspondance import associer, matchs_de
    m = lambda mid, src, h: {"match_id": mid, "source": src, "sport": "baseball", "domicile": "Yankees",  # noqa: E731
                             "exterieur": "Red Sox", "debut": f"2026-10-07T{h}:05:00+00:00"}
    fr = matchs_de([m("fr2", "winamax", "21")])
    ref = matchs_de([m("p1", "pinnacle", "20"), m("p2", "pinnacle", "21")])
    assert associer(fr, ref)["fr2"][0] == "p2"


def test_equipe_au_nom_partiel_pas_confondue():
    # cas réel du 10/10/2026 : Dungannon – Carrick Rangers (Irlande du Nord) associé à Rangers – Kilmarnock
    # (Écosse), même heure ; le règlement avait pris le score de Rangers – Kilmarnock
    from cotes.correspondance import associer, matchs_de
    m = lambda mid, src, d, e: {"match_id": mid, "source": src, "sport": "football", "domicile": d,  # noqa: E731
                                "exterieur": e, "debut": "2026-10-10T14:00:00+00:00"}
    fr = matchs_de([m("w1", "winamax", "Dungannon", "Carrick Rangers"), m("w2", "winamax", "Olymp.Nicosie", "Aris Limassol"),
                    m("w3", "winamax", "Pays d'Aix UC", "Saran")])
    ref = matchs_de([m("p1", "pinnacle", "Rangers", "Kilmarnock"), m("p2", "pinnacle", "Aris", "NFC Volos"),
                     m("p3", "pinnacle", "PAUC Handball", "Saran Loiret Handball")])
    a = associer(fr, ref)
    assert "w1" not in a and "w2" not in a
    assert a["w3"][0] == "p3"                             # nom du bookmaker inclus dans celui de Pinnacle : gardé


def _associer_derby(fr_dom, fr_ext, ref_dom, ref_ext, sport="football"):
    from cotes.correspondance import associer, matchs_de
    m = lambda mid, src, d, e: {"match_id": mid, "source": src, "sport": sport, "domicile": d,  # noqa: E731
                                "exterieur": e, "debut": "2026-10-15T09:00:00+00:00"}
    return associer(matchs_de([m("f1", "unibet", fr_dom, fr_ext)]),
                    matchs_de([m("r1", "pinnacle", ref_dom, ref_ext)]))["f1"]


def test_derbies_meme_ville_pas_inverses():
    # cas réels des 14-16/10/2026 : le nom de la ville seul (« Sydney FC » -> sydney, « FC Tokyo » -> tokyo) est
    # inclus dans les deux noms d'équipe ; l'ordre croisé obtenait 0,9 / 0,9 et battait l'ordre direct (32 paris
    # réglés avec une CLV fictive). Même défaut vu dans le journal sur FC Vitebsk – ML Vitebsk.
    assert _associer_derby("Sydney FC", "West. Sydney", "Sydney FC", "Western Sydney Wanderers")[:2] == ("r1", False)
    assert _associer_derby("Sydney FC", "West. Sydney", "Sydney FC", "Western Sydney Wanderers FC")[:2] == ("r1", False)
    assert _associer_derby("Tokyo Verdy", "FC Tokyo", "Tokyo-V", "FC Tokyo")[:2] == ("r1", False)
    assert _associer_derby("FC Vitebsk", "ML Vitebsk", "FC Vitebsk", "Maxline Vitebsk")[:2] == ("r1", False)
    assert _associer_derby("Vitebsk", "FK ML Vitebsk", "FC Vitebsk", "Maxline Vitebsk")[:2] == ("r1", False)


def test_vraies_inversions_conservees():
    # un derby réellement inversé chez la référence reste inversé, comme un match ordinaire inversé
    assert _associer_derby("Tokyo Verdy", "FC Tokyo", "FC Tokyo", "Tokyo Verdy")[:2] == ("r1", True)
    assert _associer_derby("Sydney FC", "West. Sydney", "Western Sydney Wanderers", "Sydney FC")[:2] == ("r1", True)
    assert _associer_derby("Balzan FC", "Floriana FC", "Floriana", "Balzan")[:2] == ("r1", True)
    assert _associer_derby("New York Islanders", "New York Rangers", "New York Rangers", "New York Islanders",
                           sport="hockey")[:2] == ("r1", True)
