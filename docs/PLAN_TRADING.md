# Plan de trading macro — compte manuel

Document vivant, construit ensemble par petites versions. Chaque changement de règle : nouvelle version en bas
(« Historique »), avec la raison. La vue **Macro › Desk** de l'orchestrateur lit ce fichier : le bloc `toml`
ci-dessous fixe les chiffres qu'elle applique (taille, checklist, alertes). Modifier ici, jamais dans le code.

Principe : **le système sert l'analyse, pas l'optimisation.** Les modèles désignent la paire, l'analyse (Research
Platform, LLM, thèse du Hub) explique pourquoi, le plan décide si l'on entre. Rien n'est automatisé : les ordres se
passent à la main.

## Paramètres

```toml
version = "0.3"
capital_eur = 8200            # capital du compte au départ du plan (2026-11-30, compte à −4,6 %)
risque_par_trade_pct = 1.0    # perte maximale d'un trade au stop, en % du capital
risque_ouvert_max_pct = 3.0   # somme des risques des positions ouvertes
positions_max = 3
score_min = 5                 # |score Edge Finder| minimal, dans le sens du trade
veto_catalyseur_h = 2         # pas d'entrée si une publication rouge d'une des deux devises tombe dans les N h
ecart_entree_max_atr = 1.0    # entrée encore valable tant que le cours reste à moins de N ATR(14) du prix de la thèse
tp1_part_pct = 50             # part fermée au premier objectif ; stop au prix d'entrée ensuite
time_stop_j = 20              # sortie au plus tard après N jours
disjoncteur_dd_pct = 10       # à −N % du capital du plan, la taille est divisée par 2
fraicheur_max_h = 26          # une source plus vieille que N heures est signalée périmée
# filtres négatifs (doctrine §2 G), appliqués même s'ils pèsent déjà dans le score Edge Finder
cot_contre_max = 1.0          # bloque si la composante COT de l'Edge Finder vaut −N ou moins dans le sens du trade
retail_foule_max_pct = 70     # bloque si N % ou plus de la foule retail est déjà dans le sens du trade
saison_t_max = 1.5            # bloque si la saisonnalité du mois (10 ans) va contre le sens avec |t| ≥ N
```

## Les six étapes

### 1. Analyse (le matin, après l'actualisation de 07:00)

- Sources : scores du Hub (Edge Finder, consensus des zones), agenda ForexFactory du Hub, publications des banques
  centrales et des desks (Research Platform).
- Sortie : **deux ou trois paires candidates au plus**, celles dont le score Edge Finder atteint `score_min`.
- Règle : le modèle désigne la paire, l'analyse explique pourquoi. Pas de paire hors liste sans thèse écrite.

### 2. Thèse, née de l'analyse ex ante

- Origine : les thèses **émergent de l'analyse du jour**, pas l'inverse. On ne part pas d'une thèse existante pour la
  justifier. Les thèses du Hub ont été archivées le 2026-11-30 ; on repart de zéro.
- Méthode : [`DOCTRINE_ANALYSE.md`](DOCTRINE_ANALYSE.md). Une thèse nomme l'écart entre ce que le marché price et ce
  qui va se passer, le chemine jusqu'au prix, traite le meilleur argument adverse et se falsifie par des seuils datés.
- Contrôle : un second rôle (contradicteur) note la thèse sur 100 ; **sous 75, elle n'entre pas dans le desk**.
- Sortie : le tableau POUR / CONTRE final et son résultat (PRENDRE, ATTENDRE, NE PAS PRENDRE, PAS DE THÈSE).
  Seule une thèse au résultat PRENDRE passe à l'étape 3.
- « Pas de thèse » est une sortie valable.
- Règle : PRENDRE exige l'Edge Finder dans le même sens (doctrine §8) ; un désaccord s'explique et compte CONTRE.
- Mémoire : chaque analyse est enregistrée dans l'orchestrateur (vue Macro › Analyses), avec ses niveaux quand elle
  conclut PRENDRE ou ATTENDRE ; le desk lit ses thèses là.

### 3. Niveaux clés

- **Source** : les niveaux de l'analyse (champ `levels` : entrée et zone, stop, objectif 1, objectif 2, et leur
  base écrite). Règle par défaut, sans analyse technique :
  - **entrée** : le cours au moment de l'analyse, zone de ± 0,5 ATR(14) ;
  - **stop** : 2,5 ATR(14) contre le sens (environ 4 σ journaliers ou 0,9 σ sur 20 jours : hors du bruit), ou le
    niveau de falsification de la thèse s'il est plus proche et observable sur le prix ;
  - **objectif 2** : le mouvement du scénario central de l'analyse ;
  - **objectif 1** : la moitié du chemin vers l'objectif 2, et au moins 1 R.
- **Entrée** : une zone, pas un prix. Au marché tant que le cours reste à moins de `ecart_entree_max_atr` du prix
  de la thèse. Au-delà, la thèse est à reprendre. Pas d'ordre limite qui attend un repli (l'audit du Hub du
  2026-11-13 mesure que la limite fait rater les gagnants).
- **Taille** : risque en € (`risque_par_trade_pct` du capital) ÷ distance au stop. Calcul du Hub
  (`/api/risk_reward/sizing/size`), arrondi au lot inférieur.

### 4. Exécution, seulement si c'est dans le plan

Checklist, une case vide = pas de trade :

0. **analyse validée** : la dernière analyse de l'instrument conclut PRENDRE, avec une note du contradicteur d'au
   moins 75, un solde d'au moins 3 et aucun veto ;
1. le score Edge Finder va dans le sens du trade et atteint `score_min` ;
2. aucune publication rouge d'une des deux devises dans les `veto_catalyseur_h` heures ;
3. le cours est dans la zone d'entrée ;
4. le risque ouvert, ce trade compris, reste sous `risque_ouvert_max_pct`, et pas plus de `positions_max` positions ;
5. **données fraîches** : aucune source dont dépend la décision n'est périmée (Edge Finder et ses entrées, cours,
   agenda, COT, retail, saisonnalité, consensus des zones). La garde de fraîcheur de l'orchestrateur sonde le Hub et
   Research toutes les 5 minutes ; une source périmée déclenche une alerte (log `[STALE]` avec où corriger,
   bannière rouge sur toutes les pages, notification macOS) et bloque le trade.

Filtres négatifs, chacun bloque seul (une donnée indisponible est signalée mais ne bloque pas) :

6. **COT** : la composante COT de l'Edge Finder ne va pas contre le sens au-delà de `cot_contre_max` ;
7. **Retail** : moins de `retail_foule_max_pct` % de la foule (`/api/retail_sentiment`) dans le sens du trade ;
8. **Saisonnalité** : la saisonnalité du mois en cours (`/api/seasonality/scanner`, 10 ans) ne va pas contre le
   sens avec un |t| d'au moins `saison_t_max`.

### 5. Monitoring (une fois par jour)

- Le signal va-t-il toujours dans le sens ? Un catalyseur tombe-t-il dans les 48 h ?
- Le stop ne bouge pas, sauf au prix d'entrée après l'objectif 1.

### 6. Clôture et journal

- Sorties : stop, objectif 1 (`tp1_part_pct` fermés) puis objectif 2, invalidation macro, inversion du signal,
  `time_stop_j` atteint.
- Journal : thèse, signal à l'entrée, R obtenu, plan respecté oui ou non, la leçon en une phrase.

## Point de départ mesuré (2026-11-30)

Pour savoir d'où l'on part, sans enjoliver :

- **Thèses du Hub** : 23 closes, 39 % de réussite, espérance −0,11 R, profit factor 0,72 (`/api/theses`, kpis).
- **Edge Finder** : le plan suit la dernière version (3.0), dont l'IC hors échantillon est positif sur les
  nouvelles données. Le suivi live du Hub (`/api/signal_log/live`, depuis juin 2026) mélange les versions
  successives : il ne mesure pas la 3.0 et n'est plus cité ici.
- Conséquence : les thèses écrites, pas le modèle, sont le maillon à améliorer (d'où la doctrine). Le journal de
  ce compte est la mesure, et le risque par trade reste modeste tant que 30 trades n'ont pas été journalisés.

## À décider ensemble

- `score_min` : 5 (le gate officiel du Hub) ou plus sélectif ? |score| ≥ 5 est vrai la moitié du temps.
- Règle des niveaux (étape 3) : ± 0,5 ATR pour la zone, objectif 1 à mi-chemin et au moins 1 R, à valider sur les
  premiers trades.
- Disjoncteur : seuil et conduite au-delà (arrêt complet à −20 % ?).
- Branchement du compte au Track Record, pour que le capital et le drawdown viennent du relevé MT5 et non du journal.

## Historique

- **0.3 — 2026-11-30** : les thèses naissent de l'analyse ex ante (thèses du Hub archivées, on repart de zéro) ;
  niveaux portés par l'analyse, règle par défaut sans analyse technique ; cases « analyse validée » et « données
  fraîches » bloquantes.
- **0.2 — 2026-11-30** : l'étape 2 suit la doctrine d'analyse (`DOCTRINE_ANALYSE.md`) et la note du contradicteur.
  Filtres négatifs COT, retail et saisonnalité ajoutés à la checklist. L'Edge Finder est pris dans sa version 3.0 ;
  le suivi live mêlant les versions n'est plus présenté comme sa mesure.
- **0.1 — 2026-11-30** : première version, tirée de la discussion du jour (workflow en six étapes, chiffres de départ).
