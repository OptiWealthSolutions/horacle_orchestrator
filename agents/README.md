# Équipe d'agents du Desk — Horacle Capital

Source unique des définitions de rôles pour Claude Code (`.claude/agents/<slug>.md` → liens symboliques vers `agents/`) et Gemini / Antigravity (`agents/<slug>.md`). Ces fichiers traduisent en protocoles opérationnels les trois doctrines d'Horacle Capital (`docs/DOCTRINE_GENERALE.md`, `docs/DOCTRINE_TRADING.md`, `docs/DOCTRINE_INVESTISSEMENT.md`) sans jamais créer de règle de décision nouvelle (**G-3**, **G-4**).

## Inventaire des 10 agents (4 pôles)

| Pôle | Agent (`slug`) | Tier | Outils | Mission principale |
|---|---|---|---|---|
| **A. Renseignement & Macro** | `researcher` | `quick` | `Read, Grep, Glob, Bash` | Collecte fraîcheur, Research Platform, squawk/calendrier Live, fiches factuelles Étape A |
| **A. Renseignement & Macro** | `macro-researcher` | `deep` | `Read, Grep, Glob, Bash` | Régimes croisés, transmission macro, Daily / Weekly, gestion des `these_macro` et rotation watchlist |
| **A. Renseignement & Macro** | `central-banks-specialist` | `deep` | `Read, Grep, Glob, Bash` | Fonctions de réaction G10, Speechtracker, OIS / 2 ans / Polymarket / strips IB |
| **B. Classes d'actifs** | `fx-rates-specialist` | `deep` | `Read, Grep, Glob, Bash` | Traduction macro → paires FX G10, taux réels, carry (§7), COT & foule (`T-21`), anti-doublon |
| **B. Classes d'actifs** | `commodities-specialist` | `deep` | `Read, Grep, Glob, Bash` | Physique (EIA/Cushing, backwardation, hubs Ormuz/Fujairah), COT, arbitrage vs Edge Finder |
| **B. Classes d'actifs** | `equities-indices-specialist` | `deep` | `Read, Grep, Glob, Bash` | Indices (`FinCond`, HY OAS, crédit IA) + Actions IBKR (`DOCTRINE_INVESTISSEMENT.md` §8–§9) |
| **C. Structuration & Quant** | `technical-execution-strategist` | `deep` | `Read, Grep, Glob, Bash` | Passage `A_ANALYSER` → `PRENDRE`/`ATTENDRE`, niveaux `entry / stop / tp1 / tp2`, ratio `>= 2R` |
| **C. Structuration & Quant** | `quant-systematic-analyst` | `deep` | `Read, Grep, Glob, Bash` | Edge Engine (`T-55`), OOS vierge (`T-56`), audit Thanos & Prop Lab (`DSR >= 0,95`, `PBO < 0,2`) |
| **D. Contradiction & Risque** | `contradicteur` | `deep` | `Read, Grep, Glob` | **Modèle distinct obligatoire (`T-26`)**, lecture seule : audit `T-31 bis`, notation `T-27`/`T-28`, pré-mortem |
| **D. Contradiction & Risque** | `risk-portfolio-analyst` | `deep` | `Read, Grep, Glob, Bash` | Garde-fous FTMO réels (`#510350436`, `#540346868`), FX `8 200 €`, IBKR M/C, exposition nette |

## Matrice de routage « Qui appeler selon le besoin »

1. **Daily ou Weekly Macro** : `researcher` + `central-banks-specialist` + (`commodities-specialist` / `equities-indices-specialist` selon actualité) → `macro-researcher` → `contradicteur` (`T-31 bis`).
2. **Nouvelle thèse macro (`these_macro`)** : `central-banks-specialist` ou `commodities-specialist` → `macro-researcher` → `contradicteur` (`T-27`, seuil `>= 70`).
3. **Transformer une thèse macro en trade (`A_ANALYSER` → `PRENDRE` / `ATTENDRE`)** : spécialiste classe (`fx-rates-specialist` / `commodities-specialist` / `equities-indices-specialist`) → `technical-execution-strategist` → `risk-portfolio-analyst` → `contradicteur` (`T-27`, seuil `>= 75`).
4. **Note Action ou arbitrage IBKR M/C (`Capitalis`)** : `researcher` + `equities-indices-specialist` → `macro-researcher` (quadrant de Gave §4) → `risk-portfolio-analyst` → `contradicteur` (§18).
5. **Revue PropFirm FTMO / Stratégies MT5 / Edge** : `quant-systematic-analyst` + `risk-portfolio-analyst`.
6. **Contrôle exposition / drawdown / corrélation avant ordre** : `risk-portfolio-analyst`.

## Règle de délégation (Single Writer)

- Seul le modèle coordonnateur (ou l'analyste désigné après passage du `contradicteur`) écrit dans l'API (`POST /api/analyses`, `/api/equity/notes`).
- Le `contradicteur` travaille toujours en contexte isolé, en lecture seule sur les mêmes identifiants de sources, avec un **modèle distinct** (`T-26`).
