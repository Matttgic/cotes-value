"""PinnFeed : un prix Pinnacle plus frais que notre copie de l'API invitée (07/12/2026).

L'API invitée de Pinnacle est servie avec ``max-age=905`` : notre copie a de 0 à 15 min. Une vraie value est corrigée
par le bookmaker français en quelques minutes (docs/analyses-filtres/2026-12-07-objectif-300-500.md) : avec une copie
vieille, on en rate la plupart et on prend de fausses values. PinnFeed (https://pinnfeed.io, revendeur du flux
Pinnacle, mêmes identifiants d'événements) donne les mêmes prix plus frais :

- offre gratuite : 30 s de retard, 2 sports choisis dans son tableau de bord, lignes principales du match,
  1 000 requêtes par jour, 1 par seconde, 2 adresses IP par clé et par jour (remise à zéro à minuit UTC) ;
- « Realtime REST » (49 $ par mois) : temps réel, tous les sports, lignes principales, 1 requête toutes les 5 s.

Sans ``PINNFEED_KEY`` (ou ``PINNFEED_API_KEY``), rien n'est lu. Avec : chaque sport de ``PINNFEED_SPORTS`` (noms
communs, « football » par défaut : le seul sport de l'offre gratuite) est relu au plus toutes les ``PINNFEED_PAUSE_S`` secondes (92 par défaut : ≈ 940 requêtes par jour pour un sport),
dans la limite de ``PINNFEED_LIMITE_JOUR`` requêtes par jour (950 par défaut, 0 : sans limite), avec
``PINNFEED_ESPACEMENT_S`` secondes entre deux requêtes (1,1 par défaut ; 5 pour l'offre à 49 $). Entre deux lectures,
le dernier passage est rejoué avec son âge réel (mémoire ``pinnfeed_cache``, une heure au plus). Un refus avec
délai (``ip_limit``, ``rate_limited``…) suspend les lectures jusqu'à la fin du délai ; un sport hors de l'offre
(``sport_not_in_plan``) n'est plus demandé de la journée.

Les lignes ont le format de ``pinnacle.collecter`` (mêmes fonctions de conversion, ``source`` « pinnacle ») avec
``flux`` « pinnfeed » et ``as_of`` (le moment que reflètent les prix). ``fusionner`` garde, marché par marché, la
lecture la plus fraîche : la comparaison et les paris ne voient qu'un prix Pinnacle, le plus récent, et le pari garde
``flux_pinnacle`` pour le bilan.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from cotes import memoire, pinnacle

BASE = "https://pinnfeed.io/v1"
FICHIER_ETAT = "pinnfeed.json"
MEMOIRE = "pinnfeed_cache"
SPORTS_DEFAUT = "football"
PAUSE_S_DEFAUT = 92            # 1 000 requêtes par jour au plus en gratuit
LIMITE_JOUR_DEFAUT = 950
ESPACEMENT_S_DEFAUT = 1.1
PAGE = 1000                     # maximum de l'API
PAGES_MAX = 3
CACHE_MAX_S = 3600
DELAI_S = 20
# Offre gratuite : un quota de bande passante par jour (« bandwidth_quota »), atteint le 08/12/2026 à 9 h UTC après
# 251 requêtes football, toutes les 2 min depuis minuit : le reste de la journée (l'après-midi et la soirée
# européens, où sont la plupart des paris) était sans prix frais. Le nombre de requêtes au moment du refus est
# gardé (``plafond_requetes``) et la pause est allongée pour étaler ce budget sur 24 h (``MARGE_PLAFOND`` de marge).
MARGE_PLAFOND = 0.9

# nom commun (cotes/pinnacle.py › SPORTS) -> sport PinnFeed ; volley et handball partagent le même
SLUGS = {"football": "soccer", "tennis": "tennis", "basket": "basketball", "hockey": "hockey",
         "volley": "volleyball-handball", "handball": "volleyball-handball", "rugby": "rugby",
         "rugby_league": "rugby", "football_americain": "american-football", "baseball": "baseball",
         "mma": "mma", "boxe": "boxing"}

ERREURS: list[str] = []
RESUME: dict = {}


def cle() -> str:
    return (os.environ.get("PINNFEED_KEY") or os.environ.get("PINNFEED_API_KEY") or "").strip()


def disponible() -> bool:
    return bool(cle())


def _nombre_env(brut: str | None, defaut: float) -> float:
    try:
        v = float((brut or "").strip() or defaut)
    except ValueError:
        return defaut
    return v if v >= 0 else defaut


def slugs() -> list[str]:
    """Sports PinnFeed demandés, dans l'ordre de ``PINNFEED_SPORTS``, sans doublon ; les noms inconnus sont ignorés."""
    out: list[str] = []
    for nom in (os.environ.get("PINNFEED_SPORTS", "").strip() or SPORTS_DEFAUT).split(","):
        s = SLUGS.get(nom.strip().lower())
        if s and s not in out:
            out.append(s)
    return out


def _heure(valeur) -> datetime | None:
    if not isinstance(valeur, str):
        return None
    try:
        t = datetime.fromisoformat(valeur.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else None


def _americaine(o: dict) -> float | None:
    """Cote américaine de l'issue (celle que convertit ``pinnacle``), à défaut tirée de la cote décimale."""
    a = o.get("american")
    if isinstance(a, (int, float)) and not isinstance(a, bool) and a != 0:
        return a
    d = o.get("decimal")
    if isinstance(d, (int, float)) and not isinstance(d, bool) and d > 1:
        return round((d - 1) * 100, 2) if d >= 2 else round(-100 / (d - 1), 2)
    return None


def lignes_evenements(evenements: list, as_of: str, recu: str) -> list[dict]:
    """Événements PinnFeed (réponse de /v1/odds) -> lignes au format de ``pinnacle.collecter``, avec probabilité
    juste. Événements en direct, spéciaux et marchés incomplets ignorés."""
    mus: dict = {}
    for ev in evenements:
        if not isinstance(ev, dict) or isinstance(ev.get("id"), bool) or not isinstance(ev.get("id"), int):
            continue
        if ev.get("special") or ev.get("live"):
            continue
        dom, ext = ev.get("home"), ev.get("away")
        ligue = ev.get("league") if isinstance(ev.get("league"), dict) else {}
        mus[ev["id"]] = ({"id": ev["id"], "type": "matchup", "parentId": ev.get("parentId"), "units": ev.get("units"),
                          "participants": [{"alignment": "home", "name": dom}, {"alignment": "away", "name": ext}],
                          "startTime": ev.get("startTime"), "league": {"name": ligue.get("name")}, "isLive": False},
                         ev)
    par_id = {i: mu for i, (mu, _) in mus.items()}
    lignes: list[dict] = []
    erreurs_pinnacle = list(pinnacle.ERREURS)        # la conversion partagée ne doit pas salir les erreurs Pinnacle
    try:
        for mu, ev in mus.values():
            sport = pinnacle.SPORTS.get(ev.get("sportId"))
            if sport is None:
                continue
            periodes = pinnacle.PERIODES.get(sport, {0: "MATCH"})
            for m in ev.get("markets") or []:
                if not isinstance(m, dict) or m.get("live"):
                    continue
                prix = [{"designation": o.get("name"), "points": o.get("points"), "price": _americaine(o)}
                        for o in m.get("outcomes") or [] if isinstance(o, dict)]
                if len(prix) < 2 or any(p["price"] is None for p in prix):
                    continue
                mk = {"matchupId": mu["id"], "type": m.get("type"), "period": m.get("period", 0),
                      "key": m.get("key"), "side": m.get("side"), "prices": prix}
                base = {"source": "pinnacle", "flux": "pinnfeed", "sport": sport, "collecte": recu,
                        "collecte_debut": recu, "collecte_recue": recu, "as_of": as_of,
                        "mise_max": pinnacle._nombre(m.get("maxStake")), "age_cache_s": None, "cote_perimee": False}
                try:
                    lignes += pinnacle._lignes_match(mu, mk, prix, par_id, periodes, base)
                except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
                    ERREURS.append("schéma de marché invalide")
        pinnacle._ajouter_proba_justes(lignes)
    finally:
        pinnacle.ERREURS[:] = erreurs_pinnacle
    return [l for l in lignes if l.get("proba_juste")]


def _lire(session, slug: str) -> tuple[str, list] | None:
    """(asOf, événements) d'un sport, pages comprises ; None en cas d'erreur (notée dans ERREURS)."""
    evenements: list = []
    as_of = None
    for page in range(PAGES_MAX):
        if page:
            time.sleep(_nombre_env(os.environ.get("PINNFEED_ESPACEMENT_S"), ESPACEMENT_S_DEFAUT))
        try:
            r = session.get(f"{BASE}/odds", headers={"x-api-key": cle(), "Accept": "application/json"},
                            params={"sport": slug, "main": "true", "live": "prematch", "limit": PAGE,
                                    "offset": page * PAGE}, timeout=DELAI_S)
            RESUME["requetes"] = RESUME.get("requetes", 0) + 1
            if r.status_code != 200:
                code, attente = _refus(r)
                ERREURS.append(f"{slug} : HTTP {r.status_code}" + (f" ({code})" if code else ""))
                RESUME["refus"] = {"code": code, "attente_s": attente}
                return None
            doc = r.json()
        except (requests.RequestException, ValueError) as e:
            ERREURS.append(f"{slug} : {type(e).__name__}")
            return None
        if "X-RateLimit-Remaining" in r.headers:
            RESUME["quota_restant"] = r.headers.get("X-RateLimit-Remaining")
        page_ev = doc.get("events") if isinstance(doc, dict) else None
        if not isinstance(page_ev, list) or _heure(doc.get("asOf")) is None:
            ERREURS.append(f"{slug} : réponse illisible")
            return None
        as_of = as_of or doc["asOf"]
        evenements += page_ev
        total = doc.get("count")
        if len(page_ev) < PAGE or not isinstance(total, int) or len(evenements) >= total:
            break
    return as_of, evenements


def _refus(r) -> tuple[str | None, float | None]:
    """Code d'erreur PinnFeed (ip_limit, sport_not_in_plan, rate_limited…) et attente demandée en secondes."""
    try:
        err = r.json().get("error")
    except (ValueError, AttributeError):
        return None, None
    if not isinstance(err, dict):
        return (err if isinstance(err, str) else None), None
    attente = err.get("retryAfterMs")
    ok = isinstance(attente, (int, float)) and not isinstance(attente, bool) and attente > 0
    return (str(err["code"]) if err.get("code") else None), (attente / 1000 if ok else None)


def _etat(chemin: Path | None, maintenant: datetime) -> dict:
    jour = maintenant.date().isoformat()
    try:
        etat = json.loads(chemin.read_text(encoding="utf-8")) if chemin is not None and chemin.exists() else {}
    except (OSError, ValueError):
        etat = {}
    if not isinstance(etat, dict) or etat.get("jour") != jour:
        ancien = etat if isinstance(etat, dict) else {}
        etat = {"jour": jour, "requetes": 0, "lus": ancien.get("lus") or {}}
        if isinstance(ancien.get("plafond_requetes"), int) and ancien["plafond_requetes"] > 0:
            etat.update(plafond_requetes=ancien["plafond_requetes"], plafond_le=ancien.get("plafond_le"))
        if ancien.get("bloque_jusqu"):                      # une attente demandée peut passer minuit
            etat.update(bloque_jusqu=ancien["bloque_jusqu"], motif=ancien.get("motif"))
    if not isinstance(etat.get("lus"), dict) or not isinstance(etat.get("requetes"), int):
        etat = {"jour": jour, "requetes": 0, "lus": {}}
    return etat


def pause_effective(pause: float, etat: dict, n_sports: int) -> float:
    """Pause entre deux lectures d'un sport : celle demandée, allongée pour que les requêtes du jour tiennent sous le
    dernier plafond de bande passante constaté (``plafond_requetes``), réparties sur 24 h."""
    plafond = etat.get("plafond_requetes")
    if not isinstance(plafond, int) or isinstance(plafond, bool) or plafond <= 0:
        return pause
    return max(pause, 86400 * max(1, n_sports) / (MARGE_PLAFOND * plafond))


def collecter(maintenant: datetime | None = None, donnees: Path | None = None, session=None) -> list[dict]:
    """Lignes PinnFeed des sports demandés : lues si la pause et le quota le permettent, sinon le dernier passage
    (une heure au plus). [] sans clé."""
    ERREURS.clear()
    RESUME.clear()
    RESUME.update({"requetes": 0, "lus": [], "rejoues": [], "lignes": 0, "erreurs": ERREURS})
    if not disponible():
        return []
    maintenant = maintenant or datetime.now(timezone.utc)
    chemin = donnees / FICHIER_ETAT if donnees is not None else None
    etat = _etat(chemin, maintenant)
    cache = memoire.lire(donnees, MEMOIRE, {}) if donnees is not None else {}
    par_sport = dict(cache.get("sports") or {}) if isinstance(cache, dict) else {}
    pause = _nombre_env(os.environ.get("PINNFEED_PAUSE_S"), PAUSE_S_DEFAUT)
    limite = int(_nombre_env(os.environ.get("PINNFEED_LIMITE_JOUR"), LIMITE_JOUR_DEFAUT))
    session = session or requests.Session()
    premiere = True
    bloque = _heure(etat.get("bloque_jusqu"))
    if bloque is not None and maintenant < bloque:
        ERREURS.append(f"refusé ({etat.get('motif')}) jusqu'à {etat['bloque_jusqu']}")
    hors_offre = etat.setdefault("hors_offre", {})
    actifs = [s for s in slugs() if hors_offre.get(s) != etat["jour"]]
    pause = pause_effective(pause, etat, len(actifs))
    RESUME["pause_s"] = round(pause)
    for slug in (slugs() if bloque is None or maintenant >= bloque else []):
        if hors_offre.get(slug) == etat["jour"]:
            continue
        dernier = _heure(etat["lus"].get(slug))
        if dernier is not None and (maintenant - dernier).total_seconds() < pause:
            continue
        if limite and etat["requetes"] >= limite:
            ERREURS.append("quota du jour atteint")
            break
        if not premiere:
            time.sleep(_nombre_env(os.environ.get("PINNFEED_ESPACEMENT_S"), ESPACEMENT_S_DEFAUT))
        premiere = False
        avant = RESUME["requetes"]
        lu = _lire(session, slug)
        etat["requetes"] += RESUME["requetes"] - avant
        etat["lus"][slug] = maintenant.isoformat(timespec="seconds")
        if lu is None:
            refus = RESUME.pop("refus", None) or {}
            if refus.get("code") == "sport_not_in_plan":   # pas dans l'offre : plus redemandé de la journée
                hors_offre[slug] = etat["jour"]
            elif refus.get("attente_s"):                    # ip_limit, rate_limited… : attente respectée
                if refus.get("code") == "bandwidth_quota":   # plafond du jour : la pause s'y ajuste dès demain
                    etat.update(plafond_requetes=etat["requetes"], plafond_le=etat["jour"])
                fin = maintenant + timedelta(seconds=min(refus["attente_s"], 86400))
                etat.update(bloque_jusqu=fin.isoformat(timespec="seconds"), motif=refus.get("code"))
                break
            continue
        recu = datetime.now(timezone.utc).isoformat(timespec="seconds")
        par_sport[slug] = {"as_of": lu[0], "lignes": lignes_evenements(lu[1], lu[0], recu)}
        RESUME["lus"].append(slug)
    lignes: list[dict] = []
    gardes = {}
    for slug, doc in par_sport.items():
        t = _heure(doc.get("as_of")) if isinstance(doc, dict) else None
        if t is None or (maintenant - t).total_seconds() > CACHE_MAX_S or slug not in slugs():
            continue
        gardes[slug] = doc
        lignes += [l for l in doc.get("lignes") or [] if isinstance(l, dict)]
        if slug not in RESUME["lus"]:
            RESUME["rejoues"].append(slug)
    if chemin is not None and RESUME["requetes"]:
        chemin.write_text(json.dumps(etat), encoding="utf-8")
    if donnees is not None and RESUME["lus"]:
        memoire.ecrire(donnees, MEMOIRE, {"sports": gardes})
    RESUME["lignes"] = len(lignes)
    RESUME["requetes_jour"] = etat["requetes"]
    return lignes


def _cle_marche(l: dict) -> tuple:
    return (str(l.get("match_id")), l.get("marche"), l.get("periode"), l.get("ligne"))


def _age_effectif(l: dict, maintenant: datetime) -> float | None:
    """Âge du prix au moment de la comparaison : maintenant − asOf (PinnFeed), ou âge du cache à la lecture plus le
    temps écoulé depuis (lecture directe) ; None si inconnu."""
    if l.get("flux") == "pinnfeed":
        t = _heure(l.get("as_of"))
        return (maintenant - t).total_seconds() if t is not None else None
    age = l.get("age_cache_s")
    if isinstance(age, bool) or not isinstance(age, (int, float)):
        return None
    recu = _heure(l.get("collecte_recue"))
    return age + max(0.0, (maintenant - recu).total_seconds()) if recu is not None else float(age)


def fusionner(pin: list[dict], pf: list[dict], maintenant: datetime | None = None) -> tuple[list[dict], dict]:
    """Lignes Pinnacle du cycle : pour chaque marché (match, marché, période, ligne), la lecture PinnFeed si elle
    est plus fraîche que la lecture directe (ou si le direct n'a pas ce marché), sinon la lecture directe.
    Un match lu des deux côtés garde la compétition et les équipes de la lecture directe. La nuit du 08/12/2026, la
    dérive signalait « football RESULTAT_1N2 MATCH (0 % des matchs) » de minuit à 9 h UTC (fin du quota PinnFeed)
    alors que des paris 1N2 sortaient sur des prix PinnFeed : cause probable, le 1N2, toujours repris de PinnFeed,
    portait le nom de compétition de PinnFeed et sortait des compétitions habituelles de la mesure."""
    maintenant = maintenant or datetime.now(timezone.utc)
    identites: dict[str, dict] = {}
    for l in pin:
        if l.get("ligue") and str(l.get("match_id")) not in identites:
            identites[str(l.get("match_id"))] = {c: l.get(c) for c in ("ligue", "domicile", "exterieur") if l.get(c)}
    for l in pf:
        l.update(identites.get(str(l.get("match_id")), {}))
    for l in pf:
        age = _age_effectif(l, maintenant)
        l["age_cache_s"] = int(age) if age is not None else None
        l["cote_perimee"] = pinnacle.est_perimee(l["age_cache_s"], l.get("debut"), maintenant)
    age_pf: dict[tuple, float] = {}
    for l in pf:
        a = l["age_cache_s"]
        if a is not None:
            k = _cle_marche(l)
            age_pf[k] = min(a, age_pf.get(k, a))
    age_direct: dict[tuple, float] = {}
    for l in pin:
        a = _age_effectif(l, maintenant)
        k = _cle_marche(l)
        if a is not None and k in age_pf:
            age_direct[k] = min(a, age_direct.get(k, a))
    retenus = {k for k, a in age_pf.items() if a < age_direct.get(k, float("inf"))}
    out = [l for l in pin if _cle_marche(l) not in retenus] + [l for l in pf if _cle_marche(l) in retenus]
    ages = sorted(age_pf[k] for k in retenus)
    return out, {"marches_pinnfeed": len(retenus), "marches_lus": len(age_pf),
                 "age_median_s": ages[len(ages) // 2] if ages else None}
