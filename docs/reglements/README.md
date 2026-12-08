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
reporter les réponses dans le fichier du site. Les textes sont gardés en entier dans [textes/](textes/) : chercher dedans
(`grep -n`) plutôt que relire en ligne. La lecture automatique des sites de paris est souvent refusée (403 depuis les
serveurs hors de France) : le texte doit alors venir de l'utilisateur ou d'un poste en France.

2e mi-temps et 4e quart-temps (basket, football américain) : PMU, Betclic, Unibet et OlyBet les arrêtent à la fin du
temps réglementaire ; Pinnacle compte la prolongation dans sa 2e mi-temps. Ces marchés restent donc non comparés
(`MT2?`, `QT4?`) faute de référence au même règlement.

| Site | Fichier | Lu | Questions ouvertes qui bloquent des comparaisons |
|---|---|---|---|
| Winamax | [winamax.md](winamax.md) | 05/10/2026 et 08/12/2026 en entier (page web, puis PDF collé, [texte](textes/winamax-2026-12-08.txt)) | 2e mi-temps (basket, football américain) : non définie |
| Betclic | [betclic.md](betclic.md) | 08/12/2026, v8.10 du 23/11/2026 ([texte](textes/betclic-fr-2026-11-23.txt)) | — (2e mi-temps et 4e quart-temps du basket hors prolongation, Pinnacle les compte) |
| Unibet | [unibet.md](unibet.md) | 08/12/2026, version du 04/12/2026 ([texte](textes/unibet-2026-12-04.txt)) | 4e quart-temps |
| PMU | [pmu.md](pmu.md) | 08/12/2026, version du 01/12/2026 ([texte](textes/pmu-2026-12-01.txt)) | 4e quart-temps |
| NetBet | [netbet.md](netbet.md) | 05/10/2026 en entier | 2e mi-temps et 4e quart-temps |
| Vbet | [vbet.md](vbet.md) | 30/11/2026 (basket, hockey, football américain) | 2e mi-temps et 4e quart-temps |
| OlyBet | [olybet.md](olybet.md) | 08/12/2026, texte collé ([texte](textes/olybet-2026-12-08.txt)) | 4e quart-temps |
| Genybet | [genybet.md](genybet.md) | jamais | **tout** : ses marchés « match » de basket et de hockey ne sont pas comparés |
| Pinnacle | [pinnacle.md](pinnacle.md) | extrait seulement | 4e quart-temps ; version actuelle |
| Matchbook | [matchbook.md](matchbook.md) | jamais | basket, hockey, football américain (lus depuis le 08/12/2026, observés seuls) |
| Betfair | [betfair.md](betfair.md) | jamais | — (référence observée) |

Résumé transversal (prolongations, tennis, forfaits) : [../reglements.md](../reglements.md).
