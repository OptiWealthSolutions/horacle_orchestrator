# Doctrine d'analyse macro — pour les LLM et pour nous

Document vivant, construit ensemble par versions (historique en bas). Il dit **comment raisonner**, pas seulement
quelles données citer. Il s'applique à toute analyse macro produite pour le plan de trading (`PLAN_TRADING.md`,
étapes 1 et 2) : daily, thèse macro, thèse par ticker, revue de position. Périmètre : **la macro elle-même**
(banques centrales, inflation, croissance, taux, géopolitique, flux : §15), puis **paires FX, matières premières,
indices**. Les niveaux d'exécution, la taille et la checklist relèvent du plan, pas d'ici.

## 0. Le diagnostic

Une analyse de LLM typique empile des faits (taux, PIB, CPI, PMI, COT), conclut par le différentiel de taux et un
score de modèle, et s'arrête. Le différentiel de taux n'est pas le problème : le carry est un facteur principal.
Le problème est qu'il arrive **seul, sans conditions et sans lien avec le reste**. Trois causes :

1. **Des faits juxtaposés, pas reliés.** Chaque donnée a son paragraphe ; aucune ne dit ce qu'elle change pour
   l'actif ni comment elle interagit avec les autres. La profondeur vient des liens : régime → circuits → zone →
   actif.
2. **Rien ne l'oblige à dire ce que le marché sait déjà.** Un fait connu de tous est dans le prix : il n'explique
   pas un mouvement futur. Sans écart avec le pricing, il n'y a pas de thèse, seulement une description.
3. **Rien ne la contredit.** Le tableau pour / contre se remplit de risques génériques (« géopolitique »,
   « surprise de données »), jamais de raisons précises, pesées, avec ce qui est déjà pricé.

La doctrine répond par une **mémoire** qui relie chaque analyse aux précédentes (§11), un **circuit de
raisonnement imposé** (§2), une **rédaction en rapport** qui relie chaque
phrase à un fait (§3), un **tableau POUR / CONTRE final** qui tranche (§8), et un **contradicteur** séparé (§9).

## 1. La question centrale

> **Qu'est-ce que le marché price, qu'est-ce qui va se passer selon nous, pourquoi l'écart va-t-il se refermer,
> quand, et de combien ?**

Une thèse est un pari sur un **écart entre le pricing et la réalité à venir**, pas une description de l'économie.
Si l'analyse ne peut pas nommer l'écart, la réponse correcte est : **pas de thèse**. C'est une sortie valable et
fréquente : elle vaut mieux qu'une thèse fabriquée.

## 2. Le circuit de raisonnement

Une étape préalable et huit étapes, **dans cet ordre**. Chaque étape reçoit le résultat de la précédente : on ne lit pas une donnée de
zone sans savoir dans quel régime on est, ni un actif sans savoir quels circuits le traversent.

```
 0. Mémoire         lire la garde de fraîcheur, les analyses précédentes et les points de suivi ouverts (§11)
 A. Ingestion        articles en texte intégral → fiches → tri par zone et importance
 B. Régime           risk-on / risk-off : change le signe et le poids de presque tout le reste
 C. Circuits         cinq circuits d'interconnexion, avec les variations des actifs corrélés
 D. Zones            rapport par zone : données publiées et à venir, consensus, banque centrale, effet de marché
 E. Actifs           rapport par actif : moteurs mesurés, carry, pricing, chaîne causale, saisonnalité
 F. Modèles          alignement avec l'Edge Finder (dernière version) et le consensus des zones
 G. Filtres négatifs COT, positionnement retail, saisonnalité : peuvent bloquer seuls
 H. Décision         tableau POUR / CONTRE final, puis un résultat
```

### A. Ingestion des articles

Le LLM lit **le texte intégral** de chaque article retenu (Research : `paper_fulltext` ou la fiche d'analyse de
l'article), jamais le seul titre. Deux passes séparées :

1. **Extraction**, un article à la fois. Pour chacun, une fiche :

   | Champ | Contenu |
   |---|---|
   | Zone(s) et actif(s) | USD, EUR, … ; paires, matières premières, indices touchés |
   | Type | donnée, banque centrale, politique budgétaire, flux, offre (énergie, métaux), géopolitique, opinion de desk |
   | Fait | ce qui est dit, avec les chiffres et leur date, extraits du texte (rien de dérivé) |
   | Nouveauté | nouveau / confirme ce qui était su / déjà pricé |
   | Sens | effet attendu sur chaque actif touché (haussier, baissier, ambigu) et pourquoi, en une phrase |
   | Importance | 3 = change la trajectoire d'une banque centrale ou le régime ; 2 = surprise ou flux mesurable ; 1 = contexte |
   | Opinion | pour un desk ou une institution : sa position et son argument, distincts des faits |
   | Source | institution, URL, date de publication |

2. **Synthèse**, par zone puis par importance. Les fiches d'importance 3 et 2 nourrissent le rapport de zone (D) ;
   celles d'importance 1 ne sont citées que si elles changent une conclusion.

**Volume** : toutes les publications des banques centrales et des desks des 7 derniers jours sur les zones
concernées, et le fil macro des 48 dernières heures trié par impact. Si une source n'a pas pu être lue en texte
intégral, la fiche le dit et l'article n'est pas cité comme preuve.

**Opinions et sentiment.** Les opinions des desks (`fx_calls`, notes de recherche) servent à établir **le
consensus**, donc ce qui est probablement pricé, pas à prouver un mécanisme. Une opinion unanime est un risque
d'encombrement ; une divergence entre desks est une information (qui a l'argument le plus solide ?).

### B. Régime risk-on / risk-off

Le régime vient **en premier** parce qu'il change le signe et le poids des autres facteurs : le carry rapporte en
risk-on et se débouche violemment en risk-off ; le JPY, le CHF et l'USD deviennent des refuges ; l'AUD, le NZD, le
CAD, les indices et les métaux industriels deviennent des actifs à bêta.

Sortie attendue : le régime actuel, sa probabilité et depuis quand (Edge Finder `global_meta.regime`,
`prob_calme`, `prob_crise` ; Hub `/api/correlation/regime`), ses témoins (VIX, spreads de crédit, actions,
conditions financières) avec leur variation sur 1, 5 et 20 jours, et **ce qui le ferait basculer** dans l'horizon
de la thèse.

### C. Les circuits d'interconnexion

Cinq circuits relient les zones et les classes d'actifs. Pour chacun : son état aujourd'hui, la **variation des
actifs qui le composent sur 1, 5 et 20 jours** (tableau), et les actifs du périmètre qu'il pousse, dans quel sens.

| Circuit | Ce qui le compose | Ce qu'il pousse |
|---|---|---|
| **Taux US et dollar** | UST 2 ans et 10 ans, taux réels, pricing Fed, DXY | EUR/USD, USD/JPY, USD/CHF ; or (inverse des taux réels) ; valorisation des indices |
| **Appétit pour le risque** | S&P 500, Nasdaq, VIX, spreads de crédit | AUD, NZD, CAD contre JPY et CHF ; crosses de carry (AUD/JPY, NZD/JPY) ; indices |
| **Énergie** | WTI, Brent, courbe à terme, stocks | CAD (exportateur) ; EUR et JPY (importateurs, termes de l'échange) ; inflation anticipée, donc taux |
| **Métaux et Chine** | cuivre, minerai de fer, CNH, données chinoises | AUD, NZD ; indices cycliques ; or (achats des banques centrales) |
| **Liquidité et conditions financières** | bilans des banques centrales, conditions financières, liquidité en dollar | indices (Nasdaq en tête), crypto, actifs à bêta |

**Règle des corrélés** : une thèse sur un actif cite les variations récentes de ses corrélés mesurés (Hub
`/api/correlation/rolling`, `/api/correlation/matrix`). Une **divergence** (l'AUD monte alors que le cuivre et les
actions chinoises baissent depuis 5 jours) est soit une information à expliquer, soit un signal contre. La passer
sous silence est un défaut (§7).

### D. Rapport par zone

Pour chaque zone touchée par l'actif (USD, EUR, GBP, JPY, CHF, CAD, AUD, NZD ; Chine comme moteur), un rapport
rédigé (§3) qui couvre **toutes** les données de la zone, chacune avec son poids :

1. **Croissance, inflation, emploi** : niveau → direction → accélération → écart au consensus → écart au pricing.
2. **Données publiées** (7 derniers jours) : réel, consensus, précédent, surprise, et **réaction mesurée du
   marché** à la publication (`/api/macro/release_events`). Une surprise sans réaction dit que le marché s'en
   moque ou l'avait anticipée : c'est une information.
3. **Données à venir** (horizon de la thèse) : date, consensus, précédent, ce qui ferait bouger le marché et dans
   quel sens, **asymétrie** de la réaction (une surprise dans un sens pèse-t-elle plus que dans l'autre ?).
4. **Banque centrale** : fonction de réaction (mandat, seuils cités, contraintes), dernière communication, ce que
   le marché price pour les prochaines réunions, l'écart avec la trajectoire probable.
5. **Qualitatif** : les fiches d'importance 3 et 2 de la zone (A), faits et opinions séparés.

Tout est couvert ; tout n'a pas le même poids. Le rapport dit quelles données dominent aujourd'hui et pourquoi, et
creuse celles-là jusqu'au prix. Les autres sont citées avec leur poids, en une phrase.

### E. Rapport par actif

Pour chaque instrument analysé, un rapport rédigé qui part du régime, des circuits et des zones, et va jusqu'au
prix. Il contient, dans l'ordre :

1. **Les moteurs aujourd'hui**, prouvés par la mesure : corrélation glissante 3 mois de l'actif avec chaque
   moteur, bêta, comparaison à l'historique. Un moteur qui ne corrèle plus n'est pas un argument.
2. **Le carry et le différentiel de taux** (§4) : niveau, variation, ratio carry / volatilité, conditions de
   régime et de positionnement.
3. **Ce que le marché price** : taux aux prochaines réunions des banques centrales, positionnement, consensus
   des desks, ampleur du mouvement déjà fait.
4. **La chaîne causale**, maillon par maillon, jusqu'au prix : fait → mécanisme → variable pricée → actif, avec
   un ordre de grandeur et un horizon pour chaque maillon ; un maillon non chiffré est marqué « hypothèse ». Puis
   le deuxième ordre : qui d'autre réagit et comment cela modifie l'effet.
5. **La saisonnalité** du mois et de la semaine (`/api/seasonality/scanner` : moyenne, taux de réussite, t, sur
   10 ans), comme vent porteur ou contraire, jamais comme moteur.
6. **Le catalyseur** : l'événement daté qui oblige le marché à repricer. Sans catalyseur, la thèse est « lente »
   et se dit comme telle.
7. **Trois scénarios** (central, favorable, défavorable) : probabilité ancrée au pricing de marché, mouvement
   chiffré, espérance.
8. **Le meilleur argument adverse** : la thèse inverse écrite comme pour la défendre devant un comité, et qui est
   de l'autre côté du trade.
9. **La falsification** : conditions observables, chiffrées, datées, qui tuent la thèse (on sort), distinguées du
   bruit (on garde).
10. **L'expression** : pourquoi cet instrument et pas un autre pour jouer le thème ; expositions parasites ;
    corrélation avec les positions déjà ouvertes.

Fiches de facteurs par classe d'actifs (ce que le rapport doit au minimum examiner) :

| Classe | Facteurs à examiner |
|---|---|
| **FX** | carry et spread 2 ans (niveau et variation), fonctions de réaction des deux banques centrales, croissance et inflation relatives, termes de l'échange (énergie, métaux), régime, positionnement (COT, retail), flux (couverture, rapatriement, fin d'année), valorisation (fair value de l'Edge Finder) |
| **Pétrole** | offre (OPEP+, production US, stocks), courbe à terme (contango ou backwardation, `/api/commodities/term_structure`), demande (Chine, saison), dollar, risque géopolitique **chiffré** (volumes en jeu) |
| **Or et argent** | taux réels US, dollar, achats des banques centrales, flux des ETF, régime (refuge) ; pour l'argent, en plus le cycle industriel |
| **Indices** | taux réels et valorisation, révisions de bénéfices, conditions financières et liquidité, concentration sectorielle (technologie pour le Nasdaq), devise (JPY pour le Nikkei), régime de volatilité |

### F. Alignement avec les modèles

Les modèles **désignent** et **confirment** ; le raisonnement **justifie**. On utilise la **dernière version** de
l'Edge Finder (3.0, `/api/data/edge_finder`) : score, biais, et surtout ses **composantes** (carry, cot, seas,
crowd, cb_signal, croissance, inflation, emploi, trend, fair_value…), qui disent pourquoi le modèle penche.

- **Accord** : le score et l'analyse vont dans le même sens, et pour des raisons compatibles (les composantes qui
  portent le score sont celles que le rapport juge dominantes).
- **Désaccord** : il s'écrit et s'explique. Un désaccord inexpliqué est une ligne CONTRE dans le tableau final.
- Le consensus des zones du Hub (`/api/desk/consensus`, ELSM et modèles de zone) s'utilise de la même façon.

Le suivi live des signaux (`/api/signal_log/live`) mélange les versions successives du modèle depuis juin 2026 :
ce n'est pas une mesure de la version 3.0 et il ne sert pas d'argument contre elle.

### G. Filtres négatifs

Trois filtres s'appliquent **même s'ils sont déjà dans le score de l'Edge Finder**, parce qu'un score agrégé peut
noyer un signal contraire fort. Chacun peut bloquer seul la position, quel que soit le reste du tableau. Les seuils
vivent dans le plan (`PLAN_TRADING.md`, bloc toml) et la checklist du desk les applique.

| Filtre | Source | Bloque quand |
|---|---|---|
| **COT** | composante `cot` de l'Edge Finder (positionnement CFTC) | le positionnement des spéculateurs va nettement contre le sens (`cot_contre_max`) |
| **Retail** | Hub `/api/retail_sentiment` | la foule est massivement dans notre sens (`retail_foule_max_pct`) : lecture contrarienne |
| **Saisonnalité** | Hub `/api/seasonality/scanner` (mois en cours, 10 ans) | la saisonnalité du mois va contre le sens avec un t significatif (`saison_t_max`) |

Un filtre sans donnée, ou dont la donnée est périmée (plus vieille que `fraicheur_max_h`), est signalé ; il ne
bloque pas, mais le tableau final le mentionne.

### H. Décision : le tableau POUR / CONTRE final

Voir §8. C'est la **dernière** section de l'analyse : elle ne contient rien qui ne soit déjà argumenté plus haut.

## 3. La rédaction : un rapport, pas une liste

L'argumentation (étapes B à F) s'écrit **en paragraphes rédigés, par zone puis par actif**, comme un rapport de
recherche macro. Les tableaux servent aux chiffres (données publiées et à venir, corrélés, scénarios, POUR /
CONTRE), jamais à remplacer le raisonnement.

Règles de rédaction :

1. **Une idée par paragraphe**, annoncée par sa première phrase. Le paragraphe la démontre, puis finit par
   l'implication pour l'actif (« … ce qui pèse sur l'AUD/JPY tant que … »).
2. **Chaque affirmation est reliée à un fait daté et sourcé**, par un renvoi à la liste des sources (`[S4]`). Une
   affirmation sans fait est marquée « hypothèse » ou supprimée.
3. **Des connecteurs causaux, pas des juxtapositions** : « parce que », « donc », « ce qui implique », « sauf si »,
   « alors que ». Deux faits côte à côte sans lien explicite sont un empilement (§7).
4. **Les liens entre zones et classes d'actifs sont écrits** : le paragraphe sur le CAD parle du pétrole et de la
   Fed ; celui sur le Nikkei parle du JPY et des taux réels US. Le circuit (§2 C) est nommé.
5. **Les opinions sont attribuées** (« ING estime que … ») et séparées des faits ; elles servent au consensus.
6. **Variations et surprises, pas niveaux** : « le CPI surprend de +0,3 point pour la troisième fois et le marché
   n'a ajouté que 5 pb de hausse » plutôt que « le CPI est à 3 % ».
7. **Chiffres** : unité, date et source pour chacun ; « indisponible » quand la source manque. Aucun chiffre de
   mémoire.

## 4. Le carry et le différentiel de taux : un facteur principal, conditionné

Le carry est l'un des moteurs les plus robustes du FX (c'est aussi l'une des composantes significatives de l'Edge
Finder). Il a sa place dans toute analyse de paire, **à condition d'être qualifié** :

| Question | Pourquoi |
|---|---|
| Quel est le niveau du carry, et le **ratio carry / volatilité** ? | un carry de 3 % sur une paire à 12 % de volatilité ne paie pas le risque |
| Le différentiel **s'élargit-il ou se resserre-t-il**, et qu'est-ce qui est **pricé** pour les prochaines réunions ? | le prix suit la variation attendue du spread, pas son niveau |
| Quel **régime** ? | en risk-on, le carry porte ; en risk-off, il se débouche, et vite |
| Le **positionnement** est-il déjà chargé dans le sens du carry ? | un carry encombré (COT extrême, foule du même côté) est un risque de débouclage |
| La paire **corrèle-t-elle encore** avec le spread (3 mois) ? | un spread qui ne corrèle plus n'explique plus la paire |

Dans le tableau final, le carry est une ligne **POUR de poids fort** quand le régime est porteur, le spread stable
ou en élargissement non pricé, le positionnement non saturé et la corrélation présente. Il devient **faible** si
une condition manque, et **CONTRE** si le régime bascule en risk-off ou si le positionnement est saturé.

## 5. Les règles de raisonnement

1. **Hiérarchiser** : nommer les moteurs dominants de l'actif aujourd'hui et le prouver par la mesure.
2. **Variations et surprises**, pas niveaux : niveau → direction → accélération → écart au consensus → écart au
   pricing.
3. **Fonction de réaction de la banque centrale** et écart entre la trajectoire probable et la trajectoire pricée.
4. **Chaîne causale chiffrée** jusqu'au prix, maillon par maillon, avec un horizon.
5. **Deuxième ordre** : « et alors ? » puis « et ensuite ? » ; qui d'autre réagit.
6. **Ce qui est déjà dans le prix** : un argument connu, pricé et déjà joué ne compte pas.
7. **Le catalyseur** daté, ou la thèse se déclare lente.
8. **Scénarios chiffrés**, probabilités ancrées au pricing, écart justifié par écrit.
9. **Le meilleur argument adverse**, et qui est de l'autre côté du trade.
10. **La falsification** : invalidation (on sort) distincte du bruit (on garde).
11. **La bonne expression** : isoler le facteur, éviter les expositions parasites.
12. **Une conclusion falsifiable en une phrase** : « Long USD/CAD : la BoC coupera plus que les 15 pb pricés d'ici
    le 28 janvier ; faux si le CPI services de décembre dépasse 3,5 %. »

## 6. Le gabarit de sortie

Chaque section commence par sa réponse en une phrase, puis la justifie.

0. **Depuis la dernière analyse** (§11) : revue des points de suivi ouverts, ce qui a changé, la décision
   précédente tient-elle et pourquoi.
1. **Verdict** en une phrase (règle 12), ou « pas de thèse » et pourquoi.
2. **Régime** (§2 B) : état, probabilité, témoins, bascule possible.
3. **Circuits** (§2 C) : tableau des corrélés (1 j, 5 j, 20 j), puis un paragraphe par circuit actif.
4. **Rapport par zone** (§2 D) : paragraphes ; en annexe, le tableau des données publiées et à venir
   (date, réel, consensus, précédent, surprise, réaction mesurée).
5. **Rapport par actif** (§2 E) : moteurs, carry (§4), pricing et écart, chaîne causale, saisonnalité,
   catalyseur.
6. **Scénarios** : central, favorable, défavorable ; probabilité, mouvement, espérance.
7. **Le meilleur argument adverse** et notre réponse.
8. **Alignement avec les modèles** (§2 F) : score et composantes de l'Edge Finder, consensus des zones ; accord ou
   désaccord expliqué.
9. **Filtres négatifs** (§2 G) : COT, retail, saisonnalité, chacun avec sa valeur et son verdict.
10. **Falsification** : invalidation et bruit toléré.
11. **Tableau POUR / CONTRE final et résultat** (§8).
12. **Sources** : liste numérotée et datée ; chaque renvoi `[Sn]` du texte y correspond.
13. **Points de suivi** (§11) : trois à six conditions observables, chacune avec son seuil, son échéance et ce
    qu'elle ferait (confirmer, invalider).

## 7. Ce qui est rejeté

| Défaut | Exemple | Pourquoi c'est rejeté |
|---|---|---|
| Empilement | cinq paragraphes de chiffres puis « donc achat » | aucun lien entre les faits et le prix |
| Carry sans conditions | « le spread 2 ans est favorable » | sans variation, pricing, régime, positionnement et corrélation (§4), c'est un fait connu |
| Couverture à plat | toutes les données au même poids | la zone est couverte, mais les moteurs dominants doivent être nommés et creusés |
| Niveaux sans variation | « chômage à 4,1 % » | ne dit ni direction, ni surprise, ni pricing |
| Titre pris pour l'article | une conclusion tirée d'un titre | le texte intégral n'a pas été lu (§2 A) |
| Corrélé ignoré | thèse longue AUD alors que le cuivre baisse depuis 5 jours, sans un mot | une divergence s'explique ou compte contre (§2 C) |
| Régime oublié | thèse de carry sans dire si le marché est en risk-on | le régime change le signe du carry |
| Narratif après coup | « l'AUD a monté grâce à la Chine » | expliquer le passé ne prédit rien |
| Opinion comme preuve | « ING est baissier » | une opinion sert au consensus, pas au mécanisme |
| Ton de texte comme signal | sentiment FinBERT « positif » | mesure un vocabulaire, pas une direction |
| Risques génériques | « géopolitique, surprise de données » | chaque ligne CONTRE doit être précise, pesée, sourcée |
| Probabilités décoratives | « 70 % de chances » sans base | prior de marché et écart justifié (règle 8) |
| Score de modèle comme mécanisme | « Edge Finder +6, donc achat » | le score désigne et confirme (§2 F) ; il ne remplace pas la chaîne causale |
| Filtre négatif passé sous silence | foule à 80 % longue, non mentionnée | §2 G : chaque filtre a sa ligne |
| Revirement sans fait nouveau | long hier, court aujourd'hui, rien de daté entre les deux | §11 : la décision précédente tient tant qu'aucun fait nouveau ne la change |
| Amnésie | analyse du jour qui ignore les points de suivi d'hier | §11 : chaque point ouvert est revu en section 0 |
| Chiffre sans source ni date | « inflation à 2,8 % » | toute donnée porte sa source et sa date, sinon « indisponible » |

## 8. Le tableau POUR / CONTRE final

La dernière section de l'analyse. **Chaque ligne est une raison de prendre la position ou de ne pas la prendre**,
tirée d'une section au-dessus (numéro de la section du gabarit, §6, et source). Pas de risque générique, pas de ligne sans source.

| # | Raison | Sens | Catégorie | Poids | Déjà pricé | Horizon | Section, source |
|---|---|---|---|---|---|---|---|
| 1 | La BoC coupera plus que les 15 pb pricés : CPI services en décélération 3 mois de suite | POUR | zone · banque centrale | 3 | partiel | 6 sem. | 5, [S2] |
| 2 | Carry USD/CAD +1,6 %, ratio carry / vol 0,22, risk-on depuis 12 j, COT non saturé | POUR | carry | 2 | non | 3 mois | 5, [S5] |
| 3 | Pétrole +6 % sur 5 jours (offre OPEP+), soutien au CAD par les termes de l'échange | CONTRE | circuit énergie | 2 | non | 2 sem. | 3, [S7] |
| 4 | Foule retail à 74 % longue USD/CAD | CONTRE | filtre retail | veto | — | — | 9, [S9] |

- **Sens** : POUR ou CONTRE la position envisagée.
- **Catégorie** : régime, circuit (nommé), zone, carry, données, banque centrale, positionnement, saisonnalité,
  modèle, filtre.
- **Poids** : 1 (secondaire), 2 (important), 3 (moteur dominant) ; **veto** pour un filtre négatif déclenché (§2 G).
- **Déjà pricé** : non (compte plein), partiel (compte moitié), oui (ne compte pas : la raison est vraie mais déjà
  dans le prix).

**Résultat**, sous le tableau, en quatre lignes :

1. **Bilan** : somme des poids POUR et CONTRE, chacun corrigé du pricing (non = poids, partiel = moitié, oui = 0),
   et le solde.
2. **Décision** :
   - **NE PAS PRENDRE** dès qu'un veto est présent, ou si le solde est négatif ou nul ;
   - **PRENDRE** si le solde est d'au moins 3, sans veto, et que l'Edge Finder est dans le même sens ;
   - sinon **ATTENDRE**, avec la condition précise qui ferait passer à PRENDRE (une publication, un niveau, un
     changement de régime) ;
   - ou **PAS DE THÈSE** si aucun écart avec le pricing n'a été trouvé (§1).
3. **Sens et conviction** : long ou court, conviction faible / moyenne / forte selon le solde.
4. **La phrase falsifiable** (règle 12).

Le calcul du solde est un garde-fou, pas un oracle : un solde positif obtenu avec des lignes faibles et nombreuses
est signalé par le contradicteur. Les seuils (3, la moitié pour « partiel ») sont à calibrer sur les premières
analyses (§13).

## 9. Les deux rôles

L'analyse se fait en deux rôles séparés, idéalement deux appels distincts (deux modèles différents si possible).

**Rôle A — l'analyste.** Suit le circuit (§2) et le gabarit (§6) dans l'ordre. Il a le droit de conclure « pas de
thèse ».

**Rôle B — le contradicteur.** Reçoit l'analyse sans le raisonnement interne de A. Il :

1. note chaque critère de la grille (§10) avec une phrase de justification ;
2. écrit sa propre meilleure thèse adverse et vérifie que A l'a traitée ;
3. vérifie chaque chiffre contre sa source et sa date, et que les articles cités ont été lus en texte intégral ;
4. vérifie le tableau final : chaque ligne renvoie à un paragraphe, les poids et le « déjà pricé » sont défendables,
   les filtres négatifs sont présents ;
5. rend un verdict : **acceptée**, **à reprendre** (avec la liste précise des manques), ou **rejetée**.

Une analyse « à reprendre » retourne à A une seule fois. Après deux échecs, pas de thèse ce jour-là.

## 10. La grille de notation (contradicteur)

| Critère | Points | Ce qui donne tous les points |
|---|---|---|
| Écart avec le pricing nommé et chiffré | 15 | pricing actuel, notre attente, écart en pb ou en %, source datée |
| Chaîne causale jusqu'au prix | 15 | chaque maillon chiffré ou marqué hypothèse, horizon, bêta mesuré, deuxième ordre |
| Régime et circuits | 10 | régime établi avec ses témoins ; corrélés et leurs variations ; divergences expliquées |
| Rapports par zone et par actif | 15 | rédigés, reliés aux faits ; données publiées et à venir avec consensus et réaction ; carry qualifié (§4) |
| Meilleur argument adverse | 10 | thèse inverse complète et réponse ; qui est de l'autre côté |
| Catalyseur, scénarios, falsification | 10 | événement daté ou thèse lente ; trois scénarios ancrés au pricing ; invalidation séparée du bruit |
| Tableau POUR / CONTRE et filtres | 10 | lignes précises et pesées, « déjà pricé » défendable, trois filtres négatifs, résultat cohérent |
| Sources | 10 | texte intégral lu ; chaque chiffre avec source et date ; zéro chiffre inventé |
| Continuité | 5 | points de suivi précédents tous revus ; tout changement de décision justifié par un fait nouveau nommé |

**Seuils** : 75 ou plus = acceptée ; 60 à 74 = à reprendre ; moins de 60, ou 0 sur l'un des deux premiers
critères = rejetée. Aucune thèse sous 75 n'entre dans le desk.

## 11. La mémoire : le fil conducteur

Une analyse isolée recommence chaque jour de zéro, change d'avis au gré du bruit et oublie ce qu'elle devait
vérifier. La mémoire relie les analyses entre elles. Elle vit dans l'orchestrateur (`data/orchestrator.db`), pas
dans le contexte d'un LLM.

**Avant tout** : lire la garde de fraîcheur (`GET /api/freshness`, outil MCP `freshness_status`). Une donnée
périmée ne sert pas de preuve : l'analyse la nomme, la remplace par une source à jour ou conclut sans elle, et une
thèse qui en dépend ne peut pas être PRENDRE tant qu'elle reste périmée.

**Avant d'analyser** : lire la mémoire de l'instrument (`GET /api/analyses/memory?instrument=USDCAD`, outil MCP
`analysis_memory`). Elle rend :
- les dernières analyses de l'instrument (décision, sens, phrase falsifiable, tableau final, note) ;
- celles des instruments qui partagent une devise, sur 7 jours ;
- le dernier daily ;
- les points de suivi ouverts, et ceux arrivés à échéance ;
- le mouvement du cours depuis la dernière analyse (cours du Hub à l'enregistrement et maintenant).

**Section 0 de chaque analyse, « Depuis la dernière analyse »** :
1. chaque point de suivi ouvert est revu : **confirmé**, **infirmé**, **en attente** ou **caduc**, avec le fait
   daté qui le dit ;
2. ce qui a changé : régime, circuits, données publiées, score de l'Edge Finder, cours ;
3. la décision précédente tient-elle ? Oui, ou non à cause de quel fait nouveau.

**Règle de cohérence.** Changer de sens ou de décision exige un **fait nouveau nommé et daté**. Sans lui, la
décision précédente tient : le bruit ne fait pas tourner une thèse. Inversement, un point de falsification atteint
ferme la thèse, même si le reste de l'analyse lui reste favorable.

**Ex ante.** L'analyse part des données, pas d'une thèse existante : les thèses émergent du rapport par zone et par
actif (étapes D et E), et l'analyse dit aussi quels instruments ne présentent **aucun** écart exploitable.

**Niveaux.** Une thèse qui conclut PRENDRE ou ATTENDRE porte ses niveaux (`levels` : entrée et zone, stop, objectif
1, objectif 2, base écrite) selon la règle du plan (étape 3). Le desk les lit tels quels.

**Points de suivi.** Chaque analyse en laisse trois à six : les conditions de falsification et les catalyseurs
attendus, sous une forme vérifiable (« CPI services canadien de décembre > 3,5 % le 2026-12-16 : invalide »). Ils
sont l'ordre du jour de l'analyse suivante.

**Enregistrer** : chaque analyse, y compris « pas de thèse », est enregistrée (`POST /api/analyses`, outil MCP
`analysis_save`). L'enregistrement contient :
- le type (daily, weekly, thèse, revue), l'instrument, le sens, la décision, la conviction ;
- la phrase falsifiable, le régime, un résumé en trois phrases ;
- le tableau POUR / CONTRE final (lignes structurées), les sources, les points de suivi ;
- la note et le verdict du contradicteur, le modèle utilisé ;
- le texte complet (markdown).

Les points de suivi revus en section 0 se ferment dans le même envoi (`resolve`). L'orchestrateur garde :
- le cours du Hub au moment de l'enregistrement ;
- le solde du tableau, recalculé selon §8 ;
- un avertissement si la décision contredit le tableau (PRENDRE avec un veto, ou avec un solde sous 3).

**Bilan.** Le mouvement de l'instrument depuis chaque analyse, signé par son sens, s'affiche à côté d'elle (vue
Analyses de l'orchestrateur). La revue mensuelle (§13) compare note, solde et décision au mouvement obtenu et au R
des trades liés.

## 12. Où prendre les données

Le LLM ne cherche pas les chiffres de mémoire. Chaque bloc a sa source ; une source absente se dit « indisponible ».

| Besoin | Source |
|---|---|
| Régime | Hub : Edge Finder `global_meta.regime` (`prob_calme`, `prob_crise`), `/api/correlation/regime` |
| Score, composantes, biais | Hub : Edge Finder v3.0 (`/api/data/edge_finder`), consensus des zones (`/api/desk/consensus`) |
| Corrélations, bêtas, variations des corrélés | Hub : `/api/correlation/rolling`, `/api/correlation/matrix`, `/api/correlation/regime` |
| Publications, surprises, réaction mesurée, calendrier | Hub : `/api/macro/releases`, `/api/macro/release_events`, `/api/events` (consensus et précédent) |
| Banques centrales | Hub : `/api/central_banks/detail`, `/api/cb_tone` (ton = vocabulaire, pas signal) ; Research : `get_central_banks` |
| Courbes et taux | Hub : `/api/yields`, `/api/macro/nelson_siegel` ; taux directeurs : sites officiels des banques centrales |
| Matières premières | Hub : `/api/commodities/term_structure` |
| Positionnement | Hub : composante `cot` de l'Edge Finder (CFTC), `/api/retail_sentiment` (foule, lecture contrarienne) |
| Saisonnalité | Hub : `/api/seasonality/scanner` (semaine et mois, 10 ans : moyenne, réussite, t) |
| Mémoire des analyses | Orchestrateur : `/api/analyses/memory`, `/api/analyses`, `/api/analyses/{id}` ; outils MCP `analysis_memory`, `analysis_save`, `analysis_list` |
| Catalogue des articles | Research : `/mcp/articles_catalog` (24 h pour un daily, 168 h pour un weekly ; JSON ou CSV : rang, score Qwen, type, zones, actifs, accès au texte, doublons) ; orchestrateur : `/api/research/articles?format=csv`, outil MCP `articles_catalog`. Le score trie, il ne juge pas |
| Articles | Research : `papers_search` (banques centrales, desks, fonds, multilatéraux, fil macro), `paper_fulltext` (texte intégral, obligatoire avant de citer), fiches d'analyse par article (en cours de construction côté Research) |
| Faits chiffrés tirés d'articles | Research : `macro_facts` (extrait exact de l'article, rien de dérivé) |
| Consensus des desks | Research : `fx_calls` (opinion datée, pas un niveau) |

**Pricing des banques centrales** (OIS, probabilités de réunion) : pas encore de source dans l'écosystème. Tant
qu'elle manque, l'analyse cite la meilleure approximation disponible (taux 2 ans contre taux directeur, consensus
des desks datés) et le dit.

## 13. À décider ensemble

- Les deux rôles : quel modèle pour l'analyste, quel modèle pour le contradicteur ?
- Les seuils du tableau final (solde ≥ 3, « partiel » = moitié) et de la grille (75) : à calibrer sur les
  premières analyses.
- Les seuils des filtres négatifs (plan : `cot_contre_max`, `retail_foule_max_pct`, `saison_t_max`).
- Une source de pricing des banques centrales (OIS) : à ajouter au Hub ou à Research ?
- L'intégration : adoption par les prompts du Hub (`theses.py`, `read_me_before_thesis.md`), dans la session du
  Hub, ou analyses produites ailleurs puis saisies dans le Hub ?
- Une revue mensuelle : comparer les notes de la grille et le solde du tableau final au R obtenu dans le journal.
  Si la note ne prédit rien, la grille change.

## 14. Le daily et le weekly macro

Deux notes **générales**, sans instrument, enregistrées comme les thèses (`analysis_save`, kind `daily` ou
`weekly`) et affichées dans les onglets **Daily macro** et **Weekly macro** de l'orchestrateur. Elles ne visent pas
une idée unique : elles disent ce qui s'est passé, ce qui est pricé, et ce que cela fait **aux thèses et analyses en
cours** (la « position du jour », recalculée par l'orchestrateur à chaque nouvelle analyse). Elles suivent le
circuit (§2), les règles (§5), les interdits (§7) et la mémoire (§11) ; le tableau POUR / CONTRE et la grille ne
s'appliquent qu'aux idées qui en sortent, analysées ensuite comme thèses.

**Lecture préalable** (dans l'ordre) : garde de fraîcheur (`freshness_status`) ; `macro_note` (dernier daily ou
weekly, position du jour, points de suivi échus) ; `analysis_memory` sans instrument ; catalogue des articles
(`articles_catalog`, 24 h ou 168 h), puis texte intégral des articles retenus (§2 A) ; Hub : régime, Edge Finder,
banques centrales, rendements, zones monétaires, matières premières, positionnement, agenda (`/api/events`).

**Gabarit du daily** (chaque section commence par sa réponse en une phrase) :

0. **Depuis le dernier daily** : points de suivi échus, tranchés (confirmé, infirmé, caduc) et fermés par `resolve`.
1. **En une phrase** : ce qui a changé aujourd'hui et ce que le marché price désormais.
2. **Régime** (§2 B).
3. **Les faits du jour**, par importance (fiches §2 A, importance 3 et 2), chiffres datés, renvois `[Sn]`.
4. **Banques centrales et pricing** : probabilités de la prochaine réunion, écarts entre pricing et données.
5. **Zones, matières premières, indices** : un paragraphe par zone qui a bougé ; tableau 1 j / 5 j des corrélés.
6. **Position du jour** : d'abord chaque **thèse macro** ouverte (§15) : ce que le jour fait à sa mesure et à ses
   preuves, et une entrée à son journal ; puis chaque thèse ou analyse par ticker (renforce, affaiblit, rien). Les
   idées qui émergent sont formulées en thèses macro (§15) : ouvertes dans la même exécution quand elles ont leur
   minimum, sinon nommées comme candidates ; « rien à faire » est une réponse.
7. **Agenda** des 48 heures : événement, consensus, précédent, ce qu'une surprise changerait.
8. **Risques** : ce qui ferait basculer le régime ou le pricing.
9. **Sources** : liste numérotée et datée.
10. **Points de suivi** : trois à six, avec seuil et échéance (§11).

Décision enregistrée : `PAS_DE_THESE` si aucune idée ne mérite une thèse, `ATTENDRE` si une idée est à analyser
ou si une thèse macro est ouverte ou revue ;
`PRENDRE` n'appartient qu'à une thèse (§8). Rédigé les jours ouvrés, avant 08:00 heure de Paris quand c'est possible.

**Gabarit du weekly** (fenêtre : les sept jours précédents ; rédigé le samedi, le dimanche ou le lundi matin) :

0. **Bilan de la semaine** : points de suivi échus ; chaque analyse de la semaine avec le mouvement signé depuis
   (vue Analyses), ce qui avait raison et pourquoi.
1. **La semaine en une phrase**.
2. **Régime** : où il était lundi, où il est vendredi, ce qui l'a fait bouger.
3. **Les faits majeurs** (importance 3), cinq à huit, datés et sourcés.
4. **Banques centrales** : pricing en début et en fin de semaine, ton, réunions passées.
5. **Tableau de la semaine** : devises, taux 2 et 10 ans, indices, matières premières (variation sur 5 jours).
6. **Positionnement** : COT de la semaine, foule retail, encombrements.
7. **Thèses et analyses** : chaque thèse macro (§15) revue (mesure relevée, preuves ajoutées, clôture si son
   argument est tombé), puis les thèses par ticker ; lesquelles tiennent, lesquelles sont à revoir, idées à
   analyser lundi.
8. **Semaine à venir** : agenda clé avec consensus, scénarios, ce qui changerait le régime.
9. **Sources**. 10. **Points de suivi** (échéances dans la semaine à venir).

**Automatisation.** Une tâche planifiée de Claude (Mac allumé) rédige le daily les jours ouvrés et le weekly le
samedi, selon `docs/RUNBOOK_MACRO.md` ; un créneau manqué (Mac en veille) se rattrape à la prochaine ouverture.
L'orchestrateur signale un daily en retard dans l'onglet Daily macro.

## 15. Les thèses macro : la macro avant le ticker

Une thèse par ticker répond à « que faire sur USD/CAD ? ». Elle arrive trop tard si personne n'a d'abord posé la
question macro qui la porte : « la Banque du Canada montera-t-elle en décembre ? ». La thèse macro est ce premier
étage. Elle porte sur un fait macro à venir (une décision de banque centrale, une trajectoire d'inflation, un écart
de taux, une prime géopolitique, un flux) et sur ce que le marché en price ; elle n'a **ni instrument, ni sens, ni
niveaux**. Les tickers viennent ensuite, comme **expressions** de la thèse, chacun avec sa propre thèse (§2, §8).

### A. Ce qui en fait une thèse

La question centrale (§1) vaut ici sans changement : un écart entre ce qui est pricé et ce qui va se passer, un
mécanisme qui le referme, une échéance. Le minimum pour ouvrir :

1. **une question fermée et datée**, qui nomme son mécanisme ;
2. **une mesure** que l'on peut relever (une probabilité pricée, un rendement, un écart, un prix, un indice publié),
   avec sa source, sa valeur d'entrée et, pour une convergence, sa cible ;
3. **une invalidation** : le fait ou le seuil qui mettrait fin à l'argument ;
4. **des preuves des deux côtés**, datées, et le meilleur argument du prix actuel ;
5. **une échéance** (`horizon_date`).

Ce minimum est volontairement plus léger que celui d'un PRENDRE (§8) : une thèse macro n'engage pas de capital,
elle organise l'attention. Une conviction faible est permise si elle est dite et motivée (« le dossier est solide
mais mince : deux épisodes seulement »). Ce qui reste interdit : une thèse sans mesure, sans invalidation, ou dont le
registre ne montre aucune preuve contraire.

### B. Trois formes

| Forme | Ce que l'on parie | Exemple |
|---|---|---|
| **Résolution** | l'issue d'un événement daté (oui / non, ou une issue nommée) | « La BoC laissera-t-elle son taux inchangé le 28 octobre, alors que le marché price une hausse à 20 % ? » attendu : OUI |
| **Convergence** | une mesure ira d'une valeur à une autre | « La probabilité pricée d'une hausse de la BCE en mars reviendra-t-elle sous 45 %, depuis 54,7 %, à mesure que le cœur de l'inflation reste à 2,4 % ? » |
| **Maintien** | un état tiendra jusqu'à l'échéance | « Le plafond de facto de USD/JPY vers 160 tiendra-t-il jusqu'à fin janvier, sous la menace d'intervention ? » |

### C. Formuler pour ne rien manquer

La formulation décide de ce que l'on voit. Une méthode trop étroite (« un écart de taux, donc une paire ») laisse
passer la plupart des idées. Les règles :

- **Une question, pas une affirmation.** « La BCE relèvera-t-elle… ? » oblige à envisager les deux issues.
- **Le mécanisme dans la question** : « après », « alors que », « à l'approche de », « à mesure que ». Il dit ce qui
  doit faire le travail, et donc ce que l'on surveille.
- **Une grandeur et une durée** : « d'environ 10 points de probabilité d'ici la réunion de mars », pas « baisser ».
- **Toutes les familles de moteurs sont ouvertes** : banque centrale et pricing, données et surprises,
  positionnement encombré qui se défait, régularité historique (taux de base : combien de fois, sur quel
  échantillon, et sa faiblesse dite), saisonnalité, prime géopolitique qui se dégonfle, flux, marchés prédictifs.
  Une thèse peut reposer sur un seul de ces moteurs si elle le dit.
- **Le taux de base d'abord** : avant de dire que le marché se trompe, dire combien de fois un favori pricé à ce
  niveau l'a emporté. L'avantage vient de ce qui a changé depuis, pas du taux de base seul.
- **Nommer le risque concentré** : la publication, le discours ou le seuil qui peut tout retourner, avec sa date.
- **Pas de chiffre sans source et date** (§7) ; une probabilité de confiance (`confidence`) n'est donnée qu'avec sa
  base écrite (`confidence_basis`).

### D. La fiche

Enregistrée par `analysis_save`, kind `these_macro`, décision `OUVERTE`, `CLOSE` ou `PAS_DE_THESE` (idée examinée
et écartée, gardée en mémoire) :

- `subject` : identifiant stable (`BCE-HAUSSE-MARS-2027`) ; toutes les entrées d'une thèse le partagent ;
- `macro.question`, `macro.domain` (banques centrales, inflation, croissance, emploi, taux, change, matières
  premières, géopolitique, risque, flux, budget, autre), `macro.form`, `macro.expected` (résolution), `macro.zones` ;
- `macro.measure` : `name`, `source`, `unit`, `entry`, `target`, `now`, `asof` ;
- `macro.invalidation`, `macro.risk` (faible, moyen, élevé), `conviction`, et facultativement `macro.confidence`
  avec `macro.confidence_basis` ;
- `macro.expressions` : les instruments par lesquels la thèse pourrait s'exprimer, avec un sens ; des pistes, pas
  des trades. Une expression est un ticker (`{"instrument": "EURGBP", "direction": "short"}`) ou une **classe**
  (`{"class": "EUR/XXX", "direction": "short"}` : l'euro contre toutes les devises suivies par le Hub ;
  `XXX/JPY` long : toutes contre le yen). Une classe se déplie en tickers dans la vue des thèses (§16) : c'est là
  qu'on voit lesquels la portent le mieux ;
- `verdict` : le mémo en une phrase ; `body_md` : le mémo complet (pourquoi le prix se trompe, ce qui porte la
  thèse, où elle peut casser) ;
- `pros_cons` : le **registre des preuves** (`side` POUR ou CONTRE, `category` : données, banque centrale, pricing,
  positionnement, taux de base, actualité, marché prédictif…, `date` du fait, `weight`, `priced`, `ref`) ;
- `watch` : **ce qui changerait l'avis** : seuils datés, échéances, l'invalidation elle-même ; trois à six points ;
- `summary` : l'entrée du journal ; `grade` et `review` : le contradicteur (§9, grille §10 adaptée : l'écart, la
  mesure, les preuves des deux côtés, l'invalidation, les sources).

### E. Le journal et le registre

Chaque revue est un nouvel envoi sur le même `subject` qui ne contient que ce qui change : `summary` (ce qui s'est
passé, ce que cela fait à la thèse), `macro.measure.now` et `asof`, les preuves nouvelles, les points revus
(`resolve`). L'orchestrateur reprend le reste de la fiche. **Le registre des preuves grandit, il n'est jamais
réécrit** : une preuve publiée reste, même quand elle a mal vieilli ; la preuve contraire s'ajoute à côté. La date
d'une preuve est celle du fait, pas celle de son ajout. Le chemin parcouru (de l'entrée vers la cible) est calculé
à partir des seuls relevés de l'analyste.

### F. Clore

Une thèse se ferme (`CLOSE`, `macro.outcome` gagnée, perdue ou non concluante, `macro.closure`) :

- quand la cible est atteinte ou l'événement résolu ;
- quand l'invalidation est touchée ;
- **avant l'invalidation** quand les piliers ont cédé : si les raisons pour lesquelles la thèse a été ouverte ont
  disparu, ce qui reste est un autre pari, qui n'a pas été analysé ;
- quand le gain restant ne paie plus le risque restant (une publication majeure à venir, peu de chemin restant) ;
- à l'échéance, sans prolongation implicite : prolonger est une décision écrite au journal.

La **note de clôture** dit le résultat chiffré, **ce qui a fait le travail** (ou ce qui a cédé), si le chemin a
d'abord testé la thèse et à quelle distance de l'invalidation, et ce que le cas apprend. Une thèse close est figée ;
la reprendre, c'est ouvrir un nouveau sujet.

### G. Le lien avec les tickers

Une thèse par ticker qui exprime une thèse macro le dit (`subject` sur la thèse ou la revue). La fiche macro liste
alors ses expressions analysées, et la thèse par ticker n'a plus à refaire la macro : elle reprend la thèse macro
comme moteur et se concentre sur l'instrument (carry, positionnement, niveaux, expositions parasites, §5 règle 11).
Une thèse macro sans expression reste utile : elle dit au daily quoi surveiller.

**Des thèses macro aux thèses par ticker.** Une thèse macro ouverte n'est pas une fin : chaque ticker qu'elle
désigne (directement ou par sa classe) est un candidat « à analyser » dans la vue des thèses (§16). Le daily en
analyse au plus un par jour, le weekly au plus deux : les mieux classés d'abord, en thèse par ticker complète
(kind `these`, `subject` de la thèse macro, gabarit §6, contradicteur). Un ticker que la thèse désigne mais que
l'Edge Finder ou la foule contredisent reste analysable : le désaccord est une preuve CONTRE à peser, pas un veto.

### H. Le daily, le weekly et le registre

Le daily (§14, section 6) passe chaque thèse macro ouverte et lui laisse une entrée de journal quand le jour lui a
fait quelque chose ; il ouvre au plus deux thèses macro par jour, celles qui ont leur minimum (§15 A) et la relecture
du contradicteur. Le weekly les revoit toutes. Le registre est l'onglet **Thèses** de l'orchestrateur (§16)
(`GET /api/theses_macro`, fiche `GET /api/theses_macro/{subject}`, outils MCP `macro_theses` et
`analysis_memory` avec `subject`).

## 16. La vue des thèses : une seule page, classée

Toutes les thèses se lisent au même endroit, onglet **Macro › Thèses** (`GET /api/theses/board`) : thèses macro,
tickers qu'elles désignent, analyses par ticker, thèses du Hub. Une ligne par ticker. Le fil complet des analyses
(daily, weekly, revues) reste accessible depuis cette page.

**Étapes**, dans l'ordre du classement :

1. **prendre** : la dernière analyse du ticker décide PRENDRE (et n'a pas dépassé son horizon) ;
2. **attendre** : ATTENDRE, même condition ;
3. **à analyser** : une thèse macro ouverte désigne le ticker (ou une thèse du Hub le porte) et il n'a pas
   d'analyse, ou son analyse est plus ancienne que la thèse macro ;
4. **à revoir** : PRENDRE ou ATTENDRE dont l'horizon est passé ;
5. **écartée** : la dernière analyse dit NE PAS PRENDRE ou PAS DE THÈSE.

**Trois lectures**, prises telles quelles, chacune d'accord, en désaccord ou muette pour le sens retenu (celui de
l'analyse, sinon de la thèse du Hub, sinon de la thèse macro) :

- **macro** : une thèse macro ouverte désigne ce ticker dans ce sens (désaccord : dans l'autre sens) ;
- **Edge Finder** : le signe du score du Hub va dans le sens (muet à 0) ;
- **foule** : la part de la foule retail dans notre sens est sous 50 % (désaccord au-dessus) ; à partir du seuil
  du plan (`retail_foule_max_pct`, 70 %), la ligne est marquée « bloque ».

**Classement** : étape, puis accords moins désaccords, puis « bloque » en dernier, puis la note du contradicteur,
puis la force du score Edge Finder. Aucun chiffre n'est fabriqué : le classement ordonne, il ne note pas. Il dit
**quoi analyser d'abord**, jamais quoi trader : seule une thèse par ticker PRENDRE, notée 75 ou plus, avec ses
niveaux, entre au desk (plan, étape 4).

## Historique

- **0.7 — 2026-12-02** : vue unique des thèses (§16) : thèses macro, tickers désignés, analyses par ticker et
  thèses du Hub sur une page, classées par étape puis par accords entre trois lectures ; expressions par classe
  (EUR/XXX) ; le daily et le weekly analysent les tickers « à analyser » les mieux classés (§15 G).

- **0.6 — 2026-12-02** : thèses macro sans ticker (§15) : trois formes (résolution, convergence, maintien),
  minimum d'ouverture plus léger qu'un PRENDRE, règles de formulation, registre des preuves cumulatif, journal,
  clôture motivée, expressions par ticker ; daily et weekly les revoient et en ouvrent (§14).
- **0.5 — 2026-11-30** : daily et weekly macro (§14) : notes générales sans instrument, gabarits, position du
  jour liée aux thèses et analyses en cours, catalogue des articles de Research (§12), rédaction planifiée.
- **0.4 — 2026-11-30** : garde de fraîcheur lue en premier (une donnée périmée ne prouve rien, une thèse qui en
  dépend ne peut pas être PRENDRE) ; analyse ex ante, thèses qui émergent des rapports ; niveaux portés par la thèse.
- **0.3 — 2026-11-30** : mémoire des analyses (§11) : lecture préalable, section 0 « Depuis la dernière
  analyse », règle de cohérence, points de suivi, enregistrement dans l'orchestrateur, bilan. Grille : critère
  « Continuité ». Interdits : revirement sans fait nouveau, amnésie.
- **0.2 — 2026-11-30** : circuit de raisonnement en huit étapes (ingestion en texte intégral, régime, circuits
  d'interconnexion, zones, actifs, modèles, filtres négatifs, décision). Le carry devient un facteur principal
  conditionné (§4), retiré des interdits. Argumentation rédigée en rapport par zone et par actif (§3). Tableau
  POUR / CONTRE final avec poids, « déjà pricé » et résultat (§8). Fiches de facteurs FX, matières premières,
  indices. Edge Finder pris dans sa dernière version (3.0). Filtres négatifs COT, retail, saisonnalité. Grille
  rééquilibrée.
- **0.1 — 2026-11-30** : première version. Diagnostic, question centrale, douze règles, interdits, deux rôles,
  grille sur 100, gabarit, sources.
