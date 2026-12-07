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
