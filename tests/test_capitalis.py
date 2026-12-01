"""Tests du pont Capitalis, de son enregistrement dans services.toml et de la route /api/capitalis."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from orchestrator import main as orch_main
from orchestrator import registry, store
from orchestrator.bridges import _CACHE, capitalis
from orchestrator.main import app


def test_registry_contains_capitalis():
    reg = registry.load()
    assert "capitalis" in reg.projects
    p = reg.projects["capitalis"]
    assert p.branch == "feat/sector-composite-scorer"
    assert "capitalis-api" in reg.services
    assert "capitalis-web" in reg.services
    assert reg.services["capitalis-api"].port == 8003
    assert reg.services["capitalis-web"].port == 3002
    assert {"capitalis-decision", "capitalis-tracker", "capitalis-portfolios"} <= set(reg.databases)


def _make_fixtures(tmp_path: Path) -> tuple[Path, Path]:
    data = tmp_path / "data"
    reports = tmp_path / "reports"
    data.mkdir()
    reports.mkdir()

    # decision_v2.db
    with sqlite3.connect(data / "decision_v2.db") as con:
        con.executescript("""
            CREATE TABLE decision_mandates (
                user_id TEXT, portfolio_id TEXT, portfolio_kind TEXT, payload TEXT,
                last_risky_target REAL, last_committed_at TEXT, created_at TEXT, updated_at TEXT
            );
            CREATE TABLE qual_reports (
                id INTEGER PRIMARY KEY, user_id TEXT, ticker TEXT, as_of TEXT, provider TEXT,
                model TEXT, composite REAL, accepted INTEGER, veto INTEGER, assessment TEXT,
                payload TEXT, created_at TEXT
            );
            CREATE TABLE execution_plans (
                user_id TEXT, portfolio_id TEXT, ticker TEXT, started_at TEXT,
                anchor_price_local REAL, total_shares REAL, n_tranches INTEGER, status TEXT, updated_at TEXT
            );
            CREATE TABLE plan_journal (
                id INTEGER PRIMARY KEY, user_id TEXT, portfolio_id TEXT, created_at TEXT, payload TEXT
            );
            CREATE TABLE revenue_geography (
                id INTEGER PRIMARY KEY, user_id TEXT, ticker TEXT, fiscal_year TEXT, payload TEXT, created_at TEXT
            );
        """)
        con.execute(
            "INSERT INTO decision_mandates VALUES (?,?,?,?,?,?,?,?)",
            ("u1", "tracker:p1", "tracker",
             json.dumps({"target_vol": 0.19, "envelope": "CTO", "base_currency": "EUR", "cash_balance": 30000}),
             0.925, "2026-10-28T10:00:00Z", "2026-10-28T09:00:00Z", "2026-10-28T18:00:00Z"),
        )
        con.execute(
            "INSERT INTO qual_reports VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (1, "u1", "RMBS", "2026-10-29", "p", "gemini", 4.859, 1, 0,
             json.dumps({"distinct_sources": 6, "coverage": 1.0}), "{}", "2026-10-29"),
        )
        con.execute(
            "INSERT INTO execution_plans VALUES (?,?,?,?,?,?,?,?,?)",
            ("u1", "tracker:p1", "RMBS", "2026-10-28", 55.2, 40.0, 2, "active", "2026-10-28"),
        )
        con.execute("INSERT INTO plan_journal VALUES (1, 'u1', 'tracker:p1', '2026-10-28', '{}')")
        con.execute("INSERT INTO revenue_geography VALUES (1, 'u1', 'RMBS', '2025', '{}', '2026-10-29')")

    # tracker_v2.db
    with sqlite3.connect(data / "tracker_v2.db") as con:
        con.executescript("CREATE TABLE tracker_portfolios (id TEXT, user_id TEXT, name TEXT, data TEXT, created_at TEXT);")
        con.execute(
            "INSERT INTO tracker_portfolios VALUES (?,?,?,?,?)",
            ("p1", "u1", "IBKR_30k",
             json.dumps({"positions": [
                 {"ticker": "RMBS", "weight": 0.15, "shares": 40, "entry_price": 55.0, "is_entered": True, "notes": "Core"},
                 {"ticker": "BWXT", "weight": 0.10, "shares": 0, "entry_price": 0, "is_entered": False, "notes": "Attente"},
             ]}),
             "2026-10-28 09:00:00"),
        )

    # portfolios_v2.db
    with sqlite3.connect(data / "portfolios_v2.db") as con:
        con.executescript("""
            CREATE TABLE portfolios (
                id TEXT, user_id TEXT, name TEXT, tickers TEXT, weights TEXT,
                capital REAL, method TEXT, created_at TEXT
            );
        """)
        con.execute(
            "INSERT INTO portfolios VALUES (?,?,?,?,?,?,?,?)",
            ("opt1", "u1", "PF_TIER_3", json.dumps(["RMBS", "BWXT"]), json.dumps([0.6, 0.4]),
             100000.0, "HRP", "2026-10-30 06:56:07"),
        )

    # equity_scored.csv
    (data / "equity_scored.csv").write_text(
        "Ticker,longName,Sector,country,currentPrice,CAGR,Vol_Ann,Sharpe,trailingPE,returnOnEquity,F_Score,Total_Score\n"
        "RMBS,Rambus Inc.,Technology,United States,55.2,0.32,0.41,0.95,28.5,0.22,8,92.4\n"
        "BWXT,BWX Technologies,Industrials,United States,112.0,0.21,0.25,0.88,31.0,0.29,7,88.1\n",
        encoding="utf-8",
    )

    # PDF report
    (reports / "CAPITALIS_TEST_20261030.pdf").write_bytes(b"%PDF-1.4\n")
    return data, reports


def test_capitalis_overview_from_fixtures(tmp_path, monkeypatch):
    data, reports = _make_fixtures(tmp_path)
    monkeypatch.setattr(capitalis, "REPO", tmp_path)
    monkeypatch.setattr(capitalis, "DATA", data)
    monkeypatch.setattr(capitalis, "REPORTS", reports)
    _CACHE.clear()

    res = capitalis.overview(refresh=True)
    assert res["ok"] is True
    assert len(res["mandates"]) == 1
    assert res["mandates"][0]["portfolio_name"] == "IBKR_30k"
    assert res["mandates"][0]["cash_balance"] == 30000.0
    assert res["n_tracker_portfolios"] == 1
    assert res["tracker_portfolios"][0]["entered_positions"] == 1
    assert res["execution_plans"][0]["portfolio_name"] == "IBKR_30k"
    assert res["qual_summary"]["accepted"] == 1
    assert res["qual_summary"]["revenue_geo_tickers"] == 1
    assert res["n_opt_portfolios"] == 1
    assert res["opt_portfolios"][0]["top_holdings"][0]["ticker"] == "RMBS"
    assert res["n_scored"] == 2
    assert res["top_equities"][0]["ticker"] == "RMBS"
    assert res["top_equities"][0]["qual_composite"] == 4.859
    assert len(res["reports"]) == 1
    assert res["reports"][0]["name"] == "CAPITALIS_TEST_20261030.pdf"


def test_capitalis_missing_data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(capitalis, "DATA", tmp_path / "missing")
    _CACHE.clear()
    res = capitalis.overview(refresh=True)
    assert res["ok"] is False
    assert "absent" in res["error"]


def test_api_capitalis_route(tmp_path, monkeypatch):
    data, reports = _make_fixtures(tmp_path)
    monkeypatch.setattr(capitalis, "REPO", tmp_path)
    monkeypatch.setattr(capitalis, "DATA", data)
    monkeypatch.setattr(capitalis, "REPORTS", reports)
    _CACHE.clear()

    c = TestClient(app)
    r = c.get("/api/capitalis?refresh=1")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["n_scored"] == 2


def test_capitalis_picks_crud(tmp_path, monkeypatch):
    db = tmp_path / "orch.db"
    monkeypatch.setattr(store, "DB_PATH", db)

    def connect(path=db):
        c = sqlite3.connect(path)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(store, "_connect", connect)
    store.init(db)

    c = TestClient(app)
    r0 = c.get("/api/capitalis/picks")
    assert r0.status_code == 200
    assert r0.json()["picks"] == []
    assert "Photonique" in r0.json()["domains"]

    # Missing required field -> 422
    bad = c.post("/api/capitalis/picks", json={"ticker": "COHR", "company": "Coherent"})
    assert bad.status_code == 422

    # Batch create
    payload = {
        "picks": [
            {
                "week": "2026-W49",
                "ticker": "COHR",
                "company": "Coherent Corp.",
                "domain": "Photonique",
                "country": "United States",
                "conviction": "forte",
                "horizon": "12-24 mois",
                "macro_context": "Capex optique 800G/1.6T soutenu.",
                "financials": {"price": "98.5 USD", "revenue_growth": "+28%"},
                "thesis": "Leader lasers et transceivers datacenter.",
                "catalysts": "Montée 1.6T en 2027",
                "risks": "Cyclicité capex",
                "sources": [{"title": "Q1 Release", "url": "https://example.com/q1", "date": "2026-11-10"}],
                "agent": "test",
            },
            {
                "week": "2026-W49",
                "ticker": "CCJ",
                "company": "Cameco",
                "domain": "Énergie & Nucléaire",
                "thesis": "Demande électrique datacenters et déficit uranium.",
            },
        ]
    }
    res = c.post("/api/capitalis/picks", json=payload)
    assert res.status_code == 200
    created = res.json()["picks"]
    assert len(created) == 2
    pid = created[0]["id"]

    # Filter by domain
    by_dom = c.get("/api/capitalis/picks?domain=Photonique").json()["picks"]
    assert len(by_dom) == 1 and by_dom[0]["ticker"] == "COHR"
    assert by_dom[0]["financials"]["price"] == "98.5 USD"

    # Update status
    st = c.post(f"/api/capitalis/picks/{pid}/status", json={"status": "watch"})
    assert st.status_code == 200
    assert st.json()["pick"]["status"] == "watch"

    # Filter by status
    assert len(c.get("/api/capitalis/picks?status=watch").json()["picks"]) == 1

    # Invalid status / unknown id
    assert c.post(f"/api/capitalis/picks/{pid}/status", json={"status": "invalid"}).status_code == 422
    assert c.post("/api/capitalis/picks/99999/status", json={"status": "bought"}).status_code == 404


def test_capitalis_analytics_and_md_files(tmp_path, monkeypatch):
    data, reports = _make_fixtures(tmp_path)
    exp_dir = data / "portfolio_lab" / "exposures"
    vol_dir = data / "portfolio_lab" / "vol_methods"
    exp_dir.mkdir(parents=True)
    vol_dir.mkdir(parents=True)

    (exp_dir / "exposures.json").write_text(json.dumps({
        "reference": {"_as_of": "2026-10-28"},
        "comptes": {"M": {"secteur_gics": {"Technology": 0.6, "Energy": 0.4},
                          "pays_classement": {"United States": 0.7, "France": 0.3},
                          "devise_marche": {"USD": 0.7, "EUR": 0.3}}},
    }), encoding="utf-8")

    (vol_dir / "vol_methods.json").write_text(json.dumps({
        "genere_le": "2026-10-30",
        "flat_tax": 0.3,
        "comptes": {"M": {
            "capital": 30000,
            "sources": {"gbm": {"methodes": {"actuel": {"rendement": 0.22, "vol": 0.17, "sharpe": 1.15, "beta": 0.94}}}},
            "monte_carlo": {"rebalance": {"1": {"mediane": 0.23, "p05": -0.08, "p01": -0.19, "p95": 0.64,
                                                "prob_perte": 0.12, "perte_max_mediane": -0.11}}},
        }},
    }), encoding="utf-8")

    monkeypatch.setattr(capitalis, "REPO", tmp_path)
    monkeypatch.setattr(capitalis, "DATA", data)
    monkeypatch.setattr(capitalis, "REPORTS", reports)
    _CACHE.clear()

    res = capitalis.overview(refresh=True)
    ibkr = res["analytics"]["accounts"]["IBKR_30k"]
    assert ibkr["secteur_gics"]["Technology"] == 0.6
    assert ibkr["gbm"]["sharpe"] == 1.15
    assert ibkr["monte_carlo"]["rebalance"]["1"]["mediane"] == 0.23

    picks_dir = tmp_path / "md_picks"
    picks_dir.mkdir()
    (picks_dir / "2026-W49_TEST_X.md").write_text("# [TEST] X — Exemple\n\n[Lien](https://example.com)\n",
                                                encoding="utf-8")
    monkeypatch.setattr(orch_main, "PICKS_DIR", picks_dir)
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "orch2.db")
    monkeypatch.setattr(store, "_connect", lambda path=tmp_path / "orch2.db": sqlite3.connect(path))
    with sqlite3.connect(tmp_path / "orch2.db") as con:
        con.executescript(store.SCHEMA)

    c = TestClient(app)
    r = c.get("/api/capitalis/picks")
    assert r.status_code == 200
    md = r.json()["md_files"]
    assert len(md) == 1
    assert md[0]["is_test"] is True
    assert md[0]["title"] == "[TEST] X — Exemple"
