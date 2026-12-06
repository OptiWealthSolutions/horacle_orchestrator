"""Capitalis (`~/Projets/capitalis_terminal`) : bases SQLite et exports lus en LECTURE SEULE.

Portefeuilles (tracker_v2.db, portfolios_v2.db), mandats, plans d'exécution et analyses qualitatives
(decision_v2.db), univers scoré (equity_scored.csv) et rapports PDF (reports/). Aucune écriture, aucun recalcul.
"""

from __future__ import annotations

import csv
import json
import math
import sqlite3
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from . import cached, git_log, safe

REPO = Path("/Users/leolombardini/Projets/capitalis_terminal")
DATA = REPO / "data"
REPORTS = REPO / "reports"


def _con(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=3)
    con.row_factory = sqlite3.Row
    return con


def _q(con: sqlite3.Connection, sql: str, *args) -> list[dict]:
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    except sqlite3.OperationalError:
        return []


def _j(raw: object, default):
    if isinstance(raw, (dict, list)):
        return raw
    if not raw or not isinstance(raw, str):
        return default
    try:
        return json.loads(raw)
    except ValueError:
        return default


def _f(raw: object) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        v = float(raw)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=UTC).isoformat()


def _read_decision(db_path: Path) -> dict:
    empty = {
        "mandates": [],
        "execution_plans": [],
        "qual_summary": {"total": 0, "accepted": 0, "veto": 0, "distinct_tickers": 0,
                         "latest_as_of": None, "revenue_geo_tickers": 0},
        "qual_reports": [],
        "qual_by_ticker": {},
        "plan_journal_count": 0,
        "plan_journal_latest": None,
    }
    if not db_path.exists() or db_path.stat().st_size == 0:
        return empty
    with _con(db_path) as con:
        mandates = []
        for r in _q(con, """SELECT portfolio_id, portfolio_kind, last_risky_target,
                                   last_committed_at, updated_at, payload
                            FROM decision_mandates ORDER BY updated_at DESC"""):
            p = _j(r.get("payload"), {})
            mandates.append({
                "portfolio_id": r["portfolio_id"],
                "portfolio_kind": r.get("portfolio_kind"),
                "last_risky_target": _f(r.get("last_risky_target")),
                "last_committed_at": r.get("last_committed_at"),
                "updated_at": r.get("updated_at"),
                "target_vol": _f(p.get("target_vol")),
                "envelope": p.get("envelope"),
                "base_currency": p.get("base_currency"),
                "cash_balance": _f(p.get("cash_balance")),
                "monthly_contribution": _f(p.get("monthly_contribution")),
            })

        exec_plans = []
        for r in _q(con, """SELECT portfolio_id, ticker, started_at, anchor_price_local,
                                   total_shares, n_tranches, status, updated_at
                            FROM execution_plans ORDER BY started_at DESC, portfolio_id, ticker"""):
            exec_plans.append({
                "portfolio_id": r["portfolio_id"],
                "ticker": r["ticker"],
                "started_at": r.get("started_at"),
                "anchor_price_local": _f(r.get("anchor_price_local")),
                "total_shares": _f(r.get("total_shares")),
                "n_tranches": r.get("n_tranches"),
                "status": r.get("status"),
                "updated_at": r.get("updated_at"),
            })

        all_qual = _q(con, """SELECT id, ticker, as_of, model, composite, accepted, veto, assessment
                              FROM qual_reports ORDER BY as_of DESC, id DESC""")
        latest_by_ticker: dict[str, dict] = {}
        for r in all_qual:
            t = str(r.get("ticker") or "").upper()
            if not t or t in latest_by_ticker:
                continue
            assess = _j(r.get("assessment"), {})
            latest_by_ticker[t] = {
                "ticker": t,
                "as_of": r.get("as_of"),
                "model": r.get("model"),
                "composite": _f(r.get("composite")),
                "accepted": bool(r.get("accepted")),
                "veto": bool(r.get("veto")),
                "distinct_sources": assess.get("distinct_sources"),
                "coverage": _f(assess.get("coverage")),
            }
        qual_reports = sorted(
            latest_by_ticker.values(),
            key=lambda x: (x["composite"] if x["composite"] is not None else -1.0, x["as_of"] or ""),
            reverse=True,
        )[:30]
        geo_rows = _q(con, "SELECT COUNT(DISTINCT ticker) AS n FROM revenue_geography")
        pj_rows = _q(con, "SELECT COUNT(*) AS n, MAX(created_at) AS latest FROM plan_journal")
        qual_summary = {
            "total": len(all_qual),
            "accepted": sum(1 for r in all_qual if r.get("accepted")),
            "veto": sum(1 for r in all_qual if r.get("veto")),
            "distinct_tickers": len(latest_by_ticker),
            "latest_as_of": max((r.get("as_of") or "" for r in all_qual), default="") or None,
            "revenue_geo_tickers": (geo_rows[0]["n"] if geo_rows else 0) or 0,
        }
    return {
        "mandates": mandates,
        "execution_plans": exec_plans,
        "qual_summary": qual_summary,
        "qual_reports": qual_reports,
        "qual_by_ticker": latest_by_ticker,
        "plan_journal_count": (pj_rows[0]["n"] if pj_rows else 0) or 0,
        "plan_journal_latest": pj_rows[0]["latest"] if pj_rows else None,
    }


def _read_tracker(db_path: Path, mandate_by_pid: dict[str, dict]) -> tuple[int, list[dict], dict[str, str]]:
    if not db_path.exists() or db_path.stat().st_size == 0:
        return 0, [], {}
    with _con(db_path) as con:
        cnt = _q(con, "SELECT COUNT(*) AS n FROM tracker_portfolios")
        n_total = (cnt[0]["n"] if cnt else 0) or 0
        rows = _q(con, "SELECT id, name, data, created_at FROM tracker_portfolios ORDER BY created_at DESC")

    id_to_name: dict[str, str] = {}
    parsed: list[dict] = []
    for r in rows:
        pid = f"tracker:{r['id']}"
        name = r.get("name") or pid
        id_to_name[pid] = name
        id_to_name[str(r["id"])] = name
        data = _j(r.get("data"), {})
        raw_pos = data.get("positions") if isinstance(data, dict) else []
        positions = []
        for p in raw_pos if isinstance(raw_pos, list) else []:
            if not isinstance(p, dict):
                continue
            shares = _f(p.get("shares")) or 0.0
            entered = bool(p.get("is_entered")) if "is_entered" in p else shares > 0
            positions.append({
                "ticker": p.get("ticker"),
                "weight": _f(p.get("weight")),
                "shares": shares,
                "entry_price": _f(p.get("entry_price")),
                "entry_date": p.get("entry_date") or "",
                "is_entered": entered,
                "notes": p.get("notes") or "",
            })
        positions.sort(key=lambda x: x["weight"] if x["weight"] is not None else -1.0, reverse=True)
        mandate = mandate_by_pid.get(pid)
        parsed.append({
            "id": r["id"],
            "portfolio_id": pid,
            "name": name,
            "created_at": r.get("created_at"),
            "has_mandate": mandate is not None,
            "mandate": mandate,
            "n_positions": len(positions),
            "entered_positions": sum(1 for x in positions if x["is_entered"]),
            "positions": positions,
        })

    # Mandats d'abord, puis dédoublonnage par nom (le plus récent conservé), plafonné à 20
    parsed.sort(key=lambda x: (1 if x["has_mandate"] else 0, x["created_at"] or ""), reverse=True)
    seen_names: set[str] = set()
    out: list[dict] = []
    for item in parsed:
        if not item["has_mandate"] and item["name"] in seen_names:
            continue
        seen_names.add(item["name"])
        out.append(item)
        if len(out) >= 20:
            break
    return n_total, out, id_to_name


def _read_opt_portfolios(db_path: Path) -> tuple[int, list[dict]]:
    if not db_path.exists() or db_path.stat().st_size == 0:
        return 0, []
    with _con(db_path) as con:
        cnt = _q(con, "SELECT COUNT(*) AS n FROM portfolios")
        n_total = (cnt[0]["n"] if cnt else 0) or 0
        rows = _q(con, "SELECT id, name, tickers, weights, capital, method, created_at FROM portfolios ORDER BY created_at DESC")

    seen: set[str] = set()
    out: list[dict] = []
    for r in rows:
        name = r.get("name") or str(r.get("id"))
        if name in seen:
            continue
        seen.add(name)
        tickers = _j(r.get("tickers"), [])
        weights = _j(r.get("weights"), [])
        holdings: list[dict] = []
        if isinstance(weights, dict):
            holdings = [{"ticker": str(k), "weight": _f(v)} for k, v in weights.items()]
        elif isinstance(tickers, list):
            for idx, t in enumerate(tickers):
                w = _f(weights[idx]) if isinstance(weights, list) and idx < len(weights) else None
                holdings.append({"ticker": str(t), "weight": w})
        holdings.sort(key=lambda x: x["weight"] if x["weight"] is not None else -1.0, reverse=True)
        out.append({
            "id": r.get("id"),
            "name": name,
            "capital": _f(r.get("capital")),
            "method": r.get("method"),
            "created_at": r.get("created_at"),
            "n_tickers": len(tickers) if isinstance(tickers, list) else len(holdings),
            "top_holdings": holdings[:6],
        })
        if len(out) >= 15:
            break
    return n_total, out


def _read_scored(csv_path: Path, qual_by_ticker: dict[str, dict]) -> dict:
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        return {"n_scored": 0, "scored_mtime": None, "sectors": [], "top_equities": []}
    rows = []
    sectors: Counter[str] = Counter()
    with csv_path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            ticker = str(row.get("Ticker") or "").strip()
            if not ticker:
                continue
            sector = str(row.get("Sector") or "").strip()
            if sector:
                sectors[sector] += 1
            score = _f(row.get("Total_Score"))
            q = qual_by_ticker.get(ticker.upper())
            rows.append({
                "ticker": ticker,
                "name": str(row.get("longName") or row.get("shortName") or row.get("Name") or ticker).strip(),
                "sector": sector,
                "country": str(row.get("country") or row.get("Country") or "").strip(),
                "price": _f(row.get("currentPrice") or row.get("Close")),
                "cagr": _f(row.get("CAGR")),
                "vol_ann": _f(row.get("Vol_Ann")),
                "sharpe": _f(row.get("Sharpe")),
                "pe": _f(row.get("trailingPE") or row.get("forwardPE")),
                "roe": _f(row.get("returnOnEquity")),
                "f_score": _f(row.get("F_Score")),
                "total_score": score,
                "qual_composite": q["composite"] if q else None,
                "qual_as_of": q["as_of"] if q else None,
            })
    rows.sort(key=lambda x: x["total_score"] if x["total_score"] is not None else -1e9, reverse=True)
    return {
        "n_scored": len(rows),
        "scored_mtime": _iso(csv_path.stat().st_mtime),
        "sectors": [{"sector": k, "count": v} for k, v in sectors.most_common(12)],
        "top_equities": rows[:30],
    }


def _read_reports(reports_dir: Path) -> list[dict]:
    if not reports_dir.exists():
        return []
    files = [p for p in reports_dir.glob("*.pdf") if p.is_file()]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"name": p.name, "size": p.stat().st_size, "mtime": _iso(p.stat().st_mtime)} for p in files[:15]]


_ACCOUNT_MAP = {"M": "IBKR_30k", "C": "IBKR_risk"}


def _read_analytics(data_dir: Path) -> dict:
    out: dict = {"accounts": {}, "exposures_as_of": None, "vol_genere_le": None, "flat_tax": None}
    exp_path = data_dir / "portfolio_lab" / "exposures" / "exposures.json"
    if exp_path.exists() and exp_path.stat().st_size > 0:
        raw_exp = _j(exp_path.read_text(encoding="utf-8", errors="replace"), {})
        if isinstance(raw_exp, dict):
            ref = raw_exp.get("reference") or {}
            out["exposures_as_of"] = ref.get("_as_of")
            for key, acc_name in _ACCOUNT_MAP.items():
                src = (raw_exp.get("comptes") or {}).get(key)
                if isinstance(src, dict):
                    acc = out["accounts"].setdefault(acc_name, {})
                    for field in ("secteur_gics", "pays_classement", "devise_marche", "revenus_par_zone", "concentration"):
                        if field in src:
                            acc[field] = src[field]

    vm_path = data_dir / "portfolio_lab" / "vol_methods" / "vol_methods.json"
    if vm_path.exists() and vm_path.stat().st_size > 0:
        raw_vm = _j(vm_path.read_text(encoding="utf-8", errors="replace"), {})
        if isinstance(raw_vm, dict):
            out["vol_genere_le"] = raw_vm.get("genere_le")
            out["flat_tax"] = _f(raw_vm.get("flat_tax"))
            out["taux_sans_risque"] = _f(raw_vm.get("taux_sans_risque"))
            for key, acc_name in _ACCOUNT_MAP.items():
                src = (raw_vm.get("comptes") or {}).get(key)
                if not isinstance(src, dict):
                    continue
                acc = out["accounts"].setdefault(acc_name, {})
                acc["capital"] = _f(src.get("capital"))
                srcs = src.get("sources") or {}
                for sk in ("gbm", "bl"):
                    act = ((srcs.get(sk) or {}).get("methodes") or {}).get("actuel")
                    if isinstance(act, dict):
                        acc[sk] = {
                            "rendement": _f(act.get("rendement")),
                            "vol": _f(act.get("vol")),
                            "sharpe": _f(act.get("sharpe")),
                            "beta": _f(act.get("beta")),
                        }
                if isinstance(src.get("monte_carlo"), dict):
                    acc["monte_carlo"] = src["monte_carlo"]
    return out


@safe
@cached(30, swr=600)
def overview() -> dict:
    if not DATA.exists():
        return {"ok": False, "error": f"dossier absent : {DATA}"}
    dec = _read_decision(DATA / "decision_v2.db")
    mandate_by_pid = {m["portfolio_id"]: m for m in dec["mandates"]}
    n_tracker, tracker_portfolios, id_to_name = _read_tracker(DATA / "tracker_v2.db", mandate_by_pid)
    for m in dec["mandates"]:
        m["portfolio_name"] = id_to_name.get(m["portfolio_id"], m["portfolio_id"])
    for ep in dec["execution_plans"]:
        ep["portfolio_name"] = id_to_name.get(ep["portfolio_id"], ep["portfolio_id"])
    n_opt, opt_portfolios = _read_opt_portfolios(DATA / "portfolios_v2.db")
    scored = _read_scored(DATA / "equity_scored.csv", dec["qual_by_ticker"])
    return {
        "ok": True,
        "mandates": dec["mandates"],
        "execution_plans": dec["execution_plans"],
        "plan_journal_count": dec["plan_journal_count"],
        "plan_journal_latest": dec["plan_journal_latest"],
        "qual_summary": dec["qual_summary"],
        "qual_reports": dec["qual_reports"],
        "n_tracker_portfolios": n_tracker,
        "tracker_portfolios": tracker_portfolios,
        "n_opt_portfolios": n_opt,
        "opt_portfolios": opt_portfolios,
        "n_scored": scored["n_scored"],
        "scored_mtime": scored["scored_mtime"],
        "sectors": scored["sectors"],
        "top_equities": scored["top_equities"],
        "analytics": _read_analytics(DATA),
        "reports": _read_reports(REPORTS),
        "git": git_log(REPO, 5),
    }
