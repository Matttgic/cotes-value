"""Bankroll automatique des alertes Pushover (docs/strategie-optimisee.md, « Bankroll automatique »).

Le système ne voit pas les comptes chez les bookmakers : il suppose que chaque alerte envoyée est jouée à la mise
affichée. Départ : ``PUSHOVER_BANKROLL`` ; chaque alerte envoyée est notée (``bankroll.json``), et son gain est ajouté
quand le pari est réglé (gain du pari ramené à la mise jouée). Changer ``PUSHOVER_BANKROLL`` repart de ce chiffre :
c'est ainsi qu'on recale la bankroll sur la réalité. ``PUSHOVER_BANKROLL_AUTO=non`` coupe le calcul (mises sur
``PUSHOVER_BANKROLL``).

Bankroll de mise (celle qui sert au calcul des mises), règle asymétrique :
- elle **baisse tout de suite** quand la bankroll calculée passe 10 % sous elle (elle prend alors cette valeur) ;
- elle **monte par paliers de +20 %**, seulement quand la bankroll calculée atteint le palier suivant.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

FICHIER = "bankroll.json"
BAISSE = 0.90           # sous 90 % de la bankroll de mise : on la ramène à la bankroll calculée
PALIER = 1.20           # palier de hausse
OUBLI_JOURS = 10        # alerte sans pari retrouvé après ce délai : retirée sans gain (aucun résultat inventé)
HISTORIQUE_MAX = 300
EN_COURS = ("en_cours", "a_regler")


def _nombre(x) -> float | None:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and x == x else None


def depart(env) -> float:
    from cotes.alertes.pushover import _bankroll
    return _bankroll(env)


def actif(env) -> bool:
    return str(env.get("PUSHOVER_BANKROLL_AUTO", "") or "oui").strip().lower() not in ("non", "off", "0", "false")


def lire(donnees: Path) -> dict:
    try:
        etat = json.loads((donnees / FICHIER).read_text())
        return etat if isinstance(etat, dict) else {}
    except (OSError, ValueError):
        return {}


def ecrire(donnees: Path, etat: dict) -> None:
    from cotes.depot.json_io import ecrire_json
    ecrire_json(donnees / FICHIER, etat)


def bankroll_de_mise(bankroll: float, actuelle: float) -> float:
    """Règle asymétrique : baisse immédiate sous 90 %, hausse par paliers de +20 %."""
    if bankroll < actuelle * BAISSE:
        return round(bankroll, 2)
    while bankroll >= actuelle * PALIER:
        actuelle *= PALIER
    return round(actuelle, 2)


def mettre_a_jour(etat: dict, paris: list[dict], env, maintenant: datetime) -> dict:
    """Recale sur ``PUSHOVER_BANKROLL`` s'il a changé, ajoute les gains des alertes réglées, applique la règle de
    mise. Renvoie l'état (modifié sur place, ou neuf)."""
    from cotes.notifications import empreinte_prix
    d = depart(env)
    if _nombre(etat.get("depart")) != d:
        etat.clear()
        etat.update({"depart": d, "depart_le": maintenant.isoformat(timespec="seconds"), "bankroll": d,
                     "mise_sur": d, "ouvertes": {}, "historique": []})
    etat.setdefault("ouvertes", {})
    etat.setdefault("historique", [])
    ouvertes = etat["ouvertes"]
    if ouvertes:
        regles = {}
        for p in paris:
            if p.get("statut") not in EN_COURS and _nombre(p.get("mise")) and _nombre(p.get("gain")) is not None:
                regles.setdefault(empreinte_prix(p), p)
        for aid, o in list(ouvertes.items()):
            p, mise = regles.get(aid), _nombre(o.get("mise")) or 0.0
            if p is not None:
                gain = round(mise * p["gain"] / p["mise"], 2)
            else:
                try:
                    trop_vieux = datetime.fromisoformat(o.get("le")) < maintenant - timedelta(days=OUBLI_JOURS)
                except (TypeError, ValueError):
                    trop_vieux = True
                if not trop_vieux:
                    continue
                gain = 0.0
            etat["bankroll"] = round(etat["bankroll"] + gain, 2)
            etat["historique"].append({**o, "id": aid, "gain": gain, "statut": p.get("statut") if p else "introuvable",
                                       "regle_le": maintenant.isoformat(timespec="seconds")})
            del ouvertes[aid]
        etat["historique"] = etat["historique"][-HISTORIQUE_MAX:]
    etat["mise_sur"] = bankroll_de_mise(etat["bankroll"], _nombre(etat.get("mise_sur")) or d)
    etat["maj"] = maintenant.isoformat(timespec="seconds")
    return etat


def resume(etat: dict) -> dict | None:
    """Ce que le site et le récapitulatif affichent ; None sans bankroll calculée."""
    b, d = _nombre(etat.get("bankroll")), _nombre(etat.get("depart"))
    if b is None or d is None:
        return None
    ouvertes = etat.get("ouvertes") or {}
    hist = etat.get("historique") or []
    return {"bankroll": round(b, 2), "depart": d, "depart_le": etat.get("depart_le"), "gain": round(b - d, 2),
            "mise_sur": _nombre(etat.get("mise_sur")) or d, "en_cours": len(ouvertes),
            "engage": round(sum(_nombre(o.get("mise")) or 0 for o in ouvertes.values()), 2),
            "regles": len(hist), "maj": etat.get("maj")}


def ligne(r: dict | None) -> str:
    """Une ligne de texte : « Bankroll 1 012 € (+12 € depuis le 19/11) · mises sur 1 000 € · 3 en cours (9 €) »."""
    if not r:
        return ""
    def eur(x):
        return f"{round(x):,}".replace(",", "\u202f") + " €"
    signe = "+" if r["gain"] >= 0 else "−"
    depuis = f" depuis le {r['depart_le'][8:10]}/{r['depart_le'][5:7]}" if r.get("depart_le") else ""
    texte = f"Bankroll {eur(r['bankroll'])} ({signe}{eur(abs(r['gain']))}{depuis}) · mises sur {eur(r['mise_sur'])}"
    if r["en_cours"]:
        texte += f" · {r['en_cours']} en cours ({eur(r['engage'])})"
    return texte


def plafonner(alertes: list[dict], bankroll: float, ouvertes: dict) -> list[dict]:
    """Alertes à envoyer sous les plafonds de mise (``simulation.PLAFOND_TICKET`` et ``PLAFOND_MATCH``, 04/12/2026) :
    le ticket (mise unitaire × mises) ne dépasse pas 5 % de ``bankroll``, ni l'engagé sur le même match (alertes en
    cours de ``ouvertes`` et alertes précédentes du lot, ``simulation.cles_match``). Mise unitaire réduite au besoin
    (``plafonnee``) ; une alerte dont le ticket réduit passerait sous ``MISE_MIN_JEU`` pour 1 000 € ne part pas. Les
    alertes sans mise Kelly (surebets, boosts…) passent telles quelles."""
    import math
    from cotes.alertes.pushover import BANKROLL_REFERENCE
    from cotes.recap_jouables import mise_arrondie
    from cotes.simulation import MISE_MIN_JEU, PLAFOND_MATCH, PLAFOND_TICKET, cles_match
    engages: list[tuple[set, float]] = []
    for o in ouvertes.values():
        if isinstance(o, dict) and o.get("match"):
            cles = {o["match"]} if isinstance(o["match"], str) else set(o["match"])   # str : alertes d'avant le 05/12
            engages.append((cles, _nombre(o.get("mise")) or 0.0))
    out = []
    for a in alertes:
        kelly = _nombre(a.get("mise_kelly"))
        if a.get("type") or not kelly or kelly <= 0 or bankroll <= 0:
            out.append(a)
            continue
        mises = a.get("mises") if isinstance(a.get("mises"), int) and not isinstance(a.get("mises"), bool) else 1
        mises = max(1, mises)
        cles = set(cles_match(a))
        deja = sum(m for c, m in engages if c & cles)
        plafond = min(PLAFOND_TICKET * bankroll, PLAFOND_MATCH * bankroll - deja)
        u_max = math.floor(round(plafond / mises, 6))
        if u_max < 1:
            continue
        u = mise_arrondie(kelly * bankroll / BANKROLL_REFERENCE) or 0
        if u > u_max:
            if u_max * mises < MISE_MIN_JEU * bankroll / BANKROLL_REFERENCE:
                continue
            a, u = {**a, "mise_kelly": u_max * BANKROLL_REFERENCE / bankroll, "plafonnee": True}, u_max
        engages.append((cles, u * mises))
        out.append(a)
    return out


def noter(etat: dict, alertes: list[dict], maintenant: datetime) -> None:
    """Note la mise affichée de chaque alerte envoyée (mise unitaire × nombre de stratégies cochées), comme
    ``webhook.message_ntfy``. Une alerte sans mise conseillée n'est pas notée."""
    from cotes.alertes.pushover import BANKROLL_REFERENCE
    from cotes.recap_jouables import mise_arrondie
    from cotes.simulation import cles_match
    for a in alertes:
        kelly = _nombre(a.get("mise_kelly"))
        if not kelly or kelly <= 0 or a["id"] in etat["ouvertes"]:
            continue
        u = mise_arrondie(kelly * etat["mise_sur"] / BANKROLL_REFERENCE)
        mises = a.get("mises") if isinstance(a.get("mises"), int) and not isinstance(a.get("mises"), bool) else 1
        etat["ouvertes"][a["id"]] = {"mise": float(u * max(1, mises)), "le": maintenant.isoformat(timespec="seconds"),
                                    "pari": str(a.get("selection") or a.get("pari") or "")[:80],
                                    "cote": a.get("cote"), "match": list(cles_match(a))}  # plafonner
