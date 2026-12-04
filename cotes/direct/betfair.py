"""Cotes Betfair Exchange, API du site lues sans compte (clé publique ``_ak`` du site, pas de session).

Trois appels, relevés le 08/11/2026 depuis une IP finlandaise (l'Allemagne, la France et les États-Unis reçoivent
« Restricted ») ; le serveur en direct étant aux États-Unis (Contabo), il les lit par le relais Supabase en Irlande
(``BETFAIR_RELAIS_URL``, docs/serveur-direct.md) :

1. ``POST scan-inbf.betfair.com/www/sports/navigation/facet/v1/search`` : matchs à venir (Match Odds), du premier
   qui commence au suivant. Pas encore vérifié (POST impossible depuis l'outil de relevé) : la sonde
   ``scripts/sonde_betfair.py`` le teste sur le serveur ;
2. ``GET ero.betfair.com/…/readonly/v1/byevent`` (``MARKET_DESCRIPTION``) : catalogue des marchés de ces matchs,
   sans prix (le filtre par type de marché est ignoré : tout revient, on trie ici). Gardé ``CATALOGUE_S`` ;
3. ``GET ero.betfair.com/…/readonly/v1/bymarket`` : meilleurs back et lay et leur montant, jusqu'à 100 marchés par
   appel (vérifié). ``isMarketDataDelayed`` vaut ``true`` sans compte : les prix peuvent avoir quelques secondes de
   retard, aucune heure de mise à jour n'est fournie (pas de ``maj_source``).

Le milieu back/lay est la cote juste (``reference_echange``), comme Matchbook et Smarkets : source « Betfair ».

``SOURCE_BETFAIR`` : ``direct``, ``shadow`` (lu, rien n'est comparé) ou ``off``. Sans valeur : ``direct`` sur le
serveur (``SERVEUR_DIRECT=oui``) ou si le relais est configuré, ``off`` ailleurs (GitHub Actions sort par les
États-Unis, refusés). Un 403 ou un 429 coupe la lecture ; un 401 ou 400 fait relire la clé dans la page de l'Exchange,
une fois.

Relais (2/12/2026) : le serveur est aux États-Unis (refusés). ``BETFAIR_RELAIS_URL`` et ``BETFAIR_RELAIS_SECRET``
font passer chaque appel par la fonction Supabase ``betfair-relais`` (supabase/functions/betfair-relais), exécutée
dans la région ``BETFAIR_RELAIS_REGION`` (``eu-west-1``, Irlande, par défaut) : elle renvoie le statut et le corps de
Betfair tels quels. Un refus du relais lui-même (secret faux, fonction absente) est noté « relais HTTP n ».
"""
from __future__ import annotations

import os
import random
import re
import time
from datetime import datetime, timedelta, timezone

from cotes import inconnus, memoire
from cotes.temps import instant_utc

NOM_SOURCE = "Betfair"
REGION_RELAIS = "eu-west-1"          # Irlande : Betfair y est agréé ; Stockholm (eu-north-1) en second choix
AK_CONNUE = "nzIFcwyWhrlwYMrh"
PAGE = "https://www.betfair.com/exchange/plus/"
RECHERCHE = "https://scan-inbf.betfair.com/www/sports/navigation/facet/v1/search"
LECTURE = "https://ero.betfair.com/www/sports/exchange/readonly/v1"
TYPES_PRIX = "MARKET_STATE,MARKET_DESCRIPTION,EVENT,RUNNER_DESCRIPTION,RUNNER_STATE,RUNNER_EXCHANGE_PRICES_BEST"
# Ordre = priorité de lecture des prix. Basket, hockey et volley ajoutés le 02/12/2026 (2e, 3e et 4e sports des
# paris pris, devant le tennis) : leur « Match Odds », puis (basket) handicaps et totaux de points.
SPORTS = {1: "football", 7522: "basket", 7524: "hockey", 998917: "volley", 2: "tennis"}
AUTRES_SPORTS = ("basket", "hockey", "volley")
MODES = ("off", "shadow", "direct")
CATALOGUE_S = 600                # catalogue d'un sport relu au plus tôt après 10 min, un seul sport par cycle
CATALOGUE_GARDE_MAX_S = 3600     # au-delà, un catalogue gardé sur disque est jeté
MATCHS_MAX = 200                 # par sport, du premier qui commence au suivant
EVENEMENTS_PAR_APPEL = 10        # catalogue : ~50 marchés par match de football
MARCHES_PAR_APPEL = 40           # prix : 100 refusés le 2/12/2026 (« TOO_MUCH_DATA ») ; divisé par deux à chaque refus
MARCHES_PAR_APPEL_MIN = 5
MARGE_S = 8                      # plus de nouvel appel sous 8 s du budget : les cotes déjà lues sont rendues
# Appels au relais par cycle, catalogue compris (avant le 02/12/2026 : ~40 de catalogue à chaque cycle, plus 30 de
# prix par sport, 72 au total). Le catalogue, gardé sur disque, n'est relu que toutes les 10 min : les autres cycles
# ont 60 appels de prix ; ~45 s au plus à ~0,7 s l'appel, sous le budget de 70 s.
APPELS_MAX = 60
MEMOIRE_CATALOGUE = "betfair_catalogue"
ENTETES = {"Accept": "application/json, text/plain, */*", "Origin": "https://www.betfair.com", "Referer": PAGE}
_MOTIFS_AK = (re.compile(r"""["']?appKey["']?\s*[:=]\s*["']([A-Za-z0-9]{16})["']"""),
              re.compile(r"""[?&]_ak=([A-Za-z0-9]{16})"""))
_echeance = None
_catalogue: dict = {}

# type Betfair -> (marché interne, période, ligne fixe) ; les lignes des marchés asiatiques sont lues par issue
FOOTBALL = {
    "MATCH_ODDS": ("RESULTAT_1N2", "MATCH", None),
    "HALF_TIME": ("RESULTAT_1N2", "MT1", None),
    "DRAW_NO_BET": ("DRAW_NO_BET", "MATCH", None),
    # pas DOUBLE_CHANCE : reference_echange la recalcule depuis le 1N2 et jette celle du marché
    "BOTH_TEAMS_TO_SCORE": ("BOTH_TEAMS_TO_SCORE", "MATCH", None),
    "CORRECT_SCORE": ("CORRECT_SCORE", "MATCH", None),
    "HALF_TIME_FULL_TIME": ("HALF_TIME_FULL_TIME", "MATCH", None),
    "ASIAN_HANDICAP": ("HANDICAP", "MATCH", None),
    "ALT_TOTAL_GOALS": ("TOTAL", "MATCH", None),
    # Combinés (02/12/2026) : « Match Odds and Over/Under 2.5 / 3.5 Goals », « Match Odds and Both Teams To Score ».
    # Issues « Arsenal/Over 2.5 Goals », « The Draw/Yes » : équipe ou nul, puis plus/moins ou oui/non.
    "MATCH_ODDS_AND_OU_25": ("RESULTAT_TOTAL", "MATCH", 2.5),
    "MATCH_ODDS_AND_OU_35": ("RESULTAT_TOTAL", "MATCH", 3.5),
    "MATCH_ODDS_AND_BTTS": ("RESULTAT_BTTS", "MATCH", None),
}
_TOTAUX = (  # OVER_UNDER_25 -> 2.5 ; FIRST_HALF_GOALS_15 -> 1.5 en 1re mi-temps ; TEAM_A_OVER_UNDER_05 -> domicile
    (re.compile(r"^OVER_UNDER_(\d)5$"), "TOTAL", "MATCH"),
    (re.compile(r"^FIRST_HALF_GOALS_(\d)5$"), "TOTAL", "MT1"),
    (re.compile(r"^TEAM_A_OVER_UNDER_(\d)5$"), "TOTAL_DOM", "MATCH"),
    (re.compile(r"^TEAM_B_OVER_UNDER_(\d)5$"), "TOTAL_EXT", "MATCH"),
)
# « Set Betting » (02/12/2026) : score exact en sets, issues « 2 - 0 », « 1 - 2 »… (domicile en premier)
TENNIS = {"MATCH_ODDS": ("VAINQUEUR", "MATCH", None), "SET_BETTING": ("CORRECT_SCORE", "MATCH", None)}
# Basket (02/12/2026, noms relevés dans le catalogue) : « Handicap » et « Total Points », prolongation comprise comme
# chez Pinnacle ; une ligne par issue, lue dans le champ ``handicap`` (celle du domicile pour le handicap). Hockey et
# volley : rien d'autre que « Match Odds » relevé, rien d'ajouté à l'aveugle.
LIGNES_AUTRES = {"basket": {"HANDICAP": ("HANDICAP", "MATCH", None), "COMBINED_TOTAL": ("TOTAL", "MATCH", None)}}
# Prix lus en premier, pour tous les matchs du catalogue : le résultat (association des matchs) et les marchés que
# seules les bourses cotent (cotes/controle.py, MARCHES_BOURSES_SEULES). Le reste (totaux, handicaps, score exact…),
# que Pinnacle cote aussi, suit pour les matchs les plus proches, avec les appels restants (02/12/2026 : 70 matchs
# par cycle, les combinés des matchs plus lointains n'étaient jamais lus).
PRIORITAIRES = {"football": {"MATCH_ODDS", "MATCH_ODDS_AND_OU_25", "MATCH_ODDS_AND_OU_35", "MATCH_ODDS_AND_BTTS",
                             "HALF_TIME_FULL_TIME"},
                "tennis": {"MATCH_ODDS", "SET_BETTING"},
                **{sp: {"MATCH_ODDS"} for sp in AUTRES_SPORTS}}


def relais(environ=None) -> tuple[str, str, str] | None:
    """(URL, secret, région) du relais Supabase, ou None s'il n'est pas configuré (URL https et secret exigés)."""
    env = os.environ if environ is None else environ
    url, secret = env.get("BETFAIR_RELAIS_URL", "").strip(), env.get("BETFAIR_RELAIS_SECRET", "").strip()
    if not url.lower().startswith("https://") or not secret:
        return None
    return url, secret, env.get("BETFAIR_RELAIS_REGION", "").strip() or REGION_RELAIS


def mode(environ=None) -> str:
    env = os.environ if environ is None else environ
    sur_serveur = env.get("SERVEUR_DIRECT", "").strip().lower() == "oui"
    defaut = "direct" if sur_serveur or relais(env) else "off"
    valeur = env.get("SOURCE_BETFAIR", defaut).strip().lower()
    return valeur if valeur in MODES else defaut


def regle(type_marche: str, sport: str):
    """(marché interne, période, ligne) d'un type Betfair, ou None s'il n'est pas lu."""
    if sport == "tennis":
        return TENNIS.get(type_marche)
    if sport in AUTRES_SPORTS:
        # vainqueur, prolongation comprise ; « Match Odds » à trois issues (nul) : 1N2 du temps réglementaire,
        # reconnu à l'issue « The Draw » dans lignes_brutes
        if type_marche == "MATCH_ODDS":
            return "VAINQUEUR", "MATCH", None
        return LIGNES_AUTRES.get(sport, {}).get(type_marche)
    if type_marche in FOOTBALL:
        return FOOTBALL[type_marche]
    for motif, interne, periode in _TOTAUX:
        m = motif.match(type_marche or "")
        if m:
            return interne, periode, int(m.group(1)) + 0.5
    return None


def cles_ak(texte: str) -> list[str]:
    vues: list[str] = []
    for motif in _MOTIFS_AK:
        for cle in motif.findall(texte or ""):
            if cle not in vues:
                vues.append(cle)
    return vues


def _nombre(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


class _ReponseRelais:
    def __init__(self, status_code: int, text: str):
        self.status_code, self.text = status_code, text

    def json(self):
        import json
        return json.loads(self.text)


class SessionRelais:
    """Même interface que ``Session.request`` : l'appel part par la fonction Supabase, depuis sa région. La réponse
    porte le statut et le corps de Betfair ; un refus du relais devient « relais HTTP n » (``status_code`` 0)."""

    def __init__(self, url: str, secret: str, region: str, session=None):
        import requests
        self.url, self.secret, self.region = url, secret, region
        self.session = session or requests.Session()
        self.erreur: str | None = None

    def request(self, methode, url, params=None, json=None, timeout=30, headers=None):
        r = self.session.post(self.url, json={"methode": methode, "url": url, "params": params or {}, "corps": json},
                              headers={"x-secret": self.secret, "x-region": self.region,
                                       "Content-Type": "application/json"}, timeout=timeout)
        if r.status_code != 200:
            self.erreur = f"relais HTTP {r.status_code}"
            return _ReponseRelais(0, "")
        doc = r.json()
        if not isinstance(doc, dict) or not isinstance(doc.get("status"), int):
            self.erreur = "relais : réponse invalide"
            return _ReponseRelais(0, "")
        return _ReponseRelais(doc["status"], doc.get("corps") or "")


def _session(environ=None):
    conf = relais(environ)
    if conf:
        return SessionRelais(*conf)
    try:
        from curl_cffi.requests import Session
        return Session(impersonate="chrome")
    except ImportError:
        import requests
        return requests.Session()


class Client:
    """Appels espacés, sans compte. 403/429 : lecture coupée. 401/400 : clé relue une fois. Corps jamais journalisé."""

    def __init__(self, session=None, pause=(0.2, 0.5), echeance=None, ak=None):
        self.session = session or _session()
        self.pause, self.echeance = pause, echeance
        self.ak = ak or os.environ.get("BETFAIR_AK", "").strip() or AK_CONNUE
        self.requetes, self.erreurs, self.bloque, self._premier, self._cle_relue = 0, [], False, True, False
        self.trop = False                # dernier appel refusé pour « TOO_MUCH_DATA » : redemander moins de marchés

    def _noter(self, m):
        if m not in self.erreurs:
            self.erreurs.append(m)

    def _relire_cle(self) -> bool:
        if self._cle_relue:
            return False
        self._cle_relue = True
        try:
            r = self.session.request("GET", PAGE, timeout=20, headers={"Accept": "text/html"})
        except Exception:  # noqa: BLE001 - réseau : la clé actuelle reste
            return False
        trouvees = [c for c in cles_ak(r.text) if c != self.ak] if r.status_code == 200 else []
        if trouvees:
            self.ak = trouvees[0]
            return True
        return False

    def appel(self, methode: str, url: str, params: dict | None = None, json_corps=None):
        if self.bloque:
            return None
        self.trop = False
        dernier = "réseau"
        for essai in range(3):
            reste = self.echeance.reste() if self.echeance is not None else None
            if reste is not None and reste < MARGE_S:
                self.bloque = True                       # rendre ce qui est lu avant que le cycle abandonne la source
                self._noter("budget")
                return None
            if not self._premier:
                time.sleep(random.uniform(*self.pause))
            self._premier = False
            self.requetes += 1
            try:
                delai = 30 if reste is None else max(1.0, min(30.0, reste - MARGE_S / 2))
                r = self.session.request(methode, url, params={"_ak": self.ak, "alt": "json", **(params or {})},
                                         json=json_corps, timeout=delai, headers=ENTETES)
            except Exception:  # noqa: BLE001 - curl_cffi et requests n'ont pas les mêmes exceptions
                dernier = "réseau"
                time.sleep(0.5 * (essai + 1))
                continue
            if r.status_code in (403, 429):
                self.bloque = True                       # 403 : pays refusé ou Cloudflare ; 429 : quota
                self._noter(f"HTTP {r.status_code}")
                return None
            if r.status_code == 400 and "TOO_MUCH_DATA" in (r.text or ""):
                self.trop = True                         # trop de marchés à la fois : l'appelant redécoupe
                return None
            if r.status_code in (400, 401) and self._relire_cle():
                continue
            if r.status_code in (500, 502, 503, 504):
                dernier = f"HTTP {r.status_code}"
                time.sleep(0.5 * (essai + 1))
                continue
            if r.status_code != 200:
                erreur_relais = getattr(self.session, "erreur", None)
                if erreur_relais:
                    self.bloque = True                   # relais refusé (secret, fonction absente) : on n'insiste pas
                self._noter(erreur_relais or f"HTTP {r.status_code}")
                return None
            try:
                doc = r.json()
            except ValueError:
                self._noter("JSON invalide")
                return None
            return doc if isinstance(doc, dict) else None
        self._noter(dernier)
        return None


def corps_recherche(sport_id: int, nombre: int = MATCHS_MAX) -> dict:
    """Même requête que la page de l'Exchange : matchs avec un marché Match Odds, du premier qui commence au suivant."""
    return {
        "filter": {"marketBettingTypes": ["ODDS"], "productTypes": ["EXCHANGE"], "marketTypeCodes": ["MATCH_ODDS"],
                   "selectBy": "FIRST_TO_START", "contentGroup": {"language": "en", "regionCode": "UK"},
                   "turnInPlayEnabled": True, "maxResults": 0, "eventTypeIds": [sport_id]},
        "facets": [{"type": "EVENT", "skipValues": 0, "maxValues": nombre,
                    "next": {"type": "MARKET", "skipValues": 0, "maxValues": 1}}],
        "currencyCode": "EUR", "locale": "en_GB",
    }


_ID_EVENEMENT = re.compile(r"""['"]eventId['"]\s*:\s*['"]?(\d{6,10})""")


def evenements_trouves(doc) -> list[str]:
    """Identifiants des matchs d'une réponse de recherche, dans l'ordre : ``attachments.events``, sinon tout
    ``eventId`` du document (la forme exacte de la réponse n'a pas encore été vue)."""
    att = doc.get("attachments") if isinstance(doc, dict) else None
    evs = att.get("events") if isinstance(att, dict) else None
    if isinstance(evs, dict) and evs:
        return [str(v.get("eventId") or k) if isinstance(v, dict) else str(k) for k, v in evs.items()]
    return list(dict.fromkeys(_ID_EVENEMENT.findall(str(doc)))) if doc else []


def marches_du_catalogue(doc, sport: str, maintenant: datetime, heures: float) -> list[dict]:
    """Réponse ``byevent`` -> marchés lus (id, début), matchs pas encore commencés dans l'horizon."""
    horizon = maintenant + timedelta(hours=heures)
    out = []
    for et in (doc or {}).get("eventTypes") or []:
        for noeud in et.get("eventNodes") or []:
            for m in noeud.get("marketNodes") or []:
                d = m.get("description") or {}
                debut = instant_utc(d.get("marketTime"))
                if sport in AUTRES_SPORTS and not regle(d.get("marketType"), sport):
                    # types pas encore lus (totaux, handicaps…) : relevés pour les ajouter d'après les vrais noms
                    inconnus.noter("betfair", f"{sport} | {d.get('marketType')} | {d.get('marketName')}")
                if regle(d.get("marketType"), sport) and debut and maintenant < debut <= horizon:
                    prio = 0 if d.get("marketType") in PRIORITAIRES.get(sport, ()) else 1
                    out.append({"id": str(m.get("marketId")), "debut": debut, "sport": sport, "prio": prio})
    return out


def _equipes(nom: str):
    """« Domicile v Extérieur » ; sports américains : « Extérieur @ Domicile »."""
    a, sep, b = str(nom or "").partition(" v ")
    if not sep:
        b, sep, a = str(nom or "").partition(" @ ")
    return (a.strip() or None, b.strip() or None) if sep else (None, None)


def _avec_nul(marche: dict) -> bool:
    return any(str((r.get("description") or {}).get("runnerName") or "").strip().lower() in ("the draw", "draw")
               for r in marche.get("runners") or [])


def _meme(a, b) -> bool:
    return (a or "").strip().lower() == (b or "").strip().lower()


def _cote(nom: str, dom: str, ext: str):
    n = (nom or "").strip()
    if n.lower() in ("draw", "the draw"):
        return "NUL"
    return "DOM" if _meme(n, dom) else "EXT" if _meme(n, ext) else None


def _issue(interne: str, nom: str, dom: str, ext: str):
    n = (nom or "").strip()
    bas = n.lower()
    if interne in ("RESULTAT_1N2", "VAINQUEUR", "DRAW_NO_BET", "HANDICAP"):
        issue = _cote(n, dom, ext)
        return issue if issue != "NUL" or interne == "RESULTAT_1N2" else None
    if interne == "BOTH_TEAMS_TO_SCORE":
        return {"yes": "YES", "no": "NO"}.get(bas)
    if interne == "CORRECT_SCORE":
        m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", n)        # « Any Other Home Win » n'est pas lu
        return f"{m.group(1)}-{m.group(2)}" if m else None
    if interne == "HALF_TIME_FULL_TIME":
        a, _, b = n.partition("/")
        x, y = _cote(a, dom, ext), _cote(b, dom, ext)
        return f"{x}/{y}" if x and y else None
    if interne in ("RESULTAT_TOTAL", "RESULTAT_BTTS"):
        a, sep, b = n.rpartition("/")
        x, fin = _cote(a, dom, ext) if sep else None, b.strip().lower()
        if interne == "RESULTAT_TOTAL":
            y = "PLUS" if fin.startswith("over") else "MOINS" if fin.startswith("under") else None
        else:
            y = {"yes": "YES", "no": "NO"}.get(fin)
        return f"{x}/{y}" if x and y else None
    if interne.startswith("TOTAL"):
        return "PLUS" if bas.startswith("over") else "MOINS" if bas.startswith("under") else None
    return None


def _carnet(runner: dict):
    ex = runner.get("exchange") or {}
    backs, lays = ex.get("availableToBack") or [], ex.get("availableToLay") or []
    if not backs or not lays or not isinstance(backs[0], dict) or not isinstance(lays[0], dict):
        return None
    b, v = _nombre(backs[0].get("price")), _nombre(lays[0].get("price"))
    if b is None or v is None or not 1 < b <= v:
        return None
    return ({"price": round(b, 4), "liquidity": round(_nombre(backs[0].get("size")) or 0, 2)},
            {"price": round(v, 4), "liquidity": round(_nombre(lays[0].get("size")) or 0, 2)})


def lignes_brutes(doc, sport: str, maintenant: datetime, heures: float = 36, ligues: dict | None = None) -> list[dict]:
    """Réponse ``bymarket`` -> lignes achat/vente au format du dépôt (avant cote juste). Marchés ouverts, pas en
    direct ; issues actives. Les marchés asiatiques donnent une ligne par handicap (celui du domicile)."""
    moment = maintenant.isoformat(timespec="seconds")
    horizon = maintenant + timedelta(hours=heures)
    out = []
    for et in (doc or {}).get("eventTypes") or []:
        for noeud in et.get("eventNodes") or []:
            ev = noeud.get("event") or {}
            dom, ext = _equipes(ev.get("eventName"))
            if not dom or not ext:
                continue
            for m in noeud.get("marketNodes") or []:
                etat, d = m.get("state") or {}, m.get("description") or {}
                r = regle(d.get("marketType"), sport)
                debut = instant_utc(d.get("marketTime") or ev.get("openDate"))
                if not r or etat.get("status") != "OPEN" or etat.get("inplay") or not debut \
                        or not (maintenant < debut <= horizon):
                    continue
                interne, periode, ligne_fixe = r
                if sport in AUTRES_SPORTS and interne == "VAINQUEUR" and _avec_nul(m):
                    interne, periode = "RESULTAT_1N2", "TEMPS_REG"
                base = {"source": NOM_SOURCE, "bookmaker": "betfair", "sport": sport,
                        "ligue": (ligues or {}).get(str(noeud.get("eventId"))),
                        "match_id": f"betfair|{noeud.get('eventId')}", "domicile": dom, "exterieur": ext,
                        "debut": debut.isoformat(), "collecte": moment, "joueur": None,
                        "cle_marche": f"betfair|{m.get('marketId')}", "marche": interne, "periode": periode,
                        "libelle": d.get("marketName")}
                asiatique = d.get("bettingType") == "ASIAN_HANDICAP_DOUBLE_LINE" \
                    or (sport in AUTRES_SPORTS and interne in ("HANDICAP", "TOTAL"))
                if asiatique and sport in AUTRES_SPORTS \
                        and not any(_nombre(r.get("handicap")) for r in m.get("runners") or []):
                    # aucune ligne donnée par issue : format inattendu, relevé au lieu d'une ligne 0 inventée
                    inconnus.noter("betfair", f"{sport} | {d.get('marketType')} | sans ligne")
                    continue
                for runner in m.get("runners") or []:
                    if (runner.get("state") or {}).get("status", "ACTIVE") != "ACTIVE":
                        continue
                    issue = _issue(interne, (runner.get("description") or {}).get("runnerName"), dom, ext)
                    if not issue:
                        continue
                    ligne = ligne_fixe
                    if asiatique:
                        h = _nombre(runner.get("handicap"))
                        if h is None:
                            continue
                        if interne == "HANDICAP":
                            ligne = h if issue == "DOM" else -h
                        elif sport == "football" and h % 1 == 0.5:   # 2.5, 3.5… : déjà lus dans OVER_UNDER_xx
                            continue
                        elif h <= 0:
                            continue
                        else:
                            ligne = h
                    carnet = _carnet(runner)
                    out.append({**base, "ligne": ligne, "issue": issue,
                                "achat": [carnet[0]] if carnet else [], "vente": [carnet[1]] if carnet else []})
    return out


def _ligues(doc) -> dict:
    """eventId -> compétition, si la réponse de recherche les joint."""
    att = doc.get("attachments") if isinstance(doc, dict) else None
    if not isinstance(att, dict):
        return {}
    comp = att.get("competitions") or {}
    out = {}
    for k, ev in (att.get("events") or {}).items():
        if isinstance(ev, dict):
            c = comp.get(str(ev.get("competitionId"))) if isinstance(comp, dict) else None
            if isinstance(c, dict) and c.get("name"):
                out[str(ev.get("eventId") or k)] = c["name"]
    return out


def _lire_catalogue(client: Client, sport: str, maintenant: datetime, heures: float):
    """Catalogue d'un sport : (marchés, ligues, complet). ``complet`` faux si un appel a échoué en route."""
    sid = next(k for k, v in SPORTS.items() if v == sport)
    marches, ligues = [], {}
    doc = client.appel("POST", RECHERCHE, json_corps=corps_recherche(sid))
    if doc is None:
        return [], {}, False
    ligues.update(_ligues(doc))
    ids = evenements_trouves(doc)
    for i in range(0, len(ids), EVENEMENTS_PAR_APPEL):
        cat = client.appel("GET", f"{LECTURE}/byevent", {"currencyCode": "EUR", "locale": "en_GB",
                                                        "types": "MARKET_DESCRIPTION",
                                                        "eventIds": ",".join(ids[i:i + EVENEMENTS_PAR_APPEL])})
        if cat is None:
            return marches, ligues, False
        marches += marches_du_catalogue(cat, sport, maintenant, heures)
    return marches, ligues, True


def catalogue_garde(maintenant_reel: datetime | None = None) -> dict:
    """Catalogue gardé sur disque par les cycles précédents (mémoire ``betfair_catalogue``) : marchés de chaque
    sport et heure de leur lecture ; {} s'il est absent, illisible ou trop vieux. Le serveur lance chaque cycle dans
    un nouveau processus : gardé en mémoire seulement, le catalogue était relu à chaque cycle (~40 appels sur 72,
    02/12/2026). Un sport lu il y a plus de ``CATALOGUE_S`` reste servi en attendant d'être relu."""
    doc = memoire.lire(None, MEMOIRE_CATALOGUE, {}, ancien_aussi=False)
    maintenant_reel = maintenant_reel or datetime.now(timezone.utc)
    try:
        ages = {sp: (maintenant_reel - datetime.fromisoformat(lu)).total_seconds() for sp, lu in doc["lus"].items()}
        marches = [{**m, "debut": datetime.fromisoformat(m["debut"])} for m in doc["marches"]]
        heures = doc["heures"]
    except (KeyError, TypeError, ValueError, AttributeError):
        return {}
    ages = {sp: a for sp, a in ages.items() if 0 <= a < CATALOGUE_GARDE_MAX_S}
    garde = {"lus": {sp: time.monotonic() - a for sp, a in ages.items()}, "heures": heures,
             "marches": [m for m in marches if m.get("sport") in ages], "ligues": doc.get("ligues") or {}}
    if isinstance(doc.get("taille_prix"), int):
        garde["taille_prix"] = doc["taille_prix"]
    return garde if garde["lus"] else {}


def garder_catalogue(cache: dict, maintenant_reel: datetime | None = None) -> None:
    """Écrit le catalogue (et la taille d'appel retenue) dans la mémoire du cycle ; rien hors serveur."""
    if not cache.get("lus") or memoire.dossier(None) is None:
        return
    maintenant_reel = maintenant_reel or datetime.now(timezone.utc)
    lus = {sp: (maintenant_reel - timedelta(seconds=time.monotonic() - t)).isoformat()
           for sp, t in cache["lus"].items()}
    try:
        memoire.ecrire(None, MEMOIRE_CATALOGUE, {
            "lus": lus, "heures": cache.get("heures"),
            "marches": [{**m, "debut": m["debut"].isoformat()} for m in cache.get("marches") or []],
            "ligues": cache.get("ligues") or {}, "taille_prix": cache.get("taille_prix")})
    except OSError:
        pass                                    # disque : le prochain cycle relira le catalogue


def rafraichir_catalogue(cache: dict, client: Client, voulus: list[str], maintenant: datetime, heures: float):
    """Relit le catalogue d'un seul sport par cycle (~20 appels) : jamais lu d'abord, puis le plus ancien de plus
    de ``CATALOGUE_S``. Lu en partie (refus, budget) : ses marchés servent, il sera relu au cycle suivant."""
    if cache.get("heures") != heures:
        for cle in ("lus", "marches", "ligues"):
            cache.pop(cle, None)
        cache["heures"] = heures
    lus = cache.setdefault("lus", {})
    perimes = [sp for sp in voulus if time.monotonic() - lus.get(sp, float("-inf")) >= CATALOGUE_S]
    if not perimes:
        return
    sport = min(perimes, key=lambda sp: lus.get(sp, float("-inf")))
    nouveaux, ligues, complet = _lire_catalogue(client, sport, maintenant, heures)
    if not nouveaux and not complet:
        return                                  # rien lu : les marchés gardés servent, nouvel essai au cycle suivant
    cache["marches"] = [m for m in cache.get("marches") or [] if m["sport"] != sport] + nouveaux
    cache.setdefault("ligues", {}).update(ligues)
    lus[sport] = time.monotonic() - (0 if complet else CATALOGUE_S)


def collecter(sports: set[str] | None = None, heures: float = 36, session=None, maintenant: datetime | None = None,
              echeance=None, environ=None, pause=(0.2, 0.5), catalogue: dict | None = None):
    """Catalogue d'un sport relu par cycle (gardé sur disque d'un cycle à l'autre), puis les prix par paquets de
    ``MARCHES_PAR_APPEL`` : marchés ``PRIORITAIRES`` de tous les matchs d'abord (sports dans l'ordre de
    ``SPORTS``), puis les autres."""
    from cotes.comparaison import reference_echange
    maintenant = maintenant or datetime.now(timezone.utc)
    actif = mode(environ)
    if actif == "off":
        return [], {"ok": True, "requetes": 0, "erreurs": [], "matchs": 0, "marches": 0, "mode": "off"}
    persiste = catalogue is None
    cache = _catalogue if catalogue is None else catalogue
    if persiste and not cache.get("lus"):
        cache.update(catalogue_garde())
    client = Client(session, pause=pause, echeance=echeance if echeance is not None else _echeance)
    voulus = [sp for sp in SPORTS.values() if sports is None or sp in sports]
    rafraichir_catalogue(cache, client, voulus, maintenant, heures)
    marches = sorted((m for m in cache.get("marches") or [] if m["debut"] > maintenant and m["sport"] in voulus),
                     key=lambda m: m["debut"])
    bruts, taille = [], int(cache.get("taille_prix") or MARCHES_PAR_APPEL)
    lots = []                                    # (sport, marchés) : prioritaires de chaque sport, puis le reste
    for prio in (0, 1):
        for sport in voulus:
            ids = [m["id"] for m in marches if m["sport"] == sport and m.get("prio", 1) == prio]
            if ids:
                lots.append((sport, ids))
    appels, plafond = 0, APPELS_MAX - client.requetes
    for sport, ids in lots:
        i = 0
        while i < len(ids) and appels < plafond:
            appels += 1
            doc = client.appel("GET", f"{LECTURE}/bymarket", {"currencyCode": "EUR", "locale": "en_GB",
                                                              "rollupLimit": 1, "rollupModel": "STAKE",
                                                              "types": TYPES_PRIX,
                                                              "marketIds": ",".join(ids[i:i + taille])})
            if doc is None and client.trop and taille > MARCHES_PAR_APPEL_MIN:
                taille = max(MARCHES_PAR_APPEL_MIN, taille // 2)     # même tranche, moitié moins de marchés
                cache["taille_prix"] = taille                           # retenue même si le cycle coupe la source
                continue
            if doc is None:
                if client.trop:
                    client._noter("TOO_MUCH_DATA")
                break
            bruts += lignes_brutes(doc, sport, maintenant, heures, cache.get("ligues"))
            i += taille
        if client.bloque or appels >= plafond:
            break
    cache["taille_prix"] = taille                                   # retenue d'un cycle à l'autre
    if persiste:
        garder_catalogue(cache)
    justes = reference_echange(bruts, NOM_SOURCE)
    return justes, {"ok": not client.erreurs or bool(justes), "requetes": client.requetes,
                    "erreurs": list(client.erreurs), "matchs": len({l["match_id"] for l in bruts}),
                    "marches": len(marches), "mode": actif}
