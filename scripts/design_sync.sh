#!/usr/bin/env bash
# design_sync.sh — diffuse la charte Horacle UI (design/horacle-ui) dans chaque projet, ou contrôle les écarts.
#   scripts/design_sync.sh check   liste les copies absentes ou différentes de la source (lecture seule)
#   scripts/design_sync.sh push    recopie horacle.css et horacle.js (aucun autre fichier touché, aucun commit)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$ROOT/design/horacle-ui"
TARGETS=(
  "thanos|$HOME/Projets/Thanos/src/thanos/ui/assets"
  "proplab|$HOME/Projets/propfirm research hub/src/pfhub/banc/static"
  "research|$HOME/Projets/Research Platform/frontend"
  "apply|$HOME/Documents/apply_tracker_H/frontend/public/horacle"
)
mode="${1:-check}"; drift=0
for t in "${TARGETS[@]}"; do
  name="${t%%|*}"; dir="${t#*|}"
  for f in horacle.css horacle.js; do
    if [[ "$mode" == push ]]; then
      mkdir -p "$dir"; cp "$SRC/$f" "$dir/$f"; echo "[push] $name/$f"
    elif ! cmp -s "$SRC/$f" "$dir/$f" 2>/dev/null; then
      echo "[écart] $name : $dir/$f"; drift=1
    fi
  done
done
[[ "$mode" == push ]] && echo "Apply Tracker : (cd ~/Documents/apply_tracker_H/frontend && npm run build) pour mettre à jour :8002"
[[ "$mode" == check && $drift == 0 ]] && echo "[OK] toutes les copies sont à jour"
exit $drift
