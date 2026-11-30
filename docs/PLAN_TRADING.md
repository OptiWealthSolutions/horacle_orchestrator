# Plan de trading macro — compte manuel

Document vivant, construit ensemble par petites versions. Chaque changement de règle : nouvelle version en bas
(« Historique »), avec la raison. La vue **Macro › Desk** de l'orchestrateur lit ce fichier : le bloc `toml`
ci-dessous fixe les chiffres qu'elle applique (taille, checklist, alertes). Modifier ici, jamais dans le code.

Principe : **le système sert l'analyse, pas l'optimisation.** Les modèles désignent la paire, l'analyse (Research
Platform, LLM, thèse du Hub) explique pourquoi, le plan décide si l'on entre. Rien n'est automatisé : les ordres se
passent à la main.

## Paramètres

```toml
version = "0.1"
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
```

## Les six étapes

### 1. Analyse (le matin, après l'actualisation de 07:00)

- Sources : scores du Hub (Edge Finder, consensus des zones), agenda ForexFactory du Hub, publications des banques
  centrales et des desks (Research Platform).
- Sortie : **deux ou trois paires candidates au plus**, celles dont le score Edge Finder atteint `score_min`.
- Règle : le modèle désigne la paire, l'analyse explique pourquoi. Pas de paire hors liste sans thèse écrite.

### 2. Thèse (onglet Thèses du Hub)

- Quatre blocs : pourquoi (trois facteurs au plus), ce que le marché price déjà, le catalyseur, l'invalidation chiffrée.
- Règle : jamais de thèse contre le signal du Hub.

### 3. Niveaux clés

- **Source** : les niveaux de la thèse du Hub (entrée, stop, objectif 1, objectif 2). À défaut, saisie à la main.
  Le stop du Hub vaut 2,5 ATR(14), soit environ 4 σ journaliers ou 0,9 σ sur 20 jours : hors du bruit.
- **Entrée** : une zone, pas un prix. Au marché tant que le cours reste à moins de `ecart_entree_max_atr` du prix
  de la thèse. Au-delà, la thèse est à reprendre. Pas d'ordre limite qui attend un repli (l'audit du Hub du
  2026-11-13 mesure que la limite fait rater les gagnants).
- **Taille** : risque en € (`risque_par_trade_pct` du capital) ÷ distance au stop. Calcul du Hub
  (`/api/risk_reward/sizing/size`), arrondi au lot inférieur.

### 4. Exécution, seulement si c'est dans le plan

Checklist, une case vide = pas de trade :

1. le score Edge Finder va dans le sens du trade et atteint `score_min` ;
2. aucune publication rouge d'une des deux devises dans les `veto_catalyseur_h` heures ;
3. le cours est dans la zone d'entrée ;
4. le risque ouvert, ce trade compris, reste sous `risque_ouvert_max_pct`, et pas plus de `positions_max` positions.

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
- **Edge Finder en live** (signaux réellement émis, 104 jours, horizon 21 j) : 47 % de réussite, IC ≈ 0
  (`/api/signal_log/live`). Le backtest (t = 3,0) ne s'est pas encore confirmé en live.
- Conséquence : l'edge reste à démontrer en conditions réelles. Le journal est la mesure, et le risque par trade
  reste modeste tant que 30 trades n'ont pas été journalisés.

## À décider ensemble

- `score_min` : 5 (le gate officiel du Hub) ou plus sélectif ? |score| ≥ 5 est vrai la moitié du temps.
- Objectif 1 : celui de la thèse du Hub (1,4 R) ou une règle propre au plan ?
- Disjoncteur : seuil et conduite au-delà (arrêt complet à −20 % ?).
- Branchement du compte au Track Record, pour que le capital et le drawdown viennent du relevé MT5 et non du journal.

## Historique

- **0.1 — 2026-11-30** : première version, tirée de la discussion du jour (workflow en six étapes, chiffres de départ).
