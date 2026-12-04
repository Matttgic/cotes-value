"""Flux public d'alertes : mêmes prises et mêmes prix que les badges du site.

Ce module ne change aucune sélection et ne place aucun pari. Les abonnements
et clés privées ne transitent jamais par ce flux ni par la branche donnees.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .convergence import cle_selection, paris_convergence
from .laboratoire import DEBUT_SUIVI, REGLES, heure, selectionner
from .liens import lien_info
from .simulation import (AVANCE_MAX_JEU_H, REFERENCES, REFERENCES_JOUEES, cle_selection_unique, motif_hors_jeu,
                         motif_hors_regle, nombre_sources, premiers_par_selection, source_comptee,
                         sources_par_selection)
from .strategie_qwen import QWEN
from .strategies import registre as registre_strategies

API = "https://tapotyftgyacbnjmeovn.supabase.co/functions/v1/cv-notifications"
AGE_PRIX_MAX_MINUTES = 5
# Matchs à plus de 6 h : PMU, Unibet et Betclic les relisent par tranches tournantes (cotes/direct/horizon.py).
# Le prix de la dernière lecture reste le bon ; la limite de 5 min ferait taire l'alerte jusqu'à la lecture suivante.
LOINTAIN_H = 6
AGE_PRIX_LOINTAIN_MINUTES = {"PMU": 25, "Unibet": 32, "Betclic": 39}
# Matchs à moins de 6 h : ces trois bookmakers lisent leurs marchés secondaires (totaux, handicaps) en rotation ; leur prix a
# souvent 5 à 8 min quand Pinnacle arrive (Mac.Tel Aviv – Paris, 29/10 : cote Unibet de 7,2 min, alerte écartée). 10 min.
AGE_PRIX_LENTS_MINUTES = {"PMU": 10, "Unibet": 10, "Betclic": 10}


def age_prix_max(o: dict, debut: datetime, recue: datetime) -> timedelta:
    loin = debut - recue > timedelta(hours=LOINTAIN_H)
    table = AGE_PRIX_LOINTAIN_MINUTES if loin else AGE_PRIX_LENTS_MINUTES
    return timedelta(minutes=table.get(o.get("bookmaker"), AGE_PRIX_MAX_MINUTES))


def _bornes(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


# Bases du Bilan (classement de la page Stratégies) : tous les paris d'une référence, ou les paris uniques (une mise par
# cote française), toutes tranches. Clés en minuscules, acceptées telles quelles par le service de notifications.
BASES = {"base_uniques": "Uniques", **{"base_" + ref.lower(): ref for ref in REFERENCES}}
NOMS_BASES = {k: "Base · paris uniques" if ref == "Uniques" else "Base · " + ref for k, ref in BASES.items()}
# Ordre des cases : les sept stratégies de base, la convergence juste après (elle était la 42e et dernière du groupe,
# introuvable), puis les variantes, les règles et les bases.
NOMS = {**{s.cle: s.court for s in registre_strategies.toutes()}, **NOMS_BASES}   # cotes/strategies/registre.py
DETAILS = {**{"labo:" + r.id: f"Cotes {_bornes(r.cote_min)}–{_bornes(r.cote_max)} · edge ≥ {100*r.edge_min:g} % · "
                              f"≤ {r.avance_max_h} h avant le match" for r in REGLES},
           **{k: ("Une mise par cote française, toutes références" if ref == "Uniques"
                  else f"Tous les paris repérés par {ref}") + " · toutes tranches" for k, ref in BASES.items()}}


def selections_labo(paris: list[dict]) -> dict[str, set[int]]:
    """Prises de chaque règle du laboratoire depuis le début du suivi, comme sur la page Stratégies."""
    return {"labo:" + r.id: {id(p) for p in selectionner(paris, r, DEBUT_SUIVI)} for r in REGLES}


def selections_bases(paris: list[dict]) -> dict[str, set[int]]:
    """Prises de chaque base du Bilan depuis le début du suivi, comme dans le classement de la page Stratégies."""
    debut, uniques = heure(DEBUT_SUIVI), premiers_par_selection(paris)
    out = {k: set() for k in BASES}
    for p in paris:
        t = heure(p.get("detecte"))
        if not t or t < debut:
            continue
        cle = "base_" + str(p.get("reference") or "").lower()
        if cle in out and cle != "base_uniques":
            out[cle].add(id(p))
        if id(p) in uniques:
            out["base_uniques"].add(id(p))
    return out


PIN2 = "labo:PIN-1.3-2-e2-h36"       # Pinnacle 2 : alerte webhook
COTE_MIN_PLANCHER = 1.30
COTE_MIN_MARGE = 1.02


def _nombre(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and x == x else None


def pari_id(o: dict) -> str | None:
    """Identifiant du pari simulé de cette opportunité (``simulation.placer``) : relie une réponse du journal réel
    (Joué, Refusé…) au pari et à son résultat."""
    from .marches import cle
    from .simulation import _id
    if not o.get("reference") or not o.get("match_id"):
        return None
    try:
        return _id(o["reference"], o["match_id"], *cle(o))
    except (KeyError, TypeError):
        return None


def champs_valeur(o: dict) -> dict:
    """Edge, cote juste, cote Pinnacle brute, ligue, cote minimale (garde l'edge ≥ 2 % : juste × 1,02), équipes et lien."""
    # Mise conseillée : Kelly 1/8 sur l'avantage compté (corrigé) (analyse du 19/11 ; docs/strategie-optimisee.md). Les bilans
    # du site gardent leur mode Kelly ¼ (simulation.mise_kelly), déjà publié.
    from .strategie_optimisee import mise_conseillee
    juste = _nombre(o.get("cote_juste"))
    lien, repli = lien_info(o)
    return {"ecart": _nombre(o.get("ecart")), "cote_juste": juste, "mise_kelly": mise_conseillee(o) or None,
            "cote_pinnacle": _nombre(o.get("cote_reference")) if o.get("reference") == "Pinnacle" else None,
            "pinnacle_ecart": _nombre(o.get("ecart_pinnacle")), "pinnacle_age_s": _nombre(o.get("age_prix_pinnacle_s")),
            "ligue": o.get("ligue"), "marche": o.get("marche"), "selection": o.get("pari", "")[:180],
            "sport": o.get("sport"), "domicile": o.get("domicile"), "exterieur": o.get("exterieur"),
            "match_id": o.get("match_id"), "match_reference": o.get("match_reference"),   # plafond par match
            "lien": lien, "lien_repli": repli, "origine": o.get("origine"),
            "pari_id": pari_id(o),
            "cote_min": round(max(COTE_MIN_PLANCHER, juste * COTE_MIN_MARGE), 3) if juste else None}


def empreinte_prix(p: dict) -> str:
    return hashlib.sha256(json.dumps((*cle_selection(p), p.get("cote")),
        ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def flux(actuelles: list[dict], paris: list[dict], retenus: dict[str, set[int]],
         maintenant: datetime | None = None, retenues: list | None = None, exclues=(),
         paris_sources: list[dict] | None = None) -> dict:
    """``paris_sources`` : tous les paris enregistrés, observés compris, pour compter les sources comme le bilan
    (``simulation.compteur_sources``) ; ``paris`` par défaut. ``retenues`` (facultatif, rempli sur place) : les prises décidées il y a moins de 15 min dont l'alerte est
    écartée parce que la cote française est trop ancienne ; sert au diagnostic, jamais transmis. ``exclues`` : clés sans
    alerte (stratégies retirées, cotes/pauses.py), comptées quand même dans les votes de la convergence."""
    maintenant = maintenant or datetime.now(timezone.utc)
    valides = {**retenus, "convergence": paris_convergence(paris, retenus)}
    valides = {cle: ids for cle, ids in valides.items() if cle not in exclues}
    observations, decideurs = {}, {}
    for p in paris:
        t0 = heure(p.get("detecte"))
        if not t0:
            continue
        # Pari décidé après sa première détection (référence Pinnacle arrivée plus tard) : la fenêtre de 15 min
        # part de la décision, pas de la première lecture du prix.
        decide = heure(p.get("decide_le"))
        if decide and decide > t0:
            t0 = decide
        for cle, ids in valides.items():
            if id(p) in ids:
                t, cote = t0, p.get("cote")
                if cle == QWEN["cle"]:
                    # Qwen décide à la validation (2ᵉ cycle) : date et prix de ce cycle, pas ceux de la première détection.
                    f = (p.get("selections_figees") or {}).get(cle) or {}
                    t, cote = heure(f.get("decide_le")) or t0, f.get("cote_confirmee", cote)
                dates = observations.setdefault((*cle_selection(p), cote), {})
                dates[cle] = min(dates.get(cle, t), t)
                if p.get("reference"):
                    decideurs.setdefault((*cle_selection(p), cote), set()).add(p["reference"])
    alertes, rang = {}, {}
    # Sources : références qui repèrent la même cote française, dans ce relevé ou déjà enregistrées (mise × sources).
    # Seulement les références jouées et les opportunités dans la règle de prise (audit du 02/12/2026 : Betfair, observé,
    # et un écart de 2 % jamais pris doublaient la mise et affichaient « à jouer en premier » ; revue du 04/12/2026 : le
    # Consensus, moyenne des autres, et Smarkets non plus). Relecture du 04/12/2026 : les paris observés comptent aussi
    # (``paris_sources``), comme au bilan ; avant, une 1ʳᵉ référence observée disparue du relevé n'était plus comptée.
    sources = sources_par_selection([p for p in (paris if paris_sources is None else paris_sources)
                                     if source_comptee(p)])
    for o in actuelles:
        if (not o.get("suspect") and o.get("pariable") is not False and cle_selection_unique(o) and o.get("reference")
                and o["reference"] in REFERENCES_JOUEES and motif_hors_regle(o, AVANCE_MAX_JEU_H) is None):
            sources.setdefault(cle_selection_unique(o), set()).add(o["reference"])
    for o in actuelles:
        debut = heure(o.get("debut"))
        recue = heure(o.get("collecte_recue") or o.get("detecte"))
        if (o.get("suspect") or o.get("pariable") is False or not debut
                or debut <= maintenant + timedelta(minutes=1) or not recue):
            continue
        key = (*cle_selection(o), o.get("cote"))
        dates = observations.get(key, {})
        if not timedelta(0) <= maintenant-recue <= age_prix_max(o, debut, recue):
            if retenues is not None and any(maintenant-timedelta(minutes=15) <= t <= maintenant for t in dates.values()):
                retenues.append({"match": f'{o.get("domicile", "")} – {o.get("exterieur", "")}',
                                 "bookmaker": o.get("bookmaker"), "cote": o.get("cote"),
                                 "age_cote_min": round((maintenant-recue).total_seconds()/60, 1),
                                 "raison": "cote trop ancienne"})
            continue
        if not dates or not any(maintenant-timedelta(minutes=15) <= t <= maintenant for t in dates.values()):
            continue
        # 0 : opportunité du Consensus qu'aucune référence jouée ne repère (observée, simulation.motif_hors_jeu).
        n_sources = nombre_sources(o.get("reference"), sources.get(cle_selection_unique(o)) or ())
        # Revérifiée à l'envoi, sur le prix du moment : un écart retombé sous le seuil de jeu (4 %, Betclic 10 %), une
        # référence seulement observée (Betfair) ou un Winamax d'une seule source ne partent plus (audit du 02/12/2026).
        if motif_hors_jeu(o, n_sources):
            continue
        empreinte = empreinte_prix(o)
        # Même cote française vue par plusieurs références : les valeurs de la référence qui a décidé le pari, puis
        # Pinnacle, puis le plus grand écart (avant : la dernière lue l'emportait, souvent l'écart le plus faible).
        priorite = (o.get("reference") in decideurs.get(key, ()), o.get("reference") == "Pinnacle",
                    _nombre(o.get("ecart")) or 0)
        if empreinte in rang and rang[empreinte] >= priorite:
            continue
        rang[empreinte] = priorite
        alertes[empreinte] = {
            **champs_valeur(o),
            "id": empreinte, "strategies": sorted(dates), "labels": [NOMS[c] for c in sorted(dates)],
            "validations": {c: t.isoformat() for c, t in dates.items()},
            "detecte": max(dates.values()).isoformat(), "debut": debut.isoformat(),
            "match": f'{o.get("domicile", "")} – {o.get("exterieur", "")}',
            # Le serveur actuel affiche le texte du pari tel quel : l'heure est
            # visible aussi sans redéployer le service Web Push.
            "pari": (o.get("pari", "")[:180]+"\nPrix relevé "+recue.astimezone(ZoneInfo("Europe/Paris")).strftime("%d/%m %H:%M:%S")),
            "collecte_le": recue.isoformat(), "age_prix_secondes": round((maintenant-recue).total_seconds()),
            "bookmaker": o.get("bookmaker", ""), "cote": o.get("cote"),
            "sources": sorted(sources.get(cle_selection_unique(o)) or {o.get("reference")} & set(REFERENCES_JOUEES)),
        }
    return {"generated_at": maintenant.isoformat(timespec="seconds"),
            "alertes": sorted(alertes.values(), key=lambda a: a["detecte"], reverse=True)[:100]}


def alertes_recheck(paris: list[dict], cle_strategie: str = PIN2, maintenant: datetime | None = None) -> list[dict]:
    """Paris ajoutés à une stratégie par ``redecider_ouverts`` : match non commencé, quel que soit leur âge.

    Construit depuis le pari enregistré (la ligne n'est plus forcément une opportunité du moment) ; le prix peut
    avoir bougé, d'où ``cote_min`` et ``recheck``. Un pari marqué avec liste d'ajouts n'est repris que si la
    stratégie y figure ; sans liste (re-décision du 19/10/2026), la sélection figée suffit.
    """
    maintenant = maintenant or datetime.now(timezone.utc)
    out = {}
    for p in paris:
        figees = p.get("selections_figees")
        debut, marque = heure(p.get("debut")), p.get("redecision_lecture_posterieure")
        if (not marque or not isinstance(figees, dict) or cle_strategie not in figees or p.get("suspect")
                or p.get("statut") != "en_cours" or not debut or debut <= maintenant + timedelta(minutes=1)
                or not (_nombre(p.get("cote")) or 0) > 1):
            continue
        ajoutees = p.get("redecision_ajoutees")
        if isinstance(ajoutees, list) and cle_strategie not in ajoutees:
            continue
        empreinte = empreinte_prix(p)
        out[empreinte] = {
            **champs_valeur(p), "id": empreinte, "strategies": [cle_strategie], "labels": [NOMS[cle_strategie]],
            "validations": {cle_strategie: str(marque)}, "detecte": p.get("detecte"), "debut": debut.isoformat(),
            "match": f'{p.get("domicile", "")} – {p.get("exterieur", "")}',
            "collecte_le": p.get("prix_revu_le") or p.get("detecte"), "bookmaker": p.get("bookmaker", ""),
            "cote": p.get("cote"), "recheck": True}
    return sorted(out.values(), key=lambda a: a["debut"])
