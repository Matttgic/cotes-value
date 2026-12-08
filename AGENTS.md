# Pour les IA qui analysent ce dépôt

1. **La stratégie jouée est décrite dans [STRATEGIE.md](STRATEGIE.md).** Lis-la avant tout le reste.
2. Le code qui l'applique : `cotes/simulation.py` (`motif_hors_regle` = prise, `motif_hors_jeu` = jeu,
   `mise_conseillee` = mise Kelly ⅛ corrigée, `premiers_par_selection` = paris uniques, `facteur_sources`).
3. **Ne confonds pas** avec :
   - la « Règle du 14/11 » / « règle principale » (`cotes/regle_principale.py`) : règle témoin gelée pour un test
     de CLV, à 10 € fixes, écart ≥ 3 %, 24 h. Elle n'est pas jouée ;
   - l'ancien laboratoire (~97 stratégies : Claude, ChatGPT, Gemini, Jules, Eden, Néon…) : retiré le 06/12/2026,
     seule sa documentation reste, dans docs/historique/ ;
   - tout ce qui est dans [docs/historique/](docs/historique/README.md) : archives.
4. Données : branche `donnees`, `paris.json`. Pour reproduire les résultats joués, garde les paris pour lesquels
   `motif_hors_jeu(p, sources)` vaut `None` (`sources = compteur_sources(tous_les_paris)(p)` : références jouées
   connues à la décision), puis un seul par cote française (`premiers_par_selection` sur ces paris joués), mise
   `mise_jouee(p, sources)` (Kelly ⅛ × sources, 5 % au plus), ramenée au plafond de 5 % par match par `mises_jouees`.
5. Les résultats d'avant le 03/12/2026 ont servi à choisir les filtres : ils sont optimistes. Seuls les paris
   suivants jugent vraiment la stratégie, sur leur **CLV jouable** (`simulation.clv_jouable` : prix relu 3 min après la
   décision) : `python scripts/bilan_joue.py` (diagnostic du 06/12, `docs/analyses-filtres/2026-12-06-diagnostic.md`).
6. Une clôture Pinnacle au même prix que la détection, lue moins de 20 min après, ne donne pas de CLV
   (`simulation.cloture_figee`, 07/12/2026). Règle « fraîche » (prix Pinnacle < 60 s, mises Kelly) observée, pas jouée :
   `python scripts/bilan_joue.py --fraiche` (`docs/analyses-filtres/2026-12-07-recherche.md`).
7. **Règlements des bookmakers** : un fichier par site dans [docs/reglements/](docs/reglements/README.md). Avant de
   chercher en ligne si un marché compte la prolongation, relis le fichier du site ; une règle nouvelle y est écrite
   (citation exacte, date, source) en même temps que dans `cotes/pulsescore.py`.
