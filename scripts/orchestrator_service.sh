#!/usr/bin/env bash
# orchestrator_service.sh — Horacle Orchestrator comme service macOS (agent launchd utilisateur)
#
#   scripts/orchestrator_service.sh install     écrit l'agent, arrête l'instance nohup, démarre le service
#   scripts/orchestrator_service.sh restart     redémarre (après une modification du code)
#   scripts/orchestrator_service.sh status      PID, état, réponse HTTP
#   scripts/orchestrator_service.sh uninstall   retire l'agent (start.sh redevient le lanceur)
#
# RunAtLoad : démarre à l'ouverture de session (digest de 07:00 garanti). KeepAlive : relancé s'il tombe.
# AbandonProcessGroup : arrêter ou redémarrer l'orchestrateur ne tue PAS les serveurs qu'il a lancés
# (Thanos, Prop Hub, Apply Tracker…) ; ils vivent leur vie et restent pilotables au redémarrage.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LABEL="io.horacle.orchestrator"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"
PORT="${PORT:-8700}"
LOG="$ROOT/data/logs/orchestrator.log"

write_plist() {
    mkdir -p "$HOME/Library/LaunchAgents" "$ROOT/data/logs"
    cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$ROOT/.venv/bin/python</string>
    <string>-m</string><string>orchestrator.main</string>
  </array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>PYTHONUNBUFFERED</key><string>1</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>AbandonProcessGroup</key><true/>
  <key>ProcessType</key><string>Background</string>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
EOF
    plutil -lint "$PLIST" >/dev/null
}

wait_up() {
    for _ in $(seq 1 40); do
        curl -sf "http://127.0.0.1:$PORT/api/ecosystem" >/dev/null 2>&1 && return 0
        sleep 0.3
    done
    return 1
}

case "${1:-status}" in
    install)
        [[ -x "$ROOT/.venv/bin/python" ]] || (cd "$ROOT" && uv sync --all-extras)
        launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
        # instance lancée par start.sh (nohup) : on la remplace
        if [[ -f "$ROOT/data/orchestrator.pid" ]]; then kill "$(cat "$ROOT/data/orchestrator.pid")" 2>/dev/null || true; rm -f "$ROOT/data/orchestrator.pid"; fi
        for pid in $(lsof -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null); do
            ps -o command= -p "$pid" | grep -q "orchestrator.main" && kill "$pid" 2>/dev/null || true
        done
        sleep 1
        write_plist
        launchctl bootstrap "$DOMAIN" "$PLIST"
        wait_up && echo "[OK] service $LABEL → http://127.0.0.1:$PORT" || { echo "[FAIL] tail $LOG"; tail -20 "$LOG"; exit 1; }
        ;;
    restart)
        launchctl kickstart -k "$DOMAIN/$LABEL"
        wait_up && echo "[OK] redémarré → http://127.0.0.1:$PORT" || { echo "[FAIL] tail $LOG"; exit 1; }
        ;;
    status)
        if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then
            launchctl print "$DOMAIN/$LABEL" | grep -E "^\s*(state|pid|runs|last exit code) =" || true
            curl -sf -o /dev/null -w "HTTP %{http_code}\n" "http://127.0.0.1:$PORT/" || echo "HTTP muet"
        else
            echo "service non installé (scripts/orchestrator_service.sh install)"
        fi
        ;;
    uninstall)
        launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
        rm -f "$PLIST"
        echo "[OK] service retiré ; ./start.sh pour lancer à la main"
        ;;
    *) echo "usage: $0 install|restart|status|uninstall"; exit 2 ;;
esac
