# Horacle Orchestrator — Claude Code

@instructions.md

## Spécifique Claude Code

- **État des services** : avant d'agir sur un service ou d'affirmer son état, appeler `ecosystem_status` (ou
  `curl -s http://127.0.0.1:8700/api/ecosystem`).
- **MCP** (`.mcp.json`) : `horacle-orchestrator`, `horacle-hub`, `research-platform`, `capitalis`. Préférer ces outils
  aux appels HTTP bruts quand ils couvrent le besoin.
- **Skills du projet** (`.claude/skills/`) : `orchestrator-service`, `horacle-design`, `ecosystem-digest`.
- **Prévisualisation** : `.claude/launch.json` (`orchestrator`, port 8700).
- **Autonomie & délégation** : lire directement si la recherche tient en quelques fichiers/grep ; réserver les
  sous-agents aux explorations larges ou au `contradicteur` (contexte isolé).
- **Agents** (`.claude/agents/` → `agents/`) : six agents, routage dans `agents/README.md` ; analyse macro selon
  `docs/DOCTRINE_TRADING.md` §2 (`researcher` → `macro-researcher` → `contradicteur`, modèle distinct).
- **Critère de fin (code)** : `uv run pytest -q` et `uv run ruff check .` verts.
- **Ton** : court, direct, en français. Pas de flatterie.
