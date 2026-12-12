# Macro analysis : comment le desk écrit une thèse

**En vigueur depuis le 12 décembre 2026** (décision de Léo). C'est la seule méthode d'analyse macro et de rédaction des
thèses de trading, pour tout agent (Claude, Gemini ou autre) et dans tout dépôt. Elle remplace l'ancienne doctrine de
trading et l'ancien `read_me_before_thesis.md` du Hub. Les limites de risque restent dans `docs/DOCTRINE_GENERALE.md` §5.
Exemples : `docs/macroanalysis_exemples.md`. Recherche préalable : `docs/RECHERCHE_THESES.md`.

## 0. L'appliquer aujourd'hui

Une partie des outils décrits plus bas n'existe pas encore dans le Hub. En attendant :

| Prévu | Aujourd'hui |
|---|---|
| Scan des déclencheurs chaque matin (étape 1) | L'agent passe la liste fermée en revue avec les vues du Hub |
| Taux de base servi par le Hub (§5.3) | Scripts `docs/prototypes/base_rate_*.py`, lancés avec le Python du Hub depuis son dossier. Ils couvrent les séances extrêmes et les extensions |
| Taux de base des autres déclencheurs (COT, surprise, repricing, saison) | Non mesuré, ou sur trop peu de cas : le dire. La recherche devient une analyse, pas une thèse |
| Suivi et clôture automatiques (étapes 6 et 7) | L'agent relève le prix et propose la clôture, Léo tranche |

- **Pas de taux de base, pas de thèse** : on garde l'analyse en brouillon. On n'invente jamais le chiffre.
- **Les niveaux servent à juger la thèse**, pas à passer un ordre. La prise de position (ordre, taille, stop réel) reste
  à définir avec Léo.
- **Où écrire** : l'outil MCP `analysis_save` (ou `analysis_to_thesis` depuis une carte causale). L'outil signale les
  champs de la fiche qui manquent.

## 1. Le principe

Une thèse est un pari daté, chiffré et noté. Elle dit quel actif, dans quel sens, de combien, en combien de temps, et
pourquoi maintenant. Elle est jugée de son prix d'entrée à son prix de clôture, et sur rien d'autre.

Trois idées tiennent tout le reste :

1. **Une thèse naît d'une rareté mesurée**, pas d'une opinion. Le Hub dit ce qui sort de l'ordinaire ; on n'écrit que
   sur cela.
2. **Les chiffres viennent du taux de base.** La cible, l'invalidation et l'horizon sont choisis là où, depuis une
   situation comparable, l'actif les a souvent atteints. Sans taux de base, pas de thèse.
3. **Tout est noté en public, pertes comprises.** C'est le registre qui dira si la méthode marche, pas la qualité
   du texte.

## 2. Les piliers : ce que chaque vue du Hub apporte

Chaque pilier répond à une question et joue un rôle précis dans la thèse. Un pilier qui n'a pas de rôle n'est pas lu.

| Pilier (vue du Hub) | Question | Rôle dans la thèse |
|---|---|---|
| Brief du matin | Qu'est-ce qui compte aujourd'hui ? | point de départ du scan |
| World Monitor | Où dans le monde quelque chose sort de l'ordinaire ? | déclencheur géopolitique, risque |
| Graphique et journal du Brief | Quel mouvement est inhabituel, et qu'est-ce qui est tombé avec ? | déclencheur (séance à 3σ ou plus), explication |
| Macro (calendrier, surprise σ) | Qu'attend le marché, et que fait une surprise ? | catalyseur daté, moteur |
| Banques centrales et Polymarket | Quel chemin de taux est pricé, et la foule le price-t-elle pareil ? | moteur (écart de politique monétaire), ce qui est pricé |
| COT | Les spéculateurs sont-ils à un extrême, et qu'a-t-il suivi ? | carburant (débouclage possible) |
| Tendance | De quel côté penche l'actif, et ses quatre angles sont-ils d'accord ? | contexte, sens à ne pas combattre sans raison |
| Micro | L'actif est-il plus agité que d'habitude, et qui bouge avec lui ? | taille des niveaux, choix de l'expression |
| Saisons | Une fenêtre de calendrier s'ouvre-t-elle, et résiste-t-elle au hasard ? | déclencheur secondaire, jamais seul |
| FX | Quelle devise est forte ou faible ? | choix de la paire qui isole le moteur |
| News | Que dit-on, et qui d'autre le reprend ? | preuves, points à surveiller |
| **Taux de base** (à construire, §5) | Depuis une situation comparable, combien de fois cela a-t-il marché ? | **fixe cible, invalidation et horizon** |

Ce que montre le registre de Hawkline, et que l'on retient : **le positionnement est un carburant, la politique
monétaire est le moteur.** Une thèse de changes solide a les deux. Le positionnement seul a perdu deux fois sur deux
dans leurs pertes.

## 3. Le cycle d'une thèse

### Étape 1 : repérer (automatique, chaque matin)

Le Hub dresse la liste des déclencheurs du jour, sans LLM. La liste des déclencheurs est fermée :

| Déclencheur | Mesure | Source |
|---|---|---|
| Mouvement inhabituel | séance à 3σ ou plus (§5.2), ou mouvement intraday entouré | `bars`, journal du Brief |
| Extension | clôture à plus de 3 ATR de la moyenne 50 jours (premier jour) | `bars` |
| Extrême de positionnement | net long au 90e centile ou au 10e sur 3 ans, ou bascule | `cot` |
| Surprise macro | publication à 1,5σ ou plus | `macro` |
| Repricing de banque centrale | probabilité d'une décision qui bouge de 10 points ou plus en une semaine | Polymarket, `central_banks` |
| Divergence | deux lectures qui d'habitude vont ensemble et qui se séparent (foule contre futures, données contre devise, spéculateurs contre prix) | à construire |
| Tendance | quadrant qui bascule, ou quatre angles d'accord | `trend` |
| Fenêtre saisonnière | fenêtre qui s'ouvre et bat le hasard | `seasonality` |
| Question Polymarket | écart d'au moins 10 points entre le prix et notre juste valeur | Polymarket |

Une séance entre 2,5 et 3σ est une alerte à surveiller : elle n'ouvre pas de thèse à elle seule.

Pour chaque déclencheur actif, le Hub calcule le taux de base (§5) et classe les candidats.

### Étape 2 : choisir

On retient deux ou trois candidats au plus, selon trois critères :

- un taux de base au-dessus du taux brut, avec assez de cas ;
- un moteur identifiable (écart de taux, catalyseur daté) en plus du déclencheur ;
- pas le même moteur qu'une thèse déjà ouverte : deux thèses sur la même divergence Fed font un seul pari.

### Étape 3 : instruire (LLM, sur les outils du Hub)

Parcours fixe, une quinzaine d'appels :

1. **S'orienter** : brief, mouvements inhabituels, agenda, repricings, World Monitor.
2. **Lire l'actif** : niveau, tendance et ses angles, volatilité, positionnement.
3. **Expliquer le dernier mouvement** : ce qui est tombé autour, présenté comme candidats et non comme causes.
4. **Catalyseurs** : agenda de l'horizon, surprise habituelle et réaction par σ, chemin de taux pricé.
5. **Taux de base** : pour le déclencheur, le sens et deux ou trois jeux de niveaux.
6. **Désaccords** : ce qui contredit la thèse dans le Hub.
7. **Encombrement** : COT et ce qui a suivi les extrêmes.
8. **Écrire** la fiche (§4).

### Étape 4 : écrire

La thèse tient en sept champs (§4). Le LLM rédige, Léo relit.

### Étape 5 : décider (Léo)

Trois réponses possibles : ouvrir, corriger puis ouvrir, rejeter. Un rejet est noté avec sa raison en une ligne. Il
n'y a ni note sur 100, ni veto automatique, ni relecture qui réécrit la thèse. Seules restent bloquantes les limites
de risque du compte (doctrine générale §5).

### Étape 6 : suivre (automatique)

Le prix ou la probabilité est relevé chaque heure. Le journal ne reçoit une entrée que si un fait nouveau touche un
pilier de la thèse : publication, décision, rapport COT, cassure. Une thèse ouverte ne se réécrit pas. Si l'argument
change, on clôt et on en ouvre une autre.

### Étape 7 : clore

Quatre sorties, décidées à l'avance :

| Sortie | Quand | Verdict |
|---|---|---|
| Cible | le prix touche la cible | selon le prix de clôture |
| Invalidation | une clôture au-delà du niveau d'invalidation | selon le prix de clôture |
| Horizon | l'horizon est écoulé | selon le prix de clôture |
| Prémisse retirée | le moteur ou le carburant a disparu (exemple : le rapport COT montre le débouclage déjà fait), ou un risque d'événement arrive sur une thèse déjà en perte | selon le prix de clôture, avec la raison écrite |

La note de clôture suit un gabarit fixe :

- ce qui s'est passé : de l'entrée à la clôture, en combien de jours ;
- le pire point face à l'invalidation ;
- quel pilier « a fait le travail », ou lequel a cédé ;
- ce qu'on en retient pour le déclencheur.

### Étape 8 : mesurer

Le registre donne, par type (trades, Polymarket) puis par déclencheur :

- le taux de réussite et son intervalle de confiance à 95 % ;
- le mouvement médian dans le sens de la thèse ;
- le rang face aux pairs (instruments comparables sur la même durée ; au hasard, 50 %) ;
- **la réussite réelle face au taux de base annoncé** : c'est le test de notre calibration.

## 4. La fiche : sept champs

```
QUESTION      L'USD/CHF va-t-il gagner environ 0,7 % d'ici le 2 janvier, alors que la Fed
              est pricée en hausse et la BNS à l'arrêt, et que les spéculateurs sont au plus
              long du franc depuis un an ?
DÉCLENCHEUR   COT franc au 92e centile (3 ans), entré dans l'extrême le 9 décembre.
PRICÉ / NOUS  Pricé : hausse Fed en janvier à 62 % (Polymarket), BNS inchangée à 85 %.
              Nous : l'écart de taux se creuse encore et le franc n'a plus d'acheteurs
              spéculatifs pour le soutenir.
TAUX DE BASE  Déclencheur « COT extrême », long, cible 0,7 W, invalidation 1 W, 15 séances :
              58 % sur 41 cas indépendants (IC 43 à 72 %) ; taux brut 39 % ; tenue médiane 6 j.
NIVEAUX       Entrée 0,8412 (prix de publication) · cible 0,8471 · invalidation 0,8331 en
              clôture (plus bas de la semaine) · horizon 2 janvier.
CATALYSEURS   CPI américain 14 décembre ; BNS 18 décembre ; COT 19 décembre.
À SURVEILLER  Une BNS qui ouvre la porte à une hausse ; un CPI sous le consensus de plus de 1σ ;
              le COT du 19 qui montre le débouclage déjà fait.
PREUVES       Pour : … (lien Hub) · Contre : … (lien Hub). Elles informent, elles ne votent pas.
```

L'exemple est fictif : il montre la forme, pas une recommandation.

Règles par champ :

- **Question** : une phrase. Elle donne l'actif, le sens, l'ampleur en %, l'horizon et le mécanisme. On doit
  pouvoir dire « oui » ou « non » à la clôture.
- **Déclencheur** : un seul, pris dans la liste fermée de l'étape 1, avec sa mesure et sa date.
- **Pricé contre nous** : ce que le marché suppose, chiffré (probabilité, chemin de taux, positionnement), puis en
  quoi nous différons. Si nous ne différons pas du prix, il n'y a pas de thèse.
- **Taux de base** : le chiffre, le nombre de cas indépendants, l'intervalle, le taux brut à comparer. Sous 30 cas,
  la thèse est marquée « taux de base fragile ».
- **Niveaux** : l'entrée est le prix au moment de la publication, jamais un prix espéré. L'invalidation est un
  niveau de clôture qui a un sens (base de range, record de clôture, moyenne 50 jours) et dont la distance est
  proche de celle testée par le taux de base.
- **Catalyseurs et points à surveiller** : les événements datés de l'horizon, et pour chacun ce qui ferait changer
  d'avis.
- **Preuves pour et contre** : chacune liée à sa source dans le Hub. Leur nombre ne décide de rien.

## 5. Le taux de base conditionnel

### 5.1 Ce qu'il mesure

Pour un actif, un sens, un déclencheur, une cible, une invalidation et un horizon : parmi les fois passées où le
même déclencheur s'est produit, quelle part a touché la cible avant l'invalidation dans l'horizon ?

- **Unités de volatilité.** Cible et invalidation sont exprimées en W, une semaine ordinaire de l'actif
  (ATR 20 jours multiplié par racine de 5). Un niveau de 2013 et un niveau de 2026 deviennent comparables.
  Aujourd'hui, W vaut environ 1,1 à 1,9 % sur les changes.
- **Premier passage.** On parcourt les plus hauts et plus bas journaliers après l'entrée. Si la cible et
  l'invalidation sont touchées la même séance, le cas est compté perdu. Si rien n'est touché, c'est un échec de
  l'horizon.
- **Point dans le temps.** Chaque déclencheur n'utilise que ce qui était connu ce jour-là. Le COT du mardi n'est
  utilisable qu'à partir du vendredi soir.
- **Cas indépendants.** Deux déclenchements à moins d'un horizon d'écart comptent pour un. L'intervalle de confiance
  est calculé sur ces cas, pas sur les jours.
- **Taux brut.** Le même calcul sur tous les jours, sans déclencheur. Le déclencheur n'apporte quelque chose que s'il
  fait mieux que ce taux brut.
- **Espérance en R.** Le taux de réussite ne suffit pas ; on calcule aussi l'espérance en unités de risque, échecs
  d'horizon compris, au prix de clôture de l'horizon.

### 5.2 Premiers essais sur les données du Hub

Prototype sur les barres journalières TradingView du Hub (2011 à 2026), 15 actifs (9 paires, or, argent, WTI, S&P
500, Nasdaq 100, DAX). Cible égale à l'invalidation, 1 W ; horizon 15 séances. Script :
`docs/prototypes/base_rate_trigger.py` (lancé avec le Python du Hub, depuis son dossier), à reprendre dans le Hub.

**Taux brut** : 35,5 % des entrées touchent la cible avant l'invalidation dans les 15 séances.

**Conditionner sur l'état du prix ne marche pas.** Un essai sur l'écart à la moyenne 50 jours et l'élan sur 20
jours, appris sur le passé et testé de 2021 à 2026 (9 138 cas), prédit légèrement *moins* bien que le taux brut
(score de Brier 0,2303 contre 0,2283).

**Conditionner sur un déclencheur marche un peu, et ça tient dans le temps :**

| Déclencheur | Pari | Avant 2021 : cas, réussite | 2021 et après : cas, réussite (IC 95 %) |
|---|---|---|---|
| Séance à +2,5σ ou plus | suivre | 427, 42,6 % | 265, 39,6 % (34 à 46 %) |
| Séance à −2,5σ ou moins | suivre | 532, 40,0 % | 325, 39,1 % (34 à 45 %) |
| Extension à +3 ATR | suivre | 703, 40,3 % | 546, 37,9 % (34 à 42 %) |
| Séance à +2,5σ ou plus | contrer | 427, 30,4 % | 265, 32,8 % (28 à 39 %) |
| Extension à −3 ATR | contrer | 642, 35,0 % | 412, 35,7 % (31 à 40 %) |

Ce qu'on en tire :

1. **L'outil fonctionne et mesure quelque chose de réel.** Suivre une séance extrême fait environ 4 points de mieux
   que le hasard, avant comme après 2021. Contrer fait moins bien.
2. **Le prix seul ne suffit pas.** Quatre points ne font pas une thèse. Les 71 % de Hawkline ne viennent pas d'un
   motif de prix. Ils viennent de l'empilement d'un déclencheur et d'un moteur (écart de taux, catalyseur), et du
   choix humain des cas. C'est cela que le taux de base doit mesurer.
3. **Il faut des déclencheurs plus riches**, et ils sont dans le Hub : extrêmes COT, surprises macro, repricings de
   banque centrale. Il leur manque surtout de l'historique.

**Pourquoi 3σ.** Mesure du 12 décembre 2026 sur 39 actifs : suivre la séance, cible 0,75 W, invalidation 1 W, 15
séances ; écart de réussite avec le taux brut du même actif et du même sens, intervalle par mois d'évènement.

| Taille de la séance | Cas | Écart avec le taux brut (IC 95 %) | Depuis 2021 |
|---|---|---|---|
| 1,5 à 2σ | 7 003 | +0,4 point (−1,1 à +1,9) | +0,5 |
| 2 à 2,5σ | 3 727 | +0,6 point (−1,4 à +2,5) | −1,1 |
| 2,5 à 3σ | 1 778 | +2,3 points (−0,7 à +5,3) | +1,5 |
| Plus de 3σ | 1 529 | +6,3 points (+3,3 à +9,3) | +6,5 |

Réserves : seuils comparés sur les mêmes données, frais non comptés. Environ trois séances par an et par actif passent
3σ : les cas propres à un actif descendent souvent sous 30, et le taux de base est alors marqué fragile.

### 5.3 À construire dans le Hub

Module `src/intel/base_rate.py` et routes `/api/intel/base_rate/*` :

1. **Résultats par actif** : pour chaque jour, sens, et une petite grille de niveaux (cible 0,5 / 0,75 / 1 W ;
   invalidation 0,75 / 1 / 1,5 W ; horizon 5 / 10 / 15 séances), on stocke cible ou invalidation touchée, jour de
   touche, pire point et retour à l'horizon. Calcul une fois par nuit, en cache.
2. **Registre des déclencheurs** : une fonction par déclencheur de la liste fermée, qui rend les dates où il s'est
   produit, en point dans le temps.
3. **Requête** `base_rate/{actif}?sens=&declencheur=&cible=&invalidation=&horizon=`. Elle rend :
   - les cas indépendants et la réussite, avec son intervalle ;
   - le taux brut et l'écart au taux brut ;
   - l'espérance en R ;
   - la tenue médiane et le pire point médian ;
   - la stabilité (avant et après 2021) ;
   - les cinq derniers cas et leur issue.
4. **Scan du matin** `base_rate/scan` : tous les actifs, tous les déclencheurs actifs aujourd'hui, classés par la
   borne basse de l'espérance. C'est l'entrée de l'étape 1.
5. **Garde-fou contre la sur-optimisation** : la grille est fixe et courte (27 combinaisons). Un résultat n'est
   montré que s'il tient sur les deux moitiés de l'historique. Le meilleur des 27 est comparé au même calcul sur des
   dates tirées au hasard.

Données à compléter :

- **COT** : le Hub n'en garde que 3 ans (159 rapports). La CFTC publie gratuitement l'historique depuis 1986 (fichiers
  annuels). Le reprendre depuis 2006 donne environ 1 000 rapports par contrat.
- **Tendance** : son score n'existe qu'en direct. On l'enregistre chaque jour à partir de maintenant, pour pouvoir le
  tester plus tard sans regard vers l'avant.
- **Surprises macro** : l'historique ForexFactory de `event_studies` couvre les publications G10. Il est déjà
  utilisable.
- **Polymarket** : on garde l'historique des prix des marchés suivis, et on relève les marchés résolus pour le taux
  de base des questions.

## 6. Polymarket

Même fiche ; la probabilité remplace le prix.

- **Juste valeur** : elle combine deux choses :
  - le taux de base des questions comparables, c'est-à-dire combien de fois une question de ce domaine cotée à ce
    prix s'est résolue oui ;
  - la lecture des critères de résolution, mot à mot.
- **Entrée** : seulement si l'écart entre la juste valeur et le prix atteint 10 points ou plus.
- **Sortie** : à la juste valeur, à la résolution, ou si un fait change la juste valeur.
- **Avant tout argent** : deux ou trois mois de thèses sans position, pour mesurer notre calibration. Les études ne
  s'accordent pas sur le biais des issues peu probables (voir `RECHERCHE_THESES.md`).

## 7. Ce qui est retiré, et pourquoi

| Retiré | Pourquoi |
|---|---|
| Note sur 100 | elle jugeait le texte, pas le pari ; aucune thèse n'a été jugée sur son issue |
| Vetos (COT, saisonnalité, Edge Finder) | ils empêchaient sans dire ce qu'on gagnait ; un élément contraire devient une preuve contre |
| Score Edge Finder | remplacé par la Tendance et le taux de base |
| Contradicteur bloquant | il reste en relecture facultative, sans pouvoir de blocage |
| Revues qui réécrivent la thèse | une thèse ouverte ne se réécrit pas : on la clôt ou on la laisse vivre |
| « Conviction » | remplacée par le taux de base et son intervalle, qui se vérifient |
| Thèses sans niveaux | toute thèse a une entrée, une cible, une invalidation et un horizon |

## 8. Cadence

Deux ou trois thèses tous les deux ou trois jours au plus, plutôt que chaque jour.

- **La fréquence ne crée pas le sur-ajustement par elle-même.** Il vient du choix des règles après avoir vu les
  données. Plus de thèses notées donnent au contraire plus vite un intervalle de confiance étroit : il en faut une
  trentaine de closes pour que l'intervalle tombe sous ±16 points.
- **Le vrai risque de la fréquence est la qualité et la corrélation.** Trois thèses par jour, c'est surtout trois
  fois le même moteur (le dollar) ou des déclencheurs faibles.
- **Règle** :
  - un scan chaque matin, mais des thèses écrites deux ou trois fois par semaine ;
  - au plus trois thèses ouvertes à la fois ;
  - jamais deux sur le même moteur.
  
  À ce rythme, il faut deux à trois mois pour 30 thèses closes.

## 9. Points encore ouverts

Ils ne bloquent pas l'application. Un agent qui tombe dessus pose la question à Léo, il ne tranche pas.

1. Format : courtes et fréquentes à rapport proche de 1 (Hawkline), ou plus rares et plus asymétriques ?
2. Grille de niveaux du taux de base : la garder fixe (27 combinaisons), ou plus fine ?
3. Ordre de construction : taux de base et scan d'abord, ou d'abord l'historique COT et le relevé quotidien de la
   Tendance ?
4. Qui écrit la thèse : Claude, Gemini, ou les deux avec comparaison ?
5. Sortie sur prémisse retirée : règle écrite par déclencheur, ou jugement de Léo noté au journal ?
6. Polymarket : période d'observation sans argent, et sa durée.

## Historique

| Date | Changement |
|---|---|
| 2026-12-12 | Seuil du mouvement inhabituel porté de 2,5 à 3σ (décision de Léo, §5.2) ; 2,5 à 3σ devient une alerte |
| 2026-12-12 | Adoptée par Léo ; §0 ajouté ; cadence fixée (§8) |
| 2026-12-11 | Premier jet |
