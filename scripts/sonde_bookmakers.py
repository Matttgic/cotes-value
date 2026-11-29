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


def main() -> None:
    from curl_cffi.requests import Session
    s = Session(impersonate="chrome")
    entetes = {"Accept-Language": "fr-FR,fr;q=0.9"}
    for nom, url in SITES:
        try:
            print(resume(nom, url, s.get(url, headers=entetes, timeout=25, allow_redirects=True)), flush=True)
        except Exception as e:  # noqa: BLE001 — un site injoignable ne coupe pas les autres
            print(f"[{nom}] échec {type(e).__name__} {str(e)[:160]}", flush=True)


if __name__ == "__main__":
    main()
