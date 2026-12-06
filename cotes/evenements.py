"""Exposition descriptive par événement relié, indépendamment des résultats.

Les clés d'identité d'un match (``cles_match``) viennent des stratégies du laboratoire (Jules v2, variantes prudentes),
retirées le 06/12/2026 : seul ce rapprochement des paris d'un même match reste utilisé (bilans, Décision)."""
from collections import defaultdict
from datetime import timezone
from functools import lru_cache
from math import isfinite
from statistics import mean

from .correspondance import avec_marqueurs_ligue, normaliser
from .memo import memoriser
from .temps import instant


def _preuve(p: dict) -> dict:
    preuve = p.get("preuve_prise")
    return preuve if isinstance(preuve, dict) else {}


def _cles(p):
    """Clés d'identité du match d'une prise (référence, bookmaker, équipes et heure). Fonction pure des champs lus,
    d'où le cache ; une valeur non hachable reprend le calcul direct."""
    reference = _preuve(p).get("match_id_reference")
    match_id = p.get("match_id")
    if match_id and "bookmaker" not in p:
        raise KeyError("bookmaker")
    champs = (p.get("sport"), p.get("reference"), str(reference) if reference else None,
              p["bookmaker"] if match_id else None, str(match_id) if match_id else None,
              *(p.get(k) if isinstance(p.get(k), str) else None for k in ("ligue", "domicile", "exterieur")),
              p.get("debut"), p.get("match_reference") if isinstance(p.get("match_reference"), str) else "")
    try:
        return list(_cles_memo(*champs))
    except TypeError:                    # champ non hachable (bookmaker, début…) : calcul sans cache
        return list(_cles_memo.__wrapped__(*champs))


@lru_cache(maxsize=1 << 17)
def _cles_memo(sport, nom_reference, reference, bookmaker, match_id, ligue, domicile, exterieur, debut, ref):
    cles = [("reference", sport, nom_reference, reference)] if reference else []
    if match_id:
        cles.append(("bookmaker", sport, bookmaker, match_id))
    noms = [avec_marqueurs_ligue(n, ligue) or "" for n in (domicile, exterieur)]
    debut = instant(debut)
    normes = [normaliser(n) for n in noms]
    feminin = any(n[1] for n in normes)
    jeunes = set().union(*(n[2] for n in normes))
    paires = [noms]
    if ref.count(" - ") == 1:
        paires.append(ref.split(" - "))
    for paire in paires:
        normalises = []
        for n in paire:
            mots, fem, categorie = normaliser(n)
            normalises.append((mots, fem or feminin, tuple(sorted(categorie or jeunes))))
        if debut and all(n[0] for n in normalises):
            cles.append(("equipes", sport, debut.astimezone(timezone.utc), tuple(sorted(normalises))))
    return tuple(cles)


def cles_match(p: dict) -> list[tuple]:
    """Liens vérifiés connus à cette détection, sans rapprochement flou ajouté.

    L'ID du bookmaker reste disponible si la preuve de référence manque. Les alias sont liés avec un score ≥ 0,85 ;
    les IDs fournisseurs exigent aussi un contrôle conforme."""
    if not p.get("match_id"):
        return [("ligne", p.get("id") or id(p))]
    out = [("bookmaker", p.get("sport"), p.get("bookmaker"), p["match_id"])]
    preuve = _preuve(p)
    score = preuve.get("ressemblance_noms")
    if (isinstance(score, bool) or not isinstance(score, (int, float)) or not isfinite(score)
            or score < .85):
        return out
    try:
        for cle in _cles(p):
            if cle[0] == "equipes" or (cle[0] == "reference"
                    and (preuve.get("controle") or {}).get("statut") == "conforme"):
                out.append(cle)
    except (KeyError, TypeError, ValueError):
        pass
    return out


@memoriser
def identites(paris):
    parents, par_ligne = {}, {}
    def racine(c):
        parents.setdefault(c,c)
        r=c
        while parents[r]!=r:
            r=parents[r]
        while parents[c]!=c:
            suivant=parents[c];parents[c]=r;c=suivant
        return r
    for p in paris:
        cles=cles_match(p)
        root=racine(cles[0])
        for c in cles[1:]:
            autre=racine(c)
            if autre!=root:
                parents[autre]=root
        par_ligne[id(p)]=cles[0]
    return {pid:racine(c) for pid,c in par_ligne.items()}


def mesures(rows, regles, clv, contexte=None):
    index=identites(contexte if contexte is not None else rows)
    cle=lambda p:index.get(id(p),('ligne',p.get('id') or id(p)))
    mesures_clv=defaultdict(list)
    for p in regles:
        c=clv(p)
        if c is not None:
            mesures_clv[cle(p)].append(c)
    return {'evenements':len({cle(p) for p in rows}),
            'evenements_regles':len({cle(p) for p in regles}),
            'clv_evenement':round(100*mean(mean(cs) for cs in mesures_clv.values()),2) if mesures_clv else None,
            'clv_evenements_n':len(mesures_clv)}
