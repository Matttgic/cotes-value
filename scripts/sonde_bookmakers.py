"""Sonde d'accès aux bookmakers français pas encore lus : leur site répond-il là où tourne la collecte ? Rien n'est écrit.

Pour chaque site : code HTTP, adresse finale (redirections), serveur, taille, signes d'un blocage (pays, page anti-robot
Cloudflare ou Akamai), état embarqué dans la page (Nuxt, Next.js…) et adresses d'API citées par la page (pistes pour
écrire un lecteur). Empreinte Chrome (curl_cffi), sans proxy. À lancer à la main : Actions → « Sonde bookmakers » →
Run workflow. Conclusions : docs/milieux-euria.md.
"""
from __future__ import annotations

import os
import re
import sys
from types import SimpleNamespace
from urllib.parse import urlparse

# Bookmakers agréés par l'ANJ que la collecte ne lit pas (cotes/sources/registre.py), page d'accueil des paris sportifs.
# Parions Sport en ligne a fusionné dans Unibet (déjà lu).
SITES = (
    ("bet365", "https://www.bet365.fr/"),
    ("Bwin", "https://sports.bwin.fr/"),
    ("Betsson", "https://www.betsson.fr/"),
    ("Genybet", "https://sport.genybet.fr/"),
    ("ZEbet", "https://www.zebet.fr/"),
    ("Vbet", "https://www.vbet.fr/"),
    ("PokerStars", "https://www.pokerstars.fr/sports/"),
    ("Feelingbet", "https://www.feelingbet.fr/"),
)
BLOCAGES = {
    "Cloudflare (anti-robot)": re.compile(r"Just a moment|cf-chl|challenge-platform|Attention Required", re.IGNORECASE),
    "Akamai (accès refusé)": re.compile(r"Access Denied|Reference #\d|_abck", re.IGNORECASE),
    "pays non autorisé": re.compile(r"pays|country|territo|region|géo|geo-?bloc|not available in your", re.IGNORECASE),
}
ETATS = {"Nuxt": "__NUXT__", "Next.js": "__NEXT_DATA__", "état initial": "__INITIAL_STATE__", "Angular": "ng-version",
         "Swarm (BetConstruct)": "swarm", "Kambi": "kambi", "Altenar": "altenar", "Sportradar": "sportradar"}
HOTE = re.compile(r"https?://([a-z0-9.-]+\.[a-z]{2,})", re.IGNORECASE)
INDICES_API = re.compile(r"api|sb|sport|bet|odds|offer|feed|swarm|ws|gateway|cdn", re.IGNORECASE)
REGION_RELAIS_DEFAUT = "eu-west-3"


def resume(nom: str, url: str, r) -> str:
    texte = r.text or ""
    final = str(getattr(r, "url", url))
    blocages = [k for k, motif in BLOCAGES.items() if r.status_code >= 400 and motif.search(texte[:20000])]
    if r.status_code in (403, 451) and not blocages:
        blocages.append(f"refus {r.status_code}")
    etats = [k for k, marque in ETATS.items() if marque.lower() in texte.lower()]
    hotes = sorted({h.lower() for h in HOTE.findall(texte) if INDICES_API.search(h)} - {urlparse(final).hostname})
    return (f"[{nom}] HTTP {r.status_code} · finale {final} · serveur {r.headers.get('server', '?')} · "
            f"{len(texte)} car. · blocage : {', '.join(blocages) or 'aucun signe'} · page : {', '.join(etats) or '—'}"
            f"\n    adresses citées : {', '.join(hotes[:15]) or '—'}")


def relais_france(environ=None) -> tuple[str, str, str] | None:
    """Configuration du relais Supabase france-relais (Paris, eu-west-3) ; None si absente."""
    env = os.environ if environ is None else environ
    url = str(env.get("FRANCE_RELAIS_URL", "") or "").strip()
    secret = str(env.get("FRANCE_RELAIS_SECRET", "") or "").strip()
    if not url or not secret or not url.startswith("https://"):
        return None
    region = str(env.get("FRANCE_RELAIS_REGION", REGION_RELAIS_DEFAUT) or REGION_RELAIS_DEFAUT).strip()
    return url, secret, region or REGION_RELAIS_DEFAUT


def appeler_relais_france(session, relais: tuple[str, str, str], url: str,
                          methode: str = "GET", corps=None, timeout: float = 25.0) -> dict | None:
    """Appelle la fonction Supabase france-relais depuis Paris ; ne journalise jamais le secret."""
    relais_url, secret, region = relais
    charge = {"methode": methode, "url": url}
    if corps is not None:
        charge["corps"] = corps
    try:
        r = session.post(
            relais_url,
            json=charge,
            headers={"x-secret": secret, "x-region": region, "Accept": "application/json"},
            timeout=timeout,
        )
    except Exception as e:  # noqa: BLE001
        return {"status": 0, "corps": "", "url_finale": url, "serveur": "", "erreur": type(e).__name__}
    if getattr(r, "status_code", 0) != 200:
        return {"status": 0, "corps": "", "url_finale": url, "serveur": "",
                "erreur": f"relais HTTP {getattr(r, 'status_code', '?')}"}
    try:
        doc = r.json()
    except Exception:  # noqa: BLE001
        return {"status": 0, "corps": "", "url_finale": url, "serveur": "", "erreur": "relais JSON illisible"}
    return doc if isinstance(doc, dict) else None


def analyser_genybet_html(html: str, sport: str = "football") -> dict:
    """Teste le décodeur Nuxt de NetBet (plateforme SportNCo) directement sur une page Genybet."""
    from cotes.direct import netbet
    etat = netbet.etat_nuxt(html or "")
    if not isinstance(etat, dict):
        return {"nuxt": False, "evenements": 0, "marches": 0, "competitions": 0, "exemple": None, "cles_etat": []}
    evenements = netbet.evenements_de(etat, sport)
    competitions = netbet._liens(etat)
    marches = sum(len(ev.get("markets") or []) for ev in evenements)
    exemple = None
    if evenements:
        ev = evenements[0]
        exemple = f"{ev.get('home')} - {ev.get('away')} ({len(ev.get('markets') or [])} marchés)"
    racine_etat = etat.get("state") if isinstance(etat.get("state"), dict) else {}
    return {
        "nuxt": True,
        "evenements": len(evenements),
        "marches": marches,
        "competitions": len(competitions),
        "exemple": exemple,
        "cles_etat": sorted(racine_etat.keys())[:10],
    }


def sonde_relais_paris(session=None, relais: tuple[str, str, str] | None = None,
                       environ=None) -> dict:
    """Sonde Genybet et Betsson via la fonction Supabase france-relais (Paris, eu-west-3)."""
    cfg = relais if relais is not None else relais_france(environ)
    if not cfg:
        print("[france-relais] FRANCE_RELAIS_URL ou FRANCE_RELAIS_SECRET absent.", flush=True)
        return {"ok": False, "erreur": "relais non configuré"}
    if session is None:
        import requests
        session = requests.Session()
    resultats = {"ok": True, "region": cfg[2], "genybet": {}, "betsson": {}}
    print(f"[france-relais] région {cfg[2]}", flush=True)
    for sport, url in (("football", "https://sport.genybet.fr/football"),
                       ("tennis", "https://sport.genybet.fr/tennis")):
        rep = appeler_relais_france(session, cfg, url)
        if not rep or rep.get("erreur"):
            print(f"[Genybet {sport}] échec : {(rep or {}).get('erreur', 'inconnu')}", flush=True)
            resultats["genybet"][sport] = {"status": 0, "erreur": (rep or {}).get("erreur")}
            continue
        faux = SimpleNamespace(status_code=rep.get("status", 0), text=rep.get("corps", ""),
                               url=rep.get("url_finale", url),
                               headers={"server": rep.get("serveur") or "?"})
        print(resume(f"Genybet {sport}", url, faux), flush=True)
        analyse = analyser_genybet_html(rep.get("corps", ""), sport)
        print(f"    Nuxt décodé : {'oui' if analyse['nuxt'] else 'non'} · {analyse['evenements']} matchs · "
              f"{analyse['marches']} marchés · {analyse['competitions']} compétitions · "
              f"exemple : {analyse['exemple'] or '—'} · clés state : {analyse['cles_etat'] or '—'}", flush=True)
        resultats["genybet"][sport] = {"status": rep.get("status", 0), **analyse}

    url_accueil = "https://www.betsson.fr/"
    rep_accueil = appeler_relais_france(session, cfg, url_accueil)
    if not rep_accueil or rep_accueil.get("erreur"):
        print(f"[Betsson accueil] échec : {(rep_accueil or {}).get('erreur', 'inconnu')}", flush=True)
        resultats["betsson"]["accueil"] = {"status": 0, "erreur": (rep_accueil or {}).get("erreur")}
    else:
        faux = SimpleNamespace(status_code=rep_accueil.get("status", 0), text=rep_accueil.get("corps", ""),
                               url=rep_accueil.get("url_finale", url_accueil),
                               headers={"server": rep_accueil.get("serveur") or "?"})
        print(resume("Betsson accueil", url_accueil, faux), flush=True)
        resultats["betsson"]["accueil"] = {"status": rep_accueil.get("status", 0),
                                           "taille": len(rep_accueil.get("corps", ""))}

    url_api = "https://velsv-bson-ssb-pr.betsson.fr/services/content/get"
    corps_api = {"clientContext": {"language": "FR", "ipAddress": "0.0.0.0"},
                 "contentId": {"type": "headline", "id": "1355/20/boostedOddCard"}}
    rep_api = appeler_relais_france(session, cfg, url_api, methode="POST", corps=corps_api)
    if not rep_api or rep_api.get("erreur"):
        print(f"[Betsson API] échec : {(rep_api or {}).get('erreur', 'inconnu')}", flush=True)
        resultats["betsson"]["api"] = {"status": 0, "erreur": (rep_api or {}).get("erreur")}
    else:
        texte_api = rep_api.get("corps", "")
        print(f"[Betsson API] HTTP {rep_api.get('status', 0)} · {len(texte_api)} car. · "
              f"serveur {rep_api.get('serveur') or '?'} · aperçu : {texte_api[:200]!r}", flush=True)
        resultats["betsson"]["api"] = {"status": rep_api.get("status", 0), "taille": len(texte_api)}
    return resultats


def vbet(s) -> None:
    """Vbet (BetConstruct, comme OlyBet) : identifiant de site et WebSocket swarm cités par le site, puis une session
    et le nombre de matchs de basket avec handicaps et totaux."""
    import json
    textes = []
    for url in ("https://www.vbet.fr/", "https://www.vbet.fr/conf.json", "https://www.vbet.fr/fr/sports"):
        try:
            r = s.get(url, headers={"Accept-Language": "fr-FR,fr;q=0.9"}, timeout=25)
            print(f"[Vbet {url}] HTTP {r.status_code} · {len(r.text or '')} car.", flush=True)
            textes.append(r.text or "")
        except Exception as e:  # noqa: BLE001
            print(f"[Vbet {url}] échec {type(e).__name__}", flush=True)
    texte = "\n".join(textes)
    ids = sorted(set(re.findall(r'(?i)"?(?:site_?id|partner_?id|siteId|partnerId)"?\s*[:=]\s*"?(\d{2,10})', texte)))
    swarms = sorted(set(re.findall(r'wss?://[a-z0-9.-]*swarm[a-z0-9./-]*', texte, re.IGNORECASE)))
    scripts = sorted(set(re.findall(r'src="([^"]+\.js)"', texte)))[:12]
    print(f"[Vbet] identifiants : {ids or '—'} · swarm : {swarms or '—'}\n    scripts : {scripts}", flush=True)
    for js in scripts:                       # la configuration est souvent dans un script
        url = js if js.startswith("http") else "https://www.vbet.fr" + ("" if js.startswith("/") else "/") + js
        try:
            t = s.get(url, timeout=25).text or ""
        except Exception as e:  # noqa: BLE001
            print(f"[Vbet {url[-60:]}] échec {type(e).__name__}", flush=True)
            continue
        i2 = sorted(set(re.findall(r'(?i)(?:site_?id|partner_?id)"?\s*[:=]\s*"?(\d{2,10})', t)))
        w2 = sorted(set(re.findall(r'wss?://[a-z0-9.-]*swarm[a-z0-9./-]*', t, re.IGNORECASE)))
        if i2 or w2:
            print(f"[Vbet {url[-60:]}] identifiants : {i2} · swarm : {w2}", flush=True)
            ids += [x for x in i2 if x not in ids]
            swarms += [x for x in w2 if x not in swarms]
    for ws_url in [*swarms, "wss://eu-swarm-springre.betconstruct.com/", "wss://eu-swarm-reverse.betconstruct.com/"][:5]:
        for site in ids[:4]:
            try:
                ws = s.ws_connect(ws_url, headers={"Origin": "https://www.vbet.fr"}, timeout=20)
                rep = {}
                for rid, (cmd, params) in enumerate((
                        ("request_session", {"site_id": int(site), "language": "fra", "source": 42}),
                        ("get", {"source": "betting", "what": {"game": ["id", "team1_name", "team2_name"],
                                                               "market": ["type", "base"]},
                                 "where": {"sport": {"alias": "Basketball"},
                                           "market": {"type": {"@in": ["MatchHandicap", "MatchTotal"]}}},
                                 "subscribe": False})), 1):
                    ws.send_str(json.dumps({"command": cmd, "params": params, "rid": str(rid)}))
                    for _ in range(20):
                        m = json.loads(ws.recv()[0])
                        if str(m.get("rid")) == str(rid):
                            rep[cmd] = m
                            break
                ws.close()
                jeux = json.dumps(rep.get("get", {}))
                print(f"[Vbet swarm {ws_url} site {site}] session code {rep.get('request_session', {}).get('code')} · "
                      f"get code {rep.get('get', {}).get('code')} · matchs {jeux.count('team1_name')} · "
                      f"marchés {jeux.count('MatchHandicap') + jeux.count('MatchTotal')} · {jeux[:200]}", flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"[Vbet swarm {ws_url} site {site}] échec {type(e).__name__} {str(e)[:120]}", flush=True)


def reglement_vbet(s) -> None:
    """Règlement de Vbet : phrases sur les prolongations (basket, hockey, football américain), pour la période par
    défaut de ses marchés « match entier » (cotes/pulsescore.py › REGLE_PAR_DEFAUT)."""
    import html as h
    url = "https://www.vbet.fr/reglement-general-des-paris-sportifs-proposes"
    try:
        r = s.get(url, headers={"Accept-Language": "fr-FR,fr;q=0.9"}, timeout=25)
    except Exception as e:  # noqa: BLE001
        print(f"[règlement Vbet] échec {type(e).__name__}", flush=True)
        return
    texte = h.unescape(re.sub(r"<[^>]+>", " ", r.text or ""))
    texte = re.sub(r"\s+", " ", texte)
    print(f"[règlement Vbet] HTTP {r.status_code} · {len(texte)} car. de texte", flush=True)
    for titre in ("BASKETBALL", "BASKET-BALL", "BASKET"):          # section du basket, en entier (début)
        i = texte.find(titre + " ")
        if i >= 0:
            print(f"  [section {titre}] {texte[i:i + 2500]}", flush=True)
            break
    if "--tout" not in sys.argv:
        return
    phrases = re.split(r"(?<=[.;:])\s+", texte)
    motif = re.compile(r"prolongation|temps r[ée]glementaire|overtime|tirs au but", re.IGNORECASE)
    for i, ph in enumerate(phrases):
        if motif.search(ph):
            contexte = " ".join(phrases[max(0, i - 1):i + 2])
            print(f"  · {contexte[:600]}", flush=True)


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if "--relais-paris" in args:
        sonde_relais_paris()
        return
    from curl_cffi.requests import Session
    s = Session(impersonate="chrome")
    entetes = {"Accept-Language": "fr-FR,fr;q=0.9"}
    for nom, url in SITES:
        try:
            print(resume(nom, url, s.get(url, headers=entetes, timeout=25, allow_redirects=True)), flush=True)
        except Exception as e:  # noqa: BLE001 — un site injoignable ne coupe pas les autres
            print(f"[{nom}] échec {type(e).__name__} {str(e)[:160]}", flush=True)
    vbet(s)
    reglement_vbet(s)


if __name__ == "__main__":
    main()
