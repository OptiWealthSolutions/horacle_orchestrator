"""Tests unitaires du Track Record quantitatif (`orchestrator.track_live`)."""

from __future__ import annotations

from orchestrator import track_live


def test_compute_metrics_quant_math():
    trades = [
        {"ticket": 1, "symbol": "XAUUSD", "type": "BUY", "volume": 0.2, "net": 1200.0, "comment": "V8 Or", "date": "2026-11-25", "time": 1},
        {"ticket": 2, "symbol": "EURUSD", "type": "SELL", "volume": 0.5, "net": -400.0, "comment": "V11 DAX", "date": "2026-11-26", "time": 2},
        {"ticket": 3, "symbol": "US100.cash", "type": "BUY", "volume": 0.3, "net": 800.0, "comment": "V8 Or", "date": "2026-11-27", "time": 3},
        {"ticket": 4, "symbol": "XAUUSD", "type": "SELL", "volume": 0.2, "net": -200.0, "comment": "V11 DAX", "date": "2026-11-28", "time": 4},
        {"ticket": 5, "symbol": "US100.cash", "type": "BUY", "volume": 0.4, "net": 600.0, "comment": "V8 Or", "date": "2026-11-29", "time": 5},
    ]
    m = track_live.compute_metrics(trades, initial_balance=100_000.0, balance=102_000.0, equity=102_000.0)
    assert m["trades_count"] == 5
    assert m["wins"] == 3
    assert m["losses"] == 2
    assert m["win_rate_pct"] == 60.0
    assert m["gross_profit"] == 2600.0
    assert m["gross_loss"] == -600.0
    assert m["profit_factor"] == 4.33
    assert m["net_profit"] == 2000.0
    assert m["return_pct"] == 2.0
    assert m["expectancy"] == 400.0
    assert m["max_dd_usd"] == 400.0
    assert m["recovery_factor"] == 5.0
    assert m["sharpe"] is not None and m["sharpe"] > 0
    assert m["sortino"] is not None and m["sortino"] > 0
    assert m["var_95_usd"] is not None and m["var_95_usd"] >= 0
    assert m["var_99_usd"] is not None and m["var_99_usd"] >= m["var_95_usd"]
    assert m["cvar_95_usd"] is not None and m["cvar_95_usd"] >= m["var_95_usd"]
    assert len(m["strategies"]) == 2
    assert m["strategies"][0]["strategy"] == "V8 Or"


def test_overview_and_import_statement(monkeypatch, tmp_path):
    monkeypatch.setattr(track_live, "HISTORY_PATH", tmp_path / "track_history.json")
    monkeypatch.setattr(track_live, "_last_fetch_ts", 0.0)
    monkeypatch.setattr(track_live.vps_positions, "load_nodes", list)
    monkeypatch.setattr(track_live.vps_positions, "state", lambda: {"accounts": []})
    monkeypatch.setattr(track_live.track, "overview", lambda: {"ok": False})

    ov = track_live.overview(refresh=True)
    assert ov["ok"] is True
    logins = {str(a["login"]) for a in ov["accounts"]}
    assert {"5153484", "1515472519", "510350436", "540346868"}.issubset(logins)

    csv_content = "Date,Symbol,Type,Volume,Profit,Comment\n2026-11-20,EURUSD,BUY,0.1,150.0,HoracleC1\n2026-11-21,XAUUSD,SELL,0.1,-50.0,HoracleC1\n"
    ov2 = track_live.import_statement("5153484", "blueberry.csv", csv_content)
    bb = next(a for a in ov2["accounts"] if str(a["login"]) == "5153484")
    assert bb["metrics"]["trades_count"] == 2
    assert bb["metrics"]["profit_factor"] == 3.0
    assert bb["metrics"]["sharpe"] is not None


def test_sync_from_vps_does_not_clobber_fresh_node_with_stale_vps_positions(monkeypatch, tmp_path):
    monkeypatch.setattr(track_live, "HISTORY_PATH", tmp_path / "track_history.json")
    monkeypatch.setattr(track_live, "_last_fetch_ts", 0.0)
    monkeypatch.setattr(track_live.track, "overview", lambda: {"ok": False})
    monkeypatch.setattr(
        track_live.vps_positions,
        "load_nodes",
        lambda: [
            {"id": "honor", "label": "Honor", "enabled": True},
            {"id": "ovh", "label": "OVH", "enabled": True},
        ],
    )
    # Simule un cache vps_positions périmé où OVH avait timeout mais Honor était en ligne
    monkeypatch.setattr(
        track_live.vps_positions,
        "state",
        lambda: {
            "checked_at": 100.0,
            "nodes": [
                {"id": "honor", "ok": True, "checked_at": 100.0},
                {"id": "ovh", "ok": False, "checked_at": 50.0},
            ],
            "accounts": [{"login": 1515472519, "online": True}],
        },
    )

    def fake_fetch(node):
        if node["id"] == "honor":
            return {
                "ok": True,
                "instances": [{"ok": True, "account": {"login": 1515472519, "server": "FTMO-Demo", "balance": 200000.0, "equity": 200000.0}, "positions": [], "history": {"initial_balance": 200000.0, "closed_trades": []}}],
            }
        return {
            "ok": True,
            "instances": [
                {"ok": True, "account": {"login": 510350436, "server": "FTMO-Server", "account_type": "Réel", "balance": 100000.0, "equity": 100100.0}, "positions": [], "history": {"initial_balance": 100000.0, "closed_trades": []}},
                {"ok": True, "account": {"login": 540346868, "server": "FTMO-Server4", "account_type": "Réel", "balance": 101100.0, "equity": 101100.0}, "positions": [], "history": {"initial_balance": 100000.0, "closed_trades": []}},
            ],
        }

    monkeypatch.setattr(track_live, "_fetch_node_history", fake_fetch)

    ov = track_live.overview(refresh=True)
    by_login = {str(a["login"]): a for a in ov["accounts"]}
    assert by_login["1515472519"]["online"] is True
    assert by_login["510350436"]["online"] is True
    assert by_login["540346868"]["online"] is True
