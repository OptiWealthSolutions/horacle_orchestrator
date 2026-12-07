# Doctrine d'investissement d'Horacle Capital

Version 0.1, projet du 5 décembre 2026, à valider. Elle remplace la spécification Socle & Régimes
(`STRATEGIE_SPEC.md` v1.0, règles R1 à R24), `WORKFLOW_STOCK_PICKING.md`, `DOCTRINE_INVEST.md` (v1.0),
`VEILLE_ENTREPRISES.md`, le guide d'analyse qualitative de Capitalis et la politique de change du 29 octobre 2026.
Les passages **(à fixer)** attendent une décision ; les passages **(proposition)** sont à confirmer.

Elle est soumise à la doctrine générale (G-1, G-2). Les règles gardent les numéros R1 à R24 du Socle, pour que le
code et les rapports mensuels qui les citent restent lisibles ; les règles nouvelles sont numérotées I-1, I-2…
Les seuils chiffrés vivent dans `config.yaml` du Socle ; en cas d'écart, la doctrine fait foi et le fichier est
corrigé.

## 1. Périmètre et objectif

- **I-1.** La doctrine couvre les comptes IBKR M et C. Ils portent les mêmes positions, en proportion de leur
  capital : une décision vaut pour les deux.
- **I-2.** Objectif : 9 à 10 % par an, plancher de 4,5 % par an sur dix ans ; ambition 15 % par an avec 10 % de
  volatilité (doctrine générale, §3). Investisseur en euros. Toute ligne est négociable chez IBKR.
- **I-3.** Aucun ordre automatique : le Socle propose, Léo valide (P7).

## 2. Philosophie

1. **Construction avant sélection.** La répartition entre rôles décide l'essentiel du résultat.
2. **Exclure plutôt que prédire.** On écarte ce qui n'a aucune chance au lieu de deviner l'avenir.
3. **Qualité mesurable à prix plafonné.** Rentabilité du capital élevée, payée sous un prix calculé d'avance.
4. **Le prix comme hypothèse.** On ne demande pas combien vaut l'entreprise, mais ce que suppose le cours, et si
   c'est crédible.
5. **Deux avis séparés.** L'avis sur l'entreprise et l'avis sur le prix se donnent séparément : une excellente
   entreprise peut être un mauvais achat aujourd'hui.
6. **Règles écrites avant l'argent**, et méthode tenue pendant les années de retard, sauf si le critère d'échec
   est atteint (R24).
7. **Un terrain maîtrisé.** Pas de pari sur une technologie qu'on ne sait pas expliquer en trois phrases.

## 3. Architecture du portefeuille

| Bloc | Poids | Contenu |
|---|---|---|
| Base | 70 % | Croissance 40 % (dont au moins 20 % en producteurs d'énergie) ; antifragile : or 25 % ou obligations 30 % selon le régime ; cash le reste |
| Satellites | 30 % (40 % au plus) | Zéro à trois poches actives selon le quadrant |

- **R1.** La base pèse au moins 60 % et n'est modifiée que par ses propres règles.
- **R2.** Les satellites ne dépassent jamais 40 %.
- **R3.** Au moins 20 % du rôle croissance est investi en producteurs d'énergie.

## 4. Le régime : les quadrants de Gave

Le régime du portefeuille vient des seuls quadrants de Gave (décision du 5 décembre 2026). Deux signaux, vérifiés le
premier jour ouvré de chaque mois, sur des clôtures de fin de mois :

- signal énergie : +1 si S&P 500 / WTI est au-dessus de sa moyenne mobile de 84 mois, sinon −1 ;
- signal monnaie : +1 si l'indice de rendement total de l'obligation US à 10 ans / or est au-dessus de sa moyenne de
  84 mois, sinon −1.

| Signal énergie | Signal monnaie | Quadrant |
|---|---|---|
| +1 | +1 | Boom déflationniste |
| +1 | −1 | Boom inflationniste |
| −1 | +1 | Bust déflationniste |
| −1 | −1 | Bust inflationniste |

- **R4.** Poche antifragile de la base : or (25 %) si le signal monnaie vaut −1, obligations (30 %) s'il vaut +1 ;
  jamais les deux.
- **R5.** La bascule s'exécute à la fin du mois du signal.
- **R6.** Le quadrant choisit la poche satellite active (§6).
- Le ratio S&P 500 / or sous sa moyenne de 84 mois est une alerte, pas une règle. La version en euros des signaux est
  calculée et journalisée sans être utilisée, tant qu'un backtest ne la justifie pas.

## 5. Les rôles et leur mise en œuvre

Le portefeuille manipule des rôles (croissance, cash, or, obligations, énergie), pas des produits. Mode A
(multi-actifs) : ETF actions monde ou panier d'actions, fonds monétaire, ETC or physique, ETF d'État zone euro 7-10
ans. Mode B (100 % actions), tant que les autorisations IBKR du mode A manquent :

- **R7.** Un titre n'entre dans le panier « or » que si, sur 36 mois, sa corrélation avec l'or est d'au moins 0,60 et
  son bêta au marché actions d'au plus 0,70 ; le panier est ajusté en volatilité, le reste en cash.
- **R8.** Au moins trois noms par sous-panier (redevances, minières).
- **R9.** En bust déflationniste, le rôle obligations est 100 % cash (aucune action ne protège dans ce régime).

## 6. Les poches satellites

| Quadrant | Poche active | Secteurs privilégiés |
|---|---|---|
| Boom déflationniste | Qualité-croissance | Technologie hors spéculation, santé, consommation à pouvoir de prix, logiciels |
| Boom inflationniste | Actifs réels | Énergie, matériaux, minières, redevances, industriels, émergents |
| Bust inflationniste | Défense | Énergie, redevances or, cash |
| Bust déflationniste | Défensif | Consommation de base, santé, cash |

- **R10.** La poche qui devient inactive est vendue en quatre tranches hebdomadaires ; le produit va en cash jusqu'à
  ce que la nouvelle poche soit construite.

## 7. Univers et repérage

- **I-4. Univers.** Actions cotées dans les pays développés (États-Unis, Europe, Canada, Japon), capitalisation d'au
  moins 2 Md€, volume quotidien moyen d'au moins 5 M€. Banques et assurances hors grille.
- **I-5. Domaines de recherche** : photonique ; quantique ; IA et semi-conducteurs ; serveurs et datacenters ;
  énergie et nucléaire ; matières premières critiques ; défense et spatial ; robotique et industrie ; cybersécurité ;
  santé (medtech et outils de la biologie) ; logiciels d'infrastructure (données, cloud) ; eau et réseaux ; paiements
  et infrastructures de marché.
- **I-6. Veille hebdomadaire.** Chaque dimanche, deux ou trois entreprises au plus, sur au moins deux domaines
  différents, jamais une ligne détenue ni une proposition récente. La veille repère ; elle ne décide pas. Une idée
  retenue passe à l'admission (§8).

## 8. L'admission : la porte du Socle

Une entreprise n'est candidate à l'achat que si le Socle l'admet (décision du 5 décembre 2026 : le Socle admet, la
note décide).

- **Filtres éliminatoires** (un seul exclut) : dette nette / EBITDA supérieure à 3 ; couverture des intérêts
  inférieure à 5 ; flux de trésorerie disponible négatif deux années sur les trois dernières ; nombre d'actions en
  hausse de plus de 3 % par an sur trois ans.
- **Grille de qualité sur 10** : ROCE moyen sur 5 ans supérieur à 15 % (un point de plus au-delà de 25 %) ; marge
  brute supérieure à 40 % ; marge opérationnelle supérieure à 15 % ; conversion du résultat en flux supérieure à
  80 % ; couverture des intérêts supérieure à 15 ; croissance du BPA d'au moins 10 % par an sur 5 ans ; croissance du
  chiffre d'affaires d'au moins 5 % par an ; PEG d'au plus 1,5 ; VE / EBIT d'au plus 12 (20 si le ROCE dépasse 25 %).
  Secteurs à faibles marges structurelles : seuils remplacés par le quartile supérieur du secteur. Cycliques notés
  sur la moyenne de 8 ans, jamais sur le pic.
- **R11.** Admission si la note atteint 7 sur 10 sans éliminatoire. **R12.** Sortie si la note tombe sous 5 ou si la
  thèse est invalidée.
- **R13.** Prix plafond des satellites : P/E du mois au plus égal à sa propre médiane sur 60 mois (BPA normalisé sur
  8 ans pour un cyclique) ; à défaut de 36 mois de P/E positif, le prix maximal calculé (plus bas du prix PEG, du prix
  VE / EBIT et du prix au rendement de flux), et la ligne à demi-poids. Jamais d'achat au-dessus.
- **R14.** Classement des admis par score composite (qualité 50 %, décote sous le prix maximal 30 %, momentum 12-1
  mois 20 %) ; une ou deux entreprises au plus par secteur.

## 9. La décision : la note de recherche

Une entreprise admise ne s'achète qu'après une note complète. La note répond à une seule question : à quel prix, avec
quelle taille et à quelles conditions détenons-nous ce titre ? Une note sans prix d'achat, sans taille ou sans
condition de sortie n'est pas terminée.

- **I-7. Déclencheurs.** Une idée admise à approfondir ; un titre suivi qui perd plus de 25 % depuis son plus haut
  annuel ; un seuil du tableau de suivi franchi ; un événement de gouvernance, juridique ou réglementaire.
- **I-8. Plan imposé**, précédé d'un encadré (notre lecture ; notre position avec les deux avis ; tableau des
  chiffres clés) :
  1. **L'entreprise** : comment elle gagne de l'argent, sa demande et ce qui peut la casser, sa chaîne de valeur,
     et l'examen qualitatif en cinq piliers notés : avantage durable (25 %), qualité du modèle (25 %), direction
     (20 %), position concurrentielle (15 %), gouvernance et risques comptables, juridiques et réglementaires (15 %).
     Chaque pilier sans preuve sourcée est « inconnu », jamais noté par défaut.
  2. **Ratios face aux pairs** : cinq à sept pairs comparables par le modèle économique, médiane en dernière
     colonne ; valorisation relative, trajectoire des marges, qualité du résultat.
  3. **Valorisation**, toujours les cinq outils : grille bénéfice × multiple (trois par trois) et sa valeur centrale ;
     DCF inversé (croissance du flux sur 5 ans qui justifie la valeur d'entreprise, retour linéaire vers 3 % des
     années 6 à 10, actualisation au taux 10 ans US plus 6 points, trois taux) ; Monte-Carlo, lu pour le risque et
     pas pour le rendement ; prix plafond du Socle (R13) ; comparaison au panel.
  4. **Régime et transmission** : le quadrant de Gave, puis le test de transmission des taux au titre (rendement
     mensuel annualisé du titre et du Nasdaq 100 selon la variation du 10 ans sur trois mois, sans information
     future), et trois ou quatre signaux mesurables qui diraient que le contexte redevient favorable.
  5. **Risque et taille** (§10) : au moins quatre modèles de simulation (brownien, sauts, Heston, historique filtré),
     un modèle exclu quand son biais est identifiable et dit.
  6. **Conclusion et suivi** : ce que nous achetons, à quel prix, d'où vient le risque, et le tableau de suivi.
- **I-9. Asymétrie** (gain vers la valeur centrale ÷ perte vers le scénario défavorable) : 1,5 ou plus, achat possible
  dès maintenant ; entre 1 et 1,5, achat au repli seulement, vers la zone d'entrée ; sous 1, ou valeur centrale sous
  le cours, aucun achat au-dessus du haut de la ligne centrale de la grille.
- **R20.** La thèse décrit ce que l'entreprise sera dans 18 mois, pas son dernier trimestre.

## 10. Taille et pondération

- **I-10.** Taille d'une ligne : la plus petite de trois limites : 5 % du portefeuille total (R15) ; 2 % du portefeuille
  divisé par la CVaR 95 % à un an des modèles retenus ; le poids que donne la pondération de la poche. Abaissée encore
  si la gouvernance ou le bilan l'exigent, avec la raison écrite.
- **R15.** Secteur plafonné à 10 % des satellites ; plancher de 1 % par ligne.
- **I-11.** Pondération dans une poche : HRP sur 36 mois de rendements, covariance rétrécie (Ledoit-Wolf) ; repli :
  inverse de la volatilité. Base et blocs : poids fixes, aucune méthode statistique n'ayant battu les poids égaux.

## 11. Entrer

- **R16.** Si l'indice actions monde clôture le mois sous sa moyenne de 10 mois, aucun nouvel achat dans les
  satellites.
- **R18.** Conditions d'achat simultanées : admis (R11), sous le prix plafond (R13), au-dessus de sa moyenne de 10 mois
  ou à plus de 20 % sous le prix maximal, R16 non déclenchée, asymétrie conforme (I-9).
- **R19.** Entrée en quatre tranches égales, une par semaine ; si une condition de R18 tombe pendant l'entrée, les
  tranches restantes sont annulées.
- **I-12. Achat en une fois après une forte baisse** (décision du 5 décembre 2026). Quand le Nasdaq 100 a fortement
  baissé sur le mois écoulé, la ligne s'achète en une seule fois. Le seuil de baisse et le délai sont **(à fixer)**
  par une étude de la littérature et un test sur l'historique (engagée). Pour concilier la règle avec P6 : la baisse se
  mesure sur un mois, et l'achat attend 48 heures après la séance de plus forte baisse.
- **Pas de décision à chaud** (P6) : aucun achat le jour où l'indice perd plus de 3 %, ni dans les 48 heures qui
  suivent une information sur le titre.

## 12. Suivre et sortir

- **I-13. Trois sorties, cumulatives** (décision du 5 décembre 2026) :
  1. **invalidation fondamentale** : trois conditions mesurables écrites dans la note (marge, chiffre d'affaires,
     flux, juridique), jamais fondées sur le cours ;
  2. **stop de prix large, fondé sur la volatilité du titre** : **(à fixer)**, proposition : clôture hebdomadaire à
     plus de 3 ATR(14) hebdomadaires sous le plus haut atteint depuis l'entrée ;
  3. **filtre de tendance** (R17) : une ligne qui clôture le mois sous sa moyenne de 10 mois est en alerte (pas de
     renforcement, revue de thèse) ; vendue si, en plus, sa note a baissé ou sa thèse est invalidée.
- **I-14. Tableau de suivi** : indicateur, niveau actuel, seuil, action. Actions possibles : première tranche, reste
  de la position, report des achats, réduction de moitié, sortie. Chaque signal de la section 4 de la note et chaque
  invalidation y figurent.
- **I-15. Revue tous les 90 jours** de chaque ligne détenue, et à chaque publication trimestrielle. Un seuil franchi
  donne une décision écrite le jour même. Une note dont le cours de référence a bougé de plus de 20 % ou qui a plus de
  trois mois se relit avant tout achat.

## 13. Rééquilibrer

- **R21.** Base : contrôle mensuel ; rééquilibrage seulement si un rôle sort d'une bande de ± 20 % relatifs autour de
  sa cible ; bascule R5 immédiate.
- **R22.** Satellites : revue annuelle ; une ligne est allégée au-delà de 1,5 fois son poids cible ou de 5 % du total.
- **R23.** Apports, dividendes et produits de vente vont d'abord au rôle le plus en retard sur sa cible, avant toute
  vente.

## 14. Le change (proposition tirée de l'étude du 29 octobre 2026)

- **I-16.** Pas de couverture de change, ni permanente ni tactique : elle coûte environ 1,4 % par an sur le dollar et
  retire l'effet amortisseur du dollar en crise ; aucune règle de timing testée ne rapporte.
- **I-17.** Une seule conversion, au moment d'acheter, du montant nécessaire plus environ 3 %. Les ADR se gardent tels
  quels : leur risque de change est celui de la devise d'origine. Le produit d'une vente reste dans sa devise jusqu'au
  prochain achat ; on ne reconvertit que pour un retrait, ou si le cash d'une devise dépasse 10 % du compte deux
  contrôles mensuels de suite.
- **I-18.** Si l'exposition économique au dollar dépasse 70 % du portefeuille, on la réduit au rééquilibrage suivant
  par des lignes européennes, sans couvrir.
- **I-19.** Le contrôle mensuel sépare la performance des actions et celle du change. Si l'EUR/USD bouge de plus de
  11 % sur 12 mois, l'étude est refaite.

## 15. Garde-fous avant chaque ordre

Un ordre est bloqué si une seule réponse est « oui » :

| Contrôle | Règle |
|---|---|
| L'achat suit-il une hausse de plus de 50 % sur 6 mois sans note recalculée ? | R18, I-15 |
| Une règle écrite est-elle contournée ? | G-3 |
| Dette nette / EBITDA supérieure à 3, ou couverture inférieure à 5 ? | §8 |
| Renforcement d'une ligne dont la thèse est invalidée ? | P5 |
| Or et obligations dans la poche antifragile ? | R4 |
| Prix au-dessus du plafond ? | R13 |
| Ligne au-dessus de sa taille maximale, ou secteur au-dessus de 10 % des satellites ? | I-10, R15 |
| Changement de méthode sans critère d'échec atteint ? | R24 |
| Indice en baisse de plus de 3 % aujourd'hui, ou information de moins de 48 heures ? | P6 |
| Argent nécessaire dans les deux ou trois ans placé en satellites ? | I-20 |

Chaque ordre validé est écrit au journal (P8).

## 16. Risque et critère d'échec

- **I-20.** L'argent nécessaire dans les deux ou trois ans n'est jamais en satellites : il reste dans le cash et
  l'antifragile de la base.
- **I-21.** Budget de risque : pire chute de −15 % en scénario médian, −25 % tolérée dans le mauvais cas sur dix.
  L'objectif (central, plancher, ambition) se recalcule chaque année par bootstrap par blocs de 12 mois réels depuis
  1972.
- **R24. Critère d'échec** : si le rendement annualisé sur 5 ans glissants passe sous 4,5 %, la méthode est rouverte.
  C'est le seul cas où la méthode change sans décision écrite de Léo (G-16).

## 17. Valider une règle

Une règle du Socle n'entre ou ne change qu'après un backtest qui respecte : données disponibles à chaque date
seulement, fondamentaux utilisables 90 jours après la clôture, univers sans biais du survivant (ou biais signalé),
coûts de 0,1 % par transaction et variante après impôts, signal testé inversé (placebo nettement inférieur), plusieurs
valeurs de chaque paramètre et une valeur au milieu du plateau, épisodes de stress (1973-74, 2000-02, 2008, 2013,
mars 2020, 2022), prix de fin de mois pour les règles de tendance. Une méthode complexe qui ne bat pas sa version
simple hors échantillon est abandonnée.

## 18. Rédaction et contrôle de la note

- Français simple, première personne du pluriel, liaisons naturelles ; pas de tiret long ; pas de suite de
  mots-clés ; sources toutes à la fin, sans renvoi entre crochets ; chaque graphique et tableau porte sa source.
- Cinq à sept pages ; un graphique et son tableau sur la même page.
- **Contrôle avant publication** : les deux avis sont distincts ; chaque chiffre a une source et se recalcule à
  l'identique ; le cours de référence est le même partout ; la taille découle de I-10 ; chaque tranche a un
  déclencheur ; chaque invalidation est mesurable ; le tableau de suivi reprend tous les signaux et invalidations ; la
  section macro dit ce que le test historique confirme ou nuance.
- **Contradicteur** : la note est relue par un agent distinct (doctrine générale, §6.1), qui vérifie les chiffres contre leurs
  sources et passe la liste de contrôle des biais (ancrage au cours, histoire séduisante, confirmation, oubli du
  taux de base).

## 19. Équipe d'agents spécialisés et routage

- **I-22.** Chaque étape d'une étude ou d'un arbitrage sur les comptes IBKR M et C (`Capitalis`) mobilise les agents définis dans `agents/` :

| Besoin | Chaîne d'agents à appeler | Règles appliquées |
|---|---|---|
| Collecte états financiers, 10-K/10-Q, transcripts et veille | `researcher` | P6 (48 h), `docs/VEILLE_ENTREPRISES.md` |
| Régime macro et quadrant de Gave (`§4`) | `macro-researcher` | §4, §5 |
| Porte d'admission Socle (`§8`) & Note action 5–7 pages (`§9`) | `equities-indices-specialist` (volet Actions IBKR) | §8, §9, §11, R13, R18, I-15 |
| Taille, plafond secteur `10 %`, cohérence M/C, garde-fous (`§15`) | `risk-portfolio-analyst` | I-10, I-20, I-21, §15 |
| Contradiction indépendante et audit des biais (`§18`) | `contradicteur` (modèle distinct obligatoire) | G `§6.1`, §18 |

## Points ouverts

1. Seuil et délai de l'achat en une fois après une baisse du Nasdaq (I-12) : étude engagée.
2. Multiple d'ATR du stop de prix (I-13).
3. Règle de change (§14) : proposition à confirmer.
4. Le guide qualitatif de Capitalis fixait aussi une VaR annuelle à 95 % plafonnée à 10 % par portefeuille et un bêta
   de la poche actions d'au plus 0,85 : à garder, ou à remplacer par le budget de risque de I-21 ?
5. Le rapport mensuel du Socle et le code (`config.yaml`) seront alignés sur cette doctrine à l'adoption (règles I-10,
   I-12, I-13).

## Historique

| Version | Date | Changement |
|---|---|---|
| 0.2 | 2026-12-07 | Ajout de `§19` (I-22) : routage vers l'équipe d'agents spécialisés (`agents/`) pour le cycle Socle & Notes actions IBKR M/C |
| 0.1 | 2026-12-05 | Fusion du Socle & Régimes (R1 à R24), de la doctrine des notes actions (v1.0), de la veille, du guide qualitatif et de la politique de change ; décisions du questionnaire (Gave seul, le Socle admet et la note décide, taille la plus petite, achat en une fois après forte baisse, trois sorties cumulatives, revue à 90 jours, cinq domaines ajoutés) |
