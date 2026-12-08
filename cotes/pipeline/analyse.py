"""Analyse du cycle (déplacée de scripts/cycle.py, E3.3) : association des matchs, historique des références,
contrôle des intitulés, comparaison, props, mouvement de la cote juste, écarts d'affichage et surebets."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from cotes import boosts, comparaison, controle, echecs, historiques, modele_lignes, surebets
from cotes.depot.json_io import ecrire_json, lire_json
from cotes.pipeline.contexte import Contexte
from cotes.pipeline.outils import etape
from cotes.pipeline.sauvegarde import lire_controle
from cotes.sources import registre as registre_sources


def analyser(ctx: Contexte, annexes_apres: bool = False) -> None:
    """Remplit ``ctx.index``, ``ctx.etat_controle`` et ``ctx.opportunites`` ; écrit props_joueurs.json et
    props_papier.json. ``annexes_apres`` : l'historique des références, les props, Euria et les défis (rien de ce
    qui décide ou alerte un pari) sont laissés à ``annexes``, appelée après l'envoi des alertes (serveur)."""
    donnees, maintenant, journal = ctx.donnees, ctx.maintenant, ctx.journal
    francais, references, hors = ctx.francais, ctx.references, ctx.hors_consensus
    poly, sm_lignes = ctx.polymarket, ctx.smarkets
    # 3. contrôle de conformité des marchés (cumulé d'un cycle à l'autre), comparaison et paris simulés :
    #    seules les cotes dont l'intitulé est contrôlé conforme peuvent donner un pari.
    #    Le contrôle reste celui des références déjà en place : Smarkets a sa table,
    #    pas une nouvelle mesure de conformité.
    index = etape("association", journal, comparaison.indexer, francais, references) or {}
    if comparaison.ERREURS_INDEX:          # une référence défaillante, les autres associées quand même
        journal["association_erreurs"] = dict(comparaison.ERREURS_INDEX)
    if not annexes_apres:
        historique_references(ctx, index)
    index_controle = {n: v for n, v in index.items() if n not in registre_sources.hors_controle()}
    # bourses en secours, pour les seuls marchés qu'elles sont seules à coter (controle.MARCHES_BOURSES_SEULES)
    mesures = controle.mesurer(francais, index_controle,
                               secours={n: v for n, v in index.items() if n in registre_sources.hors_controle()})
    etat_controle = controle.mettre_a_jour(lire_controle(donnees), mesures, journal["debut"])
    suspects = controle.matchs_suspects(mesures)
    etat_controle["matchs_suspects"] = [
        {"match_id": l["match_id"], "bookmaker": l["source"], "match": f'{l["domicile"]} – {l["exterieur"]}',
         "rapport_median": suspects[l["match_id"]]}
        for l in {l["match_id"]: l for l, *_ in mesures if l["match_id"] in suspects}.values()]
    journal["controle"] = controle.resume(etat_controle) | {"mesures": len(mesures),
                                                            "matchs_suspects": len(suspects)}
    # Lignes à demi-ligne que Pinnacle ne cote pas : cote juste estimée par modèle, table « Modèle » observée,
    # jamais dans le consensus ni dans le contrôle des intitulés (cotes/modele_lignes.py).
    index_modele, journal["modele_lignes"] = etape("modele_lignes", journal, modele_lignes.estimer,
                                                   index, francais) or ({}, {})
    index_cmp = {**index, modele_lignes.NOM: index_modele} if index_modele else index
    references_cmp = {**references, modele_lignes.NOM: []} if index_modele else references
    opportunites = etape("comparaison", journal, comparaison.comparer, francais, references_cmp,
                         index=index_cmp, controle=(etat_controle, suspects),
                         hors_consensus=set(hors or ()) | {modele_lignes.NOM}) or []
    if not annexes_apres:
        props_du_cycle(ctx)
    for o in opportunites:           # marqueur de cycle : sert à la persistance (Qwen) et au diagnostic
        o["cycle_id"] = journal["debut"]
    # Mouvement de la cote juste de Pinnacle (dropping odds), inscrit dans le pari. Garde-fou : une cote Pinnacle de
    # référence inchangée depuis 10 min ou plus (copie de cache figée) rend l'opportunité suspecte, avant le placement.
    from cotes import mouvement
    journal["mouvement"] = mouvement.annoter(
        opportunites, index,
        ctx.reprise.with_name("ancres_mouvement.json.gz") if ctx.reprise else None, maintenant)
    # Écarts d'affichage, y compris quand Smarkets ne décide pas. Avant le placement :
    # le pari enregistre les trois champs.
    # L'index de l'association contient déjà Polymarket et Smarkets (mêmes lignes) : pas de seconde association.
    references_ecarts = {"Polymarket": poly, "Smarkets": sm_lignes}
    comparaison.annoter_ecarts(opportunites, francais, references_ecarts,
                               index={n: index[n] for n in references_ecarts
                                      if n in index and references.get(n) is references_ecarts[n]})
    # Surebets entre bookmakers français : mêmes cotes, même association, même contrôle des intitulés.
    journal["surebets"] = surebets_du_cycle(donnees, francais, index, (etat_controle, suspects), journal)
    # Cotes boostées comparées à la cote juste (cycle complet hors cycle rapide : quelques demandes réseau de plus).
    if (ctx.mode == "complet" and not journal.get("cycle_rapide")
            and os.environ.get("SOURCE_BOOSTS", "direct").strip().lower() != "off"):
        journal["boosts"] = boosts_du_cycle(donnees, francais, index, journal, controle=(etat_controle, suspects),
                                            lire=ctx.boosts_lus.result if ctx.boosts_lus is not None else None)
    ctx.index, ctx.etat_controle, ctx.opportunites, ctx.suspects = index, etat_controle, opportunites, suspects
    ctx.index_modele = index_modele
    if not annexes_apres:
        euria_et_defis(ctx)


def historique_references(ctx: Contexte, index: dict) -> None:
    """Historique des références, relevé des sources et rapprochements : jamais bloquant."""
    try:
        ctx.journal["historique_references"] = historiques.enregistrer(ctx.donnees, ctx.francais, ctx.references,
                                                                       index, ctx.maintenant)
    except Exception as e:  # noqa: BLE001
        ctx.journal["historique_references"] = {"erreur": echecs.noter(ctx.journal, "historique_references", e,
                                                                       ctx.maintenant)}


def props_du_cycle(ctx: Contexte) -> None:
    """Props joueurs comparés aux références (props_joueurs.json) et suivi « papier » (props_papier.json)."""
    donnees, maintenant, journal = ctx.donnees, ctx.maintenant, ctx.journal
    francais, references, pin, poly = ctx.francais, ctx.references, ctx.pinnacle, ctx.polymarket
    from cotes import props as props_joueurs
    rapproches = props_joueurs.comparer(francais, references) or []
    journal["props_joueurs"] = {
        **props_joueurs.compter(list(pin) + list(francais)),
        "rapproches": len(rapproches),
        "valeur": sum(1 for r in rapproches if r.get("valeur")),
    }
    ecrire_json(donnees / "props_joueurs.json",
                {"maj": journal["debut"], "lignes": rapproches}, compact=True)
    from cotes import props_papier
    papier = props_papier.lire(donnees)
    seuil_props = props_papier.seuil()
    journal["props_papier"] = {
        "seuil": seuil_props,
        "nouveaux": props_papier.enregistrer(papier, rapproches, maintenant, seuil_props),
        "clotures": props_papier.clotures(papier, pin, maintenant),
        "polymarket": props_papier.verdict_polymarket(poly),
    }
    papier["polymarket"] = journal["props_papier"]["polymarket"]
    papier["fanduel"] = journal.get("props_fanduel") or {}
    papier["draftkings"] = {"props": journal.get("props_draftkings") or {}, "matchs": journal.get("matchs_draftkings") or {},
                            "lecture": journal.get("draftkings") or {}}
    props_papier.ecrire(donnees, papier)


def euria_et_defis(ctx: Contexte) -> None:
    controle_du_cycle = (ctx.etat_controle, ctx.suspects)
    # Page Euria : milieux en value, milieux dynamiques sur les paris ouverts et conversions de freebets (cotes/euria.py).
    ctx.journal["euria"] = euria_du_cycle(ctx.donnees, ctx.francais, ctx.index, controle_du_cycle, ctx.journal,
                                          paris=ctx.paris or None)
    # Défis des bookmakers (page Défis) : défis relus au plus toutes les 30 min (cycle complet hors cycle rapide),
    # réserve de paris à chaque cycle (cotes/defis.py).
    ctx.journal["defis"] = defis_du_cycle(ctx.donnees, ctx.francais, ctx.index, controle_du_cycle, ctx.journal,
                                          relire=ctx.mode == "complet" and not ctx.journal.get("cycle_rapide"),
                                          lire=ctx.defis_lus.result if ctx.defis_lus is not None else None)


def annexes(ctx: Contexte) -> None:
    """Étapes d'analyse sans effet sur les paris ni les alertes, quand ``analyser`` les a laissées pour après."""
    historique_references(ctx, ctx.index)
    props_du_cycle(ctx)
    euria_et_defis(ctx)


def surebets_du_cycle(donnees: Path, francais: list[dict], index: dict, controle_du_cycle: tuple[dict, dict],
                      journal: dict, maintenant: datetime | None = None) -> dict:
    """Détecte les surebets du cycle, met à jour leurs épisodes et écrit ``surebets.json``. Jamais bloquant.

    Heure de détection : l'heure réelle (les cotes françaises sont lues après le début du cycle)."""
    try:
        maintenant = maintenant or datetime.now(timezone.utc)
        actuels, bilan = surebets.detecter(francais, index, maintenant, controle_du_cycle)
        etat = surebets.suivre(lire_json(donnees / "surebets.json", {}), actuels, maintenant)
        ecrire_json(donnees / "surebets.json", surebets.publier(actuels, etat, maintenant, bilan), compact=True)
        return {"surebets": bilan["surebets"], "suspects": bilan["suspects"],
                "verifies": sum(bool(s.get("verifie")) for s in actuels if not s.get("suspect")),
                "familles": bilan["familles"]}
    except Exception as e:  # noqa: BLE001 - un surebet ne doit jamais arrêter le cycle
        return {"erreur": echecs.noter(journal, "surebets", e, maintenant)}


def _paris_ouverts_milieux(donnees: Path, paris: list[dict] | None, maintenant: datetime) -> list[dict]:
    """Paris joués (règle de jeu, uniques), en cours et à venir sur un marché à demi-ligne (milieux dynamiques)."""
    from cotes import simulation
    if paris is not None:
        tous = paris
    else:
        doc = lire_json(donnees / "paris.json", {})
        tous = doc.get("paris") if isinstance(doc, dict) else doc
    if not isinstance(tous, list) or not tous:
        return []
    sources = simulation.compteur_sources(tous)
    joues = [p for p in tous if isinstance(p, dict) and simulation.motif_hors_jeu(p, sources(p)) is None]
    uniques = simulation.premiers_par_selection(joues)
    out = []
    for p in joues:
        if id(p) not in uniques or p.get("statut") != "en_cours":
            continue
        if p.get("marche") not in surebets.DEMI_LIGNE or not surebets.demi_ligne(p.get("ligne")):
            continue
        debut = surebets._t(p.get("debut"))
        if debut is None or debut <= maintenant:
            continue
        m = simulation.mise_jouee(p, sources(p))
        out.append({**p, "mise_kelly": m} if m > 0 and not p.get("mise_kelly") else p)
    return out


def euria_du_cycle(donnees: Path, francais: list[dict], index: dict, controle_du_cycle: tuple[dict, dict] | None,
                   journal: dict, maintenant: datetime | None = None,
                   paris: list[dict] | None = None) -> dict:
    """Milieux, milieux dynamiques et conversions de freebets du cycle, écrits dans ``euria.json``. Jamais bloquant."""
    try:
        from cotes import euria
        maintenant = maintenant or datetime.now(timezone.utc)
        ouverts = _paris_ouverts_milieux(donnees, paris, maintenant)
        calcul = euria.calculer(francais, index, maintenant, controle_du_cycle, paris_ouverts=ouverts)
        etat = lire_json(donnees / "euria.json", {})
        etat = etat if isinstance(etat, dict) else {}
        # milieux réglés : archivés d'abord (euria_regles/AAAA-MM.json, gardés pour toujours), retirés de euria.json
        # ensuite ; l'archive d'un seul fichier du 25/11 (euria_regles.json) est versée dans les mois puis supprimée
        regles = [e for e in etat.get("episodes_milieux") or [] if isinstance(e, dict) and e.get("cle") and "resultat_100" in e]
        ancienne = lire_json(donnees / "euria_regles.json", None)
        if isinstance(ancienne, dict):
            regles += [e for e in ancienne.get("episodes") or [] if isinstance(e, dict)]
        modifies, archives = euria.archiver({m: lire_json(donnees / "euria_regles" / f"{m}.json", {})
                                             for m in {euria.mois(e) for e in regles}}, regles, maintenant)
        for m, doc in modifies.items():
            ecrire_json(donnees / "euria_regles" / f"{m}.json", doc, compact=True)
        if ancienne is not None:
            (donnees / "euria_regles.json").unlink()
        episodes = euria.suivre(etat, calcul["milieux"], maintenant, {e["cle"] for e in regles})
        ecrire_json(donnees / "euria.json", euria.publier(calcul, episodes, maintenant), compact=True)
        value = sum(1 for m in calcul["milieux"] if m.get("en_value", True))
        dyn = len(calcul.get("milieux_dynamiques") or [])
        res = {"milieux": value, "hors_value": len(calcul["milieux"]) - value,
               "conversions": sum(len(x) for x in calcul["conversions"].values()), "archives": archives}
        if dyn:
            res["dynamiques"] = dyn
        return res
    except Exception as e:  # noqa: BLE001 - la page Euria ne doit jamais arrêter le cycle
        return {"erreur": echecs.noter(journal, "euria", e, maintenant)}


def defis_du_cycle(donnees: Path, francais: list[dict], index: dict, controle_du_cycle: tuple[dict, dict] | None,
                   journal: dict, relire: bool = True, lire=None, maintenant: datetime | None = None) -> dict:
    """Défis lus (Unibet), réserve de paris avec cote juste et taux de conversion des freebets, écrits dans
    ``defis.json`` (page Défis). Jamais bloquant. ``lire`` remplace la lecture réseau (tests)."""
    try:
        from cotes import defis
        maintenant = maintenant or datetime.now(timezone.utc)
        precedent = lire_json(donnees / "defis.json", {})
        precedent = precedent if isinstance(precedent, dict) else {}
        lus, erreurs, lu_le = precedent.get("defis") or [], precedent.get("erreurs") or {}, precedent.get("defis_lus")
        if relire and defis.a_relire(precedent, maintenant):
            lus, erreurs = (lire or (lambda: defis.lire_tous(maintenant)))()
            if not lus and erreurs:         # lecture en échec : les défis d'avant restent affichés
                lus = precedent.get("defis") or []
            lu_le = maintenant.isoformat(timespec="seconds")
        pool = defis.reserve(francais, index, maintenant, controle_du_cycle)
        taux = defis.taux_conversion(lire_json(donnees / "euria.json", {}))
        ecrire_json(donnees / "defis.json", defis.publier(lus, lu_le, erreurs, pool, taux, maintenant), compact=True)
        return {"defis": len(lus), "erreurs": erreurs, "paris": {b: len(r["paris"]) for b, r in pool.items()}}
    except Exception as e:  # noqa: BLE001 - un défi ne doit jamais arrêter le cycle
        return {"erreur": echecs.noter(journal, "defis", e, maintenant)}


def boosts_du_cycle(donnees: Path, francais: list[dict], index: dict, journal: dict,
                    lire=None, maintenant: datetime | None = None, controle: tuple[dict, dict] | None = None) -> dict:
    """Lit les boosts (Winamax, Unibet, NetBet, OlyBet), les évalue, cherche ceux qu'on peut couvrir pour un gain
    garanti, met à jour leurs épisodes et écrit ``boosts.json``. Jamais bloquant.
    ``lire`` remplace la lecture réseau (tests) ; ``controle`` : contrôle des intitulés du cycle (couvertures)."""
    try:
        from cotes.direct import boosts_sites
        maintenant = maintenant or datetime.now(timezone.utc)
        lus, erreurs = (lire or (lambda: boosts_sites.lire_tous(maintenant)))()
        actuels = boosts.evaluer(lus, francais, index, maintenant)
        precedent = lire_json(donnees / "boosts.json", {})
        etat = boosts.suivre(precedent, actuels, maintenant)
        couverts = boosts.couverts(actuels, francais, index, maintenant, controle)
        etat["episodes_couverts"] = boosts.suivre_couverts(precedent, couverts, maintenant)
        par_book: dict[str, int] = {}
        for b in lus:
            par_book[b.get("bookmaker")] = par_book.get(b.get("bookmaker"), 0) + 1
        bilan = {"lus": len(lus), "evalues": sum(b.get("value") is not None for b in actuels),
                 "couverts": sum(not c.get("suspect") for c in couverts), "par_bookmaker": par_book, "erreurs": erreurs}
        ecrire_json(donnees / "boosts.json", boosts.publier(actuels, etat, maintenant, bilan, couverts), compact=True)
        return bilan
    except Exception as e:  # noqa: BLE001 - un boost ne doit jamais arrêter le cycle
        return {"erreur": echecs.noter(journal, "boosts", e, maintenant)}
