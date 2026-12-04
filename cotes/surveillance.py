"""Suivi de santé : repère une source de cotes tombée pour de bon (et son retour), sans rien envoyer.

Une panne d'un seul cycle (coupure réseau) ou une lecture partielle « budget » (prévue, la suite est gardée en
cache) ne préviennent pas : il faut SEUIL_CYCLES cycles de suite. L'état (dont le dernier message) est dans donnees/sante_alertes.json.
Ne lève jamais : la surveillance ne doit pas arrêter la collecte.
"""
from __future__ import annotations

import os

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ETAT = "sante_alertes.json"
INCIDENTS = "sante_incidents.json"  # journal des 24 dernières heures, affiché sur la page Santé du site
HISTORIQUE = "sante_historique.json"  # archive sans limite de durée : un incident y entre dès qu'il est terminé
GARDE_INCIDENTS = timedelta(hours=24)
MAX_HISTORIQUE = 5000
MAX_TERMINES = 60
def _facteur_cadence() -> float:
    """Seuils pensés pour un cycle toutes les ~5 minutes (GitHub). Le serveur en direct (CYCLE_MINUTES=1) tourne plus
    vite : les seuils sont multipliés d'autant pour garder les mêmes durées (alerte après ~10 min, refus après ~15)."""
    try:
        minutes = float(os.environ.get("CYCLE_MINUTES", "5") or 5)
    except ValueError:
        return 1.0
    return max(1.0, 5.0 / minutes) if minutes > 0 else 1.0


SEUIL_REFUS = round(3 * _facteur_cadence())      # cycles de suite avant qu'un refus 403/429 devienne un incident
SEUIL_CYCLES = round(2 * _facteur_cadence())     # cycles de suite avant d'alerter
RAPPEL = timedelta(hours=3)         # une panne qui dure est rappelée
SURVEILLEES_DEGRADE = {"pinnacle", "winamax_direct", "betclic_direct", "unibet_direct", "pmu_direct", "olybet", "vbet"}
DERIVE = "dérive : "               # préfixe posé par cotes/derive.py (même valeur que derive.PREFIXE)
BENINS = ("budget", "HTTP 403", "HTTP 429")   # lecture partielle prévue, refus avec reprise ou quota : pas une alerte


def noms(nom: str) -> str:
    return nom.replace("_direct", "").capitalize()


def problemes(etapes: dict) -> dict[str, tuple[str, str]]:
    """{étape: (niveau, détail)} pour les étapes de cotes en panne ou durablement dégradées."""
    out = {}
    for nom, v in etapes.items():
        if nom.startswith("resultats_") or v.get("desactive"):
            continue
        if not v.get("ok"):
            erreurs = v.get("erreurs") or [v.get("erreur") or "arrêtée"]
            out[nom] = ("panne", str(erreurs[0])[:80])
        elif v.get("degrade"):
            erreurs = [str(e) for e in (v.get("erreurs") or [])]
            derive = [e for e in erreurs if e.startswith(DERIVE)]     # cotes/derive.py : toutes les sources
            # Le détail est la première erreur non bénigne : du 20 au 26/11/2026, 163 cycles d'alerte Pinnacle
            # affichaient « sport N matchups : HTTP 403 » (bénin à lui seul) et cachaient la vraie cause.
            graves = [e for e in erreurs if not any(b in e for b in BENINS)]
            if derive:
                out[nom] = ("alerte", derive[0][:80])
            elif nom in SURVEILLEES_DEGRADE and graves:
                out[nom] = ("alerte", graves[0][:80])
    return out


def constats(etapes: dict) -> dict[str, tuple[str, str, str]]:
    """{étape: (niveau, genre, détail)} pour le journal d'incidents.

    Plus large que `problemes` : un refus 403/429 est relevé (genre « refus ») car il doit se voir sur la page
    Santé s'il dure. Le budget dépassé reste ignoré (limite de temps chronique, traitée à part)."""
    out = {nom: (niveau, "panne" if niveau == "panne" else "alerte", detail)
           for nom, (niveau, detail) in problemes(etapes).items()}
    for nom, v in etapes.items():
        if nom in out or nom.startswith("resultats_") or v.get("desactive") or not v.get("ok") or not v.get("degrade"):
            continue
        erreurs = [str(e) for e in (v.get("erreurs") or [])]
        refus = [e for e in erreurs if "HTTP 403" in e or "HTTP 429" in e]
        if nom in SURVEILLEES_DEGRADE and refus:
            codes = sorted({c for c in ("403", "429") if any(f"HTTP {c}" in e for e in refus)})
            out[nom] = ("alerte", "refus", f"Refus HTTP {', '.join(codes)} sur {len(refus)} requête{'s' if len(refus) > 1 else ''}")
    return out


def journal_incidents(etapes: dict, ancien: dict, maintenant: datetime) -> dict:
    """Met à jour le journal : {"en_cours": {étape: incident}, "termines": [incident, …]} sur 24 h.

    Un incident garde son début, son nombre de cycles et son dernier détail. Il se termine quand l'étape va
    mieux (ou, pour un refus, ne se répète plus). Un refus n'est « visible » qu'à partir de SEUIL_REFUS cycles."""
    ancien = ancien if isinstance(ancien, dict) else {}
    avant = ancien.get("en_cours") if isinstance(ancien.get("en_cours"), dict) else {}
    termines = [t for t in (ancien.get("termines") if isinstance(ancien.get("termines"), list) else [])
                if isinstance(t, dict)]
    maintenant_iso = maintenant.isoformat(timespec="seconds")
    courants, en_cours = constats(etapes), {}
    for nom, (niveau, genre, detail) in courants.items():
        vu = avant.get(nom) if isinstance(avant.get(nom), dict) else {}
        meme = vu and vu.get("genre") == genre
        en_cours[nom] = {"source": noms(nom), "niveau": niveau, "genre": genre, "detail": detail,
                         "debut": vu["debut"] if meme else maintenant_iso,
                         "cycles": vu.get("cycles", 0) + 1 if meme else 1, "dernier": maintenant_iso}
        if vu and not meme:
            termines.append({**vu, "fin": maintenant_iso})
    for nom, vu in avant.items():
        if nom not in courants and isinstance(vu, dict):
            termines.append({**vu, "fin": maintenant_iso})
    limite = maintenant - GARDE_INCIDENTS
    gardes = []
    for t in termines:
        try:
            fin = datetime.fromisoformat(str(t.get("fin")))
        except ValueError:
            continue
        visible = t.get("genre") != "refus" or t.get("cycles", 0) >= SEUIL_REFUS
        if fin >= limite and visible:
            gardes.append(t)
    return {"mis_a_jour": maintenant_iso, "en_cours": en_cours, "termines": gardes[-MAX_TERMINES:]}


def archiver(incidents: dict, ancien: dict, maintenant: datetime) -> dict:
    """Ajoute à l'archive les incidents terminés pas encore archivés et compte les cycles du jour.

    {"mis_a_jour", "incidents": [incident, …], "jours": {"AAAA-MM-JJ": {"cycles": n, "cycles_en_incident": n}}}.
    Les incidents sont rangés par date de début ; un incident terminé n'est archivé qu'une fois (source + début)."""
    ancien = ancien if isinstance(ancien, dict) else {}
    liste = [i for i in (ancien.get("incidents") if isinstance(ancien.get("incidents"), list) else []) if isinstance(i, dict)]
    vus = {(i.get("source"), i.get("debut")) for i in liste}
    liste += [t for t in incidents.get("termines", []) if (t.get("source"), t.get("debut")) not in vus]
    liste.sort(key=lambda i: str(i.get("debut")))
    jours = ancien.get("jours") if isinstance(ancien.get("jours"), dict) else {}
    jour = maintenant.astimezone(timezone.utc).date().isoformat()
    cumul = dict(jours.get(jour) or {}) if isinstance(jours.get(jour), dict) else {}
    cumul["cycles"] = cumul.get("cycles", 0) + 1
    cumul["cycles_en_incident"] = cumul.get("cycles_en_incident", 0) + (1 if incidents.get("en_cours") else 0)
    return {"mis_a_jour": maintenant.isoformat(timespec="seconds"), "incidents": liste[-MAX_HISTORIQUE:],
            "jours": {**jours, jour: cumul}}


# Sources jouées dont une panne prolongée (ou son rétablissement) mérite une alerte Pushover.
# Les sources observées (OlyBet, Vbet, Smarkets, Betfair, FanDuel, DraftKings) restent sur la page Santé sans alerter.
CRITIQUES_PUSHOVER = frozenset({"pinnacle", "polymarket", "matchbook", "pmu_direct", "unibet_direct",
                                "netbet", "betclic_direct", "winamax_direct"})
DUREE_PANNE_ALERTE_S = {"pinnacle": 15 * 60}
DUREE_PANNE_DEFAUT_S = 30 * 60


def _duree_s(depuis, maintenant: datetime) -> float:
    try:
        return max(0.0, (maintenant - datetime.fromisoformat(str(depuis))).total_seconds())
    except (TypeError, ValueError):
        return 0.0


def evaluer(etapes: dict, ancien: dict, maintenant: datetime) -> tuple[dict, list[tuple[str, str, str]]]:
    """(nouvel état, messages [(titre, corps, priorité)])."""
    courants, nouvel, messages = problemes(etapes), {}, []
    iso = maintenant.isoformat(timespec="seconds")
    for nom, (niveau, detail) in courants.items():
        vu = ancien.get(nom, {})
        n = vu.get("cycles", 0) + 1
        debut = vu.get("debut") if vu.get("niveau") == niveau and vu.get("debut") else iso
        duree_s = _duree_s(debut, maintenant)
        seuil_duree = DUREE_PANNE_ALERTE_S.get(nom, DUREE_PANNE_DEFAUT_S)
        atteint = n >= SEUIL_CYCLES or (niveau == "panne" and nom in CRITIQUES_PUSHOVER and n >= 2 and duree_s >= seuil_duree)
        envoye = vu.get("envoye")
        a_envoyer = atteint and (
            not envoye or vu.get("niveau") != niveau or maintenant - datetime.fromisoformat(envoye) >= RAPPEL)
        if a_envoyer:
            envoye = iso
            mot = "en panne" if niveau == "panne" else "en alerte"
            minutes = int(round(duree_s / 60))
            suffixe = f" ({minutes} min)" if minutes >= 1 else ""
            messages.append((f"{noms(nom)} {mot}", f"{detail}\n{n} cycles de suite{suffixe}",
                             "high" if niveau == "panne" else "default"))
        nouvel[nom] = {"niveau": niveau, "cycles": n, "debut": debut, "envoye": envoye}
    for nom, vu in ancien.items():
        if nom not in courants and vu.get("envoye"):
            messages.append((f"{noms(nom)} rétablie", "Lecture normale", "default"))
    return nouvel, messages


def _envoyer_pannes(messages: list[tuple[str, str, str]], ancien: dict, nouvel: dict,
                    env=None, ouvrir=None) -> int:
    """Envoie sur Pushover les pannes prolongées (et rétablissements de panne) des sources jouées."""
    from urllib.request import urlopen
    from .echecs import alerter_pushover
    ouvrir = ouvrir or urlopen
    critiques = {noms(c) for c in CRITIQUES_PUSHOVER}
    n_envoyes = 0
    for titre, corps, priorite in messages:
        source = titre.split(" ", 1)[0]
        if source not in critiques:
            continue
        est_panne = priorite == "high"
        est_retour_panne = titre.endswith("rétablie") and any(
            noms(k) == source and isinstance(v, dict) and v.get("niveau") == "panne"
            for k, v in ancien.items() if k not in nouvel
        )
        if not (est_panne or est_retour_panne):
            continue
        if alerter_pushover(titre, corps, env, ouvrir):
            n_envoyes += 1
    return n_envoyes


def surveiller(donnees: Path, etapes: dict, maintenant: datetime | None = None,
               env=None, ouvrir=None) -> dict:
    try:
        maintenant = maintenant or datetime.now(timezone.utc)
        chemin = donnees / ETAT
        try:
            ancien = json.loads(chemin.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            ancien = {}
        ancien_dict = ancien if isinstance(ancien, dict) else {}
        nouvel, messages = evaluer(etapes, ancien_dict, maintenant)
        try:
            ancien_i = json.loads((donnees / INCIDENTS).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            ancien_i = {}
        incidents = journal_incidents(etapes, ancien_i, maintenant)
        try:
            ancien_h = json.loads((donnees / HISTORIQUE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            ancien_h = {}
        tmp_h = (donnees / HISTORIQUE).with_suffix(".tmp")
        tmp_h.write_text(json.dumps(archiver(incidents, ancien_h, maintenant), ensure_ascii=False, indent=1), encoding="utf-8")
        tmp_h.replace(donnees / HISTORIQUE)
        tmp_i = (donnees / INCIDENTS).with_suffix(".tmp")
        tmp_i.write_text(json.dumps(incidents, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp_i.replace(donnees / INCIDENTS)
        tmp = chemin.with_suffix(".tmp")
        tmp.write_text(json.dumps(nouvel, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(chemin)
        envoyees = _envoyer_pannes(messages, ancien_dict, nouvel, env, ouvrir) if messages else 0
        res = {"problemes": len(nouvel), "messages": [titre for titre, _, _ in messages]}
        if envoyees:
            res["pushover_envoyees"] = envoyees
        return res
    except Exception as e:  # noqa: BLE001
        return {"erreur": type(e).__name__}
