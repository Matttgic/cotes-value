"""Cotes Unibet.fr lues sur l'API LVS, au format d'événement PulseScore.

La page d'accueil est lue avec curl_cffi pour obtenir le jeton ``X-LVS-HSToken``.
Les appels ``/lvs-api`` passent ensuite par ``requests``. Un jeton renvoyé dans
la réponse remplace le précédent. Le jeton n'est jamais journalisé.

Seuls les marchés comparés sont demandés (type + période), pas la fiche complète
d'un match : Unibet est la source la plus lourde. Corners, cartons, buteurs et
cotes boostées sont écartés. Les sports sont ceux déjà suivis (liste ANJ),
lus dans l'état de la page, pas des identifiants figés.
"""
from __future__ import annotations

import json
import os
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import requests

from cotes import inconnus
from cotes.correspondance import ressemblance
from cotes.delai import Reduite
from cotes.direct.horizon import fusionner_marches, tranche
from cotes.joueurs import depuis_titre_et_issues, est_titre_joueur
from cotes.liens import slug
from cotes.pulsescore import traduire
from cotes.temps import instant_utc

ACCUEIL = "https://www.unibet.fr/"
# Pages lues pour le jeton et les nœuds de sports, dans l'ordre. Sonde Unibet du 04/12/2026 (depuis GitHub, IP
# américaine) : l'accueil refusé (403 DataDome) à toutes les empreintes, comme sur le serveur en direct (Contabo,
# 224 refus du 28/11 au 04/12) ; la page football répond 200 avec le jeton et 15 sports à toutes les empreintes,
# même sans empreinte de navigateur. L'accueil reste en secours.
PAGES_JETON = ("https://www.unibet.fr/sport/football", ACCUEIL)
BASE = "https://www.unibet.fr/lvs-api"
# code de la page -> sport interne. Formule 1, ski, moto, voile : hors catalogue.
SPORTS = {
    "FOOT": "football", "TENN": "tennis", "BASK": "basket", "ICEH": "hockey",
    "HAND": "handball", "VOLL": "volley", "RUGU": "rugby", "AMFB": "football_americain",
    "BASE": "baseball", "RUGL": "rugby_league", "GOLF": "golf", "CYCL": "cyclisme",
    "BOXI": "boxe", "SNOO": "snooker", "BADM": "badminton", "MMA": "mma",
}
# (type de marché, période). Relevés le 18/10/2026. Absent : la liste par défaut,
# qui porte déjà le marché principal, sans la fiche de 400 marchés.
MARCHES = {
    "football": (
        (1, 100), (1, 102), (1, 103),
        (605, 100), (605, 102), (605, 103),
        (571, 100), (571, 102), (571, 103),
        (350, 100), (350, 102), (350, 103),
        (994001025, 100), (994001025, 102), (994001025, 103),
        (3007, 100), (3007, 102), (3007, 103),
        (3021, 100), (3021, 102), (3021, 103),
        (3001, 100), (3001, 102), (3001, 103),
        (28, 100), (28, 102), (28, 103),
        (27, 100),
    ),
    "tennis": ((68, 113), (68, 114), (68, 115), (1028, 113), (1028, 114), (121066, 113), (840, 113)),
    "basket": (
        (3056, 1195), (3056, 211), (3056, 210), (3056, 213), (3056, 214), (3056, 215), (3056, 216),
        (3057, 1195), (994003008, 209), (994003008, 211), (3060, 209), (3060, 211), (13810, 1195),
        (3061, 1195),       # « Face à Face Handicap Points [±x,5] » (sonde du 22/11/2026 : 67 marchés pour 50 matchs)
    ),
    "hockey": (
        (361, 185), (361, 186), (361, 187), (361, 188),
        (365, 185), (370, 185), (994033019, 185), (10067, 185), (3006, 185), (376, 185),
    ),
    # Totaux et handicaps relevés le 22/11/2026 (workflow « Sonde Unibet », mode marches) : sans eux, résultat ou
    # vainqueur seul. Handball : buts 3050, handicap 994031010 ; volley : points 3046, handicap 994056013, sets 3080 ;
    # NFL : points 188 (838 lignes pour 28 matchs), handicap 10091.
    "handball": ((231, 1131), (3050, 1131), (994031010, 1131)),
    "volley": ((241, 142), (3046, 142), (994056013, 142), (3080, 142)),
    "rugby": ((112, 218),),
    "football_americain": ((10089, 120), (11, 119), (188, 119), (10091, 119)),
    "baseball": ((19, 205),),
}
# Paris joueurs, relevés le 9/11/2026 (page match + lvs-api, période 209 basket / 1191 hockey).
# Plus/moins NBA : points 994003092, rebonds 994003094, passes 994003093, PRA 100000560.
# NHL : buts 994033137, points 994033135, passes 994033136 (paliers « 1+ » = PLUS 0,5, pas de moins).
# Pas de tirs cadrés ce soir-là. Lus à chaque cycle, à la place d'autant de marchés secondaires
# tournants : le nombre de requêtes du cycle ne change pas.
PROPS = {
    "basket": (
        (994003092, 209), (994003094, 209), (994003093, 209), (100000560, 209),
    ),
    "hockey": (
        (994033137, 1191), (994033135, 1191), (994033136, 1191),
    ),
}
_PAGES_PROPS = 2
PARAMS = {"lineId": "1", "originId": "3", "breakdownEventsIntoDays": "true", "showPromotions": "true"}
_PAGES_MAX = 16
_PAGES_COURT = 3
_HORIZON_COURT = 6
# Cycle avec réserve : marché principal à chaque cycle, autres marchés par tranches tournantes. Une lecture
# complète (~100 requêtes) dépassait le budget de 75 s un cycle sur trois avant le 18/10. Les props (7 filtres)
# prenaient leurs places dans la tranche de 20 : 13 secondaires par cycle, un tour des 55 en ~20 min, au-delà de la
# fenêtre de 15 min de la comparaison (dérive Unibet du 20/11, un marché foot disparu toutes les ~19 min). Les
# props sont désormais en plus, et 28 secondaires font le tour en deux cycles (~9 min) : de la marge pour les cycles
# coupés par le budget, qui reprennent au premier filtre non lu. Un cycle sans coupure durait ~25 s sur 72.
# 22/11/2026 : +7 secondaires (totaux et handicaps du volley, de la NFL et du handball, une page chacun ou presque) ;
# 32 par cycle gardent le tour en deux cycles.
_SECONDAIRES_PAR_CYCLE = 32
# 21/11/2026 (samedi) : 13 cycles sur 16 coupés par le budget, 6 secondaires foot lancés par cycle au lieu de 28.
# Chaque filtre foot suivait jusqu'à 16 pages (800 matchs sur 36 h) : le tour des 55 prenait ~5 cycles (~24 min),
# au-delà de la fenêtre de 15 min. Les secondaires s'arrêtent à 8 pages (les 400 matchs les plus proches) ; le
# marché principal garde 16 pages, et un match lointain retrouve ses marchés secondaires en approchant.
_PAGES_SECONDAIRES = 8
# Une requête lancée trop près de l'échéance dépasserait le join du cycle et
# ferait jeter les cotes déjà lues. On s'arrête avant, avec le partiel.
_MARGE_S = 3.0
# Constaté du 23 au 25/10/2026 : 22 cycles sur 349 « lecture interrompue », tous à 75,0 s. Les lectures jouaient
# tout le budget (moyenne 54 s, 90e centile 74,7 s) et la traduction qui suit dépassait l'échéance : le cycle
# coupait la source et perdait tout. La lecture s'arrête donc ce nombre de secondes avant la fin du budget.
MARGE_FIN_S = 8.0
_TIMEOUT_APPEL = 4.0
_EXCLU = re.compile(
    r"corner|carton|\bcards?\b|booking|pair\s*/\s*impair|impair\s*/\s*pair|"
    r"odd\s*/\s*even|even\s*/\s*odd|buteur|\bscorer\b|\bjoueur\b|boost",
    re.I)
_SCRIPT = re.compile(r'<script[^>]*id="serverApp-state"[^>]*>(.*?)</script>', re.S)
_NOMBRE = re.compile(r"[-+]?\d+(?:[.,]\d+)?")
_CROCHET = re.compile(r"[\[(]\s*([-+]?\d+(?:[.,]\d+)?)\s*[\])]")


def _pause(secondes: float) -> None:
    if secondes > 0:
        time.sleep(secondes)


def _nombre(valeur) -> float | None:
    if isinstance(valeur, bool) or valeur is None:
        return None
    if isinstance(valeur, (int, float)):
        return float(valeur)
    m = _NOMBRE.search(str(valeur))
    return float(m.group(0).replace(",", ".")) if m else None


def _cote(valeur) -> float | None:
    n = _nombre(valeur)
    if n is None or n <= 1:
        return None
    return n


def _crochet(texte: str) -> float | None:
    m = _CROCHET.search(texte or "")
    return float(m.group(1).replace(",", ".")) if m else None


def _debut(valeur):
    texte = str(valeur or "")
    if not re.fullmatch(r"\d{10}", texte):
        return None
    try:
        return datetime.strptime(texte, "%y%m%d%H%M").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _heure(valeur):
    return instant_utc(valeur)


# Empreintes de navigateur essayées dans l'ordre pour l'accueil. Depuis le 8/11/2026, DataDome refuse (403) les
# empreintes Chrome et Edge sur l'accueil ; Safari et Firefox passent (sonde Unibet du 11/11/2026).
EMPREINTES = ("safari", "firefox", "chrome")
# Second tour après une pause plus longue : du 15 au 24/11/2026, l'accueil refusé (403 sur les trois empreintes, en
# 3 s sur 80 de budget) a coûté 101 cycles de lecture Unibet, presque tous isolés (le cycle suivant passait).
SECOND_TOUR = ("safari", "firefox")
PAUSE_SECOND_TOUR_S = 6.0


def _page_chrome(empreinte: str = EMPREINTES[0]):
    """Page d'accueil seulement : le jeton est dans le HTML, l'API se lit ensuite avec requests."""
    from curl_cffi.requests import Session
    return Session(impersonate=empreinte)


def _etat(html: str) -> tuple[str | None, dict[str, int]]:
    """Jeton et nœuds de sports. Le jeton n'est pas recopié ailleurs."""
    m = _SCRIPT.search(html or "")
    if not m:
        return None, {}
    try:
        doc = json.loads(m.group(1))
    except ValueError:
        return None, {}
    hs = doc.get("HsToken") if isinstance(doc, dict) else None
    jeton = hs.get("hsToken") if isinstance(hs, dict) else None
    if not isinstance(jeton, str) or not jeton:
        jeton = None
    sports: dict[str, int] = {}
    ept = doc.get("Ept") if isinstance(doc, dict) else None
    items = ept.get("ept") if isinstance(ept, dict) else None
    if isinstance(items, list):
        for item in items:
            if not isinstance(item, dict) or item.get("code") not in SPORTS:
                continue
            if isinstance(item.get("id"), int) and not isinstance(item.get("id"), bool):
                sports[item["code"]] = item["id"]
    return jeton, sports


_echeance = None


# Durée de réutilisation d'un jeton X-LVS-HSToken gardé en mémoire entre cycles (/lvs-api le renouvelle à chaque
# réponse ; évite de relire les pages HTML protégées par DataDome à chaque passage).
AGE_JETON_MAX_H = 12
REGION_RELAIS = "eu-west-3"      # Paris : passe DataDome sur les pages HTML Unibet


def relais(environ=None) -> tuple[str, str, str] | None:
    """(URL, secret, région) du relais Supabase Unibet, ou None s'il n'est pas configuré (https et secret exigés)."""
    env = os.environ if environ is None else environ
    url = env.get("UNIBET_RELAIS_URL", "").strip()
    secret = env.get("UNIBET_RELAIS_SECRET", "").strip()
    if not url.lower().startswith("https://") or not secret:
        return None
    return url, secret, env.get("UNIBET_RELAIS_REGION", "").strip() or REGION_RELAIS


def relais_api_actif(environ=None) -> bool:
    """True si ``UNIBET_RELAIS_API`` vaut oui/1/true : relaie aussi /lvs-api par Paris (sinon jeton seul)."""
    env = os.environ if environ is None else environ
    return env.get("UNIBET_RELAIS_API", "").strip().lower() in ("oui", "1", "true")


class _ReponseRelais:
    """Enveloppe minimale d'une réponse /lvs-api renvoyée par unibet-relais, compatible avec requests.Response."""

    def __init__(self, status_code: int, text: str, jeton: str | None = None):
        self.status_code = status_code
        self.text = text
        self.headers = {"X-Lvs-Hstoken": jeton} if isinstance(jeton, str) and jeton else {}

    def json(self):
        return json.loads(self.text)


class Client:
    """GET espacés. Le jeton de la réponse, s'il change, remplace le précédent."""

    def __init__(self, session=None, page=None, pause: tuple[float, float] = (0.2, 0.4),
                 echeance=None, jeton: str | None = None, noeuds: dict[str, int] | None = None):
        self.session = session or requests.Session()
        self.page = page
        self.pause = pause
        self.echeance = echeance
        self.jeton: str | None = jeton
        self.noeuds: dict[str, int] = dict(noeuds) if isinstance(noeuds, dict) else {}
        self.requetes = 0
        self.erreurs: list[str] = []
        self._premier = True
        self._renouvele_html = False
        self._verrou = threading.Lock()
        self._verrou_ouvrir = threading.Lock()

    def _espacer(self) -> None:
        if self._premier:
            self._premier = False
            return
        bas, haut = self.pause
        _pause(haut if bas == haut else random.uniform(bas, haut))

    def _delai(self) -> float | None:
        """None : ne pas lancer l'appel, l'échéance est trop proche."""
        if self.echeance is None:
            return 30.0
        reste = self.echeance.reste()
        if reste is None:
            return 30.0
        if reste < _MARGE_S or not self.echeance.ok():
            self._noter("budget")
            return None
        return min(_TIMEOUT_APPEL, max(1.0, reste - 1))

    def _ouvrir_par_relais(self, delai: float) -> bool:
        """Lit le jeton et les nœuds de sports depuis Paris (supabase/functions/unibet-relais).

        Ne journalise ni l'URL, ni le secret, ni le jeton. En cas d'échec, renvoie False pour laisser le repli direct."""
        cfg = relais()
        if cfg is None:
            return False
        url, secret, region = cfg
        poste = getattr(self.session, "post", None) or requests.post
        try:
            r = poste(url, json={"action": "jeton"}, timeout=min(12.0, max(1.0, delai)),
                      headers={"x-secret": secret, "x-region": region, "Content-Type": "application/json"})
        except (requests.RequestException, OSError):
            return False
        code = getattr(r, "status_code", None)
        if code != 200:
            if code in (401, 403, 404):
                self._noter(f"relais HTTP {code}")
            return False
        try:
            doc = r.json()
        except (ValueError, TypeError, AttributeError):
            return False
        if not isinstance(doc, dict):
            return False
        jeton = doc.get("jeton")
        noeuds_bruts = doc.get("noeuds")
        if not isinstance(jeton, str) or not jeton or not isinstance(noeuds_bruts, dict):
            return False
        noeuds = {k: v for k, v in noeuds_bruts.items()
                  if k in SPORTS and isinstance(v, int) and not isinstance(v, bool)}
        if not noeuds:
            return False
        with self._verrou:
            self.jeton = jeton
            self.noeuds = noeuds
        return True

    def ouvrir(self) -> bool:
        delai = 8.0 if self.echeance is not None else 30.0
        if self.echeance is not None:
            reste = self.echeance.reste()
            if reste is not None and (reste < _MARGE_S or not self.echeance.ok()):
                self._noter("budget")
                return False
            if reste is not None:
                delai = min(8.0, max(1.0, reste - 1))
        if self.page is None and self._ouvrir_par_relais(delai):
            return True
        # Refus 403 de l'accueil (DataDome) : un essai par empreinte de navigateur, après une courte pause, puis un
        # second tour (SECOND_TOUR) après PAUSE_SECOND_TOUR_S, si le budget le permet, avant de renoncer. Une page
        # fournie (tests) est essayée deux fois.
        r = None
        trouve = False
        ordre = EMPREINTES + SECOND_TOUR
        essais = 2 if self.page is not None else len(ordre)
        for essai in range(essais):
            try:
                lecteur = self.page if self.page is not None else _page_chrome(ordre[essai])
                for url in PAGES_JETON:        # page football d'abord, accueil en secours (même empreinte)
                    r = lecteur.get(url, timeout=delai, headers={
                        "Accept": "text/html", "Accept-Language": "fr-FR"})
                    if getattr(r, "status_code", None) == 200 and _etat(getattr(r, "text", "") or "")[0]:
                        trouve = True
                        break
            except (requests.RequestException, OSError):
                r = None
            if trouve:
                break
            restant = self.echeance.reste() if self.echeance is not None else None
            attente = PAUSE_SECOND_TOUR_S if self.page is None and essai == len(EMPREINTES) - 1 else 1.0
            if essai == essais - 1 or (restant is not None and restant < _MARGE_S + 2 + attente):
                break
            _pause(attente)
        if r is None:
            self._noter("accueil")
            return False
        if getattr(r, "status_code", None) != 200:
            self._noter(f"accueil HTTP {getattr(r, 'status_code', '?')}")
            return False
        jeton, noeuds = _etat(getattr(r, "text", "") or "")
        if not jeton:
            self._noter("jeton absent")
            return False
        with self._verrou:
            self.jeton = jeton
            self.noeuds = noeuds
        return True

    def _rafraichir_jeton(self, jeton_refuse: str) -> bool:
        """Jeton réutilisé rejeté par /lvs-api (401/403) : une seule réouverture HTML par cycle, sous verrou."""
        with self._verrou_ouvrir:
            with self._verrou:
                if self.jeton and self.jeton != jeton_refuse:
                    return True
                if self._renouvele_html:
                    return False
                self._renouvele_html = True
                self.jeton = None
            return self.ouvrir()

    def _renouveler(self, headers) -> None:
        if not headers:
            return
        nouveau = None
        for cle in ("X-Lvs-Hstoken", "X-LVS-HSToken", "x-lvs-hstoken"):
            if cle in headers and headers[cle]:
                nouveau = headers[cle]
                break
        if nouveau is None and hasattr(headers, "get"):
            nouveau = headers.get("X-Lvs-Hstoken") or headers.get("X-LVS-HSToken")
        if isinstance(nouveau, str) and nouveau:
            self.jeton = nouveau

    def _get_par_relais(self, chemin: str, params: dict | None, jeton: str, delai: float, session):
        cfg = relais()
        if cfg is None:
            return None
        url, secret, region = cfg
        poste = getattr(session, "post", None) or requests.post
        r = poste(url, json={"action": "api", "chemin": chemin.lstrip("/"), "params": params or {}, "jeton": jeton},
                  timeout=min(15.0, max(1.0, delai)),
                  headers={"x-secret": secret, "x-region": region, "Content-Type": "application/json"})
        code = getattr(r, "status_code", None)
        if code != 200:
            if code in (401, 403, 404):
                self._noter(f"relais HTTP {code}")
            return _ReponseRelais(code or 0, "")
        doc = r.json()
        if not isinstance(doc, dict):
            return _ReponseRelais(0, "")
        statut = doc.get("status")
        if not isinstance(statut, int) or isinstance(statut, bool) or statut <= 0:
            raise requests.RequestException("relais reseau")
        return _ReponseRelais(statut, str(doc.get("corps") or ""), doc.get("jeton"))

    def get(self, chemin: str, params: dict | None = None, session=None, espacer=None) -> dict | None:
        url = f"{BASE}/{chemin.lstrip('/')}"
        if params:
            url = f"{url}?{urlencode(params)}"
        session = session or self.session
        via_relais = relais_api_actif() and relais() is not None
        dernier = "réseau"
        for essai in range(3):
            delai = self._delai()
            if delai is None:
                return None
            with self._verrou:
                jeton = self.jeton
            if not jeton:
                return None
            if espacer is not None:
                espacer()
            else:
                self._espacer()
            with self._verrou:
                self.requetes += 1
                jeton = self.jeton
            if not jeton:
                return None
            try:
                if via_relais:
                    r = self._get_par_relais(chemin, params, jeton, delai, session)
                else:
                    r = session.get(url, timeout=delai, headers={
                        "Accept": "application/json",
                        "Accept-Language": "fr-FR",
                        "Referer": ACCUEIL,
                        "X-LVS-HSToken": jeton,
                    })
            except (requests.RequestException, OSError, ValueError):
                dernier = "réseau"
                if self._delai() is not None:
                    _pause(0.5 * (essai + 1))
                continue
            with self._verrou:
                self._renouveler(getattr(r, "headers", None))
            if r.status_code in (401, 403):
                if self._rafraichir_jeton(jeton):
                    continue
                if not any(e.startswith(("accueil", "jeton", "relais")) for e in self.erreurs):
                    self._noter(f"HTTP {r.status_code}")
                return None
            if r.status_code in (429, 500, 502, 503, 504):
                dernier = f"HTTP {r.status_code}"
                if self._delai() is None:
                    return None
                _pause(0.5 * (essai + 1))
                continue
            if r.status_code != 200:
                if not any(e.startswith("relais") for e in self.erreurs):
                    self._noter(f"HTTP {r.status_code}")
                return None
            try:
                doc = r.json()
            except ValueError:
                self._noter("JSON invalide")
                return None
            if not isinstance(doc, dict):
                self._noter("objet JSON attendu")
                return None
            return doc
        self._noter(dernier)
        return None

    def _noter(self, message: str) -> None:
        with self._verrou:
            if message not in self.erreurs and len(self.erreurs) < 30:
                self.erreurs.append(message)


def _cache(issue: dict) -> bool:
    flags = issue.get("flags") or []
    if isinstance(flags, str):
        flags = [flags]
    if not isinstance(flags, list):
        return False
    return any(str(f).lower() in {"hidden", "suspended"} for f in flags)


def _boost(event: dict) -> bool:
    path = event.get("path") if isinstance(event.get("path"), dict) else {}
    texte = " ".join(str(event.get(k) or "") for k in ("pdesc", "desc"))
    texte += " " + " ".join(str(path.get(k) or "") for k in ("League", "Category"))
    return bool(re.search(r"boost|cotes boost", texte, re.I))


def _match(event: dict) -> bool:
    return (isinstance(event, dict) and event.get("eType") == "G"
            and event.get("a") and event.get("b") and not _boost(event))


def _canon(desc: str, style: str) -> str | None:
    if _EXCLU.search(desc):
        return None
    d = desc.casefold()
    if "mi-temps / fin" in d or "mi-temps/fin" in d or style == "HALF_TIME_FULL_TIME":
        return "HALF_TIME_FULL_TIME"
    # « Plus / Moins » porte une barre qui n'est pas une combinaison de marchés.
    if "plus / moins" in d or "plus/moins" in d:
        if re.search(r"\bsets?\b|set\(s\)", d):
            return None if " - " in desc else "TOTAL_SETS"     # « Plus / Moins Set(s) 3,5 » : pas des points
        return "TEAM_TOTAL" if " - " in desc else "OVER_UNDER"
    if re.search(r"\bet\b", d) or ("/" in desc and "double chance" not in d):
        return None
    if "double chance" in d:
        return "DOUBLE_CHANCE"
    if "remboursé si nul" in d or "rembourse si nul" in d:
        return "DRAW_NO_BET"
    # « Les 2 équipes marqueront » (ancien libellé) ou « Les 2 équipes marquent » (depuis novembre 2026) ;
    # « marquent au moins 2 buts » est un autre marché.
    if (("marqueront" in d or re.search(r"\bmarquent\b", d)) and "au moins" not in d
            and ("2 équipes" in d or "deux équipes" in d or "2 equipes" in d)):
        return "BOTH_TEAMS_TO_SCORE"
    if "score exact" in d or str(style).startswith("CORRECT_SCORE"):
        return "CORRECT_SCORE"
    if "handicap" in d:
        return "EUROPEAN_HANDICAP" if style == "WIN_DRAW_WIN_HANDICAP" else "ASIAN_HANDICAP"
    if re.fullmatch(r"(1\s*n\s*2|face à face|vainqueur)(\s.*)?", d):
        return "MATCH_RESULT"
    return None


def _issue(desc: str, home: str, away: str, canon: str) -> str | None:
    texte = (desc or "").strip()
    bas = texte.casefold()
    if canon == "DOUBLE_CHANCE":
        parts = [p.strip() for p in texte.split("/")]
        if len(parts) != 2:
            return None

        def cote_nom(nom: str) -> str | None:
            n = nom.casefold()
            if n in {"n", "nul", "x"}:
                return "N"
            if n == home.casefold():
                return "H"
            if n == away.casefold():
                return "A"
            return None

        return {("H", "N"): "HOME_DRAW", ("N", "A"): "DRAW_AWAY", ("H", "A"): "HOME_AWAY"}.get(
            (cote_nom(parts[0]), cote_nom(parts[1])))
    if canon in ("OVER_UNDER", "TEAM_TOTAL", "TOTAL_SETS"):
        if bas.startswith("plus"):
            return "OVER"
        if bas.startswith("moins"):
            return "UNDER"
        return None
    if canon == "BOTH_TEAMS_TO_SCORE":
        if bas in {"oui", "yes"}:
            return "YES"
        if bas in {"non", "no"}:
            return "NO"
        return None
    if canon == "CORRECT_SCORE":
        return "SCORE"
    if canon == "HALF_TIME_FULL_TIME":
        return "SCORE"
    if bas in {"n", "nul", "x", "match nul"} or re.match(r"^n\b", bas):
        return "DRAW"
    if bas == home.casefold() or bas.startswith(home.casefold() + " "):
        return "HOME"
    if bas == away.casefold() or bas.startswith(away.casefold() + " "):
        return "AWAY"
    return None


def _sans_equipes(texte: str, home: str, away: str) -> str:
    """Le texte sans les noms des équipes : « PHI 76ers 112,5 » ne doit pas donner la ligne 76."""
    for nom in sorted((home, away), key=len, reverse=True):
        if nom:
            texte = re.sub(re.escape(nom), " ", texte, flags=re.I)
    return texte


def _marche_joueur(cle: str, offre: dict) -> dict | None:
    desc = str(offre.get("desc") or "")
    if not est_titre_joueur(desc):
        return None
    issues = []
    for issue in offre.get("outcomes") or []:
        if not isinstance(issue, dict) or _cache(issue):
            continue
        cote = _cote(issue.get("price"))
        if cote is None:
            continue
        issues.append((str(issue.get("desc") or ""), cote))
    return depuis_titre_et_issues(cle, desc, issues)


def marche_depuis(cle: str, offre: dict, home: str, away: str) -> dict | None:
    if not isinstance(offre, dict):
        return None
    desc = str(offre.get("desc") or "")
    joueur = _marche_joueur(cle, offre)
    if joueur:
        return joueur
    style = str(offre.get("style") or "")
    canon = _canon(desc, style)
    if not canon:
        inconnus.noter("unibet-fr", desc)
        return None
    if canon == "TEAM_TOTAL":
        droite = desc.split(" - ", 1)[-1]
        if home.casefold() in droite.casefold():
            canon = "HOME_OVER_UNDER"
        elif away.casefold() in droite.casefold():
            canon = "AWAY_OVER_UNDER"
        else:
            return None
    periode = str(offre.get("period") or "")
    libelle = desc if not periode or periode.casefold() in desc.casefold() else f"{desc} - {periode}"
    ligne_marche = _crochet(desc)
    if ligne_marche is None and canon in ("OVER_UNDER", "TOTAL_SETS", "HOME_OVER_UNDER", "AWAY_OVER_UNDER"):
        ligne_marche = _nombre(_sans_equipes(desc, home, away))
    selections = []
    for issue in offre.get("outcomes") or []:
        if not isinstance(issue, dict) or _cache(issue):
            continue
        cote = _cote(issue.get("price"))
        if cote is None:
            continue
        nom = str(issue.get("desc") or "")
        code = _issue(nom, home, away, "TEAM_TOTAL" if canon in ("HOME_OVER_UNDER", "AWAY_OVER_UNDER") else canon)
        if canon == "HALF_TIME_FULL_TIME":
            nom = nom.replace(" - ", "/")
        if not code:
            continue
        sel = {"canonicalOutcome": code, "rawName": nom, "odds": cote}
        ligne = _crochet(nom)
        if ligne is None and canon in ("OVER_UNDER", "TOTAL_SETS", "HOME_OVER_UNDER", "AWAY_OVER_UNDER"):
            ligne = ligne_marche if ligne_marche is not None else _nombre(_sans_equipes(nom, home, away))
        if canon in ("ASIAN_HANDICAP", "EUROPEAN_HANDICAP", "OVER_UNDER", "TOTAL_SETS", "HOME_OVER_UNDER",
                     "AWAY_OVER_UNDER"):
            if ligne is None:
                continue
            sel["line"] = ligne
        selections.append(sel)
    if len(selections) < 2:
        return None
    return {
        "marketId": cle,
        "canonicalMarket": canon,
        "rawName": libelle,
        "period": "FULL_TIME",
        "selections": selections,
    }


def _integrer(sac: dict, items: dict, sport: str) -> list[str]:
    vus = []
    for cle, val in items.items():
        if not isinstance(cle, str) or not isinstance(val, dict):
            continue
        if cle.startswith("e"):
            if not _match(val):
                continue
            sac["events"].setdefault(cle, {
                "home": val.get("a"), "away": val.get("b"), "league": val.get("pdesc"),
                "start": val.get("start"), "sport": sport, "markets": {},
                "chemin": chemin_match(cle[1:], val),
            })
            vus.append(cle)
        elif cle.startswith("m"):
            sac["markets"][cle] = val
        elif cle.startswith("o"):
            sac["outcomes"].setdefault(val.get("parent"), []).append(val)
    return vus


def chemin_match(ident: str, event: dict) -> str | None:
    """Chemin de la page du match sur unibet.fr, ``/paris-<sport>/<pays>/<compétition>/<id>/<équipes>``.

    Vérifié le 25/10/2026 sur 255 liens de matchs du site (10 sports) : chaque segment est le nom de
    ``path`` (Sport, Category, League) et de ``desc`` passé en minuscules, sans accents, tirets ailleurs.
    Sport, pays et compétition doivent être exacts (sinon page introuvable) ; les équipes sont du décor."""
    path = event.get("path") if isinstance(event.get("path"), dict) else {}
    morceaux = [slug(path.get("Sport")), slug(path.get("Category")), slug(path.get("League"))]
    if not all(morceaux) or not str(ident).isdigit():
        return None
    return f"/paris-{morceaux[0]}/{morceaux[1]}/{morceaux[2]}/{ident}/{slug(event.get('desc')) or 'match'}"


def _attacher(sac: dict) -> None:
    for mid, offre in sac["markets"].items():
        event = sac["events"].get(offre.get("parent"))
        if not event:
            continue
        event["markets"][mid] = {**offre, "outcomes": sac["outcomes"].get(mid, [])}


def _page_lointaine(sac: dict, vus: list[str], horizon: datetime) -> bool:
    """Vrai si les nouveaux matchs de la page commencent tous après l'horizon."""
    debuts = []
    for cle in vus:
        ev = sac["events"].get(cle) or {}
        debut = _debut(ev.get("start"))
        if debut is not None:
            debuts.append(debut)
    return bool(debuts) and min(debuts) > horizon


def _filtres(sport: str, heures: float) -> list[tuple]:
    """Période principale seulement quand l'horizon est court (rafraîchissement proche)."""
    paires = list(MARCHES.get(sport, ((None, None),)))
    if heures > _HORIZON_COURT:
        return paires
    vus: set = set()
    court = []
    for type_id, periode in paires:
        if type_id in vus:
            continue
        vus.add(type_id)
        court.append((type_id, periode))
    return court


def _pages(heures: float) -> int:
    return _PAGES_COURT if heures <= _HORIZON_COURT else _PAGES_MAX


def _radar_par_sport(radar) -> dict[str, list]:
    out: dict[str, list] = {}
    for item in radar or []:
        if not isinstance(item, dict):
            continue
        sport, dom, ext, debut = (item.get("sport"), item.get("domicile"),
                                   item.get("exterieur"), item.get("debut"))
        if sport and dom and ext and debut:
            out.setdefault(sport, []).append(item)
    return out


def _correspond(event: dict, candidats: list) -> bool:
    debut = _debut(event.get("start"))
    if debut is None:
        return False
    home, away = str(event.get("home") or ""), str(event.get("away") or "")
    for item in candidats:
        autre = _heure(item.get("debut"))
        if autre is None or abs((debut - autre).total_seconds()) > 90 * 60:
            continue
        direct = min(ressemblance(home, item.get("domicile")), ressemblance(away, item.get("exterieur")))
        inverse = min(ressemblance(home, item.get("exterieur")), ressemblance(away, item.get("domicile")))
        if max(direct, inverse) >= 0.85:
            return True
    return False


def _id_suivant(doc: dict) -> str | None:
    """Identifiant de la page suivante. ``pageIndex`` est ignoré par l'API."""
    valeur = doc.get("nextEventId") if isinstance(doc, dict) else None
    if isinstance(valeur, bool) or valeur is None:
        return None
    if isinstance(valeur, int):
        return str(valeur)
    texte = str(valeur).strip()
    if texte[:1] in "eE" and texte[1:].isdigit():
        return texte[1:]
    return texte if texte.isdigit() else None


def _coupe(echeance) -> bool:
    """Vrai si l'échéance empêche un appel : finie, ou trop proche pour en lancer un (``Client._delai``). Le 20/11,
    les appels refusés à moins de 3 s de la fin passaient pour des filtres lus : 17 marchés foot jamais relus."""
    if echeance is None:
        return False
    if not echeance.ok():
        return True
    reste = echeance.reste() if hasattr(echeance, "reste") else None
    return reste is not None and reste < _MARGE_S


def _lire_filtre(client: Client, noeud: int, sport: str, sac: dict,
                 type_id, periode, horizon: datetime | None = None, echeance=None,
                 pages_max: int = _PAGES_MAX, session=None, espacer=None,
                 verrou_sac: threading.Lock | None = None) -> bool:
    """Lit un filtre page après page. Faux si l'échéance l'a coupé avant la fin (à relire au cycle suivant)."""
    params = dict(PARAMS)
    if type_id is not None:
        params["marketTypeId"] = str(type_id)
    if periode is not None:
        params["periodId"] = str(periode)
    connus: set[str] = set()
    suivant: str | None = None
    for page in range(max(1, pages_max)):
        if echeance is not None and not echeance.ok():
            client._noter("budget")
            return False
        requete = dict(params)
        if suivant:
            requete["nextEventId"] = suivant
        doc = client.get(f"next/50/p{noeud}", requete, session=session, espacer=espacer)
        if not doc:
            return not _coupe(echeance)          # refus du serveur : filtre passé ; manque de temps : à relire
        items = doc.get("items") if isinstance(doc.get("items"), dict) else {}

        def integrer():
            vus = _integrer(sac, items, sport)
            loin = bool(horizon is not None and vus and _page_lointaine(sac, vus, horizon))
            return vus, loin

        if verrou_sac is not None:
            with verrou_sac:
                vus, loin = integrer()
                if not vus or all(v in connus for v in vus):
                    return True
                if loin:
                    return True
                connus.update(vus)
        else:
            vus, loin = integrer()
            if not vus or all(v in connus for v in vus):
                return True
            if loin:
                return True
            connus.update(vus)
        total = doc.get("numberOfEvents")
        if isinstance(total, int) and not isinstance(total, bool) and (page + 1) * 50 >= total:
            return True
        nxt = _id_suivant(doc)
        if not nxt or nxt == suivant:
            return True
        suivant = nxt
    return True                                  # plafond de pages atteint : filtre lu (jusqu'à son plafond)


def _avec_reserve(lignes, meta, reserve):
    if reserve is None:
        return list(lignes or []), meta
    bloc = reserve if isinstance(reserve, dict) else {}
    meta = dict(meta)
    if lignes is None:
        # Lecture ratée : toute la mémoire, que le cycle filtre (âge, matchs commencés : collecte.repli_reserve).
        lignes = list(bloc.get("lignes") or [])
        meta["repli_brut"] = True
    meta["reserve"] = bloc
    meta["matchs"] = len({l.get("match_id") for l in lignes if isinstance(l, dict)})
    return lignes, meta


def _jeton_en_reserve(bloc: dict, maintenant: datetime) -> tuple[str | None, dict[str, int]]:
    """Jeton X-LVS-HSToken et nœuds de sports gardés du cycle précédent s'ils ont moins de AGE_JETON_MAX_H heures."""
    jeton = bloc.get("jeton")
    noeuds_bruts = bloc.get("noeuds")
    moment = instant_utc(bloc.get("jeton_le"))
    if not isinstance(jeton, str) or not jeton.strip() or not isinstance(noeuds_bruts, dict) or moment is None:
        return None, {}
    if not timedelta(0) <= maintenant - moment <= timedelta(hours=AGE_JETON_MAX_H):
        return None, {}
    noeuds = {k: v for k, v in noeuds_bruts.items()
              if k in SPORTS and isinstance(v, int) and not isinstance(v, bool)}
    return (jeton, noeuds) if noeuds else (None, {})


def collecter(sports: set[str] | None = None, heures: float = 36, session=None, page=None,
              pause: tuple[float, float] = (0.2, 0.4),
              maintenant: datetime | None = None, echeance=None,
              concurrence: int = 1, radar=None, reserve=None) -> tuple[list[dict], dict]:
    """Lignes déjà passées par ``pulsescore.traduire`` (bookmaker ``unibet-fr``).

    ``concurrence`` 1 (défaut des tests) enchaîne les filtres : le jeton renouvelé
    sert à l'appel suivant. Au-dessus, quelques travailleurs gardent chacun leur
    pause.     ``radar`` vide ou absent ne filtre pas. Sans réserve, un radar non vide ne lit
    que les sports et les matchs qui y figurent, et s'arrête après le marché principal
    si aucun match du sport n'est sur le radar.

    Avec une réserve (le cycle), le radar ne retire pas de match : chaque sport est
    suivi par ``nextEventId`` jusqu'à l'horizon, sur le marché principal à chaque cycle,
    et sur une tranche tournante des autres marchés (``_SECONDAIRES_PAR_CYCLE`` filtres).
    La comparaison reçoit l'union avec le cache, fusionnée marché par marché. Le jeton
    ``X-LVS-HSToken`` renouvelé par ``/lvs-api`` et les nœuds de sports y sont gardés d'un
    cycle à l'autre pour éviter de relire les pages HTML protégées par DataDome.
    """
    maintenant = maintenant or datetime.now(timezone.utc)
    if echeance is None:
        echeance = _echeance
    bloc = reserve if isinstance(reserve, dict) else {}
    if sports is not None and not (set(SPORTS.values()) & set(sports)):
        return _avec_reserve([], {"ok": True, "erreurs": [], "requetes": 0, "matchs": 0}, reserve)
    if echeance is not None:
        echeance = Reduite(echeance, MARGE_FIN_S)
    jeton_mem, noeuds_mem = _jeton_en_reserve(bloc, maintenant) if reserve is not None else (None, {})
    jeton_reutilise = bool(jeton_mem and noeuds_mem)
    client = Client(session, page, pause, echeance=echeance, jeton=jeton_mem, noeuds=noeuds_mem)
    if echeance is not None and not echeance.ok():
        client._noter("budget")
        return _avec_reserve(None, {"ok": False, "erreurs": list(client.erreurs),
                                    "requetes": 0, "matchs": 0}, reserve)
    if not jeton_reutilise:
        client._renouvele_html = True
        if not client.ouvrir():
            return _avec_reserve(None, {"ok": False, "erreurs": list(client.erreurs),
                                        "requetes": client.requetes, "matchs": 0}, reserve)
    sac = {"events": {}, "markets": {}, "outcomes": {}}
    heures_lecture = float(heures)
    horizon = maintenant + timedelta(hours=heures_lecture)
    radar_idx = _radar_par_sport(radar)
    # La réserve sert la couverture : le radar Pinnacle laisserait dehors
    # les matchs que PulseScore compare quand même.
    filtre_radar = bool(radar_idx) and reserve is None
    pages_max = _PAGES_MAX if reserve is not None else _pages(heures_lecture)
    filtres_heures = heures_lecture
    verrou_sac = threading.Lock()
    largeur = max(1, int(concurrence or 1))

    def pause_locale():
        etat = {"premier": True}

        def espacer():
            if etat["premier"]:
                etat["premier"] = False
                return
            bas, haut = pause
            _pause(haut if bas == haut else random.uniform(bas, haut))

        return espacer

    lus: set = set()                # filtres lus jusqu'au bout : la rotation reprend au premier qui ne l'est pas

    def executer(taches: list[tuple], pages: int | None = None) -> None:
        if not taches:
            return
        plafond = pages_max if pages is None else min(pages_max, pages)
        if largeur == 1 or len(taches) == 1:
            for noeud, sport, type_id, periode in taches:
                if echeance is not None and not echeance.ok():
                    client._noter("budget")
                    return
                if _lire_filtre(client, noeud, sport, sac, type_id, periode, horizon, echeance,
                                plafond, session=session):
                    lus.add((sport, type_id, periode))
            return

        def un(tache):
            if echeance is not None and not echeance.ok():
                client._noter("budget")
                return
            noeud, sport, type_id, periode = tache
            if _lire_filtre(client, noeud, sport, sac, type_id, periode, horizon, echeance,
                            plafond, session=requests.Session(), espacer=pause_locale(),
                            verrou_sac=verrou_sac):
                lus.add((sport, type_id, periode))

        with ThreadPoolExecutor(max_workers=min(largeur, len(taches))) as pool:
            list(pool.map(un, taches))

    candidats = []
    for code, interne in SPORTS.items():
        if echeance is not None and not echeance.ok():
            client._noter("budget")
            break
        if sports is not None and interne not in sports:
            continue
        if filtre_radar and interne not in radar_idx:
            continue
        noeud = client.noeuds.get(code)
        if noeud is None:
            continue
        candidats.append((interne, noeud))
    curseur_suivant, curseur_cle, rotation = None, None, None
    if reserve is not None:
        primaires, secondaires = [], []
        for interne, noeud in candidats:
            filtres = _filtres(interne, filtres_heures)
            if filtres:
                primaires.append((noeud, interne, filtres[0][0], filtres[0][1]))
                secondaires += [(noeud, interne, t, p) for t, p in filtres[1:]]
        executer(primaires)
        props = [(noeud, interne, t, p) for interne, noeud in candidats for t, p in PROPS.get(interne, ())]
        for noeud, sport, type_id, periode in props:
            if echeance is not None and not echeance.ok():
                client._noter("budget")
                break
            _lire_filtre(client, noeud, sport, sac, type_id, periode, horizon, echeance,
                         _PAGES_PROPS, session=session)
        # Le curseur désigne le prochain filtre par sa clé (sport, type, période), pas seulement par sa position :
        # un sport absent de l'accueil un cycle décale la liste, et une position seule sautait des filtres.
        cles = [(t[1], t[2], t[3]) for t in secondaires]
        depart = int(bloc.get("curseur") or 0)
        memo = bloc.get("curseur_cle")
        if isinstance(memo, list) and tuple(memo) in cles:
            depart = cles.index(tuple(memo))
        pris, curseur_suivant = tranche(secondaires, depart, _SECONDAIRES_PAR_CYCLE)
        avant = client.requetes
        executer(pris, _PAGES_SECONDAIRES)
        requetes_secondaires = client.requetes - avant
        # Budget épuisé au milieu de la tranche (constaté le 20/11 : un cycle sur quatre à 71 s, « budget ») :
        # les filtres non lancés passent en tête du cycle suivant au lieu d'attendre un tour complet (~19 min),
        # pendant lequel leurs cotes sortaient de la fenêtre de 15 min et les marchés disparaissaient.
        # Un filtre « lancé » puis coupé par l'échéance sans finir ne compte pas (20/11, 13 h : 55 = 28 + 27, la
        # même fin de tranche était coupée à chaque tour et 12 marchés foot n'étaient plus jamais relus). Au moins
        # un pas par cycle : un filtre trop long pour le temps restant ne bloque pas le tour.
        lances = max(1, next((k for k, t in enumerate(pris) if (t[1], t[2], t[3]) not in lus), len(pris))) if pris else 0
        if secondaires:
            curseur_suivant = (depart + lances) % len(secondaires)
            curseur_cle = list(cles[curseur_suivant])
        rotation = {"secondaires": len(secondaires), "depart": depart, "lances": lances, "props": len(props),
                    "requetes": requetes_secondaires}
    elif filtre_radar:
        primaires = []
        for interne, noeud in candidats:
            filtres = _filtres(interne, filtres_heures)
            if filtres:
                primaires.append((noeud, interne, filtres[0][0], filtres[0][1]))
        executer(primaires)
        suite = []
        for interne, noeud in candidats:
            if any(_correspond(ev, radar_idx.get(interne, []))
                   for ev in sac["events"].values() if ev.get("sport") == interne):
                for type_id, periode in _filtres(interne, filtres_heures)[1:]:
                    suite.append((noeud, interne, type_id, periode))
        executer(suite)
    else:
        tout = []
        for interne, noeud in candidats:
            for type_id, periode in _filtres(interne, filtres_heures):
                tout.append((noeud, interne, type_id, periode))
            for type_id, periode in PROPS.get(interne, ()):
                tout.append((noeud, interne, type_id, periode))
        executer(tout)
    _attacher(sac)
    moment = maintenant.isoformat(timespec="seconds")
    lignes: list[dict] = []
    matchs = 0
    horizon = maintenant + timedelta(hours=heures)
    for cle, event in sac["events"].items():
        debut = _debut(event.get("start"))
        if not debut or not (maintenant < debut <= horizon):
            continue
        if filtre_radar and not _correspond(event, radar_idx.get(event.get("sport"), [])):
            continue
        marches = []
        home, away = str(event["home"]), str(event["away"])
        for mid, offre in event["markets"].items():
            marche = marche_depuis(mid, offre, home, away)
            if marche:
                marches.append(marche)
        if not marches:
            continue
        matchs += 1
        ev = {
            "eventId": cle[1:],
            "home": home,
            "away": away,
            "league": event.get("league"),
            "startTime": debut.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "markets": marches,
            "slug": event.get("chemin"),
        }
        lignes += traduire(ev, "unibet-fr", event["sport"], moment)
    meta = {"ok": not client.erreurs or bool(lignes), "erreurs": list(client.erreurs),
            "requetes": client.requetes, "matchs": matchs}
    if reserve is None:
        return lignes, meta
    if not client.jeton and not lignes:
        # Jeton en réserve rejeté et réouverture HTML en échec : on oublie le jeton périmé et on passe en repli.
        sans_jeton = {k: v for k, v in bloc.items() if k not in ("jeton", "jeton_le")}
        return _avec_reserve(None, {**meta, "ok": False}, sans_jeton)
    fusion = fusionner_marches(bloc.get("lignes") or [], lignes, maintenant, heures)
    meta["ok"] = not client.erreurs or bool(fusion)
    meta["matchs"] = len({l.get("match_id") for l in fusion})
    reserve_suivante = {"curseur": curseur_suivant, "curseur_cle": curseur_cle, "lignes": fusion}
    if client.jeton and client.noeuds:
        reserve_suivante["jeton"] = client.jeton
        reserve_suivante["noeuds"] = dict(client.noeuds)
        reserve_suivante["jeton_le"] = moment
    meta["reserve"] = reserve_suivante
    meta["jeton_reutilise"] = jeton_reutilise
    if rotation:
        meta["rotation"] = rotation             # journal du cycle : vitesse réelle du tour des marchés secondaires
    return fusion, meta


