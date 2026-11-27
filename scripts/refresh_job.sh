#!/usr/bin/env bash
# refresh_job.sh — agent launchd de l'actualisation commune (io.horacle.refresh)
#
#   scripts/refresh_job.sh install     écrit l'agent aux heures `refresh_hours` de services.toml et le charge
#   scripts/refresh_job.sh status      état de l'agent et dernier créneau fait
#   scripts/refresh_job.sh uninstall   retire l'agent (la boucle de l'orchestrateur rattrape encore les créneaux)
#
# StartCalendarInterval : si le Mac dort à l'heure dite, launchd lance la tâche dès le réveil (plusieurs créneaux
# manqués n'en donnent qu'un). La tâche ne fait qu'un POST local ; l'orchestrateur refuse un créneau déjà fait.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LABEL="io.horacle.refresh"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"
PORT="${PORT:-8700}"
LOG="$ROOT/data/logs/refresh.log"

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
    <string>/usr/bin/curl</string><string>-sS</string><string>-m</string><string>30</string>
    <string>--retry</string><string>6</string><string>--retry-delay</string><string>10</string><string>--retry-connrefused</string>
    <string>-X</string><string>POST</string><string>http://127.0.0.1:$PORT/api/refresh/run?slot=auto</string>
  </array>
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

case "${1:-status}" in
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
    *) echo "usage : $0 install|status|uninstall" >&2; exit 2 ;;
esac
