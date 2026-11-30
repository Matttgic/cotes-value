"""Sonde d'accès aux bookmakers français pas encore lus : leur site répond-il là où tourne la collecte ? Rien n'est écrit.

Pour chaque site : code HTTP, adresse finale (redirections), serveur, taille, signes d'un blocage (pays, page anti-robot
Cloudflare ou Akamai), état embarqué dans la page (Nuxt, Next.js…) et adresses d'API citées par la page (pistes pour
écrire un lecteur). Empreinte Chrome (curl_cffi), sans proxy. À lancer à la main : Actions → « Sonde bookmakers » →
Run workflow. Conclusions : docs/milieux-euria.md.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

# Bookmakers agréés par l'ANJ que la collecte ne lit pas (cotes/sources/registre.py), page d'accueil des paris sportifs
SITES = (
    ("bet365", "https://www.bet365.fr/"),
    ("Parions Sport en ligne", "https://www.enligne.parionssport.fdj.fr/"),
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
    if "--tout" not in __import__("sys").argv:
        return
    phrases = re.split(r"(?<=[.;:])\s+", texte)
    motif = re.compile(r"prolongation|temps r[ée]glementaire|overtime|tirs au but", re.IGNORECASE)
    for i, ph in enumerate(phrases):
        if motif.search(ph):
            contexte = " ".join(phrases[max(0, i - 1):i + 2])
            print(f"  · {contexte[:600]}", flush=True)


def main() -> None:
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
