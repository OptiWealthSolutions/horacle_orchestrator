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
- **Agents** (`agents/`) : six agents, routage dans `agents/README.md` ; l'analyse macro suit l'entonnoir de
  `docs/DOCTRINE_TRADING.md` §2. Avant de déléguer, lire `agents/<role>.md` ; `agents/contradicteur.md` tourne sur un
  modèle distinct du coordinateur.
- **Audit** : tracer les changements notables dans `docs/PLAN.md` (section Journal : quoi et pourquoi). Réserver la
  relecture croisée par Claude aux changements d'architecture, de sécurité ou de doctrine (`pytest` + `ruff` font foi
  pour le code standard).
- **Critère de fin (code)** : `uv run pytest -q` et `uv run ruff check .` verts.
