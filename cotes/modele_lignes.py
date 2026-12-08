"""Cote juste estimée d'une ligne que Pinnacle ne cote pas (08/12/2026), pour l'observer.

Mesure du 07/12/2026 (cotes françaises de 1,30 à 5) : 10 à 30 % des cotes de Winamax, Betclic, Unibet et PMU sont
sur un total ou un handicap que Pinnacle cote, mais à d'autres lignes (« plus de 3,5 buts » quand Pinnacle ne cote
que 2,5). Sans référence à la même ligne, elles n'étaient jamais comparées.

Ici, la probabilité juste de la ligne manquante est estimée à partir des lignes Pinnacle du même marché et de la
même période, avec les modèles d'Euria (``cotes/euria.py › _survie``) :
- totaux de buts du football (match, équipe) : loi de Poisson ajustée sur la ligne Pinnacle la plus proche, à
  ``euria.ECART_POISSON_MAX`` buts au plus (vérifiée sur les milieux : 45 tombés pour 44,8 attendus) ;
- totaux et handicaps des autres sports (sauf hockey) : loi normale ajustée sur au moins
  ``euria.LIGNES_NORMALE_MIN`` lignes Pinnacle, sans s'éloigner de plus d'un écart-type des lignes connues.
Seulement les demi-lignes (2,5, −4,5…) : aucune égalité, aucun remboursement.

La référence s'appelle ``NOM`` (« Modèle ») : ses paris ont leur propre table, ne comptent jamais comme source et
sont **observés, jamais joués** (``simulation.REFERENCES_OBSERVEES``) tant que leur CLV n'a pas été mesurée. La
clôture est estimée de la même façon à chaque cycle (``ctx.index_modele``, lu par ``cotes/pipeline/prise.py``).
"""
from __future__ import annotations

from cotes import euria
from cotes.surebets import DEMI_LIGNE, demi_ligne

NOM = "Modèle"
SOURCE = "Pinnacle"
# Marchés estimés : totaux et handicaps à demi-ligne. Hockey exclu (Euria, 04/12/2026 : buts cage vide,
# prolongation) ; handicaps du football exclus (écart de buts, pas une loi normale).
MARCHES = frozenset({"TOTAL", "TOTAL_DOM", "TOTAL_EXT", "HANDICAP"})
SPORTS_EXCLUS = frozenset({"hockey"})
PROBA_MIN, PROBA_MAX = 0.02, 0.98


def _groupes(par_cle: dict) -> dict[tuple, dict[float, dict[str, list]]]:
    """(marché, période) -> {ligne: {issue: [{"proba_juste": p}]}} des lignes Pinnacle d'un match (sens français)."""
    out: dict[tuple, dict] = {}
    for k, r in (par_cle or {}).items():
        if not isinstance(k, tuple) or len(k) != 4 or not isinstance(r, dict):
            continue
        marche, periode, ligne, issue = k
        p = r.get("proba_juste")
        if marche not in MARCHES or ligne is None or r.get("prix_prudent") or not isinstance(p, (int, float)) \
                or not 0 < p < 1:
            continue
        out.setdefault((marche, periode), {}).setdefault(float(ligne), {}).setdefault(issue, [{"proba_juste": p}])
    return out


def _proba(survie, marche: str, ligne: float, issue: str) -> float | None:
    haut, bas = DEMI_LIGNE[marche]
    x = -ligne if marche.endswith("HANDICAP") else ligne
    s = survie(x)
    if s is None:
        return None
    p = s if issue == haut else 1 - s if issue == bas else None
    return p if p is not None and PROBA_MIN <= p <= PROBA_MAX else None


def estimer(index: dict, francais: list[dict]) -> tuple[dict, dict]:
    """({match français: {clé: ligne estimée}}, résumé) pour chaque cote française à demi-ligne d'un marché de
    ``MARCHES`` qu'aucune référence ne cote à cette ligne, quand Pinnacle cote ce marché à d'autres lignes.
    ``index`` n'est pas modifié : la table « Modèle » ne sert qu'à la comparaison et à la clôture (pas au contrôle des
    intitulés, aux surebets, à Euria ni aux défis)."""
    pin = (index or {}).get(SOURCE) or {}
    autres = [v for n, v in (index or {}).items() if n != NOM and isinstance(v, dict)]
    out: dict[str, dict] = {}
    resume: dict[str, int] = {}
    survies: dict[tuple, tuple | None] = {}
    groupes_match: dict[str, dict] = {}
    for l in francais or []:
        if not isinstance(l, dict):
            continue
        marche, ligne, mid, sport = l.get("marche"), l.get("ligne"), l.get("match_id"), l.get("sport")
        if marche not in MARCHES or sport in SPORTS_EXCLUS or not demi_ligne(ligne) or mid not in pin:
            continue
        if sport == "football" and marche == "HANDICAP":
            continue
        k = (marche, l.get("periode"), round(float(ligne), 2), l.get("issue"))
        if any(k in (v.get(mid) or {}) for v in autres) or k in out.get(mid, {}):
            continue
        if mid not in groupes_match:
            groupes_match[mid] = _groupes(pin[mid])
        lignes = groupes_match[mid].get((marche, l.get("periode")))
        if not lignes:
            continue
        cle_g = (mid, marche, l.get("periode"))
        if cle_g not in survies:
            connus = euria._connus(lignes, marche)
            survies[cle_g] = euria._survie(sport, marche, connus) if connus else None
        s = survies[cle_g]
        if not s:
            continue
        p = _proba(s[0], marche, float(ligne), l.get("issue"))
        if p is None:
            continue
        base = _base(pin[mid], marche, l.get("periode"))
        if base is None:
            continue
        modele = s[1].get("modele")
        out.setdefault(mid, {})[k] = {
            **base, "marche": marche, "periode": l.get("periode"), "ligne": float(ligne), "issue": l.get("issue"),
            "proba_juste": round(p, 6), "cote_juste": round(1 / p, 4), "cote": None, "source": NOM,
            "modele": modele, "lignes_pinnacle": sorted(lignes)}
        resume[modele] = resume.get(modele, 0) + 1
    return out, {"lignes": sum(resume.values()), "par_modele": resume, "matchs": len(out)}


def _base(par_cle: dict, marche: str, periode) -> dict | None:
    """Champs du match repris d'une ligne Pinnacle du même marché : la plus ancienne lecture (fraîcheur prudente)."""
    lignes = [r for k, r in par_cle.items() if isinstance(k, tuple) and k[:2] == (marche, periode)
              and isinstance(r, dict) and r.get("collecte")]
    if not lignes:
        return None
    r = min(lignes, key=lambda x: str(x.get("collecte")))
    ages = [x.get("age_cache_s") for x in lignes if isinstance(x.get("age_cache_s"), (int, float))]
    return {"collecte": r.get("collecte"), "domicile": r.get("domicile"), "exterieur": r.get("exterieur"),
            "match_id": r.get("match_id"), "inverse": r.get("inverse"), "score_association": r.get("score_association"),
            "sport": r.get("sport"), "debut": r.get("debut"), "age_cache_s": max(ages) if ages else None}
