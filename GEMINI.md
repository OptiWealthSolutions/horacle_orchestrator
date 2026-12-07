# Horacle Orchestrator — Gemini / Antigravity

@instructions.md

## Spécifique Gemini

- **MCP** : `.gemini/settings.json` déclare les mêmes serveurs que `.mcp.json` (`horacle-orchestrator`,
  `horacle-hub`, `research-platform`). Garder les deux fichiers identiques.
- **Avant toute action destructive** (stop d'un service launchd, refresh de tous les modèles du Hub) : vérifier
  l'état par `ecosystem_status`, annoncer l'action, puis la faire par l'API de l'orchestrateur (jamais `kill`,
  jamais `launchctl` à la main).
- **Ne jamais toucher** aux bases des autres projets (`research.db`, `horacle.db`, caches du Hub). Une
  réinitialisation de base dans un autre dépôt n'est **pas** du ressort de cette session.
- **Agents du desk** (`agents/`) : avant toute analyse macro, marché, systématique, note actions ou contrôle de risque, lire `agents/<role>.md` et déléguer selon la matrice d'`instructions.md` (`§2 ter`), `docs/DOCTRINE_TRADING.md` (`§21`) et `docs/DOCTRINE_INVESTISSEMENT.md` (`§19`) via `invoke_subagent`. Utiliser un modèle distinct pour `agents/contradicteur.md` (`T-26`, ex. `Model: "flash"` lorsque le coordinateur est Pro).
- **Audit** : Claude relit les modifications faites par Gemini. Écrire dans `docs/PLAN.md` (section Journal) ce qui
  a été changé et pourquoi.
