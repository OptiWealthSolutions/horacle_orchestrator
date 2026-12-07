# Doctrine de trading d'Horacle Capital

Version 0.2, projet du 5 décembre 2026, à valider. Elle remplace `DOCTRINE_ANALYSE.md` (v0.8), `PLAN_TRADING.md`
(v0.3), `GUIDE_LECTURE_MACRO.md`, ainsi que les consignes du Hub (`read_me_before_thesis.md`, prompt de l'agent de
recherche macro, instructions du daily et du weekly). Les passages **(à fixer)** attendent une décision ; les
passages **(proposition)** sont à confirmer.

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

> Qu'est-ce que le marché price, qu'est-ce qui va se passer selon nous, pourquoi l'écart va-t-il se refermer, quand,
> et de combien ?

- **T-5.** Une thèse est un pari sur un écart entre le pricing et la réalité à venir, pas une description de
  l'économie. Si l'analyse ne peut pas nommer l'écart, la conclusion est « pas de thèse » : elle est valable et
  fréquente.
- **T-6.** Un fait connu de tous est dans le prix. Il ne compte que s'il change ce qui est pricé.

## 3. D'où vient notre avantage

Nous cherchons l'écart dans sept familles de moteurs, toutes ouvertes ; une thèse peut reposer sur une seule si elle
le dit :

1. la fonction de réaction d'une banque centrale, mal pricée ;
2. les surprises de données face au consensus ;
3. le carry et le différentiel de taux, conditionnés au régime (§7) ;
4. un positionnement encombré qui se défait (COT, foule retail) ;
5. la saisonnalité, comme vent porteur ou contraire, jamais comme moteur seul ;
6. une prime géopolitique qui se dégonfle ;
7. les flux (couverture, rapatriement, rééquilibrages, fin d'année).

Les modèles du Hub ne sont pas une source d'avantage en soi : ils désignent les candidats et confirment le sens
(§6, étape F).

## 4. Les sources et leur hiérarchie

- **T-7.** Chiffre officiel (inflation, PIB, emploi, taux directeur, rendement souverain) : le publieur primaire
  seulement (BLS, BEA, Fed, Trésor, BCE, Eurostat, ONS, BoE, BoJ, StatCan, ABS…).
- **T-8.** Prix de marché : les données collectées par le Hub. Une variation de contrat à terme se calcule sur le
  contrat, jamais sur une série continue qui a roulé dans la fenêtre.
- **T-9.** Consensus avant publication : deux sources concordantes de rang 2 ou 3 (sondage Reuters, Bloomberg, Dow
  Jones, Newsquawk) ; si elles divergent, on cite celle retenue.
- **T-10.** Récit, citations et causalité de presse : presse de rang 2 (Reuters, Bloomberg, AP, FT, WSJ), recoupée.
  Un résumé de moteur de recherche (rang 4) n'est jamais une source seule ; on ouvre la page.
- **T-11.** Recherche des banques, gérants et universitaires (Research Platform) : opinion signée et attribuée ; elle
  situe le consensus, elle ne prouve pas un mécanisme. Un article se cite après lecture du texte intégral, jamais sur
  son titre.
- **T-12.** Modèles propriétaires : seuls ceux qui publient une validation hors échantillon, dans leur dernière
  version validée. Le suivi live qui mélange plusieurs versions ne mesure aucune d'elles.
- **T-13.** Pricing des banques centrales (OIS, probabilités de réunion) : tant que l'écosystème n'en a pas de source,
  l'analyse cite la meilleure approximation disponible (taux 2 ans contre taux directeur, marchés prédictifs liquides,
  consensus daté des desks) et le dit.
- **T-14.** Une donnée périmée selon la garde de fraîcheur ne sert pas de preuve (G-10). L'analyse la nomme, la
  remplace ou conclut sans elle.

## 5. Les règles de raisonnement

1. **Hiérarchiser** : nommer les moteurs dominants de l'actif aujourd'hui et le prouver par la mesure (corrélation
   glissante, bêta). Un moteur qui ne corrèle plus n'est pas un argument.
2. **Variations et surprises, pas niveaux** : niveau, direction, accélération, écart au consensus, écart au pricing.
3. **Fonction de réaction** de chaque banque centrale, et écart entre la trajectoire probable et la trajectoire
   pricée.
4. **Chaîne causale chiffrée** jusqu'au prix, maillon par maillon, avec un horizon ; un maillon non chiffré est marqué
   « hypothèse ».
5. **Deuxième ordre** : qui d'autre réagit, et ce que cela change à l'effet.
6. **Ce qui est déjà dans le prix** ne compte pas.
7. **Un catalyseur daté**, ou la thèse se déclare lente.
8. **Trois scénarios chiffrés** (central, favorable, défavorable), probabilités ancrées au pricing, écart justifié
   par écrit.
9. **Le meilleur argument adverse**, écrit comme pour le défendre, et qui est de l'autre côté du trade.
10. **La falsification** : ce qui invalide (on sort), distinct du bruit (on garde).
11. **La bonne expression** : l'instrument qui isole le facteur, sans exposition parasite, compte tenu des positions
    déjà ouvertes.
12. **Une conclusion falsifiable en une phrase** : « Long USD/CAD : la BoC coupera plus que les 15 pb pricés d'ici le
    28 janvier ; faux si le CPI services de décembre dépasse 3,5 %. »

## 6. Le circuit de raisonnement

Neuf étapes, dans cet ordre. Chacune reçoit le résultat de la précédente.

| Étape | Contenu |
|---|---|
| 0. Mémoire | Garde de fraîcheur, analyses précédentes de l'instrument et des devises liées, points de suivi ouverts et échus, mouvement du cours depuis la dernière analyse (§13) |
| A. Ingestion | Articles en texte intégral, une fiche par article : zones et actifs, type, fait chiffré et daté, nouveauté (nouveau, confirme, déjà pricé), sens attendu, importance (3 change la trajectoire d'une banque centrale ou le régime, 2 surprise ou flux mesurable, 1 contexte), opinion distincte des faits, source. Puis synthèse par zone et par importance |
| B. Régime | Risk-on ou risk-off, sa probabilité, depuis quand, ses témoins (VIX, crédit, actions, conditions financières) sur 1, 5 et 20 jours, et ce qui le ferait basculer. Le régime change le signe et le poids de presque tout le reste |
| C. Circuits | État des cinq circuits et variation de leurs composants sur 1, 5 et 20 jours (tableau ci-dessous). Une divergence entre un actif et ses corrélés s'explique, ou compte CONTRE |
| D. Zones | Pour chaque zone touchée : croissance, inflation, emploi (niveau, direction, surprise, pricing) ; données publiées et réaction mesurée ; données à venir et asymétrie de réaction ; banque centrale et pricing des prochaines réunions ; fiches qualitatives |
| E. Actifs | Moteurs mesurés, carry qualifié (§7), ce qui est pricé, chaîne causale, saisonnalité, catalyseur, scénarios, argument adverse, falsification, expression |
| F. Modèles | Score de l'Edge Finder (dernière version validée) et ses composantes, consensus des zones. Accord, ou désaccord expliqué ; un désaccord inexpliqué compte CONTRE |
| G. Filtres | COT, foule retail, saisonnalité du mois : chacun a sa ligne, avec sa valeur (§10) |
| H. Décision | Tableau POUR / CONTRE final et résultat (§10) |

**Les cinq circuits**

| Circuit | Ce qui le compose | Ce qu'il pousse |
|---|---|---|
| Taux US et dollar | UST 2 et 10 ans, taux réels, pricing Fed, DXY | EUR/USD, USD/JPY, USD/CHF ; or ; valorisation des indices |
| Appétit pour le risque | S&P 500, Nasdaq, VIX, crédit | AUD, NZD, CAD contre JPY et CHF ; crosses de carry ; indices |
| Énergie | WTI, Brent, courbe, stocks | CAD ; EUR et JPY (termes de l'échange) ; inflation anticipée, donc taux |
| Métaux et Chine | cuivre, minerai de fer, CNH, données chinoises | AUD, NZD ; indices cycliques ; or |
| Liquidité | bilans des banques centrales, conditions financières, liquidité en dollar | indices, crypto, actifs à bêta |

**Facteurs minimaux par classe d'actifs**

| Classe | À examiner au minimum |
|---|---|
| FX | carry et spread 2 ans, fonctions de réaction, croissance et inflation relatives, termes de l'échange, régime, positionnement, flux, valorisation |
| Pétrole | offre (OPEP+, production US, stocks), courbe à terme, demande, dollar, risque géopolitique chiffré en volumes |
| Or et argent | taux réels US, dollar, achats des banques centrales, flux des ETF, régime ; cycle industriel pour l'argent |
| Indices | taux réels et valorisation, révisions de bénéfices, conditions financières, concentration sectorielle, devise, régime de volatilité |
| Taux et obligations | trajectoire pricée de la banque centrale, prime de terme, offre (adjudications), inflation anticipée, régime |
| Crypto | liquidité en dollar, flux des ETF, régime de risque, positionnement (financement des perpétuels) **(proposition)** |

## 7. Le carry : un facteur principal, conditionné

Le carry entre dans toute analyse de paire, à condition d'être qualifié par cinq questions : son niveau rapporté à la
volatilité ; le sens de variation du différentiel et ce qui est pricé ; le régime (il porte en risk-on, se débouche en
risk-off) ; le positionnement (encombré ou non) ; la corrélation encore présente entre la paire et le spread sur trois
mois. Il est une ligne POUR de poids 3 quand les cinq conditions sont réunies, de poids 1 s'il en manque une, et
CONTRE si le régime bascule en risk-off ou si le positionnement est saturé.

## 8. La rédaction : une note de recherche, pas un relevé

Le lecteur dispose de cinq minutes ; il cherche ce qui change, pourquoi, et ce que nous en faisons.

- **T-15. Interpréter et scénariser chaque chiffre.** Trois questions d'analyse puis deux scénarios : qu'est-ce qui était attendu ? que révèle l'écart ou la sous-composante au-delà de la ligne principale ? qu'en a fait le marché, et a-t-il raison ? Chaque thème majeur formule ensuite un **scénario central (baseline)** et un **scénario alternatif (« si… alors… »)** avec son déclencheur et l'actif qui réagirait en premier. Prohiber le style télégraphique et les parenthèses statistiques empilées : limiter chaque phrase à un ou deux chiffres clés fondus dans la syntaxe ; les séries secondaires, consensus et contrôles techniques vont dans les tableaux et annexes. Un chiffre qui ne nourrit ni le mécanisme ni un scénario sort du corps du texte.
- **T-16. Un pricing se lit comme une asymétrie** : le chemin de taux qu'il dessine, ce qui le ferait bouger, le sens
  du risque. **Un discours** se lit comme un changement de fonction de réaction (seuil, horizon, mot nouveau ou
  abandonné), avec le poids de l'orateur et ce que le marché en a retenu. **Une donnée** se rapporte au bruit habituel
  de sa série et à la banque centrale.
- **T-17. Construction et patte institutionnelle (référence ING Think *FX Daily* / *Rates Spark*).** Un titre de section est une affirmation ; seule exception, le titre fixe « Idées clés et thèses émergentes » (§12.1), dont la première phrase est alors affirmative. La section 1 s'ouvre par un **chapeau exécutif de trois phrases** posant le fil conducteur, le scénario central et l'asymétrie maîtresse. Chaque grand thème suit une progression intellectuelle en quatre temps : moteur du prix → lecture critique au-delà du titre → déjà pricé et scénario central du desk → scénario alternatif (« si… alors… ») et véhicule ou niveau d'expression le plus propre. Un paragraphe porte une idée : la première phrase la dit, la dernière en tire la conséquence pour un actif. Des connecteurs causaux, jamais des faits juxtaposés. Les liens entre zones et classes d'actifs sont écrits et le circuit est nommé. Pas de puces dans l'analyse ; elles sont réservées à l'agenda, aux points de suivi et aux annexes. Un tableau du corps répond à une question, au plus 8 lignes et 5 colonnes, et le paragraphe suivant dit ce qu'il faut y lire ; les tableaux des annexes n'ont pas de limite. Quand une section traite plusieurs zones, chaque zone a sa sous-partie, et la règle d'une idée par paragraphe s'applique dans chacune.
- **T-18. Prudence.** Une causalité non démontrée s'écrit « coïncide avec ». Aucune intention prêtée à une banque
  centrale sans citation. Les opinions sont attribuées dans la phrase et séparées des faits.
- **T-19. Ton.** Français clair, première personne du pluriel, le mécanisme avant l'adjectif. Prose fluide de salle de marché assumant une lecture tranchée et hiérarchisant explicitement ce qui compte de ce qui reste secondaire. Pas de tiret long, pas d'empilement de données entre parenthèses (`(consensus X, préc. Y, révisé Z)`), pas de formule creuse, pas de triplet d'adjectifs, pas de conclusion qui répète l'introduction. Termes de marché anglais admis quand ils sont l'usage.
- **T-20. Sources.** Daily et weekly : pas de renvoi dans le texte, attribution dans la phrase quand elle compte,
  liste datée à la fin. Thèses : renvois numérotés, car ce sont des documents de décision audités ligne à ligne. Les
  réserves sur les données vont en annexe, une ligne chacune. Un chiffre servi sans date par une source (le Hub par
  exemple) est daté du jour où nous l'avons relevé, et l'annexe le dit (P1).

## 9. Défauts qui font rejeter une analyse

| Défaut | Pourquoi |
|---|---|
| Empilement de faits puis « donc achat » | aucun lien entre les faits et le prix |
| Carry sans ses conditions (§7) | un fait connu de tous |
| Niveaux sans variation | ni direction, ni surprise, ni pricing |
| Titre pris pour l'article | le texte n'a pas été lu |
| Corrélé ignoré, régime oublié | le régime change le signe du carry ; une divergence se traite |
| Récit après coup | expliquer le passé ne prédit rien |
| Opinion comme preuve | une opinion situe le consensus |
| Score de modèle comme mécanisme | le score désigne et confirme, il ne justifie pas |
| Risques génériques (« géopolitique ») | chaque ligne CONTRE est précise, pesée, sourcée |
| Probabilités décoratives | une probabilité s'ancre au pricing et l'écart se justifie |
| Revirement sans fait nouveau, amnésie | la décision précédente tient sans fait nouveau daté ; chaque point de suivi est revu |
| Chiffre sans source ni date | « indisponible », jamais de mémoire |

# Partie B. Des notes aux thèses

Trois étages, qui ne se sautent jamais : le daily et le weekly repèrent des écarts ; la thèse macro les formule et
les suit ; la thèse par instrument décide. Seule une thèse par instrument peut conduire à un trade.

## 10. La thèse par instrument

### 10.1 Gabarit

Chaque section commence par sa réponse en une phrase : 0. depuis la dernière analyse (§13) ; 1. verdict ; 2. régime ;
3. circuits ; 4. rapport par zone ; 5. rapport par actif ; 6. scénarios ; 7. meilleur argument adverse ;
8. alignement avec les modèles ; 9. filtres ; 10. falsification ; 11. tableau POUR / CONTRE et résultat ;
12. sources ; 13. points de suivi (trois à six, avec seuil et échéance). Une thèse qui exprime une thèse macro le dit
et reprend la macro comme moteur sans la refaire.

### 10.2 Tableau POUR / CONTRE final

Chaque ligne est une raison de prendre ou de ne pas prendre, tirée d'une section de l'analyse, avec sa source :
sens (POUR ou CONTRE), catégorie, poids (1 secondaire, 2 important, 3 moteur dominant), déjà pricé (non : compte
plein ; partiel : moitié ; oui : ne compte pas), horizon.

- **T-21. Filtres sans veto** (décision du 5 décembre 2026). COT, foule retail et saisonnalité deviennent des preuves
  pondérées. **(proposition)** Un filtre déclenché est une ligne CONTRE de poids 2 pour le COT (composante COT de
  l'Edge Finder à −1 ou moins dans le sens du trade) et pour la foule (70 % ou plus dans notre sens), de poids 1 pour
  la saisonnalité (|t| d'au moins 1,5 contre le sens). Un filtre sans donnée est signalé et ne compte pas.
- **T-22. Résultat.**
  - **NE PAS PRENDRE** si le solde est négatif ou nul ;
  - **PRENDRE** si le solde est d'au moins 3 et, là où l'Edge Finder publie un score pour l'instrument, si ce score va
    dans le sens du trade et atteint le seuil (T-24) ;
  - **ATTENDRE** sinon, avec la condition précise qui ferait passer à PRENDRE ;
  - **PAS DE THÈSE** si aucun écart avec le pricing n'a été trouvé.
- **T-23.** Le résultat donne aussi le sens, la conviction (faible, moyenne, forte selon le solde) et la phrase
  falsifiable. Le solde est un garde-fou, pas un oracle : un solde obtenu avec des lignes faibles et nombreuses est
  signalé par le contradicteur.

### 10.3 Le rôle des modèles

- **T-24.** Là où l'Edge Finder publie un score pour l'instrument, il désigne les candidats et doit confirmer le sens
  pour PRENDRE. Le seuil |score| ≥ 5 est **provisoire** : l'étude du 5 décembre 2026 (journal des signaux de la
  version 3.0, du 15 juin au 25 novembre, `etude_seuil_edge_finder.md`) ne trouve **aucun seuil significatif** ; la
  réussite à 5 jours reste entre 52 et 59 % quel que soit le score, et la période pèse plus que le seuil. Le seuil se
  réexamine chaque trimestre avec le même script, et se juge à 52 semaines selon le protocole pré-enregistré du Hub ;
  toute repondération du modèle remet le compteur à zéro. **(à fixer)** Tant que la preuve manque, l'étude propose de
  traiter l'amplitude du score comme une preuve pondérée plutôt que comme un blocage ; le sens du score reste exigé.
- **T-25.** Là où aucun score n'existe (une partie des taux, des matières premières et la crypto, à vérifier dans le
  Hub), les modèles sont une preuve parmi d'autres, sans droit de blocage.

## 11. Le contradicteur

- **T-26.** L'analyse se fait en deux rôles séparés : l'analyste suit le circuit et le gabarit ; le contradicteur,
  un autre modèle, reçoit l'analyse sans le raisonnement interne de l'analyste. Il note chaque critère avec une
  phrase de justification, écrit sa propre thèse adverse, vérifie chaque chiffre contre sa source et la lecture du
  texte intégral, vérifie le tableau final, et rend un verdict : acceptée, à reprendre (une seule fois), rejetée.
  Après deux échecs, pas de thèse ce jour-là.
- **T-27. Grille sur 100** : écart avec le pricing nommé et chiffré (15) ; chaîne causale jusqu'au prix (15) ;
  régime et circuits (10) ; rapports par zone et par actif (15) ; meilleur argument adverse (10) ; catalyseur,
  scénarios, falsification (10) ; tableau et filtres (10) ; sources (10) ; continuité avec les analyses précédentes
  (5).
- **T-28. Seuil : 70** (décision du 5 décembre 2026). 70 ou plus : acceptée ; 55 à 69 : à reprendre ; sous 55, ou 0
  sur l'un des deux premiers critères : rejetée **(proposition pour les deux seuils bas)**. Aucune thèse sous 70
  n'entre au desk. Cette grille et ce seuil s'appliquent aux thèses (macro et par instrument) ; le daily et le weekly
  relèvent de la relecture éditoriale (T-31 bis), et leur note sur 100 est indicative. Le contradicteur note la
  version finale.

## 12. Le daily et le weekly

Deux notes générales, sans instrument. Elles disent ce qui s'est passé, ce qui est pricé, ce que cela fait à nos
thèses, et elles font émerger les idées. La date d'une note est celle de son enregistrement ; sa première ligne dit
la séance ou la semaine couverte. Le corps commence par la section 0 (T-38) ; les limites de mots comptent la section
0 et le corps, pas les annexes ni les tableaux.

- **T-29. Le daily** (jours ouvrés, avant 8 h à Paris quand c'est possible ; 900 à 1 500 mots) :
  1. l'essentiel : la lecture du jour, ce qui a changé depuis hier, ce qui tient ou tombe du daily précédent ;
  2. ce qui a changé et pourquoi : deux à quatre thèmes classés par importance, chacun interprété (T-15) ;
  3. ce que le marché price : prochaines réunions, variation sur 1 et 7 jours, écart avec les données, asymétrie ;
  4. régime et transmission ;
  5. nos positions : chaque thèse macro ouverte, puis chaque thèse par instrument ;
  6. les deux prochaines séances : agenda (heures en UTC), et ce qu'une surprise changerait ;
  7. **idées clés et thèses émergentes** (§12.1).
- **T-30. Le weekly** (samedi, dimanche ou lundi matin ; 1 800 à 3 000 mots ; il couvre la semaine du lundi au
  vendredi ; un seul par semaine, une nouvelle version remplace la précédente) : la semaine en une page ; le récit
  de la semaine en trois à cinq thèmes ; banques centrales et pricing, début et fin de semaine ; un paragraphe par
  zone qui a compté ; les marchés ; le positionnement ; nos thèses revues ; la semaine qui vient ; **idées clés et
  thèses émergentes** (§12.1).
- **T-31. Annexes** du daily et du weekly : suivi (chaque point ouvert revu avec une valeur datée, points échus
  tranchés, nouveaux points), réserves sur les données, sources datées.
- **T-31 bis. Relecture éditoriale.** Avant l'envoi, le contradicteur relit le daily ou le weekly contre **douze points** ;
  un manquement fait réécrire le passage, une seule fois ; la note est alors publiée et les manquements restants sont
  listés en annexe. Verdicts : acceptée, à reprendre, rejetée. Les douze points : (1) un chiffre sans interprétation (T-15) ; (2) une probabilité sans ce
  qu'elle implique ni son asymétrie (T-16) ; (3) un discours résumé au lieu d'être lu comme un changement de fonction de
  réaction (T-16) ; (4) deux faits juxtaposés sans lien causal (T-17) ; (5) une liste à puces ou à tête en gras dans l'analyse
  (T-17) ; (6) un renvoi numéroté dans le texte ou un chiffre introuvable dans les sources (T-20) ; (7) une réserve sur les
  données dans le corps du texte (T-20) ; (8) un titre de section qui n'est pas une affirmation (T-17) ; (9) un tic de
  rédaction automatique ou un tiret long (T-19) ; (10) la section « Idées clés et thèses émergentes » manque ou se réduit
  à une liste (§12.1) ; (11) style télégraphique ou parenthèses statistiques empilées dépassant deux chiffres non fondus dans la phrase (T-15, T-19) ; (12) constat descriptif sans scénario central (baseline), scénario alternatif (« si… alors… ») ni véhicule ou niveau privilégié (T-15, T-17).

### 12.1 Idées clés et thèses émergentes

Section obligatoire, la dernière du corps de la note (décision du 5 décembre 2026). Elle répond au défaut constaté :
des informations posées les unes à la suite des autres, sans idée qui en sorte. Elle contient, en prose :

- **les deux ou trois idées clés** de la période, chacune en une phrase affirmative suivie de ce qu'elle implique
  pour le pricing ;
- **les signaux faibles** : un fait peu commenté (une révision, une composante, une phrase d'un discours, un flux
  inhabituel) qui pourrait compter, avec ce qu'il faudrait observer pour le confirmer ;
- **l'évolution des thèses** : celles qui se renforcent, celles qui s'affaiblissent, et pourquoi ;
- **les thèses candidates** : chaque écart repéré, formulé en question fermée et datée qui nomme son mécanisme ;
  c'est le seul minimum d'une candidate. Elle est ouverte dans la même exécution si elle remplit T-32, au plus deux
  thèses macro ouvertes par jour ; sinon elle reste nommée comme candidate. « Aucune » est une réponse, si elle est
  motivée.

### 12.2 La thèse macro

Elle porte sur un fait macro à venir et sur ce que le marché en price ; elle n'a ni instrument, ni sens, ni niveaux.

- **T-32. Minimum pour ouvrir** : une question fermée et datée qui nomme son mécanisme ; une mesure relevable (source,
  valeur d'entrée, cible pour une convergence) ; une invalidation ; des preuves des deux côtés, datées ; une échéance.
- **T-33. Trois formes** : résolution (l'issue d'un événement daté), convergence (une mesure ira d'une valeur à une
  autre), maintien (un état tiendra jusqu'à l'échéance).
- **T-34. Formulation** : une question, pas une affirmation ; le mécanisme dans la question ; une grandeur et une
  durée ; le taux de base d'abord (combien de fois un favori pricé à ce niveau l'a emporté) ; le risque concentré
  nommé avec sa date. Sans taux de base trouvable, la thèse le dit et sa conviction est plafonnée à « faible ».
- **T-35. Registre des preuves** : il grandit, il n'est jamais réécrit ; la date d'une preuve est celle du fait. Si
  la mesure d'une thèse cesse d'être servie, elle est remplacée par l'équivalent le plus proche, avec une entrée datée
  au registre qui dit pourquoi ; sans équivalent, la thèse est close « non concluante ».
- **T-36. Clôture** : cible atteinte ou événement résolu ; invalidation touchée ; piliers tombés avant
  l'invalidation ; gain restant qui ne paie plus le risque restant ; échéance (prolonger est une décision écrite).
  La note de clôture dit le résultat chiffré, ce qui a fait le travail et ce que le cas apprend.
- **T-37. Expressions** : les instruments (ou classes, comme EUR/XXX) par lesquels la thèse peut s'exprimer sont des
  pistes. Chacun devient une thèse par instrument complète avant tout trade ; le daily en analyse au plus un par jour,
  le weekly au plus deux.

## 13. La mémoire

- **T-38. Section 0 de chaque analyse** : chaque point de suivi ouvert est revu (confirmé, infirmé, en attente,
  caduc) avec le fait daté qui le dit ; ce qui a changé ; la décision précédente tient-elle ?
- **T-39. Cohérence.** Changer de sens ou de décision exige un fait nouveau nommé et daté. Un changement de règle de
  la doctrine n'est pas un fait de marché : il autorise une nouvelle analyse, signalée comme telle, et non un
  revirement. Un point de falsification atteint ferme la thèse, même si le reste lui reste favorable.
- **T-40. Ex ante.** L'analyse part des données, pas d'une thèse existante, et dit aussi quels instruments ne
  présentent aucun écart.
- **T-41. Enregistrement.** Chaque analyse, y compris « pas de thèse », est enregistrée dans la mémoire de
  l'orchestrateur avec sa décision, sa phrase falsifiable, son tableau, ses sources, ses points de suivi et la note du
  contradicteur.

# Partie C. Le trade discrétionnaire

## 14. Paramètres

Le bloc ci-dessous est lu par le Desk de l'orchestrateur ; on le modifie ici, jamais dans le code.

```toml
version = "0.4"
capital_eur = 8200            # capital du compte au départ du plan (2026-11-30)
risque_par_trade_pct = 1.0    # perte maximale d'un trade au stop ; ne monte que par paliers (G-9)
risque_ouvert_max_pct = 3.0
positions_max = 3
score_min = 5                 # provisoire : aucun seuil significatif dans l'étude du 2026-12-05 (T-24)
contradicteur_min = 70        # T-28
veto_catalyseur_h = 2         # pas d'entrée si une publication rouge d'une des devises tombe dans les N h
ecart_entree_max_atr = 1.0    # au-delà, l'analyse est à reprendre
tp1_part_pct = 50
time_stop_j = 20
disjoncteur_dd_pct = 10       # à −N % du capital du plan, taille divisée par 2
arret_dd_pct = 20             # (proposition) à −N %, arrêt et revue écrite
fraicheur_max_h = 26
cot_contre_max = 1.0          # filtres : preuves CONTRE pondérées (T-21), plus de veto
retail_foule_max_pct = 70
saison_t_max = 1.5
```

## 15. Niveaux

- **T-42. Entrée** : décidée au cas par cas et justifiée dans l'analyse (au marché dans une zone, ou ordre limite sur
  un niveau nommé), décision du 5 décembre 2026. Par défaut, sans justification écrite : au marché, dans une zone de
  ± 0,5 ATR(14) autour du cours de l'analyse. Si le cours s'éloigne de plus de `ecart_entree_max_atr` du prix de
  l'analyse, l'analyse est à reprendre.
- **T-43. Stop** : 2,5 ATR(14) contre le sens, ou le niveau de falsification s'il est plus proche et observable sur le
  prix. Cette règle n'a pas encore de preuve empirique : elle est gardée en attendant une étude (point ouvert).
- **T-44. Objectifs** : objectif 2 = le mouvement du scénario central ; objectif 1 = la moitié du chemin, et au moins
  1 R. À l'objectif 1, `tp1_part_pct` est fermé et le stop passe au prix d'entrée.
- **T-45. Taille** : risque en euros ÷ distance au stop, arrondi au lot inférieur.

## 16. Checklist d'exécution

Une case vide, pas de trade :

1. la dernière thèse de l'instrument conclut PRENDRE, notée au moins `contradicteur_min` ;
2. là où l'Edge Finder publie un score, il va dans le sens du trade et atteint `score_min` ;
3. aucune publication rouge d'une des devises dans les `veto_catalyseur_h` heures ;
4. le cours est dans la zone d'entrée de l'analyse ;
5. le risque ouvert, ce trade compris, reste sous `risque_ouvert_max_pct`, et pas plus de `positions_max` positions ;
6. aucune source dont dépend la décision n'est périmée ;
7. aucun seuil de perte de la doctrine générale n'est atteint (§5 de la générale).

## 17. Suivi, sortie, journal

- **T-46.** Revue une fois par jour : le signal va-t-il toujours dans le sens, un catalyseur tombe-t-il dans les
  48 heures ? Le stop ne bouge pas, sauf au prix d'entrée après l'objectif 1.
- **T-47. Sorties** : stop, objectifs, invalidation, inversion du signal, `time_stop_j` atteint.
- **T-48. Journal** : thèse, signal à l'entrée, R obtenu, plan respecté ou non, la leçon en une phrase. Le journal est
  la mesure de l'objectif du compte (30 trades, doctrine générale §3).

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

- **T-61.** Chaque mois, la note du contradicteur, le solde du tableau et la décision sont comparés au mouvement
  obtenu et au R des trades liés. Si la note ne prédit rien, la grille change.
- **T-62.** Chaque trimestre, les probabilités écrites dans les thèses sont notées par le score de Brier (G-15).

## 21. Équipe d'agents spécialisés et routage

- **T-63.** Pour passer de la collecte macro à des positions exécutées sur les comptes de trading et prop firms, le rôle d'Analyste (doctrine générale `§6.1`) se répartit entre les spécialistes définis dans `agents/` (index `agents/README.md`, symlinks `.claude/agents/`), selon le besoin :

| Besoin | Chaîne d'agents à appeler | Règles appliquées |
|---|---|---|
| Collecte fraîcheur, textes intégraux Research, Live | `researcher` | T-11, T-14, Étape A (`§6`) |
| Daily ou Weekly Macro | `researcher` + `central-banks-specialist` + (`commodities-specialist` / `equities-indices-specialist`) → `macro-researcher` → `contradicteur` | T-26, T-29, T-30, T-31 bis |
| Nouvelle thèse macro (`these_macro`) | `central-banks-specialist` ou `commodities-specialist` → `macro-researcher` → `contradicteur` | T-27, T-28 (`>= 70`), T-32 à T-36 |
| Transformer une expression `A_ANALYSER` en trade | Spécialiste d'actif (`fx-rates-specialist` / `commodities-specialist` / `equities-indices-specialist`) → `technical-execution-strategist` → `risk-portfolio-analyst` → `contradicteur` | T-21, T-27, T-28 (`>= 75`), T-37, `§15`–`§16` |
| Revue Edge, alpha decay, OOS vierge, Thanos, Prop Lab | `quant-systematic-analyst` + `risk-portfolio-analyst` | T-52 à T-57 |
| Contrôle FTMO réels (`#510350436`, `#540346868`), FX `8 200 €`, exposition nette | `risk-portfolio-analyst` | G-6 à G-11, T-58 à T-60 |
| Relecture éditoriale et notariale indépendante | `contradicteur` (modèle distinct obligatoire) | T-26, T-27, T-28, T-31 bis |

## Points ouverts

1. Amplitude du score de l'Edge Finder (T-24) : blocage à 5 ou preuve pondérée, l'étude ne tranchant pas.
2. Poids des filtres déclenchés (T-21) et seuils bas de la grille (T-28).
3. Preuve empirique de la règle de stop (T-43) : étude à décider.
4. Arrêt complet du compte FX (`arret_dd_pct`) et marges internes des comptes prop firm (T-58).
5. Couverture réelle de l'Edge Finder par classe d'actifs (T-25), à vérifier dans le Hub.
6. Taux de base des thèses macro (T-34) : aucune source n'est encore désignée.

## Historique

| Version | Date | Changement |
|---|---|---|
| 0.4 | 2026-12-07 | Réforme rédactionnelle institutionnelle (T-15, T-17, T-19, T-31 bis à 12 points) inspirée d'ING Think (*FX Daily* / *Rates Spark*) : prose fluide à 1–2 chiffres max par phrase, zéro empilement entre parenthèses, progression en 4 temps et scénarios baseline/alternatif obligatoires |
| 0.3 | 2026-12-07 | Ajout de `§21` (T-63) : intégration de l'équipe des 10 agents spécialisés (`agents/`) et routage complet du Daily/Weekly jusqu'à l'exécution et au contrôle de risque prop firm |
| 0.2 | 2026-12-05 | Test sur le daily du 4 décembre et le weekly S49 : hiérarchie T-28 et T-31 bis, dix points de relecture, titre fixe de §12.1, limites de mots et tableaux d'annexe, taux de base absent, minimum d'une candidate, mesure disparue, changement de règle, chiffres non datés, sous-partie par zone, fenêtre et unicité du weekly, deux prochaines séances, au plus deux thèses par jour ; Desk aligné (filtres sans veto, seuil 70) |
| 0.1 | 2026-12-05 | Fusion de la doctrine d'analyse macro (v0.8), du plan de trading (v0.3), du guide de lecture et des consignes du Hub ; décisions du questionnaire (contradicteur à 70, filtres sans veto, entrée au cas par cas, section « Idées clés et thèses émergentes », systématique et prop firm intégrés) |
