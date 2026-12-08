# PMU

Source : « Règlement PMU des Paris en Ligne » du **01/12/2026**, lu le 08/12/2026. Texte complet :
[textes/pmu-2026-12-01.txt](textes/pmu-2026-12-01.txt) (sections « D - Basket », « M – Hockey sur glace »,
« P – Football américain »). L'ancienne version du 05/07/2022 ne sert plus.

## Prolongations

| Sport | Règle (01/12/2026) | Code |
|---|---|---|
| Hockey | Chap. 1 art. 1 : « Les offres portant sur un match ou sur la performance d'une équipe sur un match qui ne font pas référence à une période spécifique (ex. tiers-temps 1, temps réglementaire, etc.) incluront également les résultats issus d'éventuelles prolongations et tirs au but pour déterminer le résultat. Toute équipe gagnant pendant les prolongations/tirs au but ne sera créditée que d'un seul but marqué, quel que soit le nombre de buts marqués pendant les prolongations/tirs au but. » Art. 3 : buts, passes et points des joueurs, « les éventuelles prolongations sont prises en compte mais pas les tirs au but ». | `MATCH` (depuis le 08/12/2026 ; avant : `TEMPS_REG`). Les intitulés lus le 08/12/2026 sont tous explicites (« - Temps réglementaire », « - Prolongations et séance de tirs au but incluses »), donc peu d'effet |
| Basket | Chap. 1 art. 1 : « Sauf mention contraire précisée dans le présent règlement, les prolongations pour départager les équipes en cas d'égalité à la fin du temps réglementaire comptent pour toutes les offres de paris portant sur le match. » | `MATCH` |
| Basket, 2e mi-temps | Art. 9 : « Sauf mention contraire dans l'offre de pari, les paris concernant les résultats de la deuxième mi-temps ne prennent en compte que les points et événements survenus pendant cette période précise hors prolongations. » | `MT2?` : non comparé (Pinnacle compte la prolongation dans sa 2e mi-temps) |
| Basket, quart-temps | D.19 « Quart-temps avec le plus de points » : « Les points marqués pendant les prolongations ne comptent pas. » Le 4e quart-temps seul n'est pas défini mot pour mot. | `QT4?` |
| Football américain | Chap. 1 art. 1 : « Tous les paris se référant au match sur le football américain sont déterminés sur la base du résultat après les prolongations. » Art. 14 : « Sauf indication contraire dans l'offre de pari, les paris sur les résultats liés à la 2ème mi-temps ne prendront pas en compte les prolongations. » | `MATCH` (`REGLE_PAR_SPORT`) ; `MT2?` |
| Baseball | Le match se règle après les manches supplémentaires (« En cas d'égalité après les éventuelles manches supplémentaires, les paris sur le match seront annulés »). | `MATCH` |

## Marchés exclus

« Moneyline - 20UP Paiement anticipé » (basket), « 3UP » (hockey) : payés dès 20 points (3 buts) d'avance, même si
l'équipe perd ensuite. Ce n'est pas le vainqueur : exclus (`_EXCLU`, `cotes/direct/pmu.py`, 08/12/2026). Sans période
dans l'intitulé, ce marché remplaçait la vraie Moneyline sur 2 matchs NBA.

## Lignes entières

Basket art. 2 : « Les autres offres de pari (Totaux, Handicaps, etc.) seront traitées en fonction du résultat à la fin du
temps de jeu. » Handicaps : si l'écart « est égal à la valeur du handicap », les paris sont remboursés (sections
handicap du basket).

## Tennis

- Tie-break : « un jeu décisif (tie-break) est considéré comme un jeu, quel que soit le nombre de points nécessaires pour
  gagner ou quel que soit le format du tie-break. » « Tie-break de match » : « considéré comme un set à part entière,
  ainsi que comme un jeu pour les offres impliquant le total de jeux du match ».
- Abandon, vainqueur du match : « Le joueur/l'équipe qui passe au tour suivant ou qui remporte le tournoi sera considéré
  comme gagnant, indépendamment des retraits, disqualifications, etc, à condition qu'au moins un set soit joué
  intégralement sans être écourté. Le joueur qui abandonne ou est disqualifié sera considéré comme perdant. Si l'abandon
  ou la disqualification d'un joueur intervient avant la fin du premier set, ces paris seront annulés. » Changement par
  rapport à 2022 (remboursé) : `_regler_abandon`, `cotes/reglement.py` (08/12/2026). Sans le nom du joueur qui reste
  (ESPN, simples ATP/WTA seulement), le pari reste non réglé.
- Totaux et handicaps sur match inachevé : réglés si le résultat est déjà acquis, en ajoutant « le nombre minimum
  d'occurrences qui auraient eu lieu si le match était allé à son terme ».
