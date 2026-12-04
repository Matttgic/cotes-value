"""Collecte de toutes les cotes d'avant-match Pinnacle (API « guest » publique, sans compte).

Deux appels par sport : /sports/{id}/matchups (matchs, sous-matchs, marchés spéciaux) et
/sports/{id}/markets/straight (prix). Tout est converti en lignes au format commun :

    sport, ligue, match_id, domicile, exterieur, debut, marche, periode, ligne, issue, cote

puis chaque marché complet reçoit sa probabilité juste (marge retirée, méthode power).

Vocabulaire des marchés (commun à toutes les sources) :
- RESULTAT_1N2 (issues DOM, NUL, EXT), VAINQUEUR (DOM, EXT)
- HANDICAP (ligne = handicap de l'équipe à domicile ; issues DOM, EXT)
- TOTAL, TOTAL_DOM, TOTAL_EXT (issues PLUS, MOINS)
- préfixe d'unité quand ce ne sont pas les buts/points : CORNERS_, CARTONS_, JEUX_ (tennis),
  SETS_ (tennis, volley), POINTS_ (points d'un set au volley)
- marchés spéciaux du football (score exact, mi-temps/fin de match…) : nom normalisé de Pinnacle
- JOUEUR:<stat> (paris joueurs, issues PLUS/MOINS, colonne joueur)

Un marché sans champ ``status`` est traité comme ouvert (les spéciaux n'en ont pas).
Seul un ``status`` présent et différent de ``open`` est ignoré. Le délai depuis le
réchauffeur ne compte comme âge que s'il a renouvelé le cache (``fresh``). Sinon l'âge
est l'en-tête HTTP ``Age`` de la lecture, ou à défaut ``age_s`` vu à Paris. Au-delà de
``PINNACLE_AGE_MAX_MIN`` minutes (10 par défaut) pour un match qui commence dans ``PROCHE_H``
heures, de ``PINNACLE_AGE_MAX_LOIN_MIN`` (16 par défaut) pour les autres, ou si aucune de ces
mesures n'existe, ``cote_perimee`` est vrai et la cote ne sert pas de référence. La clé guest est lue sur
https://www.pinnacle.com/config/app.json (``api.haywire.apiKey``), puis
``PINNACLE_API_KEY``, puis la valeur historique. Elle n'est jamais journalisée.
``PINNACLE_RECHAUFFEUR_URL`` et ``PINNACLE_RECHAUFFEUR_SECRET`` appellent la fonction
Supabase qui remplit le cache Cloudflare depuis Paris. ``PINNACLE_PROXY_URL`` peut
remplacer l'hôte de l'API guest.
"""
from __future__ import annotations

import re
import logging
import os
import time
from math import isfinite
from datetime import datetime, timedelta, timezone

import requests

from .connexion import Client
from .joueurs import stat_canonique
from .marge import marge, proba_justes

BASE = "https://guest.api.arcadia.pinnacle.com/0.1"
URL_CONFIG = "https://www.pinnacle.com/config/app.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (cotes-value)", "Accept": "application/json",
           "Referer": "https://www.pinnacle.com/"}
CLE_GUEST_PAR_DEFAUT = "CmX2KcMrXuFmNg6YFbmTxE0y9CIrOi0R"
ERREURS: list[str] = []
logger = logging.getLogger(__name__)
_bloque = False
_echeance = None
_echeance_active = None
_cle_cache: str | None = None
_cle_resolue = False
origine_cle = "guest_historique"
_ages: dict[str, int | None] = {}
_statuts: dict[str, str] = {}
etat_rechauffeur = "absent"      # absent | ok | indisponible | url_refusee
# Pourquoi le réchauffeur a échoué (code HTTP, type d'erreur, budget épuisé) et combien de temps il a pris :
# « indisponible » regroupait tout (47 % des cycles du 30/10 au 1/11), sans pouvoir corriger la bonne cause.
cause_rechauffeur: str | None = None
duree_rechauffeur_s: float | None = None
# Le réchauffeur parcourt une vingtaine de sports deux par deux avec des pauses : 8 s ne suffisaient pas.
RECHAUFFEUR_ATTENTE_S = 25
# Prix : la même réponse existe sous plusieurs orthographes d'URL, chacune avec son propre âge dans le
# cache Cloudflare (mesuré le 18/10/2026 : 45 s pour l'une, ~15 min pour l'URL fixe ; cache partagé
# entre Paris et GitHub). Un HEAD par orthographe donne l'âge sans télécharger les ~32 Mo du football.
ORTHO_PRIX = ("?primaryOnly=false&withSpecials=true", "?primaryOnly=false", "?withSpecials=true",
              "?withSpecials=true&primaryOnly=false", "")
choix_prix: dict[str, int] = {}
_choix_coupe = False
# Complément (sonde du 18/11/2026, 28 relevés de 30 s, foot/basket/tennis) : les orthographes sans spéciaux ou
# « primaryOnly » ont leur propre horloge de cache, déphasée. La plus jeune de toutes avait en moyenne 95–136 s
# contre 170–200 s pour la plus jeune « withSpecials=true ». Leur contenu est un sous-ensemble (lignes principales
# ou sans paris joueurs) : on les lit en plus de la base et on garde, marché par marché, la ``version`` la plus haute.
ORTHO_COMPLEMENT = ("?primaryOnly=true&withSpecials=false", "?withSpecials=false", "?primaryOnly=true",
                    "?primaryOnly=false&withSpecials=false", "?primaryOnly=true&withSpecials=true", "?primaryOnly=false", "",
                    "?withSpecials=false&primaryOnly=true")
COMPLEMENT_GAIN_S = 60          # lire une deuxième orthographe seulement si elle a au moins une minute d'avance
# Sports majeurs pour les HEAD/GET de complément : sonder 8 orthographes sur 22 sports (dont curling, snooker, padel…)
# ajoutait ~80 HEAD séquentiels et faisait dépasser le budget (04/12/2026).
SPORTS_COMPLEMENT = frozenset({29, 33, 4, 19, 18, 34, 27, 15})
COMPLEMENT_MARGE_S = 8.0        # pas de sonde de complément s'il reste moins de ce temps avant la marge de fin
HEAD_TIMEOUT_S = 5.0            # une sonde HEAD ne doit jamais bloquer 15 s
_ortho_refusees: set[str] = set()   # orthographes refusées (403) pendant ce cycle
# 18/10/2026 : GitHub reçoit ~3 refus 403 aléatoires par cycle. Quand l'un tombe sur le football, le cycle
# perd 80 % des cotes. Une seule reprise par requête, après une courte pause, avec un plafond par cycle.
REPRISES_403_MAX = 6
PAUSE_REPRISE_403_S = 3
_reprises_403 = 0
_dernier_code: int | None = None    # statut HTTP de la dernière réponse lue par _get
_plans: dict[int, dict] = {}
_http = Client()                    # connexion gardée : matchups, prix et HEAD de chaque sport


def oublier_cle() -> None:
    """Oublie la clé du cycle précédent (à appeler au début de chaque collecte)."""
    global _cle_cache, _cle_resolue, origine_cle
    _cle_cache, _cle_resolue, origine_cle = None, False, "guest_historique"


def _cle_depuis_config(payload) -> str | None:
    if not isinstance(payload, dict):
        return None
    api = payload.get("api")
    haywire = api.get("haywire") if isinstance(api, dict) else None
    cle = haywire.get("apiKey") if isinstance(haywire, dict) else None
    if isinstance(cle, str) and cle.strip():
        return cle.strip()
    return None


def _lire_cle_site() -> str | None:
    """Clé publique du site. Le corps de la réponse n'est jamais journalisé."""
    try:
        r = requests.get(URL_CONFIG, headers={"User-Agent": HEADERS["User-Agent"],
                                              "Accept": "application/json"}, timeout=5)
        if getattr(r, "status_code", None) != 200:
            return None
        return _cle_depuis_config(r.json())
    except (requests.RequestException, ValueError, TypeError, AttributeError):
        return None


def _cle_dynamique() -> str | None:
    return _lire_cle_site()


def cle_du_cycle() -> str:
    """Site, puis variable d'environnement, puis valeur historique. Mise en cache pour le cycle."""
    global _cle_cache, _cle_resolue, origine_cle
    if _cle_resolue and _cle_cache:
        return _cle_cache
    site = _cle_dynamique()
    if site:
        _cle_cache, _cle_resolue, origine_cle = site, True, "site"
        return site
    env = os.environ.get("PINNACLE_API_KEY", "").strip()
    if env:
        _cle_cache, _cle_resolue, origine_cle = env, True, "environnement"
        return env
    _cle_cache, _cle_resolue, origine_cle = CLE_GUEST_PAR_DEFAUT, True, "guest_historique"
    return CLE_GUEST_PAR_DEFAUT


def headers() -> dict:
    """Surcharge à l'exécution, y compris pour les sondes ; aucun secret dans les diagnostics."""
    return {**HEADERS, "X-API-Key": cle_du_cycle()}


def age_max_secondes() -> int:
    """Seuil de fraîcheur du cache Pinnacle. Défaut : 10 minutes. Valeur illisible : le défaut."""
    brut = os.environ.get("PINNACLE_AGE_MAX_MIN", "10").strip() or "10"
    try:
        minutes = int(brut)
    except ValueError:
        minutes = 10
    if minutes < 0:
        minutes = 10
    return minutes * 60


# Mesuré le 20/10/2026 : d'autres clients de la clé publique rechargent les copies en cache dès leur
# expiration (905 s), toutes ensemble. L'âge lu depuis GitHub va donc de 0 à 15 min, et un seuil unique de
# 10 min écartait un tiers des lectures. Les cotes bougent surtout avant le coup d'envoi : le seuil court ne
# vaut que pour les matchs qui commencent dans PROCHE_H heures.
PROCHE_H = 2


def age_max_loin_secondes() -> int:
    """Seuil des matchs lointains. Défaut : 16 minutes, au-delà des 905 s du cache ; jamais sous le seuil court."""
    brut = os.environ.get("PINNACLE_AGE_MAX_LOIN_MIN", "16").strip() or "16"
    try:
        minutes = int(brut)
    except ValueError:
        minutes = 16
    if minutes < 0:
        minutes = 16
    return max(minutes * 60, age_max_secondes())


def est_perimee(age, debut, maintenant: datetime) -> bool:
    """Âge inconnu : périmé. Sinon seuil court pour un match proche (ou sans heure), seuil long au-delà."""
    if age is None or isinstance(age, bool) or not isinstance(age, int):
        return True
    instant = _instant(debut)
    proche = instant is None or instant - maintenant <= timedelta(hours=PROCHE_H)
    return age > (age_max_secondes() if proche else age_max_loin_secondes())


def _erreur(message: str) -> None:
    if message not in ERREURS and len(ERREURS) < 30:
        ERREURS.append(message)
        logger.warning("Pinnacle : %s", message)

# identifiant Pinnacle -> nom commun. L'ordre du dictionnaire est l'ordre des requêtes.
# Vérifié sur GET /sports le 18/10/2026. Retirés (hors ANJ) : esport 12, cricket 8, fléchettes 10.
# 13 est le hockey sur gazon ; le snooker est 28.
SPORTS = {
    29: "football", 33: "tennis", 4: "basket", 19: "hockey",
    18: "handball", 34: "volley", 27: "rugby", 15: "football_americain",
    3: "baseball", 22: "mma", 6: "boxe", 32: "tennis_de_table", 28: "snooker",
    26: "rugby_league", 17: "golf", 9: "curling", 45: "cyclisme",
    5: "beach_volley", 1: "badminton", 37: "padel", 39: "football_australien",
    13: "hockey_sur_gazon",
}

# période Pinnacle -> période commune, par sport (le reste est ignoré)
PERIODES = {
    "football": {0: "MATCH", 1: "MT1"},
    "basket": {0: "MATCH", 1: "MT1", 2: "MT2", 3: "QT1", 4: "QT2", 5: "QT3", 6: "QT4"},
    "hockey": {0: "MATCH", 6: "TEMPS_REG", 1: "P1", 2: "P2", 3: "P3"},
    "football_americain": {0: "MATCH", 1: "MT1", 2: "MT2", 3: "QT1", 4: "QT2", 5: "QT3", 6: "QT4"},
    "baseball": {0: "MATCH", 1: "5_MANCHES"},
    "tennis": {0: "MATCH", 1: "SET1", 2: "SET2"},
    "volley": {0: "MATCH", 1: "SET1", 2: "SET2", 3: "SET3"},
    "handball": {0: "MATCH", 1: "MT1"},
    "rugby": {0: "MATCH", 1: "MT1"},
    "rugby_league": {0: "MATCH", 1: "MT1"},
    "hockey_sur_gazon": {0: "MATCH", 1: "MT1"},
}
UNITES = {"Corners": "CORNERS_", "Bookings": "CARTONS_", "Games": "JEUX_", "Points": "POINTS_"}


def base_api() -> str:
    """Hôte des lectures. PINNACLE_PROXY_URL, s'il est défini, remplace l'API guest."""
    brut = os.environ.get("PINNACLE_PROXY_URL", "").strip().rstrip("/")
    if brut.startswith("https://") or brut.startswith("http://"):
        return brut
    return BASE


def _chemin_matchups(sid: int) -> str:
    # URL fixes : le 18/10/2026, les chemins proposés par le réchauffeur (cache-buster « &_= »,
    # orthographes tournantes) faisaient répondre Pinnacle en 204/403 et la collecte tombait à 0.
    return f"/sports/{sid}/matchups?withSpecials=true"


def _chemin_matchups_simple(sid: int) -> str:
    return f"/sports/{sid}/matchups"


def _chemin_marches(sid: int) -> str:
    return f"/sports/{sid}/markets/straight?primaryOnly=false&withSpecials=true"


def choix_actif() -> bool:
    """PINNACLE_CHOIX_PRIX=non coupe le choix d'orthographe (retour à l'URL fixe)."""
    return os.environ.get("PINNACLE_CHOIX_PRIX", "").strip().lower() not in ("non", "0", "false")


def _compter(cle: str) -> None:
    choix_prix[cle] = choix_prix.get(cle, 0) + 1


def _compter_n(cle: str, n: int) -> None:
    choix_prix[cle] = choix_prix.get(cle, 0) + n


def _choisir_chemin_prix(sid: int) -> str:
    """Orthographe des prix la plus fraîche selon un HEAD ; l'URL fixe au moindre doute.

    Mesuré le 20/10/2026 : trois orthographes sont en cache, au contenu identique, pour 905 s
    (``max-age=905``). Les orthographes sont sondées dans l'ordre, jusqu'à la première de moins de la
    moitié du seuil : moins de HEAD. Cela ne les décale pas : d'autres clients de la clé publique les
    rechargent toutes ensemble dès leur expiration (voir ``est_perimee``).

    Mesuré du 18/10/2026 : une orthographe absente du cache part chez Pinnacle, qui refuse GitHub
    (403). Ce refus vise l'orthographe, pas nous : on l'écarte pour le reste du cycle. On ne coupe
    tout qu'au vrai signal de blocage : 401, 429, ou 403 sur l'URL fixe.

    Les orthographes sans ``withSpecials=true`` (``?primaryOnly=false``, URL nue) n'ont pas les
    paris joueurs. Le 20/10/2026 leur contenu semblait identique sur les marchés principaux ; les
    props NBA/NHL n'y sont pas. On ne choisit donc qu'une orthographe qui demande les spéciaux,
    sinon les lignes ``JOUEUR:`` ne sont jamais construites et disparaissent des dumps.
    """
    global _choix_coupe
    fixe = _chemin_marches(sid)
    candidates = [q for q in ORTHO_PRIX if "withSpecials=true" in q and q not in _ortho_refusees]
    if _choix_coupe or _bloque or not choix_actif() or len(candidates) <= 1:
        return fixe
    meilleur, age_min = fixe, None
    suffisant = age_max_secondes() // 2
    echeance = _echeance_active
    for q in candidates:
        if echeance is not None and not echeance.ok():
            _compter("head_budget")          # budget épuisé : pas de HEAD de plus, le GET qui suit le notera
            break
        chemin = f"/sports/{sid}/markets/straight{q}"
        try:
            r = _http.head(base_api() + chemin, headers=headers(),
                           timeout=HEAD_TIMEOUT_S if echeance is None else min(HEAD_TIMEOUT_S, echeance.timeout(HEAD_TIMEOUT_S)),
                           allow_redirects=False)
        except requests.RequestException:
            _compter("head_reseau")
            continue
        code = getattr(r, "status_code", None)
        _compter(f"head_{code}")
        if code in (401, 429) or (code == 403 and q == ORTHO_PRIX[0]):
            _choix_coupe = True              # vrai blocage : plus de HEAD jusqu'au prochain cycle
            break
        if code == 403:
            _ortho_refusees.add(q)           # cette orthographe seulement, pour le reste du cycle
            _compter("ortho_refusee")
            continue
        if code != 200:
            continue
        statut, age = _lire_statut_cache(r), _lire_age(r)
        if statut in ("MISS", "EXPIRED", "DYNAMIC"):
            age = 0
        elif statut != "HIT" or age is None:
            continue
        if age_min is None or age < age_min:
            meilleur, age_min = chemin, age
        if age < suffisant:
            break
    _compter("choisi_fixe" if meilleur == fixe else "choisi_autre")
    return meilleur


def _choisir_complement(sid: int, age_base: int | None) -> str | None:
    """Orthographe complémentaire plus jeune d'au moins COMPLEMENT_GAIN_S que la base (âge du GET), ou None.
    Mêmes règles que le choix de la base : un 403 écarte l'orthographe, 401/429 coupent les HEAD du cycle."""
    global _choix_coupe
    if (_choix_coupe or _bloque or not choix_actif() or sid not in SPORTS_COMPLEMENT
            or age_base is None or age_base < COMPLEMENT_GAIN_S):
        return None
    echeance = _echeance_active
    if echeance is not None and (not echeance.ok() or (echeance.reste() is not None and echeance.reste() < COMPLEMENT_MARGE_S)):
        return None
    meilleur, age_min = None, age_base - COMPLEMENT_GAIN_S
    for q in ORTHO_COMPLEMENT:
        if q in _ortho_refusees:
            continue
        if echeance is not None and (not echeance.ok() or (echeance.reste() is not None and echeance.reste() < COMPLEMENT_MARGE_S)):
            _compter("head_budget")
            break
        chemin = f"/sports/{sid}/markets/straight{q}"
        try:
            r = _http.head(base_api() + chemin, headers=headers(),
                           timeout=HEAD_TIMEOUT_S if echeance is None else min(HEAD_TIMEOUT_S, echeance.timeout(HEAD_TIMEOUT_S)),
                           allow_redirects=False)
        except requests.RequestException:
            _compter("head_reseau")
            continue
        code = getattr(r, "status_code", None)
        _compter(f"head_{code}")
        if code in (401, 429):
            _choix_coupe = True
            break
        if code == 403:
            _ortho_refusees.add(q)
            continue
        if code != 200:
            continue
        statut, age = _lire_statut_cache(r), _lire_age(r)
        if statut in ("MISS", "EXPIRED", "DYNAMIC"):
            age = 0
        elif statut != "HIT" or age is None:
            continue
        if age <= age_min:
            meilleur, age_min = chemin, age
        if age_min < COMPLEMENT_GAIN_S:
            break
    return meilleur


def _cle_marche(mk) -> tuple | None:
    if not isinstance(mk, dict) or mk.get("key") is None or isinstance(mk.get("matchupId"), bool):
        return None
    return (mk.get("matchupId"), mk.get("key"))


def fusionner_versions(base: list, complement: list) -> tuple[list, set[int]]:
    """Marchés de la base, remplacés par ceux du complément quand leur ``version`` est plus haute, plus les
    marchés absents de la base. Renvoie aussi les id() des marchés venus du complément."""
    def version(mk):
        v = mk.get("version")
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    index = {}
    sortie = list(base)
    for i, mk in enumerate(sortie):
        k = _cle_marche(mk)
        if k is not None:
            index[k] = i
    venus: set[int] = set()
    for mk in complement:
        k = _cle_marche(mk)
        if k is None:
            continue
        i = index.get(k)
        if i is None:
            index[k] = len(sortie)
            sortie.append(mk)
            venus.add(id(mk))
            continue
        vb, vc = version(sortie[i]), version(mk)
        if vb is not None and vc is not None and vc > vb:
            sortie[i] = mk
            venus.add(id(mk))
    return sortie, venus


def resume_rechauffeur() -> dict:
    """Statuts HTTP vus par le réchauffeur (ex. {"matchups_403": 1}) et le premier extrait de refus."""
    statuts: dict[str, int] = {}
    extrait = None
    for plan in _plans.values():
        for genre, code in (plan.get("statuts") or {}).items():
            if code is None or isinstance(code, bool) or not isinstance(code, int):
                continue
            cle = f"{genre}_{code}"
            statuts[cle] = statuts.get(cle, 0) + 1
        if extrait is None and isinstance(plan.get("extrait"), str):
            extrait = plan["extrait"][:160]
    sautes = sum(1 for plan in _plans.values() if plan.get("cache") == "SAUTE")
    return {"statuts": statuts, "sautes": sautes, "extrait": extrait}


def _demander_rechauffe(sports: dict, echeance=None) -> None:
    """Demande à Paris de remplir le cache Cloudflare. Un échec laisse les URL habituelles."""
    global _plans, etat_rechauffeur, cause_rechauffeur, duree_rechauffeur_s
    if echeance is None:
        echeance = _echeance_active
    _plans = {}
    etat_rechauffeur = "absent"
    cause_rechauffeur, duree_rechauffeur_s = None, None
    url = os.environ.get("PINNACLE_RECHAUFFEUR_URL", "").strip()
    secret = os.environ.get("PINNACLE_RECHAUFFEUR_SECRET", "").strip()
    if not url or not secret:
        return
    if not url.lower().startswith("https://"):
        logger.warning("Pinnacle : URL du réchauffeur refusée (https obligatoire)")
        etat_rechauffeur = "url_refusee"
        return
    if echeance is not None and not echeance.ok():
        etat_rechauffeur, cause_rechauffeur = "indisponible", "budget_epuise"
        return
    attente = 120 if echeance is None else max(1, min(RECHAUFFEUR_ATTENTE_S, echeance.timeout(RECHAUFFEUR_ATTENTE_S)))
    debut = time.monotonic()
    try:
        r = requests.post(url, json={"sports": [int(s) for s in sports], "key": cle_du_cycle()},
                          headers={"x-region": "eu-west-3", "x-secret": secret,
                                   "Content-Type": "application/json"}, timeout=attente)
        duree_rechauffeur_s = round(time.monotonic() - debut, 1)
        if getattr(r, "status_code", None) != 200:
            cause_rechauffeur = f"http_{getattr(r, 'status_code', None)}"
            logger.warning("Pinnacle : réchauffeur indisponible (%s)", cause_rechauffeur)
            etat_rechauffeur = "indisponible"
            return
        payload = r.json()
    except (requests.RequestException, ValueError, TypeError, AttributeError) as e:
        duree_rechauffeur_s = round(time.monotonic() - debut, 1)
        cause_rechauffeur = "delai_depasse" if isinstance(e, requests.Timeout) else type(e).__name__
        logger.warning("Pinnacle : réchauffeur indisponible (%s)", cause_rechauffeur)
        etat_rechauffeur = "indisponible"
        return
    if not isinstance(payload, dict):
        cause_rechauffeur = "reponse_invalide"
        logger.warning("Pinnacle : réchauffeur indisponible (%s)", cause_rechauffeur)
        etat_rechauffeur = "indisponible"
        return
    plans: dict[int, dict] = {}
    for cle, plan in payload.items():
        try:
            sid = int(cle)
        except (TypeError, ValueError):
            continue
        if isinstance(plan, dict):
            plans[sid] = plan
    _plans = plans
    etat_rechauffeur = "ok"


def _get(path: str, essais: int = 3, echeance=None, sonde_403: bool = False):
    """``sonde_403`` : un 403 rend None tout de suite, sans reprise ni erreur notée (l'appelant vérifie).

    Un échec passager (réseau, 408, 5xx) n'est noté que si aucune reprise ne réussit : du 25/11/2026 14:15 au
    26/11 03:14, « sport 29 matchups : réseau indisponible » restait noté alors que la reprise rendait le football
    (≈ 107 000 cotes et 1 400 matchs par cycle) ; la page Santé a gardé Pinnacle en alerte 162 cycles de suite."""
    global _bloque, _reprises_403, _dernier_code
    _dernier_code = None
    if echeance is None:
        echeance = _echeance_active
    if echeance is not None and not echeance.ok():
        _erreur("budget")
        return None
    if _bloque:
        return None
    reprise_403 = False
    m = re.match(r"^/sports/(\d+)/(matchups|markets/straight)(?:\?|$)", path)
    contexte = f"sport {m[1]} {m[2]}" if m else "requête"
    delai = 90 if echeance is None else max(1, min(10, echeance.timeout(10)))
    echec = None                              # dernier échec passager, noté seulement si la requête échoue

    def abandon(*messages):
        for message in (echec, *messages):
            if message:
                _erreur(message)
        return None

    i = 0
    while i < essais:
        if echeance is not None and not echeance.ok():
            return abandon("budget")
        try:
            r = _http.get(base_api() + path, headers=headers(), timeout=delai)
            _dernier_code = r.status_code
            if r.status_code == 200:
                try:
                    d = r.json()
                except ValueError:
                    return abandon(f"{contexte} : JSON invalide")
                if isinstance(d, list):
                    _ages[path] = _lire_age(r)
                    _statuts[path] = _lire_statut_cache(r)
                    if reprise_403:
                        _compter("reprise_403_ok")
                    return d
                return abandon(f"{contexte} : liste JSON attendue")
            if r.status_code == 403 and sonde_403:
                return abandon()
            if r.status_code == 403 and not reprise_403 and _reprises_403 < REPRISES_403_MAX:
                _reprises_403 += 1            # refus aléatoire : un seul nouvel essai, sans noter d'erreur s'il passe
                _compter("reprise_403")
                reprise_403 = True
                if echeance is not None and (echeance.reste() or 0) < PAUSE_REPRISE_403_S:
                    return abandon("budget")
                time.sleep(PAUSE_REPRISE_403_S)
                continue
            message = f"{contexte} : HTTP {r.status_code}"
            if r.status_code != 408 and not 500 <= r.status_code <= 599:
                if r.status_code in (401, 429):
                    _bloque = True            # clé refusée ou quota : pas de rafale sur le reste du cycle
                return abandon(message)       # 403 : ce sport seulement ; les autres sports du cycle continuent
            echec = message                   # 408 ou 5xx : nouvel essai
        except requests.RequestException:
            echec = f"{contexte} : réseau indisponible"
        i += 1
        if i < essais:
            if echeance is not None and (echeance.reste() or 0) < 2 * i:
                return abandon("budget")
            time.sleep(2 * i)
    return abandon()


def _instant(valeur) -> datetime | None:
    if not isinstance(valeur, str) or not valeur.strip():
        return None
    try:
        d = datetime.fromisoformat(valeur.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)


def _entier_age(valeur) -> int | None:
    if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < 0:
        return None
    return valeur


def _age_ligne(path: str, sid: int, maintenant: datetime) -> tuple[int | None, bool]:
    """Âge en secondes et péremption.

    ``now - t`` seulement si le réchauffeur a renouvelé cette URL (``fresh``).
    Sinon : en-tête Age de la lecture, puis ``age_s`` annoncé. Rien de connu : périmé.
    """
    candidats: list[int] = []
    entete = _ages[path] if path in _ages else None
    statut = _statuts.get(path, "")
    if statut == "HIT" and _entier_age(entete) is None:
        return None, True                 # servi par le cache sans âge : fraîcheur non prouvée
    if statut in ("MISS", "EXPIRED", "DYNAMIC"):
        candidats.append(0)               # lu à l'origine par cette requête : frais
    if _entier_age(entete) is not None:
        candidats.append(entete)
    plan = _plans.get(sid) or {}
    if plan.get("markets") == path and plan.get("fresh") is True:
        instant = _instant(plan.get("t"))
        if instant is not None:
            candidats.append(max(0, int((maintenant - instant).total_seconds())))
    elif plan.get("markets") == path:
        annonce = _entier_age(plan.get("age_s"))
        if annonce is not None:
            candidats.append(annonce)
    if not candidats:
        return None, True
    age = max(candidats)
    return age, age > age_max_secondes()


def _lire_statut_cache(r) -> str:
    """Valeur de cf-cache-status en majuscules, ou chaîne vide si absente."""
    entetes = getattr(r, "headers", None) or {}
    try:
        brut = entetes.get("cf-cache-status")
    except AttributeError:
        return ""
    return brut.strip().upper() if isinstance(brut, str) else ""


def _lire_age(r) -> int | None:
    """Secondes de l'en-tête Age, ou None si l'en-tête manque ou n'est pas un entier positif."""
    entetes = getattr(r, "headers", None) or {}
    brut = entetes.get("Age")
    if brut is None or str(brut).strip() == "":
        return None
    try:
        n = int(str(brut).strip())
    except (TypeError, ValueError):
        return None
    return n if n >= 0 else None


def _nombre(x) -> float | None:
    if isinstance(x, bool):
        return None
    try:
        n = float(x)
        return n if isfinite(n) else None
    except (TypeError, ValueError, OverflowError):
        return None


def americaine_vers_decimale(p) -> float | None:
    p = _nombre(p)
    if p is None or p == 0:
        return None
    cote = round(1 + p / 100.0 if p > 0 else 1 + 100.0 / abs(p), 4)
    return cote if isfinite(cote) and cote > 1 else None


def _equipes(m: dict) -> tuple[str | None, str | None]:
    parts = {p.get("alignment"): p.get("name") for p in m.get("participants") or [] if isinstance(p, dict)}
    return parts.get("home"), parts.get("away")


def _norm_special(desc: str, dom: str, ext: str) -> tuple[str, str]:
    """« Lazio Goals Odd/Even 1st Half » -> (marché « DOM Goals Odd/Even », période « MT1 »)."""
    periode = "MATCH"
    if re.search(r"\b1st Half\b", desc):
        periode, desc = "MT1", re.sub(r"\s*\b1st Half\b", "", desc)
    if dom:
        desc = desc.replace(dom, "DOM")
    if ext:
        desc = desc.replace(ext, "EXT")
    return desc.strip(), periode


def _lire_matchups(sid: int) -> list:
    """Catalogue d'un sport.

    Mesuré le 20/10/2026 : curling, cyclisme, beach-volley, badminton, padel et hockey sur gazon refusent
    l'URL avec spéciaux (403, cache « BYPASS ») alors que l'URL simple, servie par le cache, répond 200 avec
    0 match. Un 403 est donc d'abord vérifié sur l'URL simple : vide, le sport n'a aucun match (ni erreur, ni
    reprise de 3 s). Sinon, reprise habituelle de l'URL avec spéciaux (403 aléatoires du football) ; si elle
    échoue encore, les matchs de l'URL simple servent, sans les marchés spéciaux.
    """
    d = _get(_chemin_matchups(sid), sonde_403=True)
    if d is not None or _bloque or _dernier_code != 403:
        return d or []
    simple = _get(_chemin_matchups_simple(sid), essais=1, sonde_403=True)
    if simple == []:
        _compter("sport_vide")
        return []
    if _bloque:
        return []
    complet = _get(_chemin_matchups(sid))
    if complet:
        return complet
    if simple:
        _compter("matchups_sans_speciaux")
        return simple
    return []


def collecter(sports: dict | None = None, echeance=None) -> list[dict]:
    """Toutes les cotes ouvertes (avant-match), une ligne par issue, avec probabilité juste."""
    global _bloque, _choix_coupe, _reprises_403, _echeance_active
    if echeance is None:
        echeance = _echeance
    _echeance_active = echeance
    try:
        ERREURS.clear()
        _reprises_403 = 0
        _bloque = False
        _ages.clear()
        _statuts.clear()
        choix_prix.clear()
        _choix_coupe = False
        _ortho_refusees.clear()
        oublier_cle()
        sports = sports or SPORTS
        if echeance is not None and not echeance.ok():
            _erreur("budget")
            return []
        _demander_rechauffe(sports)
        lignes: list[dict] = []
        for sid, sport in sports.items():
            if echeance is not None and not echeance.ok():
                _erreur("budget")
                break
            matchups = _lire_matchups(sid)
            if _bloque:
                break
            if not matchups:
                continue
            if echeance is not None and not echeance.ok():
                _erreur("budget")
                break
            requete_debut = datetime.now(timezone.utc).isoformat(timespec="seconds")
            chemin_prix = _choisir_chemin_prix(sid)
            if echeance is not None and not echeance.ok():
                _erreur("budget")
                break
            marches = _get(chemin_prix) or []
            if not marches and chemin_prix != _chemin_marches(sid) and (echeance is None or echeance.ok()):
                _compter("repli_fixe")           # orthographe choisie refusée ou vide : URL fixe
                chemin_prix = _chemin_marches(sid)
                marches = _get(chemin_prix) or []
            maintenant_dt = datetime.now(timezone.utc)
            maintenant = maintenant_dt.isoformat(timespec="seconds")
            if not matchups or not marches:
                continue
            age, perimee = _age_ligne(chemin_prix, sid, maintenant_dt)
            venus: set[int] = set()
            age_c = perimee_c = None
            chemin_c = _choisir_complement(sid, _entier_age(_ages.get(chemin_prix)))
            if chemin_c and (echeance is None or echeance.ok()):
                complement = _get(chemin_c, essais=1, sonde_403=True) or []
                if complement:
                    marches, venus = fusionner_versions(marches, complement)
                    age_c, perimee_c = _age_ligne(chemin_c, sid, datetime.now(timezone.utc))
                    _compter("complement")
                    _compter_n("complement_marches", len(venus))
            par_id = {m["id"]: m for m in matchups if isinstance(m, dict)
                      and isinstance(m.get("id"), (str, int)) and not isinstance(m.get("id"), bool)}
            if len(par_id) != len(matchups):
                _erreur(f"sport {sid} : événements invalides ou dupliqués")
            periodes = PERIODES.get(sport, {0: "MATCH"})
            for mk in marches:
                if not isinstance(mk, dict):
                    _erreur(f"sport {sid} : marché non objet")
                    continue
                statut = mk.get("status")
                if statut is not None and statut != "open":
                    continue
                mid = mk.get("matchupId")
                if not isinstance(mid, (str, int)) or isinstance(mid, bool):
                    _erreur(f"sport {sid} : identifiant de marché invalide")
                    continue
                mu = par_id.get(mid)
                if mu is None or mu.get("isLive"):
                    continue
                prix = mk.get("prices")
                special = mu.get("type") == "special"
                if not isinstance(prix, list) or len(prix) < 2 or any(not isinstance(p, dict) for p in prix):
                    if not special:
                        _erreur(f"sport {sid} : liste de prix invalide")
                    continue
                limites = mk.get("limits")
                maximum = limites[0].get("amount") if isinstance(limites, list) and limites and isinstance(limites[0], dict) else None
                base = {"source": "pinnacle", "sport": sport, "collecte": maintenant,
                        "collecte_debut": requete_debut, "collecte_recue": maintenant,
                        "mise_max": _nombre(maximum),
                        "age_cache_s": age_c if id(mk) in venus else age,
                        "cote_perimee": perimee_c if id(mk) in venus else perimee}
                try:
                    if mu.get("type") == "matchup":
                        lignes += _lignes_match(mu, mk, prix, par_id, periodes, base)
                    elif mu.get("type") == "special":
                        lignes += _lignes_special(mu, mk, prix, par_id, base)
                except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
                    _erreur(f"sport {sid} : schéma de marché invalide")
        fin = datetime.now(timezone.utc)
        for ligne in lignes:
            ligne["cote_perimee"] = est_perimee(ligne.get("age_cache_s"), ligne.get("debut"), fin)
        _ajouter_proba_justes(lignes)
        return lignes
    finally:
        _echeance_active = None


def _lignes_match(mu, mk, prix, par_id, periodes, base) -> list[dict]:
    parent = par_id.get(mu.get("parentId")) if mu.get("parentId") else mu
    if parent is None:
        return []
    unite = UNITES.get(mu.get("units"), "") if mu.get("parentId") else ""
    if mu.get("parentId") and mu.get("units") not in UNITES and mu.get("units") != "Regular":
        return []                      # sous-matchs exotiques (kills…) : ignorés
    if mu.get("parentId") and mu.get("units") == "Regular":
        return []                      # doublons « Regular » (prolongations…) : ignorés
    periode = periodes.get(mk.get("period", 0))
    if periode is None:
        return []
    dom, ext = _equipes(parent)
    if not isinstance(dom, str) or not isinstance(ext, str) or not dom or not ext or dom == ext:
        return []
    typ = mk["type"]
    if base["sport"] == "tennis" and not unite and typ in ("spread", "total"):
        unite = "SETS_"                # marchés principaux du tennis : en sets
    out = []
    for p in prix:
        cote = americaine_vers_decimale(p.get("price"))
        if cote is None:
            _erreur("marché rejeté : cote américaine invalide")
            return []
        d = p.get("designation")
        if typ == "moneyline":
            nb = len(prix)
            if nb not in (2, 3):
                return []
            marche = "RESULTAT_1N2" if nb == 3 else "VAINQUEUR"
            issue = {"home": "DOM", "away": "EXT", "draw": "NUL"}.get(d)
            ligne = None
        elif typ == "spread":
            marche, issue = "HANDICAP", {"home": "DOM", "away": "EXT"}.get(d)
            pts = _nombre(p.get("points"))
            ligne = pts if d == "home" else (-pts if pts is not None else None)   # handicap du domicile
        elif typ == "total":
            marche, issue, ligne = "TOTAL", {"over": "PLUS", "under": "MOINS"}.get(d), _nombre(p.get("points"))
        elif typ == "team_total":
            cote_eq = mk.get("side")
            if cote_eq not in ("home", "away"):
                return []
            marche = "TOTAL_DOM" if cote_eq == "home" else "TOTAL_EXT"
            issue, ligne = {"over": "PLUS", "under": "MOINS"}.get(d), _nombre(p.get("points"))
        else:
            return []
        if issue is None or (typ != "moneyline" and ligne is None):
            return []
        out.append({**base, "ligue": (parent.get("league") or {}).get("name"), "match_id": parent["id"],
                    "domicile": dom, "exterieur": ext, "debut": _debut_utc(parent.get("startTime")),
                    "marche": unite + marche, "periode": periode, "ligne": ligne, "issue": issue,
                    "joueur": None, "cote": cote,
                    "cle_marche": f"{mu['id']}|{mk.get('key')}|{mk.get('side', '')}"})
    return out


def _debut_utc(valeur) -> str | None:
    """Heure de début de l'API, toujours en UTC : une date sans fuseau y est lue en UTC (audit du 20/11/2026), une
    date illisible devient None (le match n'est pas associé, le reste du cycle continue)."""
    if not isinstance(valeur, str):
        return None
    try:
        t = datetime.fromisoformat(valeur.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).isoformat()


def _lignes_special(mu, mk, prix, par_id, base) -> list[dict]:
    parent = par_id.get(mu.get("parentId")) or mu.get("parent")
    if not parent:
        return []                      # paris à long terme : ignorés
    sp = mu.get("special") or {}
    dom, ext = _equipes(parent)
    if not isinstance(dom, str) or not isinstance(ext, str) or not dom or not ext or dom == ext:
        return []
    noms = {p["id"]: p["name"] for p in mu.get("participants") or []}
    cat, desc = sp.get("category", ""), sp.get("description", "")
    out = []
    if cat == "Player Props":
        m = re.match(r"^(.*?) Total (.*)$", desc)
        joueur = (m.group(1) if m else desc).strip()
        joueur = re.sub(r"\s*\([^)]*\)\s*$", "", joueur).strip() or joueur
        brut_stat = mu.get("units") or (m.group(2) if m else "")
        stat = stat_canonique(f"{brut_stat} {desc}") or re.sub(r"\s+", "", str(brut_stat or "Autre"))
        for p in prix:
            nom = str(noms.get(p.get("participantId")) or "")
            issue = {"over": "PLUS", "under": "MOINS"}.get(nom.strip().lower())
            if issue is None:
                return []
            ligne = _nombre(p.get("points"))
            cote = americaine_vers_decimale(p.get("price"))
            if not joueur or ligne is None or cote is None:
                return []
            out.append({**base, "ligue": (parent.get("league") or {}).get("name"), "match_id": parent["id"],
                        "domicile": dom, "exterieur": ext, "debut": _debut_utc(parent.get("startTime")),
                        "marche": f"JOUEUR:{stat}", "periode": "MATCH", "ligne": ligne,
                        "issue": issue, "joueur": joueur, "cote": cote,
                        # La ligne dans la clé : deux alternates du même spécial ne partagent pas une marge.
                        "cle_marche": f"{mu['id']}|{mk.get('key')}|{ligne}"})
        return out
    if cat not in ("Team Props", "Game Props", "Exact Scores", "Double Result"):
        return []
    marche, periode = _norm_special(desc, dom, ext)
    for p in prix:
        nom = noms.get(p.get("participantId"))
        cote = americaine_vers_decimale(p.get("price"))
        if not isinstance(nom, str) or not nom or cote is None:
            return []
        issue = {dom: "DOM", ext: "EXT", "Draw": "NUL"}.get(nom, nom)
        pts = p.get("points")
        cle_m = f"{mu['id']}|{mk.get('key')}|{pts}" if pts is not None else f"{mu['id']}|{mk.get('key')}"
        out.append({**base, "ligue": (parent.get("league") or {}).get("name"), "match_id": parent["id"],
                    "domicile": dom, "exterieur": ext, "debut": _debut_utc(parent.get("startTime")),
                    "marche": f"SPECIAL:{marche}", "periode": periode, "ligne": pts,
                    "issue": issue, "joueur": None, "cote": cote,
                    "cle_marche": cle_m})
    return out


def _ajouter_proba_justes(lignes: list[dict]) -> None:
    groupes: dict[str, list[dict]] = {}
    for l in lignes:
        groupes.setdefault(l["cle_marche"], []).append(l)
    for g in groupes.values():
        cotes = [l.get("cote") for l in g]
        valides = all(isinstance(c, (int, float)) and not isinstance(c, bool) and _nombre(c) is not None and c > 1 for c in cotes)
        issues = [l.get("issue") for l in g]
        marche = str(g[0].get("marche") or "")
        attendues = ({"DOM", "NUL", "EXT"} if marche.endswith("RESULTAT_1N2") else
                     {"DOM", "EXT"} if marche.endswith(("VAINQUEUR", "HANDICAP")) else
                     {"PLUS", "MOINS"} if "TOTAL" in marche or marche.startswith("JOUEUR:") else None)
        valides = valides and all(isinstance(i, str) and i for i in issues)
        valides = valides and len(set(issues)) == len(issues) and (attendues is None or set(issues) == attendues)
        # Les spéciaux ne sont pas encore traduits en DOM/NUL/EXT : on exige seulement
        # le nombre d'issues du marché. Un handicap européen à 2 prix n'est pas un 2-issues.
        if marche.startswith("SPECIAL:3-Way Handicap"):
            valides = valides and len(issues) == 3
        elif marche in ("SPECIAL:Draw No Bet", "SPECIAL:Both Teams To Score?"):
            valides = valides and len(issues) == 2
        valides = valides and all(all(l.get(k) == g[0].get(k) for k in
                         ("match_id", "marche", "periode", "ligne", "joueur")) for l in g)
        if not valides:
            _erreur("marché rejeté : cotes ou issues incohérentes")
        # Issues connues et toutes présentes (1N2, vainqueur, handicap, totaux, spéciaux à 2 ou 3 issues), ou
        # liste ouverte (score exact, mi-temps/fin…) qui peut n'être qu'une partie du marché. Pinnacle a toujours
        # une marge : sur une liste ouverte, Σ 1/cote < 1 veut dire des issues absentes, et la renormaliser à la
        # hausse inventait des écarts (Durban City – Amazulu, 12/10/2026 : 0-3 coté 28,63, « juste » 9,62).
        complet = attendues is not None or marche.startswith("SPECIAL:3-Way Handicap") or marche in (
            "SPECIAL:Draw No Bet", "SPECIAL:Both Teams To Score?")
        p = proba_justes(cotes, complet=complet) if valides else None
        m = marge(cotes) if p else None
        for l, pi in zip(g, p or [None] * len(g)):
            l["proba_juste"] = round(pi, 6) if pi else None
            l["cote_juste"] = round(1 / pi, 4) if pi else None
            l["marge_pinnacle"] = round(m, 4) if m is not None else None
