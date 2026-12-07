# Horacle Orchestrator — Claude Code

@instructions.md

## Spécifique Claude Code

- **Début de session** : `curl -s http://127.0.0.1:8700/api/ecosystem` (ou l'outil MCP `ecosystem_status`) pour
  connaître l'état réel avant d'affirmer quoi que ce soit sur un service.
- **MCP** (`.mcp.json`) : `horacle-orchestrator` (ce dépôt), `horacle-hub` et `research-platform` (serveurs du
  Hub, `~/Projets/Horacle Hub/src/*_mcp`). Préférer ces outils aux appels HTTP bruts.
- **Skills du projet** (`.claude/skills/`) :
  - `orchestrator-service` : ajouter ou modifier un service / un projet dans le registre ;
  - `horacle-design` : règles visuelles et composants de l'UI ;
  - `ecosystem-digest` : produire ou lire le digest quotidien.
- **Prévisualisation** : `.claude/launch.json` (`orchestrator`, port 8700).
- **Délégation** : collecte → sous-agents légers ; conception et décision → modèle principal.
- **Agents du desk** (`.claude/agents/` → `agents/`) : utiliser les 10 sous-agents spécialisés selon la table de routage d'`instructions.md` (`§2 ter`), `docs/DOCTRINE_TRADING.md` (`§21`) et `docs/DOCTRINE_INVESTISSEMENT.md` (`§19`). Le `contradicteur` s'exécute en contexte isolé et sur un modèle distinct de l'analyste (`T-26`).
- **Ton** : court, direct, en français. Pas de flatterie.
