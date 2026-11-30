"""Sonde des défis et missions : ce que Winamax, Betclic, PMU et Unibet renvoient depuis GitHub. Rien n'est écrit.

Le 30/11/2026, depuis un serveur hors de France : Unibet répond (défis dans l'état « serverApp-state », lus par
cotes/defis.py) ; Winamax (CloudFront) et Betclic (Akamai) répondent 403 ; www.pmu.fr/sport/ est une application
Next.js vide côté serveur (défis chargés après coup ; sa configuration cite https://defis.pmu.fr/ et un CMS Prismic).
Cette sonde note, pour chaque adresse : code HTTP, taille, adresse finale, nombre de mentions de défi, mission ou
challenge, et quelques extraits ; puis les défis Unibet lus. À lancer à la main (Actions → « Sonde défis » → Run
workflow) pour savoir quel lecteur écrire ensuite.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ADRESSES = {
    "Winamax": ["https://www.winamax.fr/promotions", "https://www.winamax.fr/paris-sportifs/promotions",
                "https://www.winamax.fr/paris-sportifs/missions"],
    "Betclic": ["https://www.betclic.fr/promotions", "https://www.betclic.fr/missions",
                "https://www.betclic.fr/promotions/defis"],
    "PMU": ["https://www.pmu.fr/sport/promotions", "https://defis.pmu.fr/", "https://www.pmu.fr/sport/"],
    "Unibet": ["https://www.unibet.fr/promotions/defi"],
}
MOTIF = re.compile(r"d[ée]fis?\b|missions?\b|challenges?\b", re.I)
EXTRAITS = 6


def sonder(session, url: str) -> None:
    try:
        r = session.get(url, headers={"Accept-Language": "fr-FR,fr;q=0.9"}, timeout=20)
    except Exception as e:  # noqa: BLE001 - une adresse en panne n'arrête pas la sonde
        print(f"  {url} : {type(e).__name__} {str(e)[:120]}")
        return
    texte = r.text or ""
    print(f"  {url} : HTTP {r.status_code}, {len(texte)} caractères, finale {r.url}")
    vus = 0
    for m in MOTIF.finditer(texte):
        if vus >= EXTRAITS:
            break
        extrait = re.sub(r"\s+", " ", texte[max(0, m.start() - 90):m.end() + 140])
        print(f"    … {extrait}")
        vus += 1
    print(f"    mentions : {len(MOTIF.findall(texte))} ; adresses d'API : "
          f"{sorted(set(re.findall(r'https://[a-z0-9.-]+/[a-zA-Z0-9/_-]*(?:promo|challenge|defi|mission)[a-zA-Z0-9/_-]*', texte)))[:8]}")


def main() -> int:
    from curl_cffi.requests import Session

    from cotes import defis
    print(f"Sonde des défis, {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    session = Session(impersonate="chrome")
    for book, adresses in ADRESSES.items():
        print(book)
        for url in adresses:
            sonder(session, url)
    lus, erreurs = defis.lire_tous(datetime.now(timezone.utc))
    print(f"Défis Unibet lus : {len(lus)} ; erreurs : {erreurs}")
    for d in lus:
        print(f"  {d['id']} · {d['titre']} · {d.get('objectif')} · fin {d.get('fin')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
