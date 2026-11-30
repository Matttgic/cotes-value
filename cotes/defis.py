"""Défis et missions des bookmakers (Winamax, Betclic, Unibet, PMU) : quoi jouer pour les remplir au meilleur prix.

Un défi demande un pari précis (simple ou combiné, nombre de sélections, cote minimale, mise minimale, sport ou
compétition) et donne une récompense, le plus souvent un freebet, si le pari gagne (parfois dès qu'il est placé, ou
s'il perd). Pour chaque défi, la page Défis (web/defis.js) cherche dans la réserve du cycle les paris qui remplissent
les conditions et rapportent le plus, d'après la cote juste de la référence (Pinnacle d'abord) :

    espérance = mise × (cote × p − 1) + récompense × taux de conversion × P(récompense)

``p`` est la probabilité juste du pari (produit des probabilités pour un combiné, matchs différents) ; P(récompense)
vaut p pour un défi « gagnant », 1 pour un défi « placé », 1 − p pour un pari « remboursé si perdant ». Le taux de
conversion d'un freebet chez le bookmaker est la médiane des meilleures conversions du cycle (page Euria,
cotes/euria.py › ``conversions``), ``TAUX_DEFAUT`` sans mesure.

Lecture des défis (``lire_tous``, cycle complet, au plus toutes les ``RELIRE``) :
- **Unibet** : page https://www.unibet.fr/promotions/defi, état « serverApp-state », clé « PromoChallenge »
  (``challenge`` : titre, dates, ``targets`` avec mise et cote minimales, simple ou combiné, support, marché,
  récompense). Relevé du 30/11/2026 depuis un serveur hors de France : 200, défis lisibles sans compte.
- **Winamax et Betclic** : 403 (CloudFront, Akamai) depuis le même serveur ; **PMU** : application Next.js, défis
  chargés après coup. Non lus : ``scripts/sonde_defis.py`` (Actions › « Sonde défis ») note ce qu'ils renvoient depuis
  GitHub. Leurs défis, comme les missions personnelles de tout bookmaker, se saisissent sur la page (texte collé).

La réserve (``reserve``) : par bookmaker, les cotes du cycle qui ont une cote juste (mêmes garde-fous que les
surebets : cotes/surebets.py › ``candidates``), au plus ``ECART_MIN`` sous la cote juste, ``PAR_BOOKMAKER`` au plus,
les matchs à part pour alléger le fichier. Écrit ``donnees/defis.json`` ; le site publie ``defis.json`` (à venir).
"""
from __future__ import annotations

import html as html_mod
import json
import re
from datetime import datetime, timedelta
from statistics import median

from . import surebets as SB
from .temps import instant_utc

BOOKMAKERS = ("Winamax", "Betclic", "Unibet", "PMU")
UNIBET = "https://www.unibet.fr"
UNIBET_DEFIS = UNIBET + "/promotions/defi"
ENTETES = {"Accept-Language": "fr-FR,fr;q=0.9"}
RELIRE = timedelta(minutes=30)          # défis relus au plus toutes les 30 minutes (ils durent des jours)
ECART_MIN = -0.12                       # paris gardés jusqu'à 12 % sous leur cote juste (cotes hautes exigées)
PAR_BOOKMAKER = 2500
TAUX_DEFAUT = 0.50                      # conversion d'un freebet sans mesure du cycle (mesuré ~0,52-0,57 le 30/11)
TEXTE_MAX = 1200


class PageInattendue(Exception):
    pass


def _texte(brut, n: int = TEXTE_MAX) -> str:
    """HTML d'une description ramené à du texte (balises retirées, entités décodées, blancs réduits)."""
    t = re.sub(r"<br\s*/?>|</p>|</li>", "\n", str(brut or ""), flags=re.I)
    t = html_mod.unescape(re.sub(r"<[^>]+>", " ", t))
    t = "\n".join(re.sub(r"[ \t\xa0]+", " ", ligne).strip() for ligne in t.split("\n"))
    return re.sub(r"\n{2,}", "\n", t).strip()[:n]


def _nombre(v) -> float | None:
    try:
        x = float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return x if x > 0 else None


def _recompense(r) -> dict | None:
    if not isinstance(r, dict) or _nombre(r.get("value")) is None:
        return None
    return {"valeur": _nombre(r.get("value")), "nature": str(r.get("nature") or "FREEBET").upper(),
            "fixe": bool(r.get("isFixed", True))}


# --------------------------------------------------------------------------- Unibet

def etat_unibet(page: str) -> dict:
    m = re.search(r'<script[^>]*id="serverApp-state"[^>]*>(.*?)</script>', page or "", re.S)
    if not m:
        raise PageInattendue("état serverApp-state absent (page de blocage ou site modifié)")
    return json.loads(m.group(1))


def defis_unibet(etat: dict, maintenant: datetime) -> list[dict]:
    """Un défi par objectif (``targets``) d'un défi Unibet en cours ; un défi sans objectif (cagnotte) : un seul, ses
    conditions dans le texte. Les défis finis ou archivés sont laissés."""
    bloc = next((v for k, v in etat.items() if k.strip() == "PromoChallenge"), None) or {}
    out = []
    for c in bloc.get("challenge") or []:
        if not isinstance(c, dict) or c.get("isEnded") or c.get("isArchived"):
            continue
        dates = c.get("dates") or {}
        fin = instant_utc(dates.get("end"))
        if fin is not None and fin <= maintenant:
            continue
        cibles = [t for t in c.get("targets") or [] if isinstance(t, dict)]
        globale = _recompense(c.get("reward"))
        commun = {"bookmaker": "Unibet", "titre": _texte(c.get("title"), 160), "sous_titre": _texte(c.get("subtitle"), 160),
                  "debut": dates.get("start"), "fin": dates.get("end"),
                  "texte": _texte(c.get("description")), "conditions": _texte(c.get("legalNotice"), 800),
                  "inscription": bool(c.get("isRequiredRegistration")), "lien": UNIBET_DEFIS,
                  "reglement": c.get("regulationLink") or None, "recompense_globale": globale,
                  "bonus": _recompense(c.get("bonus")), "objectifs": len(cibles)}
        if not cibles:
            out.append({**commun, "id": f"unibet|{c.get('id')}", "objectif": None, "recompense": globale})
            continue
        for i, t in enumerate(cibles):
            type_ = str(t.get("type") or "").lower()
            out.append({**commun, "id": f"unibet|{c.get('id')}|{i}", "objectif": _texte(t.get("title"), 200),
                        "mise_min": _nombre(t.get("minimalStake")), "cote_min": _nombre(t.get("minimalOdd")),
                        "type": "les_deux" if "combin" in type_ and "simple" in type_ else
                                "combine" if t.get("betType") == "C" or "combin" in type_ else
                                "simple" if t.get("betType") == "S" or "simple" in type_ else None,
                        "etapes": int(t.get("totalStepNumber") or 1), "mode": _texte(t.get("mode"), 80),
                        "support": _texte(t.get("support"), 200), "marche": _texte(t.get("market"), 200),
                        "periode": _texte(t.get("date"), 120),
                        # récompense de l'objectif ; sinon celle du défi quand il n'a qu'un objectif
                        "recompense": _recompense(t.get("reward")) or (globale if len(cibles) == 1 else None)})
    return out


def lire_unibet(session, maintenant: datetime) -> list[dict]:
    r = session.get(UNIBET_DEFIS, headers=ENTETES, timeout=20)
    if r.status_code != 200:
        raise PageInattendue(f"HTTP {r.status_code}")
    return defis_unibet(etat_unibet(r.text), maintenant)


def lire_tous(maintenant: datetime, lecteurs: dict | None = None) -> tuple[list[dict], dict[str, str]]:
    """(défis lus, erreurs par bookmaker). ``lecteurs`` remplace les lectures réseau (tests)."""
    if lecteurs is None:
        from curl_cffi.requests import Session
        lecteurs = {"Unibet": lambda: lire_unibet(Session(impersonate="chrome"), maintenant)}
    defis, erreurs = [], {}
    for nom, f in lecteurs.items():
        try:
            defis += f() or []
        except Exception as e:  # noqa: BLE001 - un site en panne n'arrête pas les autres
            erreurs[nom] = f"{type(e).__name__} : {str(e)[:120]}"
    return defis, erreurs


# --------------------------------------------------------------------------- réserve de paris

def _ordre_reference(nom: str) -> int:
    return SB.ORDRE_REFERENCES.index(nom) if nom in SB.ORDRE_REFERENCES else len(SB.ORDRE_REFERENCES)


def reserve(francais: list[dict], index: dict, maintenant: datetime, controle: tuple[dict, dict] | None = None,
            par_bookmaker: int = PAR_BOOKMAKER, ecart_min: float = ECART_MIN) -> dict[str, dict]:
    """Bookmaker -> {"matchs": [[match, sport, ligue, début, lien]], "paris": [[n° du match, pari, marché, cote, p]]}.

    Une cote par sélection du bookmaker, avec la cote juste de la première référence qui l'a (Pinnacle d'abord) ;
    rangées de la meilleure à la moins bonne (cote × p), ``par_bookmaker`` au plus."""
    familles, matchs, _ = SB.candidates(francais, index, maintenant, controle)
    ligues = {l.get("match_id"): l.get("ligue") for l in francais if l.get("source") in BOOKMAKERS}
    meilleurs: dict[tuple, tuple] = {}
    for fam in sorted(familles, key=lambda f: _ordre_reference(f[0])):
        nom, mid, marche, periode, _ligne = fam
        m = matchs.get((nom, mid)) or {}
        # marché et période (« RESULTAT_1N2 », « TOTAL@MI_TEMPS_1 ») : filtre « marché » des défis
        marche = marche if periode in (None, "MATCH") else f"{marche}@{periode}"
        for issue, jambes in familles[fam].items():
            for j in jambes:
                book, p = j.get("bookmaker"), j.get("proba_juste")
                if book not in BOOKMAKERS or not p or j["cote"] * p - 1 < ecart_min:
                    continue
                cle = (book, j["match_id"], marche, j["pari"])
                if cle in meilleurs:            # déjà pris avec une référence passée avant
                    continue
                meilleurs[cle] = (j, m, marche)
    out: dict[str, dict] = {}
    for (book, mid_fr, *_), (j, m, marche) in sorted(meilleurs.items(), key=lambda kv: -kv[1][0]["cote"] * kv[1][0]["proba_juste"]):
        r = out.setdefault(book, {"matchs": [], "paris": [], "_n": {}})
        if len(r["paris"]) >= par_bookmaker:
            continue
        n = r["_n"].get(mid_fr)
        if n is None:
            n = r["_n"][mid_fr] = len(r["matchs"])
            r["matchs"].append([f'{m.get("domicile")} – {m.get("exterieur")}', m.get("sport"),
                                ligues.get(mid_fr) or m.get("ligue"), m.get("debut"), j.get("lien")])
        r["paris"].append([n, j["pari"], marche, j["cote"], j["proba_juste"]])
    for r in out.values():
        r.pop("_n")
    return out


def taux_conversion(euria_doc: dict | None) -> dict[str, float]:
    """Bookmaker -> taux de conversion d'un freebet : médiane des meilleures conversions du cycle (page Euria)."""
    out = {}
    for book, liste in ((euria_doc or {}).get("conversions") or {}).items():
        valeurs = [x.get("conversion") for x in liste or [] if isinstance(x, dict)
                   and isinstance(x.get("conversion"), (int, float)) and 0 < x["conversion"] < 1]
        if book in BOOKMAKERS and valeurs:
            out[book] = round(median(valeurs), 3)
    return out


# --------------------------------------------------------------------------- cycle et publication

def a_relire(precedent: dict | None, maintenant: datetime) -> bool:
    lu = instant_utc((precedent or {}).get("defis_lus"))
    return lu is None or maintenant - lu >= RELIRE or lu > maintenant + timedelta(minutes=2)


def publier(defis: list[dict], defis_lus: str | None, erreurs: dict, pool: dict, taux: dict,
            maintenant: datetime) -> dict:
    return {"maj": maintenant.isoformat(timespec="seconds"), "defis_lus": defis_lus, "erreurs": erreurs,
            "defis": defis, "taux": taux, "taux_defaut": TAUX_DEFAUT, "bookmakers": list(BOOKMAKERS), "reserve": pool}


def publie(doc: dict | None, maintenant: datetime) -> dict:
    """Ce que le site publie (``defis.json``) : défis pas finis, paris des matchs pas commencés."""
    doc = doc if isinstance(doc, dict) else {}
    defis = [d for d in doc.get("defis") or [] if isinstance(d, dict)
             and (instant_utc(d.get("fin")) is None or instant_utc(d.get("fin")) > maintenant)]
    pool = {}
    for book, r in (doc.get("reserve") or {}).items():
        matchs = r.get("matchs") or []
        gardes = {i for i, m in enumerate(matchs) if (t := instant_utc(m[3] if len(m) > 3 else None)) and t > maintenant}
        nouveaux = {i: n for n, i in enumerate(sorted(gardes))}
        pool[book] = {"matchs": [matchs[i] for i in sorted(gardes)],
                      "paris": [[nouveaux[p[0]], *p[1:]] for p in r.get("paris") or [] if p and p[0] in nouveaux]}
    return {**{k: doc.get(k) for k in ("maj", "defis_lus", "erreurs", "taux", "taux_defaut", "bookmakers")},
            "defis": defis, "reserve": pool}
