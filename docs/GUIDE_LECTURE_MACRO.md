# Lire notre travail macro

Ce guide sert à lire ce que les agents produisent, pas à le rédiger (pour cela : `DOCTRINE_ANALYSE.md`). Il se lit en dix minutes. On y revient quand une page semble dense.

## L'idée en une phrase

On ne cherche pas un ticker qui « monte » : on cherche **un endroit où le marché price quelque chose que les données ne justifient pas**, on le formule en question vérifiable, on le suit avec une mesure, et seulement ensuite on choisit le ticker qui exprime le mieux cet écart.

## Le parcours, du matin au trade

Cinq étages. Chacun filtre le précédent ; la plupart des idées s'arrêtent en route, et c'est voulu.

1. **Daily et weekly macro** (onglets du même nom). Ce qui s'est passé, ce qui est pricé, ce qui a changé. Ils ne proposent pas de trade : ils repèrent des écarts (« la hausse BCE de mars monte alors que l'inflation baisse »).
2. **Thèse macro** (onglet Thèses, cartes). Un écart repéré devient une question fermée et datée, avec une mesure, une cible et ce qui l'invaliderait. Exemple : *la probabilité d'une hausse BCE en mars retombera-t-elle sous 40 % d'ici le 5 février ?*
3. **Vue des thèses, classement** (onglet Thèses, tableau du haut). Chaque thèse macro désigne des tickers (EURGBP, ou une classe entière comme EUR/XXX). Le tableau les range : quoi analyser d'abord.
4. **Thèse par ticker** (clic sur une ligne). L'analyse complète d'un instrument : carry, positionnement, niveaux, tableau POUR / CONTRE, contradicteur. Elle décide PRENDRE, ATTENDRE, NE PAS PRENDRE ou PAS DE THÈSE.
5. **Desk**. N'y entre qu'une thèse par ticker PRENDRE, notée 75 ou plus, avec entrée, stop et objectif. La checklist du plan décide de l'exécution.

Règle à garder en tête : **un étage ne saute jamais le suivant.** Une thèse macro n'est pas un trade ; une ligne « à analyser » n'est pas un signal.

## Lire une thèse macro en une minute

Dans cet ordre, et pas autrement :

1. **La question** (en gros). Elle dit ce qui doit se passer, avant quand, et pourquoi (le mécanisme). Si la question vous paraît floue, la thèse l'est.
2. **La mesure** (bandeau gris) : *Entrée* (valeur à l'ouverture), *Dernier relevé* (avec sa date), *Cible*, *Parcouru*. *Parcouru* = la part du chemin faite de l'entrée vers la cible : 0 % au départ, 100 % à la cible, négatif si ça part dans l'autre sens. Regardez toujours la date du relevé : un relevé vieux de trois jours ne dit rien d'aujourd'hui.
3. **L'invalidation**. Ce qui ferait dire « on avait tort ». C'est la ligne la plus importante : une thèse sans invalidation claire ne se perd jamais, donc ne s'apprend jamais.
4. **Le registre des preuves** (bleu = soutient, rouge = contredit). Chaque preuve a une date (celle du fait), un poids de 1 à 3 et un « pricé » (non, partiel, oui : le marché l'a-t-il déjà intégrée ?). Lisez d'abord la colonne rouge : c'est là qu'on voit si la thèse peut casser.
5. **Ce qui changerait l'avis**. Les rendez-vous datés (une réunion, une publication) et le seuil qui ferait bouger la thèse. C'est votre agenda pour cette thèse.
6. **Le journal**. Une ligne par revue : ce qui s'est passé et ce que ça a fait à la thèse. On voit si l'avis tient ou dérive.

## Ce que veulent dire les chiffres

- **Solde** (thèse par ticker et thèse macro) : somme des poids POUR moins somme des poids CONTRE, chaque poids compté entier s'il n'est pas pricé, à moitié s'il l'est en partie, pas du tout s'il l'est. Positif = les preuves penchent pour la thèse. Pour une thèse par ticker, PRENDRE exige un solde d'au moins 3, sans veto.
- **Un solde négatif sur une thèse macro n'est pas une erreur.** Une thèse de convergence parie souvent *contre* ce que le marché croit : les preuves contraires sont nombreuses précisément parce que c'est l'avis dominant. La thèse BCE de mars s'est ouverte à −3, en conviction faible : c'est un pari surveillé, pas une conviction. Ce qui compte est que la mesure aille vers la cible et que l'invalidation ne soit pas touchée.
- **Note du contradicteur** (sur 100). Un second agent, sur un autre modèle, relit avant l'enregistrement : faits exacts, sources, honnêteté du CONTRE. Il a droit à une seule reprise. Sous 75, une thèse par ticker ne peut pas entrer au desk.
- **Conviction** (faible, moyenne, forte) : la force de l'argument. **Risque** (faible, moyen, élevé) : à quel point l'issue peut surprendre. Faible conviction et risque élevé = on suit, on ne mise pas gros.
- **9+ / 9−** : le nombre de preuves de chaque côté. Le nombre ne pèse rien en soi ; le poids et le « pricé » pèsent.

## Lire le classement des opportunités

Une ligne par ticker. De gauche à droite :

- **Rang**. L'ordre dans lequel analyser, pas un score de qualité.
- **Étape** : *prendre*, *attendre*, *à analyser*, *à revoir* (horizon passé), *écartée*. Le classement range par étape d'abord : une analyse PRENDRE passe toujours devant un ticker non analysé.
- **Lectures** : trois pastilles. Bleu plein = d'accord avec le sens ; rouge = en désaccord ; gris = muette.
  - *macro* : une thèse macro ouverte désigne ce ticker dans ce sens ;
  - *EF* : le score Edge Finder du Hub, d'accord si son signe va dans le sens ;
  - *foule* : la part des particuliers positionnés dans notre sens ; d'accord sous 50 % (on joue contre la foule), « bloque » à partir de 70 % (filtre du plan).
- **Accords** : `3 / 0` = trois lectures d'accord, aucune contre. C'est le deuxième critère du classement.
- **Vient de** : la thèse macro qui désigne le ticker, et la classe par laquelle (ex. classe EUR/XXX).

Une classe se déplie : « EUR/XXX short » donne EURGBP short, EURUSD short, EURJPY short… Le classement montre alors **quelle paire porte le mieux l'idée** : souvent celle où l'Edge Finder et la foule vont aussi dans le sens, rarement toutes. Une paire en pointillé sur la carte a au moins une lecture contre : elle reste analysable, le désaccord deviendra une preuve CONTRE dans son analyse.

## Les pièges

- **« À analyser » n'est pas « à trader ».** C'est une file d'attente pour l'analyste.
- **Parcouru n'est pas un gain.** La mesure d'une thèse macro (une probabilité, un écart de taux) n'est pas le prix du ticker. On peut avoir raison sur la BCE et perdre sur EURGBP si la livre fait pire.
- **Avoir raison pour une autre raison.** Si la BCE monte en février, la probabilité de mars baisse : la mesure atteint la cible sans que la thèse ait eu raison. La clôture dira « non concluante ». Lisez toujours la note de clôture, pas seulement l'issue.
- **Une mesure fragile.** Un marché prédictif peu liquide peut bouger de cinq points sur une seule journée. Le registre le dit (ligne « mesure ») ; ne surinterprétez pas un relevé isolé.
- **Le registre ne s'efface pas.** Une preuve qui a mal vieilli reste ; la preuve contraire s'ajoute à côté. C'est voulu : on voit ce qu'on croyait et quand.
- **Thèses du Hub et nos thèses.** Les thèses du Hub sont produites par le Hub chaque matin, avec ses propres règles. Nos thèses suivent la doctrine. Elles cohabitent sur la même page, elles ne se valent pas automatiquement.

## La routine

**Le matin, dix minutes.**

1. Daily macro : la phrase du jour, puis la section 0 (points échus tranchés), puis la « Position du jour ».
2. Thèses : les points échus en bas de page, puis les cinq premières lignes du classement.
3. Une thèse macro dont la mesure a bougé : ouvrir la fiche, lire la dernière ligne du journal.

**Le week-end, trente minutes.**

1. Weekly macro : le bilan des analyses de la semaine (qui a eu raison, qui a eu tort, pourquoi).
2. Chaque thèse macro ouverte : la mesure a-t-elle avancé ? Une invalidation approche-t-elle ? L'échéance ?
3. Les thèses closes de la semaine : la note de clôture. C'est là qu'on apprend.

## Cinq questions devant une thèse

1. Que doit-il se passer, et avant quand ?
2. Qu'est-ce qui prouverait qu'on a tort, et le verrait-on à temps ?
3. Qu'est-ce que le marché price déjà, et en quoi pensons-nous différemment ?
4. La meilleure preuve CONTRE est-elle prise au sérieux ?
5. Par quel ticker cela passe-t-il, et ce ticker ne porte-t-il pas un autre risque plus gros ?

Si une thèse ne répond pas clairement à l'une d'elles, c'est un point à soulever avec l'agent à la prochaine revue.

## Glossaire

- **Pricé** : ce que le marché anticipe déjà dans les prix (une hausse de taux pricée à 55 % = le marché la juge un peu plus probable que non).
- **Convergence** : thèse qui parie qu'une mesure va rejoindre une cible (le pricing va se corriger). **Résolution** : thèse qui parie sur l'issue d'un événement (oui ou non). **Maintien** : thèse qui parie qu'un état va durer contre ce que le marché attend.
- **Expression** : le ticker (ou la classe de tickers) par lequel une thèse macro se traduit en trade possible.
- **Classe EUR/XXX** : l'euro contre toutes les devises suivies. **XXX/JPY** : toutes les devises contre le yen.
- **Invalidation** : le fait qui met fin à la thèse.
- **Contradicteur** : l'agent relecteur, sur un autre modèle, qui note la thèse avant enregistrement.
- **Point de suivi** : un rendez-vous daté qui confirmera, infirmera ou rendra caduque une partie de la thèse.
- **Edge Finder** : score de biais par instrument calculé par le Hub (tendance, COT, saisonnalité, carry…), repris tel quel.
- **Foule retail** : la part des particuliers acheteurs (FXSSI, via le Hub). On la lit à contre-courant.
