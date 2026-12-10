# Doctrine de trading d'Horacle Capital

Version 0.5, 10 décembre 2026. Elle remplace la version 0.4 du 7 décembre 2026, et avant elle
`DOCTRINE_ANALYSE.md` (v0.8), `PLAN_TRADING.md` (v0.3), `GUIDE_LECTURE_MACRO.md` et les consignes du Hub
(`read_me_before_thesis.md`, prompt de l'agent de recherche macro, instructions du daily et du weekly). Les passages
**(à fixer)** attendent une décision ; les passages **(proposition)** sont à confirmer par Léo.

Ce qui change en 0.5 (décisions de Léo du 10 décembre 2026, après l'audit quantitatif du Hub du même jour) : seule
une preuve validée apporte une mesure chiffrée, et aucune ne décide à la place de l'analyse ; l'Edge Finder indique
des valeurs testées, sans veto ni seuil ; la thèse devient une chaîne causale tracée dans une carte, jugée sur son
maillon le plus faible, au lieu d'un solde de points et d'un empilement de vetos ; Léo écrit son avis chaque matin
avant le daily. La priorité est la clarté de l'analyse macro. Les règles supprimées ou fusionnées gardent leur numéro dans l'annexe A, aucun renvoi ne casse.

Elle est soumise à la doctrine générale : en cas de conflit, la règle la plus stricte l'emporte (G-2). Les
procédures techniques (où lire chaque donnée, quelle route appeler, comment enregistrer) sont dans
`RUNBOOK_MACRO.md` ; elles ne contiennent aucune règle de décision.

## 1. Périmètre

- **T-1. Comptes.** Le compte FX (macro discrétionnaire et stratégies systématiques) et les comptes prop firm
  (stratégies systématiques).
- **T-2. Marchés.** FX majeures et croisées, indices actions, matières premières, taux et obligations, crypto.
- **T-3. Horizon.** De quelques jours à quatre semaines. Une position discrétionnaire est close au plus tard après
  20 jours ouvrés, sauf décision écrite de prolongation.
- **T-4. Ce que la doctrine exclut.** L'analyse technique comme preuve ; elle ne sert qu'à situer un niveau de
  falsification observable sur le prix. Le ton d'un texte (sentiment FinBERT ou équivalent) comme signal : il mesure
  un vocabulaire, pas une direction.

# Partie A. Analyser

## 2. La question centrale

> Qu'est-ce que le marché price, qu'est-ce qui va se passer selon nous, par quelle chaîne de causes, pourquoi l'écart
> va-t-il se refermer, quand, et de combien ?

- **T-5.** Une thèse est un pari sur un écart entre le pricing et la réalité à venir, pas une description de
  l'économie. Si l'analyse ne peut pas nommer l'écart, la conclusion est « pas de thèse » : elle est valable et
  fréquente.
- **T-6.** Un fait connu de tous est dans le prix. Il ne compte que s'il change ce qui est pricé.

## 3. La hiérarchie de preuve

Tout argument d'une analyse porte un niveau de preuve, écrit. Le niveau dit ce que l'argument a le droit de faire.

- **T-64. Trois niveaux.**

  | Niveau | Nom (`evidence`) | Ce qui y entre | Ce qu'il peut faire |
  |---|---|---|---|
  | 1 | `valide` | un effet mesuré hors échantillon, net de coûts, inscrit au registre T-65 | seul à apporter une mesure testée ; il se cite dans la chaîne avec sa mesure, sans filtrer, pondérer ni bloquer quoi que ce soit (T-24) |
  | 2 | `documente` | un mécanisme écrit par une source T1 (banque centrale, institut statistique) ou par une recherche signée de rang R, lue en texte intégral, citée `[RP-xxxxxxxx]` | soutient un maillon de la chaîne ; ne porte pas de poids chiffré |
  | 3 | `hypothese` | un raisonnement de Léo ou d'un agent, une lecture de marché, un modèle non validé | soutient un maillon à tester ; il dit ce qui le confirmerait ou le tuerait, et quand |

- **T-65. Le registre du niveau 1** (état au 10 décembre 2026, audit du Hub en lecture seule ; le Hub est en pause,
  seul ce qui est déjà mesuré est cité). Il ne contient que trois entrées ; toute autre preuve est de niveau 2 ou 3.

  | Entrée | Ce qu'elle prédit | Mesure | Réserves | Source (dépôt Hub) |
  |---|---|---|---|---|
  | Edge Finder v2.1, identique à DV3 (`model:EF`) | le biais directionnel relatif des devises G8 à 21 jours | Sharpe Carver 0,82 et t HAC proche de 3,0, coûts compris, 2014 à 2026 ; IC transversal +0,131 depuis 2019 (t Newey-West 4,45) | hors échantillon contaminé (46 essais ; DSR 0,38 pour 102 essais ; PBO 0,16) ; suivi live non concluant ; ne remplit pas T-53, ne devient donc pas une stratégie seule | `docs/carver_backtest_2026-11-13.md`, `src/carver/results/rule_tests.csv`, `src/edge_finder_v2/results/validation.csv` |
  | M3 v4 (`model:M3v4`) | le repricing du taux 2 ans de chaque zone contre celui des États-Unis à 21 jours | IC 0,146 sur holdout verrouillé 2022 à 2026 (t Newey-West 3,92) | ne prédit **pas** le change (IC −0,043) : outil de thèse taux et banque centrale, jamais preuve de sens sur une paire | `src/model_3/V4_PLAN.md` |
  | Entrée au marché (`regle:entree`) | le prix d'exécution | entrée au marché à l'ouverture suivante : +0,091 σ, contre +0,059 à +0,080 σ pour une limite à 0,35 σ (N = 4 367) | règle d'exécution, pas une preuve de sens | `docs/audit_rr_engine_et_plan_carver_2026-11-13.md` |

  La mesure de l'Edge Finder ne vaut que pour les **devises G8** (USD, EUR, JPY, GBP, CHF, AUD, CAD, NZD) à
  l'horizon de 21 jours. Un score publié pour un indice, une matière première ou la crypto n'est pas validé : il se lit
  comme contexte (T-21). Une chaîne à deux jours ne s'appuie pas sur l'Edge Finder, dont l'horizon validé est de
  21 jours.

- **T-21. Le contexte : lisible, sans poids ni veto** (modifiée en 0.5). Ce qui n'est pas validé se lit et s'écrit,
  mais ne pèse pas et ne bloque pas : positionnement CFTC (COT), foule retail (FXSSI), saisonnalité, carry seul,
  momentum et tendance, ELSM, M1 v1 et v2, fair value v2 et v3, M2 (régimes), M6, modèles d'apprentissage, indice de
  conviction du Hub, et toute brique de timing (fair value, force des devises, force des indices, sentiment), dont
  aucune n'est validée. Le contexte sert à nommer un risque précis : un positionnement extrême dans
  notre sens est un **risque de squeeze**, un carry qui se débouche en risk-off un **risque de sortie brutale**, une
  saisonnalité contraire un **vent contraire possible**. Ce risque est écrit dans l'analyse avec sa valeur et sa date ;
  il ne change ni la conviction (T-23) ni la décision (T-22). Ce constat vient de l'audit : COT t ≈ 0,2 ; aucun
  historique de la foule ; saisonnalité à |t| ≥ 1,5 fausse une fois sur six par hasard ; carry seul t de 0,53 à 1,53 ;
  momentum négatif ; seuil |score| ≥ 5 sans effet (Strict5 à −0,81 R).

- **T-66. Monter ou descendre d'un niveau.** Une preuve entre au niveau 1 sur décision écrite de Léo (G-12), après
  une validation qui publie : un effet net de coûts sur un échantillon tenu à l'écart (holdout verrouillé, ou hors
  échantillon lu une seule fois), |t| HAC ou Newey-West d'au moins 3, le nombre d'essais compté (T-53) et un horizon.
  Elle en sort si son suivi live contredit la validation à 52 semaines. Aucune recherche de timing n'est en cours
  (Hub en pause au 10 décembre 2026) ; un mécanisme de niveau 2 ou 3 qui se confirme souvent dans les thèses (T-61)
  sera candidat quand elle reprendra.

- **T-67. Un fait ne compte qu'une fois.** Ce que le score Edge Finder contient déjà (positionnement CFTC,
  saisonnalité, et ses autres composantes telles que le Hub les liste) ne revient pas comme maillon ni comme argument
  séparé : il se lit comme contexte. Deux articles qui reprennent la même source sont une seule preuve. Un même
  maillon ne sert pas deux fois dans une chaîne.

## 4. Les sources

- **T-7.** Chiffre officiel (inflation, PIB, emploi, taux directeur, rendement souverain) : le publieur primaire
  seulement (BLS, BEA, Fed, Trésor, BCE, Eurostat, ONS, BoE, BoJ, StatCan, ABS…).
- **T-8.** Prix de marché : les données collectées par le Hub. Une variation de contrat à terme se calcule sur le
  contrat, jamais sur une série continue qui a roulé dans la fenêtre.
- **T-9.** Consensus avant publication : deux sources concordantes de rang 2 ou 3 (sondage Reuters, Bloomberg, Dow
  Jones, Newsquawk) ; si elles divergent, on cite celle retenue.
- **T-10.** Récit, citations et causalité de presse : presse de rang 2 (Reuters, Bloomberg, AP, FT, WSJ), recoupée.
  Un résumé de moteur de recherche (rang 4) n'est jamais une source seule ; on ouvre la page.
- **T-11. Recherche** (modifiée en 0.5). Une publication de banque centrale ou d'institut (T1), ou une recherche
  signée de banque, de gérant ou d'universitaire (R), lue en texte intégral, peut **documenter un mécanisme**
  (niveau 2). Elle ne prouve pas que le mécanisme joue aujourd'hui ni qu'il est mal pricé : cela reste à montrer. Une
  opinion de desk situe aussi le consensus. Un article se cite après lecture du texte intégral, jamais sur son titre.
- **T-12. Modèles** (modifiée en 0.5). Seules les entrées du registre T-65 sont des preuves de niveau 1, dans la
  version validée. Les autres modèles du Hub sont du contexte (T-21). Le suivi live qui mélange plusieurs versions ne
  mesure aucune d'elles.
- **T-13.** Pricing des banques centrales (OIS, probabilités de réunion) : tant que l'écosystème n'en a pas de source,
  l'analyse cite la meilleure approximation disponible (taux 2 ans contre taux directeur, marchés prédictifs liquides,
  consensus daté des desks) et le dit.
- **T-14.** Une donnée périmée selon la garde de fraîcheur ne sert pas de preuve (G-10). L'analyse la nomme, la
  remplace ou conclut sans elle.

## 5. La thèse est une chaîne causale

- **T-68. La chaîne et sa carte.** Une thèse s'écrit comme une chaîne : **moteur → canaux de transmission →
  instrument**, tracée dans une carte causale de l'orchestrateur (outils MCP `causal_map_list`, `causal_map_get`,
  `causal_map_edit`). Les nœuds sont des variables, des instruments, des articles et des notes. Chaque flèche est un
  maillon et porte : son signe (+ ou −), son mécanisme en une phrase, son horizon, son niveau de preuve (`valide`,
  `documente`, `hypothese`) et sa référence (`model:EF`, `model:M3v4`, `[RP-xxxxxxxx]`, ou, pour une hypothèse, le
  fait qui la confirmerait ou la tuerait et sa date). Plusieurs chaînes peuvent mener au même instrument ; elles se
  hiérarchisent (laquelle pilote, laquelle accompagne) et ne s'additionnent pas. L'horizon de la thèse est celui du
  maillon le plus lent ; s'il dépasse T-3, c'est une thèse macro (§12.2), pas une thèse par instrument.
- **T-69. La chaîne adverse.** Le meilleur argument contre s'écrit lui aussi comme une chaîne, dans la même carte,
  avec ses niveaux de preuve : qui est de l'autre côté du trade, et par quel mécanisme il aurait raison. La
  propagation de scénario (`causal_map_propagate`, « si X monte, alors… ») sert à écrire le scénario central et le
  scénario alternatif ; elle donne des sens, pas des amplitudes, et n'est pas une preuve.
- **T-23. La conviction** (modifiée en 0.5) est celle du maillon le plus faible du chemin moteur → instrument :
  **forte** si la chaîne est documentée (tous ses maillons de niveau 1 ou 2) ; **moyenne** si un seul maillon est de
  niveau 3 et peut être tranché avant l'échéance ; **faible** sinon. Aucun modèle ne la relève ni ne l'abaisse
  automatiquement : une valeur de l'Edge Finder ou de M3 v4 entre dans la chaîne comme maillon de niveau 1 quand elle
  porte un maillon, ou se cite à côté ; si elle va contre notre sens, l'analyse le dit et l'explique dans la chaîne
  adverse (T-69).

  La conviction ne se monte pas en ajoutant des arguments : un dixième article ne renforce pas un maillon de niveau 3.
  Elle baisse dès qu'un maillon est infirmé ; un maillon infirmé sur le chemin principal casse la chaîne.

**Les règles de raisonnement**

1. **Variations et surprises, pas niveaux** : direction, accélération, écart au consensus, écart au pricing.
2. **Fonction de réaction** de chaque banque centrale, et écart entre la trajectoire probable et la trajectoire
   pricée ; pour une chaîne qui passe par le taux 2 ans, lire M3 v4.
3. **Deuxième ordre** : qui d'autre réagit, et ce que cela change à l'effet.
4. **Ce qui est déjà dans le prix** ne compte pas.
5. **Un catalyseur daté**, ou la thèse se déclare lente.
6. **Deux scénarios** : central et alternatif (« si… alors… »), chacun avec une probabilité ancrée au pricing et
   l'écart justifié par écrit.
7. **La falsification** : ce qui invalide (on sort), distinct du bruit (on garde).
8. **La bonne expression** : l'instrument qui isole le facteur, sans exposition parasite, compte tenu des positions
   déjà ouvertes.
9. **Une conclusion falsifiable en une phrase** : « Long USD/CAD : la BoC coupera plus que les 15 pb pricés d'ici le
   28 janvier ; faux si le CPI services de décembre dépasse 3,5 %. »

## 6. Le circuit de raisonnement

Six étapes, dans cet ordre. Chacune reçoit le résultat de la précédente.

| Étape | Contenu |
|---|---|
| 0. Mémoire et avis | Garde de fraîcheur ; analyses précédentes de l'instrument et des devises liées ; points de suivi ouverts et échus ; mouvement du cours depuis la dernière analyse (§13) ; avis de Léo du jour (T-70) |
| A. Ingestion | Articles en texte intégral, une fiche par article : zones et actifs, fait chiffré et daté, nouveauté (nouveau, confirme, déjà pricé), mécanisme décrit, opinion distincte des faits, source. Puis synthèse par zone |
| B. Niveau 1 | Les valeurs testées : Edge Finder (biais et rang de chaque devise G8 à 21 jours) et M3 v4 (repricing attendu des 2 ans), lues et citées, sans filtre ni poids |
| C. Chaînes | Dans la carte : moteur, canaux (les cinq circuits ci-dessous sont la bibliothèque des canaux), instrument ; chaque maillon avec son niveau ; la chaîne adverse ; le maillon le plus faible |
| D. Contexte | Positionnement, foule, saisonnalité, carry, régime de volatilité : chaque lecture avec sa valeur, sa date et le risque qu'elle nomme (T-21) ; rien n'y pèse |
| E. Décision | Conviction (T-23) et résultat (T-22) |

**Les cinq circuits** (canaux de transmission usuels, à prouver maillon par maillon)

| Circuit | Ce qui le compose | Ce qu'il pousse |
|---|---|---|
| Taux US et dollar | UST 2 et 10 ans, taux réels, pricing Fed, DXY | EUR/USD, USD/JPY, USD/CHF ; or ; valorisation des indices |
| Appétit pour le risque | S&P 500, Nasdaq, VIX, crédit | AUD, NZD, CAD contre JPY et CHF ; crosses de carry ; indices |
| Énergie | WTI, Brent, courbe, stocks | CAD ; EUR et JPY (termes de l'échange) ; inflation anticipée, donc taux |
| Métaux et Chine | cuivre, minerai de fer, CNH, données chinoises | AUD, NZD ; indices cycliques ; or |
| Liquidité | bilans des banques centrales, conditions financières, liquidité en dollar | indices, crypto, actifs à bêta |

## 7. Léo dans l'analyse

- **T-70. La routine matinale.** Avant tout daily, Léo lit l'ING Think *FX Daily* du jour et les trois meilleurs
  articles Research Platform du jour (choisis par l'outil MCP `morning_brief`), et écrit son avis sur chaque idée
  clé : d'accord, pas d'accord ou à vérifier, et pourquoi, en une à trois phrases. Les agents lisent ces avis par
  `morning_brief`. **Sans eux, le daily n'est pas rédigé** : l'agent fait la collecte, s'arrête et le dit. Sans
  *FX Daily* ce jour-là (week-end, jour férié), les trois articles suffisent. Le daily reprend chaque avis : il le
  suit, ou il écrit quel fait daté le contredit. Un avis de Léo est un maillon de niveau 3 tant qu'il ne cite pas de
  source ; c'est souvent par lui que commence la chaîne.
- **T-71. L'avis de Léo sur la thèse (proposition).** Une thèse par instrument qui conclut PRENDRE porte l'avis écrit
  de Léo sur son maillon le plus faible ; sans cet avis, elle conclut au mieux ATTENDRE.

## 8. La rédaction

Le lecteur dispose de cinq minutes ; il cherche ce qui change, pourquoi, et ce que nous en faisons.

- **T-15. Interpréter chaque chiffre** (allégée en 0.5) : ce qui était attendu, ce que révèle l'écart ou la
  sous-composante, ce qu'en a fait le marché. Un ou deux chiffres par phrase, fondus dans la syntaxe ; les séries
  secondaires vont dans les tableaux et les annexes. Un chiffre qui ne nourrit ni un maillon ni un scénario sort du
  corps du texte.
- **T-16. Un pricing se lit comme une asymétrie** : le chemin de taux qu'il dessine, ce qui le ferait bouger, le sens
  du risque. **Un discours** se lit comme un changement de fonction de réaction (seuil, horizon, mot nouveau ou
  abandonné), avec le poids de l'orateur et ce que le marché en a retenu. **Une donnée** se rapporte au bruit habituel
  de sa série et à la banque centrale.
- **T-17. Construction et ton** (allégée en 0.5, absorbe T-19). La section 1 s'ouvre par trois phrases : le fil
  conducteur, le scénario central, l'asymétrie principale. Un thème suit sa chaîne : moteur, lecture au-delà du titre,
  ce qui est pricé, scénario alternatif et véhicule. Un paragraphe porte une idée, liée aux autres par des connecteurs
  causaux ; un titre de section est une affirmation. Prose en français clair, première personne du pluriel, le
  mécanisme avant l'adjectif ; puces réservées à l'agenda, aux points de suivi et aux annexes ; pas de tiret long ni
  de formule creuse. Termes de marché anglais admis quand ils sont l'usage.
- **T-18. Prudence.** Une causalité non démontrée s'écrit « coïncide avec » et son maillon reste au niveau 3. Aucune
  intention prêtée à une banque centrale sans citation. Les opinions sont attribuées dans la phrase et séparées des
  faits.
- **T-20. Sources.** Daily et weekly : attribution dans la phrase quand elle compte, liste datée à la fin, réserves
  sur les données en annexe (une ligne chacune). Thèses : renvois numérotés, car elles sont auditées ligne à ligne.
  Un chiffre servi sans date (le Hub par exemple) est daté du jour du relevé, et l'annexe le dit.

## 9. Défauts qui font rejeter une analyse

| Défaut | Pourquoi |
|---|---|
| Empilement de faits puis « donc achat » | aucune chaîne entre les faits et le prix |
| Maillon sans niveau de preuve ni référence | on ne sait pas ce qui est prouvé et ce qui est supposé |
| Poids ou veto donné à un signal non validé (COT, foule, saisonnalité, carry seul, momentum, modèle hors T-65) | le contexte ne pèse pas (T-21) |
| Double comptage | un fait déjà dans le score Edge Finder, ou repris par deux articles, compte une fois (T-67) |
| Conviction relevée par accumulation | la conviction suit le maillon le plus faible (T-23) |
| M3 v4 cité comme preuve de sens sur une paire | il prédit le taux 2 ans, pas le change |
| Titre pris pour l'article | le texte n'a pas été lu |
| Récit après coup | expliquer le passé ne prédit rien |
| Score de modèle comme mécanisme | une valeur testée se cite, elle n'explique pas pourquoi |
| Edge Finder employé comme veto, seuil ou filtre | il indique des valeurs testées, rien de plus (T-24) |
| Risques génériques (« géopolitique ») | chaque risque est précis, daté, sourcé |
| Probabilités décoratives | une probabilité s'ancre au pricing et l'écart se justifie |
| Revirement sans fait nouveau, amnésie | la décision précédente tient sans fait nouveau daté ; chaque point de suivi est revu |
| Daily sans les avis de Léo | T-70 |
| Chiffre sans source ni date | « indisponible », jamais de mémoire |

# Partie B. Des notes aux thèses

Trois étages, qui ne se sautent jamais : le daily et le weekly repèrent des écarts ; la thèse macro les formule et
les suit ; la thèse par instrument décide. Seule une thèse par instrument peut conduire à un trade.

## 10. La thèse par instrument

### 10.1 Gabarit

Chaque section commence par sa réponse en une phrase : 0. depuis la dernière analyse (§13) et avis de Léo ;
1. verdict et phrase falsifiable ; 2. l'écart avec le pricing ; 3. la chaîne (renvoi à la carte, maillon par
maillon, niveau et référence) ; 4. le niveau 1 (Edge Finder, M3 v4 si la chaîne passe par les taux) ; 5. la chaîne
adverse ; 6. scénarios central et alternatif ; 7. contexte et risques nommés (T-21) ; 8. conviction (T-23) et
maillon le plus faible ; 9. falsification et catalyseur ; 10. sources ; 11. points de suivi (trois à six, avec seuil
et échéance ; le maillon le plus faible en est toujours un). Une thèse qui exprime une thèse macro le dit et reprend
sa chaîne comme moteur sans la refaire.

### 10.2 Résultat

- **T-22. Résultat** (modifiée en 0.5 : plus de solde de points).
  - **PRENDRE** si la conviction est moyenne ou forte ;
  - **ATTENDRE** si la chaîne tient mais qu'une condition manque, avec la condition précise qui ferait passer à
    PRENDRE (le maillon à trancher, et sa date) ;
  - **NE PAS PRENDRE** si un maillon du chemin principal est infirmé, ou si la chaîne adverse est mieux documentée
    que la nôtre ;
  - **PAS DE THÈSE** si aucun écart avec le pricing n'a été trouvé.

  Le résultat donne aussi le sens, la conviction, le maillon le plus faible et la phrase falsifiable.

### 10.3 Le rôle des modèles

- **T-24. L'Edge Finder** (modifiée en 0.5, correction de Léo du 10 décembre 2026). Il indique des valeurs testées
  (biais et rang des devises G8 à 21 jours, avec la mesure de T-65) ; il n'a **ni droit de veto, ni seuil, ni sens
  exigé**. L'analyse le lit et le cite dans la chaîne ; il ne filtre, ne pondère et ne bloque rien automatiquement.
  Son amplitude n'a pas de seuil significatif (étude du 5 décembre 2026, `etude_seuil_edge_finder.md` ; audit du
  10 décembre 2026). Son suivi live se juge à 52 semaines selon le protocole pré-enregistré du Hub.
- **T-25. Hors du périmètre validé** (modifiée en 0.5). Pour un indice, une matière première, un taux ou la crypto,
  aucune valeur testée ne dit le sens : la chaîne repose sur des maillons de niveau 2 et 3, et un score Edge Finder
  publié pour ces instruments est du contexte. M3 v4 reste la valeur testée des thèses de taux.

## 11. Le contradicteur

- **T-26.** L'analyse se fait en deux rôles séparés : l'analyste suit le circuit et le gabarit ; le contradicteur,
  un autre modèle, reçoit l'analyse et la carte sans le raisonnement interne de l'analyste. Il vérifie chaque maillon
  (niveau et référence), chaque chiffre contre sa source et la lecture du texte intégral, cherche le double comptage,
  écrit sa propre chaîne adverse et rend un verdict : acceptée, à reprendre (une seule fois), rejetée. Après deux
  échecs, pas de thèse ce jour-là.
- **T-27. Grille sur 100** (modifiée en 0.5) : écart avec le pricing nommé et chiffré (15) ; chaîne complète dans la
  carte, chaque maillon avec mécanisme, horizon, niveau et référence (20) ; maillon le plus faible nommé et conviction
  cohérente avec T-23 (15) ; valeurs testées lues et citées (Edge Finder, M3 v4), un écart avec notre sens expliqué (10) ; chaîne adverse (10) ; catalyseur, scénarios,
  falsification (10) ; contexte lu sans poids et sans double comptage (5) ; sources lues et datées (10) ; continuité
  avec les analyses précédentes et reprise de l'avis de Léo (5).
- **T-28. Seuil : 70** (décision du 5 décembre 2026), pour les thèses macro comme pour les thèses par instrument.
  70 ou plus : acceptée ; 55 à 69 : à reprendre ; sous 55, ou 0 sur l'un des deux premiers critères : rejetée
  **(proposition pour les deux seuils bas)**. Aucune thèse sous 70 n'entre au desk. Le daily et le weekly relèvent de
  la relecture éditoriale (T-31 bis) ; leur note sur 100 est indicative. Le contradicteur note la version finale.

## 12. Le daily et le weekly

Deux notes générales, sans instrument. Elles disent ce qui s'est passé, ce qui est pricé, ce que cela fait à nos
thèses, et elles font émerger les idées. La date d'une note est celle de son enregistrement ; sa première ligne dit
la séance ou la semaine couverte. Le daily n'est pas rédigé sans les avis de Léo (T-70).

- **T-29. Le daily** (modifiée en 0.5 ; jours ouvrés, avant 8 h à Paris quand c'est possible ; 1 500 mots au plus,
  section 0 et corps, hors tableaux et annexes) :
  0. depuis le dernier daily (T-38), et les avis de Léo du jour, chacun suivi ou contredit par un fait daté ;
  1. l'essentiel, en trois phrases ;
  2. ce qui a changé et pourquoi : deux à quatre thèmes classés par importance, chacun écrit comme une chaîne, avec
     le niveau de preuve de ses maillons ;
  3. ce que le marché price et ce que dit le niveau 1 : prochaines réunions et asymétrie ; Edge Finder (devises G8
     en tête et en queue) ; M3 v4 (repricing attendu des 2 ans) ;
  4. nos thèses : chaque thèse macro ouverte, puis chaque thèse par instrument, avec l'état de son maillon le plus
     faible ;
  5. les deux prochaines séances : agenda (heures en UTC), et le maillon qu'une surprise trancherait ;
  6. **idées clés et thèses émergentes** (§12.1).
- **T-30. Le weekly** (modifiée en 0.5 ; samedi, dimanche ou lundi matin ; 3 000 mots au plus ; il couvre la
  semaine du lundi au vendredi ; un seul par semaine, une nouvelle version remplace la précédente) : la semaine en une
  page ; trois à cinq thèmes écrits en chaînes ; banques centrales, pricing et M3 v4, début et fin de semaine ;
  Edge Finder, début et fin de semaine ; nos thèses revues, maillon par maillon ; le contexte (positionnement, carry)
  et les risques qu'il nomme ; les avis de Léo de la semaine que les faits ont confirmés ou contredits ; la semaine qui
  vient ; **idées clés et thèses émergentes** (§12.1).
- **T-31. Annexes** du daily et du weekly : suivi (chaque point ouvert revu avec une valeur datée, points échus
  tranchés, nouveaux points), réserves sur les données, sources datées.
- **T-31 bis. Relecture éditoriale** (modifiée en 0.5 : six points au lieu de douze). Avant l'envoi, le contradicteur
  relit le daily ou le weekly ; un manquement fait réécrire le passage, une seule fois ; la note est alors publiée et
  les manquements restants sont listés en annexe. Verdicts : acceptée, à reprendre, rejetée. Les six points : (1) les
  avis de Léo du jour ne sont pas tous repris (T-70) ; (2) un chiffre sans interprétation, ou un relevé télégraphique
  (T-15) ; (3) des faits juxtaposés sans chaîne, ou un maillon sans niveau de preuve (T-68) ; (4) un pricing ou un
  discours qui n'est pas lu comme une asymétrie ou un changement de fonction de réaction (T-16) ; (5) un chiffre
  introuvable dans les sources, ou non daté (T-20) ; (6) un thème majeur sans scénario alternatif, ou la section
  « Idées clés et thèses émergentes » absente ou réduite à une liste (§12.1).

### 12.1 Idées clés et thèses émergentes

Section obligatoire, la dernière du corps de la note. Elle répond au défaut constaté : des informations posées les
unes à la suite des autres, sans idée qui en sorte. Elle contient, en prose :

- **les deux ou trois idées clés** de la période, chacune en une phrase affirmative suivie de ce qu'elle implique
  pour le pricing, et de l'avis de Léo sur elle quand il en a écrit un ;
- **les signaux faibles** : un fait peu commenté (une révision, une composante, une phrase d'un discours, un flux
  inhabituel) qui pourrait compter, avec ce qu'il faudrait observer pour le confirmer ;
- **l'évolution des thèses** : celles dont un maillon s'est renforcé ou affaibli, et lequel ;
- **les thèses candidates** : chaque écart repéré, formulé en question fermée et datée qui nomme son mécanisme ;
  c'est le seul minimum d'une candidate. Elle est ouverte dans la même exécution si elle remplit T-32, au plus deux
  thèses macro ouvertes par jour ; sinon elle reste nommée comme candidate. « Aucune » est une réponse, si elle est
  motivée.

### 12.2 La thèse macro

Elle porte sur un fait macro à venir et sur ce que le marché en price ; elle n'a ni instrument, ni sens, ni niveaux.
Une thèse sur une banque centrale ou un repricing de taux lit M3 v4, sa preuve de niveau 1.

- **T-32. Minimum pour ouvrir** (modifiée en 0.5) : une question fermée et datée qui nomme son mécanisme ; sa chaîne
  dans une carte causale, du moteur au fait mesuré, et sa chaîne adverse ; une mesure relevable (source, valeur
  d'entrée, cible pour une convergence) ; une invalidation ; une échéance.
- **T-33. Trois formes** : résolution (l'issue d'un événement daté), convergence (une mesure ira d'une valeur à une
  autre), maintien (un état tiendra jusqu'à l'échéance).
- **T-34. Formulation** : une question, pas une affirmation ; le mécanisme dans la question ; une grandeur et une
  durée ; le taux de base d'abord (combien de fois un favori pricé à ce niveau l'a emporté) ; le risque concentré
  nommé avec sa date. Sans taux de base trouvable, la thèse le dit et sa conviction est plafonnée à « faible ».
- **T-35. Registre des preuves** : il grandit, il n'est jamais réécrit ; chaque preuve porte son niveau et la date du
  fait. Si la mesure d'une thèse cesse d'être servie, elle est remplacée par l'équivalent le plus proche, avec une
  entrée datée au registre qui dit pourquoi ; sans équivalent, la thèse est close « non concluante ».
- **T-36. Clôture** : cible atteinte ou événement résolu ; invalidation touchée ; maillon principal infirmé avant
  l'invalidation ; gain restant qui ne paie plus le risque restant ; échéance (prolonger est une décision écrite).
  La note de clôture dit le résultat chiffré, quel maillon a fait le travail ou a cassé, et ce que le cas apprend.
- **T-37. Expressions** : les instruments (ou classes, comme EUR/XXX) par lesquels la thèse peut s'exprimer sont des
  pistes. Chacun devient une thèse par instrument complète avant tout trade ; le daily en analyse au plus un par jour,
  le weekly au plus deux. M3 v4 ne choisit pas l'expression FX : il ne prédit pas le change.

## 13. La mémoire

- **T-38. Section 0 de chaque analyse** : chaque point de suivi ouvert est revu (confirmé, infirmé, en attente,
  caduc) avec le fait daté qui le dit ; ce qui a changé ; la décision précédente tient-elle ?
- **T-39. Cohérence.** Changer de sens ou de décision exige un fait nouveau nommé et daté. Un changement de règle de
  la doctrine n'est pas un fait de marché : il autorise une nouvelle analyse, signalée comme telle, et non un
  revirement. Un point de falsification atteint ferme la thèse, même si le reste lui reste favorable.
- **T-40. Ex ante.** L'analyse part des données, pas d'une thèse existante, et dit aussi quels instruments ne
  présentent aucun écart.
- **T-41. Enregistrement.** Chaque analyse, y compris « pas de thèse », est enregistrée dans la mémoire de
  l'orchestrateur avec sa décision, sa phrase falsifiable, sa chaîne (référence de la carte et maillons), sa
  conviction et son maillon le plus faible, ses sources, ses points de suivi et la note du contradicteur.

# Partie C. Le trade discrétionnaire

## 14. Paramètres

Le bloc ci-dessous est lu par le Desk de l'orchestrateur ; on le modifie ici, jamais dans le code.

```toml
version = "0.5"
capital_eur = 8200            # capital du compte au départ du plan (2026-11-30)
risque_par_trade_pct = 1.0    # perte maximale d'un trade au stop ; ne monte que par paliers (G-9)
risque_ouvert_max_pct = 3.0
positions_max = 3
contradicteur_min = 70        # T-28
veto_catalyseur_h = 2         # règle d'exécution (T-42) : pas d'entrée si une publication rouge d'une des devises tombe dans les N h
ecart_entree_max_atr = 1.0    # au-delà, l'analyse est à reprendre
tp1_part_pct = 50
time_stop_j = 20
disjoncteur_dd_pct = 10       # à −N % du capital du plan, taille divisée par 2
arret_dd_pct = 20             # (proposition) à −N %, arrêt et revue écrite
fraicheur_max_h = 26
# contexte (T-21) : la checklist le signale, il ne bloque jamais et ne pèse pas
cot_contexte_seuil = 1.0      # composante COT de l'Edge Finder (déjà dans le score, T-67)
retail_foule_max_pct = 70     # foule dans notre sens : risque de squeeze
saison_t_max = 1.5            # saisonnalité contraire : vent contraire possible
```

## 15. Niveaux

- **T-42. Entrée** (modifiée en 0.5). Au marché, à l'ouverture de la séance qui suit la décision : c'est la règle
  validée (T-65). Un ordre limite n'est pas validé (une limite à 0,35 σ fait moins bien) : il reste possible, comme
  exception justifiée par écrit. Si le cours s'éloigne de plus de `ecart_entree_max_atr` du prix de l'analyse,
  l'analyse est à reprendre. **Veto catalyseur** : pas d'entrée si une publication rouge d'une des devises tombe dans
  les `veto_catalyseur_h` heures ; c'est une règle d'exécution, qui décale l'entrée après la publication et ne juge
  pas la thèse.
- **T-43. Stop** : 2,5 ATR(14) contre le sens, ou le niveau de falsification s'il est plus proche et observable sur le
  prix. **Non prouvé** : aucune étude ne valide 2,5 ATR ; c'est une convention de gestion du risque, gardée en
  attendant une étude (point ouvert), et jamais citée comme preuve.
- **T-44. Objectifs** : objectif 2 = le mouvement du scénario central ; objectif 1 = la moitié du chemin, et au moins
  1 R. À l'objectif 1, `tp1_part_pct` est fermé et le stop passe au prix d'entrée.
- **T-45. Taille** : risque en euros ÷ distance au stop, arrondi au lot inférieur.

## 16. Checklist d'exécution

Une case vide, pas de trade :

1. la dernière thèse de l'instrument conclut PRENDRE, notée au moins `contradicteur_min` ;
2. aucune publication rouge d'une des devises dans les `veto_catalyseur_h` heures ;
3. le cours est dans la zone d'entrée de l'analyse ;
4. le risque ouvert, ce trade compris, reste sous `risque_ouvert_max_pct`, et pas plus de `positions_max` positions ;
5. aucune source dont dépend l'exécution (cours, agenda) n'est périmée ;
6. aucun seuil de perte de la doctrine générale n'est atteint (§5 de la générale).

Sous les cases, le desk affiche pour information la valeur de l'Edge Finder (T-24) et le contexte (COT, foule,
saisonnalité, T-21) : ils se lisent, ils ne bloquent pas.

## 17. Suivi, sortie, journal

- **T-46.** Revue une fois par jour : le maillon le plus faible tient-il, un catalyseur tombe-t-il dans les
  48 heures ? Le stop ne bouge pas, sauf au prix d'entrée après l'objectif 1.
- **T-47. Sorties** : stop, objectifs, invalidation, maillon principal infirmé, `time_stop_j` atteint.
- **T-48. Journal** : thèse, chaîne et maillon le plus faible à l'entrée, valeur de l'Edge Finder (pour mémoire), R obtenu, plan
  respecté ou non, quel maillon a tenu ou cassé, la leçon en une phrase. Le journal est la mesure de l'objectif du
  compte (30 trades, doctrine générale §3).

# Partie D. Les stratégies systématiques

## 18. Valider une stratégie

Thanos est le seul moteur de recherche et de validation ; le testeur MT5 en ticks réels est l'arbitre final.

- **T-49. Idée et littérature** : un mécanisme économique plausible, et au moins une source citée (SSRN, arXiv q-fin,
  revues à comité de lecture, publications de gérants), ou « aucune trouvée » dit clairement.
- **T-50. Hypothèse pré-enregistrée** : « si X alors Y bouge de n % sur h barres », avec H0, α, horizon, effet minimal,
  témoin et coûts fixés avant les données ; puissance d'au moins 80 % à l'effet minimal, sinon l'échantillon est
  agrandi avant le test.
- **T-51. Significativité** : |t| HAC supérieur à 3, p sous α, gain moyen net de coûts positif.
- **T-52. Stratégie et solidité** : backtest avec la gestion du risque par défaut, la même pour toutes ; la stratégie
  doit déjà gagner avec ce risque simple.
- **T-53. Optimisation** : DSR d'au moins 0,95, PBO sous 0,2, une grappe large de bons paramètres (plateau), et un
  hors échantillon lu une seule fois, cohérent avec l'échantillon d'apprentissage. Tous les essais sont comptés dans le
  ledger commun.
- **T-54. Promotion** vers le testeur MT5, la démo puis le réel : toujours manuelle, décidée par Léo et écrite.

## 19. Surveiller une stratégie en production

- **T-55.** Le moteur Edge classe chaque stratégie : intacte, érosion, épuisée. **(proposition)** Érosion : pas de
  nouvelle allocation jusqu'à une revue écrite. Épuisée : retrait du panier, sauf décision écrite contraire.
- **T-56.** La fenêtre hors échantillon vierge, ouverte le 7 décembre 2026 et rejouée chaque samedi, juge chaque
  stratégie contre la promesse de son échantillon d'apprentissage. Un réglage modifié après l'ouverture sort la
  stratégie du cumul vierge.
- **T-57.** Le live se compare au backtest de la même stratégie ; un écart significatif déclenche une revue.

## 20. Comptes prop firm

- **T-58.** Les règles de la firme s'appliquent, avec une marge interne plus stricte sur la perte journalière et la
  perte maximale **(à fixer par compte)**.
- **T-59.** Après l'échec d'un challenge, pas de nouveau challenge avant 90 jours.
- **T-60.** Les gains retirés suivent la répartition de la doctrine générale (G-5).

# Partie E. Mesurer

- **T-61.** (modifiée en 0.5) Chaque mois, la conviction, le maillon le plus faible, la valeur de l'Edge Finder et
  la note du contradicteur sont comparés au mouvement obtenu et au R des trades liés ; par niveau de preuve, on compte
  les maillons confirmés et infirmés. Si la note ne prédit rien, la grille change ; un mécanisme de niveau 2 ou 3 qui se
  confirme souvent devient candidat à une validation (T-66).
- **T-62.** Chaque trimestre, les probabilités écrites dans les thèses sont notées par le score de Brier (G-15), et
  les avis de Léo de la routine matinale (T-70) sont comptés : confirmés, contredits, non tranchés.

## 21. Équipe d'agents spécialisés et routage

- **T-63.** Le rôle d'Analyste (doctrine générale §6.1) se répartit entre les spécialistes définis dans `agents/`
  (index `agents/README.md`, liens `.claude/agents/`). Ils construisent des chaînes et ne créent aucune règle.

| Besoin | Chaîne d'agents | Règles appliquées |
|---|---|---|
| Collecte, fraîcheur, textes intégraux, Live | `researcher` | T-11, T-14, étape A (§6) |
| Daily ou weekly | avis de Léo (`morning_brief`) → `researcher` + `central-banks-specialist` + (`commodities-specialist` / `equities-indices-specialist`) → `macro-researcher` → `contradicteur` | T-70, T-29 à T-31 bis |
| Nouvelle thèse macro (`these_macro`) | `central-banks-specialist` ou `commodities-specialist` → `macro-researcher` → `contradicteur` | T-32 à T-36, T-27, T-28 (≥ 70) |
| Expression `A_ANALYSER` → trade | spécialiste d'actif (`fx-rates-specialist` / `commodities-specialist` / `equities-indices-specialist`) → `technical-execution-strategist` → `risk-portfolio-analyst` → `contradicteur` | T-22 à T-25, T-27, T-28 (≥ 70), §15 et §16 |
| Niveau 1, Edge, alpha decay, OOS vierge, Thanos, Prop Lab | `quant-systematic-analyst` + `risk-portfolio-analyst` | T-65, T-66, T-52 à T-57 |
| Comptes FTMO réels (`#510350436`, `#540346868`), compte FX, exposition nette | `risk-portfolio-analyst` | G-6 à G-11, T-58 à T-60 |
| Relecture indépendante | `contradicteur` (modèle distinct obligatoire) | T-26 à T-28, T-31 bis |

## Points ouverts

1. **T-71** : l'avis écrit de Léo sur le maillon le plus faible est-il exigé pour PRENDRE ?
2. **Taille et conviction** : le risque par trade reste fixe (1 %) quelle que soit la conviction ; faut-il réduire la
   taille d'une conviction « moyenne » ?
3. Preuve empirique de la règle de stop (T-43) : étude à décider.
4. Arrêt complet du compte FX (`arret_dd_pct`) et marges internes des comptes prop firm (T-58).
5. Seuils bas de la grille du contradicteur (T-28).
6. Taux de base des thèses macro (T-34) : aucune source n'est encore désignée.
7. L'API des analyses calcule encore un solde POUR / CONTRE et avertit sous 3 ; la vue des thèses pèse encore la foule
   en CONTRE : à aligner sur T-21 et T-22 (code, hors de ce document).

## Annexe A. Correspondance des règles (0.4 → 0.5)

Aucun numéro n'est réutilisé. Une règle supprimée garde ici sa trace et la règle qui la remplace.

| Ancien | Sujet en 0.4 | En 0.5 |
|---|---|---|
| T-1 à T-10, T-13, T-14 | périmètre, question, sources | inchangées |
| T-11 | la recherche situe le consensus, ne prouve pas un mécanisme | **modifiée** : T1 ou R lue en intégral documente un mécanisme (niveau 2) |
| T-12 | modèles validés hors échantillon | **modifiée** : seul le registre T-65 est de niveau 1 |
| §3 (sept familles de moteurs) | moteurs dont COT, foule et saisonnalité | **supprimé** : remplacé par la hiérarchie (§3) et la chaîne (§5) |
| §5, règles 1, 4 et 9 | hiérarchiser par corrélation ; chaîne chiffrée ; argument adverse | **fusionnées** dans T-68 (chaîne) et T-69 (chaîne adverse) |
| §5, règle 8 | trois scénarios chiffrés | **modifiée** : deux scénarios (central, alternatif) |
| §6 (circuit en neuf étapes, facteurs minimaux par classe) | circuit | **allégé** : six étapes ; tableau des facteurs supprimé, les circuits deviennent la bibliothèque des canaux |
| §7 (carry, poids 3 ou 1) | carry conditionné | **supprimé** : le carry seul est du contexte (T-21) |
| T-15 | interpréter et scénariser chaque chiffre | **allégée** |
| T-16 | pricing, discours, donnée | inchangée |
| T-17 | construction institutionnelle | **allégée**, absorbe T-19 |
| T-18 | prudence | inchangée (le maillon non démontré reste au niveau 3) |
| T-19 | ton | **fusionnée** dans T-17 |
| T-20 | sources des notes | **allégée** |
| T-21 | filtres COT, foule, saisonnalité en CONTRE pondérés | **modifiée** : contexte lisible, sans poids ni veto ; déplacée au §3 |
| T-22 | résultat par solde (≥ 3) et score ≥ 5 | **modifiée** : résultat par conviction ; l'Edge Finder ne décide rien |
| T-23 | conviction selon le solde | **modifiée** : maillon le plus faible ; déplacée au §5 |
| T-24 | seuil |score| ≥ 5 provisoire | **modifiée** : valeurs testées affichées et citées, sans veto, seuil ni sens exigé |
| T-25 | modèles sans droit de blocage hors couverture | **modifiée** : hors G8, aucune valeur testée de sens |
| T-26 | contradicteur | inchangée (vérifie aussi maillons et double comptage) |
| T-27 | grille sur 100 (tableau et filtres) | **modifiée** : grille des chaînes |
| T-28 | seuil 70 | inchangée ; le seuil de 75 cité par d'anciens agents n'a jamais été une règle |
| T-29, T-30 | gabarits du daily et du weekly | **modifiées** : sections en chaînes, niveau 1, avis de Léo ; bornes basses de mots supprimées |
| T-31 | annexes | inchangée |
| T-31 bis | relecture en douze points | **modifiée** : six points |
| §10.2 (tableau POUR / CONTRE pondéré) | poids 1 à 3, déjà pricé | **supprimé** : remplacé par la chaîne (T-68) et la conviction (T-23) |
| T-32 | minimum d'une thèse macro | **modifiée** : chaîne et chaîne adverse dans une carte |
| T-33, T-34, T-37 | formes, formulation, expressions | inchangées (T-37 : M3 v4 ne choisit pas l'expression FX) |
| T-35, T-36 | registre, clôture | **modifiées** : niveau de chaque preuve ; maillon principal infirmé |
| T-38 à T-40 | mémoire | inchangées |
| T-41 | enregistrement | **modifiée** : chaîne, conviction, maillon le plus faible |
| T-42 | entrée au cas par cas | **modifiée** : au marché à l'ouverture suivante (validée), limite en exception, veto catalyseur comme règle d'exécution |
| T-43 | stop 2,5 ATR | inchangée, marquée **non prouvée** |
| T-44, T-45 | objectifs, taille | inchangées |
| §16 | checklist (score ≥ `score_min`) | **modifiée** : plus de case Edge Finder ni de `score_min` ; Edge Finder et contexte affichés, non bloquants |
| T-46 à T-48 | suivi, sorties, journal | **modifiées** : maillon le plus faible ; l'inversion de l'Edge Finder n'est plus une sortie |
| T-49 à T-60 | systématique, prop firm | inchangées |
| T-61, T-62 | mesurer | **modifiées** : maillons par niveau, avis de Léo |
| T-63 | routage des agents | **modifiée** : avis de Léo en tête du daily, seuil 70 partout |
| T-64 à T-71 | règles nouvelles | T-64 (trois niveaux), T-65 (registre du niveau 1), T-66 (monter ou descendre), T-67 (un fait ne compte qu'une fois), T-68 (chaîne et carte), T-69 (chaîne adverse), T-70 (routine matinale), T-71 (avis de Léo sur la thèse, proposition) |

## Historique

| Version | Date | Changement |
|---|---|---|
| 0.5 | 2026-12-10 | Hiérarchie de preuve en trois niveaux et registre du niveau 1 (Edge Finder v2.1 / DV3, M3 v4, entrée au marché) ; Edge Finder réduit à des valeurs testées affichées (ni veto, ni seuil, ni sens exigé) ; contexte sans poids ni veto (COT, foule, saisonnalité, carry, momentum, modèles non validés) ; thèse en chaîne causale dans une carte, conviction au maillon le plus faible ; fin du solde de points et de `score_min` ; routine matinale et avis de Léo ; canon rédactionnel allégé (relecture en six points) ; stop 2,5 ATR marqué non prouvé ; annexe de correspondance |
| 0.4 | 2026-12-07 | Réforme rédactionnelle institutionnelle (T-15, T-17, T-19, T-31 bis à 12 points) inspirée d'ING Think (*FX Daily* / *Rates Spark*) |
| 0.3 | 2026-12-07 | Ajout de `§21` (T-63) : équipe des 10 agents spécialisés (`agents/`) et routage |
| 0.2 | 2026-12-05 | Test sur le daily du 4 décembre et le weekly S49 : hiérarchie T-28 et T-31 bis, titre fixe de §12.1, limites de mots, taux de base absent, minimum d'une candidate, mesure disparue, changement de règle, chiffres non datés ; Desk aligné (filtres sans veto, seuil 70) |
| 0.1 | 2026-12-05 | Fusion de la doctrine d'analyse macro (v0.8), du plan de trading (v0.3), du guide de lecture et des consignes du Hub ; décisions du questionnaire |
