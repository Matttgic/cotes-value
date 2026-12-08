# Règlements des bookmakers et des références : un fichier par site

But : lire chaque règlement **une fois**, l'écrire ici, et ne plus rechercher en ligne. Quand on ne sait pas si un marché
compte la prolongation, on relit d'abord le fichier du site ; s'il ne répond pas, la question est ajoutée à sa section
« À lire » et le marché reste non comparé (période en `?`) tant qu'on n'a pas le texte.

Règles de rédaction :
- une citation entre « » est **exacte**, avec sa source et sa date de lecture ;
- « [résumé] » = résumé d'un outil de lecture, **pas** une citation : à vérifier avant d'en faire une règle du code ;
- chaque règle appliquée renvoie au code (`cotes/pulsescore.py` : `REGLE_PAR_DEFAUT`, `PERIODE_VERIFIEE`,
  `PERIODE_FORCEE`, `REGLE_PAR_SPORT` ; `cotes/reglement.py` pour le règlement des paris).

Ajouter un règlement : coller son texte (ou déposer le PDF) dans `docs/reglements/textes/<site>-<AAAA-MM-JJ>.txt`, puis
reporter les réponses dans le fichier du site. Depuis la session Claude du 08/12/2026, la lecture automatique des sites
de paris est refusée (protection de la session), et Betclic, Winamax renvoient 403 depuis les serveurs américains : le
texte doit venir de l'utilisateur ou d'un poste en France.

| Site | Fichier | Lu | Questions ouvertes qui bloquent des comparaisons |
|---|---|---|---|
| Winamax | [winamax.md](winamax.md) | 05/10/2026 en entier ; 08/12/2026 en partie | 2e mi-temps et 4e quart-temps (basket, football américain) |
| Betclic | [betclic.md](betclic.md) | jamais (site fermé à la lecture) ; libellés vérifiés dans l'appli | idem |
| Unibet | [unibet.md](unibet.md) | 05/10/2026 (PDF FDJ United du 29/09/2026) | idem |
| PMU | [pmu.md](pmu.md) | version du 05/07/2022 seulement | règlement actuel ; idem |
| NetBet | [netbet.md](netbet.md) | 05/10/2026 en entier | idem |
| Vbet | [vbet.md](vbet.md) | 30/11/2026 (basket, hockey, football américain) | idem |
| OlyBet | [olybet.md](olybet.md) | jamais | **tout** : ses marchés « match » de basket et de hockey ne sont pas comparés |
| Genybet | [genybet.md](genybet.md) | jamais | **tout** : idem |
| Pinnacle | [pinnacle.md](pinnacle.md) | extrait seulement | 4e quart-temps ; version actuelle |
| Matchbook | [matchbook.md](matchbook.md) | jamais | basket, hockey, football américain (lus depuis le 08/12/2026, observés seuls) |
| Betfair | [betfair.md](betfair.md) | jamais | — (référence observée) |

Résumé transversal (prolongations, tennis, forfaits) : [../reglements.md](../reglements.md).
