"""Règlement des paris (déplacé de scripts/cycle.py, E3.1) : lecture des résultats, au plus une fois par
REGLEMENT_MINUTES, depuis la collecte ou le cycle « règlement seul » (reglement.yml)."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cotes import euria, flashscore, livescore, propline, reglement, resultats_nhl, scores365, theodds, thesportsdb
from cotes import resultats as resultats_mod
from cotes import winamax_suivi
from cotes.depot.json_io import ecrire_json, lire_json
from cotes.pipeline.contexte import Contexte
from cotes.pipeline.outils import charger_paris, etape, signaler

# minutes minimum entre deux règlements (le cycle de 5 min ne lit les résultats qu'une fois par heure)
REGLEMENT_MINUTES = float(os.environ.get("REGLEMENT_MINUTES", "55"))


def reglement_echu(etat: dict, maintenant: datetime, mode: str) -> bool:
    """Le cron et la collecte partagent le même délai et le même verrou de données.

    Une date absente ou invalide ne doit pas arrêter le règlement indéfiniment.
    Une petite dérive d'horloge reste tolérée ; une date très future est invalide.
    """
    if mode != "auto":
        return mode == "oui"
    try:
        dernier = datetime.fromisoformat(str(etat.get("dernier_reglement")).replace("Z", "+00:00"))
        if dernier.tzinfo is None or dernier > maintenant + timedelta(minutes=5):
            return True
        return maintenant - dernier >= timedelta(minutes=REGLEMENT_MINUTES)
    except (TypeError, ValueError, OverflowError):
        return True


def conserver_journal_reglement(etat: dict, journal: dict, effectue: bool) -> None:
    """Un cycle sans règlement conserve le dernier diagnostic réel affiché sur le site."""
    if effectue:
        etat["dernier_reglement"] = journal["debut"]
        etat["dernier_cycle_reglement"] = dict(journal)


def _regler_props(donnees: Path, enregistrements: list, maintenant: datetime) -> dict:
    """Feuilles ESPN des props fictifs encore ouverts. Aucun appel s'il n'y a rien à régler."""
    from cotes import props_papier
    from cotes.resultats import _espn_json, lire_espn
    doc = props_papier.lire(donnees)
    # milieux de la page Euria sur un joueur : chaque pari réglé comme un prop fictif, avec les mêmes feuilles
    doc_euria = lire_json(donnees / "euria.json", {})
    doc_euria = doc_euria if isinstance(doc_euria, dict) else {}
    milieux_joueurs = euria.paris_joueurs_a_regler(
        [e for e in doc_euria.get("episodes_milieux") or [] if isinstance(e, dict)], maintenant)
    jambes = [j for _, js in milieux_joueurs for j in js]
    ouverts = [p for p in doc.get("paris") or [] if p.get("statut") == "en_cours"
               and (props_papier._heure(p.get("debut")) or maintenant) <= maintenant] + jambes
    if not ouverts:
        return {"regles": 0, "feuilles": 0}
    matchs = props_papier.matchs_espn(enregistrements)
    # Relire ESPN pour chaque sport dont un prop ouvert n'a pas son match dans ce qui est déjà lu. Avant le
    # 11/11/2026, un sport déjà présent (matchs du jour) n'était jamais relu : un prop de la veille ne retrouvait
    # plus son match et restait en attente (Cooper Flagg, Darius Acuff).
    orphelins = [p for p in ouverts if props_papier._match_espn(p, matchs) is None]
    for sport in sorted({p.get("sport") for p in orphelins if p.get("sport")}):
        depuis = min((props_papier._heure(p.get("debut")) for p in orphelins if p.get("sport") == sport
                      and props_papier._heure(p.get("debut"))), default=maintenant)
        matchs += props_papier.matchs_espn(lire_espn(sport, depuis - timedelta(hours=12), maintenant))
    tous = {**doc, "paris": [*(doc.get("paris") or []), *jambes]}   # mêmes objets : doc est réglé en place
    ids = props_papier.feuilles_a_lire(tous, matchs, maintenant)
    sport_de = {str(m.get("espn_id")): m.get("sport") for m in matchs}
    feuilles = props_papier.charger_feuilles([(i, sport_de.get(i)) for i in ids if sport_de.get(i)], _espn_json)
    n = props_papier.regler(tous, matchs, feuilles, maintenant)
    props_papier.ecrire(donnees, doc)
    regles_milieux = sum(euria.regler_joueur(e, js) for e, js in milieux_joueurs)
    if regles_milieux:
        ecrire_json(donnees / "euria.json", doc_euria, compact=True)
    n_jambes = sum(1 for j in jambes if j.get("statut") != "en_cours")
    return {"regles": n - n_jambes, "feuilles": len(feuilles), "milieux_joueurs": regles_milieux}


def regler_episode(e: dict, resultat: dict) -> bool:
    """Règle un milieu avec le résultat validé de son match (cotes/resultats.py › consensus) : chaque pari est réglé
    comme un pari simulé, aux cotes et mises de la première lecture. Rend True si l'épisode est réglé."""
    if resultat.get("annule"):
        e.update(resultat_100=0.0, tombe=False, statuts=["rembourse", "rembourse"], score=None)
        return True
    scores = reglement.scores_par_periode(e.get("sport") or "", tuple(resultat["score"]),
                                  [tuple(x) for x in resultat.get("periodes") or []], resultat.get("libelles") or [])
    statuts = []
    for issue, ligne in zip(e["issues"], e["lignes"]):
        st = reglement.regler({"sport": e.get("sport"), "marche": e.get("marche"), "periode": e.get("periode"),
                       "issue": issue, "ligne": ligne}, scores)
        if st is None:
            return False
        statuts.append(st)
    e["statuts"] = statuts
    e["resultat_100"] = round(sum(reglement.gain(st, mise, cote) for st, mise, cote in zip(statuts, e["mises_100"], e["cotes"])), 2)
    e["tombe"] = all(st == "gagne" for st in statuts)
    e["score"] = list(scores.get(e.get("periode")) or resultat["score"])
    return True


def _regler_milieux(donnees: Path, doc: dict, milieux: list[dict], enregistrements: list, maintenant: datetime) -> dict:
    """Règle les milieux de la page Euria dont le match a un résultat validé et réécrit ``euria.json``."""
    par_id = {e.get("id"): e for e in doc.get("episodes_milieux") or [] if isinstance(e, dict)}
    regles = 0
    for p in milieux:
        r = resultats_mod.consensus(p, enregistrements, maintenant)
        if r and par_id.get(p["id"]) is not None and regler_episode(par_id[p["id"]], r):
            regles += 1
    if regles:
        ecrire_json(donnees / "euria.json", doc, compact=True)
    return {"a_regler": len(milieux), "regles": regles}


def regler_winamax(donnees: Path, suivi: list[dict], paires: list[tuple[dict, dict]], paris: list[dict],
                   enregistrements: list, manuels: dict, maintenant: datetime) -> dict:
    """Règle les values Winamax notées (``winamax_suivi.a_regler``) comme des paris, puis réécrit
    ``winamax_suivi.json``. Même cote déjà réglée comme pari (Winamax repris le 01/12/2026) : son statut tel quel ;
    sinon les résultats lus pour ce cycle et ceux des paris réglés sur le même match (``par_freres``)."""
    cle = lambda p: tuple(p.get(c) for c in ("match_id", "marche", "periode", "ligne", "issue", "joueur"))
    regles_paris = {cle(p): p["statut"] for p in paris if p.get("statut") in reglement.GAIN}
    wx, repris = [], 0
    for _, q in paires:
        statut = regles_paris.get(cle(q))
        if statut:
            q.update(statut=statut, gain=reglement.gain(statut, q["mise"], q["cote"]),
                     regle_le=maintenant.isoformat(timespec="seconds"))
            repris += 1
        else:
            wx.append(q)
    resultats = {}
    for p in wx:
        if p["match_id"] not in resultats and (r := resultats_mod.consensus(p, enregistrements, maintenant)):
            resultats[p["match_id"]] = r
    for p in wx:
        r = resultats.get(p["match_id"])
        if r and (p.get("periode") in reglement.SOUS_PERIODES or p.get("marche") == "HALF_TIME_FULL_TIME"):
            resultats[p["match_id"]] = resultats_mod.completer_periodes(p, r, enregistrements)
    ids_wx = {p["match_id"] for p in wx}
    freres = {k: v for k, v in resultats_mod.par_freres(paris + wx, resultats, maintenant).items() if k in ids_wx}
    resultats.update(freres)
    reglement.appliquer(wx, resultats, manuels, maintenant)
    regles = winamax_suivi.reporter(paires)
    if regles:
        ecrire_json(donnees / winamax_suivi.FICHIER, suivi)
    return {"a_regler": len(paires), "regles": regles, "meme_pari": repris, "par_match_frere": len(freres)}


def effectuer_reglement(paris, donnees: Path, maintenant: datetime, journal: dict, mode_reglement: str) -> bool:
    # Le règlement ne lit pas Smarkets : les cotes de l'échange ne servent pas à solder un pari.
    # 4. règlement : ESPN, LiveScore, Flashscore, NHL et les secours, plus les résultats
    #    saisis à la main. Environ une fois par heure, depuis le cron ou la collecte : voir REGLEMENT_MINUTES.
    etat_avant = lire_json(donnees / "etat.json", {})
    dernier_reglement = etat_avant.get("dernier_reglement")
    regler = reglement_echu(etat_avant, maintenant, mode_reglement)
    journal["reglement"] = regler
    if regler:
        resultats_mod.reinitialiser_ignores()
        ouverts_avant = {id(p) for p in paris if p.get("statut") in ("en_cours", "a_regler")}
        manuels = lire_json(donnees / "resultats_manuels.json", {})
        # milieux de la page Euria à régler pour son bilan : leurs matchs sont lus avec ceux des paris
        doc_euria = lire_json(donnees / "euria.json", {})
        if not isinstance(doc_euria, dict):
            doc_euria = {}
        milieux = euria.a_regler([e for e in doc_euria.get("episodes_milieux") or [] if isinstance(e, dict)], maintenant)
        # values Winamax notées sans pari (cotes/winamax_suivi.py) : réglées avec les mêmes scores, mise fictive
        suivi_wx = lire_json(donnees / winamax_suivi.FICHIER, [])
        suivi_wx = suivi_wx if isinstance(suivi_wx, list) else []
        paires_wx = winamax_suivi.a_regler(suivi_wx, maintenant)
        wx = [q for _, q in paires_wx]
        # Les corrections vérifiées sont disponibles sans nouvelle requête réseau.
        reglement.appliquer(paris, {}, manuels, maintenant)
        enregistrements = []
        for sport, depuis in resultats_mod.a_lire(paris + milieux + wx, maintenant).items():
            n = len(resultats_mod.ERREURS_ESPN)
            enregistrements += etape(f"resultats_espn_{sport}", journal, resultats_mod.lire_espn,
                                     sport, depuis, datetime.now(timezone.utc)) or []
            signaler(journal, f"resultats_espn_{sport}", resultats_mod.ERREURS_ESPN[n:])
        # LiveScore : gratuit, sans clé (football, hockey, basket, tennis)
        for sport, depuis in livescore.a_lire(paris + milieux + wx, maintenant).items():
            n = len(livescore.ERREURS)
            enregistrements += etape(f"resultats_livescore_{sport}", journal, livescore.lire, sport,
                                     livescore.jours_a_lire(depuis, maintenant)) or []
            signaler(journal, f"resultats_livescore_{sport}", livescore.ERREURS[n:])
        nhl = etape("resultats_nhl_officiel", journal, resultats_nhl.collecter, paris, maintenant)
        if nhl:
            enregistrements += nhl[0]
            signaler(journal, "resultats_nhl_officiel", nhl[1])
        resultats = {}
        for p in paris:
            if p["statut"] in ("en_cours", "a_regler") and p["match_id"] not in resultats:
                r = resultats_mod.consensus(p, enregistrements, maintenant)
                if r:
                    resultats[p["match_id"]] = r
        # Flashscore : secours gratuit pour ce qu'aucune source n'a validé, et seule source du volley, du handball
        # et du rugby sans PulseScore (une source seule ne règle qu'après 24 h : cotes/resultats.py)
        restants = [p for p in paris if p["statut"] in ("en_cours", "a_regler") and p["match_id"] not in resultats]
        restants_wx = [p for p in wx if not resultats_mod.consensus(p, enregistrements, maintenant)]
        for sport, jours in flashscore.jours_a_lire(restants + milieux + restants_wx, maintenant).items():
            n = len(flashscore.ERREURS)
            enregistrements += etape(f"resultats_flashscore_{sport}", journal, flashscore.lire, sport, jours,
                                     maintenant) or []
            signaler(journal, f"resultats_flashscore_{sport}", flashscore.ERREURS[n:])
        # 365Scores : deuxième avis gratuit pour le basket, le volley, le handball et le rugby (score final seul).
        # Deux sources d'accord règlent tout de suite ; en désaccord, le pari attend une saisie à la main.
        for sport, jours in scores365.jours_a_lire(restants + milieux + restants_wx, maintenant).items():
            n = len(scores365.ERREURS)
            enregistrements += etape(f"resultats_365scores_{sport}", journal, scores365.lire, sport, jours,
                                     maintenant) or []
            signaler(journal, f"resultats_365scores_{sport}", scores365.ERREURS[n:])
        for p in restants:
            if p["match_id"] not in resultats:
                r = resultats_mod.consensus(p, enregistrements, maintenant)
                if r:
                    resultats[p["match_id"]] = r
        if milieux:
            journal["euria_reglement"] = etape("euria_reglement", journal, _regler_milieux, donnees, doc_euria,
                                               milieux, enregistrements, maintenant)
        # TheSportsDB : secours gratuit (clé publique), match par match, pour ce qu'aucune source n'a validé.
        # Seul le score final : une source seule ne règle qu'après 24 h, jamais au hockey (cotes/resultats.py).
        restants_tsdb = [p for p in paris if p["statut"] in ("en_cours", "a_regler") and p["match_id"] not in resultats]
        if restants_tsdb:
            cache_ts = lire_json(donnees / "thesportsdb.json", {})
            n = len(thesportsdb.ERREURS)
            enregistrements += etape("resultats_thesportsdb", journal, thesportsdb.collecter,
                                     restants_tsdb, cache_ts, datetime.now(timezone.utc)) or []
            ecrire_json(donnees / "thesportsdb.json", cache_ts)
            signaler(journal, "resultats_thesportsdb", thesportsdb.ERREURS[n:])
            journal["thesportsdb"] = dict(thesportsdb.RESUME)
            for p in restants_tsdb:
                if p["match_id"] not in resultats:
                    r = resultats_mod.consensus(p, enregistrements, maintenant)
                    if r:
                        resultats[p["match_id"]] = r
        # mi-temps ESPN pour les paris qui en ont besoin (mi-temps/fin, 1re ou 2e mi-temps)
        for p in paris:
            r = resultats.get(p["match_id"])
            if r and p["statut"] in ("en_cours", "a_regler") and (
                    p["periode"] in reglement.SOUS_PERIODES or p["marche"] == "HALF_TIME_FULL_TIME"):
                resultats[p["match_id"]] = resultats_mod.completer_periodes(p, r, enregistrements)
        # Secours The Odds API uniquement pour les résultats encore manquants.
        # Les quatre comptes partagent le cache, jamais quatre voix au consensus.
        cles_odds = [os.environ.get(f"THE_ODDS_API_KEY_{i}", "").strip() for i in range(1, 5)]
        journal["theodds"] = {"cles_configurees": sum(bool(c) for c in set(cles_odds))}
        if any(cles_odds):
            cache_odds = lire_json(donnees / "theodds.json", {})
            secours = etape("resultats_theodds", journal, theodds.collecter,
                           paris, resultats, enregistrements, cles_odds, cache_odds, datetime.now(timezone.utc))
            ecrire_json(donnees / "theodds.json", cache_odds)
            if secours:
                resultats.update(secours[0])
                journal["theodds"] = secours[1]
                signaler(journal, "resultats_theodds", secours[1]["erreurs"])
        # Scores gratuits Prop-Line : secours indépendant des clés The Odds API,
        # sans compter ses données ESPN comme une voix supplémentaire au consensus.
        cle_prop = os.environ.get("PROPLINE_API_KEY", "").strip()
        journal["propline"] = {"configure": bool(cle_prop)}
        if cle_prop:
            cache_prop = lire_json(donnees / "propline.json", {})
            secours = etape("resultats_propline", journal, propline.collecter,
                           paris, resultats, enregistrements, cle_prop, cache_prop, datetime.now(timezone.utc))
            ecrire_json(donnees / "propline.json", cache_prop)
            if secours:
                resultats.update(secours[0])
                journal["propline"] = secours[1]
                signaler(journal, "resultats_propline", secours[1]["erreurs"])
        # Même match chez un autre bookmaker, déjà validé (ce cycle ou avant) : son score règle aussi ces paris.
        freres = resultats_mod.par_freres(paris, resultats, maintenant)
        resultats.update(freres)
        journal["resultats"] = {"enregistrements": len(enregistrements), "matchs_valides": len(resultats),
                                "par_match_frere": len(freres)}
        # matchs reportés (vus « à venir » chez ESPN à une date plus tardive) : ils restent en cours
        reportes = {p["match_id"]: d for p in paris
                    if p["statut"] in ("en_cours", "a_regler") and p["match_id"] not in resultats
                    and (d := resultats_mod.reporte(p, enregistrements))}
        journal["resultats"]["reportes"] = len(reportes)
        reglement.appliquer(paris, resultats, manuels, maintenant, reportes)
        if paires_wx:
            journal["winamax_reglement"] = etape("winamax_reglement", journal, regler_winamax, donnees, suivi_wx,
                                                 paires_wx, paris, enregistrements, manuels, maintenant)
        # pourquoi les paris « à régler » ne se règlent pas (pour le diagnostic)
        vus = set()
        journal["resultats"]["non_regles"] = [
            resultats_mod.diagnostic(p, enregistrements, maintenant) for p in paris
            if p["statut"] == "a_regler" and p["match_id"] not in vus and not vus.add(p["match_id"])]
        attente = [p for p in paris if p["statut"] == "a_regler"]
        journal["resultats"]["paris_en_attente"] = len(attente)
        journal["resultats"]["paris_regles"] = sum(id(p) in ouverts_avant and p.get("statut") in reglement.GAIN for p in paris)
        # Même regroupement que le compteur « À régler » du site : une sélection
        # commune aux références n'est comptée qu'une fois.
        selections = {tuple(p.get(c) for c in ("match_id", "marche", "periode", "ligne", "issue", "joueur"))
                      for p in attente}
        journal["resultats"]["selections_en_attente"] = len(selections)
        journal["resultats"]["ignores"] = list(resultats_mod.RESULTATS_IGNORES)
        journal["resultats"]["ignores_limite"] = resultats_mod.IGNORES_MAX
        journal["resultats"]["paris_avec_alertes"] = sum(bool(p.get("alertes")) for p in paris
                                                         if p.get("statut") in ("en_cours", "a_regler"))
        # Quelles sources ont réglé les paris de ce cycle
        sources_reglees: dict = {}
        for p in paris:
            if id(p) in ouverts_avant and p.get("statut") in reglement.GAIN:
                for src in (p.get("preuve_reglement") or {}).get("sources") or ["saisie manuelle"]:
                    sources_reglees[src] = sources_reglees.get(src, 0) + 1
        journal["resultats"]["sources_reglement"] = sources_reglees
        # Même match réglé avec deux scores différents chez deux bookmakers : à vérifier à la main
        incoherences = resultats_mod.incoherences_freres(paris)
        journal["resultats"]["incoherences_freres"] = len(incoherences)
        journal["props_reglement"] = _regler_props(donnees, enregistrements, maintenant)
        # Rien ne règle ces matchs : la liste est prête à être complétée à la main
        ecrire_json(donnees / "resultats_a_saisir.json",
                    {"genere": maintenant.isoformat(timespec="seconds"),
                     "aide": "Copier `modele` dans resultats_manuels.json sous chaque clé de `match_ids`, y remplir le score "
                             "et la source (où le score a été lu) : sans source, rien n'est réglé.",
                     "matchs": resultats_mod.a_saisir(paris, enregistrements, maintenant),
                     "aide_incoherences": "Même match, deux scores : vérifier, puis écrire sous l'identifiant de chaque pari "
                                          "faux dans resultats_manuels.json {\"statut\": \"gagne|perdu|rembourse…\", "
                                          "\"source\": \"…\", \"score\": [a, b]} (ou \"motif\" sans score).",
                     "incoherences": incoherences})
    else:
        journal["resultats"] = {"saute": True, "dernier_reglement": dernier_reglement}

    return regler


def regler(ctx: Contexte, mode_reglement: str) -> bool:
    """Étape règlement du cycle complet : règle ``ctx.paris`` si c'est le moment (``mode_reglement``)."""
    ctx.regle = effectuer_reglement(ctx.paris, ctx.donnees, ctx.maintenant, ctx.journal, mode_reglement)
    return ctx.regle


def regler_seul(ctx: Contexte, mode_reglement: str) -> bool:
    """Cycle indépendant : aucune collecte ni placement de paris. Écrit paris.json et etat.json ; le site est
    construit par l'appelant."""
    from cotes.pipeline.sauvegarde import sauvegarder
    donnees, maintenant, journal = ctx.donnees, ctx.maintenant, ctx.journal
    paris = charger_paris(donnees, journal)
    manuels = lire_json(donnees / "resultats_manuels.json", {})
    from cotes.reglement import est_supprime
    ctx.paris = [p for p in paris if not est_supprime(manuels.get(p["id"]))]
    journal["mode"] = "reglement"
    ctx.regle = effectuer_reglement(ctx.paris, donnees, maintenant, journal, mode_reglement)
    sauvegarder(ctx, reglement_seul=True)
    return ctx.regle
