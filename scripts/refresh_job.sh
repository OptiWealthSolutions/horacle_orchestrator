#!/usr/bin/env bash
# refresh_job.sh — agent launchd de l'actualisation commune (io.horacle.refresh)
#
#   scripts/refresh_job.sh install     écrit l'agent aux heures `refresh_hours` de services.toml et le charge
#   scripts/refresh_job.sh status      état de l'agent et dernier créneau fait
#   scripts/refresh_job.sh uninstall   retire l'agent (la boucle de l'orchestrateur rattrape encore les créneaux)
#   scripts/refresh_job.sh tick        ce que lance l'agent : orchestrateur relancé s'il est tombé, puis créneau échu
#
# StartCalendarInterval : si le Mac dort à l'heure dite, launchd lance la tâche dès le réveil (plusieurs créneaux
# manqués n'en donnent qu'un). StartInterval (15 min) : filet si l'orchestrateur a été déchargé de launchd (il est
# rechargé, puis le créneau échu est rattrapé). Le POST est local ; l'orchestrateur refuse un créneau déjà fait.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LABEL="io.horacle.refresh"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"
PORT="${PORT:-8700}"
LOG="$ROOT/data/logs/refresh.log"
ORCH_LABEL="io.horacle.orchestrator"
ORCH_PLIST="$HOME/Library/LaunchAgents/$ORCH_LABEL.plist"
TICK_SECONDS=900

hours() {
    "$ROOT/.venv/bin/python" -c 'import sys; sys.path.insert(0, sys.argv[1]); from orchestrator import registry; print(" ".join(map(str, registry.load().refresh_hours)))' "$ROOT"
}

write_plist() {
    mkdir -p "$HOME/Library/LaunchAgents" "$ROOT/data/logs"
    local cal=""
    for h in $(hours); do
        cal+="    <dict><key>Hour</key><integer>$h</integer><key>Minute</key><integer>0</integer></dict>"$'\n'
    done
    cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string><string>$ROOT/scripts/refresh_job.sh</string><string>tick</string>
  </array>
  <key>EnvironmentVariables</key><dict><key>PORT</key><string>$PORT</string></dict>
  <key>StartInterval</key><integer>$TICK_SECONDS</integer>
  <key>StartCalendarInterval</key>
  <array>
$cal  </array>
  <key>ProcessType</key><string>Background</string>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
PL
    plutil -lint "$PLIST" >/dev/null
}

up() { curl -s -m 5 -o /dev/null "http://127.0.0.1:$PORT/api/refresh"; }

tick() {
    local ts; ts="$(date '+%Y-%m-%d %H:%M:%S')"
    if ! up; then
        # orchestrateur absent : launchd d'abord (règle 3), jamais de kill
        if launchctl print "$DOMAIN/$ORCH_LABEL" >/dev/null 2>&1; then
            launchctl kickstart "$DOMAIN/$ORCH_LABEL" || true
            echo "$ts [WARN] orchestrateur muet : kickstart $ORCH_LABEL"
        elif [ -f "$ORCH_PLIST" ]; then
            launchctl bootstrap "$DOMAIN" "$ORCH_PLIST" || true
            echo "$ts [WARN] orchestrateur déchargé de launchd : bootstrap $ORCH_LABEL"
        else
            echo "$ts [ERROR] orchestrateur injoignable et $ORCH_PLIST absent (scripts/orchestrator_service.sh install)"
            exit 1
        fi
        for _ in $(seq 1 30); do up && break; sleep 2; done
    fi
    local out; out="$(curl -sS -m 30 --retry 6 --retry-delay 10 --retry-connrefused -X POST "http://127.0.0.1:$PORT/api/refresh/run?slot=auto" 2>&1)" || {
        echo "$ts [ERROR] POST /api/refresh/run : $out"; exit 1; }
    case "$out" in *'"skipped"'*) ;; *) echo "$ts $out" ;; esac  # un passage sans créneau échu ne remplit pas le log
}

case "${1:-status}" in
    tick) tick ;;
    install)
        write_plist
        launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
        launchctl bootstrap "$DOMAIN" "$PLIST"
        echo "[OK] $LABEL chargé · créneaux : $(hours | sed 's/\([0-9]*\)/\1:00/g')"
        ;;
    uninstall)
        launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
        rm -f "$PLIST"
        echo "[OK] $LABEL retiré"
        ;;
    status)
        if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then echo "$LABEL : chargé"; else echo "$LABEL : absent"; fi
        curl -s "http://127.0.0.1:$PORT/api/refresh" | "$ROOT/.venv/bin/python" -c 'import json,sys; d=json.load(sys.stdin); print("dernier créneau :", d["last_slot"], "· prochain :", d["next"])' || true
        ;;
    *) echo "usage : $0 install|status|uninstall|tick" >&2; exit 2 ;;
esac
