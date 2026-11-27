#!/usr/bin/env bash
# start.sh — démarre Horacle Orchestrator sur 127.0.0.1:8700 (journal : data/logs/orchestrator.log).
# Usage : ./start.sh [--fg]   (--fg : premier plan, pour déboguer)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${PORT:-8700}"
cd "$ROOT"
mkdir -p data/logs
# Service launchd installé : c'est lui qui gère l'orchestrateur (sinon KeepAlive et nohup se disputent le port).
if launchctl print "gui/$(id -u)/io.horacle.orchestrator" >/dev/null 2>&1 && [[ "${1:-}" != "--fg" ]]; then
  exec "$ROOT/scripts/orchestrator_service.sh" restart
fi
[[ -d .venv ]] || uv sync --all-extras
bash "$ROOT/kill.sh" >/dev/null 2>&1 || true
if [[ "${1:-}" == "--fg" ]]; then
  exec .venv/bin/python -m orchestrator.main
fi
nohup .venv/bin/python -m orchestrator.main >> data/logs/orchestrator.log 2>&1 &
echo $! > data/orchestrator.pid
for _ in $(seq 1 30); do
  if curl -sf "http://127.0.0.1:$PORT/api/ecosystem" >/dev/null 2>&1; then
    echo "[OK] Horacle Orchestrator → http://127.0.0.1:$PORT  (PID $(cat data/orchestrator.pid))"
    exit 0
  fi
  sleep 0.3
done
echo "[FAIL] pas de réponse sur :$PORT — tail data/logs/orchestrator.log"; tail -20 data/logs/orchestrator.log; exit 1
