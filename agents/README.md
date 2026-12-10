# Équipe d'agents du Desk — Horacle Capital

Source unique des définitions de rôles pour Claude Code (`.claude/agents/<slug>.md` → liens symboliques vers `agents/`) et Gemini / Antigravity (`agents/<slug>.md`). Ces fichiers traduisent en protocoles les trois doctrines d'Horacle Capital (`docs/DOCTRINE_GENERALE.md`, `docs/DOCTRINE_TRADING.md`, `docs/DOCTRINE_INVESTISSEMENT.md`) sans jamais créer de règle de décision (**G-3**, **G-4**).

## Ce que tous les agents appliquent (doctrine de trading v0.5)

- **Hiérarchie de preuve** (`T-64`, `T-65`) : niveau 1 `valide` (Edge Finder v2.1 / DV3 : biais des devises G8 à 21 jours ; M3 v4 : repricing des 2 ans, jamais le change ; entrée au marché à l'ouverture suivante), niveau 2 `documente` (T1 ou recherche signée lue en intégral), niveau 3 `hypothese`. Le niveau 1 apporte des valeurs testées que l'on cite ; l'Edge Finder n'a ni veto, ni seuil, ni sens exigé (`T-24`).
- **Contexte sans poids ni veto** (`T-21`) : COT, foule, saisonnalité, carry seul, momentum, autres modèles du Hub. Ils nomment un risque (squeeze, vent contraire), rien de plus. Un fait ne compte qu'une fois (`T-67`).
- **La thèse est une chaîne** (`T-68`, `T-69`) tracée dans une carte causale (`causal_map_*`) ; la conviction suit le maillon le plus faible (`T-23`).
- **Léo dans l'analyse** (`T-70`) : pas de daily sans ses avis du matin (`morning_brief`).

## Inventaire des 10 agents (4 pôles)

| Pôle | Agent (`slug`) | Tier | Outils | Mission |
|---|---|---|---|---|
| **A. Renseignement & Macro** | `researcher` | `quick` | `Read, Grep, Glob, Bash` | Avis de Léo, fraîcheur, textes intégraux, Live ; fiches de l'étape A avec mécanisme et niveau possible |
| **A. Renseignement & Macro** | `macro-researcher` | `deep` | `Read, Grep, Glob, Bash` | Chaînes du jour dans les cartes, daily et weekly, thèses macro, rotation, quadrant de Gave |
| **A. Renseignement & Macro** | `central-banks-specialist` | `deep` | `Read, Grep, Glob, Bash` | Fonctions de réaction G10, pricing, M3 v4 ; maillons « banque → taux » |
| **B. Classes d'actifs** | `fx-rates-specialist` | `deep` | `Read, Grep, Glob, Bash` | Chaîne jusqu'à la paire G10 la plus propre, valeurs Edge Finder citées, anti-doublon |
| **B. Classes d'actifs** | `commodities-specialist` | `deep` | `Read, Grep, Glob, Bash` | Chaînes physiques et logistiques, or et taux réels ; pas de niveau 1 directionnel |
| **B. Classes d'actifs** | `equities-indices-specialist` | `deep` | `Read, Grep, Glob, Bash` | Indices (chaînes, sans niveau 1) + actions IBKR (`DOCTRINE_INVESTISSEMENT.md` §8, §9, §18) |
| **C. Structuration & Quant** | `technical-execution-strategist` | `deep` | `Read, Grep, Glob, Bash` | Niveaux et timing : entrée au marché, veto catalyseur 2 h, stop 2,5 ATR non prouvé |
| **C. Structuration & Quant** | `quant-systematic-analyst` | `deep` | `Read, Grep, Glob, Bash` | Registre du niveau 1 (`T-65`, `T-66`), moteur Edge (`T-55`), OOS vierge (`T-56`), DSR et PBO (`T-53`) |
| **D. Contradiction & Risque** | `contradicteur` | `deep` | `Read, Grep, Glob` | **Modèle distinct obligatoire (`T-26`)** : six points `T-31 bis`, grille des chaînes `T-27`, seuil 70 |
| **D. Contradiction & Risque** | `risk-portfolio-analyst` | `deep` | `Read, Grep, Glob, Bash` | FTMO réels (`#510350436`, `#540346868`), compte FX `8 200 €`, IBKR M/C, exposition nette |

## Qui appeler selon le besoin

1. **Daily ou weekly** : avis de Léo (`morning_brief`) → `researcher` + `central-banks-specialist` + (`commodities-specialist` / `equities-indices-specialist` selon l'actualité) → `macro-researcher` → `contradicteur` (`T-31 bis`).
2. **Nouvelle thèse macro (`these_macro`)** : `central-banks-specialist` ou `commodities-specialist` → `macro-researcher` → `contradicteur` (≥ 70).
3. **Expression `A_ANALYSER` → trade** : spécialiste d'actif → `technical-execution-strategist` → `risk-portfolio-analyst` → `contradicteur` (≥ 70).
4. **Note action ou arbitrage IBKR M/C (`Capitalis`)** : `researcher` + `equities-indices-specialist` → `macro-researcher` (quadrant de Gave §4) → `risk-portfolio-analyst` → `contradicteur` (§18).
5. **Niveau 1, moteur Edge, stratégies MT5, Prop Lab** : `quant-systematic-analyst` + `risk-portfolio-analyst`.
6. **Exposition, drawdown, taille avant ordre** : `risk-portfolio-analyst`.

## Règle de délégation (un seul rédacteur)

- Seul le modèle coordonnateur (ou l'analyste désigné après passage du `contradicteur`) écrit dans l'API (`POST /api/analyses`, `/api/equity/notes`) et dans les cartes causales.
- Le `contradicteur` travaille en contexte isolé, en lecture seule sur les mêmes sources, avec un **modèle distinct** (`T-26`).
