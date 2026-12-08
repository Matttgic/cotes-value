# Winamax

Source : « Règlement des paris sportifs », <https://www.winamax.fr/cgu-paris-sportifs>. Texte entier (PDF collé par
l'utilisateur le 08/12/2026) : [textes/winamax-2026-12-08.txt](textes/winamax-2026-12-08.txt). Les numéros entre
parenthèses sont ceux du règlement.
- 05/10/2026 : page web lue en entier (citations de `docs/reglements.md`).
- 08/12/2026 : page relue en entier ; PDF collé en entier, et les citations ci-dessous sont reprises mot pour mot.

## Prolongations

| Sport | Règle (citations) | Code |
|---|---|---|
| Hockey | (32) « Les paris sur le hockey sur glace sont proposés par défaut sur la base du temps règlementaire. Dans certains cas, les prolongations sont comptabilisées : le cas échéant, Winamax le précisera dans l'intitulé ou l'aide du pari. » ; « La victoire lors d'une séance de tirs au but est considérée comme un but supplémentaire marqué par l'équipe victorieuse. » Vainqueur (32.1.1) : « englobant une éventuelle période de prolongation et séance de tirs au but. » Résultat (32.1.2) : « à l'issue du temps règlementaire ». Remboursé si nul (32.1.3) : « dans le temps règlementaire ». Double chance (32.1.5) : « n'inclut pas une éventuelle période de prolongation ou séance de tirs au but. » Score exact (32.2.1), écart (32.2.2, 32.2.3), total (32.3.1), total par équipe (32.3.3, 32.3.4) : « (prolongations et tirs au but éventuels inclus ou non selon les précisions du pari) ». Buteurs (32.4.x) : « hors prolongations et tirs au but éventuels ». | `TEMPS_REG` ; vérifié sur le site et l'appli : « Nombre de buts » du match et vainqueur = prolongation incluse, totaux par équipe = temps réglementaire (`PERIODE_VERIFIEE`), handicap ±0,5 = prolongation incluse (`HANDICAP_DEMI_PROLONGATION`) |
| Basket | (13) « Les paris sur le basket sont proposés sur la base du temps total du match (temps règlementaire et prolongations éventuelles). Dans certains cas, les prolongations ne sont pas comptabilisées : le cas échéant, Winamax le précisera dans l'intitulé ou l'aide du pari. » ; « Toute prolongation sera considérée comme l'équivalent d'un quart-temps. » Résultat (13.1.2) : « Les éventuelles prolongations ne sont pas prises en compte dans ce pari. » Mi-temps/fin (13.1.7) : « les éventuelles prolongations ne sont pas prises en compte. » Total (13.2.1), total par équipe (13.2.6), total de 3 points (13.2.7) : « les prolongations éventuelles sont prises en compte. » Total par intervalle (13.2.2) : « les prolongations éventuelles ne sont pas prises en compte. » Écart (13.3.1, 13.3.4) : « les prolongations sont prises en compte. » | `MATCH` ; 1N2 = `TEMPS_REG` ; total par intervalle non relevé |
| Football américain | (25) « sur la base du temps total du match (temps règlementaire et prolongations éventuelles) » ; « Le temps réglementaire est de 60 minutes, soit 4 quart-temps / périodes de 15 minutes chacune. » ; « La période de prolongation est considérée comme un quart-temps. » Vainqueur : « Le match nul n'est pas proposé étant donné la prise en compte des éventuelles prolongations à l'issue du match. » Résultat : « Ce type de pari détermine le vainqueur à l'issue du temps règlementaire. » Mi-temps/fin : « les éventuelles prolongations ne sont pas prises en compte. » Total : « Pour ce type de pari, les prolongations éventuelles sont prises en compte. » Écart : « Sur ce type de pari, les prolongations sont prises en compte. » Totaux de touchdowns et de field goals : « les prolongations éventuelles ne sont pas prises en compte. » | `MATCH` (`REGLE_PAR_SPORT`) ; 1N2 = `TEMPS_REG` ; touchdowns et field goals non relevés |
| Baseball | (12) « Les paris sur les matchs de baseball sont proposés par défaut avec les éventuelles manches supplémentaires. Dans certains cas, les manches supplémentaires ne sont pas comptabilisées : le cas échéant, Winamax le précisera dans l'intitulé ou l'aide du pari. » Vainqueur (12.1.1) : « Dans le cas du baseball japonais, si un match nul est déclaré, les paris seront annulés et remboursés. » Résultat hors prolongations (12.1.2) : « De fait, des matchs nuls sont possibles. » Résultat prolongations incluses (12.1.3) : « Ce type de pari détermine le résultat d'un match, prolongations incluses. Les choix possibles sont 1, N ou 2. » Total (12.2.1) et écart (12.3.x) : prolongations incluses. | `MATCH` ; 1N2 = `TEMPS_REG`, sauf intitulé « prolongations incluses » = `MATCH` (corrigé le 08/12/2026) ; vainqueur nul = remboursé (`reglement.py`). Seuls les identifiants communs (1N2…) sont relevés au baseball |
| Football australien | (26) « Les paris sur le football australien (AFL) sont proposés sur la base du temps total du match (temps règlementaire et prolongations éventuelles). » Vainqueur (26.1) : « (prolongations éventuelles incluses) ». Résultat (26.2) : « sur la base du temps réglementaire ». | `MATCH` comme le football (pas de prolongation en saison régulière ; en phase finale, un total pourrait différer) |
| Football | (24) « sur la base du temps règlementaire (temps additionnel inclus). Dans certains cas, les prolongations sont comptabilisées : le cas échéant, Winamax le précisera dans l'intitulé ou l'aide du pari. » | `MATCH` = temps réglementaire |
| Handball | (30) « Toute prolongation sera considérée comme l'équivalent d'une mi-temps. » Vainqueur du match : « (prolongations et tirs au but éventuels inclus) ». | `MATCH` = temps réglementaire ; le vainqueur à 2 issues du handball n'est pas un marché comparé |

## Tennis

(46) « Sauf mention contraire, tous les paris concernant une phase de jeu en cours au moment de l'abandon ou la
disqualification (notamment le vainqueur du match, le score du match en sets...) sont annulés. Ainsi, les paris sur le
nombre de jeux (dans le match ou dans le set) seront annulés si la valeur seuil proposée par Winamax n'est pas dépassée
au moment de l'abandon/disqualification » ; « Par exception, les paris sur le nombre de sets (nombre exact ou plus/moins)
sont validés dès lors que le résultat est sûr d'être atteint à la fin d'un set ». « Les éventuels tie-breaks joués au
cours d'un match sont considérés comme un jeu. Les éventuels super tie-breaks joués au cours d'un match sont considérés à
la fois comme un jeu et comme un set. » Code : `_regler_abandon` (Garantie Abandon comprise, voir `docs/reglements.md`).

## Règles générales

- Cote minimale (3.2) : « La cote minimale pouvant être pariée est de 1,05. »
- Surebet (6.5) : « Winamax refusera et annulera toute prise de pari lorsque l'ensemble des sélections proposées pour
  ledit pari présente un taux de retour supérieur à 100% (dit surebet) au moment de la prise de pari. » (cas d'une
  erreur de cote dans un même pari : sans effet sur une prise contre Pinnacle).
- Report (6.3) : pari annulé si l'événement « commence ou recommence plus de 48 heures après la date de démarrage
  prévue » (tennis : 84 heures).
- Annulation : « En cas d'annulation, un pari sera considéré comme gagnant avec une cote de 1,00 : les mises
  correspondantes seront donc remboursées. »
- Égalité (7.2) : « max(cote/nombre de participants à égalité ; 1) ».

## Réponses aux points ouverts

- **4e quart-temps** (basket, football américain) : la prolongation « est considérée comme un quart-temps » et « Seuls
  les points marqués pendant le quart-temps spécifié sont pris en compte » : le 4e quart-temps **n'inclut pas** la
  prolongation. Le code garde `QT4?` non comparé.
- **2e mi-temps** : non définie dans le règlement ; `MT2?` reste non comparé.
- **Lignes entières et quarts de ligne** : aucune règle propre dans le texte entier.
