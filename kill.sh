#!/usr/bin/env bash
# kill.sh — arrête Horacle Orchestrator (ne touche à aucun autre service de l'écosystème).
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${PORT:-8700}"
if launchctl print "gui/$(id -u)/io.horacle.orchestrator" >/dev/null 2>&1; then
  launchctl bootout "gui/$(id -u)/io.horacle.orchestrator" && echo "[=] service launchd arrêté (relancé au prochain login ; scripts/orchestrator_service.sh install pour le relancer maintenant)"
  exit 0
fi
if [[ -f "$ROOT/data/orchestrator.pid" ]]; then kill "$(cat "$ROOT/data/orchestrator.pid")" 2>/dev/null || true; rm -f "$ROOT/data/orchestrator.pid"; fi
for pid in $(lsof -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null); do
  ps -o command= -p "$pid" | grep -q "orchestrator.main" && kill "$pid" 2>/dev/null
done
echo "[=] orchestrateur arrêté"
