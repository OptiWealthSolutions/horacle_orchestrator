"""Banc de vitesse de l'écosystème : temps de réponse HTTP des routes en lecture.

Usage :
    uv run python scripts/bench.py                 # mesure, écrit data/bench/<horodatage>.json
    uv run python scripts/bench.py --label avant   # étiquette libre
    uv run python scripts/bench.py --compare A.json B.json

Chaque URL est appelée une fois (« premier appel », cache éventuellement froid) puis
--runs fois (médiane « à chaud »). Lecture seule : aucune route qui déclenche une action.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "bench"

ORCH = "http://127.0.0.1:8700"
# Routes GET de l'orchestrateur, sans effet de bord (pas de refresh, téléchargement, prévisualisation).
ORCH_ROUTES = ["/", "/api/ecosystem", "/api/events", "/api/thanos", "/api/proplab", "/api/proplab/baskets", "/api/proplab/fonds-propres", "/api/hub", "/api/hub/models", "/api/desk", "/api/desk/plan", "/api/desk/size", "/api/desk/trades", "/api/freshness", "/api/analyses", "/api/analyses/memory", "/api/theses_macro", "/api/settings", "/api/theses/board", "/api/research", "/api/research/articles", "/api/apply", "/api/apply/reminder", "/api/track", "/api/track/live", "/api/portfolio", "/api/live/feed", "/api/live/calendar", "/api/today", "/api/alerts", "/api/alerts/rules", "/api/scorecard", "/api/capitalis", "/api/equity", "/api/capitalis/picks", "/api/facts", "/api/os", "/api/edge", "/api/edge/oos", "/api/perso/goals", "/api/perso/tasks", "/api/learn", "/api/learn/review", "/api/learning/polyglot", "/api/activity", "/api/vps", "/api/vps/sentinel", "/api/vps/nodes", "/api/backups", "/api/drift", "/api/changes", "/api/handbook", "/api/digest", "/api/digest/days"]

EXTERNAL = {
    "thanos": ["http://127.0.0.1:8050/"],
    "proplab": [
        "http://127.0.0.1:8830/",
        "http://127.0.0.1:8830/api/catalogue",
        "http://127.0.0.1:8830/api/paniers",
    ],
    "hub": [
        "http://127.0.0.1:8000/",
        "http://127.0.0.1:8000/api/status",
        "http://127.0.0.1:8000/api/models",
        "http://127.0.0.1:8000/api/daily_digest",
    ],
    "research": [
        "http://127.0.0.1:8001/health",
        "http://127.0.0.1:8001/mcp/news/latest?limit=20",
        "http://127.0.0.1:3001/",
    ],
    "apply": [
        "http://127.0.0.1:8002/api/analytics",
        "http://127.0.0.1:8002/api/digest",
        "http://127.0.0.1:8002/api/applications",
    ],
    "track": [
        "http://127.0.0.1:8840/api/status",
        "http://127.0.0.1:8840/api/strategies",
    ],
    "capitalis": ["http://127.0.0.1:8003/", "http://127.0.0.1:3002/"],
}


def hit(url: str, timeout: float) -> tuple[float, int | str, int]:
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            body = r.read()
            code: int | str = r.status
    except urllib.error.HTTPError as e:
        body, code = b"", e.code
    except Exception as e:
        body, code = b"", type(e).__name__
    return (time.perf_counter() - t0) * 1000, code, len(body)


def measure(url: str, runs: int, timeout: float) -> dict:
    first, code, size = hit(url, timeout)
    warm = [hit(url, timeout)[0] for _ in range(runs)] if isinstance(code, int) else []
    return {
        "url": url,
        "code": code,
        "bytes": size,
        "first_ms": round(first, 1),
        "warm_ms": round(statistics.median(warm), 1) if warm else None,
    }


def run(runs: int, timeout: float, label: str) -> Path:
    targets = [("orchestrator", ORCH + r) for r in ORCH_ROUTES]
    targets += [(p, u) for p, urls in EXTERNAL.items() for u in urls]
    rows = []
    for proj, url in targets:
        m = measure(url, runs, timeout)
        m["project"] = proj
        rows.append(m)
        print(f"{proj:12} {m['first_ms']:>9} {m['warm_ms']!s:>9}  {m['code']}  {url}")
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = OUT / f"{stamp}{'-' + label if label else ''}.json"
    path.write_text(json.dumps({"at": stamp, "label": label, "runs": runs, "rows": rows}, indent=1))
    print(f"\n→ {path}")
    return path


def compare(a: Path, b: Path) -> None:
    A = {r["url"]: r for r in json.loads(a.read_text())["rows"]}
    B = {r["url"]: r for r in json.loads(b.read_text())["rows"]}
    print(f"{'url':60} {'1er avant':>10} {'1er après':>10} {'chaud av.':>10} {'chaud ap.':>10}")
    tot = {"fa": 0.0, "fb": 0.0, "wa": 0.0, "wb": 0.0}
    for url, ra in A.items():
        rb = B.get(url)
        if not rb:
            continue
        print(f"{url[-60:]:60} {ra['first_ms']:>10} {rb['first_ms']:>10} "
              f"{ra['warm_ms']!s:>10} {rb['warm_ms']!s:>10}")
        tot["fa"] += ra["first_ms"]
        tot["fb"] += rb["first_ms"]
        tot["wa"] += ra["warm_ms"] or 0
        tot["wb"] += rb["warm_ms"] or 0
    print(f"\nSomme premier appel : {tot['fa']:.0f} ms → {tot['fb']:.0f} ms")
    print(f"Somme à chaud       : {tot['wa']:.0f} ms → {tot['wb']:.0f} ms")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--label", default="")
    ap.add_argument("--compare", nargs=2, type=Path)
    a = ap.parse_args()
    if a.compare:
        compare(*a.compare)
    else:
        run(a.runs, a.timeout, a.label)


if __name__ == "__main__":
    main()
