"""Sonde des défis et missions : ce que Winamax, Betclic, PMU et Unibet renvoient depuis GitHub. Rien n'est écrit.

Le 30/11/2026, depuis un serveur hors de France : Unibet répond (défis dans l'état « serverApp-state », lus par
cotes/defis.py) ; Winamax (CloudFront) et Betclic (Akamai) répondent 403 ; www.pmu.fr/sport/ est une application
Next.js vide côté serveur (défis chargés après coup ; sa configuration cite https://defis.pmu.fr/ et un CMS Prismic).
Cette sonde note, pour chaque adresse : code HTTP, taille, adresse finale, nombre de mentions de défi, mission ou
challenge, et quelques extraits ; puis les défis Unibet lus. À lancer à la main (Actions → « Sonde défis » → Run
workflow) pour savoir quel lecteur écrire ensuite.

Pistes publiques ajoutées le 30/11 (pas d'API de compte client) : pages d'opérations Winamax citées par la recherche
web (``/europe-affiche``, ``/challenge-man-of-mymatch``, ``/semaine-des-grilles``), plan du site et code JavaScript de
la page promotions de Winamax (adresses d'API qui parlent de promotion, défi, mission ou challenge), page d'opération
Betclic citée par la recherche (``/promotions/mission-us-ch6988``), page promotions sport de PMU et fils X publics
(syndication) de Betclic. Le CMS Prismic de PMU (public) ne porte que turf, poker et FAQ : écarté.
Résultats (docs/defis.md) : pages d'opérations Winamax lisibles mais plan du site sans dates ; Betclic 403 ; X 429.
Par défaut : opérations du plan du site Winamax ; ``--tout`` : aussi toutes les adresses de ``ADRESSES``.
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
    "PMU": ["https://www.pmu.fr/sport/promotions", "https://defis.pmu.fr/", "https://www.pmu.fr/sport/",
            "https://www.pmu.fr/sport/bonus-promotions/"],
    "Winamax (opérations)": ["https://www.winamax.fr/europe-affiche", "https://www.winamax.fr/challenge-man-of-mymatch",
                             "https://www.winamax.fr/semaine-des-grilles", "https://www.winamax.fr/sitemap.xml",
                             "https://www.winamax.fr/robots.txt"],
    "Betclic (opération)": ["https://www.betclic.fr/promotions/mission-us-ch6988"],
    # fils X publics (widget d'intégration) ; Betclic y annonce « chaque jour un nouveau défi »
    # (compte @Betclic vérifié par la recherche web ; ceux de Winamax et PMU pas encore)
    "X": ["https://syndication.twitter.com/srv/timeline-profile/screen-name/Betclic"],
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


def scripts_winamax(session) -> None:
    """Code JavaScript de la page promotions de Winamax : adresses et routes qui parlent de promotions ou de défis."""
    url = "https://www.winamax.fr/paris-sportifs/promotions"
    try:
        page = session.get(url, headers={"Accept-Language": "fr-FR,fr;q=0.9"}, timeout=20).text or ""
    except Exception as e:  # noqa: BLE001
        print(f"  {url} : {type(e).__name__}")
        return
    srcs = sorted(set(re.findall(r'<script[^>]+src="([^"]+)"', page)))
    print(f"  scripts : {len(srcs)}")
    motif = re.compile(r'["\'`]([^"\'`\s]{0,120}(?:promo|challenge|defi|mission|reward|offer)[^"\'`\s]{0,120})["\'`]', re.I)
    for src in srcs[:25]:
        adresse = src if src.startswith("http") else "https://www.winamax.fr" + ("" if src.startswith("/") else "/") + src
        try:
            js = session.get(adresse, timeout=30).text or ""
        except Exception as e:  # noqa: BLE001
            print(f"    {adresse} : {type(e).__name__}")
            continue
        vus = sorted(set(m.group(1) for m in motif.finditer(js)))[:25]
        if vus:
            print(f"    {adresse} ({len(js)} car.) : {vus}")


def _meta(page: str, nom: str) -> str:
    m = re.search(rf'<meta[^>]+(?:property|name)="{nom}"[^>]+content="([^"]*)"', page)
    return m.group(1)[:200] if m else ""


def operations_winamax(session, dernieres: int = 70, lues: int = 25) -> None:
    """Plan du site Winamax : forme (balises), dernières pages hors poker, et pour les plus récentes leur titre, leur
    description et la première période citée (« du 7 au 13 avril »)."""
    try:
        plan = session.get("https://www.winamax.fr/sitemap.xml", timeout=30).text or ""
    except Exception as e:  # noqa: BLE001
        print(f"  plan : {type(e).__name__}")
        return
    locs = re.findall(r"<loc>([^<]+)</loc>", plan)
    print(f"  plan : {len(locs)} pages ; lastmod : {plan.count('<lastmod>')} ; priority : {plan.count('<priority>')}")
    # pages d'opérations paris sportifs (le plan n'est ni daté ni rangé par date) : mots-clés, hors poker
    pages = [u for u in locs if re.search(r"challenge|defi|freebet|mission|promo|semaine|affiche|cagnotte|offre", u, re.I)
             and not re.search(r"poker|wpt|wsop|expresso|tournoi|cash-game|twister|spin|/en/|blog", u, re.I)]
    print(f"  opérations paris (mots-clés) : {len(pages)}")
    for u in pages[:dernieres * 4]:
        print(f"    {u}")
    recentes = [u for u in pages if re.search(r"202[56]", u)] + ["https://www.winamax.fr/europe-affiche"]
    for u in (recentes + pages[-lues:])[:lues * 2]:
        try:
            r = session.get(u, headers={"Accept-Language": "fr-FR,fr;q=0.9"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print(f"  {u} : {type(e).__name__}")
            continue
        page = r.text or ""
        titre = re.search(r"<title>([^<]*)</title>", page)
        periode = re.search(r"(?:du|jusqu.au|à partir du)\s+\d{1,2}(?:er)?\s+(?:au\s+\d{1,2}(?:er)?\s+)?[a-zéû]+(?:\s+20\d\d)?", re.sub(r"&[a-z]+;", " ", page), re.I)
        print(f"  {u} : HTTP {r.status_code} · {titre.group(1).strip()[:120] if titre else '?'} · "
              f"{_meta(page, 'og:description')} · période : {periode.group(0) if periode else '?'}")


def main() -> int:
    from curl_cffi.requests import Session

    from cotes import defis
    print(f"Sonde des défis, {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    session = Session(impersonate="chrome")
    if "--tout" in sys.argv:                 # toutes les adresses connues (premier passage du 30/11)
        for book, adresses in ADRESSES.items():
            print(book)
            for url in adresses:
                sonder(session, url)
    print("Winamax (plan du site, opérations récentes)")
    operations_winamax(session)
    lus, erreurs = defis.lire_tous(datetime.now(timezone.utc))
    print(f"Défis Unibet lus : {len(lus)} ; erreurs : {erreurs}")
    for d in lus:
        print(f"  {d['id']} · {d['titre']} · {d.get('objectif')} · fin {d.get('fin')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
