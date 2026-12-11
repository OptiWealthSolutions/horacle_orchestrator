# Comment faire émerger une thèse : notes de recherche

Notes de travail du 11 décembre 2026, à reprendre ensemble. Ce n'est pas une doctrine : rien ici n'est en vigueur.
Sources en fin de fichier. Hawkline n'a été lu que sur ses pages publiques (track record, documentation, `llms.txt`),
jamais par son API.

## 1. Pourquoi nos thèses n'ont rien donné

La sauvegarde `data/backups/theses_supprimees_2026-12-11.json` contient 12 thèses écrites du 30 novembre au 7 décembre.

| Constat | Chiffre | Effet |
|---|---|---|
| Aucune n'a été prise | 6 « ne pas prendre » ou « pas de thèse », 6 « ouverte, conviction faible » | aucun trade, donc rien à apprendre |
| Aucune n'avait de niveaux | `levels` vide sur les 12 | impossible de juger une thèse de l'entrée à la clôture |
| Une seule idée, réécrite sept fois | BCE mars 2027 : ouverture, 5 revues, 2 expressions (EURGBP, EURUSD) | l'effort est allé dans la relecture, pas dans de nouvelles idées |
| Le processus était fait pour dire non | note sur 100, veto COT, veto saisonnier, score Edge Finder, contradicteur | chaque couche pouvait bloquer ; aucune ne disait combien on pouvait gagner |
| Dépendance à une seule série | « Polymarket mars n'est plus servi par le Hub » revient dans 3 revues | la thèse s'arrêtait quand la donnée manquait |

L'idée de départ était pourtant juste. La thèse BCE pariait que la probabilité Polymarket d'une hausse en mars,
54,5 % le 1er décembre, retomberait sous 40 %. Le 7 décembre, elle était à 39,5 % : la cible était atteinte en six
jours. Pris sur Polymarket, un « non » à 45,5 % aurait rapporté environ 15 points. Ce n'est pas l'analyse qui a
échoué, c'est le format : pas de position, pas de niveau, pas de règle de sortie.

## 2. Hawkline : ce que montre le registre public

### 2.1 Les chiffres

29 thèses closes (76 % gagnées, intervalle de confiance 58 à 88 %) : 17 trades (71 %, mouvement médian +0,80 %) et
12 marchés Polymarket (83 %, mouvement médian +17,7 points). Chaque thèse est comparée aux « pairs » : les mouvements
d'instruments comparables sur la même durée. Médiane : 85e centile ; au hasard, on serait au 50e.

### 2.2 Les trades, relevés sur les cartes publiques

| Actif | Sens | Cible | Invalidation | Rapport cible / risque | Tenue | Issue | Moteur nommé dans la note de clôture |
|---|---|---|---|---|---|---|---|
| Or | long | +1,8 % | purge à −4,5 % | 0,4 | 2 j | gagnée | purge des ventes forcées |
| USD/CHF | long | +0,6 % | sous la moyenne 50 j | ~1 | 6 j | gagnée | écart de taux Fed / BNS |
| USD/CAD | short | −0,8 % | +0,8 % (clôture) | 1,0 | 7 j | gagnée | écart de taux, BoC repricée |
| GBP/NZD | short | −1,0 % | +0,9 % (record) | 1,1 | 21 j | perdue (horizon) | RBNZ, horizon écoulé |
| Nasdaq 100 | short | −2,0 % | n/d | n/d | < 1 j | gagnée | momentum de liquidation |
| NZD/JPY | long | +1,0 % | −1,0 % (bas du range) | 1,0 | 2 j | perdue | positionnement seul, yen refuge |
| USD/CHF | long | +0,75 % | clôture < 0,8150 | ~1 | 8 j | gagnée | écart de taux, CPI |
| GBP/USD | long | +0,75 % | clôture < 1,3180 | ~1,4 | 10 j | gagnée | divergence BoE / Fed |
| EUR/USD | short | −1,2 % | +0,6 % | 2,1 | 11 j | gagnée | saisonnalité, Fed hawkish |
| EUR/CHF | long | +1,2 % | −0,6 % | 1,9 | 23 j | perdue | positionnement seul, risque France |
| Or | short | −3,0 % | +1,7 % | 1,8 | 7 j | gagnée | long encombré, Fed repricée |
| USD/JPY | short | −1,2 % | +1,4 % | 0,8 | 16 j | gagnée | plafond d'intervention |
| Argent | short | −6,0 % | n/d | n/d | 8 j | perdue (sortie anticipée) | prémisses retirées |
| EUR/AUD | long | n/d | −0,55 % | n/d | 7 j | perdue | cassure de la base |
| USD/CAD | long | +1,8 % | n/d | n/d | 9 j | gagnée | brut et écart de taux |
| AUD/USD | short | −1,5 % | +1,2 % | 1,2 | 17 j | gagnée | long au 98e centile qui se déboucle |
| WTI | short | −3,0 % | n/d | n/d | < 1 j | gagnée | prime géopolitique qui se dégonfle |

Ce qui ressort :

- **Petites cibles, horizon court.** 0,6 à 1,8 % sur les changes, 2 à 3 % sur l'or, les indices et le pétrole ; trois
  semaines annoncées, tenue médiane d'environ 8 jours. La cible vaut à peu près une à deux semaines de volatilité
  normale de l'actif : un mouvement ordinaire, pas un pari sur un retournement de régime.
- **Rapport cible / risque proche de 1.** L'invalidation est un niveau de clôture qui a un sens (base d'un range,
  record de clôture, moyenne 50 jours, plus bas d'une purge) et elle se trouve à peu près aussi loin que la cible. Le
  gain vient du taux de réussite, pas de l'asymétrie.
- **Le positionnement sert de carburant, la politique monétaire de moteur.** Les gagnantes en changes nomment presque
  toutes l'écart de taux comme ce qui « a fait le travail ». Une USD/CHF a même gagné alors que les spéculateurs
  allaient contre elle. Les perdantes NZD/JPY et EUR/CHF reposaient sur le positionnement seul et ont cédé sur un
  flux refuge.
- **Le prix d'entrée est celui de la publication.** La thèse est datée par le cours du marché le jour où elle paraît,
  ce qui permet de la juger honnêtement.
- **Quatre façons de clore** : cible touchée ; clôture au-delà de l'invalidation ; horizon écoulé ; sortie anticipée
  quand les prémisses ont disparu ou qu'un risque d'événement arrive sur une position déjà en perte.

### 2.3 Les thèses Polymarket

Deux familles :

- **Statu quo des banques centrales** acheté vers 80 % (BNS, BoC) : petit gain si la décision tombe comme prévu.
  Une perdante : clôturée avant le chiffre d'inflation qu'elle avait elle-même désigné comme son risque principal.
- **Questions géopolitiques peu probables vendues** (« non » sur un oui coté 16 à 49 %) : accord nucléaire, fin du
  blocus, désarmement, accord sur Ormuz, départ d'un ministre. L'argument central est souvent le **texte des
  critères de résolution**, qui exclut un accord « en cours de discussion » ou un cadre « par étapes ».
- Une **juste valeur** est donnée en points (22 %, 11 %). On sort quand le prix la dépasse, ou on reste si la
  rupture paraît structurelle.

Les études sur Polymarket trouvent que les issues peu probables y sont plutôt surpayées, avec des écarts selon le
domaine (politique, sport, météo) ; une analyse indépendante ne trouve pas ce biais. Pour nous, cela se mesure
avant de s'y fier.

### 2.4 La fabrique : ce que dit la documentation pour agents

La documentation publique décrit le parcours qu'un agent suit pour écrire une thèse « comme le desk ». Elle chiffre
ce parcours à 40 à 55 crédits, à 0 à 5 crédits par appel, soit une quinzaine à une vingtaine d'appels. Les étapes :

1. **S'orienter** : brief du jour, puis les mouvements inhabituels, les publications à venir, les repricings des
   marchés de prédiction et les anomalies du monde.
2. **Lire le marché** : niveau, rareté des derniers mouvements, tendance, positionnement, agenda, foule, news.
3. **Expliquer le mouvement** : pour chaque mouvement inhabituel, ce qui est tombé autour (publication et surprise,
   dépêche, repricing, anomalie, dollar). Ce sont des candidats, jamais des causes affirmées.
4. **Vérifier les catalyseurs** : agenda, surprise habituelle d'une publication et réaction de chaque marché par σ
   de surprise, chemin d'une banque centrale vu par les futures et par Polymarket, et l'écart entre les deux.
5. **Compter les taux de base** : depuis l'état actuel de l'actif, combien de fois il a d'abord touché +X % ou −X %
   ; après chaque événement comparable, ce qu'a fait l'actif ; combien de questions cotées à ce prix se sont résolues
   oui. Leur phrase : « A thesis without a base rate is an opinion. »
6. **Chercher les désaccords** : deux lectures qui d'habitude vont ensemble et qui divergent (futures et foule,
   foule et prix, spéculateurs et prix, données et devise).
7. **Mesurer l'encombrement** : position des spéculateurs sur trois ans, et ce qui a suivi les extrêmes passés.
8. **Regarder le monde** : anomalies (militaire, maritime, cyber), pays, news.
9. **Écrire** : l'affirmation, les preuves pour et contre avec leurs identifiants, les taux de base, l'invalidation,
   ce qu'il faut surveiller.

### 2.5 Ma lecture : comment l'idée et les chiffres naissent

Hypothèse de travail, à confronter à ce que tu sais du fonctionnement de ton ami.

- **L'idée naît d'une rareté**, pas d'une opinion : un positionnement à un extrême, un actif loin de sa moyenne
  après une purge, un repricing de banque centrale, une fenêtre saisonnière qui s'ouvre, une prime géopolitique,
  une question Polymarket mal cotée. Une thèse en empile en général deux : un carburant (positionnement, excès de
  prix) et un moteur (écart de taux, catalyseur daté).
- **La forme est fixe** : « L'actif va-t-il faire environ N % sur H, alors que [carburant] et [moteur] ? ». Une
  phrase qui contient l'actif, le sens, l'ampleur, l'horizon et le mécanisme.
- **Les chiffres viennent du taux de base, pas de l'intuition.** La cible et l'invalidation sont choisies pour que,
  depuis l'état actuel, l'actif ait historiquement touché la cible avant l'invalidation assez souvent. Avec un
  rapport proche de 1 et 71 % de réussite, c'est cohérent : on vise un mouvement ordinaire dans un contexte où il
  arrive souvent.
- **Les preuves ne votent pas.** Plusieurs thèses gagnantes ont été ouvertes avec plus d'éléments contre que pour
  (7+ / 9−, 7+ / 11−). Le décompte informe, le taux de base décide.
- **La couche humaine choisit et calibre** : quelles raretés méritent une thèse, à quel niveau placer
  l'invalidation, quand sortir avant la cible. Les notes de clôture sont très régulières (quoi a fait le travail,
  pire point face à l'invalidation, ce qui a suivi) : elles ressemblent à un gabarit rempli par un LLM et relu.
- **Le registre est public et noté sans complaisance** : entrée et clôture figées, intervalle de confiance, rang
  face aux pairs. C'est ce qui permet de savoir si la méthode marche.

## 3. Les fonds macro : ce qui revient

- **Ce qui est déjà dans le prix.** Bridgewater traite le prix comme une prévision : il en déduit le chemin que le
  marché suppose (inflation, taux, bénéfices), le compare à l'histoire (« ce chemin n'arrive qu'en récession ») et
  ne prend position que sur l'écart. Une thèse dit ce qui est pricé, puis en quoi on diffère.
- **Le scénario est une probabilité.** Un prix agrège des scénarios pondérés (The Macro Compass). Un directeur de
  la gestion taux résume sa question : est-ce déjà pricé ? Polymarket et les futures de taux nous donnent ces
  probabilités en clair.
- **Le catalyseur fait le timing.** Le macro gagne quand un catalyseur force le marché à bouger (Graham Capital).
  Druckenmiller sépare la liquidité, qui donne le moment, de la valorisation, qui donne l'ampleur, et regarde où sera
  le monde dans 18 mois plutôt qu'aujourd'hui.
- **L'invalidation protège de l'erreur, pas du bruit.** Un stop sert à reconnaître qu'on s'est trompé ; il se place
  là où l'argument ne tient plus.
- **L'expression la plus propre.** Un fonds choisit l'instrument qui isole le moteur. USD/CHF pour un écart Fed / BNS
  plutôt que l'indice dollar ; une paire croisée pour neutraliser le dollar.
- **La taille suit la conviction mesurée.** Peu de paris, gros quand l'asymétrie est nette ; le reste du temps,
  rien. Pour un compte prop firm, avec un drawdown journalier serré, le modèle Hawkline (rapport ~1, réussite
  élevée, tenue courte) colle mieux que des paris convexes rares.

Limite : peu de fonds publient leurs fiches de trade. Les lettres publiques (Crescat, Bridgewater) exposent des thèmes
sur plusieurs trimestres, pas des trades de trois semaines. Le format court et noté de Hawkline est plus proche de
notre usage.

## 4. Ce que notre Hub sait déjà faire

| Étape | Dans le Hub | Manque |
|---|---|---|
| S'orienter | Brief du matin (LLM), journal du Brief, World Monitor | rien d'important |
| Rareté des mouvements | journal du Brief (z de mouvement), `micro` | des candidats horodatés autour d'un mouvement |
| Positionnement | `cot` (centiles, variations), `positioning` | ce qui a suivi les extrêmes passés, par contrat |
| Tendance | `trend` (macro, positionnement, risque, flux) | rien |
| Catalyseurs | `macro` (surprise σ, régularité, scénarios), `event_studies`, `surprise_index` | rien d'important |
| Banques centrales | `central_banks`, `polymarket` (paniers de décisions) | l'écart futures / Polymarket comme série |
| Saisonnalité | `seasonality` | une correction pour le nombre de fenêtres testées |
| **Taux de base** | `risk_reward` (MAE / MFE), `setup_history` | **la probabilité de toucher la cible avant l'invalidation depuis l'état actuel** : la pièce qui manque |
| Notation | `theses` (cartes, prix d'entrée, trajectoire) | rang face aux pairs, intervalle de confiance |

## 5. Proposition à discuter : une thèse en sept champs

Chaque champ change la décision ; ce qui ne la change pas est retiré.

1. **Question** : une phrase avec l'actif, le sens, l'ampleur en %, l'horizon et le mécanisme.
2. **Déclencheur** : la rareté mesurée qui a fait naître l'idée, prise dans une liste fermée (extrême COT, extrême
   de Tendance, mouvement à plus de 2σ, surprise de plus de 1,5σ, écart de pricing d'une banque centrale, fenêtre
   saisonnière, question Polymarket). Sans déclencheur, pas de thèse.
3. **Pricé contre nous** : ce que le marché suppose (probabilité, chemin de taux, positionnement) et en quoi on
   diffère.
4. **Taux de base** : depuis un état comparable, combien de fois l'actif a touché la cible avant l'invalidation dans
   l'horizon. C'est lui qui fixe cible, invalidation et horizon. Sans taux de base, pas de thèse.
5. **Niveaux** : entrée au prix de la publication, cible, invalidation en clôture, horizon.
6. **Catalyseurs et points à surveiller** : les événements datés de l'horizon et ce qui ferait changer d'avis.
7. **Preuves pour et contre**, liées au Hub. Elles informent ; elles ne votent pas et ne bloquent pas.

Sortie : cible touchée, clôture au-delà de l'invalidation, horizon écoulé, ou prémisse disparue (à écrire). Notation :
de l'entrée à la clôture, rang face aux pairs, taux de réussite et intervalle de confiance.

Ce que j'enlèverais par rapport à l'ancien processus : la note sur 100, les vetos, le score Edge Finder, le
contradicteur bloquant, les revues qui réécrivent la même thèse. Le contradicteur peut rester comme relecture.

Chaîne possible :

1. **Chaque matin**, le Hub dresse la liste des déclencheurs du jour à partir de ses propres mesures, sans LLM.
2. **Un LLM** rédige une thèse candidate pour les deux ou trois meilleurs, en suivant le parcours du §2.4 sur
   nos outils.
3. **Toi**, tu acceptes, corriges ou rejettes.
4. **Le suivi** est automatique ; le LLM écrit la note de clôture.

Polymarket entre dans le même format : la probabilité remplace le prix. La juste valeur vient de deux choses : le
taux de base des questions comparables, et la lecture des critères de résolution. On n'entre que si l'écart avec le
prix est net (par exemple 10 points ou plus).

## 6. Questions pour notre discussion

1. Horizon et taille : on vise le format Hawkline (1 à 3 semaines, cible d'environ une semaine de volatilité,
   rapport ~1) ou des paris plus rares et plus asymétriques ?
2. Le taux de base est la pièce centrale à construire. On le calcule sur quel état ? Je propose de partir de peu de
   variables (centile COT, écart à la moyenne 50 jours, score de Tendance), sinon on retombe dans le sur-ajustement.
3. Combien de thèses par semaine ? Pour qu'un intervalle de confiance se resserre, il en faut une trentaine ;
   à deux ou trois par semaine, c'est un trimestre.
4. Qui décide de la sortie anticipée ? Règle écrite à l'avance, ou jugement humain noté dans le journal ?
5. Polymarket : on commence par observer (thèses sans argent sur 2 ou 3 mois) pour mesurer notre calibration ?
6. Ce que tu sais du fonctionnement de ton ami : quelle part du choix est humaine, et à quelle étape ?

## Sources

Hawkline (pages publiques) :
- [Track record](https://hawklinevision.com/fr/track-record)
- [Méthode du track record](https://hawklinevision.com/fr/docs/track-record)
- [Thèses : le registre du desk](https://hawklinevision.com/fr/docs/theses)
- [Tendance](https://hawklinevision.com/fr/docs/trend), [COT](https://hawklinevision.com/fr/docs/cot), [Saisons](https://hawklinevision.com/fr/docs/seasonality), [Micro](https://hawklinevision.com/fr/docs/micro), [TDI](https://hawklinevision.com/fr/docs/tdi)
- [Scénario : une publication tombe](https://hawklinevision.com/fr/docs/scenarios/release), [Scénario : un marché vient de sauter](https://hawklinevision.com/fr/docs/scenarios/why-it-moved), [Scénario : matinée](https://hawklinevision.com/fr/docs/scenarios/morning)
- [Documentation pour agents (parcours de recherche)](https://hawklinevision.com/en/agents/docs), [llms.txt](https://hawklinevision.com/llms.txt)

Fonds et praticiens :
- Bridgewater, [What's priced in for 2025](https://bridgewater.com/whats-priced-in-for-2025), [Markets continue to discount a soft landing](https://www.bridgewater.com/research-and-insights/markets-continue-to-discount-that-the-fed-will-achieve-a-soft-landing-is-that-likely), [Equity markets aren't pricing the next stage of tightening](https://bridgewater.com/research-and-insights/equity-markets-arent-pricing-in-the-next-stage-of-the-tightening-cycle), [50 years of the Daily Observations](https://www.bridgewater.com/50-years-of-the-bridgewater-daily-observations)
- Graham Capital, [Global Macro Primer](https://www.grahamcapital.com/blog/global-macro-primer)
- The Macro Compass, [It's all about probabilities](https://themacrocompass.substack.com/p/tmc-7-its-all-about-probabilities), [A chat with macro hedge funds](https://themacrocompass.substack.com/p/chat-with-macro-hedge-funds)
- Druckenmiller, [transcript Goldman Sachs](https://www2.goldmansachs.com/intelligence/talks-at-gs/stanley-druckenmiller-f/transcript.pdf), [Do not invest in the present](https://acquirersmultiple.com/?p=32902)
- Crescat Capital, [lettres aux investisseurs](https://www.crescat.net/perspectives/investor-letters/)
- [Global Macro Method, How to develop a trade idea](https://www.globalmacromethod.net/p/how-to-develop-a-trade-idea) (niveau débutant)
- CME, [Utiliser le rapport COT](https://www.cmegroup.com/articles/2026/the-cftc-cot-report-trade-fx-futures-more-effectively.html)

Marchés de prédiction :
- [The Favorite-Longshot Bias in Prediction Markets: Evidence from Polymarket](https://arxiv.org/pdf/2609.12878)
- [Time-Varying Favorite-Longshot Bias in Polymarket Weather Markets](https://arxiv.org/pdf/2610.13593)
- [Kalshi et Polymarket, 292 millions de trades](https://arxiv.org/html/2602.19520v1)
- CEPR, [The economics of Kalshi](https://cepr.org/index.php/voxeu/columns/economics-kalshi-prediction-market)
- LessWrong, [Are Polymarket and Manifold well calibrated?](https://lesswrong.com/posts/pAHpPqXjshrKnduWQ/are-polymarket-and-manifold-well-calibrated-on-non-garbage-2)
