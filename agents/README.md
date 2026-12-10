# Agents d'Horacle Capital

Définitions de rôles pour Claude Code (`.claude/agents/<slug>.md`, liens symboliques vers `agents/`) et pour Gemini ou
Antigravity (`agents/<slug>.md`). Les agents appliquent les trois doctrines (`docs/DOCTRINE_GENERALE.md`,
`docs/DOCTRINE_TRADING.md`, `docs/DOCTRINE_INVESTISSEMENT.md`) et n'y ajoutent aucune règle (G-3, G-4). Ils ne
répètent pas la doctrine : ils y renvoient.

## Les six agents

| Domaine | Agent | Ce qu'il fait |
|---|---|---|
| Macro, étage 1 (lire) | `researcher` | lectures du matin et avis de Léo, fraîcheur, textes intégraux, fiches datées, sans verdict |
| Macro, étages 2 à 4 (relier, interpréter, approfondir) | `macro-researcher` | lecture par zone, cartes causales, daily, weekly, thèses ; quadrant de Gave pour IBKR |
| Relecture | `contradicteur` | **modèle distinct** ; en trading, dit quel maillon est faux, sans noter ni bloquer |
| Systématique | `quant-systematic-analyst` | valeurs testées, moteur Edge, OOS vierge, validation Thanos et Prop Lab |
| Risque des comptes | `risk-portfolio-analyst` | limites de risque (FTMO, compte FX, IBKR), exposition nette ; ne juge jamais l'idée |
| Investissement | `equities-indices-specialist` | admission Socle et notes actions IBKR |

## Qui appeler

1. **Daily ou weekly** : avis de Léo (`morning_brief`) → `researcher` → `macro-researcher` → `contradicteur`
   (relecture courte).
2. **Une idée que Léo retient** : `macro-researcher` (thèse et carte) → `contradicteur` (quel maillon est faux) →
   Léo décide ; `risk-portfolio-analyst` calcule la taille si c'est PRENDRE.
3. **Note action ou arbitrage IBKR** : `researcher` + `equities-indices-specialist` → `macro-researcher` (quadrant de
   Gave) → `risk-portfolio-analyst` → `contradicteur` (doctrine d'investissement §18).
4. **Stratégies systématiques, valeurs testées, Prop Lab** : `quant-systematic-analyst`.

## Règles de travail

- Un seul rédacteur : le modèle coordonnateur écrit dans l'API (`POST /api/analyses`, `/api/equity/notes`) et dans
  les cartes causales.
- Le `contradicteur` travaille en contexte isolé, en lecture seule, sur un modèle distinct de l'analyste.
- Supprimés en 0.6 de la doctrine de trading : `central-banks-specialist`, `fx-rates-specialist`,
  `commodities-specialist` (leur savoir est dans `macro-researcher`) et `technical-execution-strategist` (il n'y a
  plus de règle de timing).
