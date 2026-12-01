"""Page Défis : défis lus chez Unibet, réserve de paris avec cote juste et conseil par défi (cotes/defis.py,
web/defis.js)."""
import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from cotes import defis as D

RACINE = Path(__file__).resolve().parent.parent
T = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
ISO = T.isoformat(timespec="seconds")
DEBUT = (T + timedelta(hours=3)).isoformat(timespec="seconds")
# Page https://www.unibet.fr/promotions/defi du 30/11/2026 (état « serverApp-state », réduit à « PromoChallenge ») :
# trois défis, tous finis ce jour-là (isEnded).
PAGE = (RACINE / "tests" / "fixtures" / "unibet_defis.html").read_text(encoding="utf-8")


def _etat_en_cours():
    etat = D.etat_unibet(PAGE)
    for c in etat[" PromoChallenge"]["challenge"]:
        c["isEnded"] = False
    return etat


def test_defis_unibet_lus_un_par_objectif():
    assert D.defis_unibet(D.etat_unibet(PAGE), T) == []                      # tous finis le 30/11
    defis = D.defis_unibet(_etat_en_cours(), T)
    assert [d["id"] for d in defis] == [f"unibet|2389|{i}" for i in range(5)] + ["unibet|2388|0"]
    bb = defis[-1]
    assert (bb["titre"], bb["type"], bb["mise_min"], bb["cote_min"], bb["marche"]) == (
        "Défis Black Bet", "simple", 5.0, 5.0, "Toutes")
    assert bb["support"] == "Tous les matchs de Basket jusqu'à lundi matin" and bb["inscription"]
    assert bb["recompense"] == {"valeur": 20.0, "nature": "FREEBET", "fixe": True}     # récompense du défi (un objectif)
    assert bb["fin"] == "2026-11-30T10:00:00+01:00" and bb["lien"] == D.UNIBET_DEFIS
    assert "<" not in bb["texte"] and "BonusBet" in bb["texte"]
    jd = defis[0]
    assert jd["recompense"]["valeur"] == 5.0 and jd["support"] == "Tous les matchs de Ligue 1 McDonalds"
    assert jd["bonus"] == {"valeur": 5.0, "nature": "FREEBET", "fixe": True} and jd["objectifs"] == 5
    # la cagnotte (fin le 27/11 à 2 h) n'a pas d'objectif : un seul défi, conditions dans le texte, sans récompense chiffrée
    avant = D.defis_unibet(_etat_en_cours(), datetime(2026, 11, 25, tzinfo=timezone.utc))
    cag = next(d for d in avant if d["id"] == "unibet|2387")
    assert cag["objectif"] is None and cag["recompense"] is None and "Cote minimum par sélection" in cag["texte"]


def test_lire_tous_note_les_erreurs():
    def panne():
        raise D.PageInattendue("HTTP 403")
    defis, erreurs = D.lire_tous(T, {"Unibet": panne, "Autre": lambda: [{"id": "x"}]})
    assert defis == [{"id": "x"}] and erreurs == {"Unibet": "PageInattendue : HTTP 403"}
    with pytest.raises(D.PageInattendue):
        D.etat_unibet("<html>blocage</html>")


def _l(book, mid, marche, issue, cote, ligne=None, dom="Lakers", ext="Celtics", sport="basket", ligue="NBA", debut=DEBUT):
    return {"source": book, "bookmaker": book.lower(), "match_id": f"{book.lower()}|{mid}", "sport": sport,
            "ligue": ligue, "domicile": dom, "exterieur": ext, "debut": debut, "collecte": ISO, "marche": marche,
            "periode": "MATCH", "ligne": ligne, "issue": issue, "cote": cote, "libelle": marche, "lien": None}


def _ref(probas: dict, mid=88):
    return {(m, "MATCH", None, i): {"match_id": mid, "inverse": False, "proba_juste": p, "collecte": ISO}
            for (m, i), p in probas.items()}


def test_reserve_par_bookmaker():
    fr = [_l("Unibet", 1, "VAINQUEUR", "DOM", 1.95), _l("Unibet", 1, "VAINQUEUR", "EXT", 1.85),
          _l("Winamax", 2, "VAINQUEUR", "DOM", 2.00), _l("NetBet", 3, "VAINQUEUR", "DOM", 2.10),
          _l("Unibet", 4, "VAINQUEUR", "DOM", 1.40, dom="Lyon", ext="Monaco", sport="football", ligue="Ligue 1 McDonalds")]
    probas = {("VAINQUEUR", "DOM"): 0.52, ("VAINQUEUR", "EXT"): 0.48}
    idx = {"Pinnacle": {"unibet|1": _ref(probas), "winamax|2": _ref(probas), "netbet|3": _ref(probas),
                        # Lyon 1,40 contre une cote juste de 1,25 : 12 % au-dessus, gardé ; Polymarket ne compte pas
                        "unibet|4": _ref({("VAINQUEUR", "DOM"): 0.8}, mid=90)},
           "Polymarket": {"unibet|1": _ref({("VAINQUEUR", "DOM"): 0.6, ("VAINQUEUR", "EXT"): 0.4}, mid=7)}}
    r = D.reserve(fr, idx, T)
    assert set(r) == {"Unibet", "Winamax"}                                   # NetBet hors des quatre bookmakers
    u = r["Unibet"]
    assert [p[1:] for p in u["paris"]] == [["Lyon", "VAINQUEUR", 1.4, 0.8], ["Lakers", "VAINQUEUR", 1.95, 0.52],
                                           ["Celtics", "VAINQUEUR", 1.85, 0.48]]
    assert u["matchs"][0][:4] == ["Lyon – Monaco", "football", "Ligue 1 McDonalds", DEBUT]
    assert [p[0] for p in u["paris"]] == [0, 1, 1]                          # le n° du match dans « matchs »
    # 12 % sous la cote juste au plus (Celtics à 1,85 : −11 %) ; à 1,60 (−23 %), il n'entre pas
    fr[1] = _l("Unibet", 1, "VAINQUEUR", "EXT", 1.60)
    assert [p[1] for p in D.reserve(fr, idx, T)["Unibet"]["paris"]] == ["Lyon", "Lakers"]


def test_taux_et_publication():
    assert D.taux_conversion({"conversions": {"Unibet": [{"conversion": c} for c in (0.57, 0.54, 0.53)],
                                              "NetBet": [{"conversion": 0.5}], "PMU": []}}) == {"Unibet": 0.54}
    assert D.taux_conversion(None) == {}
    pool = {"Unibet": {"matchs": [["A – B", "basket", "NBA", (T - timedelta(hours=1)).isoformat(), None],
                                  ["C – D", "basket", "NBA", DEBUT, None]],
                       "paris": [[0, "A", "VAINQUEUR", 2.0, 0.5], [1, "C", "VAINQUEUR", 1.9, 0.5]]}}
    defis = [{"id": "fini", "fin": (T - timedelta(minutes=1)).isoformat()}, {"id": "ok", "fin": DEBUT}, {"id": "sans fin"}]
    doc = D.publier(defis, ISO, {}, pool, {"Unibet": 0.54}, T)
    pub = D.publie(doc, T)
    assert [d["id"] for d in pub["defis"]] == ["ok", "sans fin"]
    assert pub["reserve"]["Unibet"] == {"matchs": [["C – D", "basket", "NBA", DEBUT, None]],
                                        "paris": [[0, "C", "VAINQUEUR", 1.9, 0.5]]}
    assert pub["taux"] == {"Unibet": 0.54} and pub["taux_defaut"] == D.TAUX_DEFAUT and pub["defis_lus"] == ISO
    assert D.publie(None, T)["defis"] == []


def test_cycle_relit_toutes_les_30_minutes(tmp_path):
    from cotes.pipeline.analyse import defis_du_cycle
    appels = []

    def lire():
        appels.append(1)
        return [{"id": f"d{len(appels)}", "bookmaker": "Unibet"}], {}
    assert defis_du_cycle(tmp_path, [], {}, None, {}, lire=lire, maintenant=T) == {"defis": 1, "erreurs": {}, "paris": {}}
    defis_du_cycle(tmp_path, [], {}, None, {}, lire=lire, maintenant=T + timedelta(minutes=10))
    assert len(appels) == 1                                                  # relu au plus toutes les 30 min
    defis_du_cycle(tmp_path, [], {}, None, {}, relire=False, lire=lire, maintenant=T + timedelta(hours=1))
    assert len(appels) == 1                                                  # cycle rapide : pas de lecture
    # lecture en échec : les défis d'avant restent
    defis_du_cycle(tmp_path, [], {}, None, {}, lire=lambda: ([], {"Unibet": "HTTP 403"}), maintenant=T + timedelta(hours=1))
    doc = json.loads((tmp_path / "defis.json").read_text())
    assert [d["id"] for d in doc["defis"]] == ["d1"] and doc["erreurs"] == {"Unibet": "HTTP 403"}
    journal = {}
    assert "erreur" in defis_du_cycle(tmp_path, None, {}, None, journal, relire=False, maintenant=T)
    assert journal["echecs"][0]["etape"] == "defis"


def test_le_site_publie_defis_json_et_la_page(tmp_path):
    from cotes.site.construction import construire
    pool = {"Unibet": {"matchs": [["C – D", "basket", "NBA", DEBUT, None]], "paris": [[0, "C", "VAINQUEUR", 1.9, 0.5]]}}
    (tmp_path / "defis.json").write_text(json.dumps(D.publier([{"id": "ok", "fin": DEBUT}], ISO, {}, pool, {}, T)))
    html = construire(tmp_path, tmp_path / "site", T + timedelta(minutes=5)).read_text(encoding="utf-8")
    d = json.loads((tmp_path / "site" / "defis.json").read_text())
    assert [x["id"] for x in d["defis"]] == ["ok"] and d["reserve"] == pool
    assert 'data-o="defis"' in html and 'id="o-defis"' in html and "function dfConseil" in html
    assert "__DEFIS_JS__" not in html


# --------------------------------------------------------------------------- moteur (web/defis.js)

MAINTENANT = "2026-11-28T12:00:00Z"
RESERVE = {"Unibet": {
    "matchs": [["Lakers – Celtics", "basket", "NBA", "2026-11-28T20:00:00Z", "https://www.unibet.fr/x"],
               ["Bulls – Heat", "basket", "NBA", "2026-11-28T21:00:00Z", None],
               ["Lyon – Monaco", "football", "Ligue 1 McDonalds", "2026-11-28T19:00:00Z", None],
               ["Real – Barça", "football", "LaLiga", "2026-11-28T20:00:00Z", None],
               ["Joué", "basket", "NBA", "2026-11-28T11:00:00Z", None]],
    "paris": [[0, "Lakers", "VAINQUEUR", 1.95, 0.52], [0, "Celtics", "VAINQUEUR", 1.80, 0.48],
              [1, "Bulls +12,5", "HANDICAP", 5.5, 0.17], [1, "Heat", "VAINQUEUR", 1.6, 0.6],
              [2, "Lyon", "RESULTAT_1N2", 2.1, 0.47], [2, "Plus de 2,5 buts", "TOTAL", 1.9, 0.5],
              [3, "Real", "RESULTAT_1N2", 1.7, 0.6], [3, "Real 1re mi-temps", "RESULTAT_1N2@MT1", 2.2, 0.47],
              [4, "Déjà commencé", "VAINQUEUR", 9.0, 0.5]]}}
DOC = {"reserve": RESERVE, "taux": {"Unibet": 0.5}, "taux_defaut": 0.5}


def _js(appels: str):
    script = r"""
const vm = require('node:vm'), fs = require('node:fs');
const c = vm.createContext({console, e: s => String(s ?? ''), hm: () => '', lire: () => null, ecrire: () => {},
  document: {getElementById: () => null}});
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), c);
process.stdout.write(JSON.stringify(vm.runInContext(process.argv[2], c)));
"""
    sortie = subprocess.run(["node", "-e", script, str(RACINE / "web" / "defis.js"), appels], capture_output=True,
                            text=True, check=True).stdout
    return json.loads(sortie)


def _conseil(defi: dict):
    return _js(f"(() => {{ const c = dfConseil({json.dumps(defi)}, {json.dumps(DOC)}, Date.parse('{MAINTENANT}'));"
               "c.criteres.ligues = c.criteres.ligues.map(String); return c; })()")


NODE = pytest.mark.skipif(shutil.which("node") is None, reason="node absent")


@NODE
def test_texte_colle_lu():
    x = _js("dfLireTexte(\"Fais un combiné d'au moins 2 sélections côté à 3 : si tu gagnes, tu gagnes 5 € de free bet\")")
    assert x == {"type": "combine", "n_min": 2, "cote_totale_min": 3, "recompense": 5, "nature": "FREEBET",
                 "condition": "gagnant"}
    x = _js("dfLireTexte('Mise minimum : 5 € · Cote minimum par sélection : 1,30 · Nombre minimum de sélections : 3. "
            "Pari remboursé en freebet si perdant, jusqu’à 10 € offerts en freebet')")
    assert (x["mise_min"], x["cote_min"], x["n_min"], x["condition"], x["recompense"]) == (5, 1.3, 3, "perdant", 10)
    x = _js("dfLireTexte('Place un pari simple à cote minimum de 1,80 en live et reçois 2 € en cash')")
    assert (x["type"], x["cote_min"], x["live"], x["recompense"], x["nature"], x["condition"]) == (
        "simple", 1.8, True, 2, "CASH", "place")


@NODE
def test_defi_black_bet_simple_cote_5_basket():
    """Black Bet : pari simple gagnant, cote ≥ 5, basket, 20 € de freebet. Seul « Bulls +12,5 » à 5,5 convient :
    espérance = 5 × (5,5 × 0,17 − 1) + 20 × 0,5 × 0,17 = −0,325 + 1,70."""
    c = _conseil({"bookmaker": "Unibet", "titre": "Défis Black Bet", "objectif": "1 pari simple gagnant", "type": "simple",
                  "mise_min": 5, "cote_min": 5, "support": "Tous les matchs de Basket jusqu'à lundi matin", "marche": "Toutes",
                  "mode": "Pré-match et Live", "recompense": {"valeur": 20, "nature": "FREEBET"},
                  "fin": "2026-11-30T09:00:00Z"})
    assert c["criteres"]["sport"] == "basket" and c["criteres"]["condition"] == "gagnant" and not c["criteres"]["live"]
    (o,) = c["options"]
    assert [j["pari"] for j in o["jambes"]] == ["Bulls +12,5"]
    assert o["evPari"] == pytest.approx(-0.325) and o["evRec"] == pytest.approx(1.7) and o["ev"] == pytest.approx(1.375)


@NODE
def test_combine_matchs_differents_et_cote_totale():
    """Combiné de 2 sélections, cote totale ≥ 3, 5 € si gagnant, mise 10 € : jamais deux paris du même match, jamais un
    match commencé ni une mi-temps quand un marché est imposé."""
    defi = {"bookmaker": "Unibet", "manuel": True, "type": "combine", "n_min": 2, "cote_totale_min": 3, "mise": 10,
            "recompense": 5, "nature": "FREEBET", "condition": "gagnant"}
    c = _conseil(defi)
    for o in c["options"]:
        assert o["cote"] >= 3 and len({j["match"] for j in o["jambes"]}) == 2
        assert "Déjà commencé" not in [j["pari"] for j in o["jambes"]]
    best = c["options"][0]
    attendu = 10 * (best["cote"] * best["p"] - 1) + 5 * 0.5 * best["p"]
    assert best["ev"] == pytest.approx(attendu)
    # toutes les paires possibles : la première a la plus grande espérance
    assert [sorted(j["pari"] for j in best["jambes"])] == [["Lakers", "Real"]]
    c = _conseil({**defi, "competition": "Ligue 1", "n_min": 2})
    assert c["raison"] == "1 match remplit les conditions, il en faut 2 différents"       # un seul match de Ligue 1
    c = _conseil({**defi, "sport": "football", "marche": "Résultat du match", "cote_totale_min": None})
    assert sorted(j["pari"] for j in c["options"][0]["jambes"]) == ["Lyon", "Real"]      # pas « Real 1re mi-temps »


@NODE
def test_conditions_place_perdant_et_refus():
    base = {"bookmaker": "Unibet", "manuel": True, "type": "simple", "mise": 10, "recompense": 10, "nature": "FREEBET",
            "sport": "football"}
    place = _conseil({**base, "condition": "place"})["options"][0]
    assert place["pRec"] == 1 and place["evRec"] == pytest.approx(5)
    perdant = _conseil({**base, "condition": "perdant"})["options"][0]
    assert perdant["pRec"] == pytest.approx(1 - perdant["p"])
    joueurs = _conseil({"bookmaker": "Unibet", "objectif": "1 pari simple Joueur décisif gagnant", "type": "simple",
                        "support": "Tous les matchs de Ligue 1 McDonalds", "marche": "\"Joueur buteur ou passeur décisif\" uniquement",
                        "recompense": {"valeur": 5, "nature": "FREEBET"}})
    assert "sans cote juste" in joueurs["raison"] and joueurs["criteres"]["ligues"]
    assert "live" in _conseil({**base, "live": True})["raison"]
    assert "non suivi" in _conseil({**base, "bookmaker": "NetBet"})["raison"]


@NODE
def test_simple_ou_combine_compare_les_deux():
    """« Simple ou combiné, cote 3 » : un simple à 5,5 (Bulls +12,5) et les combinés de cote totale ≥ 3 sont classés
    ensemble ; le combiné Lakers + Real (3,31, espérance positive) passe devant le simple."""
    x = _js("dfLireTexte('Pari simple ou combiné coté à 3 minimum : 5 € de freebet si gagnant')")
    assert (x["type"], x["cote_totale_min"]) == ("les_deux", 3)
    defi = {"bookmaker": "Unibet", "manuel": True, "type": "les_deux", "n_min": 2, "cote_totale_min": 3, "mise": 10,
            "recompense": 5, "nature": "FREEBET", "condition": "gagnant"}
    c = _conseil(defi)
    assert c["criteres"]["n_min"] == 2
    assert sorted(j["pari"] for j in c["options"][0]["jambes"]) == ["Lakers", "Real"]
    assert all(o["cote"] >= 3 for o in c["options"])
    assert [o["ev"] for o in c["options"]] == sorted((o["ev"] for o in c["options"]), reverse=True)
    simple = _conseil({**defi, "type": "simple"})["options"]
    assert all(len(o["jambes"]) == 1 for o in simple) and simple[0]["jambes"][0]["pari"] == "Bulls +12,5"
    assert simple[0]["ev"] < c["options"][0]["ev"] == _conseil({**defi, "type": "combine"})["options"][0]["ev"]
    # basket, cote 5 : le simple Bulls +12,5 (−0,23 €) bat le combiné Bulls + Lakers (10,7 ; −0,30 €)
    basket = _conseil({**defi, "sport": "basket", "cote_totale_min": 5})["options"]
    assert [j["pari"] for j in basket[0]["jambes"]] == ["Bulls +12,5"] and len(basket[1]["jambes"]) == 2


@NODE
def test_sport_lu_au_dela_du_support():
    """Winter Lights (Unibet, 1/12/2026) : ni support ni objectif ; « Basket » dans le titre et « Sports éligibles :
    Basketball uniquement » dans la description. Avant : combinés de football proposés. Basket seulement désormais."""
    defi = {"bookmaker": "Unibet", "titre": "Winter Lights - Défis Combinés Basket", "objectifs": 0, "objectif": None,
            "texte": "Gagne 1 des 10 combinés avec la plus grosse cote d'ici vendredi matin\n- Mise minimum : 2€\n"
                     "- Cote minimum : Pas de cote minimum\n- Moment du pari : Pré-match ou live\n"
                     "- Type de pari : Pari combiné de 2 sélections minimum\n- Sports éligibles : Basketball uniquement",
            "conditions": "- Les paris réalisés en freebets ne sont pas pris en compte"}
    c = _conseil(defi)
    cr = c["criteres"]
    assert (cr["sports"], cr["origine_sport"], cr["type"], cr["n_min"], cr["mise"], cr["live"], cr["concours"]) == (
        ["basket"], "les conditions du défi", "combine", 2, 2, False, True)
    assert c["options"] and all(j["sport"] == "basket" for o in c["options"] for j in o["jambes"])
    # sans la ligne « Sports éligibles » : le titre suffit
    sans = _conseil({**defi, "texte": defi["texte"].replace("- Sports éligibles : Basketball uniquement", "")})["criteres"]
    assert (sans["sports"], sans["origine_sport"]) == (["basket"], "le titre")
    # « tous sports » mais titre basket : basket (le plus strict)
    tous = _conseil({**defi, "texte": defi["texte"].replace("Basketball uniquement", "Tous sports")})["criteres"]
    assert tous["sports"] == ["basket"]


@NODE
def test_sport_ambigu_ou_promo_sans_pari():
    base = {"bookmaker": "Unibet", "objectif": "1 combiné gagnant", "type": "combine", "mise_min": 2}
    c = _conseil({**base, "titre": "Défi Basket", "support": "Tous les matchs de Ligue 1"})
    assert c["raison"].startswith("sport ambigu") and "options" not in c
    # un sport nommé l'emporte sur une compétition qui ressemble au football
    c = _conseil({**base, "titre": "Défi", "support": "Basketball Champions League"})["criteres"]
    assert c["sports"] == ["basket"]
    # football américain n'est pas du football
    assert _js("dfSports('NFL : football américain')") == ["football_americain"]
    assert _js("dfSports('Football ou basket')") == ["basket", "football"]
    # tirage au sort (Bonus Rush) : aucune condition de pari
    rush = _conseil({"bookmaker": "Unibet", "titre": "Bonus Rush", "objectifs": 0, "objectif": None,
                     "texte": "Fais partie des 200 joueurs qui remporteront 5€ chacun en BonusBets ! Suis notre compte X "
                              "et clique sur le bouton « Je participe »"})
    assert "rien à jouer" in rush["raison"]


# --------------------------------------------------------------------------- scanner des conditions

def _scan(texte: str, ref: str = "2026-12-01T12:00:00Z"):
    return _js(f"dfScanner({json.dumps(texte)}, Date.parse('{ref}'))")


@NODE
def test_scanner_defis_unibet_reels():
    """Les défis réels du relevé (fixture du 28/11) : chaque ligne « Libellé : valeur » et chaque puce du règlement est
    classée, aucune n'est « non comprise », et la Cagnotte Combiné (sans objectif) est lue entièrement dans son texte."""
    etat = D.etat_unibet(PAGE)
    for c in next(v for k, v in etat.items() if k.strip() == "PromoChallenge")["challenge"]:
        c["isEnded"] = False
    defis = D.defis_unibet(etat, datetime(2026, 11, 24, tzinfo=timezone.utc))
    for d in defis:
        cr = _conseil(d)["criteres"]
        assert [l for l in cr["lignes"] if l["statut"] == "inconnu"] == [], d["titre"]
    cagnotte = next(d for d in defis if d["titre"] == "Cagnotte Combiné")
    cr = _conseil(cagnotte)["criteres"]
    assert (cr["type"], cr["n_min"], cr["cote_min"], cr["mise"], cr["sports"], cr["condition"], cr["live"]) == (
        "combine", 5, 1.3, 5, ["football"], "gagnant", False)
    assert (cr["debut_min"], cr["fin"]) == ("2026-11-24T09:00:00.000Z", "2026-11-26T22:59:00.000Z")
    joueurs = next(d for d in defis if d["titre"] == "Défis Joueurs décisifs")
    assert _conseil(joueurs)["criteres"]["fin"] == "2026-11-30T01:00:00.000Z"      # période « … au 30 novembre 02h00 »


@NODE
def test_scanner_textes_colles():
    s = _scan("Conditions :\n- Sport : Tennis\n- Type de pari : Simple ou combiné\n- Nombre de sélections : entre 3 et 5\n"
              "- Cote maximum par sélection : 2,50\n- Cote totale minimum : 4\n- Mise : 10 € maximum\n"
              "- Marché : Vainqueur du match\n- Période : du 5 au 7 décembre\n- Live uniquement\n"
              "- Toutes les sélections doivent être cotées à 1,40 minimum\n- Code promo : HIVER")
    ch = s["champs"]
    assert (ch["sports"], ch["type"], ch["n_min"], ch["n_max"], ch["cote_max"], ch["cote_totale_min"], ch["mise_max"],
            ch["marches"], ch["live"], ch["cote_min"]) == (
        ["tennis"], "les_deux", 3, 5, 2.5, 4, 10, ["RESULTAT_1N2", "VAINQUEUR"], True, 1.4)
    assert "mise_min" not in ch
    assert ch["fin_max"] == _js("Date.parse('2026-12-07T22:59:00Z')")               # 7 décembre, fin de journée
    inconnues = [l["texte"] for l in s["lignes"] if l["statut"] == "inconnu"]
    assert inconnues == ["Code promo : HIVER"]
    # dates : heure avant ou après le jour, heure d'hiver, passage à l'année suivante
    assert _js("dfDates('entre 10h00 le mardi 1er décembre et 10h00 le vendredi 4 décembre', Date.parse('2026-12-01T00:00:00Z'))"
               ".map(x => new Date(x.t).toISOString())") == ["2026-12-01T09:00:00.000Z", "2026-12-04T09:00:00.000Z"]
    assert _js("new Date(dfDates('le 5 janvier à 20h', Date.parse('2026-12-01T00:00:00Z'))[0].t).toISOString()") == \
        "2027-01-05T19:00:00.000Z"
    # récit : un montant cité ne devient pas la récompense ; « combiné » cité en passant n'impose pas le type
    s = _scan("On te propose 10 promotions pour gagner 100€ de BonusBet par mois.\n- Les MyBet sont comptés (1 MyBet = 1 sélection de ton combiné)")
    assert s["champs"] == {} and s["lignes"][0]["statut"] == "info"


@NODE
def test_scanner_filtre_regle_avant_cote_max_et_alerte():
    """« Paris réglés avant » : un match qui finit après la limite est écarté (basket : 2 h 30) ; cote maximale par
    sélection ; une condition non comprise met une alerte sur la carte sans bloquer le conseil."""
    defi = {"bookmaker": "Unibet", "titre": "Défi NBA", "objectif": None, "texte":
            "- Type de pari : Pari simple\n- Mise minimum : 5 €\n- Sports éligibles : Basket\n"
            "- Tous vos paris réglés avant 22h30 le samedi 28 novembre\n- Cote maximum : 2,00\n- Parrainage : obligatoire"}
    c = _conseil(defi)
    cr = c["criteres"]
    assert cr["regle_avant"] == "2026-11-28T21:30:00.000Z" and cr["cote_max"] == 2
    # Lakers – Celtics (20 h UTC) finit à 22 h 30 UTC, après 21 h 30 : écarté ; Bulls – Heat (21 h) aussi
    assert c["raison"].startswith("aucun pari Unibet")
    c = _conseil({**defi, "texte": defi["texte"].replace("22h30 le samedi 28 novembre", "23h59 le dimanche 29 novembre")})
    assert {j["pari"] for o in c["options"] for j in o["jambes"]} <= {"Lakers", "Celtics", "Heat"}   # pas « Bulls +12,5 » (5,5)
    assert [l["texte"] for l in c["criteres"]["lignes"] if l["statut"] == "inconnu"] == ["Parrainage : obligatoire"]
    html = _js(f"dfCarte({json.dumps(defi)}, {json.dumps(DOC)}, false)")
    assert "condition non comprise : à lire" in html and "Conditions scannées" in html
