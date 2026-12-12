# Horacle Orchestrator — Gemini / Antigravity

@instructions.md

## Spécifique Gemini

- **MCP** : `.gemini/settings.json` déclare `horacle-orchestrator`, `horacle-hub` et `research-platform` ; `capitalis`
  vient du réglage global `~/.gemini/settings.json`.
- **Avant toute action destructive** (stop d'un service launchd, refresh de tous les modèles du Hub) : vérifier
  l'état par `ecosystem_status`, annoncer l'action, puis la faire par l'API de l'orchestrateur (jamais `kill`,
  jamais `launchctl` à la main).
- **Ne jamais toucher** aux bases des autres projets (`research.db`, `horacle.db`, caches du Hub). Une
  réinitialisation de base dans un autre dépôt n'est **pas** du ressort de cette session.
