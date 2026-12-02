"""Libellés relevés par cotes/inconnus.py le 13/11/2026 et désormais traduits."""
from cotes.direct import betclic, netbet, unibet
from cotes.pulsescore import traduire


def test_unibet_les_2_equipes_marquent():
    assert unibet._canon("Les 2 équipes marquent", "") == "BOTH_TEAMS_TO_SCORE"
    assert unibet._canon("Les 2 équipes marqueront", "") == "BOTH_TEAMS_TO_SCORE"
    assert unibet._canon("Les 2 équipes marquent au moins 2 buts", "") is None


def test_betclic_total_prolongations_et_set():
    assert betclic._classe("Nombre total de buts (prolongations et penaltys inclus)", "A", "B") == "OVER_UNDER"
    assert betclic._classe("1er Set - Vainqueur du Set", "A", "B") == "MATCH_RESULT"
    assert betclic._classe("Penalty dans le match", "A", "B") is None


def _netbet(label):
    m = netbet.marche_depuis({"order": "x", "selection_order_type": "2ways", "bets": [
        {"label": label, "selections": [{"label": "Lyon", "odds": 1.8}, {"label": "Nice", "odds": 2.0}]}]}, "Lyon", "Nice")
    if m is None:
        return None
    ev = {"eventId": "1", "home": "Lyon", "away": "Nice", "startTime": "2026-11-14T18:00:00Z", "markets": [m]}
    return {(l["marche"], l["periode"]) for l in traduire(ev, "netbet", "hockey", "2026-11-13T00:00:00Z")}


def test_netbet_vainqueur_et_set():
    assert _netbet("Qui va gagner le match ? (prolongations incluses)") == {("VAINQUEUR", "MATCH")}
    assert _netbet("Set 2 - Qui va gagner le set ?") == {("VAINQUEUR", "SET2")}
    # MMA et boxe (02/12/2026) : remboursé si nul, comme le vainqueur à deux issues de Pinnacle
    m = netbet.marche_depuis({"order": "x", "selection_order_type": "2ways", "bets": [
        {"label": "Qui va gagner le combat ? (remboursé si match nul)",
         "selections": [{"label": "Jones", "odds": 1.5}, {"label": "Aspinall", "odds": 2.6}]}]}, "Jones", "Aspinall")
    ev = {"eventId": "1", "home": "Jones", "away": "Aspinall", "startTime": "2026-11-14T18:00:00Z", "markets": [m]}
    assert {(l["marche"], l["periode"]) for l in traduire(ev, "netbet", "mma", "2026-11-13T00:00:00Z")} == {
        ("VAINQUEUR", "MATCH")}


def _betclic(nom, sels, sport="tennis", dom="Sinner", ext="Alcaraz"):
    ms = betclic.marches_pulse({"nom": nom, "selections": [{"nom": n, "cote": c} for n, c in sels]}, dom, ext, sport)
    ev = {"eventId": "1", "home": dom, "away": ext, "startTime": "2026-12-03T18:00:00Z", "markets": ms}
    return sorted((l["marche"], l["periode"], l["ligne"], l["issue"], l["cote"])
                  for l in traduire(ev, "betclic", sport, "2026-12-02T00:00:00Z"))


def test_betclic_marches_cotes_par_polymarket_ou_betfair():
    # Relevé du 02/12/2026 : sans équivalent chez Pinnacle, mais cotés par Polymarket (total de sets au tennis) ou
    # Betfair (mi-temps / fin de match).
    sets = [("SETS_TOTAL", "MATCH", 2.5, "MOINS", 1.7), ("SETS_TOTAL", "MATCH", 2.5, "PLUS", 2.1)]
    assert _betclic("Nombre total de sets", [("Plus de 2,5", 2.1), ("Moins de 2,5", 1.7)]) == sets
    assert _betclic("Nombre exact de sets", [("2 sets", 1.7), ("3 sets", 2.1)]) == sets
    assert _betclic("Nombre total de sets", [("2 sets", 1.7), ("3 sets", 2.1)]) == sets
    assert _betclic("3ème Set (Oui/Non)", [("Oui", 2.1), ("Non", 1.7)]) == sets
    assert _betclic("Nombre exact de sets", [("3", 2.6), ("4", 3.1), ("5", 3.5)]) == []     # meilleur des 5
    assert _betclic("4ème Set (Oui/Non)", [("Oui", 2.4), ("Non", 1.5)], "volley") == [
        ("SETS_TOTAL", "MATCH", 3.5, "MOINS", 1.5), ("SETS_TOTAL", "MATCH", 3.5, "PLUS", 2.4)]
    assert _betclic("Mi-temps / Fin de match", [("Lyon / Lyon", 2.5), ("Lyon / Nul", 15.0), ("Nul / Nice", 9.0)],
                    "football", "Lyon", "Nice") == [
        ("HALF_TIME_FULL_TIME", "MATCH", None, "DOM/DOM", 2.5), ("HALF_TIME_FULL_TIME", "MATCH", None, "DOM/NUL", 15.0),
        ("HALF_TIME_FULL_TIME", "MATCH", None, "NUL/EXT", 9.0)]
    assert betclic._classe("Mi-temps / Fin match", "Lyon", "Nice") == "HALF_TIME_FULL_TIME"
    assert betclic._classe("1ère mi-temps - Mi-temps / Fin de match", "Lyon", "Nice") is None
