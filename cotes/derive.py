"""Dérive des sources directes : une source qui répond encore, mais plus comme d'habitude.

La surveillance (cotes/surveillance.py) voit une source qui tombe ou qui refuse. Elle ne voit pas une source lue
« sans erreur » dont le contenu a changé : format modifié, libellés renommés, cache figé. Ce module compare chaque
source à sa propre habitude récente, cycle après cycle, sur quatre signaux :

- ``volume`` : cotes (ou matchs) sous ``CHUTE_VOLUME`` de l'habituel ; une lecture vide sans erreur en fait partie ;
- ``marche`` : un marché d'un sport (« football TOTAL MATCH ») presque disparu, mesuré par la part des matchs qui
  l'ont parmi ceux des compétitions où il est d'habitude proposé (le nombre de matchs du jour ne joue donc pas, ni
  l'absence d'une compétition : chez PMU, les marchés NBA ne sont pas jugés la nuit, quand la NBA joue en direct et
  sort de la liste d'avant-match) ;
- ``inconnus`` : part d'offres qu'aucun traducteur ne reconnaît (cotes/inconnus.py) en forte hausse ;
- ``figees`` : aucune cote de la source n'a changé depuis ``FIGEES_MIN`` minutes (bookmakers français seulement, les
  seuls dont l'historique a permis de régler le seuil : docs/durer.md).

L'habitude d'une série est une moyenne glissante exponentielle (mémoire ``TAU_MIN``). Elle n'est jugée qu'après
``RODAGE_MIN`` d'apprentissage, et une anomalie ne compte qu'après ``DUREE_MIN``. Pendant l'anomalie l'habitude ne
bouge pas ; au bout de ``ADOPTION_MIN`` le nouveau niveau devient l'habitude (changement durable, déjà signalé).
Tout est en minutes, jamais en cycles : mêmes durées sur GitHub (5 min) et sur le serveur en direct (1 min).

L'état vit dans la mémoire de travail (cotes/memoire.py, ``derive_sources``), hors de la branche « donnees » ;
perdu, il se réapprend en une heure. Une anomalie marque l'étape « dégradée » (page Santé, journal d'incidents) et
envoie un message Pushover, une fois par source et par signal. Aucun pari n'est bloqué. Ne lève jamais.
"""
from __future__ import annotations

import math
import os
import zlib
from collections import defaultdict
from datetime import datetime, timedelta
from urllib.request import urlopen

from . import memoire
from .echecs import alerter_pushover
from .temps import instant_utc

FICHIER = "derive_sources"
PREFIXE = "dérive : "
TAU_MIN = 60.0
RODAGE_MIN = 60.0
DUREE_MIN = 15.0
ADOPTION_MIN = 360.0
PERIME_MIN = 360.0                  # série plus mise à jour depuis : réapprise
OUBLI_MIN = 3 * 1440.0              # marché plus vu depuis : oublié
CHUTE_VOLUME = 0.5
LIGNES_MIN = 50                     # habitude en dessous : trop peu pour juger une chute
CHUTE_COUVERTURE = 0.3              # marché présent sur moins de 30 % de sa part habituelle des matchs
COUVERTURE_MIN = 0.3                # seuls les marchés habituellement présents sur 30 % des matchs du sport
MATCHS_MIN = 10                     # matchs du sport chez la source pour mesurer ses marchés
# Marchés de période (quart-temps, mi-temps…) : seuls les matchs qui commencent dans PROCHE_PERIODES_H heures comptent.
# Pinnacle et PMU ne les affichent qu'à l'approche du match : la nuit, quand la NBA du soir joue en direct, les matchs
# NBA du lendemain restent sans quart-temps, et la dérive signalait « basket HANDICAP QT1 » ou « TOTAL_DOM MT1 »
# disparus toutes les nuits (Pinnacle les 21, 23, 24 et 25/11/2026, de 1 h à 9 h UTC ; PMU les 19 et 20/11).
PROCHE_PERIODES_H = 6.0
HABITUEL_LIGUE = 0.5                # compétition retenue pour un marché s'il y couvre la moitié des matchs
HAUSSE_INCONNUS = 2.0               # part d'offres non reconnues doublée…
INCONNUS_PLANCHER = 0.10            # … et en hausse d'au moins 10 points
LIGNES_FIGEES_MIN = 200
# Plus longue durée sans aucun changement de cote, hors panne connue, du 30/10 au 14/11/2026 : Betclic 5 min,
# NetBet 15 min, OlyBet moins de 5 min, Unibet moins de 30 min, Winamax 111 min (nuit). PMU : 45 min, sauf deux
# épisodes de 75 min, dont celui du 10/11 de 08:15 à 09:30 UTC, en journée, pendant que Betclic et Winamax
# bougeaient et sans incident au journal : c'est le cas à attraper, d'où 60 min. Vbet (lu depuis le 30/11/2026, pas
# encore mesuré) : le seuil d'OlyBet, même plateforme BetConstruct.
FIGEES_MIN = {"betclic": 45.0, "netbet": 45.0, "olybet": 45.0, "pmu": 60.0, "unibet-fr": 90.0, "vbet": 45.0,
              "winamax": 150.0}
# source (champ « bookmaker » des cotes) -> étape du journal de cycle
ETAPES = {"pmu": "pmu_direct", "winamax": "winamax_direct", "betclic": "betclic_direct", "unibet-fr": "unibet_direct",
          "olybet": "olybet", "vbet": "vbet", "netbet": "netbet", "pinnacle": "pinnacle", "polymarket": "polymarket",
          "matchbook": "matchbook", "smarkets": "smarkets"}
NOMS = {"pmu": "PMU", "winamax": "Winamax", "betclic": "Betclic", "unibet-fr": "Unibet", "olybet": "OlyBet",
        "vbet": "Vbet", "netbet": "NetBet", "pinnacle": "Pinnacle", "polymarket": "Polymarket", "matchbook": "Matchbook",
        "smarkets": "Smarkets"}
_MASQUE = (1 << 64) - 1


def _proche(ligne: dict, maintenant: datetime | None) -> bool:
    if maintenant is None:
        return True
    debut = instant_utc(ligne.get("debut"))
    return debut is None or debut <= maintenant + timedelta(hours=PROCHE_PERIODES_H)


def mesurer(lignes, prix: bool = True, maintenant: datetime | None = None) -> dict:
    """Mesures d'une source sur un cycle : volume, matchs par sport, part des matchs qui ont chaque marché et, si
    ``prix``, une empreinte des prix indépendante de l'ordre (elle change dès qu'une cote change, apparaît ou
    disparaît). Avec ``maintenant``, les marchés de période ne sont mesurés que sur les matchs proches
    (``PROCHE_PERIODES_H``), rapportés aux matchs proches de leur compétition (``ligues_proches``)."""
    matchs, ligues, marches, somme, n = defaultdict(set), defaultdict(set), defaultdict(set), 0, 0
    proches = defaultdict(set)
    for l in lignes or ():
        if not isinstance(l, dict):
            continue
        n += 1
        match, sport, marche = l.get("match_id"), str(l.get("sport") or "?"), str(l.get("marche") or "?")
        ligue, periode = str(l.get("ligue") or "?"), str(l.get("periode") or "?")
        matchs[sport].add(match)
        ligues[(sport, ligue)].add(match)
        proche = _proche(l, maintenant)
        if proche:
            proches[(sport, ligue)].add(match)
        if not marche.startswith("JOUEUR:") and (proche or periode.startswith("MATCH")):
            marches[(sport, marche, periode, ligue)].add(match)
        if prix:
            texte = f"{match}|{marche}|{l.get('periode')}|{l.get('ligne')}|{l.get('issue')}|{l.get('joueur')}|{l.get('cote')}"
            somme = (somme + zlib.crc32(texte.encode("utf-8", "replace")) * 2654435761) & _MASQUE
    sports = {s: len(m) for s, m in matchs.items()}
    # présence[marché][compétition] = matchs qui l'ont ; ligues[sport][compétition] = matchs de la compétition
    presence, par_ligue, par_ligue_proche = defaultdict(dict), defaultdict(dict), defaultdict(dict)
    for (sport, ligue), m in ligues.items():
        if sports[sport] >= MATCHS_MIN:
            par_ligue[sport][ligue] = len(m)
    for (sport, ligue), m in proches.items():
        if sports[sport] >= MATCHS_MIN:
            par_ligue_proche[sport][ligue] = len(m)
    for (sport, marche, periode, ligue), m in marches.items():
        if sports[sport] >= MATCHS_MIN:
            presence[f"{sport} {marche} {periode}"][ligue] = len(m)
    return {"lignes": n, "matchs": sum(sports.values()), "sports": sports, "empreinte": somme,
            "ligues": dict(par_ligue), "ligues_proches": dict(par_ligue_proche), "presence": dict(presence)}


def _minutes(depuis, maintenant: datetime) -> float | None:
    try:
        return (maintenant - datetime.fromisoformat(str(depuis))).total_seconds() / 60
    except (TypeError, ValueError):
        return None


def _serie(s, valeur: float, maintenant: datetime, hausse: bool, facteur: float, plancher: float = 0.0,
           minimum: float = 0.0) -> tuple[dict, bool]:
    """(état suivant de la série, anomalie établie depuis au moins ``DUREE_MIN``)."""
    iso = maintenant.isoformat(timespec="seconds")
    ecoule = _minutes((s or {}).get("vu"), maintenant)
    appris = _minutes((s or {}).get("debut"), maintenant)
    if not s or ecoule is None or appris is None or not 0 <= ecoule <= PERIME_MIN or not isinstance(s.get("ref"), (int, float)):
        return {"ref": round(float(valeur), 4), "debut": iso, "vu": iso}, False
    ref = float(s["ref"])
    suivant = {"ref": ref, "debut": s["debut"], "vu": iso}
    anormal = appris >= RODAGE_MIN and ref >= minimum and (
        valeur > max(ref * facteur, ref + plancher) if hausse else valeur < ref * facteur)
    if anormal:
        depuis = s.get("anomalie") or iso
        duree = _minutes(depuis, maintenant) or 0.0
        if duree >= ADOPTION_MIN:
            suivant["ref"] = round(float(valeur), 4)
            return suivant, False
        suivant["anomalie"] = depuis
        return suivant, duree >= DUREE_MIN
    suivant["ref"] = round(ref + (1 - math.exp(-ecoule / TAU_MIN)) * (valeur - ref), 4)
    return suivant, False


def _nombre(n: float) -> str:
    return f"{n:,.0f}".replace(",", " ")


def _juger_source(source: str, e: dict, m: dict, maintenant: datetime) -> tuple[dict, list[dict]]:
    iso = maintenant.isoformat(timespec="seconds")
    series, constats = dict(e.get("series") or {}), []

    def juger(nom, valeur, **regles):
        series[nom], actif = _serie(series.get(nom), valeur, maintenant, **regles)
        return series[nom] if actif else None

    volume = juger("lignes", m["lignes"], hausse=False, facteur=CHUTE_VOLUME, minimum=LIGNES_MIN)
    matchs = juger("matchs", m["matchs"], hausse=False, facteur=CHUTE_VOLUME, minimum=MATCHS_MIN)
    for nom, s, valeur, mot in (("volume", volume, m["lignes"], "cotes"), ("volume", matchs, m["matchs"], "matchs")):
        if s and not any(c["genre"] == nom for c in constats):
            constats.append({"genre": nom, "depuis": s["anomalie"],
                             "detail": f"{_nombre(valeur)} {mot}, {_nombre(s['ref'])} d'habitude"})
    disparus, presence = [], m.get("presence") or {}
    for cle in {k[2:] for k in series if k.startswith("c:")} | set(presence):
        sport = cle.split(" ")[0]
        if m["sports"].get(sport, 0) < MATCHS_MIN:
            continue                    # sport presque absent ce cycle : ses marchés ne sont pas jugés
        # Compétitions où le marché est d'habitude proposé : seuls leurs matchs comptent.
        # Marché de période : rapporté aux matchs proches de sa compétition (mesurer, PROCHE_PERIODES_H).
        periode = cle.rsplit(" ", 1)[-1]
        base = "ligues" if periode.startswith("MATCH") or "ligues_proches" not in m else "ligues_proches"
        avant, ici, du_sport = series.get("c:" + cle) or {}, presence.get(cle) or {}, (m.get(base) or {}).get(sport) or {}
        habituelles = set(avant.get("ligues") or ()) | {
            l for l, k in ici.items() if du_sport.get(l) and k >= HABITUEL_LIGUE * du_sport[l]}
        total = sum(du_sport.get(l, 0) for l in habituelles)
        if total < MATCHS_MIN:          # ses compétitions sont absentes ce cycle (pas encore affichées, en direct)
            if habituelles:
                series["c:" + cle] = {**avant, "ligues": sorted(habituelles), "vu": iso}
            continue
        part = round(sum(ici.get(l, 0) for l in habituelles) / total, 4)
        s = juger("c:" + cle, part, hausse=False, facteur=CHUTE_COUVERTURE, minimum=COUVERTURE_MIN)
        series["c:" + cle]["ligues"] = sorted(habituelles)
        if s:
            disparus.append((s["anomalie"], cle, part, s["ref"]))
    if disparus:
        disparus.sort()
        liste = ", ".join(f"{cle} ({part:.0%} des matchs, {ref:.0%} d'habitude)" for _, cle, part, ref in disparus[:3])
        constats.append({"genre": "marche", "depuis": disparus[0][0],
                         "detail": f"{len(disparus)} marché{'s' if len(disparus) > 1 else ''} presque "
                                   f"disparu{'s' if len(disparus) > 1 else ''} : {liste}"})
    if m.get("inconnus") is not None:
        total = m["inconnus"] + m["lignes"]
        part = m["inconnus"] / total if total else 0.0
        s = juger("inconnus", part, hausse=True, facteur=HAUSSE_INCONNUS, plancher=INCONNUS_PLANCHER)
        if s:
            frequents = ", ".join(f"« {lib} » ×{n}" for lib, n in (m.get("frequents") or [])[:3])
            constats.append({"genre": "inconnus", "depuis": s["anomalie"],
                             "detail": f"{part:.0%} d'offres non reconnues, {s['ref']:.0%} d'habitude"
                                       + (f" : {frequents}" if frequents else "")})
    for nom in [k for k, s in series.items() if (_minutes(s.get("vu"), maintenant) or 0) > OUBLI_MIN]:
        del series[nom]
    prix = dict(e.get("prix") or {})
    absence = _minutes(e.get("vu"), maintenant)
    if prix.get("empreinte") != m["empreinte"] or absence is None or absence > 4 * DUREE_MIN:
        prix = {"empreinte": m["empreinte"], "change": iso}     # retour de panne : l'horloge repart
    elif source in FIGEES_MIN and m["lignes"] >= LIGNES_FIGEES_MIN:
        duree = _minutes(prix.get("change"), maintenant) or 0.0
        if duree >= FIGEES_MIN[source]:
            constats.append({"genre": "figees", "depuis": prix["change"],
                             "detail": f"aucune cote n'a changé depuis {duree:.0f} min ({_nombre(m['lignes'])} cotes)"})
    alertes = {g: t for g, t in (e.get("alertes") or {}).items() if any(c["genre"] == g for c in constats)}
    for c in constats:
        c["nouveau"] = c["genre"] not in alertes
        alertes.setdefault(c["genre"], iso)
    return {"series": series, "prix": prix, "alertes": alertes, "vu": iso}, constats


def suivre(etat: dict, mesures: dict[str, dict], maintenant: datetime) -> tuple[dict, dict[str, list[dict]]]:
    """(état suivant, {source: constats}). Une source non mesurée ce cycle (panne, coupée) garde son état. Pur."""
    etat = etat if isinstance(etat, dict) else {}
    suivant, constats = {k: v for k, v in etat.items() if k not in mesures}, {}
    for source, m in mesures.items():
        avant = etat.get(source) if isinstance(etat.get(source), dict) else {}
        suivant[source], vus = _juger_source(source, avant, m, maintenant)
        if vus:
            constats[source] = vus
    return suivant, constats


# Sources jouées (références et bookmakers de STRATEGIE.md) : seules celles-ci déclenchent une alerte Pushover
# et un incident de dérive. Les sources observées (Smarkets, OlyBet, Vbet) restent mesurées dans ``constats`` sans bruit.
SOURCES_ALERTEES = frozenset({"pinnacle", "polymarket", "matchbook", "pmu", "unibet-fr", "netbet", "betclic", "winamax"})


def messages(constats: dict[str, list[dict]]) -> dict[str, list[str]]:
    """{étape du journal: [texte]} pour marquer les étapes dégradées (page Santé, journal d'incidents)."""
    return {ETAPES[s]: [PREFIXE + c["detail"] for c in vus]
            for s, vus in constats.items() if s in ETAPES and s in SOURCES_ALERTEES}


def envoyer(constats: dict[str, list[dict]], env=None, ouvrir=urlopen) -> bool:
    """Un message Pushover pour les constats nouveaux des sources jouées. Faux si rien n'est parti."""
    lignes = [f"{NOMS.get(s, s)} : {c['detail']} (depuis {str(c['depuis'])[11:16]} UTC)"
              for s, vus in constats.items() if s in SOURCES_ALERTEES for c in vus if c.get("nouveau")]
    if not lignes:
        return False
    return alerter_pushover(f"Source qui dérive ({len(lignes)})", "\n".join(lignes), env, ouvrir)


def mesures_du_cycle(etapes: dict, lignes_par_source: dict[str, list], releve_inconnus: dict | None = None,
                    maintenant: datetime | None = None) -> dict:
    """Mesures des sources lues normalement ce cycle. Étape en panne, coupée ou servie depuis un cache : pas de
    mesure (la panne est déjà suivie ailleurs, et une lecture en mémoire ne dit rien de la source)."""
    out = {}
    for source, nom in ETAPES.items():
        v = (etapes or {}).get(nom)
        if not isinstance(v, dict) or not v.get("ok") or v.get("desactive") or v.get("cache"):
            continue
        m = mesurer(lignes_par_source.get(source) or [], prix=source in FIGEES_MIN, maintenant=maintenant)
        if source in FIGEES_MIN:            # bookmakers français : les seuls à noter leurs marchés non reconnus
            releve = (releve_inconnus or {}).get(source) or {}
            m["inconnus"] = sum(releve.values())
            m["frequents"] = sorted(releve.items(), key=lambda kv: -kv[1])[:3]
        out[source] = m
    return out


def mettre_a_jour(donnees, mesures: dict[str, dict], maintenant: datetime, env=None, ouvrir=urlopen) -> dict:
    """Lit l'état, juge le cycle, alerte, réécrit l'état. Rend le résumé publié dans le journal de cycle."""
    try:
        etat = memoire.lire(donnees, FICHIER, {}, ancien_aussi=False)
        suivant, constats = suivre(etat, mesures, maintenant)
        nouveaux = sum(1 for s, vus in constats.items() if s in SOURCES_ALERTEES for c in vus if c.get("nouveau"))
        envoye = bool(nouveaux) and envoyer(constats, env, ouvrir)
        if nouveaux and not envoye:         # pas parti : nouvel essai au cycle suivant
            for source, vus in constats.items():
                if source not in SOURCES_ALERTEES:
                    continue
                for c in vus:
                    if c.get("nouveau"):
                        suivant[source]["alertes"].pop(c["genre"], None)
        memoire.ecrire(donnees, FICHIER, suivant, retirer_ancien=False)
        return {"sources": len(mesures), "constats": constats, "etapes": messages(constats), "alerte_envoyee": envoye}
    except Exception as e:  # noqa: BLE001
        return {"sources": 0, "constats": {}, "etapes": {}, "erreur": type(e).__name__}
