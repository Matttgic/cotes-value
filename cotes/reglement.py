"""Règlement des paris simulés à partir des scores.

Source des scores : les résultats validés par cotes/resultats.py (ESPN, LiveScore, Flashscore, NHL,
API-Sports et secours), avec le score par période. À défaut, le fichier donnees/resultats_manuels.json
(résultats retrouvés à la main) : {"<id du pari>": "gagne" | "perdu" | "rembourse"} ou
{"<match_id>": {"score": [2, 1], "mi_temps": [1, 0], "corners": [7, 3]}}.

Règles : handicaps asiatiques et totaux en quart (x,25 / x,75) partagés en deux demi-mises ;
ligne entière = remboursement en cas d'égalité ; 1N2 et totaux de foot sur le temps réglementaire.
Les corners ne sont pas dans les résultats : réglés avec la saisie manuelle.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import VERSION

GAIN = {"gagne": 1.0, "demi_gagne": 0.5, "rembourse": 0.0, "demi_perdu": -0.5, "perdu": -1.0}


MANUEL_JOURS = 7
MANUEL_ALERTE = 0.05   # part manuelle au-delà de laquelle la page Santé alerte (habituellement 2 à 4 %)


def taux_manuel(paris: list[dict], maintenant: datetime, jours: int = MANUEL_JOURS) -> dict:
    """Part des paris terminés (matchs des `jours` derniers jours) réglés à la main ou encore « à régler », contre la
    période d'avant. Une hausse signale une source de scores qui décroche."""
    def periode(debut: datetime, fin: datetime) -> dict:
        total = manuel = attente = 0
        for p in paris:
            statut = p.get("statut")
            if statut == "en_cours":
                continue
            try:
                d = datetime.fromisoformat(str(p.get("debut")).replace("Z", "+00:00"))
            except ValueError:
                continue
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            if not debut <= d < fin:
                continue
            total += 1
            if statut == "a_regler":
                attente += 1
            elif "main" in str((p.get("preuve_reglement") or {}).get("origine") or ""):   # « saisi à la main »
                manuel += 1
        return {"total": total, "manuel": manuel, "a_regler": attente,
                "taux": round((manuel + attente) / total, 4) if total else None}
    fin = maintenant
    debut = fin - timedelta(days=jours)
    actuel, avant = periode(debut, fin), periode(debut - timedelta(days=jours), debut)
    return {"jours": jours, **actuel, "taux_avant": avant["taux"], "total_avant": avant["total"],
            "alerte": actuel["taux"] is not None and actuel["taux"] >= MANUEL_ALERTE}


def gain(statut: str, mise: float, cote: float) -> float:
    if statut not in GAIN:
        raise ValueError(f"Statut de règlement inconnu : {statut!r}")
    f = GAIN[statut]
    return round(mise * f * (cote - 1) if f > 0 else mise * f, 2)


def _ligne_simple(valeur: float) -> str:
    """Résultat d'une ligne non fractionnée : valeur > 0 gagné, = 0 remboursé, < 0 perdu."""
    if abs(valeur) < 1e-9:
        return "rembourse"
    return "gagne" if valeur > 0 else "perdu"


def _ligne_asiatique(valeur: float, ligne: float) -> str:
    """Ligne en quart (ex. -0,75) : moitié de mise sur chaque ligne voisine."""
    if abs((ligne * 4) % 2 - 1) < 1e-9:          # ligne en x,25 ou x,75
        a, b = _ligne_simple(valeur - 0.25), _ligne_simple(valeur + 0.25)
        if a == b:
            return a
        r = {a, b}
        if r == {"gagne", "rembourse"}:
            return "demi_gagne"
        if r == {"perdu", "rembourse"}:
            return "demi_perdu"
        return "rembourse"
    return _ligne_simple(valeur)


def _set_termine(a: int, b: int) -> bool:
    haut, bas = max(a, b), min(a, b)
    return (haut >= 6 and haut - bas >= 2) or (haut == 7 and bas == 6) or (haut >= 10 and haut - bas >= 2)


def scores_par_periode(sport: str, score: tuple[int, int], periodes: list[tuple[int, int]],
                       libelles: list[str]) -> dict:
    """Scores (domicile, extérieur) pour chaque période commune, d'après le score par période.

    Règles appliquées (docs/reglements.md) : au hockey, le vainqueur des tirs au but reçoit un but de plus
    pour les marchés « prolongation incluse » ; au tennis, un super tie-break compte pour un jeu et un set,
    et un abandon est signalé (clé ABANDON) pour appliquer les règles d'abandon.
    """
    out: dict = {}
    lab = [str(x).upper() for x in libelles]
    hors_reg = ("OT", "SO", "ET", "AP", "P", "PEN", "TAB", "EI", "X")
    reg = [p for p, l in zip(periodes, lab) if l not in hors_reg]
    somme = lambda ps: (sum(p[0] for p in ps), sum(p[1] for p in ps))  # noqa: E731
    if sport == "football":
        if len(reg) >= 1:
            out["MT1"] = reg[0]
        if len(reg) >= 2:
            out["MT2"] = reg[1]
            out["MATCH"] = somme(reg[:2])          # temps réglementaire (hors prolongation)
        elif score and not periodes:
            out["MATCH"] = score
    elif sport == "hockey":
        for i, p in enumerate(reg[:3]):
            out[f"P{i + 1}"] = p
        if len(reg) >= 3:
            out["TEMPS_REG"] = somme(reg[:3])
            prol = [p for p, l in zip(periodes, lab) if l in ("OT", "AP")]
            tab = [p for p, l in zip(periodes, lab) if l in ("SO", "TAB", "PEN")]
            d, e = somme(reg[:3] + prol)
            if tab and tab[0][0] != tab[0][1]:
                d, e = (d + 1, e) if tab[0][0] > tab[0][1] else (d, e + 1)   # un but au vainqueur des tirs au but
            # score final validé (but des tirs au but compris) quand le détail de la séance manque
            out["MATCH"] = tuple(score) if score and not tab else (d, e)
        else:
            out["MATCH"] = score
    elif sport in ("basket", "football_americain"):
        for i, p in enumerate(reg[:4]):
            out[f"QT{i + 1}"] = p
        if len(reg) >= 2:
            out["MT1"] = somme(reg[:2])
        if len(reg) >= 4:
            out["MT2"] = somme(reg[2:4])
            out["TEMPS_REG"] = somme(reg[:4])
        out["MATCH"] = somme(periodes) if periodes else score   # prolongation incluse
    elif sport == "baseball":
        if len(reg) >= 9:
            out["TEMPS_REG"] = somme(reg[:9])     # 9 manches
        if len(reg) >= 5:
            out["5_MANCHES"] = somme(reg[:5])
        out["MATCH"] = score                       # manches supplémentaires incluses
    elif sport == "tennis" and not periodes:
        # score final en sets sans le détail des sets : seuls les marchés sur les sets gagnés sont réglables
        # (jeux et sets précis inconnus, et rien ne permet de conclure à un abandon)
        if score:
            out["MATCH"] = tuple(score)
    elif sport == "tennis":
        sets = []
        for i, (a, b) in enumerate(periodes):
            if max(a, b) >= 10 and i == len(periodes) - 1:   # super tie-break : un jeu, un set
                sets.append(((1, 0) if a > b else (0, 1), True, True))
            else:
                sets.append(((a, b), _set_termine(a, b), False))
        for i, (jeux, termine, _) in enumerate(sets[:2]):
            if termine:
                out[f"SET{i + 1}"] = jeux
        gagnes = (sum(1 for (a, b), t, _ in sets if t and a > b), sum(1 for (a, b), t, _ in sets if t and b > a))
        out["MATCH"] = gagnes
        out["JEUX"] = somme([j for j, _, _ in sets])
        out["SETS_TERMINES"] = sum(1 for _, t, _ in sets if t)
        if sets and (not all(t for _, t, _ in sets) or max(gagnes) < 2):
            out["ABANDON"] = True
    elif sport == "volley":
        out["MATCH"] = score                       # en sets
        # points de chaque set (marchés « 1er set »), seulement si les sets gagnés s'en déduisent
        if score and periodes and (sum(a > b for a, b in periodes), sum(b > a for a, b in periodes)) == tuple(score):
            for i, p in enumerate(periodes):
                out[f"SET{i + 1}"] = p
            out["POINTS"] = somme(periodes)
    elif sport in ("handball", "rugby"):
        out["MATCH"] = score
        if len(reg) >= 2 and not any(l in hors_reg for l in lab[:2]):
            out["MT1"], out["MT2"] = reg[0], reg[1]    # deux mi-temps ; le score final peut compter la prolongation
    else:
        out["MATCH"] = score
    return out


def _regler_abandon(p: dict, scores: dict) -> str | None:
    """Tennis, abandon ou disqualification : seuls les paris déjà décidés sont réglés, les autres remboursés.

    Winamax, Unibet, NetBet, PMU : les paris sur une période terminée sont maintenus ; un « plus de X jeux »
    déjà dépassé est gagnant (et le « moins » perdant). Nombre de sets : validé s'il est certain à la fin d'un
    set chez Winamax et Unibet, remboursé chez NetBet (« le set en question n'a pas été mené à son terme »).

    Winamax, « Garantie Abandon » (annoncée le 3/1/2026, simples ATP/WTA, vainqueur du match) : abandon après au
    moins un set terminé, le pari sur le joueur qui reste est gagné, celui sur le joueur qui abandonne remboursé.
    Le joueur qui reste n'est connu que par ESPN (``VAINQUEUR_ABANDON``, simples ATP/WTA seulement) : sans lui
    (Challenger, ITF, double, ESPN absent), le pari est remboursé comme avant.

    PMU (règlement du 01/12/2026, tennis chap. 1) : vainqueur du match, « Le joueur qui abandonne ou est disqualifié
    sera considéré comme perdant » si au moins un set a été joué en entier ; avant, remboursé. Sans le nom du joueur
    qui reste, le pari n'est pas réglé (None) : un remboursement serait faux.
    """
    m, per, i, ligne = p["marche"], p["periode"], p["issue"], p.get("ligne")
    bookmaker = (p.get("bookmaker") or "").lower()
    if (m == "VAINQUEUR" and per == "MATCH" and bookmaker == "winamax"
            and scores.get("SETS_TERMINES", 0) >= 1 and scores.get("VAINQUEUR_ABANDON") in ("DOM", "EXT")):
        return "gagne" if i == scores["VAINQUEUR_ABANDON"] else "rembourse"
    if m == "VAINQUEUR" and per == "MATCH" and bookmaker == "pmu" and scores.get("SETS_TERMINES", 0) >= 1:
        if scores.get("VAINQUEUR_ABANDON") not in ("DOM", "EXT"):
            return None
        return "gagne" if i == scores["VAINQUEUR_ABANDON"] else "perdu"
    if per.startswith("SET"):
        if per in scores:
            return regler({**p}, {k: v for k, v in scores.items() if k != "ABANDON"}) or "rembourse"
        return "rembourse"
    if m in ("JEUX_TOTAL", "JEUX_TOTAL_DOM", "JEUX_TOTAL_EXT"):
        d, e = scores.get("JEUX", (0, 0))
        t = {"JEUX_TOTAL": d + e, "JEUX_TOTAL_DOM": d, "JEUX_TOTAL_EXT": e}[m]
        if t > ligne:
            return "gagne" if i == "PLUS" else "perdu"
        return "rembourse"
    if m == "SETS_TOTAL" and (p.get("bookmaker") or "").lower() != "netbet":
        certains = scores.get("SETS_TERMINES", 0) + 1
        if certains > ligne:
            return "gagne" if i == "PLUS" else "perdu"
        return "rembourse"
    return "rembourse"


SOUS_PERIODES = {"MT1", "MT2", "P1", "P2", "P3", "QT1", "QT2", "QT3", "QT4"}


def regler(p: dict, scores: dict[str, tuple[int, int]]) -> str | None:
    """Statut du pari, ou None si les scores ne suffisent pas."""
    statut = _regler(p, scores)
    if statut is None and p.get("sport") != "tennis":
        statut = _deduire_sans_periode(p, scores)
    return statut


def _deduire_sans_periode(p: dict, scores: dict) -> str | None:
    """Quand le score d'une période manque, certains paris sont quand même tranchés par le score final :
    une équipe ne marque jamais plus dans une période que dans tout le match. Exemples : match fini 0-0 ->
    toutes les périodes à 0-0 ; « mi-temps/fin : X / Y » perdu si Y n'a pas gagné le match ; « score exact
    2-1 à la mi-temps » perdu si le match a fini 1-1 ; « plus de 2,5 buts en 1re mi-temps » perdu s'il y a
    eu 2 buts dans le match."""
    fin = scores.get("MATCH")
    m, per, i, ligne = p["marche"], p["periode"], p["issue"], p.get("ligne")
    if not fin or m.startswith(("CORNERS_", "CARTONS_", "JEUX_", "SETS_", "POINTS_")):
        return None
    d, e = fin
    if m == "HALF_TIME_FULL_TIME" and per == "MATCH":
        if (d, e) == (0, 0):
            return _regler(p, {**scores, "MT1": (0, 0)})
        r = "DOM" if d > e else "EXT" if e > d else "NUL"
        return "perdu" if i.split("/")[-1] != r else None
    if per not in SOUS_PERIODES:
        return None
    if (d, e) == (0, 0):
        return _regler(p, {**scores, per: (0, 0)})
    if m == "CORRECT_SCORE" and "-" in i:
        a, b = (int(x) for x in i.split("-"))
        return "perdu" if a > d or b > e else None
    if m == "BOTH_TEAMS_TO_SCORE" and (d == 0 or e == 0):
        return "perdu" if i == "YES" else "gagne"
    if m in ("TOTAL", "TOTAL_DOM", "TOTAL_EXT") and ligne is not None:
        maxi = {"TOTAL": d + e, "TOTAL_DOM": d, "TOTAL_EXT": e}[m]
        if maxi == 0:
            return _regler(p, {**scores, per: (0, 0)})
        if maxi <= ligne - 0.5:                       # même en marquant tout dans la période, sous la ligne
            return "perdu" if i == "PLUS" else "gagne"
    return None


def _regler(p: dict, scores: dict[str, tuple[int, int]]) -> str | None:
    if scores.get("ABANDON"):
        return _regler_abandon(p, scores)
    m, per, i, ligne = p["marche"], p["periode"], p["issue"], p.get("ligne")
    unite_jeux = m.startswith("JEUX_")
    if m.startswith("CARTONS_"):
        return None
    if m.startswith("CORNERS_"):                   # corners : seulement si saisis à la main
        m = m[8:]
        s = scores.get("CORNERS" if per == "MATCH" else f"CORNERS_{per}")
    elif unite_jeux:
        m = m[5:]
        s = scores.get("JEUX") if per == "MATCH" else scores.get(per)
    elif m.startswith("SETS_"):
        m = m[5:]
        s = scores.get("MATCH")
    elif m.startswith("POINTS_"):                  # volley : points d'un set, ou de tout le match
        m = m[7:]
        s = scores.get("POINTS") if per == "MATCH" else scores.get(per)
    else:
        s = scores.get(per)
    if not s:
        return None
    d, e = s
    if p.get("sport") == "hockey" and per == "MATCH" and d == e:
        # Un match de hockey ne finit jamais à égalité : ce score est celui des 60 minutes, publié comme final
        # par une source sans la prolongation. Aucun pari « prolongation incluse » ne peut en être déduit
        # (docs/historique/audit-bilans.md : 3 « vainqueur » remboursés à tort). Reste « à régler ».
        return None
    if m in ("RESULTAT_1N2", "VAINQUEUR"):
        gagnant = "DOM" if d > e else "EXT" if e > d else "NUL"
        if m == "VAINQUEUR" and gagnant == "NUL":
            return "rembourse"
        return "gagne" if gagnant == i else "perdu"
    if m == "AVANCE_OU_GAGNE":
        # Gagné si l'équipe gagne, ou si elle a mené un jour de `ligne`. Le déroulé n'est pas connu : la
        # mi-temps suffit à le prouver ; une équipe qui finit sous `ligne` buts n'a jamais mené de `ligne`.
        pour, contre = (d, e) if i == "DOM" else (e, d)
        if pour > contre:
            return "gagne"
        mt = scores.get("MT1")
        if mt and per in ("MATCH", "TEMPS_REG"):
            pour_mt, contre_mt = (mt[0], mt[1]) if i == "DOM" else (mt[1], mt[0])
            if pour_mt - contre_mt >= ligne:
                return "gagne"
            # Avance maximale possible, en marquant tous ses buts d'abord : ses buts de 1re mi-temps, puis tous
            # ses buts moins ceux encaissés avant la pause. Sous `ligne`, l'avance demandée n'a jamais existé
            # (ex. 1-1 puis 2-2) : perdu, sans attendre une saisie à la main.
            if 0 <= pour_mt <= pour and max(pour_mt, pour - contre_mt) < ligne:
                return "perdu"
        return "perdu" if pour < ligne else None
    if m == "DRAW_NO_BET":
        if d == e:
            return "rembourse"
        return "gagne" if (d > e) == (i == "DOM") else "perdu"
    if m == "DOUBLE_CHANCE":
        r = "DOM" if d > e else "EXT" if e > d else "NUL"
        return "gagne" if r in {"HOME_DRAW": ("DOM", "NUL"), "HOME_AWAY": ("DOM", "EXT"),
                                "DRAW_AWAY": ("NUL", "EXT")}[i] else "perdu"
    if m == "HANDICAP":
        v = (d - e + ligne) if i == "DOM" else (e - d - ligne)
        return _ligne_asiatique(v, ligne)
    if m == "HANDICAP_3":
        v = d + ligne - e
        r = "DOM" if v > 0 else "EXT" if v < 0 else "NUL"
        return "gagne" if r == i else "perdu"
    if m in ("TOTAL", "TOTAL_DOM", "TOTAL_EXT"):
        t = {"TOTAL": d + e, "TOTAL_DOM": d, "TOTAL_EXT": e}[m]
        v = (t - ligne) if i == "PLUS" else (ligne - t)
        return _ligne_asiatique(v, ligne)
    if m == "BOTH_TEAMS_TO_SCORE":
        return "gagne" if (d > 0 and e > 0) == (i == "YES") else "perdu"
    if m == "CORRECT_SCORE":
        return "gagne" if f"{d}-{e}" == i else "perdu"
    if m == "HALF_TIME_FULL_TIME":
        mt = scores.get("MT1")
        if not mt:
            return None
        r = lambda a, b: "DOM" if a > b else "EXT" if b > a else "NUL"  # noqa: E731
        return "gagne" if f"{r(*mt)}/{r(d, e)}" == i else "perdu"
    if m in ("RESULTAT_TOTAL", "RESULTAT_BTTS") and "/" in i:
        # combinés : les deux conditions à la fois (lignes en ,5 : jamais de remboursement)
        qui, cond = i.split("/", 1)
        gagnant = "DOM" if d > e else "EXT" if e > d else "NUL"
        if m == "RESULTAT_TOTAL":
            if ligne is None:
                return None
            ok = (d + e > ligne) if cond == "PLUS" else (d + e < ligne)
        else:
            ok = (d > 0 and e > 0) == (cond == "YES")
        doubles = {"HOME_DRAW": ("DOM", "NUL"), "HOME_AWAY": ("DOM", "EXT"), "DRAW_AWAY": ("NUL", "EXT")}
        return "gagne" if gagnant in doubles.get(qui, (qui,)) and ok else "perdu"
    return None


def appliquer(paris: list[dict], resultats: dict[str, dict], manuels: dict, maintenant: datetime | None = None,
              reportes: dict[str, datetime] | None = None):
    """Règle les paris en cours. `resultats` : match_id -> {"sport", "score", "periodes", "libelles", "final"}.
    `reportes` : match_id -> nouvelle date des matchs reportés (ils restent en cours)."""
    maintenant = maintenant or datetime.now(timezone.utc)
    reportes = reportes or {}
    for p in paris:
        if p["statut"] not in ("en_cours", "a_regler"):
            corriger(p, manuels.get(p.get("id")), maintenant)
            continue
        statut, preuve, refus = statut_saisi(manuels.get(p["id"]))
        if refus:
            _alerte(p, refus)
        if statut is None:
            r = resultats.get(p["match_id"])
            m = manuels.get(p["match_id"])
            if isinstance(m, dict) and m.get("score") and not _texte(m.get("source")):
                _alerte(p, "reglement_manuel_sans_source")
            elif isinstance(m, dict) and m.get("score"):
                sc = {"MATCH": tuple(m["score"])}
                if m.get("periodes"):                 # score de chaque période réglementaire (ex. manches)
                    ps = [tuple(x) for x in m["periodes"]]
                    sc = {**scores_par_periode(p["sport"], sc["MATCH"], ps, [str(i + 1) for i in range(len(ps))]), **sc}
                if m.get("mi_temps"):
                    sc["MT1"] = tuple(m["mi_temps"])
                    sc["MT2"] = (sc["MATCH"][0] - sc["MT1"][0], sc["MATCH"][1] - sc["MT1"][1])
                if m.get("temps_reglementaire"):
                    sc["TEMPS_REG"] = tuple(m["temps_reglementaire"])
                if m.get("corners"):
                    sc["CORNERS"] = tuple(m["corners"])
                if m.get("corners_mi_temps"):
                    sc["CORNERS_MT1"] = tuple(m["corners_mi_temps"])
                # Une correction du score final ne doit pas bloquer pour toujours
                # un pari de mi-temps lorsque son détail arrive ensuite. Le score
                # automatique doit confirmer exactement le final saisi, et être
                # autorisé pour CE pari (les secours ne couvrent pas toute période).
                ajoutes = {}
                if r and r.get("final") and tuple(r.get("score") or ()) == tuple(m["score"]) and (
                        "id_paris_autorises" not in r or p["id"] in r["id_paris_autorises"]):
                    auto = scores_par_periode(p["sport"], r["score"], r.get("periodes", []), r.get("libelles", []))
                    ajoutes = {k: v for k, v in auto.items() if k not in sc}
                    sc = {**ajoutes, **sc}
                statut = regler(p, sc)
                preuve = {"origine": "résultat saisi à la main", "source": m.get("source"), "scores": sc}
                if ajoutes:
                    preuve["sources_detail"] = r.get("sources")
            elif r and r.get("final") and r.get("annule") and (
                    "id_paris_autorises" not in r or p["id"] in r["id_paris_autorises"]):
                # forfait avant le match : aucun jeu, tous les paris remboursés (docs/reglements.md)
                statut = "rembourse"
                preuve = {"origine": "automatique", "sources": r.get("sources"), "annule": True}
            elif r and r.get("final") and ("id_paris_autorises" not in r or p["id"] in r["id_paris_autorises"]):
                if r.get("scores"):
                    # match frère déjà réglé (cotes/resultats.py, par_freres) : ses scores par période, tels quels
                    sc = {k: tuple(v) if isinstance(v, (list, tuple)) else v for k, v in r["scores"].items()}
                else:
                    sc = scores_par_periode(p["sport"], r["score"], r["periodes"], r["libelles"])
                    if r.get("abandon") and p["sport"] == "tennis":
                        sc["ABANDON"] = True           # même quand le détail des sets est incohérent avec le score
                        if r.get("abandon_vainqueur"):
                            sc["VAINQUEUR_ABANDON"] = r["abandon_vainqueur"]   # simple ATP/WTA, d'après ESPN
                    if r.get("corners"):
                        sc["CORNERS"] = tuple(r["corners"])
                statut = regler(p, sc)
                preuve = {"origine": "automatique", "sources": r.get("sources"), "score": r["score"],
                          "periodes": r["periodes"], "scores": sc}
                if r.get("preuve_source"):
                    preuve["preuve_source"] = r["preuve_source"]
                if r.get("frere"):
                    preuve["frere"] = r["frere"]
        if statut in GAIN:
            p["statut"] = statut
            p["gain"] = gain(statut, p["mise"], p["cote"])
            p["regle_le"] = maintenant.isoformat(timespec="seconds")
            # trace du règlement : score retenu, ses sources, ce qui a été comparé à la ligne du pari
            p["preuve_reglement"] = {**(preuve or {}), "periode_utilisee": p.get("periode"), "version": VERSION}
            continue
        try:
            debut = datetime.fromisoformat(str(p.get("debut")).replace("Z", "+00:00"))
            if debut.tzinfo is None or debut.utcoffset() is None:
                raise ValueError("Date sans fuseau")
        except (TypeError, ValueError):
            _alerte(p, "date_debut_absente_ou_invalide")
            p["statut"] = "a_regler"
            continue
        if p["match_id"] in reportes:              # match reporté, pas encore joué : on attend
            p["statut"] = "en_cours"
            p["reporte_au"] = reportes[p["match_id"]].isoformat(timespec="seconds")
        elif maintenant - debut > timedelta(hours=12):
            p["statut"] = "a_regler"              # résultat introuvable : à régler à la main


# Saisies tolérées pour un statut (« gagné » au lieu de « gagne »…) : ramenées au statut du moteur.
STATUTS_SAISIS = {"gagné": "gagne", "remboursé": "rembourse", "demi-gagné": "demi_gagne", "demi_gagné": "demi_gagne",
                  "demi-gagne": "demi_gagne", "demi-perdu": "demi_perdu"}


def _texte(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def statut_saisi(v) -> tuple[str | None, dict | None, str | None]:
    """Règlement à la main sous l'identifiant d'un pari : ``(statut, preuve, alerte)``.

    Forme exigée depuis l'audit du 20/11/2026 : ``{"statut": "rembourse", "source": "<où le résultat a été lu>",
    "score": [2, 1]}`` (ou ``"motif"`` à la place du score : match annulé, joueur absent…). Un statut sans source ni
    score/motif n'est plus appliqué : 74 des 76 remboursements manuels d'avant n'avaient aucune trace. Un statut mal
    écrit n'empêche plus le règlement automatique par le score."""
    if v is None or v == "supprime" or (isinstance(v, dict) and "statut" not in v):
        return None, None, None
    if not isinstance(v, dict):
        v = {"statut": v}
    statut = v.get("statut")
    statut = STATUTS_SAISIS.get(statut.strip().lower(), statut.strip().lower()) if isinstance(statut, str) else statut
    if statut == "supprime":
        return None, None, None
    if statut not in GAIN:
        return None, None, "statut_reglement_inconnu"
    if not _texte(v.get("source")) or not (v.get("score") or _texte(v.get("motif"))):
        return None, None, "reglement_manuel_sans_preuve"
    preuve = {"origine": "statut saisi à la main", "source": v["source"].strip()}
    preuve.update({k: v[k] for k in ("score", "motif") if v.get(k)})
    return statut, preuve, None


def est_supprime(v) -> bool:
    """Pari annulé à la main (pris sur un match mal associé) : ``"supprime"`` ou ``{"statut": "supprime", …}``."""
    return v == "supprime" or (isinstance(v, dict) and v.get("statut") == "supprime")


def corriger(p: dict, statut, maintenant: datetime) -> bool:
    """Corrige un pari déjà réglé quand ``resultats_manuels.json`` donne un autre statut sous son identifiant.

    Un règlement automatique peut être faux (mauvais match, score erroné d'une source) : sans cela, rien ne
    permettait de le reprendre. La date du règlement reste celle d'origine (les courbes ne bougent pas dans le
    temps) ; la trace garde l'ancien statut et la date de la correction. Même forme exigée que ``statut_saisi``."""
    statut, preuve, _ = statut_saisi(statut)
    if statut is None or p.get("statut") not in GAIN or statut == p["statut"]:
        return False
    ancienne = p.get("preuve_reglement") or {}
    p["preuve_reglement"] = {**preuve, "corrige_le": maintenant.isoformat(timespec="seconds"),
                             "ancien_statut": p["statut"], "ancienne_origine": ancienne.get("origine"),
                             "anciennes_sources": ancienne.get("sources"), "periode_utilisee": p.get("periode"),
                             "version": VERSION}
    p["statut"] = statut
    p["gain"] = gain(statut, p["mise"], p["cote"])
    return True


def _alerte(p: dict, code: str) -> None:
    """Trace stable : les appels répétés ne font pas grossir le pari."""
    alertes = p.setdefault("alertes", [])
    if code not in alertes:
        alertes.append(code)
