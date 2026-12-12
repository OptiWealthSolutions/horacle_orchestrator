# Horacle Orchestrator — Gemini / Antigravity

Source unique : `CLAUDE.md`. Éditer là, pas ici.

@./CLAUDE.md

## Gemini

- `.gemini/settings.json` : `horacle-orchestrator`, `horacle-hub`, `research-platform` ; `capitalis` via le réglage global.
- Action destructive (stop launchd, refresh de tous les modèles Hub) : `ecosystem_status`, annoncer, agir par l'API de
  l'orchestrateur (jamais `kill` ni `launchctl` à la main).
- Jamais toucher aux bases des autres projets (`research.db`, `horacle.db`, caches Hub).
