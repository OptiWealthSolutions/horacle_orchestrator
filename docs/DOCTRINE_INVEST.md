# Doctrine d'investissement : analyser une entreprise

Version 1.0. Méthode des notes de recherche actions d'Horacle Capital, codifiée à partir des notes NVIDIA et
Bloom Energy (décembre 2026). Page : **Investissement › Doctrine** (`#investissement/doctrine_invest`). Notes
publiées : **Investissement › Analyses** (`#investissement/equity`). Elle complète la veille hebdomadaire
(`docs/VEILLE_ENTREPRISES.md`) : la veille repère, la note décide.

## 1. Ce qu'est une note

Une note répond à une seule question : **à quel prix, avec quelle taille et à quelles conditions détenons-nous ce
titre ?** Tout le reste sert cette réponse. Une note qui finit sans prix d'achat, sans taille ou sans condition de
sortie n'est pas terminée.

Cinq principes.

- **Deux avis séparés.** L'avis sur l'entreprise et l'avis sur le prix ou le calendrier se donnent séparément (« positive sur l'entreprise, prudente sur le calendrier » ; « positive sur la thèse, exigeante sur le prix »). Une excellente entreprise peut être un mauvais achat aujourd'hui.
- **Des chiffres sourcés.** Cours, fondamentaux, états financiers, actionnariat, prix d'entrée et simulations viennent de Capitalis. Régime macro et biais de marché viennent du Horacle Hub. Presse et recherche viennent de la Research Platform et de sources datées. Aucun chiffre inventé, aucun chiffre arrondi pour arranger la lecture.
- **Le prix d'abord comme hypothèse.** On ne demande pas « combien vaut l'entreprise ? » mais « que suppose le cours, et est-ce crédible ? ». Le DCF inversé est l'outil central.
- **Le risque décide de la taille.** La taille se déduit de la perte de queue simulée, jamais de la conviction.
- **Rester sur un terrain maîtrisé.** Pas d'idée lointaine, pas de pari sur une technologie qu'on ne sait pas expliquer en trois phrases.

## 2. Quand écrire ou mettre à jour une note

| Déclencheur | Action |
|---|---|
| Une idée de la veille hebdomadaire passe en « à approfondir » | Note complète |
| Un titre suivi perd plus de 25 % depuis son plus haut annuel | Note complète ou mise à jour de la valorisation |
| Publication trimestrielle d'une ligne détenue | Mise à jour du tableau de suivi (section 6) |
| Un seuil du tableau de suivi est franchi | Mise à jour et décision écrite |
| Événement de gouvernance, juridique ou réglementaire | Mise à jour des sections 1 et 6 |

## 3. Le plan imposé

Six sections, toujours dans cet ordre, précédées d'un encadré.

### Encadré de tête

Deux paragraphes et un tableau de chiffres clés.

- **Notre lecture** : ce qu'est l'entreprise aujourd'hui, ce qui a changé, d'où vient la décote ou la prime. Quatre ou cinq phrases.
- **Notre position** : les deux avis, la valeur centrale et l'écart au cours, le risque conseillé et la façon de construire la ligne.
- **Tableau clés** : cours de référence, capitalisation, plus bas et plus haut sur 52 semaines, P/E attendu, trésorerie ou dette nette, bêta, objectif moyen des analystes (avec leur nombre), valeur centrale Horacle, zone d'entrée Capitalis, zone d'achat Horacle si elle diffère, risque conseillé.

### Section 1. L'entreprise, sa gouvernance et sa demande

- **Comment elle gagne de l'argent** : ce qu'elle vend, à qui, ce qui crée la barrière à l'entrée, le poids du segment principal, le dernier trimestre et la prévision de la direction.
- **Gouvernance** : faits datés, scores de risque (audit, conseil), actionnariat institutionnel et part des dirigeants. Conclure : motif de vente ou non, et effet sur la taille de position.
- **La demande et ses fluctuations** : qui achète, comment ces clients financent leurs achats, ce qui peut casser la demande. Relier explicitement à la section 4 (le lien entre demande et coût du crédit).
- **Secteurs rattachés** : tableau de la chaîne de valeur (P/E attendu, croissance du CA, marge opérationnelle, repli depuis le plus haut). Retenir une ou deux idées au plus, présentées comme complément, jamais à la place.
- **Graphique** : cours sur trois ans, moyenne mobile 200 jours, zone d'entrée Capitalis.

### Section 2. Ratios financiers face au secteur

- **Panel** : cinq à sept pairs comparables par le modèle économique. Exclure un pair dont les comptes faussent les multiples (devise, résultat négatif) et le dire en source.
- **Mesures** : P/E attendu, VE/EBITDA, prix/ventes, marge brute, marge opérationnelle, rentabilité des fonds propres, dette/fonds propres, croissance du CA, bêta ; ratio de liquidité pour une entreprise endettée. Toujours la médiane des pairs en dernière colonne.
- **Trois lectures** : la valorisation relative, la trajectoire des marges (premier indicateur suivi), la qualité du résultat (flux de trésorerie disponible contre bénéfice).
- **Graphique** : CA et résultat opérationnel annuels, CA et marges trimestriels.

### Section 3. Valorisation

Trois méthodes, toujours les trois, sur les données Capitalis (Capitalis n'a pas de moteur DCF : le calcul se fait
sur ses données).

**Scénarios de bénéfice et de multiple.** Une grille de trois bénéfices par trois multiples.

- Entreprise rentable et stable : BPA attendu, BPA moins 25 %, BPA moins 50 % ; multiples de crise, médiane des pairs, prime de qualité. Valeur à douze mois = BPA × P/E.
- Entreprise en début de rentabilité : BPA du prochain exercice, puis croissance nulle, modérée ou forte sur deux ans ; multiple de sortie autour de la médiane des pairs ; valeur actuelle = BPA à trois ans × P/E ÷ (1 + r)³.
- La **valeur centrale** est la case retenue (scénario prudent sur le bénéfice, multiple des pairs). Écrire en clair ce que le cours actuel suppose dans la grille.

**DCF inversé.** Chercher la croissance annuelle du flux sur cinq ans qui justifie exactement la valeur
d'entreprise.

| Paramètre | Règle |
|---|---|
| Flux de départ | Flux de trésorerie disponible sur douze mois ; flux opérationnel s'il est proche de zéro |
| Valeur d'entreprise | Capitalisation moins trésorerie nette (ou plus dette nette) |
| Années 1 à 5 | Croissance g, l'inconnue |
| Années 6 à 10 | Croissance ramenée linéairement de g à 3 % |
| Valeur terminale | Croissance de 3 % à perpétuité |
| Taux d'actualisation | 10 ans US plus 6 points ; plus élevé si le bêta dépasse 3 |

Donner g pour trois taux (central ± 1 point) et la juger face à la dynamique réelle (croissance du CA, prévision).
Une exigence modeste face à la dynamique signale un risque intégré plutôt qu'une surévaluation.

**Synthèse des fourchettes.** Graphique en barres horizontales : plus bas et plus haut sur 52 semaines, objectifs
des analystes (bas, haut, moyenne), scénarios Horacle (case la plus basse, la plus haute, valeur centrale),
Monte-Carlo à sauts sur un an (quantiles 5 % et 95 %, médiane), avec le cours et la zone d'entrée Capitalis.

**Asymétrie.** Rapport entre le gain vers la valeur centrale et la perte vers le scénario défavorable.

| Asymétrie | Décision |
|---|---|
| 1,5 ou plus (à une décimale) | Achat possible dès maintenant, une demi-position |
| Entre 1 et 1,5 | Achat au repli seulement, vers la zone d'entrée |
| Sous 1, ou valeur centrale sous le cours | Aucun achat au-dessus du haut de la ligne centrale de la grille : c'est la zone d'achat Horacle |

### Section 4. Régime macro

- **Le régime** : croissance et inflation selon le Hub (percentiles), trajectoire attendue de la Fed et pricing, taux à 10 ans. Mêmes règles de lecture que la doctrine d'analyse macro (`docs/DOCTRINE_ANALYSE.md`, §3).
- **La transmission** : par quels canaux le régime touche ce titre (actualisation des bénéfices futurs, coût de la dette propre, financement des clients, multiple).
- **Le test** : rendement mensuel moyen annualisé du titre et du Nasdaq 100 selon la variation du 10 ans sur les trois mois précédents (baisse de plus de 25 pb, stable, hausse de plus de 25 pb), régime connu au début du mois, sans information future. Le résultat peut nuancer l'intuition : le dire (cas Bloom, dont la performance vient de ses commandes et non des taux).
- **Les signaux** : trois ou quatre signaux mesurables qui diraient que le régime redevient favorable, chacun avec un seuil. Ils alimentent le tableau de suivi.

### Section 5. Simulations de Monte-Carlo et risque conseillé

- **Modèles** : au moins quatre dans Capitalis, sur un an : mouvement brownien, sauts de Merton, volatilité stochastique de Heston, historique filtré par un GARCH (FHS). Les lire pour le risque, pas pour le rendement : la tendance estimée sur l'historique d'un titre qui a monté est trop haute.
- **Tableau** : probabilité de gain, rendement médian, VaR 95 %, CVaR 95 %, repli médian en cours de route.
- **Exclure un modèle** quand son biais est identifiable (FHS qui rééchantillonne une période de hausse) et l'écrire.
- **Taille** : la perte de queue d'une ligne est limitée à **2 % du portefeuille**. Exposition maximale = 2 % ÷ CVaR 95 % à un an des modèles retenus. Retenir le bas de la fourchette, puis l'abaisser si la gouvernance ou le bilan l'exigent. Vérifier la VaR à un jour de la ligne en part du portefeuille.
- **Construction** : en tranches, chaque tranche avec un déclencheur écrit (prix, signal macro, preuve d'exécution). Jamais « on renforcera si ça baisse » sans niveau.
- **Invalidation** : trois conditions de sortie mesurables, fondées sur l'entreprise (marge, chiffre d'affaires, flux, juridique), pas sur le cours.

### Section 6. Conclusion et suivi

Un paragraphe de conclusion (ce qu'on achète, à quel prix, d'où vient le risque), puis le **tableau de suivi** :
indicateur, niveau actuel, seuil, action. Les actions possibles sont limitées à : première tranche, seconde moitié
ou reste de la position, report des achats, réduction de moitié, sortie. Chaque signal de la section 4 et chaque
condition d'invalidation de la section 5 y figurent.

## 4. Rédaction

- Français simple, phrases courtes, première personne du pluriel. Liaisons naturelles (« En effet », « De plus », « En revanche »). Pas de suite de mots-clés, pas de tournure de machine.
- Pas de tiret long, ni dans le texte ni dans les graphiques.
- Une amorce en gras dans un paragraphe devient une liste à puces, une amorce par point.
- Pas de citation entre crochets dans le texte : les sources vont toutes à la fin, en liste, sans numéro.
- La note n'est pas datée comme une analyse : elle indique seulement la mise à jour avec les cours de clôture.
- Cinq à sept pages. Un graphique et son tableau sur la même page ; pas de page à moitié vide.
- Chaque graphique et chaque tableau porte sa source (« Source : Capitalis » ou « Calculs Horacle Capital sur… »).

## 5. Fabrication

- **Kit** : `~/Documents/Horacle Capital - Notes de recherche/sources/` : `hc.sty` (Times New Roman, en-tête Horacle Capital, encadré, liste à amorces), `charts.py` (cinq graphiques : cours, financiers, fourchettes, régimes de taux, Monte-Carlo). Compilation XeLaTeX.
- **Données** : extraits Capitalis gardés dans `data/investment/notes_data/` (historiques, états financiers, Monte-Carlo, simulations par modèle).
- **Publication** : le PDF va dans `data/investment/notes/<TICKER>.pdf` (dépôt depuis la page Analyses ou `POST /api/equity/upload?name=<fichier>.pdf`, corps PDF brut). Les chiffres structurés (encadré, panel, grille, DCF inversé, fourchettes, taille, suivi) sont transcrits dans `data/investment/notes/notes.json` : c'est ce qui rend les graphiques interactifs de la page Analyses. Une note sans entrée au manifeste s'affiche en PDF seul.

## 6. Contrôle avant publication

1. Les deux avis (entreprise, prix) sont écrits et distincts.
2. Chaque chiffre a une source ; la grille, le DCF inversé et les fourchettes se recalculent à l'identique.
3. Le cours de référence et la date de clôture sont les mêmes partout.
4. La taille découle de la règle des 2 % ; l'éventuel abattement est justifié.
5. Chaque tranche a un déclencheur ; chaque invalidation est mesurable.
6. Le tableau de suivi reprend tous les signaux et toutes les invalidations.
7. La section macro dit ce que le test historique confirme ou nuance.
8. Aucun tiret long, aucune citation entre crochets, aucune amorce en gras dans un paragraphe.
9. Cinq à sept pages, pas de page à moitié vide.

## 7. Après la publication

- À chaque publication trimestrielle : mettre à jour le tableau de suivi et l'écrire dans le manifeste.
- Un seuil franchi donne une décision écrite le jour même (mise à jour de la note ou note courte), jamais une action silencieuse.
- Une note dont le cours de référence a bougé de plus de 20 % ou qui a plus de trois mois se relit avant tout achat.

## Historique

| Version | Date | Changement |
|---|---|---|
| 1.0 | 2026-12-04 | Première version, tirée des notes NVIDIA et Bloom Energy |
