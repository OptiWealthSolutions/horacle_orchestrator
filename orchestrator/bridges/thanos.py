"""Thanos : lecture des fichiers du dépôt (stratégies versionnées, hypothèses, ledger des runs, leçons).

Lecture seule. Les chiffres viennent tels quels du ledger (`runs/ledger.jsonl`) : aucun recalcul ici.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import cached, git_dirty, git_log, safe

ROOT = Path("/Users/leolombardini/Projets/Thanos")
KEY_METRICS = ("Sharpe", "CAGR", "Max drawdown", "Sortino", "PSR", "DSR")


def _strategies() -> list[dict]:
    out = []
    for d in sorted((ROOT / "strategies").iterdir()):
        if not d.is_dir() or d.name.startswith(("_", ".")):
            continue
        versions = sorted((p.stem.replace("_", ".").lstrip("v") for p in d.glob("v*_*.py")),
                          key=lambda v: tuple(int(x) for x in v.split(".") if x.isdigit()))
        last_change, last_date = "", ""
        cl = d / "CHANGELOG.md"
        if cl.exists():
            m = re.search(r"^## `[^`]+` — (\S+)\n(?:- )?(.+)$", cl.read_text(encoding="utf-8"), re.MULTILINE)
            if m:
                last_date, last_change = m.group(1), m.group(2).strip()[:220]
        mtime = max((p.stat().st_mtime for p in d.glob("*.py")), default=0)
        out.append({"name": d.name, "versions": versions, "latest": versions[-1] if versions else None,
                    "changed": last_date, "note": last_change, "mtime": mtime})
    out.sort(key=lambda s: s["mtime"], reverse=True)
    return out


def _hypotheses() -> list[dict]:
    out = []
    for f in (ROOT / "knowledge/hypotheses").glob("H*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        concl = d.get("conclusion")
        if isinstance(concl, dict):
            concl = concl.get("text") or concl.get("summary") or json.dumps(concl, ensure_ascii=False)
        out.append({"id": d.get("id"), "title": d.get("title"), "status": d.get("status"),
                    "archived": bool(d.get("archived")), "kind": d.get("kind"),
                    "updated": d.get("updated") or d.get("created"),
                    "conclusion": (concl or "")[:280] if isinstance(concl, str) else ""})
    out.sort(key=lambda h: h["updated"] or "", reverse=True)
    return out


def _runs(limit: int = 25) -> list[dict]:
    f = ROOT / "runs/ledger.jsonl"
    if not f.exists():
        return []
    rows = []
    for line in f.read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        m = d.get("metrics") or {}
        rows.append({"run_id": d.get("run_id"), "kind": d.get("kind"), "at": d.get("at"),
                     "strategy": d.get("strategy"), "version": d.get("strategy_version"),
                     "symbol": d.get("symbol"), "source": d.get("data_source"), "n_trials": d.get("n_trials"),
                     "window": [d.get("first", "")[:10], d.get("last", "")[:10]],
                     "metrics": {k: m.get(k) for k in KEY_METRICS if k in m}})
    rows.sort(key=lambda r: r["at"] or "", reverse=True)
    return rows[:limit]


def _best(limit: int = 3) -> dict:
    """Meilleurs Sharpe du ledger (un run par stratégie × symbole), sur tout le ledger et sur le dernier lot testé.

    Chiffres tels quels : un backtest sur tout l'échantillon (pas un hors-échantillon). Le DSR dit si le Sharpe
    résiste au nombre d'essais.
    """
    f = ROOT / "runs/ledger.jsonl"
    if not f.exists():
        return {"overall": [], "latest": [], "latest_day": None}
    runs = []
    for line in f.read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        m = d.get("metrics") or {}
        if not isinstance(m.get("Sharpe"), (int, float)):
            continue
        runs.append({"run_id": d.get("run_id"), "kind": d.get("kind"), "at": d.get("at") or "",
                     "strategy": d.get("strategy"), "version": d.get("strategy_version"), "symbol": d.get("symbol"),
                     "source": d.get("data_source"), "window": [(d.get("first") or "")[:10], (d.get("last") or "")[:10]],
                     "params": d.get("params") or {}, "costs": d.get("costs") or {},
                     "metrics": {k: m.get(k) for k in (*KEY_METRICS, "Calmar", "Ann. volatility") if k in m}})

    def top(rows: list[dict]) -> list[dict]:
        best: dict[tuple, dict] = {}
        for r in rows:
            k = (r["strategy"], r["symbol"])
            if k not in best or r["metrics"]["Sharpe"] > best[k]["metrics"]["Sharpe"]:
                best[k] = r
        return sorted(best.values(), key=lambda r: -r["metrics"]["Sharpe"])[:limit]

    day = max((r["at"][:10] for r in runs), default=None)
    latest = [r for r in runs if r["at"][:10] == day]
    return {"overall": top(runs), "latest": top(latest), "latest_day": day, "latest_n": len(latest), "n": len(runs)}


def _n_runs() -> int:
    f = ROOT / "runs/ledger.jsonl"
    return sum(1 for x in f.read_text(encoding="utf-8").splitlines() if x.strip()) if f.exists() else 0


def _lessons() -> list[dict]:
    f = ROOT / "knowledge/lessons.md"
    if not f.exists():
        return []
    heads = re.findall(r"^## (\d{4}-\d{2}-\d{2}) — (.+)$", f.read_text(encoding="utf-8"), re.MULTILINE)
    return [{"date": d, "title": t} for d, t in heads][-8:][::-1]


@safe
@cached(30, swr=600)
def overview() -> dict:
    hyps = _hypotheses()
    status_counts: dict[str, int] = {}
    for h in hyps:
        status_counts[h["status"] or "?"] = status_counts.get(h["status"] or "?", 0) + 1
    return {"ok": True, "strategies": _strategies(), "hypotheses": hyps[:30], "hypothesis_status": status_counts,
            "n_hypotheses": len(hyps), "runs": _runs(), "n_runs": _n_runs(), "best": _best(), "lessons": _lessons(),
            "git": git_log(ROOT), "dirty": git_dirty(ROOT)}
