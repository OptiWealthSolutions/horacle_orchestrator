"""Tests unitaires pour le module Track Record live (magic → EA, FTMO rules, courbe équité, exposition nette)."""

from __future__ import annotations

from datetime import datetime

from orchestrator import track_live


def test_resolve_strategy_label():
    custom = {95241: "Horacle_V8_Nasdaq_Cassure_Retest_M5"}
    assert track_live.resolve_strategy_label("", 95241, custom) == "Horacle_V8_Nasdaq_Cassure_Retest_M5"
    assert track_live.resolve_strategy_label("V11 DAX ORB", 95263, {95263: "Horacle_V11_DAX"}) == "Horacle_V11_DAX"
    assert track_live.resolve_strategy_label("Manuel swing", None, custom) == "Manuel swing"
    assert track_live.resolve_strategy_label("", 61447, custom) == "magic:61447"
    assert track_live.resolve_strategy_label("", None, custom) == "Manuel"


def test_compute_metrics_equity_curve_and_strategy():
    trades = [
        {"date": "2026-12-01", "symbol": "US100.cash", "net": 1200.0, "magic": 95241, "comment": ""},
        {"date": "2026-12-02", "symbol": "XAUUSD", "net": -400.0, "magic": 95243, "comment": ""},
        {"date": "2026-12-03", "symbol": "GER40.cash", "net": 600.0, "magic": 95263, "comment": ""},
    ]
    magic_map = {
        95241: "Horacle_V8_Nasdaq_Cassure_Retest_M5",
        95243: "Horacle_V8_Or_Heikin_H4H1_Cassure_M15",
        95263: "Horacle_V11_DAX_Cassure_Ouverture_Londres_M5",
    }
    m = track_live.compute_metrics(trades, initial_balance=100000.0, balance=101400.0, equity=101500.0, magic_map=magic_map)
    strats = {s["strategy"] for s in m["strategies"]}
    assert strats == set(magic_map.values())
    curve = m["equity_curve"]
    assert len(curve) == 5  # départ + 3 jours + live
    assert curve[0]["equity"] == 100000.0
    assert curve[2]["dd_pct"] > 0  # jour négatif -400 sur pic 101200
    assert curve[-1] == {"date": "Live", "equity": 101500.0, "dd_pct": 0.0}


def test_compute_ftmo_rules_thresholds():
    today = datetime.now().date().isoformat()
    # Compte non-FTMO -> None
    assert track_live.compute_ftmo_rules([], initial_balance=8200.0, balance=8200.0, equity=8200.0, category="fond_propre") is None

    # Nominal
    ok_r = track_live.compute_ftmo_rules(
        [{"date": today, "net": 500.0}],
        initial_balance=100000.0,
        balance=100500.0,
        equity=100500.0,
        category="ftmo_100k",
        today_str=today,
    )
    assert ok_r is not None
    assert ok_r["status"] == "ok"
    assert ok_r["daily_loss_pct"] == 0.0
    assert ok_r["daily_remaining_usd"] == 5000.0

    # Warn (>= 3% perte jour)
    warn_r = track_live.compute_ftmo_rules(
        [{"date": today, "net": -3200.0}],
        initial_balance=100000.0,
        balance=96800.0,
        equity=96800.0,
        category="ftmo_trial",
        today_str=today,
    )
    assert warn_r["status"] == "warn"
    assert warn_r["daily_loss_pct"] == 3.2
    assert warn_r["target_applicable"] is True

    # Danger (>= 8% perte totale)
    danger_r = track_live.compute_ftmo_rules(
        [],
        initial_balance=100000.0,
        balance=92000.0,
        equity=91500.0,
        category="ftmo_100k",
        today_str=today,
    )
    assert danger_r["status"] == "danger"
    assert danger_r["total_loss_pct"] == 8.5

    # Breach (>= 5% jour et >= 10% totale)
    breach_r = track_live.compute_ftmo_rules(
        [{"date": today, "net": -5200.0}],
        initial_balance=100000.0,
        balance=94800.0,
        equity=89000.0,
        category="ftmo_100k",
        today_str=today,
    )
    assert breach_r["status"] == "breach"
    assert len(breach_r["alerts"]) == 2


def test_compute_net_exposure_multi_accounts():
    accounts = [
        {
            "label": "FTMO 100k #1",
            "open_positions": [
                {"symbol": "US100.cash", "type": "BUY", "volume": 1.5, "profit": 210.0},
                {"symbol": "XAUUSD", "type": "BUY", "volume": 0.4, "profit": 50.0},
            ],
        },
        {
            "label": "FTMO 100k #2",
            "open_positions": [
                {"symbol": "US100.cash", "type": "BUY", "volume": 1.0, "profit": 140.0},
                {"symbol": "XAUUSD", "type": "SELL", "volume": 0.4, "profit": -30.0},
            ],
        },
    ]
    exp = track_live.compute_net_exposure(accounts)
    by_sym = {e["symbol"]: e for e in exp}
    us100 = by_sym["US100.cash"]
    assert us100["direction"] == "LONG"
    assert us100["net_lots"] == 2.5
    assert us100["floating_pnl"] == 350.0
    assert us100["warning"] == "Cumul LONG sur 2 comptes"
    xau = by_sym["XAUUSD"]
    assert xau["direction"] == "NEUTRE"
    assert xau["net_lots"] == 0.0
    assert xau["warning"] is None


def test_trade_record_ftmo_real_only_and_filters(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from orchestrator import main, vps_positions

    hist = {
        "accounts": {
            "5153484": {
                "login": 5153484, "label": "Fond propre (Blueberry)", "category": "fond_propre",
                "account_type": "Réel", "currency": "EUR", "initial_balance": 8200.0,
                "balance": 8300.0, "equity": 8300.0, "online": False, "updated_at": 1796600000.0,
                "open_positions": [], "closed_trades": [
                    {"ticket": 1, "symbol": "EURUSD", "type": "BUY", "volume": 0.1, "net": 100.0, "time": 1796500000, "date": "2026-12-05"},
                ],
            },
            "1515472519": {
                "login": 1515472519, "label": "FTMO Free Trial (200k)", "category": "ftmo_trial",
                "account_type": "Démo", "currency": "USD", "initial_balance": 200000.0,
                "balance": 204000.0, "equity": 204000.0, "online": True, "updated_at": 1796600000.0,
                "open_positions": [{"ticket": 99, "symbol": "US500.cash", "type": "BUY", "volume": 10.0, "profit": 50.0}],
                "closed_trades": [
                    {"ticket": 2, "symbol": "US500.cash", "type": "BUY", "volume": 10.0, "net": 4000.0, "magic": 61447, "time": 1796510000, "date": "2026-12-05"},
                ],
            },
            "510350436": {
                "login": 510350436, "label": "FTMO 100k #1", "category": "ftmo_100k",
                "account_type": "Réel", "currency": "USD", "initial_balance": 100000.0,
                "balance": 100500.0, "equity": 100600.0, "online": True, "updated_at": 1796600000.0,
                "open_positions": [{"ticket": 101, "symbol": "US100.cash", "type": "BUY", "volume": 1.0, "profit": 100.0, "magic": 95241}],
                "closed_trades": [
                    {"ticket": 10, "position_id": 1001, "symbol": "US100.cash", "type": "BUY", "volume": 2.0,
                     "open_price": 21000.0, "close_price": 21050.0, "profit": 700.0, "commission": -5.0, "swap": 0.0, "net": 695.0,
                     "magic": 95241, "open_time": 1796400000, "time": 1796403600, "date": "2026-12-04"},
                    {"ticket": 11, "position_id": 1002, "symbol": "XAUUSD", "type": "SELL", "volume": 0.5,
                     "open_price": 2700.0, "close_price": 2704.0, "profit": -190.0, "commission": -5.0, "swap": 0.0, "net": -195.0,
                     "magic": 95243, "open_time": 1796410000, "time": 1796411800, "date": "2026-12-04"},
                ],
            },
            "540346868": {
                "login": 540346868, "label": "FTMO 100k #2", "category": "ftmo_100k",
                "account_type": "Réel", "currency": "USD", "initial_balance": 100000.0,
                "balance": 101000.0, "equity": 101000.0, "online": True, "updated_at": 1796600000.0,
                "open_positions": [],
                "closed_trades": [
                    {"ticket": 20, "position_id": 2001, "symbol": "GER40.cash", "type": "SELL", "volume": 3.0,
                     "open_price": 25900.0, "close_price": 25800.0, "profit": 1000.0, "commission": 0.0, "swap": 0.0, "net": 1000.0,
                     "magic": 95263, "open_time": 1796420000, "time": 1796427200, "date": "2026-12-04"},
                ],
            },
        }
    }
    p = tmp_path / "track_history.json"
    import json
    p.write_text(json.dumps(hist))
    monkeypatch.setattr(track_live, "HISTORY_PATH", p)
    monkeypatch.setattr(track_live, "_last_fetch_ts", 1e12)
    monkeypatch.setattr(track_live, "_magic_cache", (1e12, {
        95241: "Horacle_V8_Nasdaq_Cassure_Retest_M5",
        95243: "Horacle_V8_Or_Heikin_H4H1_Cassure_M15",
        95263: "Horacle_V11_DAX_Cassure_Ouverture_Londres_M5",
    }))
    monkeypatch.setattr(vps_positions, "state", lambda: {"accounts": [], "nodes": [], "last_closed_at": 1796600100.0})

    tr = track_live.trade_record()
    assert tr["ok"] is True and tr["scope"] == "ftmo_real"
    # Exclusivement FTMO réels (ni Blueberry Fond propre, ni FTMO Free Trial Démo)
    assert [a["login"] for a in tr["accounts"]] == ["510350436", "540346868"]
    assert len(tr["open_positions"]) == 1 and tr["open_positions"][0]["symbol"] == "US100.cash"
    assert len(tr["trades"]) == 3
    assert tr["summary"]["total_commission"] == -10.0
    assert tr["summary"]["total_lots"] == 5.5
    assert tr["summary"]["best_trade"] == 1000.0
    assert tr["summary"]["worst_trade"] == -195.0
    assert tr["trades"][0]["symbol"] == "GER40.cash" and tr["trades"][0]["points"] == 100.0
    assert tr["trades"][1]["points"] == -4.0  # SELL 2700 -> 2704 = -4 pts

    # Filtre via route FastAPI
    client = TestClient(main.app)
    resp = client.get("/api/trading/trade-record?login=510350436&outcome=win").json()
    assert resp["ok"] is True
    assert len(resp["trades"]) == 1 and resp["trades"][0]["symbol"] == "US100.cash"


def test_vps_positions_close_triggers_track_sync(monkeypatch):
    from orchestrator import store, vps_positions

    sync_calls: list[bool] = []
    monkeypatch.setattr(track_live, "sync_background", lambda force=True: sync_calls.append(force))
    monkeypatch.setattr(vps_positions, "load_nodes", lambda: [
        {"id": "ovh", "label": "OVH", "host": "100.115.89.1", "enabled": True, "poll_seconds": 60}
    ])
    monkeypatch.setattr(vps_positions, "_node_to_vps_cfg", lambda n: n)
    monkeypatch.setattr(vps_positions.vps, "config_status", lambda cfg: {"connection_state": "ready"})
    monkeypatch.setattr(vps_positions, "_maybe_send_daily_summary", lambda *a, **k: None)
    monkeypatch.setattr(store, "log_event", lambda *a, **k: None)

    monkeypatch.setattr(vps_positions, "_known_tickets", {"ovh:510350436:777"})
    monkeypatch.setattr(vps_positions, "_last_closed_at", None)

    monkeypatch.setattr(vps_positions, "_probe_single_node", lambda n, notify=False: {
        "ok": True,
        "id": "ovh",
        "label": "OVH",
        "checked_at": 1796600000.0,
        "instances": [{
            "ok": True,
            "account": {"login": 510350436, "account_type": "Réel", "balance": 101000.0, "equity": 101000.0, "currency": "USD"},
            "positions": [],
            "terminal": {"connected": True, "trade_allowed": True},
            "orders_count": 0,
            "today": {"realized_pnl": 500.0},
        }],
        "positions": [],
        "orders_count": 0,
        "terminal_running": True,
        "error": None,
    })

    st = vps_positions.check(notify=False, due_only=False)
    assert sync_calls == [True]
    assert st["last_closed_at"] is not None

