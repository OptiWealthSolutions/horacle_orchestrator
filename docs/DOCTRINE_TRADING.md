# Doctrine de trading d'Horacle Capital

Version 0.6, 10 décembre 2026. Elle remplace la version 0.5 du même jour ; les versions antérieures (0.3 à 0.5,
`DOCTRINE_ANALYSE.md`, `PLAN_TRADING.md`, `GUIDE_LECTURE_MACRO.md`) restent dans l'historique git. Elle est soumise à
la doctrine générale. Les procédures (quelle route appeler, comment enregistrer) sont dans `RUNBOOK_MACRO.md`.

**Ce qui change en 0.6** (décision de Léo du 10 décembre 2026). L'analyse macro redevient qualitative et suit un
entonnoir : lire, relier, interpréter, puis approfondir les seules idées qui le méritent, comme dans les rapports
Horacle de l'été 2026. Il n'y a plus de veto, plus de règle de timing, plus de note sur 100 qui décide. La doctrine
passe de 72 règles à une quarantaine.

## 1. Périmètre

- **T-1. Comptes.** Le compte FX (macro discrétionnaire et stratégies systématiques) et les comptes prop firm
  (stratégies systématiques seulement).
- **T-2. Marchés.** FX majeures et croisées, indices actions, matières premières, taux, crypto.
- **T-3. Horizon.** Une thèse vise quelques jours à quelques semaines. Une position discrétionnaire ouverte depuis
  20 jours ouvrés fait l'objet d'une revue écrite : on la garde en le justifiant, ou on la clôt.

# Partie A. L'analyse macro

## 2. L'entonnoir

L'analyse met en relation des idées, des concepts et des données clés, puis les interprète. Elle reste qualitative.
Chaque étage reçoit le résultat du précédent, et chaque étage traite moins de sujets, plus en profondeur.

| Étage | Question | Ce qu'il produit |
|---|---|---|
| 1. Lire | Que s'est-il passé, et qu'en pense Léo ? | les lectures du matin et l'avis de Léo, les données clés du jour |
| 2. Relier | Comment ces faits se tiennent-ils ? | une lecture par zone, et les liens entre zones dans une carte causale |
| 3. Interpréter | Quelle idée en sort ? | le daily et le weekly, qui finissent sur deux ou trois idées |
| 4. Approfondir | L'idée tient-elle ? | une thèse, pour les seules idées que Léo retient |

- **T-4. Une idée nomme un écart.** Elle dit ce que le marché price, ce que nous attendons, et par quel mécanisme
  l'écart se refermera. Sans écart nommé, il n'y a pas d'idée ; « aucune idée aujourd'hui » est une conclusion valable.
- **T-5. Un fait connu est dans le prix.** Il ne compte que s'il change ce qui est pricé.
- **T-6. Pas de veto.** Aucun modèle, aucun indicateur, aucune note et aucun filtre ne bloque une idée ou une thèse.
  Ce qui va contre l'idée s'écrit dans l'analyse, comme un argument de la chaîne adverse, et c'est l'interprétation
  qui tranche.
- **T-7. Pas de timing, pour l'instant.** La doctrine ne contient aucune règle sur le moment d'entrer : ni zone
  d'entrée, ni délai avant une publication, ni indicateur de timing. Aucune brique de timing n'a été validée. L'agenda
  sert à savoir ce qui peut changer la lecture, pas à décaler une décision.

## 3. Ce qui fait foi

- **T-8. La nature de chaque argument.** Chaque lien d'une chaîne dit ce qui le soutient :
  - `valide` : un effet mesuré hors échantillon, inscrit au registre T-9 ;
  - `documente` : un mécanisme écrit par une banque centrale, un institut statistique ou une recherche signée, lue en
    texte intégral et citée `[RP-xxxxxxxx]` ;
  - `hypothese` : un raisonnement de Léo ou d'un agent, une lecture de marché, un modèle non validé ; elle dit ce qui
    la confirmerait ou la tuerait.

  Cette étiquette dit ce que nous savons. Elle ne pondère rien et ne bloque rien.
- **T-9. Les valeurs testées.** Deux seulement, citées comme information avec leur date :

  | Entrée | Ce qu'elle mesure | Ce qu'elle ne dit pas |
  |---|---|---|
  | Edge Finder v2.1 (`model:EF`) | le biais relatif des huit devises G8 à 21 jours ; Sharpe 0,82 et t ≈ 3 coûts compris, 2014 à 2026 (hors échantillon contaminé, suivi live non concluant) | rien hors des devises G8, rien à moins de 21 jours |
  | M3 v4 (`model:M3v4`) | le repricing du taux 2 ans de chaque zone contre les États-Unis à 21 jours (IC 0,146, holdout 2022 à 2026) | le sens d'une paire de change |

- **T-10. Le reste est un indice, pas une preuve.** Positionnement CFTC, foule retail, saisonnalité, carry, momentum,
  ELSM, fair value, M1, M2, conditions financières, force des devises : rien de cela n'est validé. On peut le citer,
  avec sa valeur et sa date, pour éclairer une lecture ; jamais pour conclure.
- **T-11. Un fait ne compte qu'une fois.** Deux articles qui reprennent la même source sont une seule preuve.

## 4. Les sources

- **T-12.** Un chiffre officiel vient de son publieur (BLS, BEA, Fed, BCE, Eurostat, ONS, BoE, BoJ, StatCan, ABS…) ;
  un prix, des données du Hub ; un consensus, de deux sources concordantes.
- **T-13.** Un article se cite après lecture du texte intégral, jamais sur son titre. Une opinion de desk situe le
  consensus ; elle ne prouve pas qu'un mécanisme joue aujourd'hui.
- **T-14.** Aucun chiffre de mémoire. Une donnée absente est « indisponible » ; une donnée périmée est nommée comme
  telle et ne fonde pas une lecture.

## 5. Étage 1 : lire

- **T-15. La routine du matin.** Léo lit l'ING Think *FX Daily* du jour et les trois meilleurs articles Research
  Platform du jour (outil `morning_brief`, page Macro Research › Analyses › Ce matin). Il écrit son avis sur chacun et
  sur les idées clés : d'accord, nuancé ou pas d'accord, et pourquoi, en une à trois phrases. Le daily part de ces
  avis ; tant qu'ils manquent, l'agent fait la collecte et attend.
- **T-16. Les données clés.** Par zone, la poignée de données qui change la lecture : une surprise par rapport au
  consensus, un pricing de banque centrale qui bouge, le taux 2 ans, l'énergie, un discours qui change la fonction de
  réaction. Pas de relevé exhaustif.

## 6. Étage 2 : relier

- **T-17. La lecture par zone.** Pour chaque zone où quelque chose a changé (États-Unis, zone euro, Royaume-Uni,
  Japon, Suisse, Canada, Australie et Nouvelle-Zélande, et les matières premières ou les indices quand ils comptent) :
  1. les faits clés ;
  2. ce qu'ils révèlent : le mécanisme, au-delà du titre ;
  3. ce que le marché price ;
  4. notre lecture : l'écart, et de quel côté est l'asymétrie.
- **T-18. La carte causale.** Les liens entre idées, concepts et données, à travers les zones, se tracent dans une
  carte de Macro Research › Recherche macro (outils `causal_map_*`). Par exemple : taux US en hausse, donc écart de
  taux USD/JPY qui s'élargit, donc USD/JPY en hausse. Chaque flèche porte son signe, son mécanisme en une phrase, sa
  nature (T-8) et sa source. La carte sert à penser et à montrer, pas à calculer. La propagation (« si X monte,
  alors… ») donne des sens, pas des amplitudes ; quand deux chemins se contredisent, l'instrument est marqué
  « ambigu » et c'est l'interprétation qui dit lequel domine.
- **T-19. Les réflexes de lecture.**
  - Les variations et les surprises comptent, pas les niveaux.
  - La fonction de réaction de chaque banque centrale, et l'écart entre sa trajectoire probable et la trajectoire
    pricée.
  - Le deuxième ordre : qui d'autre réagit, et ce que cela change à l'effet.
  - Ce qui est déjà dans le prix ne compte pas.
  - Un scénario alternatif écrit en « si… alors… ».

**Les cinq circuits** (concepts de transmission usuels, à montrer lien par lien)

| Circuit | Ce qui le compose | Ce qu'il pousse |
|---|---|---|
| Taux US et dollar | UST 2 et 10 ans, taux réels, pricing Fed, DXY | EUR/USD, USD/JPY, USD/CHF ; or ; valorisation des indices |
| Appétit pour le risque | S&P 500, Nasdaq, VIX, crédit | AUD, NZD, CAD contre JPY et CHF ; crosses de carry ; indices |
| Énergie | WTI, Brent, courbe, stocks | CAD ; EUR et JPY (termes de l'échange) ; inflation anticipée, donc taux |
| Métaux et Chine | cuivre, minerai de fer, CNH, données chinoises | AUD, NZD ; indices cycliques ; or |
| Liquidité | bilans des banques centrales, conditions financières, liquidité en dollar | indices, crypto, actifs à bêta |

## 7. Étage 3 : interpréter (le daily et le weekly)

- **T-20. Le daily**, chaque jour ouvré, 1 200 mots au plus hors annexes :
  1. le contexte global en trois phrases : le fil conducteur, ce qui a changé, l'asymétrie principale ;
  2. les avis de Léo du matin, chacun suivi ou contredit par un fait daté ;
  3. la lecture par zone (T-17), pour les seules zones où quelque chose a changé ;
  4. **les idées** : deux ou trois, chacune nomme un écart avec le pricing et l'instrument qui l'exprimerait le mieux ;
  5. nos thèses ouvertes : ce qui a renforcé ou affaibli leur maillon le plus faible.

  En annexe : les sources datées.
- **T-21. Le weekly**, une fois par semaine (samedi ou lundi matin), 2 500 mots au plus : la semaine en une page, la
  lecture par zone, les idées qui ont mûri ou se sont effondrées, les avis de Léo que les faits ont confirmés ou
  contredits, ce que la semaine suivante peut changer.
- **T-22. Un seul daily par jour, un seul weekly par semaine.** Une nouvelle version remplace la précédente.
- **T-23. L'écriture.** Prose claire, première personne du pluriel, le mécanisme avant l'adjectif. Un ou deux
  chiffres par phrase, chacun interprété : ce qui était attendu, ce que révèle l'écart, ce qu'en a fait le marché. Un
  titre de section est une affirmation. Une causalité non démontrée s'écrit « coïncide avec ». Les opinions sont
  attribuées dans la phrase. Pas de style télégraphique, pas de tiret long.
- **T-24. Ce qui n'a rien à faire dans une note.** Un tableau de scores de modèles non validés ; le P&L des comptes
  systématiques ; une liste de pistes conditionnelles sans idée ; des points de suivi recopiés ; un chiffre qui ne sert
  ni une lecture ni une idée.

## 8. Étage 4 : approfondir (la thèse)

- **T-25. Quand.** Une idée du daily ou du weekly que Léo juge bonne. Pas de quota, pas de passage obligé par une
  thèse macro.
- **T-26. Ce qu'elle contient**, en une à deux pages :
  1. la phrase falsifiable : « Long USD/CAD : la BoC coupera plus que les 15 pb pricés d'ici le 28 janvier ; faux si
     le CPI services de décembre dépasse 3,5 % » ;
  2. l'écart avec le pricing ;
  3. la chaîne, dans sa carte, lien par lien, avec sa nature et sa source ;
  4. la chaîne adverse : qui est de l'autre côté, et par quel mécanisme il aurait raison ;
  5. le maillon le plus faible ;
  6. les valeurs testées qui concernent l'instrument (Edge Finder pour une paire G8, M3 v4 pour une thèse de taux),
     citées avec leur date, et un désaccord avec notre sens expliqué ;
  7. l'invalidation : le fait ou le niveau qui rend la thèse fausse ;
  8. l'expression : l'instrument qui isole le mieux l'idée.
- **T-27. La conviction est celle du maillon le plus faible.** Forte si tous les liens du chemin principal sont
  `valide` ou `documente` ; moyenne si un seul est une `hypothese` qu'un fait proche peut trancher ; faible sinon.
  Elle ne monte pas en accumulant des arguments.
- **T-28. Léo décide.** PRENDRE ; ATTENDRE, en disant ce qui manque ; NE PAS PRENDRE, si le maillon principal est
  infirmé ou si la chaîne adverse est plus solide ; PAS DE THÈSE. Aucune note et aucun modèle ne décide à sa place.
- **T-29. Le contradicteur.** Un autre modèle relit la thèse et la carte, sans le raisonnement de l'analyste. Il
  vérifie chaque chiffre contre sa source, cherche le double comptage, écrit sa propre chaîne adverse et répond à une
  question : quel maillon est faux, et pourquoi ? Il ne note pas et ne bloque pas ; sa réponse est jointe à la thèse,
  et Léo la lit avant de décider.
- **T-30. La thèse macro.** Une idée sur un fait macro sans instrument (« la BCE relèvera-t-elle ses taux en
  mars ? ») se suit comme une carte avec une question, une mesure, une invalidation et une échéance. Elle devient une
  thèse par instrument quand une idée de trade en sort.
- **T-31. La mémoire.** Chaque note et chaque thèse s'enregistrent (`analysis_save`). Changer d'avis exige un fait
  nouveau, nommé et daté. Une thèse dont la cible est atteinte ou l'invalidation touchée se clôt, avec ce qu'elle
  apprend : quel maillon a fait le travail, ou lequel a cassé.

# Partie B. Le trade discrétionnaire

## 9. Risque et exécution

Le bloc ci-dessous est lu par le Desk de l'orchestrateur ; on le modifie ici, jamais dans le code.

```toml
version = "0.6"
capital_eur = 8200            # capital du compte au départ du plan (2026-11-30)
risque_par_trade_pct = 1.0    # perte maximale d'un trade au stop ; ne monte que par paliers (G-9)
risque_ouvert_max_pct = 3.0
positions_max = 3
tp1_part_pct = 50
time_stop_j = 20              # revue écrite de la position (T-3)
disjoncteur_dd_pct = 10       # à −N % du capital du plan, taille divisée par 2
arret_dd_pct = 20             # (proposition) à −N %, arrêt et revue écrite
fraicheur_max_h = 26
```

- **T-32. Les limites protègent le compte, elles ne jugent pas l'idée.** Risque par trade, risque ouvert, nombre de
  positions et disjoncteur viennent de la doctrine générale (§5).
- **T-33. Entrée** au marché, quand Léo décide.
- **T-34. Stop** au niveau d'invalidation s'il se lit sur le prix, sinon à 2,5 ATR(14) contre le sens. Les 2,5 ATR
  sont une convention de gestion du risque, pas une preuve.
- **T-35. Objectifs.** L'objectif 2 est le mouvement du scénario central ; l'objectif 1, la moitié du chemin et au
  moins 1 R. À l'objectif 1, `tp1_part_pct` est fermé et le stop passe au prix d'entrée.
- **T-36. Taille** : risque en euros divisé par la distance au stop, arrondi au lot inférieur.
- **T-37. Suivi et sortie.** Le daily relit le maillon le plus faible de chaque position. On sort au stop, aux
  objectifs, à l'invalidation, ou quand le maillon principal est infirmé.
- **T-38. Journal.** La thèse et son maillon le plus faible à l'entrée, le R obtenu, quel maillon a tenu ou cassé, la
  leçon en une phrase.

# Partie C. Les stratégies systématiques

Thanos est le seul moteur de recherche et de validation ; le testeur MT5 en ticks réels est l'arbitre final.

- **T-39. Hypothèse pré-enregistrée.** Un mécanisme plausible et sa littérature (ou « aucune trouvée ») ; « si X alors
  Y bouge de n % sur h barres », avec H0, α, horizon, effet minimal, témoin et coûts fixés avant les données.
- **T-40. Validation.** |t| HAC supérieur à 3, gain net de coûts positif avec la gestion du risque par défaut, DSR
  d'au moins 0,95, PBO sous 0,2, un plateau de bons paramètres, un hors échantillon lu une seule fois. Tous les essais
  sont comptés dans le ledger commun.
- **T-41. Promotion** vers le testeur MT5, la démo puis le réel : manuelle, décidée et écrite par Léo.
- **T-42. Surveillance.** Le moteur Edge classe chaque stratégie (intacte, érosion, épuisée) ; la fenêtre hors
  échantillon vierge, ouverte le 7 décembre 2026 et rejouée chaque samedi, la juge contre la promesse de son
  apprentissage ; le live se compare au backtest de la même stratégie.
- **T-43. Prop firms.** Les règles de la firme s'appliquent, avec une marge interne plus stricte **(à fixer par
  compte)**. Après l'échec d'un challenge, pas de nouveau challenge avant 90 jours.

# Partie D. Apprendre

- **T-44.** Chaque mois, trois relevés : les avis de Léo confirmés, contredits ou non tranchés ; pour chaque thèse
  close, le maillon qui a tenu ou cassé, par nature (`valide`, `documente`, `hypothese`) ; le R des trades. Aucune
  autre statistique avant 30 trades. Un mécanisme qui se confirme souvent devient candidat à une validation
  quantitative.

## 10. Les agents

Trois agents pour l'analyse macro (index `agents/README.md`). Ils appliquent cette doctrine et n'en créent aucune
règle.

| Étage | Agent | Ce qu'il fait |
|---|---|---|
| 1. Lire | `researcher` | collecte, textes intégraux, fiches factuelles datées, sans verdict |
| 2 à 4. Relier, interpréter, approfondir | `macro-researcher` | lecture par zone, cartes causales, daily, weekly, thèses |
| Relecture | `contradicteur` | un autre modèle ; nomme le maillon faux, sans noter ni bloquer |

Les stratégies systématiques relèvent de `quant-systematic-analyst` ; l'investissement IBKR, de sa propre doctrine.

## Points ouverts

1. Faut-il réduire la taille d'un trade de conviction moyenne ? Le risque par trade reste fixe (1 %) en attendant.
2. Étude de la règle de stop (T-34).
3. Arrêt complet du compte FX (`arret_dd_pct`) et marges internes des comptes prop firm (T-43).
4. Le timing : à rouvrir quand une brique aura été validée (Hub en pause).

## Historique

| Version | Date | Changement |
|---|---|---|
| 0.6 | 2026-12-10 | Entonnoir qualitatif (lire, relier, interpréter, approfondir) ; plus de veto, de timing ni de note qui décide ; trois agents macro |
| 0.5 | 2026-12-10 | Hiérarchie de preuve, thèses en chaînes causales, Edge Finder sans veto |
| 0.4 | 2026-12-07 | Doctrine unique de trading (fusion des documents d'analyse et du plan) |
