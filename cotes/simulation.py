"""Paris simulés : 10 € misés à la première détection d'une erreur de cote, par référence.

Simulations = tranches d'écart qui ne se chevauchent pas (écart = cote française × probabilité juste − 1),
à la première détection :
    A 2 à 3 %, B 3 à 4 %, C 4 à 5 %, D 5 à 7 %, E 7 % et plus   (cotes jusqu'à 10)
    X « cotes > 10 », écart ≥ 3 %                               (à part : cote juste imprécise, gros aléa)
Un pari n'est pris qu'une fois par référence, bookmaker et sélection (à la cote vue à la première
détection) et appartient à une seule simulation : « A+B » = les paris de 2 à 4 %, chacun compté une fois.
Chaque référence (Pinnacle, Betfair, Polymarket, Matchbook, Smarkets, Consensus) a ses paris.
Kalshi n'est plus collecté ; le nom reste dans la liste pour les paris déjà enregistrés.
"""
from __future__ import annotations


import hashlib
from math import isfinite
from datetime import datetime, timedelta, timezone

from . import VERSION
from .marches import cle
from .liens import lien_match
from .temps import date_iso

MISE = 10.0
# Plafond de cote à la prise (décidé le 11/11/2026). Sur les paris réglés, ≤ 5 : ROI +3,6 % (3 192 paris) ;
# 5–10 : −33 % ; > 15 : réussite de 0 à 3 % et ROI de −39 à −80 %, avec des écarts annoncés de 12 à 20 %
# (cotes fantômes, biais favori/outsider de la cote juste). Les anciens paris restent comptés tels quels.
COTE_MAX_PRISE = 5.0
# Règle de prise : celle figée le 14/11/2026 (cotes/regle_principale.py), appliquée comme le plafond de cote : plus
# de nouveaux paris hors règle, et les anciens sortent de tous les bilans du site (archivés dans hors_plafond.json,
# jamais supprimés des données). Les exclusions du 19/11 (volley, total au basket) sont retirées le 20/11 : choisies
# sur les données qui les jugeaient (audit du 20/11), elles empêcheraient de juger la règle figée.
ECART_MIN_PRISE = 0.03
BOOKMAKERS_EXCLUS = ("OlyBet",)
# Winamax : hors règle jusqu'au 1/12/2026 (CLV Pinnacle ≈ 0, docs/historique/strategie-mises.md), repris ensuite (analyse du 1/12,
# docs/analyses-filtres/2026-12-01-winamax-betclic.md) : ses paris d'avant restent hors règle, ceux d'après sont pris et
# réglés, et joués seulement s'ils sont repérés par 2 sources ou plus (``motif_hors_jeu``).
REPRISES = {"Winamax": "2026-12-01T18:00:00+00:00"}
SPORTS_EXCLUS: tuple[str, ...] = ()
MARCHES_EXCLUS_PAR_SPORT: dict[str, tuple[str, ...]] = {}
AVANCE_MAX_PRISE_H = 24.0
# Horizon de prise : 36 h avant le match (horizon de la collecte). Les paris de 24 à 36 h, observés du 30/11 au 3/12,
# sont joués depuis le 3/12 (``AVANCE_MAX_JEU_H``) ; la règle figée du 14/11 reste jugée à 24 h.
AVANCE_MAX_OBSERVATION_H = 36.0
INF = float("inf")
# Âge maximal de chaque lecture (cote française et références) à la décision. 15 min jusqu'au 20/11/2026 ; audit du
# 20/11 : un prix Pinnacle de plus de 5 min fabrique de fausses values (CLV −1,82 % au-delà, +3,09 % en deçà, sur les
# deux moitiés de la période).
FRAICHEUR_PRISE_MIN = 5
SIMULATIONS = {     # écart dans [ecart, ecart_max[, cote dans [cote_min, cote_max]
    "A": {"ecart": 0.02, "ecart_max": 0.03, "cote_min": 1.0, "cote_max": 10.0, "nom": "2 à 3 %"},
    "B": {"ecart": 0.03, "ecart_max": 0.04, "cote_min": 1.0, "cote_max": 10.0, "nom": "3 à 4 %"},
    "C": {"ecart": 0.04, "ecart_max": 0.05, "cote_min": 1.0, "cote_max": 10.0, "nom": "4 à 5 %"},
    "D": {"ecart": 0.05, "ecart_max": 0.07, "cote_min": 1.0, "cote_max": 10.0, "nom": "5 à 7 %"},
    "E": {"ecart": 0.07, "ecart_max": INF, "cote_min": 1.0, "cote_max": 10.0, "nom": "7 % et plus"},
    # X (cotes > 10) : retirée le 11/11/2026 avec le plafond de cote à 5 (COTE_MAX_PRISE).
}


def motif_hors_regle(p: dict, avance_max_h: float = AVANCE_MAX_PRISE_H) -> str | None:
    """Pourquoi un pari (ou une opportunité) sort de la règle de prise, ou None s'il y entre. Une valeur absente ne
    l'exclut pas (``placer`` exige déjà une cote et un écart valides). ``avance_max_h`` : 24 h pour la règle, 36 h à la
    prise (``AVANCE_MAX_OBSERVATION_H`` : paris de 24 à 36 h pris pour être observés)."""
    cote, ecart = p.get("cote"), p.get("ecart")
    if _nombre_fini(cote) and cote > COTE_MAX_PRISE:
        return f"cote > {COTE_MAX_PRISE:g}"
    if _nombre_fini(ecart) and round(ecart, 6) < ECART_MIN_PRISE:
        return "écart < 3 %"
    if p.get("bookmaker") in BOOKMAKERS_EXCLUS:
        return p["bookmaker"]
    if p.get("bookmaker") in REPRISES:
        t = _heure(p.get("detecte"))
        if not t or not t.tzinfo or t < _heure(REPRISES[p["bookmaker"]]):
            return p["bookmaker"]
    sport = p.get("sport")
    if sport in SPORTS_EXCLUS:
        return sport
    if p.get("marche") in MARCHES_EXCLUS_PAR_SPORT.get(sport, ()):
        return f"{sport} · {p['marche'].lower()}"
    t, debut = _heure(p.get("detecte")), _heure(p.get("debut"))
    if t and debut and t.tzinfo and debut.tzinfo and (debut - t).total_seconds() > avance_max_h * 3600:
        return f"plus de {avance_max_h:g} h avant le match"
    return None


# Règle jouée (filtre B, choix de l'utilisateur le 3/12/2026, docs/analyses-filtres/2026-12-03-filtres.md) : la règle de
# prise jusqu'à 36 h avant le match, écart ≥ 4 %, Betclic à écart ≥ 10 %, Winamax et Polymarket seulement si une 2ᵉ
# référence repère la même cote, référence Betfair observée. Appliquée à TOUS les paris, anciens compris : les bilans
# du site suivent la règle du jour (5/10 → 3/12 : +947 €, ROI +15 %, pire semaine −96 €, Kelly ⅛ × sources, 1 000 €).
# Les autres paris restent pris et réglés (« observés ») : ils nourrissent l'analyse des filtres et le jugement de la
# règle figée du 14/11 (24 h, ``motif_hors_regle``), mais sortent des alertes et des bilans.
# - écart ≥ 4 % (30/11) : écart 3–4 %, 39 % des paris pour 0 € sur les deux périodes ;
# - Betclic à 10 % (1/12) : CLV +13,7 % puis +10,3 %, ROI +6,6 % puis +9,1 % (64 paris), en dessous ROI négatif ;
# - Winamax à 2 sources (1/12) : CLV +5,6 % puis +10,0 % (33 paris), une seule source CLV −0,5 % ;
# - Polymarket seul (3/12) : depuis l'élargissement de sa lecture (8/11), 87 paris, ROI −39 %, CLV Pinnacle −3,8 % ;
# - 24 à 36 h (3/12) : 255 paris, ROI +11,8 %, CLV +2,6 %, positifs sur les deux moitiés ;
# - mise ≥ 4 € pour 1 000 € (3/12, Kelly ⅛ corrigé × sources, soit 0,4 % de la bankroll) : les mises sous 4 € faisaient
#   46 % des paris pour −41 € ; sans elles, 9,5 paris par jour au lieu de 17, +988 € au lieu de +947 €, ROI +18,8 %.
ECART_MIN_JEU = 0.04
MISE_MIN_JEU = 4.0
AVANCE_MAX_JEU_H = 36.0
BOOKMAKERS_OBSERVES = ("Betclic",)
BOOKMAKERS_SEULEMENT_OBSERVES = ("Genybet",)
ECART_MIN_BETCLIC = 0.10
SOURCES_MIN_WINAMAX = 2
REFERENCES_SEULES_OBSERVEES = ("Polymarket",)
# Matchbook hors football et tennis (basket, hockey, football américain lus depuis le 08/12/2026, sans règlement
# Matchbook relu) : observé tant qu'une 2ᵉ référence jouée ne repère pas la même cote, comme Polymarket.
SPORTS_MATCHBOOK_VERIFIES = frozenset({"football", "tennis"})
# Références jouées : les seules comptées comme sources (mise × sources, Winamax et Polymarket à 2 références).
# Revue du 04/12/2026 (docs/analyses-filtres/2026-12-04-revue.md) : le Consensus, moyenne des autres références,
# comptait comme une source de plus (mise × 3 pour 2 vraies références ; Polymarket « confirmé » par sa propre moyenne :
# 10 paris, ROI −19,5 %, CLV −5,5 %). Il reste une référence de prise, jouée si une référence jouée repère la cote.
REFERENCES_JOUEES = ("Pinnacle", "Polymarket", "Matchbook")
# Références observées : leurs paris sont pris et réglés, jamais alertés ni comptés. Betfair (relais en Irlande,
# 2/12/2026) : à juger sur sa CLV. Smarkets : hors décision (README). Kalshi : arrêté en octobre (04/12/2026).
# Modèle (08/12/2026, cotes/modele_lignes.py) : cote juste estimée des lignes que Pinnacle ne cote pas, à juger sur sa CLV.
REFERENCES_OBSERVEES = ("Betfair", "Smarkets", "Kalshi", "Modèle")
# Âge réel du prix Pinnacle (en-tête Age du cache, ``age_prix_pinnacle_s``) : la fraîcheur de 5 min ne contrôle que
# l'heure de notre lecture. Revue du 04/12/2026, 1 014 paris Pinnacle de la règle à 36 h : CLV +2,8 % sous 1 min,
# +2,2 % de 3 à 5 min, +0,8 % de 5 à 8 min, −0,6 % au-delà (−3,0 % depuis le 20/11). Seuil de 8 min abaissé à 2 min le
# 06/12/2026 : paris uniques depuis le 20/11, CLV +0,49 % (68) puis +0,41 % (101) sous 2 min sur les deux moitiés
# (20–29/11, 30/11–6/12) ; depuis le 30/11, −3,6 % de 3 à 8 min et −4,8 % au-delà. Au-delà de 2 min, un pari Pinnacle
# (ou Consensus, qui en dépend) d'une seule référence jouée est observé ; une 2ᵉ référence confirme le prix.
# Abaissé à 60 s le 08/12/2026 (docs/analyses-filtres/2026-12-08-analyse-complete.md) : règle jouée depuis le 20/11,
# CLV +3,5 % sous 60 s contre +1,8 % sous 120 s ; détections ≥ 4 % de 60 à 120 s : −3,7 %.
AGE_PINNACLE_MAX_S = 60
REFERENCES_AGE_PINNACLE = ("Pinnacle", "Consensus")


def ecart_min_jeu(bookmaker) -> float:
    """Écart minimal joué chez ce bookmaker : ``ECART_MIN_BETCLIC`` chez Betclic, ``ECART_MIN_JEU`` ailleurs."""
    return ECART_MIN_BETCLIC if bookmaker in BOOKMAKERS_OBSERVES else ECART_MIN_JEU


# Cote minimale des alertes (diagnostic du 06/12/2026, docs/analyses-filtres/2026-12-06-diagnostic.md) : la règle de jeu
# doit encore tenir au prix trouvé en ouvrant l'alerte. Avant : cote juste × 1,02 (écart 2 %), alors que la règle joue à
# 4 % (Betclic 10 %). Paris du 10/11 au 06/12 relus 3 min après la décision : joués à ce prix s'il garde l'écart de
# jeu, CLV +1,7 % (316) ; ceux qu'on jouait encore entre 2 % et le seuil, CLV −2,7 % (204), négative sur chaque période.
COTE_MIN_PLANCHER = 1.30


def cote_min_jeu(juste, bookmaker) -> float | None:
    """Cote la plus basse à jouer : cote juste × (1 + écart minimal joué chez ce bookmaker), 1,30 au moins ; None sans
    cote juste."""
    j = _nombre_fini_valeur(juste)
    if j is None or j <= 1:
        return None
    return round(max(COTE_MIN_PLANCHER, j * (1 + ecart_min_jeu(bookmaker))), 3)


def motif_hors_jeu(p: dict, sources: int | None = None) -> str | None:
    """Pourquoi un pari n'est ni alerté ni compté dans les bilans, ou None s'il est joué : hors règle de prise à 36 h
    (``motif_hors_regle``), ou dans la règle mais seulement observé (écart < 4 %, Betclic sous 10 % d'écart, Genybet
    en observation seule, Winamax ou Polymarket d'une seule source, référence observée, Consensus sans référence jouée,
    prix Pinnacle de plus de 60 s en une source, mise Kelly ⅛ × sources sous ``MISE_MIN_JEU`` pour 1 000 €). Même règle
    pour tous les paris, quelle que soit leur date.
    ``sources`` : nombre de références jouées qui repèrent la même cote française (``compteur_sources``, 0 possible) ;
    inconnu (None) = une."""
    motif = motif_hors_regle(p, AVANCE_MAX_JEU_H)
    if motif:
        return motif
    n = 1 if sources is None else sources
    ecart = p.get("ecart")
    if _nombre_fini(ecart) and round(ecart, 6) < ECART_MIN_JEU:
        return "écart < 4 % (observé)"
    if p.get("bookmaker") in BOOKMAKERS_SEULEMENT_OBSERVES:
        return f"{p['bookmaker']} (observé)"
    if p.get("bookmaker") in BOOKMAKERS_OBSERVES and (not _nombre_fini(ecart) or round(ecart, 6) < ECART_MIN_BETCLIC):
        return f"{p['bookmaker']} (observé)"
    if p.get("bookmaker") == "Winamax" and n < SOURCES_MIN_WINAMAX:
        return "Winamax, 1 source (observé)"
    if p.get("reference") in REFERENCES_SEULES_OBSERVEES and n < 2:
        return f"{p['reference']} seul (observé)"
    if p.get("reference") == "Matchbook" and p.get("sport") not in SPORTS_MATCHBOOK_VERIFIES and n < 2:
        return f"Matchbook {p.get('sport')} seul (observé)"
    if p.get("reference") in REFERENCES_OBSERVEES:
        return f"référence {p['reference']} (observé)"
    if p.get("reference") == "Consensus" and n < 1:          # Polymarket seul ne compte pas (nombre_sources)
        return "Consensus sans référence jouée (observé)"
    age = p.get("age_prix_pinnacle_s")
    if p.get("reference") in REFERENCES_AGE_PINNACLE and n < 2 and _nombre_fini(age) and age > AGE_PINNACLE_MAX_S:
        return f"prix Pinnacle de plus de {AGE_PINNACLE_MAX_S} s (observé)"
    if MISE_MIN_JEU and mise_conseillee(p) * facteur_sources(n) < MISE_MIN_JEU:
        return "mise < 4 € (observé)"
    return None


def observe(p: dict, sources: int | None = None) -> bool:
    """Pari pris seulement pour être observé : ni alerte ni bilan (``motif_hors_jeu``), mais dans l'horizon de prise
    (``AVANCE_MAX_OBSERVATION_H``)."""
    return motif_hors_regle(p, AVANCE_MAX_OBSERVATION_H) is None and motif_hors_jeu(p, sources) is not None


# Sources comptées comme l'alerte en direct les voit (notifications.flux), sans regard vers l'avenir : les références
# jouées qui ont repéré la cote au plus tard dans le relevé de la décision (MEME_RELEVE_S) ; si le pari n'est pas
# jouable ainsi (Winamax ou Polymarket d'une source, prix Pinnacle ancien…), celles arrivées dans les
# FENETRE_SOURCES_MIN minutes où l'alerte peut encore partir. Revue du 04/12/2026 : en comptant toutes les références qui
# avaient fini par repérer la cote, 28 paris joués au bilan (+60 €) n'auraient jamais été alertés.
MEME_RELEVE_S = 60
FENETRE_SOURCES_MIN = 15


def _decide_le(p: dict) -> datetime | None:
    """Heure de décision d'un pari : sa détection, ou ``decide_le`` si la décision est venue après."""
    t, d = _heure(p.get("detecte")), _heure(p.get("decide_le"))
    if t is None or t.tzinfo is None:
        return None
    return d if d is not None and d.tzinfo is not None and d > t else t


def nombre_sources(reference, refs) -> int:
    """Sources d'un pari de ``reference`` quand les références jouées ``refs`` repèrent sa cote française : sa propre
    référence comprise si elle est jouée. 0 pour un pari du Consensus que seul Polymarket repère : Polymarket seul est
    observé, il ne rend pas le Consensus jouable (relecture du 04/12/2026 : 2 des 5 paris du Consensus joués)."""
    refs = set(refs) & set(REFERENCES_JOUEES)
    if reference in REFERENCES_JOUEES:
        refs.add(reference)
    elif refs <= set(REFERENCES_SEULES_OBSERVEES):
        return 0
    return len(refs)


def source_comptee(p: dict) -> bool:
    """Pari (ou opportunité) qui compte comme source : référence jouée et cote dans la règle de prise (écart ≥ 3 %…),
    quelle que soit l'avance sur le match. Relecture du 04/12/2026 : un écart de 2 % (anciennes règles) doublait la mise
    au bilan alors que l'alerte en direct ne le compte pas."""
    return p.get("reference") in REFERENCES_JOUEES and motif_hors_regle(p, float("inf")) is None


def compteur_sources(paris: list[dict]):
    """Fonction pari -> nombre de références jouées (``REFERENCES_JOUEES``) qui repèrent sa cote française parmi
    ``paris`` (``source_comptee``), connues à sa décision (voir ``FENETRE_SOURCES_MIN``), comptées par
    ``nombre_sources``. Ni une référence observée ni le Consensus (moyenne des autres) ne comptent. 0 pour un pari du
    Consensus qu'aucune référence jouée (ou Polymarket seul) ne repère ; 1 au moins sinon."""
    premieres: dict[tuple, dict[str, datetime]] = {}
    for p in paris:
        k, r, t = cle_selection_unique(p), p.get("reference"), _decide_le(p)
        if k is None or t is None or not source_comptee(p):
            continue
        d = premieres.setdefault(k, {})
        if r not in d or t < d[r]:
            d[r] = t

    def compter(p: dict) -> int:
        d = premieres.get(cle_selection_unique(p)) or {}
        r, t = p.get("reference"), _decide_le(p)
        if t is None:
            return nombre_sources(r, d)
        n = nombre_sources(r, [x for x, u in d.items() if u <= t + timedelta(seconds=MEME_RELEVE_S)])
        if motif_hors_jeu(p, n) is not None:
            n = nombre_sources(r, [x for x, u in d.items() if u <= t + timedelta(minutes=FENETRE_SOURCES_MIN)])
        return n
    return compter


def dans_regle_sauf_bookmaker(p: dict) -> bool:
    """La règle de prise sans l'exclusion des bookmakers : sert à afficher à part les values Winamax, jamais prises."""
    return motif_hors_regle({**p, "bookmaker": None}) is None


def simulation_de(ecart: float, cote: float) -> str | None:
    """La simulation (une seule) d'une opportunité, ou None."""
    if not _nombre_fini(ecart) or not _cote_valide(cote):
        return None
    for code, s in SIMULATIONS.items():
        if s["ecart"] <= ecart < s["ecart_max"] and s["cote_min"] <= cote <= s["cote_max"]:
            return code
    return None
REFERENCES = ["Pinnacle", "Betfair", "Polymarket", "Matchbook", "Smarkets", "Kalshi", "Modèle", "Consensus"]


def _id(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:16]


def placer(opportunites: list[dict], paris: list[dict], maintenant: datetime | None = None,
           exclus: set[str] | frozenset[str] = frozenset(), sans_exclusion_bookmaker: bool = False,
           avance_max_h: float = AVANCE_MAX_OBSERVATION_H) -> list[dict]:
    """Ajoute les nouveaux paris (modifie `paris`) et renvoie ceux qui viennent d'être pris. Un pari par
    référence, bookmaker et sélection, à la première détection, rangé dans la tranche de son écart. Un même
    pari vu chez plusieurs bookmakers = paris distincts (on sait ainsi lequel se trompe le plus souvent).
    ``exclus`` : identifiants à ne jamais reprendre (paris « supprime » de resultats_manuels.json).
    ``sans_exclusion_bookmaker`` : la règle sans ``BOOKMAKERS_EXCLUS``, pour le suivi de Winamax
    (cotes/winamax_suivi.py), jamais pour les paris. ``avance_max_h`` : 36 h par défaut (paris de 24 à 36 h pris pour
    être observés, ``observe``)."""
    deja = {p["id"] for p in paris} | set(exclus)
    nouveaux = []
    lot = maintenant or datetime.now(timezone.utc)
    admissibles = [o for o in opportunites if _nombre_fini(o.get("ecart"))
                  and _cote_valide(o.get("cote")) and _cote_valide(o.get("cote_juste"))]
    for o in sorted(admissibles, key=lambda o: -o["ecart"]):
        if o.get("suspect") or o.get("pariable") is False:
            continue
        decision = maintenant or datetime.now(timezone.utc)
        debut = _heure(o.get("debut"))
        if not debut or not debut.tzinfo or debut <= decision + timedelta(seconds=30):
            continue
        if not _lectures_fraiches(o, decision, debut):
            continue
        if motif_hors_regle({**o, "detecte": decision.isoformat(),
                             **({"bookmaker": None} if sans_exclusion_bookmaker else {})}, avance_max_h):
            continue
        code = simulation_de(o["ecart"], o["cote"])
        if code is None:
            continue
        pid = _id(o["reference"], o["match_id"], *cle(o))
        if pid in deja:
            continue
        deja.add(pid)
        p = {"id": pid, "simulation": code, "reference": o["reference"], "detecte": o["detecte"],
             "decide_le": decision.isoformat(timespec="microseconds"), "lot_decision": lot.isoformat(),
             "collecte_debut": o.get("collecte_debut"), "collecte_recue": o.get("collecte_recue"),
             "bookmaker": o["bookmaker"], "sport": o["sport"], "ligue": o.get("ligue"),
             "match_id": o["match_id"], "domicile": o["domicile"], "exterieur": o["exterieur"],
             "debut": o["debut"], "marche": o["marche"], "periode": o["periode"], "ligne": o.get("ligne"),
             "issue": o["issue"], "pari": o["pari"], "libelle_bookmaker": o.get("libelle_bookmaker"),
             "cote": o["cote"], "cote_juste": o["cote_juste"], "cote_reference": o.get("cote_reference"),
             "lu_reference": o.get("lu_reference"), "ecart": o["ecart"], "mise": MISE,
             "ecart_polymarket": o.get("ecart_polymarket"),
             "ecart_smarkets": o.get("ecart_smarkets"),
             # filtres à tester, descriptifs : mesurés à la prise, absents des anciens paris
             "trj_bookmaker": o.get("trj_bookmaker"), "limite_pinnacle": o.get("limite_pinnacle"),
             "marge_pinnacle": o.get("marge_pinnacle"), "mouvement_pinnacle": o.get("mouvement_pinnacle"),
             "mouvement_s": o.get("mouvement_s"), "mouvement_z": o.get("mouvement_z"),
             "mouvement_lignes": o.get("mouvement_lignes"),
             # âge réel du prix Pinnacle à la lecture (cache Cloudflare : jusqu'à ~15 min), absent des anciens paris
             "age_prix_pinnacle_s": o.get("age_prix_pinnacle_s"),
             "flux_pinnacle": o.get("flux_pinnacle"),
             "ecart_pinnacle": o.get("ecart_pinnacle"),
             # âge de la cote française à la décision : ce qu'on peut vraiment jouer (les alertes exigent moins de 5 min)
             "age_cote_prise_s": _age_s(o.get("collecte_recue") or o.get("detecte"), decision),
             "statut": "en_cours", "gain": None, "cote_juste_cloture": o["cote_juste"], "clv": None,
             "match_reference": o.get("match_reference"), "lien": lien_match(o),
             # trace de la prise : de quoi revérifier le pari après coup
             "preuve_prise": {"match_id_reference": o.get("match_id_reference"),
                              "equipes_inversees": o.get("reference_inversee"),
                              "ressemblance_noms": o.get("score_association"),
                              "composantes": o.get("composantes"), "controle": o.get("controle"),
                              "preuves_composantes": o.get("preuves_composantes"),
                              "lectures_references": o.get("lectures_references"),
                              "version": VERSION}}
        if o.get("reference_reprise"):
            p["preuve_prise"]["reference_reprise"] = True
        # Écart « minimum » (Polymarket lu au prix d'achat, « avance ou gagne » comparé à la victoire) : la cote juste
        # est une borne, pas une estimation. Le pari le dit, pour que les bilans ne le lisent pas comme un écart exact.
        if o.get("ecart_minimum") or o.get("prix_prudent"):
            p["ecart_minimum"] = True
        if o.get("prix_prudent"):
            p["prix_prudent"] = True
            if _nombre_fini(o.get("proba_milieu")) and 0 < o["proba_milieu"] < 1:
                p["proba_milieu"] = o["proba_milieu"]
        paris.append(p)
        nouveaux.append(p)
    return nouveaux


def proba_attendue(p: dict) -> float:
    """Probabilité de gain attendue d'un pari, pour comparer les gagnés aux attendus.

    ``1 / cote_juste``, sauf pour un pari pris au prix d'achat de Polymarket : sa cote juste est une borne basse de
    la probabilité, et le milieu du carnet (``proba_milieu``) en est la meilleure estimation. Un « avance ou gagne »
    n'a que la borne (probabilité de la simple victoire) : le segment est alors marqué ``probabilites_minorees``."""
    milieu = p.get("proba_milieu")
    if p.get("prix_prudent") and _nombre_fini(milieu) and 0 < milieu < 1:
        return milieu
    return 1 / p["cote_juste"]


def _age_s(lecture, decision) -> int | None:
    t = _heure(lecture)
    if t is None or t.tzinfo is None:
        return None
    return max(0, round((decision - t).total_seconds()))


# Cote jouable (diagnostic du 06/12/2026) : la cote relue au premier relevé fait au moins DELAI_JOUABLE_S après la
# décision, c'est-à-dire à peu près ce qu'on trouve en ouvrant l'alerte. Au-delà de FENETRE_JOUABLE_S sans relevé, elle
# reste inconnue. La CLV à ce prix (``clv_jouable``) juge la stratégie mieux que la CLV à la cote de détection.
DELAI_JOUABLE_S = 180
FENETRE_JOUABLE_S = 900


def suivre_prix(paris: list[dict], lignes: list[dict]) -> None:
    """Dernier prix relu du même contrat (``prix_revu``) et cote jouable (``cote_jouable``, une fois) ; la cote de prise
    et les bilans restent intacts.

    Une disparition n'est pas une baisse : aucune valeur n'est inventée si la
    ligne n'est plus dans le flux. Le navigateur affiche l'âge de la dernière lecture.
    """
    index = {}
    for l in lignes:
        t = _heure(l.get("collecte_recue") or l.get("collecte"))
        prix = l.get("cote")
        if not t or not t.tzinfo or isinstance(prix,bool) or not isinstance(prix, (int, float)) or not isfinite(prix) or prix <= 1:
            continue
        k = (l.get("match_id"), cle(l))
        if k not in index or t > index[k][0]:
            index[k] = (t, prix)
    for p in paris:
        if p.get("statut") != "en_cours":
            continue
        vu = index.get((p.get("match_id"), cle(p)))
        if not vu:
            continue
        t, prix = vu
        decision = _decide_le(p)
        if "cote_jouable" not in p and decision is not None \
                and DELAI_JOUABLE_S <= (t - decision).total_seconds() <= FENETRE_JOUABLE_S:
            p["cote_jouable"] = prix
            p["cote_jouable_le"] = t.isoformat(timespec="seconds")
        avant = _heure(p.get("prix_revu_le"))
        if avant and avant.tzinfo and t < avant:
            continue
        p["prix_revu"] = prix
        p["prix_revu_le"] = t.isoformat(timespec="seconds")


FRAICHEUR_CLOTURE_MIN = 15
TOLERANCE_HORLOGE_S = 60
# CLV « de clôture » : dernière observation à moins de CLOTURE_MAX_MIN minutes du coup d'envoi. Une
# observation plus ancienne (marché retiré tôt, référence absente ensuite) reste affichée sur le pari mais
# n'entre pas dans la CLV moyenne du bilan.
CLOTURE_MAX_MIN = 30
# Clôture figée (revue du 07/12/2026, docs/analyses-filtres/2026-12-07-recherche.md) : le prix Pinnacle est lu dans
# un cache (Cloudflare, max-age 905 s). Une clôture lue peu après la détection, au même prix juste, est le plus souvent
# la même copie : sa « CLV » n'est que l'écart annoncé. Paris Pinnacle du 05/10 au 06/12/2026 : prix de clôture
# identique à celui de la détection dans 97 % des cas sous 5 min, 90 % de 5 à 10 min, 38 % de 10 à 20 min, 13 % de 20
# à 60 min, 6 % au-delà ; 13 % des CLV des paris joués (15 % en décembre). Une clôture Pinnacle identique lue moins de
# CLOTURE_FIGEE_S après la détection ne mesure rien : pas de CLV, ni sur le pari ni au bilan.
CLOTURE_FIGEE_S = 1200
CLOTURE_FIGEE_TOLERANCE = 1e-3      # 0,1 % : les arrondis (cote juste à 3 décimales, écart à 4)


def _heure(s) -> datetime | None:
    return date_iso(s)


def _nombre_fini(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and isfinite(x)


def _cote_valide(cote) -> bool:
    return _nombre_fini(cote) and cote > 1


def _lectures_fraiches(o: dict, decision: datetime, debut: datetime) -> bool:
    """Deux lectures datées, contemporaines et encore fraîches lors de la décision.

    L'heure de réception FR, si fournie, ne remplace pas une détection absente ou
    périmée. Les anciennes prises ne passent jamais par cette validation.
    """
    from .controle import contemporaines
    fr, ref = _heure(o.get("detecte")), _heure(o.get("lu_reference"))
    dates = [fr, ref]
    lectures = o.get("lectures_references")
    if o.get("reference") == "Consensus" and (not isinstance(lectures, dict) or len(lectures) < 2):
        return False
    if lectures is not None:
        if not isinstance(lectures, dict) or not lectures:
            return False
        dates.extend(_heure(t) for t in lectures.values())
    if "collecte_recue" in o and o["collecte_recue"] is not None:
        dates.append(_heure(o["collecte_recue"]))
    if any(t is None or t.tzinfo is None or t.utcoffset() is None for t in dates):
        return False
    if any(not contemporaines({"collecte": o["detecte"]}, {"collecte": t.isoformat()}) for t in dates[1:]):
        return False
    return all(t < debut and -TOLERANCE_HORLOGE_S <= (decision - t).total_seconds() <= FRAICHEUR_PRISE_MIN * 60
               for t in dates)


# Mise « Kelly fractionné » : alternative simulée aux 10 € fixes, calculée sur les mêmes paris (rien n'est pris
# en plus). Mise = bankroll fictive × fraction × écart / (cote − 1), plafonnée. Bankroll constante, sans cumul.
KELLY_BANKROLL = 1000.0
KELLY_FRACTION = 0.25
KELLY_PLAFOND = 0.02          # 2 % de la bankroll par pari au plus


def _nombre_fini_valeur(x) -> float | None:
    if isinstance(x, bool):
        return None
    try:
        n = float(x)
    except (TypeError, ValueError):
        return None
    return n if n == n and abs(n) != float("inf") else None


# Avantage « compté » selon l'écart annoncé (docs/historique/strategie-mises.md, partie 3) : écart en %, avantage en fraction.
AVANTAGE_COMPTE = ((3.0, 0.0018), (4.0, 0.0101), (5.0, 0.0219), (7.0, 0.0464), (10.0, 0.0815))
# Kelly 1/8 sur l'avantage corrigé, garde-fou à 5 % (19/11/2026, après 1/16 puis ¼ plafonné à 2 %) : simulation sur
# 3 mois, risque de perdre la moitié 0,1 % si l'avantage est réel, 3 % sinon (contre 10 % et 41 % au ¼).
KELLY_FRACTION_CONSEIL = 1 / 8
KELLY_BANKROLL_CONSEIL = 1000.0       # même bankroll de référence que mise_kelly (rapportée à la bankroll réelle à l'envoi)
KELLY_PLAFOND_CONSEIL = 0.05


def avantage_compte(ecart: float) -> float:
    """Avantage attendu d'un pari, en fraction, selon son écart annoncé (fraction) ; 0 sous 3 %. Interpolation
    linéaire entre les points de l'étude, constant au-delà de 10 %."""
    e = _nombre_fini_valeur(ecart)
    if e is None:
        return 0.0
    e *= 100
    points = AVANTAGE_COMPTE
    if e < points[0][0]:
        return 0.0
    if e >= points[-1][0]:
        return points[-1][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 <= e < x1:
            return y0 + (y1 - y0) * (e - x0) / (x1 - x0)
    return 0.0


def mise_conseillee(p: dict) -> float:
    """Mise Kelly au 1/8 sur l'avantage compté, pour 1 000 € de bankroll, plafonnée à 5 % ; 0 si rien à miser."""
    cote = _nombre_fini_valeur(p.get("cote"))
    if cote is None or cote <= 1:
        return 0.0
    m = KELLY_BANKROLL_CONSEIL * KELLY_FRACTION_CONSEIL * avantage_compte(p.get("ecart")) / (cote - 1)
    return round(min(m, KELLY_BANKROLL_CONSEIL * KELLY_PLAFOND_CONSEIL), 2)


def attendu_et_variance(p: dict, mise: float) -> tuple[float, float]:
    """Gain attendu du pari si la cote juste est exacte (mise × (cote / cote juste − 1)) et variance de son résultat
    (pari simple, probabilité 1 / cote juste ; à défaut 1 / cote). Sans cote juste : rien d'attendu."""
    cote, juste = _nombre_fini_valeur(p.get("cote")), _nombre_fini_valeur(p.get("cote_juste"))
    if not cote or cote <= 1:
        return 0.0, 0.0
    ok = juste is not None and juste > 1
    q = 1 / juste if ok else 1 / cote
    return (mise * (cote / juste - 1) if ok else 0.0), (mise * cote) ** 2 * q * (1 - q)


def mise_kelly(p: dict) -> float:
    """Mise Kelly fractionné d'un pari (0 si cote ou écart inexploitables)."""
    cote, ecart = p.get("cote"), p.get("ecart")
    if not (_nombre_fini(cote) and _nombre_fini(ecart)) or cote <= 1 or ecart <= 0:
        return 0.0
    plein = ecart / (cote - 1)
    return round(min(KELLY_BANKROLL * KELLY_FRACTION * plein, KELLY_BANKROLL * KELLY_PLAFOND), 2)


def cloture_figee(lue_detection, juste_detection, lue_cloture, juste_cloture) -> bool:
    """Clôture Pinnacle qui n'est que la copie en cache du prix de la détection : même cote juste (à
    ``CLOTURE_FIGEE_TOLERANCE`` près) lue moins de ``CLOTURE_FIGEE_S`` après. Valeur absente ou illisible : False
    (rien n'est retiré)."""
    t0, t1 = _heure(lue_detection), _heure(lue_cloture)
    if t0 is None or t1 is None or t0.tzinfo is None or t1.tzinfo is None:
        return False
    if not _cote_valide(juste_detection) or not _cote_valide(juste_cloture):
        return False
    return (abs(juste_cloture / juste_detection - 1) < CLOTURE_FIGEE_TOLERANCE
            and (t1 - t0).total_seconds() < CLOTURE_FIGEE_S)


def juste_pinnacle_detection(p: dict) -> float | None:
    """Cote juste Pinnacle à la détection : la cote juste d'un pari Pinnacle, sinon déduite de ``ecart_pinnacle``."""
    if p.get("reference") == "Pinnacle":
        return _nombre_fini_valeur(p.get("cote_juste"))
    cote, ecart = _nombre_fini_valeur(p.get("cote")), _nombre_fini_valeur(p.get("ecart_pinnacle"))
    if cote is None or ecart is None or ecart <= -1:
        return None
    return cote / (1 + ecart)


def clv_pinnacle_propre(p: dict) -> float | None:
    """CLV d'un pari réglé contre la clôture Pinnacle enregistrée sur le pari lui-même (``suivre_cloture``), avec la
    même fenêtre que ``clv_finale`` ; None si elle n'a pas été lue (paris d'avant le 16/11/2026 notamment)."""
    juste = p.get("cote_juste_cloture_pinnacle")
    if not juste or p.get("statut") in ("en_cours", "a_regler"):
        return None
    t, debut = _heure(p.get("cloture_pinnacle_lue")), _heure(p.get("debut"))
    if not t or not debut or t.tzinfo is None or debut.tzinfo is None:
        return None
    if cloture_figee(p.get("detecte"), juste_pinnacle_detection(p), p.get("cloture_pinnacle_lue"), juste):
        return None
    return p["cote"] / juste - 1 if 0 < (debut - t).total_seconds() <= CLOTURE_MAX_MIN * 60 else None


def clv_finale(p: dict) -> float | None:
    """CLV du pari si elle est mesurée près du coup d'envoi et que le match est joué (pari réglé), sinon None.
    Pour les paris d'avant le 7/10/2026, `cloture_lue` est l'heure du cycle (à quelques minutes près celle
    de la cote, toutes les références étant relues à chaque cycle)."""
    if p.get("clv") is None or p.get("statut") in ("en_cours", "a_regler"):
        return None
    t, debut = _heure(p.get("cloture_lue")), _heure(p.get("debut"))
    if not t or not debut or t.tzinfo is None or debut.tzinfo is None:
        return None
    if p.get("reference") == "Pinnacle" and cloture_figee(p.get("lu_reference"), p.get("cote_juste"),
                                                         p.get("cloture_lue"), p.get("cote_juste_cloture")):
        return None
    return p["clv"] if 0 < (debut - t).total_seconds() <= CLOTURE_MAX_MIN * 60 else None


def clv_pinnacle(p: dict) -> float | None:
    """CLV contre la clôture Pinnacle : ``clv_finale`` pour un pari Pinnacle, ``clv_pinnacle_propre`` sinon."""
    return clv_finale(p) if p.get("reference") == "Pinnacle" else clv_pinnacle_propre(p)


def clv_jouable(p: dict) -> float | None:
    """CLV au prix trouvé en ouvrant l'alerte (``cote_jouable``, voir ``DELAI_JOUABLE_S``), contre la même clôture
    Pinnacle que ``clv_pinnacle`` ; None si l'une manque. Sous ``cote_min_jeu``, le pari n'aurait pas été joué :
    ``jouable_au_prix`` le dit."""
    clv, cote, jouable = clv_pinnacle(p), _nombre_fini_valeur(p.get("cote")), _nombre_fini_valeur(p.get("cote_jouable"))
    if clv is None or not cote or cote <= 1 or jouable is None or jouable <= 1:
        return None
    return jouable * (1 + clv) / cote - 1


def jouable_au_prix(p: dict) -> bool | None:
    """La cote jouable garde-t-elle l'écart de jeu (``cote_min_jeu``) ? None si elle n'a pas été relue."""
    jouable, mini = _nombre_fini_valeur(p.get("cote_jouable")), cote_min_jeu(p.get("cote_juste"), p.get("bookmaker"))
    if jouable is None or mini is None:
        return None
    return jouable >= mini - 1e-9


def suivre_cloture(paris: list[dict], justes: dict[tuple, dict[str, tuple]], maintenant: datetime | None = None,
                   prudentes: set[tuple] | None = None):
    """Intègre une lecture pré-match prouvée, même traitée après le coup d’envoi.

    Avant le départ, la lecture doit dater de moins de FRAICHEUR_CLOTURE_MIN minutes.
    Après le départ, sa date source doit toujours prouver t < début ; le filtre
    de clôture à 30 min reste appliqué par clv_finale(). `cloture_lue` est l'heure de lecture de la
    référence (et non celle du traitement).

    ``prudentes`` : les (match français, clé, référence) dont la cote juste de clôture est lue au prix d'achat
    (``comparaison.cotes_justes_depuis``). La CLV d'un tel pari, comme celle d'un « avance ou gagne » (clôture de la
    simple victoire), est un minimum : ``clv_minimum`` le note. Une clôture relue au milieu du carnet l'efface."""
    maintenant = maintenant or datetime.now(timezone.utc)
    from .comparaison import MARCHES_MINORES, cles_reference   # « a X d'avance ou gagne » : clôture de la victoire

    def lecture(p, ref, debut, deja):
        """(proba, heure, clé) de la nouvelle lecture pré-match de ``ref`` pour ``p``, ou None."""
        cle_lue = next((c for c in cles_reference(p) if ref in justes.get((p["match_id"], c), {})), None)
        proba, lue = justes[(p["match_id"], cle_lue)][ref] if cle_lue is not None else (None, None)
        t = _heure(lue)
        if not proba or not t or t.tzinfo is None or t >= debut:
            return None
        age = (maintenant - t).total_seconds()
        if age < -TOLERANCE_HORLOGE_S or (maintenant < debut and age > FRAICHEUR_CLOTURE_MIN * 60):      # périmée, ou dans le futur
            return None
        avant = _heure(deja)
        if avant and avant.tzinfo and t <= avant:        # uniquement une nouvelle observation
            return None
        return proba, t, cle_lue

    for p in paris:
        if p["statut"] != "en_cours":
            continue
        try:
            debut = datetime.fromisoformat(p["debut"].replace("Z", "+00:00"))
        except (AttributeError, ValueError):
            continue
        if not debut.tzinfo:
            continue
        lu = lecture(p, p["reference"], debut, p.get("cloture_lue"))
        if lu:
            proba, t, cle_lue = lu
            p["cote_juste_cloture"] = round(1 / proba, 4)
            p["clv"] = round(p["cote"] * proba - 1, 4)
            p["cloture_lue"] = t.isoformat(timespec="seconds")
            if p.get("marche") in MARCHES_MINORES or (p["match_id"], cle_lue, p["reference"]) in (prudentes or ()):
                p["clv_minimum"] = True
            else:
                p.pop("clv_minimum", None)
        # Clôture Pinnacle de tout pari, quelle que soit sa référence : la mesure commune des bilans et du protocole
        # (docs/avantage-reel.md, décision 2). Une mesure, pas une règle : aucune sélection n'en dépend.
        if p["reference"] != "Pinnacle":
            lu = lecture(p, "Pinnacle", debut, p.get("cloture_pinnacle_lue"))
            if lu:
                p["cote_juste_cloture_pinnacle"] = round(1 / lu[0], 4)
                p["cloture_pinnacle_lue"] = lu[1].isoformat(timespec="seconds")


# tranches de cote (bornes basses exclues, hautes incluses)
TRANCHES = [(1.0, 1.5, "1,01 – 1,50"), (1.5, 2.0, "1,51 – 2,00"), (2.0, 3.0, "2,01 – 3,00"),
            (3.0, 5.0, "3,01 – 5,00"), (5.0, 10.0, "5,01 – 10"), (10.0, float("inf"), "plus de 10")]


def tranche(cote: float) -> str:
    """Une donnée corrompue reste repérable, sans bloquer la construction du bilan."""
    if _cote_valide(cote):
        for bas, haut, nom in TRANCHES:
            if bas < cote <= haut:
                return nom
    return "cote invalide"


# Mise selon le nombre de sources : une cote française repérée par plusieurs références (Pinnacle, Polymarket…) bat
# mieux la clôture (CLV moyenne ≈ 8 % contre 3 % pour une seule, données au 19/11) : on la joue une fois par source,
# SOURCES_MAX fois au plus.
SOURCES_MAX = 3


def cle_selection(p: dict) -> tuple:
    """Une cote française d'un bookmaker : bookmaker, match, marché, période, ligne, issue, joueur."""
    return tuple(p.get(k) for k in ("bookmaker", "match_id", "marche", "periode", "ligne", "issue", "joueur"))


def cle_selection_unique(p: dict) -> tuple | None:
    """Clé d'une cote française (même clé que ``premiers_par_selection``) ; None sans match relié."""
    return tuple(p.get(c) for c in ("match_id", "marche", "periode", "ligne", "issue", "joueur")) if p.get("match_id") else None


def sources_par_selection(paris: list[dict]) -> dict[tuple, set[str]]:
    """Références distinctes qui ont repéré chaque cote française."""
    out: dict[tuple, set[str]] = {}
    for p in paris:
        k = cle_selection_unique(p)
        if k is not None and p.get("reference"):
            out.setdefault(k, set()).add(p["reference"])
    return out


# Alertes à jouer en premier (audit du 30/11/2026, docs/analyses-filtres/2026-11-30-audit.md) : écart de 10 % et plus
# (CLV +12 à +16 % sur les deux périodes) ou cote repérée par 2 sources ou plus (CLV +7 à +14 %), contre environ +4 %
# pour les autres paris joués. Affichage et ordre seulement : la mise n'en dépend pas.
ECART_PRIORITAIRE = 0.10


def raison_priorite(ecart, n_sources) -> str | None:
    """Pourquoi jouer ce pari en premier, ou None."""
    if isinstance(ecart, (int, float)) and not isinstance(ecart, bool) and round(ecart, 6) >= ECART_PRIORITAIRE:
        return f"écart de {100 * ecart:.0f} %".replace(".", ",")
    if isinstance(n_sources, int) and n_sources >= 2:
        return f"repéré par {n_sources} sources"
    return None


def facteur_sources(n: int) -> int:
    """Nombre de mises d'un pari repéré par ``n`` références : 1 à SOURCES_MAX."""
    return max(1, min(SOURCES_MAX, int(n or 0)))


# Plafonds de mise (revue du 04/12/2026) : un ticket (mise × sources) et un match (tous ses paris, tous bookmakers)
# ne dépassent pas 5 % de la bankroll. Avant : 5 % avant le × sources (15 % possibles), et jusqu'à 19 % de la bankroll
# sur un seul match (Canada – Guatemala, 16/11 : 11 paris). Alertes en direct : cotes/alertes/bankroll.py › plafonner.
PLAFOND_TICKET = 0.05
PLAFOND_MATCH = 0.05


def mise_jouee(p: dict, sources: int | None) -> float:
    """Mise d'un pari joué pour 1 000 € : Kelly ⅛ corrigé × sources, ``PLAFOND_TICKET`` au plus (sans le plafond par
    match, ``mises_jouees``)."""
    return round(min(mise_conseillee(p) * facteur_sources(1 if sources is None else sources),
                     KELLY_BANKROLL_CONSEIL * PLAFOND_TICKET), 2)


def cles_match(p: dict) -> tuple[str, ...]:
    """Clés du match réel, tous bookmakers confondus : son nom chez la référence et le jour du coup d'envoi, et son
    identifiant chez le bookmaker. Deux paris du même match partagent une clé dès que leur référence ou leur bookmaker
    est le même (relecture du 04/12/2026 : avec le seul nom de la référence, 14 matchs sur 327 étaient coupés en deux,
    « west. sydney » et « western sydney wanderers »)."""
    out = []
    nom = p.get("match_reference")
    if nom:
        out.append(f"{str(nom).strip().lower()}|{str(p.get('debut') or '')[:10]}")
    if p.get("match_id"):
        out.append(f"{p.get('bookmaker')}#{p['match_id']}")
    return tuple(out) or (str(p.get("id") or id(p)),)


def groupes_match(paris: list[dict]) -> dict[int, str]:
    """id(pari) -> match réel : les paris qui partagent une clé (``cles_match``), de proche en proche."""
    parent: dict[str, str] = {}

    def racine(c: str) -> str:
        parent.setdefault(c, c)
        while parent[c] != c:
            parent[c] = parent[parent[c]]
            c = parent[c]
        return c
    for p in paris:
        cles = cles_match(p)
        r = racine(cles[0])
        for c in cles[1:]:
            a = racine(c)
            if a != r:
                parent[a] = r
    return {id(p): racine(cles_match(p)[0]) for p in paris}


def mises_jouees(paris: list[dict], sources) -> dict[int, float]:
    """id(pari) -> mise jouée pour 1 000 €, dans l'ordre des décisions : ``mise_jouee``, ramenée à ce qui reste sous
    ``PLAFOND_MATCH`` pour son match (``groupes_match``) ; 0 (pari non joué) si ce reste est sous ``MISE_MIN_JEU``.
    ``sources`` : fonction pari -> nombre."""
    groupe = groupes_match(paris)
    engage: dict[str, float] = {}
    out = {}
    for p in sorted(paris, key=lambda p: _decide_le(p) or datetime.max.replace(tzinfo=timezone.utc)):
        k = groupe[id(p)]
        reste = max(0.0, KELLY_BANKROLL_CONSEIL * PLAFOND_MATCH - engage.get(k, 0.0))
        m = round(min(mise_jouee(p, sources(p)), reste), 2)
        if m < MISE_MIN_JEU:                 # relecture du 04/12/2026 : 0,89 € sur Canada – Guatemala (16/11)
            m = 0.0
        engage[k] = engage.get(k, 0.0) + m
        out[id(p)] = m
    return out


def premiers_par_selection(paris: list[dict]) -> set[int]:
    """Les « paris uniques » (repérés par id() de leur dict) : pour chaque cote française (bookmaker, match, marché, issue), le
    pari de sa première détection, quelle que soit la référence qui l'a repérée. C'est ce
    qu'on aurait réellement joué : une seule mise par cote, même si plusieurs références l'ont signalée."""
    ordre = {r: i for i, r in enumerate(REFERENCES)}
    premiers: dict[tuple, dict] = {}
    for p in paris:
        k = tuple(p.get(c) for c in ("match_id", "marche", "periode", "ligne", "issue", "joueur")) \
            if p.get("match_id") else (id(p),)
        rang = (p.get("detecte") or "", ordre.get(p.get("reference"), 99))
        if k not in premiers or rang < premiers[k][0]:
            premiers[k] = (rang, p)
    return {id(p) for _, p in premiers.values()}


def _cumuler(paris: list[dict], groupe) -> dict:
    """Résumé par (groupe, référence), (groupe, « Toutes ») et (groupe, « Uniques ») :
    nombre, mises, gains, ROI, CLV moyenne. « Toutes » = les vraies références, un pari par référence ; « Uniques » = un pari par
    cote française."""
    from .evenements import identites
    liens = identites(paris)
    numeros = {cle:i for i,cle in enumerate(dict.fromkeys(liens.values()))}
    out: dict[str, dict] = {}
    uniques = premiers_par_selection(paris)
    for p in paris:
        clefs = [f'{groupe(p)}|{p["reference"]}', f'{groupe(p)}|Toutes']
        if id(p) in uniques:
            clefs.append(f'{groupe(p)}|Uniques')
        for clef in clefs:
            b = out.setdefault(clef, {"paris": 0, "regles": 0, "en_cours": 0, "mises": 0.0, "gains": 0.0,
                                      "clv_somme": 0.0, "clv_n": 0, "clv_positifs": 0, "gagnes": 0,
                                      # paris réglés avec / sans CLV mesurée : gain réel, et gain espéré d'après
                                      # la CLV (mise × CLV) pour ceux qui en ont une
                                      "gains_avec_clv": 0.0, "espere_clv": 0.0, "gains_sans_clv": 0.0,
                                      "regles_sans_clv": 0, "mises_kelly": 0.0, "gains_kelly": 0.0,
                                      # sommes additives de l'intervalle de confiance du ROI (calculé par la page)
                                      "g2": 0.0, "gm": 0.0, "m2": 0.0,
                                      "evenements_detail": {}})
            b["paris"] += 1
            ev = b["evenements_detail"].setdefault(str(numeros[liens[id(p)]]), [0,0,0.0,0])
            ev[0] += 1
            ev[1] += p["statut"] not in ("en_cours", "a_regler")
            if p["statut"] in ("en_cours", "a_regler"):
                b["en_cours"] += 1
            else:
                b["regles"] += 1
                b["mises"] += p["mise"]
                b["gains"] += p["gain"] or 0
                b["g2"] += (p["gain"] or 0) ** 2
                b["gm"] += (p["gain"] or 0) * p["mise"]
                b["m2"] += p["mise"] ** 2
                b["gagnes"] += p["statut"] in ("gagne", "demi_gagne")
                k = mise_conseillee(p)          # la mise des alertes (Kelly ⅛ corrigé)
                b["mises_kelly"] += k
                b["gains_kelly"] += (p["gain"] or 0) * k / p["mise"] if p.get("mise") else 0
            clv = clv_finale(p)
            if clv is not None:
                ev[2] += clv
                ev[3] += 1
                b["clv_somme"] += clv
                b["clv_n"] += 1
                b["clv_positifs"] += clv > 0      # a battu la cote de clôture
                b["gains_avec_clv"] += p["gain"] or 0
                b["espere_clv"] += p["mise"] * clv
            elif p["statut"] not in ("en_cours", "a_regler"):
                b["regles_sans_clv"] += 1
                b["gains_sans_clv"] += p["gain"] or 0
    for b in out.values():
        es = list(b["evenements_detail"].values())
        b["evenements"] = len(es)
        b["evenements_regles"] = sum(v[1]>0 for v in es)
        cs = [v[2]/v[3] for v in es if v[3]]
        b["clv_evenement"] = sum(cs)/len(cs) if cs else None
        b["clv_evenements_n"] = len(cs)
        b["roi"] = round(b["gains"] / b["mises"], 4) if b["mises"] else None
        b["clv_moyenne"] = round(b["clv_somme"] / b["clv_n"], 4) if b["clv_n"] else None
        b["roi_kelly"] = round(b["gains_kelly"] / b["mises_kelly"], 4) if b["mises_kelly"] else None
        for k in ("gains", "gains_avec_clv", "espere_clv", "gains_sans_clv", "mises_kelly", "gains_kelly",
                  "g2", "gm", "m2"):
            b[k] = round(b[k], 2)
    return out


def bilan(paris: list[dict]) -> dict:
    """Par simulation (« A|Pinnacle », « A|Toutes »…)."""
    return _cumuler(paris, lambda p: p["simulation"])


def moyennes_ecarts(paris: list[dict]) -> dict:
    """Écart moyen à la prise, paris uniques réglés, contre chaque référence affichée.

    Un ancien pari n'a le champ que s'il a été pris contre cette référence :
    son ``ecart`` est alors l'écart contre elle.
    """
    uniques = premiers_par_selection(paris)
    specs = (("Polymarket", "ecart_polymarket"), ("Smarkets", "ecart_smarkets"))
    out = {}
    for nom, champ in specs:
        valeurs, minimums = [], 0
        for p in paris:
            if id(p) not in uniques or p.get("statut") not in REGLES:
                continue
            valeur = p.get(champ)
            if valeur is None and p.get("reference") == nom:
                valeur = p.get("ecart")
            if not _nombre_fini(valeur):
                continue
            # Un écart « minimum » pris contre cette référence est une borne (prix d'achat) : compté à part, il ne
            # tire pas la moyenne des écarts exacts vers le bas.
            if p.get("ecart_minimum") and p.get("reference") == nom:
                minimums += 1
                continue
            valeurs.append(valeur)
        out[nom] = {"moyenne": round(sum(valeurs) / len(valeurs), 4) if valeurs else None,
                    "n": len(valeurs)}
        if minimums:
            out[nom]["minimums"] = minimums
    return out


def bilan_bookmakers(paris: list[dict]) -> dict:
    """Par bookmaker et simulation (« PMU·A|Uniques »…) : la page additionne les simulations choisies."""
    return _cumuler(paris, lambda p: f'{p.get("bookmaker")}·{p.get("simulation")}')


def profil_horaire(paris: list[dict]) -> dict:
    """Détections par heure de Paris (0 à 23), par bookmaker : « PMU » -> 24 compteurs.

    Paris uniques seulement (une cote française comptée une fois, quelle que soit la référence qui l'a
    repérée) à leur première détection : on voit quand les erreurs de cote apparaissent chez chaque
    bookmaker. « Tous » regroupe les bookmakers. Aucune lecture réseau, descriptif seulement."""
    from zoneinfo import ZoneInfo
    paris_tz = ZoneInfo("Europe/Paris")
    uniques = premiers_par_selection(paris)
    out: dict[str, list[int]] = {"Tous": [0] * 24}
    for p in paris:
        if id(p) not in uniques:
            continue
        t = _heure(p.get("detecte"))
        if t is None or t.tzinfo is None:
            continue
        h = t.astimezone(paris_tz).hour
        out["Tous"][h] += 1
        out.setdefault(p.get("bookmaker") or "?", [0] * 24)[h] += 1
    return out


# Filtres à tester : TRJ du bookmaker, limite de mise Pinnacle (liquidité du marché sharp), mouvement de Pinnacle.
# Chaque filtre = (champ du pari, tranches (libellé, minimum inclus, maximum exclus)). Descriptif : aucun n'est appliqué.
MARCHES_2_ISSUES = {"VAINQUEUR", "DRAW_NO_BET", "TOTAL", "TOTAL_DOM", "TOTAL_EXT", "HANDICAP", "BOTH_TEAMS_TO_SCORE"}


def marge_pinnacle_estimee(p: dict) -> float | None:
    """Marge de Pinnacle retrouvée sur un ancien pari (qui ne l'a pas enregistrée), marchés à 2 issues seulement.

    Le pari garde la cote Pinnacle brute et la cote juste de la sélection ; la méthode « power » (p = (1/cote)^k) donne
    k, donc la cote de l'autre issue et la marge. Pas de 1N2 : trois issues, une seule connue. Une marge élevée
    reflète un marché peu liquide, c'est notre indicateur de liquidité pour le passé."""
    if p.get("reference") != "Pinnacle" or p.get("marche") not in MARCHES_2_ISSUES:
        return None
    brute, juste = p.get("cote_reference"), p.get("cote_juste")
    if not (_nombre_fini(brute) and _nombre_fini(juste)) or brute <= 1 or juste <= 1:
        return None
    from math import log
    po, pj = 1 / brute, 1 / juste
    if not 0 < pj < 1 or po >= 1 or log(po) == 0:
        return None
    k = log(pj) / log(po)
    if not 0.2 <= k <= 5:
        return None
    return round(po + (1 - pj) ** (1 / k) - 1, 4)


# Marchés à longues cotes : sur les paris réglés jusqu'au 2/11/2026, ils font presque toute la perte des paris
# Pinnacle (score exact et mi-temps/fin : 521 paris, −3 500 €, ROI −67 % malgré une CLV de +7 %), alors que les
# autres marchés à cote ≤ 5 sont à +1,3 %. Tableau descriptif : aucune règle de stratégie n'en dépend.
FAMILLES_MARCHE = {"CORRECT_SCORE": 1, "HALF_TIME_FULL_TIME": 2}


def _valeur_filtre(champ: str, p: dict) -> float | None:
    if champ == "famille_marche":
        return FAMILLES_MARCHE.get(p.get("marche"), 0) if p.get("marche") else None
    v = p.get(champ)
    if _nombre_fini(v):
        return v
    return marge_pinnacle_estimee(p) if champ == "marge_pinnacle" else None


FILTRES = {
    "famille": ("famille_marche", (("Marchés classiques", 0, 1), ("Score exact", 1, 2), ("Mi-temps / fin de match", 2, 3))),
    "trj": ("trj_bookmaker", (("< 92 %", 0, .92), ("92 – 94 %", .92, .94), ("94 – 96 %", .94, .96), ("96 % et plus", .96, 9))),
    "limite": ("limite_pinnacle", (("< 300 €", 0, 300), ("300 – 999 €", 300, 1000),
                                   ("1 000 – 2 999 €", 1000, 3000), ("3 000 € et plus", 3000, 1e12))),
    "marge": ("marge_pinnacle", (("< 4 %", -1, .04), ("4 – 6 %", .04, .06), ("6 – 8 %", .06, .08),
                                       ("8 – 10 %", .08, .10), ("10 % et plus", .10, 9))),
    "mouvement": ("mouvement_pinnacle", (("Cote Pinnacle en baisse ≥ 2 %", .02, 9), ("En baisse de 0,5 à 2 %", .005, .02),
                                         ("Stable (± 0,5 %)", -.005, .005), ("Cote Pinnacle en hausse", -9, -.005))),
}


def bilan_filtres(paris: list[dict]) -> dict:
    """Par filtre et tranche : paris uniques réglés, gain, ROI, CLV, part battant la clôture, et mise Kelly.

    Seuls les paris pris après l'ajout de la mesure la portent (``n_mesures`` donne leur nombre, réglés ou non).
    Un tableau à zéro ligne veut dire « pas encore assez de paris », pas « sans effet »."""
    uniques = premiers_par_selection(paris)
    out: dict[str, dict] = {}
    for nom, (champ, tranches) in FILTRES.items():
        lignes = [{"tranche": t, "n": 0, "regles": 0, "gagnes": 0, "mises": 0.0, "gains": 0.0, "clv_n": 0,
                   "clv_somme": 0.0, "clv_positifs": 0} for t, _, _ in tranches]
        mesures = estimee = 0
        for p in paris:
            v = _valeur_filtre(champ, p)
            if id(p) not in uniques or v is None:
                continue
            mesures += 1
            estimee += champ == "marge_pinnacle" and not _nombre_fini(p.get(champ))
            for l, (_, bas, haut) in zip(lignes, tranches):
                if bas <= v < haut:
                    l["n"] += 1
                    if p.get("statut") in REGLES:
                        l["regles"] += 1
                        l["gagnes"] += p["statut"] in ("gagne", "demi_gagne")
                        l["mises"] += p["mise"]
                        l["gains"] += p["gain"] or 0
                        clv = clv_finale(p)
                        if clv is not None:
                            l["clv_n"] += 1
                            l["clv_somme"] += clv
                            l["clv_positifs"] += clv > 0
                    break
        for l in lignes:
            l["roi"] = round(l["gains"] / l["mises"], 4) if l["mises"] else None
            l["clv_moyenne"] = round(l["clv_somme"] / l["clv_n"], 4) if l["clv_n"] else None
            l["gains"], l["mises"] = round(l["gains"], 2), round(l["mises"], 2)
            del l["clv_somme"]
        out[nom] = {"n_mesures": mesures, "n_estimees": estimee, "tranches": lignes}
    return out


PLAFONDS_MATCH = (10.0, 20.0, 30.0)


def bilan_plafond(paris: list[dict], plafonds=PLAFONDS_MATCH) -> list[dict]:
    """Paris uniques réglés, avec la mise totale d'un match plafonnée : au-delà, toutes ses mises sont réduites dans la
    même proportion. Plusieurs paris d'un même match sont corrélés ; si le ROI ne tient que sans plafond, il repose sur
    quelques matchs chargés. Descriptif : aucun plafond n'est appliqué aux paris."""
    from .evenements import identites
    uniques = premiers_par_selection(paris)
    regles = [p for p in paris if id(p) in uniques and p.get("statut") in REGLES]
    liens = identites(regles)
    matchs: dict = {}
    for p in regles:
        m = matchs.setdefault(liens[id(p)], [0, 0.0, 0.0])
        m[0] += 1
        m[1] += p["mise"]
        m[2] += p["gain"] or 0
    out = []
    for plafond in (None, *plafonds):
        mises = gains = 0.0
        au_dessus = 0
        for n, mise, gain in matchs.values():
            f = 1.0 if plafond is None or mise <= plafond else plafond / mise
            au_dessus += f < 1
            mises += mise * f
            gains += gain * f
        out.append({"plafond": plafond, "matchs": len(matchs), "paris": len(regles), "matchs_reduits": au_dessus,
                    "mises": round(mises, 2), "gains": round(gains, 2), "roi": round(gains / mises, 4) if mises else None})
    return out


def bilan_tranches(paris: list[dict]) -> dict:
    """Par tranche de cote (« 1,51 – 2,00|Pinnacle »…) ; chaque pari n'appartient qu'à une simulation."""
    return _cumuler(paris, lambda p: tranche(p["cote"]))


SEGMENT_MIN = 10       # paris réglés minimum pour afficher un segment
SIGMA_FIABLE_MIN = 30  # condition nécessaire, jamais une preuve de rentabilité
REGLES = ("gagne", "perdu", "demi_gagne", "demi_perdu", "rembourse")


def segments(paris: list[dict]) -> list[dict]:
    """Bilan par segment (tranche, bookmaker, sport, référence et leurs croisements) sur les paris uniques réglés :
    réussite réelle contre réussite attendue (somme des probabilités justes à la prise), écart en écarts-types,
    ROI et CLV. Le sigma reste descriptif : corrélations, règlements non binaires et essais multiples
    empêchent de l'interpréter automatiquement comme une preuve de rentabilité."""
    # Référence de la première détection : une seule mise, même si plusieurs
    # références ont signalé la même sélection.
    uniques = premiers_par_selection(paris)
    regles = [p for p in paris if id(p) in uniques and p.get("statut") in REGLES and p.get("cote_juste")]
    from .evenements import identites
    liens = identites(regles)
    from itertools import combinations

    dimensions = ("tranche", "bookmaker", "sport", "reference")
    dims = [d for n in range(1, len(dimensions)+1) for d in combinations(dimensions, n)]
    valeur = {"tranche": lambda p: tranche(p["cote"]), "bookmaker": lambda p: p.get("bookmaker"),
              "sport": lambda p: p.get("sport"), "reference": lambda p: p.get("reference")}
    groupes: dict[tuple, list[dict]] = {}
    for p in regles:
        for d in dims:
            groupes.setdefault(tuple((k, valeur[k](p)) for k in d), []).append(p)
    out, vus = [], set()
    # du plus général au plus précis : un croisement qui contient exactement les mêmes paris qu'un segment plus
    # général (« plus de 10 · Winamax » = « plus de 10 · Winamax · football ») n'est pas répété
    for cle_seg, rows in sorted(groupes.items(), key=lambda kv: len(kv[0])):
        contenu = frozenset(id(p) for p in rows)
        if len(rows) < SEGMENT_MIN or contenu in vus:
            continue
        vus.add(contenu)
        probas = [proba_attendue(p) for p in rows]
        gagnes = sum(p["statut"] in ("gagne", "demi_gagne") for p in rows)
        attendus = sum(probas)
        sd = sum(q * (1 - q) for q in probas) ** 0.5 or 1
        mises = sum(p["mise"] for p in rows)
        gains = sum(p.get("gain") or 0 for p in rows)
        clvs = [c for c in (clv_finale(p) for p in rows) if c is not None]
        evenements = len({liens[id(p)] for p in rows})
        limites = []
        if len(rows) < SIGMA_FIABLE_MIN:
            limites.append("effectif_faible")
        if evenements < len(rows):
            limites.append("tickets_meme_evenement")
        if any(p["statut"] not in ("gagne", "perdu") for p in rows):
            limites.append("reglements_non_binaires")
        if min(attendus, sum(1-q for q in probas)) < 5:
            limites.append("attendus_extremes")
        if any(p.get("ecart_minimum") and not p.get("proba_milieu") for p in rows):
            limites.append("probabilites_minorees")
        out.append({**dict(cle_seg), "n": len(rows), "gagnes": gagnes, "attendus": round(attendus, 1),
                    "evenements": evenements, "sigma_fiable": not limites, "sigma_limites": limites,
                    "ecart_sigma": round((gagnes - attendus) / sd, 2), "gains": round(gains, 2),
                    "roi": round(gains / mises, 4) if mises else None,
                    "clv_moyenne": round(sum(clvs) / len(clvs), 4) if clvs else None, "clv_n": len(clvs)})
    return out

