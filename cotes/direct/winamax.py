"""Cotes Winamax lues sur le socket socket.io, au format d'événement PulseScore.

Relevé le 18/10/2026 : une session curl_cffi qui se fait passer pour Chrome.
La route ``sport:<id>`` porte déjà tous les matchs du sport (environ 340 sur
36 h). Les marchés comparés arrivent ensuite, un filtre à la fois, et non
match par match. Le serveur pousse aussi des mises à jour sans ``requestId`` :
elles sont ignorées, seule la trame qui porte l'identifiant demandé est lue.
``marketId`` est l'identifiant Sportradar. Corners, cartons et pair/impair
ne sont pas traduits : les exclusions de la comparaison restent en place.

Une lecture sans aucun match, ou qui ne cote pas la moitié de ceux qu'elle
vient d'annoncer, est un échec : l'étape du cycle est alors notée en échec.
"""
from __future__ import annotations

import json
import os
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from cotes import inconnus
from cotes.joueurs import depuis_titre_et_issues, est_titre_joueur
from cotes.pulsescore import traduire
from cotes.temps import instant_utc
from cotes.direct.ws import recevoir

URL = "wss://sports-eu-west-3.winamax.fr/uof-sports-server/socket.io/?EIO=4&transport=websocket"
ORIGIN = "https://www.winamax.fr"
# Identifiants de la page sports, limités aux sports déjà suivis (ANJ).
SPORTS = {
    1: "football", 2: "basket", 3: "baseball", 4: "hockey", 5: "tennis",
    6: "handball", 9: "golf", 10: "boxe", 12: "rugby", 13: "football_australien",
    16: "football_americain", 17: "cyclisme", 19: "snooker", 23: "volley",
    31: "badminton", 117: "mma", 9992: "rugby_league",
}
_ROUTE = re.compile(r"^(?:sport|match):\d+$")
_EXCLU = re.compile(
    r"corner|carton|\bcards?\b|booking|pair\s*/\s*impair|impair\s*/\s*pair|"
    r"odd\s*/\s*even|even\s*/\s*odd|buteur|\bscorer\b|\bjoueur\b",
    re.I)
# Identifiants Sportradar vus le 18/10/2026, plus les marchés 1X2 / total / handicap
# communs. Les combinés (résultat et les deux équipes marquent, etc.) sont ignorés.
_COMMUNS = {
    1: "MATCH_RESULT", 10: "DOUBLE_CHANCE", 11: "DRAW_NO_BET",
    14: "EUROPEAN_HANDICAP", 16: "ASIAN_HANDICAP", 18: "OVER_UNDER",
    19: "HOME_OVER_UNDER", 20: "AWAY_OVER_UNDER", 29: "BOTH_TEAMS_TO_SCORE",
    47: "HALF_TIME_FULL_TIME", 60: "MATCH_RESULT", 63: "DOUBLE_CHANCE",
    64: "DRAW_NO_BET", 66: "ASIAN_HANDICAP", 68: "OVER_UNDER",
    69: "HOME_OVER_UNDER", 70: "AWAY_OVER_UNDER", 75: "BOTH_TEAMS_TO_SCORE",
    81: "CORRECT_SCORE", 199: "CORRECT_SCORE", 7016: "ASIAN_HANDICAP",
}
_PAR_SPORT = {
    "tennis": {
        186: "MATCH_RESULT", 187: "GAME_HANDICAP", 188: "SET_HANDICAP",
        189: "OVER_UNDER", 190: "HOME_OVER_UNDER", 191: "AWAY_OVER_UNDER",
        202: "SET_WINNER", 204: "OVER_UNDER", 314: "TOTAL_SETS",
    },
    "basket": {
        219: "MATCH_RESULT", 223: "ASIAN_HANDICAP", 225: "OVER_UNDER",
        227: "HOME_OVER_UNDER", 228: "AWAY_OVER_UNDER",
    },
    "hockey": {
        406: "MATCH_RESULT", 410: "ASIAN_HANDICAP", 412: "OVER_UNDER",
        443: "MATCH_RESULT", 446: "OVER_UNDER", 452: "BOTH_TEAMS_TO_SCORE",
        459: "DRAW_NO_BET", 460: "ASIAN_HANDICAP",
    },
    # Le vainqueur à deux issues porte le même identifiant qu'au tennis.
    # Volley : écart de points 237, nombre de points 238 ; NFL : mêmes identifiants qu'au basket (relevés le 22/11/2026).
    "volley": {186: "MATCH_RESULT", 237: "ASIAN_HANDICAP", 238: "OVER_UNDER"},
    "snooker": {186: "MATCH_RESULT"},
    "badminton": {186: "MATCH_RESULT", 237: "ASIAN_HANDICAP", 238: "OVER_UNDER"},     # comme le volley (22/11/2026)
    "football_americain": {219: "MATCH_RESULT", 223: "ASIAN_HANDICAP", 225: "OVER_UNDER",
                           227: "HOME_OVER_UNDER", 228: "AWAY_OVER_UNDER"},
}
# Filtres de la page sport, limités aux marchés déjà comparés. Le football est
# le plus lourd (quelques Mo par filtre) ; un filtre remplace des centaines de
# routes ``match:``.
# Tennis et hockey relevés le 20/10/2026 (sans eux : vainqueur seul) ; un seul filtre par marché, les autres
# (108/120, 247/260…) renvoient les mêmes paris. Tennis : sets (314), jeux (189), écart de sets (188),
# écart de jeux (187), jeux de chaque joueur (190, 191). Hockey : écart (410), total (412), les deux
# équipes marquent (29), vainqueur (406), double chance (10).
# Ajoutés le 25/10/2026 (sans eux, ni handicap ni total par équipe au football et au basket : 85 paris handicap
# avant l'arrêt de PulseScore, 2 après). Football : handicap (44), totaux de chaque équipe (58, 59), mi-temps :
# total (48), handicap (45), totaux par équipe (70, 71), double chance (18), remboursé si nul (19), les deux
# équipes marquent (69). Basket : handicap (208), totaux par équipe (228, 229), mi-temps : total (231), handicap
# (237), totaux par équipe (232, 233). Cotes vérifiées face à Pinnacle (rapport médian 0,85 à 0,91, comme les
# autres marchés). Les filtres sont lus dans l'ordre : les plus utiles d'abord si le budget coupe.
# Ajoutés le 22/11/2026 (sans eux, vainqueur ou résultat seul : aucun milieu possible) : volley, nombre de points
# (135, 152 lignes pour 34 matchs) et écart de points (136) ; NFL, nombre de points (364, 838 lignes pour 28 matchs),
# écart (365), points de chaque équipe (381, 382) ; handball, nombre de buts (334) et écart (333).
FILTRES = {
    "football": (6, 13, 16, 56, 17, 74, 4, 44, 58, 59, 48, 45, 70, 71, 18, 19, 69),
    "basket": (207, 208, 228, 229, 231, 237, 232, 233),
    "tennis": (107, 108, 116, 121, 122, 123),
    "hockey": (247, 248, 249, 253, 255),
    "volley": (135, 136),
    "football_americain": (364, 365, 381, 382),
    "handball": (334, 333),
    "badminton": (153, 154),          # nombre de points, écart de points (22/11/2026)
}
# Stats joueurs, relevés le 9/11/2026 sur le socket (le filtre 207 est « Nb points » des équipes,
# pas les joueurs). Basket : points 593 (market 921), rebonds 224 (923), passes 225, PRP 516 (9053).
# Hockey : la page n'a pas de plus/moins ; « 1 ou plus » est un palier (PLUS 0,5). Pas de tirs cadrés.
FILTRES_JOUEURS = {
    "basket": (593, 224, 225, 516),
    "hockey": (671, 672),
}
# En dessous, la lecture a vu les matchs mais n'a presque pas sorti de cotes.
_SEUIL_LECTURE = 0.5
_MIN_POUR_SEUIL = 8
_REPONSES_MAX = 8
_echeance = None
_HUIT = {"1": "HOME", "2": "AWAY", "x": "DRAW", "X": "DRAW"}
_DOUBLES = {"9": "HOME_DRAW", "10": "HOME_AWAY", "11": "DRAW_AWAY"}
_TOTAUX = {"over": "OVER", "under": "UNDER"}
_BTTS = {"74": "YES", "76": "NO"}
_ABREGE = re.compile(r"^(?:[^\W\d_]{1,3}\.\s*)+(.+?)(?:\s*[-+]\d+(?:[.,]\d+)?)?\s*$")


def _pause(secondes: float) -> None:
    if secondes > 0:
        time.sleep(secondes)


def _nombre(valeur) -> float | None:
    if isinstance(valeur, bool) or valeur is None:
        return None
    try:
        return float(valeur)
    except (TypeError, ValueError):
        return None


def _heure_unix(valeur):
    n = _nombre(valeur)
    if n is None:
        return None
    try:
        return datetime.fromtimestamp(n, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


# Diagnostic du 23 au 25/10/2026 (349 cycles, 21 en échec) : 13 fois la connexion ne s'ouvre plus (10 sports
# × 3 essais en 20 s, cause non notée) ; 8 fois une réponse n'arrive jamais et ``recv_str`` de curl_cffi attend
# sans limite : le budget du cycle tue alors la lecture et tout ce qui était lu est perdu.
LECTURE_S = 12          # une demande (envoi et réponse, trames de plusieurs Mo comprises)
CONNEXION_S = 10        # ouverture du socket
MARGE_S = 3             # gardées sur le budget pour traduire et rendre ce qui est déjà lu
# Ouvertures ratées de suite : Winamax n'est plus essayé de ce cycle. Le socket refusé (« CurlError 22 ») a fait perdre
# toute la lecture Winamax 62 fois du 18 au 25/11/2026, en 4,5 s sur 80 de budget, chaque fois pour un seul cycle :
# 5 ouvertures espacées de 1, 2, 4 puis 8 s (15 s d'attente au plus) au lieu de 3 en 3 s.
OUVERTURES_MAX = 5
ATTENTE_MAX_S = 8.0
_CAUSES = ("ouverture", "namespace", "délai", "fermeture")


def _cause(e: BaseException) -> str:
    """Nature d'une erreur réseau, sans son message (qui peut contenir une URL ou un corps)."""
    if isinstance(e, OSError) and e.args and e.args[0] in _CAUSES:
        return e.args[0]
    code = getattr(e, "code", None)
    nom = type(e).__name__
    return f"{nom} {int(code)}" if isinstance(code, int) and not isinstance(code, bool) else nom


# Lecture bornée d'une trame : socle commun des connecteurs WebSocket (cotes/direct/ws.py).
_recevoir = recevoir


class Socket:
    """Une connexion, des routes espacées. Le corps des messages n'est pas journalisé."""

    def __init__(self, pause: tuple[float, float] = (0.35, 0.6), connecter=None):
        self.pause = pause
        self.requetes = 0
        self.erreurs: list[str] = []
        self._connecter = connecter
        self._ws = None
        self._session = None
        self._premier = True
        self.echeance = None
        self._seq = 0
        self._ouvertures_ratees = 0
        self.hors_service = False

    def fermer(self) -> None:
        try:
            if self._ws is not None:
                self._ws.close()
        except Exception:  # noqa: BLE001
            pass
        self._ws = None
        self._session = None

    def _noter(self, message: str) -> None:
        if message not in self.erreurs and len(self.erreurs) < 30:
            self.erreurs.append(message)

    def _reste(self) -> float | None:
        reste = getattr(self.echeance, "reste", None) if self.echeance is not None else None
        return reste() if reste is not None else None

    def _temps(self) -> bool:
        """Assez de budget pour une demande, marge comprise."""
        if self.echeance is not None and not self.echeance.ok():
            return False
        reste = self._reste()
        return reste is None or reste > MARGE_S + 1

    def _fin(self, plafond: float) -> float:
        """Échéance d'une étape, plafonnée par le budget moins la marge."""
        delai = plafond
        reste = self._reste()
        if reste is not None:
            delai = min(delai, reste - MARGE_S)
        return time.monotonic() + max(1.0, delai)

    def _espacer(self) -> None:
        if self._premier:
            self._premier = False
            return
        bas, haut = self.pause
        _pause(haut if bas == haut else random.uniform(bas, haut))

    def _ouvrir(self) -> None:
        fin = self._fin(CONNEXION_S)
        if self._connecter is not None:
            self._ws = self._connecter()
        else:
            from curl_cffi.requests import Session
            self._session = Session(impersonate="chrome")
            self._ws = self._session.ws_connect(URL, headers={"Origin": ORIGIN},
                                                timeout=max(1.0, fin - time.monotonic()))
        if not str(self._lire(fin) or "").startswith("0"):
            raise OSError("ouverture")
        self._ws.send_str("40")
        if not str(self._lire(fin) or "").startswith("40"):
            raise OSError("namespace")

    def _assurer(self) -> None:
        """Ouvre le socket s'il est fermé. Après un échec, attend 1, 2, 4 puis 8 s ; au bout de ``OUVERTURES_MAX``
        échecs de suite, le socket est hors service pour le reste du cycle."""
        if self._ws is not None:
            return
        if self._ouvertures_ratees:
            attente = min(ATTENTE_MAX_S, 2.0 ** (self._ouvertures_ratees - 1))
            reste = self._reste()
            if reste is not None and reste < attente + MARGE_S + 1:
                raise TimeoutError("délai")
            _pause(attente)
        try:
            self._ouvrir()
        except Exception:
            self.fermer()
            self._ouvertures_ratees += 1
            if self._ouvertures_ratees >= OUVERTURES_MAX:
                self.hors_service = True
            raise
        self._ouvertures_ratees = 0

    def _reprise(self) -> bool:
        """Pause courte avant de reposer la demande, tant que le budget le permet."""
        if not self._temps():
            return False
        _pause(0.3)
        return True

    def _lire(self, fin: float) -> str:
        for _ in range(12):
            msg = _recevoir(self._ws, fin)
            if msg == "2":
                self._ws.send_str("3")
                continue
            return msg
        return ""

    def _lire_reponse(self, identifiant: str, fin: float) -> str:
        """Ignore les poussées sans l'identifiant de la demande en cours."""
        for _ in range(_REPONSES_MAX):
            msg = self._lire(fin)
            if not str(msg).startswith("42"):
                continue
            try:
                doc = json.loads(msg[2:])
            except ValueError:
                continue
            payload = doc[1] if isinstance(doc, list) and len(doc) > 1 else None
            if isinstance(payload, dict) and payload.get("requestId") == identifiant:
                return msg
        return ""

    def demander(self, route: str, filtre: int | None = None) -> dict | None:
        if self.hors_service:
            return None
        if not self._temps():
            self._noter("budget")
            return None
        if not _ROUTE.fullmatch(route):
            self._noter("route ignorée")
            return None
        self._espacer()
        identifiant = f"w{self._seq}"
        self._seq += 1
        corps = {"route": route, "requestId": identifiant}
        if filtre is not None:
            corps["filterId"] = int(filtre)
        message = "42" + json.dumps(["m", corps], separators=(",", ":"))
        for essai in range(2):
            if not self._temps():
                self._noter("budget")
                return None
            try:
                self._assurer()
                self._ws.send_str(message)
                self.requetes += 1
                msg = self._lire_reponse(identifiant, self._fin(LECTURE_S))
            except Exception as e:  # noqa: BLE001
                self.fermer()
                if self.hors_service:
                    self._noter(f"connexion impossible ({_cause(e)})")
                    return None
                if essai == 0 and self._reprise():
                    continue
                self._noter(f"{route} : réseau ({_cause(e)})")
                return None
            if not str(msg).startswith("42"):
                self._noter(f"{route} : réponse absente")
                return None
            try:
                doc = json.loads(msg[2:])
            except ValueError:
                self._noter(f"{route} : JSON invalide")
                return None
            payload = doc[1] if isinstance(doc, list) and len(doc) > 1 else None
            if not isinstance(payload, dict):
                self._noter(f"{route} : objet attendu")
                return None
            return payload
        return None


def sports_demandes(sports: set[str] | None) -> list[tuple[int, str]]:
    """(identifiant Winamax, sport interne), dans un ordre stable."""
    out = []
    for ident, interne in SPORTS.items():
        if sports is None or interne in sports:
            out.append((ident, interne))
    return out


def _spec(valeur) -> dict[str, str]:
    if not isinstance(valeur, str):
        return {}
    out = {}
    for part in valeur.split("|"):
        if "=" not in part:
            continue
        cle, val = part.split("=", 1)
        out[cle] = val
    return out


def _ligne_spec(valeur) -> float | None:
    n = _nombre(valeur)
    return n if n is not None else None


def _canon(sport: str, market_id) -> str | None:
    try:
        ident = int(market_id)
    except (TypeError, ValueError):
        return None
    return _PAR_SPORT.get(sport, {}).get(ident) or _COMMUNS.get(ident)


def _issue(code, libelle: str, domicile: str, exterieur: str, canon: str) -> str | None:
    c = str(code or "")
    if canon in ("OVER_UNDER", "HOME_OVER_UNDER", "AWAY_OVER_UNDER", "TOTAL_SETS"):
        return _TOTAUX.get(c.lower())
    if canon == "BOTH_TEAMS_TO_SCORE":
        return _BTTS.get(c)
    if canon == "DOUBLE_CHANCE":
        return _DOUBLES.get(c)
    if c == "1714":
        return "HOME"
    if c == "1715":
        return "AWAY"
    direct = _HUIT.get(c)
    if direct:
        if canon == "DRAW_NO_BET" or canon in ("ASIAN_HANDICAP", "GAME_HANDICAP", "SET_HANDICAP"):
            return None if direct == "DRAW" else direct
        if direct == "DRAW" and canon not in ("MATCH_RESULT", "HALF_TIME_RESULT", "EUROPEAN_HANDICAP"):
            return None
        if canon in ("MATCH_RESULT", "HALF_TIME_RESULT", "SET_WINNER", "EUROPEAN_HANDICAP"):
            return direct
    if canon in ("ASIAN_HANDICAP", "GAME_HANDICAP", "SET_HANDICAP", "MATCH_RESULT",
                 "SET_WINNER", "DRAW_NO_BET"):
        bas = (libelle or "").casefold()
        if domicile and bas.startswith(domicile.casefold()):
            return "HOME"
        if exterieur and bas.startswith(exterieur.casefold()):
            return "AWAY"
        # Tennis : « M. Uchijima +0.5 » pour Moyuka Uchijima. Le nom de famille doit désigner un seul joueur.
        m = _ABREGE.match(bas)
        if m:
            nom = m.group(1)
            dom = bool(domicile) and (domicile.casefold() == nom or domicile.casefold().endswith(" " + nom))
            ext = bool(exterieur) and (exterieur.casefold() == nom or exterieur.casefold().endswith(" " + nom))
            if dom != ext:
                return "HOME" if dom else "AWAY"
    return None


def _nom_score(code, libelle: str) -> str | None:
    texte = libelle or ""
    if re.match(r"^\s*\d+\s*[-:]\s*\d+\s*$", texte):
        return re.sub(r"\s*:\s*", " - ", texte.strip())
    m = re.match(r"^\s*(\d+)\s*:\s*(\d+)\s*$", str(code or ""))
    return f"{m.group(1)} - {m.group(2)}" if m else None


def _marche_joueur(offre: dict, outcomes: dict, odds: dict) -> dict | None:
    """Total d'un joueur (plus/moins ou palier « N ou plus »). None pour les autres marchés."""
    if not isinstance(offre, dict) or offre.get("available") is False:
        return None
    titre = str(offre.get("betTitle") or "")
    if not est_titre_joueur(titre):
        return None
    issues = []
    for oid in offre.get("outcomes") or []:
        issue = outcomes.get(str(oid))
        if not isinstance(issue, dict) or issue.get("available") is False:
            continue
        cote = _nombre(odds.get(str(oid)))
        if cote is None or cote <= 1:
            continue
        issues.append((str(issue.get("label") or ""), cote))
    return depuis_titre_et_issues(offre.get("betId"), titre, issues)


def marche_depuis(offre: dict, outcomes: dict, odds: dict, domicile: str, exterieur: str,
                  sport: str) -> dict | None:
    if not isinstance(offre, dict) or offre.get("available") is False:
        return None
    titre = str(offre.get("betTitle") or "")
    if _EXCLU.search(titre):
        return None
    canon = _canon(sport, offre.get("marketId"))
    if not canon:
        inconnus.noter("winamax", titre)
        return None
    spec = _spec(offre.get("specialBetValue"))
    ligne = None
    if canon in ("OVER_UNDER", "HOME_OVER_UNDER", "AWAY_OVER_UNDER", "TOTAL_SETS"):
        ligne = _ligne_spec(spec.get("total"))
        if ligne is None:
            return None
    elif canon in ("ASIAN_HANDICAP", "GAME_HANDICAP", "SET_HANDICAP", "EUROPEAN_HANDICAP"):
        ligne = _ligne_spec(spec.get("hcp"))
        if ligne is None:
            return None
    selections = []
    for oid in offre.get("outcomes") or []:
        issue = outcomes.get(str(oid))
        if not isinstance(issue, dict) or issue.get("available") is False:
            continue
        cote = _nombre(odds.get(str(oid)))
        if cote is None or cote <= 1:
            continue
        libelle = str(issue.get("label") or "")
        if canon == "CORRECT_SCORE":
            libelle = _nom_score(issue.get("code"), libelle) or ""
            if not libelle:
                continue
            selections.append({"canonicalOutcome": "SCORE", "rawName": libelle, "odds": cote})
            continue
        if canon == "HALF_TIME_FULL_TIME":
            if "/" not in libelle:
                continue
            selections.append({"canonicalOutcome": "SCORE", "rawName": libelle, "odds": cote})
            continue
        code = _issue(issue.get("code"), libelle, domicile, exterieur, canon)
        if not code:
            continue
        sel = {"canonicalOutcome": code, "rawName": libelle, "odds": cote}
        if ligne is not None:
            sel["line"] = ligne
        selections.append(sel)
    if len(selections) < 2:
        return None
    return {
        "marketId": offre.get("betId"),
        "canonicalMarket": canon,
        "rawName": titre,
        "period": "FULL_TIME",
        "selections": selections,
    }


def evenement_depuis(match: dict, detail: dict, sport: str) -> dict | None:
    if not isinstance(match, dict) or not isinstance(detail, dict):
        return None
    domicile, exterieur = match.get("competitor1Name"), match.get("competitor2Name")
    if not domicile or not exterieur or not match.get("matchId"):
        return None
    outcomes = {str(k): v for k, v in (detail.get("outcomes") or {}).items() if isinstance(v, dict)}
    odds = {str(k): v for k, v in (detail.get("odds") or {}).items()}
    marches = []
    for offre in (detail.get("bets") or {}).values():
        if isinstance(offre, dict) and str(offre.get("matchId")) != str(match.get("matchId")):
            continue
        joueur = _marche_joueur(offre, outcomes, odds)
        if joueur:
            marches.append(joueur)
            continue
        marche = marche_depuis(offre, outcomes, odds, str(domicile), str(exterieur), sport)
        if marche:
            marches.append(marche)
    debut = _heure_unix(match.get("matchStart"))
    return {
        "eventId": match.get("matchId"),
        "home": domicile,
        "away": exterieur,
        "league": None,
        "startTime": debut.isoformat() if debut else None,
        "markets": marches,
    }


def _a_venir(match: dict, maintenant: datetime, heures: float) -> bool:
    if match.get("status") != "PREMATCH":
        return False
    debut = _heure_unix(match.get("matchStart"))
    return bool(debut and maintenant < debut <= maintenant + timedelta(hours=heures))


def _priorite_libelle(ligne: dict) -> int:
    texte = (ligne.get("libelle") or "").lower()
    if "temps rég" in texte or "temps règ" in texte or "regular time" in texte:
        return 2
    if "prolong" in texte or "overtime" in texte:
        return 0
    return 1


def _retenir(lignes: list[dict]) -> list[dict]:
    gardes: dict[tuple, dict] = {}
    ordre: list[tuple] = []
    for ligne in lignes:
        cle = (ligne.get("match_id"), ligne.get("marche"), ligne.get("periode"),
               ligne.get("ligne"), ligne.get("issue"), ligne.get("joueur"))
        if cle not in gardes:
            ordre.append(cle)
            gardes[cle] = ligne
            continue
        if _priorite_libelle(ligne) > _priorite_libelle(gardes[cle]):
            gardes[cle] = ligne
    return [gardes[cle] for cle in ordre]


def _oublier_erreurs(client, route: str) -> None:
    """La reprise a réussi : les erreurs de cette route ne décrivent plus une lecture perdue."""
    erreurs = getattr(client, "erreurs", None)
    if isinstance(erreurs, list):
        erreurs[:] = [e for e in erreurs if not str(e).startswith(f"{route} :")]


def _noter_budget(client) -> None:
    erreurs = getattr(client, "erreurs", None)
    if isinstance(erreurs, list) and "budget" not in erreurs:
        erreurs.append("budget")
    noter = getattr(client, "_noter", None)
    if noter and (not isinstance(erreurs, list) or "budget" not in erreurs):
        noter("budget")


def _fusionner(sac: dict, doc: dict | None) -> None:
    if not isinstance(doc, dict):
        return
    for cle in ("bets", "outcomes", "odds"):
        val = doc.get(cle)
        if isinstance(val, dict):
            sac[cle].update(val)


def _detail_du(match_id, sac: dict, index: dict | None = None) -> dict:
    """Paris, issues et cotes d'un match. ``index`` (``_index_par_match``) : évite de reparcourir tout le sport pour
    chaque match (quadratique : jusqu'à 1 s pour 340 matchs de football, audit du 02/12/2026)."""
    mid = str(match_id)
    if index is not None:
        bets = index.get(mid, {})
    else:
        bets = {cle: offre for cle, offre in sac["bets"].items()
                if isinstance(offre, dict) and str(offre.get("matchId")) == mid}
    besoin = [str(oid) for offre in bets.values() for oid in (offre.get("outcomes") or [])]
    issues, cotes = sac["outcomes"], sac["odds"]
    if index is not None:
        par_cle = index.get("\0cles") or {}
        return {"bets": bets,
                "outcomes": {par_cle["o"].get(o, o): issues[par_cle["o"].get(o, o)] for o in besoin
                             if par_cle["o"].get(o, o) in issues},
                "odds": {par_cle["c"].get(o, o): cotes[par_cle["c"].get(o, o)] for o in besoin
                         if par_cle["c"].get(o, o) in cotes}}
    besoin_set = set(besoin)
    return {
        "bets": bets,
        "outcomes": {k: v for k, v in issues.items() if str(k) in besoin_set},
        "odds": {k: v for k, v in cotes.items() if str(k) in besoin_set},
    }


def _index_par_match(sac: dict) -> dict:
    """matchId (texte) -> {clé: pari}, plus les clés d'origine des issues et des cotes par identifiant texte."""
    index: dict = {}
    for cle, offre in sac["bets"].items():
        if isinstance(offre, dict):
            index.setdefault(str(offre.get("matchId")), {})[cle] = offre
    index["\0cles"] = {"o": {str(k): k for k in sac["outcomes"]}, "c": {str(k): k for k in sac["odds"]}}
    return index


# Lecture sur plusieurs sockets en parallèle (audit du 02/12/2026) : un seul socket, des demandes espacées de 0,35 à
# 0,6 s, faisaient 76 s par cycle sur le serveur, le plus long des lecteurs (le cycle attend le dernier). Deux sockets,
# chacun au même rythme qu'avant, se partagent les sports par nombre de demandes. ``WINAMAX_SOCKETS=1`` : comme avant.
SOCKETS_DEFAUT = 2


def nombre_sockets() -> int:
    try:
        return max(1, min(3, int(os.environ.get("WINAMAX_SOCKETS", SOCKETS_DEFAUT))))
    except ValueError:
        return SOCKETS_DEFAUT


def repartir(demandes: list[tuple[int, str]], n: int) -> list[list[tuple[int, str]]]:
    """Sports répartis en ``n`` files de poids voisins (une demande principale plus ses filtres), ordre stable."""
    poids = {d: 1 + len(FILTRES.get(d[1], ())) + len(FILTRES_JOUEURS.get(d[1], ())) for d in demandes}
    files: list[list[tuple[int, str]]] = [[] for _ in range(max(1, n))]
    charges = [0] * len(files)
    for d in sorted(demandes, key=lambda d: -poids[d]):
        i = charges.index(min(charges))
        files[i].append(d)
        charges[i] += poids[d]
    rang = {d: i for i, d in enumerate(demandes)}
    return [sorted(f, key=rang.get) for f in files if f]


def _lire_file(client, file: list, maintenant: datetime, heures: float, echeance, moment: str):
    """(lignes, matchs vus, routes relancées) d'une file de sports sur un socket."""
    lignes: list[dict] = []
    relances: list[str] = []
    matchs = 0
    file = list(file)
    relus: set = set()
    while file:
        ident, sport = file.pop(0)
        if echeance is not None and not echeance.ok():
            _noter_budget(client)
            break
        route = f"sport:{ident}"
        doc = client.demander(route)
        if not isinstance(doc, dict):
            # Échec passager de la demande principale (« sport:1 : réseau (CurlError 22) », 134 cycles du 25/10 au
            # 2/11) : sans seconde chance, tout le football Winamax manquait au cycle. Une seule reprise, en fin
            # de file, si le socket n'est pas hors service ; le budget reste vérifié avant chaque demande.
            if ident not in relus and not getattr(client, "hors_service", False):
                relus.add(ident)
                file.append((ident, sport))
            continue
        if ident in relus:
            _oublier_erreurs(client, route)
            relances.append(route)
        sac = {"bets": {}, "outcomes": {}, "odds": {}}
        _fusionner(sac, doc)
        for filtre in (*FILTRES.get(sport, ()), *FILTRES_JOUEURS.get(sport, ())):
            if echeance is not None and not echeance.ok():
                _noter_budget(client)
                break
            _fusionner(sac, client.demander(f"sport:{ident}", filtre))
        bruts = [m for m in (doc.get("matches") or {}).values()
                 if isinstance(m, dict) and _a_venir(m, maintenant, heures)]
        bruts.sort(key=lambda m: m.get("matchStart") or 0)
        matchs += len(bruts)
        index = _index_par_match(sac)
        for match in bruts:
            ev = evenement_depuis(match, _detail_du(match.get("matchId"), sac, index), sport)
            if ev:
                lignes += _retenir(traduire(ev, "winamax", sport, moment))
    return lignes, matchs, relances


def collecter(sports: set[str] | None = None, heures: float = 36, transport=None,
              pause: tuple[float, float] = (0.35, 0.6),
              maintenant: datetime | None = None, echeance=None, sockets: int | None = None) -> tuple[list[dict], dict]:
    """Lignes déjà passées par ``pulsescore.traduire`` (bookmaker ``winamax``). ``transport`` (essais) : un seul
    client, une seule file ; sinon ``sockets`` sockets en parallèle (``nombre_sockets``)."""
    maintenant = maintenant or datetime.now(timezone.utc)
    if echeance is None:
        echeance = _echeance
    demandes = sports_demandes(sports)
    if not demandes:
        return [], {"ok": True, "erreurs": [], "requetes": 0, "matchs": 0}
    moment = maintenant.isoformat(timespec="seconds")
    files = [demandes] if transport is not None else repartir(demandes, sockets or nombre_sockets())
    clients = [transport] if transport is not None else [Socket(pause=pause) for _ in files]
    for client in clients:
        if hasattr(client, "echeance"):
            client.echeance = echeance
    try:
        if len(files) == 1:
            resultats = [_lire_file(clients[0], files[0], maintenant, heures, echeance, moment)]
        else:
            with ThreadPoolExecutor(max_workers=len(files), thread_name_prefix="winamax") as pool:
                resultats = list(pool.map(lambda cf: _lire_file(cf[0], cf[1], maintenant, heures, echeance, moment),
                                          zip(clients, files)))
        lignes = [l for r in resultats for l in r[0]]
        matchs = sum(r[1] for r in resultats)
        relances = [route for r in resultats for route in r[2]]
        erreurs: list[str] = []
        for client in clients:
            for e in getattr(client, "erreurs", None) or []:
                if e not in erreurs:
                    erreurs.append(e)
        couverts = len({l.get("match_id") for l in lignes})
        if not lignes:
            erreurs.append("lecture vide")
            ok = False
        elif matchs >= _MIN_POUR_SEUIL and couverts < _SEUIL_LECTURE * matchs:
            erreurs.append("lecture incomplète")
            ok = False
        else:
            ok = True
        meta = {"ok": ok, "erreurs": erreurs[:30], "requetes": sum(getattr(c, "requetes", 0) or 0 for c in clients),
                "matchs": matchs}
        if len(files) > 1:
            meta["sockets"] = len(files)
        if relances:
            meta["relances"] = relances
        return lignes, meta
    finally:
        if transport is None:
            for client in clients:
                if hasattr(client, "fermer"):
                    client.fermer()


# --------------------------------------------------------------------------- cotes boostées
# Sonde du 16/11/2026 : la route ``sport:100000`` porte les « Cotes boostées », un faux match par boost (titre
# « Cote Boostée : A - B », ``isOutright``), un pari « Cote boostée (mise max 20 €) » avec ``previousOdd`` (la cote
# avant le boost) et une issue au libellé libre (« Carlos Alcaraz gagne par au moins 6 jeux d'écart »).
SPORT_BOOSTS = 100000
_TITRE_BOOST = re.compile(r"^\s*cotes?\s+boost[ée]es?\s*:\s*", re.I)
_MISE_MAX = re.compile(r"mise\s+max(?:imale)?\.?\s*:?\s*(\d+(?:[.,]\d+)?)\s*(?:€|eur)", re.I)


def boosts_depuis(doc: dict | None, moment: str) -> list[dict]:
    """Une ligne par issue boostée du document ``sport:100000`` (matchs pas encore commencés, issues ouvertes)."""
    if not isinstance(doc, dict):
        return []
    matchs, paris = doc.get("matches") or {}, doc.get("bets") or {}
    issues, cotes = doc.get("outcomes") or {}, doc.get("odds") or {}
    if not all(isinstance(x, dict) for x in (matchs, paris, issues, cotes)):
        return []
    out = []
    for bet in paris.values():
        if not isinstance(bet, dict) or bet.get("available") is False:
            continue
        m = matchs.get(str(bet.get("matchId"))) or {}
        if not isinstance(m, dict) or m.get("available") is False or m.get("status") not in (None, "PREMATCH"):
            continue
        dom, _, ext = _TITRE_BOOST.sub("", str(m.get("title") or "")).partition(" - ")
        mise = _MISE_MAX.search(str(bet.get("betTitle") or bet.get("betTypeName") or ""))
        avant, debut = _nombre(bet.get("previousOdd")), _heure_unix(m.get("matchStart"))
        for oid in bet.get("outcomes") or []:
            o, cote = issues.get(str(oid)) or {}, _nombre(cotes.get(str(oid)))
            if not isinstance(o, dict) or o.get("available") is False or not cote or cote <= 1 or not o.get("label"):
                continue
            out.append({"bookmaker": "Winamax", "id": f"winamax|{bet.get('betId')}|{oid}",
                        "match_boost": m.get("matchId"), "domicile": dom.strip() or None,
                        "exterieur": ext.strip() or None, "debut": debut.isoformat() if debut else None,
                        "libelle": str(o["label"]).strip(), "cote": cote,
                        "cote_avant": avant if avant and avant > 1 else None,
                        "mise_max": float(mise.group(1).replace(",", ".")) if mise else None,
                        "titre": str(bet.get("betTitle") or ""), "lu": moment,
                        "lien": f"https://www.winamax.fr/paris-sportifs/match/{m.get('matchId')}"})
    return out


def lire_boosts(transport=None, echeance=None, maintenant: datetime | None = None) -> tuple[list[dict], list[str]]:
    """(boosts du moment, erreurs) : une seule demande sur un socket à part, jamais de levée."""
    maintenant = maintenant or datetime.now(timezone.utc)
    propre = transport is None
    client = transport or Socket()
    if hasattr(client, "echeance"):
        client.echeance = echeance
    try:
        doc = client.demander(f"sport:{SPORT_BOOSTS}")
        return boosts_depuis(doc, maintenant.isoformat(timespec="seconds")), list(client.erreurs)
    except Exception as e:  # noqa: BLE001 - un boost ne doit jamais arrêter le cycle
        return [], [f"boosts : {type(e).__name__}"]
    finally:
        if propre and hasattr(client, "fermer"):
            client.fermer()


def _heure(valeur):
    return instant_utc(valeur)


