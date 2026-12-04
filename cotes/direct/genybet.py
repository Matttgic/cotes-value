"""Cotes Genybet.fr (sport.genybet.fr) lues dans l'état Nuxt via le relais Paris (france-relais).

Genybet tourne sur la même plateforme SportNCo que NetBet : on réutilise directement le décodeur Nuxt
de ``cotes/direct/netbet.py`` (``etat_nuxt``, ``evenements_de``, ``_liens``) et la traduction
``pulsescore.traduire`` (bookmaker ``genybet`` -> « Genybet »).

Comme Genybet refuse les IP hors France (HTTP 403 depuis le serveur Contabo US), chaque lecture passe par
la fonction Supabase ``france-relais`` (Paris, ``eu-west-3``), configurée par ``FRANCE_RELAIS_URL`` et
``FRANCE_RELAIS_SECRET``. Sans relais configuré ou si ``SOURCE_GENYBET=off``, le lecteur se désactive
proprement sans erreur.

Statut : **observation seule** (`simulation.BOOKMAKERS_SEULEMENT_OBSERVES`), lu sur les cycles complets
toutes les 5 minutes (sauté sur les cycles rapides) afin de mesurer sa CLV Pinnacle avant tout jeu réel.
"""
from __future__ import annotations

import os
import random
import time
from datetime import datetime, timedelta, timezone

from cotes.direct import netbet
from cotes.direct.horizon import fusionner
from cotes.pulsescore import traduire
from cotes.temps import instant as _instant

ACCUEIL = "https://sport.genybet.fr"
PAGES = dict(netbet.PAGES)
MODES = ("direct", "off")
REGION_RELAIS_DEFAUT = "eu-west-3"
AGE_RESERVE_MIN = netbet.AGE_RESERVE_MIN
_MARGE_S = 6.0
_echeance = None


def relais(environ=None) -> tuple[str, str, str] | None:
    """Configuration du relais Paris (url, secret, region) ; None si absente ou invalide."""
    env = os.environ if environ is None else environ
    url = str(env.get("FRANCE_RELAIS_URL", "") or "").strip()
    secret = str(env.get("FRANCE_RELAIS_SECRET", "") or "").strip()
    if not url or not secret or not url.startswith("https://"):
        return None
    region = str(env.get("FRANCE_RELAIS_REGION", REGION_RELAIS_DEFAUT) or REGION_RELAIS_DEFAUT).strip()
    return url, secret, region or REGION_RELAIS_DEFAUT


def mode_source(environ=None) -> str:
    """``direct`` si ``SOURCE_GENYBET`` n'est pas ``off`` et que ``france-relais`` est configuré ; ``off`` sinon."""
    env = os.environ if environ is None else environ
    valeur = str(env.get("SOURCE_GENYBET", "direct") or "direct").strip().lower()
    if valeur == "off":
        return "off"
    if relais(env) is None:
        return "off"
    return "direct"


def mode(environ=None) -> str:
    """Même nom que les autres lecteurs (cotes/sources/registre.py)."""
    return mode_source(environ)


def _pause(secondes: float) -> None:
    if secondes > 0:
        time.sleep(secondes)


class Client:
    """Lit les pages HTML Genybet via le relais Supabase Paris ; ne journalise jamais ni l'URL ni le secret."""

    def __init__(self, cfg_relais: tuple[str, str, str], session=None,
                 pause: tuple[float, float] = (0.15, 0.30), echeance=None):
        self.cfg_relais = cfg_relais
        self.session = session
        self.pause = pause
        self.echeance = echeance
        self.requetes = 0
        self.erreurs: list[str] = []
        self._premier = True

    def _noter(self, msg: str) -> None:
        if msg not in self.erreurs and len(self.erreurs) < 10:
            self.erreurs.append(msg)

    def _delai(self) -> float | None:
        if self.echeance is None:
            return 20.0
        reste = self.echeance.reste()
        if reste is None:
            return 20.0
        if reste < _MARGE_S or not self.echeance.ok():
            self._noter("budget")
            return None
        return min(20.0, max(1.0, reste - 1.0))

    def lire(self, chemin: str) -> str | None:
        delai = self._delai()
        if delai is None:
            return None
        if self._premier:
            self._premier = False
        else:
            bas, haut = self.pause
            _pause(haut if bas == haut else random.uniform(bas, haut))
            if self._delai() is None:
                return None
        self.requetes += 1
        relais_url, secret, region = self.cfg_relais
        cible = chemin if chemin.startswith("http") else ACCUEIL + chemin
        try:
            if self.session is None:
                import requests
                self.session = requests.Session()
            r = self.session.post(
                relais_url,
                json={"methode": "GET", "url": cible},
                headers={"x-secret": secret, "x-region": region, "Accept": "application/json"},
                timeout=delai,
            )
        except Exception:  # noqa: BLE001 - ne jamais exposer URL/secret dans une trace
            self._noter("réseau relais")
            return None
        code = getattr(r, "status_code", None)
        if code != 200:
            self._noter(f"relais HTTP {code}")
            return None
        try:
            doc = r.json()
        except Exception:  # noqa: BLE001
            self._noter("relais JSON illisible")
            return None
        if not isinstance(doc, dict):
            self._noter("relais invalide")
            return None
        if doc.get("erreur"):
            self._noter(f"relais : {str(doc['erreur'])[:60]}")
            return None
        statut = doc.get("status")
        if statut == 429:
            self._noter("HTTP 429")
            return None
        if statut != 200:
            self._noter(f"HTTP {statut}")
            return None
        corps = doc.get("corps")
        return corps if isinstance(corps, str) else ""


def _traduire(bruts: list[dict], maintenant: datetime, heures: float) -> tuple[list[dict], int]:
    """(lignes PulseScore des événements à venir dans l'horizon, nombre de matchs) sous bookmaker ``genybet``."""
    horizon = maintenant + timedelta(hours=heures)
    moment = maintenant.isoformat(timespec="seconds")
    lignes: list[dict] = []
    matchs = 0
    vus = set()
    for event in bruts:
        if event["eventId"] in vus:
            continue
        debut = netbet._heure(event.get("start"))
        if not debut or not (maintenant < debut <= horizon):
            continue
        vus.add(event["eventId"])
        matchs += 1
        ev = {
            "eventId": event["eventId"],
            "home": event["home"],
            "away": event["away"],
            "league": event.get("league"),
            "startTime": debut.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "markets": event["markets"],
        }
        lignes += traduire(ev, "genybet", event["sport"], moment)
    return lignes, matchs


def _collecter_rotation(client: Client, voulu: list[str], heures: float, maintenant: datetime,
                        reserve: dict) -> tuple[list[dict], dict]:
    """Même lecture tournante que NetBet : pages les plus anciennement lues d'abord, jusqu'au budget."""
    moment = maintenant.isoformat(timespec="seconds")
    pages = {u: v for u, v in (reserve.get("pages") or {}).items() if isinstance(v, dict)} \
        if isinstance(reserve.get("pages"), dict) else {}
    liens = {s: [u for u in v if isinstance(u, str)] for s, v in (reserve.get("liens") or {}).items()
             if isinstance(v, list)} if isinstance(reserve.get("liens"), dict) else {}
    ordre_sport = {s: i for i, s in enumerate(voulu)}
    candidats: dict[str, str] = {}
    rang: dict[str, tuple[int, int]] = {}

    def ajouter(url: str, sport: str, position: int) -> None:
        if url not in candidats:
            candidats[url] = sport
            rang[url] = (position, ordre_sport[sport])

    for sport in voulu:
        ajouter(PAGES[sport], sport, -1)
    for sport in voulu:
        for i, url in enumerate(liens.get(sport, [])):
            ajouter(url, sport, i)
    jamais = datetime.min.replace(tzinfo=timezone.utc)

    def cle(url: str):
        return (_instant((pages.get(url) or {}).get("lu")) or jamais, rang[url])

    tentes: set[str] = set()
    bruts: list[dict] = []
    lues = 0
    while True:
        restants = [u for u in candidats if u not in tentes]
        if not restants:
            break
        url = min(restants, key=cle)
        html = client.lire(url)
        if html is None and any(e in client.erreurs for e in ("budget", "HTTP 429", "relais HTTP 401", "relais HTTP 404")):
            break
        tentes.add(url)
        sport = candidats[url]
        pages[url] = {"sport": sport, "lu": moment}
        etat = netbet.etat_nuxt(html) if html is not None else None
        if html is not None and etat is None:
            client._noter("état illisible")
        if etat is None:
            continue
        lues += 1
        bruts.extend(netbet.evenements_de(etat, sport))
        if url == PAGES[sport]:
            nouveaux = netbet._liens(etat)
            for ancien in set(liens.get(sport, [])) - set(nouveaux):
                pages.pop(ancien, None)
                if ancien not in tentes:
                    candidats.pop(ancien, None)
            liens[sport] = nouveaux
            for i, u in enumerate(nouveaux):
                ajouter(u, sport, i)
    lignes, _ = _traduire(bruts, maintenant, heures)
    memoire = [l for l in reserve.get("lignes") or [] if isinstance(l, dict) and l.get("sport") in ordre_sport]
    fusion = fusionner(memoire, lignes, maintenant, heures, age_max_h=AGE_RESERVE_MIN / 60)
    connues = set(PAGES.values()) | {u for urls in liens.values() for u in urls}
    erreurs = [e for e in client.erreurs if e != "budget" or not lues]
    return fusion, {
        "ok": not erreurs or bool(fusion),
        "erreurs": erreurs,
        "arret_budget": "budget" in client.erreurs,
        "requetes": client.requetes,
        "matchs": len({l.get("match_id") for l in fusion}),
        "pages": {"lues": lues, "a_lire": len(candidats)},
        "reserve": {"pages": {u: v for u, v in pages.items() if u in connues}, "liens": liens, "lignes": fusion},
    }


def collecter(sports: set[str] | None = None, heures: float = 36, session=None,
              pause: tuple[float, float] = (0.15, 0.30),
              maintenant: datetime | None = None, echeance=None, reserve=None,
              relais_cfg: tuple[str, str, str] | None = None) -> tuple[list[dict], dict]:
    """Lignes déjà passées par ``pulsescore.traduire`` (bookmaker ``genybet``)."""
    maintenant = maintenant or datetime.now(timezone.utc)
    if echeance is None:
        echeance = _echeance
    cfg = relais_cfg if relais_cfg is not None else relais()
    if cfg is None:
        return [], {"ok": True, "erreurs": [], "requetes": 0, "matchs": 0, "desactive": True}
    voulu = [s for s in PAGES if sports is None or s in sports]
    if not voulu:
        return [], {"ok": True, "erreurs": [], "requetes": 0, "matchs": 0}
    client = Client(cfg, session=session, pause=pause, echeance=echeance)
    if echeance is not None and not echeance.ok():
        client._noter("budget")
        return [], {"ok": False, "erreurs": list(client.erreurs), "requetes": 0, "matchs": 0}
    if reserve is not None:
        return _collecter_rotation(client, voulu, heures, maintenant, reserve if isinstance(reserve, dict) else {})
    bruts: list[dict] = []
    for sport in voulu:
        if echeance is not None and not echeance.ok():
            client._noter("budget")
            break
        html = client.lire(PAGES[sport])
        if html is None:
            if any(e in client.erreurs for e in ("HTTP 429", "relais HTTP 401", "relais HTTP 404")):
                break
            continue
        etat = netbet.etat_nuxt(html)
        if etat is None:
            client._noter("état illisible")
            continue
        bruts.extend(netbet.evenements_de(etat, sport))
    lignes, matchs = _traduire(bruts, maintenant, heures)
    return lignes, {
        "ok": not client.erreurs or bool(lignes),
        "erreurs": list(client.erreurs),
        "requetes": client.requetes,
        "matchs": matchs,
    }


def controle_prix(genybet: list[dict], references: list[dict], plafond: int = netbet.ECHANTILLON) -> dict:
    """Quelques 1N2 football comparés à PMU et Pinnacle (même contrôle que NetBet)."""
    return netbet.controle_prix(genybet, references, plafond=plafond)
