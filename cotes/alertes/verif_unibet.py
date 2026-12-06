"""Revérification Unibet juste avant l'envoi Pushover (06/12/2026).

Constat du 06/12/2026 : des alertes Unibet ouvraient une page « expirée ». L'alerte part environ 2 min après la
lecture de la cote, mais la cote Unibet change souvent dans les 2 à 15 min, et la page d'un match retiré ou commencé
répond 410 (Radnicki 1923 – Partizan, Barys – Spartak).

La page du match (lien de l'alerte) porte tout l'état du serveur : « serverApp-state » › ``EventsDetail.events``
(147 marchés pour un match de D1 serbe, cotes comprises). Un match retiré répond 410 avec une liste vide. Les marchés
de la page passent par la même traduction que la collecte (``unibet.marche_depuis`` puis ``pulsescore.traduire``) :
la sélection de l'alerte se retrouve sous la même clé (marché, période, ligne, issue).

Décision pour chaque alerte Unibet :

- match absent (HTTP 404 ou 410, liste vide) : retenue, « match retiré » ;
- sélection absente ou suspendue : retenue, « cote retirée » ;
- cote relue sous la cote minimale de l'alerte : retenue, « cote baissée » ;
- sinon envoyée, avec la cote relue (écart et mise recalculés si elle a changé).

Lecture impossible (réseau, 403, page illisible), lien de repli ou pari introuvable : l'alerte part telle quelle (dans
le doute, on prévient). Une alerte retenue n'est pas notée comme envoyée : elle est relue au cycle suivant et part si la
cote revient. Au plus ``MAX_PAGES`` pages par cycle, ``DELAI`` secondes chacune.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

MAX_PAGES = 6
DELAI = 12.0
ENTETES = {"Accept-Language": "fr-FR,fr;q=0.9"}
PREFIXE = "unibet-fr|"


def _session():
    from curl_cffi.requests import Session
    return Session(impersonate="chrome")


def evenements_page(statut: int, html: str) -> list[dict] | None:
    """Événements de la page du match ; ``[]`` si le match n'y est plus ; ``None`` si la page est illisible."""
    if statut in (404, 410):
        return []
    if statut != 200:
        return None
    m = re.search(r'<script[^>]*id="serverApp-state"[^>]*>(.*?)</script>', html or "", re.S)
    if not m:
        return None
    import json
    try:
        etat = json.loads(m.group(1))
    except ValueError:
        return None
    detail = etat.get("EventsDetail") if isinstance(etat, dict) else None
    if not isinstance(detail, dict):
        return None
    evs = detail.get("events")
    return [e for e in evs if isinstance(e, dict)] if isinstance(evs, list) else None


def lignes_evenement(e: dict, sport: str, moment: str) -> list[dict]:
    """Lignes de cotes de l'événement de la page, au format de la collecte (bookmaker ``unibet-fr``)."""
    from cotes.direct.unibet import marche_depuis
    from cotes.pulsescore import traduire
    home = str((e.get("opponentA") or {}).get("label") or "")
    away = str((e.get("opponentB") or {}).get("label") or "")
    if not home or not away:
        return []
    marches = []
    for groupe in e.get("groupedMarkets") or []:
        for m in (groupe.get("markets") or []) if isinstance(groupe, dict) else []:
            if not isinstance(m, dict):
                continue
            offre = {"desc": m.get("description"), "style": m.get("style"), "period": m.get("period"),
                     "outcomes": [{"desc": o.get("description"), "price": o.get("price"),
                                   "flags": [f for f in ("hidden", "suspended") if o.get(f)]}
                                  for o in m.get("outcomes") or [] if isinstance(o, dict)]}
            marche = marche_depuis(f"m{m.get('id')}", offre, home, away)
            if marche:
                marches.append(marche)
    ev = {"eventId": e.get("id"), "home": home, "away": away, "markets": marches,
          "startTime": e.get("parsedStart") or e.get("start")}
    return traduire(ev, "unibet-fr", sport, moment)


def _cle(p: dict) -> tuple:
    return tuple(p.get(k) for k in ("marche", "periode", "ligne", "issue", "joueur"))


def _nombre(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def verifier(a: dict, pari: dict | None, lire, moment: str) -> tuple[str, float | None]:
    """(verdict, cote relue). Verdicts : ``ok``, ``match retiré``, ``cote retirée``, ``cote baissée``, ``non vérifiée``."""
    lien = a.get("lien")
    if not pari or a.get("lien_repli") or not isinstance(lien, str) or not lien.startswith("https://www.unibet.fr/"):
        return "non vérifiée", None
    try:
        statut, html = lire(lien)
    except Exception:  # noqa: BLE001 - réseau, blocage : l'alerte part telle quelle
        return "non vérifiée", None
    evs = evenements_page(statut, html)
    if evs is None:
        return "non vérifiée", None
    ident = str(a.get("match_id") or "")[len(PREFIXE):]
    ev = next((e for e in evs if str(e.get("id")) == ident), None)
    if ev is None:
        return "match retiré", None
    cle = _cle(pari)
    cotes = [_nombre(l.get("cote")) for l in lignes_evenement(ev, str(pari.get("sport") or ""), moment)
             if _cle(l) == cle]
    cotes = [c for c in cotes if c]
    if not cotes:
        return "cote retirée", None
    cote = max(cotes)
    mini = _nombre(a.get("cote_min"))
    if mini is not None and cote < mini:
        return "cote baissée", cote
    return "ok", cote


def _avec_cote(a: dict, cote: float) -> dict:
    """L'alerte avec la cote relue : écart et mise conseillée recalculés sur la cote juste."""
    if cote == _nombre(a.get("cote")):
        return a
    from cotes.strategie_optimisee import mise_conseillee
    juste = _nombre(a.get("cote_juste"))
    out = {**a, "cote": cote, "cote_alerte": a.get("cote")}
    if juste and juste > 1:
        out["ecart"] = round(cote / juste - 1, 4)
        out["mise_kelly"] = mise_conseillee({"cote": cote, "ecart": out["ecart"]}) or None
    return out


def filtrer(alertes: list[dict], paris: list[dict], maintenant: datetime | None = None,
            lire=None) -> tuple[list[dict], list[dict]]:
    """(alertes à envoyer, alertes retenues avec leur motif). ``lire(url) -> (statut HTTP, html)``."""
    unibet = {id(a) for a in alertes if str(a.get("match_id") or "").startswith(PREFIXE) and not a.get("type")}
    if not unibet:
        return alertes, []
    moment = (maintenant or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    if lire is None:
        ouvertes: list = []                 # session ouverte à la première page : une erreur ici = « non vérifiée »

        def lire(url):
            if not ouvertes:
                ouvertes.append(_session())
            r = ouvertes[0].get(url, headers=ENTETES, timeout=DELAI)
            return r.status_code, r.text
    par_id = {p.get("id"): p for p in paris if isinstance(p, dict) and p.get("id")}
    pages: dict[str, tuple] = {}            # une lecture par page, même si plusieurs alertes visent le même match
    sortie, retenues = [], []

    def lire_memo(url):
        if url not in pages:
            if len(pages) >= MAX_PAGES:
                raise RuntimeError("plafond de pages du cycle")
            try:
                pages[url] = ("ok", lire(url))
            except Exception as e:  # noqa: BLE001
                pages[url] = ("erreur", e)
        etat, valeur = pages[url]
        if etat == "erreur":
            raise valeur
        return valeur

    for a in alertes:
        if id(a) not in unibet:
            sortie.append(a)
            continue
        verdict, cote = verifier(a, par_id.get(a.get("pari_id")), lire_memo, moment)
        if verdict == "ok":
            sortie.append(_avec_cote(a, cote))
        elif verdict == "non vérifiée":
            sortie.append(a)
        else:
            retenues.append({"id": a.get("id"), "match": a.get("match"), "pari": a.get("pari"),
                             "cote": a.get("cote"), "cote_relue": cote, "motif": verdict})
    return sortie, retenues
