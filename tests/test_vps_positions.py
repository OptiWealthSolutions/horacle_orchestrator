"""Tests unitaires du cron Python multi-VPS `orchestrator.vps_positions`."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime

from orchestrator import store, vps_positions


def _reset_state():
    with vps_positions._lock:
        vps_positions._known_tickets = None
        vps_positions._node_cache.clear()
        vps_positions._node_last_probe.clear()
        vps_positions._node_ever_ok.clear()
        vps_positions._node_thermal.clear()
        vps_positions._ssh_fail_streak.clear()
        vps_positions._alerts.clear()
        vps_positions._last_summary_date = ""
        vps_positions._tg_offset = None
        vps_positions._mute_until = 0.0
        vps_positions._state.update({
            "ok": False,
            "checked_at": None,
            "terminal_running": None,
            "terminal": None,
            "account": None,
            "positions": [],
            "orders_count": 0,
            "today": None,
            "nodes": [],
            "accounts": [],
            "totals": {"accounts_count": 0, "positions_count": 0, "balance": 0.0, "equity": 0.0, "floating_pnl": 0.0, "realized_today": 0.0},
            "error": None,
        })


def _setup_env(monkeypatch, tmp_path, *, nodes=None):
    db_path = tmp_path / "orch.db"
    orig_connect = store._connect
    monkeypatch.setattr(store, "DB_PATH", db_path)
    monkeypatch.setattr(store, "_connect", lambda path=db_path: orig_connect(db_path))
    store.init(db_path)
    _reset_state()

    tg_path = tmp_path / "telegram.json"
    nodes_path = tmp_path / "nodes.json"
    monkeypatch.setattr(vps_positions, "TELEGRAM_PATH", tg_path)
    monkeypatch.setattr(vps_positions, "NODES_PATH", nodes_path)
    vps_positions.save_nodes(nodes or [{
        "id": "honor", "label": "Honor VPS", "host": "100.72.135.100", "port": 22,
        "user": "llomb", "identity_file": "~/.ssh/honor_horacle", "enabled": True,
        "poll_seconds": 60, "expected_accounts": 1, "account_labels": ["Honor Démo 200k"],
    }])
    monkeypatch.setattr(vps_positions.vps, "load_config", lambda: {"enabled": True, "host": "100.72.135.100", "user": "llomb", "identity_file": "~/.ssh/honor_horacle"})
    monkeypatch.setattr(vps_positions.vps, "config_status", lambda cfg: {"connection_state": "ready"})
    monkeypatch.setattr(vps_positions.vps, "build_ssh_argv", lambda cfg, cmd: ["ssh", "dummy"])
    monkeypatch.setattr(vps_positions, "_notify_macos", lambda title, text, sound="Glass": None)
    return tg_path


def _mock_telegram_post(monkeypatch):
    sent = []

    def fake_post(url, json=None, timeout=10):
        sent.append((url, json))

        class R:
            status_code = 200
            content = b'{"ok":true}'

            def json(self):
                return {"ok": True, "result": {"message_id": len(sent)}}

        return R()

    monkeypatch.setattr(vps_positions.httpx, "post", fake_post)
    return sent


def test_vps_positions_opened_and_closed(monkeypatch, tmp_path):
    _setup_env(monkeypatch, tmp_path)
    notified = []
    monkeypatch.setattr(vps_positions, "_notify_macos", lambda title, text, sound="Glass": notified.append((title, text)))

    payloads = [
        {"ok": True, "terminal_running": True, "terminal": {"connected": True, "trade_allowed": True}, "account": {"login": 1515472519, "equity": 200000.0, "balance": 200000.0}, "positions": [], "orders_count": 0, "error": None},
        {
            "ok": True,
            "terminal_running": True,
            "terminal": {"connected": True, "trade_allowed": True},
            "account": {"login": 1515472519, "equity": 200012.5, "balance": 200000.0},
            "positions": [{"ticket": 101, "symbol": "US100.cash", "type": "BUY", "volume": 0.1, "price_open": 21000.0, "price_current": 21012.5, "sl": 20950.0, "tp": 21100.0, "profit": 12.5}],
            "orders_count": 0,
            "error": None,
        },
        {"ok": True, "terminal_running": True, "terminal": {"connected": True, "trade_allowed": True}, "account": {"login": 1515472519, "equity": 200025.0, "balance": 200025.0}, "positions": [], "orders_count": 0, "error": None},
    ]

    monkeypatch.setattr(
        vps_positions.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(args=["ssh"], returncode=0, stdout=json.dumps(payloads.pop(0)).encode("utf-8"), stderr=b""),
    )

    st1 = vps_positions.check(notify=True)
    assert st1["ok"] is True
    assert st1["positions"] == []
    assert notified == []

    st2 = vps_positions.check(notify=True)
    assert len(st2["positions"]) == 1
    assert len(notified) == 1
    assert "US100.cash BUY" in notified[0][1]

    st3 = vps_positions.check(notify=True)
    assert st3["positions"] == []
    assert len(notified) == 1

    actions = [e["action"] for e in store.events_of("vps_positions", 10)]
    assert "opened" in actions
    assert "closed" in actions


def test_vps_positions_telegram_and_watchdog(monkeypatch, tmp_path):
    _setup_env(monkeypatch, tmp_path)
    vps_positions.save_telegram_config({"enabled": True, "bot_token": "123456789:ABCDEF_TEST_TOKEN", "chat_id": "999888"})
    sent = _mock_telegram_post(monkeypatch)

    down_payload = {
        "ok": True,
        "terminal_running": True,
        "terminal": {"connected": True, "trade_allowed": False},
        "account": {"login": 1515472519, "equity": 200000.0, "balance": 200000.0},
        "positions": [],
        "orders_count": 0,
        "error": None,
    }
    monkeypatch.setattr(
        vps_positions.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(args=["ssh"], returncode=0, stdout=json.dumps(down_payload).encode("utf-8"), stderr=b""),
    )
    vps_positions.check(notify=True)
    vps_positions.check(notify=True)
    assert len(sent) == 1
    assert "AutoTrading" in sent[0][1]["text"]

    up_payload = {**down_payload, "terminal": {"connected": True, "trade_allowed": True}}
    monkeypatch.setattr(
        vps_positions.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(args=["ssh"], returncode=0, stdout=json.dumps(up_payload).encode("utf-8"), stderr=b""),
    )
    vps_positions.check(notify=True)
    assert len(sent) == 2
    assert "réactivé" in sent[1][1]["text"]

    monkeypatch.setattr(
        vps_positions.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(args=["ssh"], returncode=255, stdout=b"", stderr=b"Connection timed out"),
    )
    vps_positions.check(notify=True)
    assert len(sent) == 2
    vps_positions.check(notify=True)
    assert len(sent) == 3
    assert "SSH" in sent[2][1]["text"]


def test_telegram_commands_daily_summary_and_job_notify(monkeypatch, tmp_path):
    _setup_env(monkeypatch, tmp_path)
    vps_positions.save_telegram_config({"enabled": True, "bot_token": "123456789:ABCDEF_TEST_TOKEN", "chat_id": "999888"})
    sent = _mock_telegram_post(monkeypatch)

    payload = {
        "ok": True,
        "terminal_running": True,
        "terminal": {"connected": True, "trade_allowed": True, "ping_ms": 25.0},
        "account": {"login": 1515472519, "server": "FTMO-Demo", "balance": 200500.0, "equity": 200600.0},
        "positions": [{"ticket": 303, "symbol": "XAUUSD", "type": "BUY", "volume": 0.1, "price_open": 2650.0, "price_current": 2660.0, "sl": 2640.0, "tp": 2680.0, "profit": 100.0}],
        "orders_count": 0,
        "today": {"date": "2026-12-02", "opened_count": 2, "closed_count": 1, "realized_pnl": 500.0},
        "error": None,
    }
    monkeypatch.setattr(
        vps_positions.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(args=["ssh"], returncode=0, stdout=json.dumps(payload).encode("utf-8"), stderr=b""),
    )

    class FakeGetResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "ok": True,
                "result": [
                    {"update_id": 10, "message": {"chat": {"id": 111111}, "date": 9999999999, "text": "/status"}},
                    {"update_id": 11, "message": {"chat": {"id": 999888}, "date": 9999999999, "text": "/positions"}},
                ],
            }

    monkeypatch.setattr(vps_positions.httpx, "get", lambda *a, **kw: FakeGetResp())
    assert vps_positions.poll_telegram_commands(long_poll_s=0) == 1
    assert "XAUUSD BUY 0.1" in sent[0][1]["text"]

    class FakeDT:
        @classmethod
        def now(cls):
            return datetime(2026, 12, 2, 22, 16)

    monkeypatch.setattr(vps_positions, "datetime", FakeDT)
    vps_positions.check(notify=True)
    vps_positions.check(notify=True)
    daily_msgs = [s[1]["text"] for s in sent if "Bilan MT5" in s[1]["text"]]
    assert len(daily_msgs) == 1
    assert "+500.00 $" in daily_msgs[0]

    vps_positions.notify_job_finished({
        "kind": "mt5_backtest",
        "status": "completed",
        "title": "Backtest US100 M5",
        "summary": {"net_profit": 14200.5, "profit_factor": 1.85, "max_drawdown_pct": 4.2, "total_trades": 120, "win_rate_pct": 58.3},
    })
    assert "Profit Factor : 1.85" in sent[-1][1]["text"]


def test_multi_vps_ovh_two_accounts_and_bare_commands(monkeypatch, tmp_path):
    nodes = [
        {"id": "honor", "label": "Honor VPS", "host": "100.72.135.100", "port": 22, "user": "llomb", "identity_file": "~/.ssh/honor_horacle", "enabled": True, "poll_seconds": 60, "expected_accounts": 1, "account_labels": ["Honor Démo 200k"]},
        {"id": "ovh", "label": "OVHCloud VPS", "host": "100.115.89.1", "port": 22, "user": "Administrator", "identity_file": "~/.ssh/honor_horacle", "enabled": True, "poll_seconds": 300, "expected_accounts": 2, "account_labels": ["OVH Réel #1", "OVH Réel #2"]},
    ]
    _setup_env(monkeypatch, tmp_path, nodes=nodes)
    monkeypatch.setattr(vps_positions.vps, "build_ssh_argv", lambda cfg, cmd: ["ssh", cfg["host"]])

    honor_payload = {
        "ok": True, "terminal_running": True, "instances_count": 1,
        "instances": [{
            "ok": True,
            "terminal": {"connected": True, "trade_allowed": True, "ping_ms": 25.0},
            "account": {"login": 1515472519, "server": "FTMO-Demo", "account_type": "Démo", "balance": 200000.0, "equity": 200000.0},
            "positions": [],
            "orders_count": 0,
            "today": {"date": "2026-12-02", "opened_count": 0, "closed_count": 0, "realized_pnl": 0.0, "deals": []},
        }],
    }
    ovh_payload = {
        "ok": True, "terminal_running": True, "instances_count": 2,
        "instances": [
            {
                "ok": True,
                "terminal": {"connected": True, "trade_allowed": True, "ping_ms": 12.0},
                "account": {"login": 700100, "server": "FTMO-Server", "account_type": "Réel", "trade_mode": 2, "balance": 100500.0, "equity": 100750.0},
                "positions": [{"ticket": 901, "symbol": "EURUSD", "type": "BUY", "volume": 1.0, "price_open": 1.0500, "price_current": 1.0525, "sl": 1.0450, "tp": 1.0600, "profit": 250.0}],
                "orders_count": 0,
                "today": {"date": "2026-12-02", "opened_count": 1, "closed_count": 1, "realized_pnl": 500.0, "deals": []},
            },
            {
                "ok": True,
                "terminal": {"connected": True, "trade_allowed": True, "ping_ms": 12.0},
                "account": {"login": 700200, "server": "FTMO-Server2", "account_type": "Réel", "trade_mode": 2, "balance": 100000.0, "equity": 99900.0},
                "positions": [{"ticket": 902, "symbol": "XAUUSD", "type": "SELL", "volume": 0.5, "price_open": 2650.0, "price_current": 2652.0, "sl": 2665.0, "tp": 2620.0, "profit": -100.0}],
                "orders_count": 1,
                "today": {"date": "2026-12-02", "opened_count": 1, "closed_count": 0, "realized_pnl": 0.0, "deals": []},
            },
        ],
    }

    ssh_calls = []

    def fake_run(argv, *a, **kw):
        host = argv[1]
        ssh_calls.append(host)
        p = honor_payload if "100.72.135.100" in host else ovh_payload
        return subprocess.CompletedProcess(args=argv, returncode=0, stdout=json.dumps(p).encode("utf-8"), stderr=b"")

    monkeypatch.setattr(vps_positions.subprocess, "run", fake_run)

    st = vps_positions.check(notify=False, due_only=True)
    assert st["totals"]["accounts_count"] == 3
    assert st["totals"]["online_count"] == 3
    assert st["totals"]["equity"] == 400650.0
    assert st["totals"]["positions_count"] == 2
    assert ssh_calls.count("100.115.89.1") == 1

    # Deuxième appel immédiat avec due_only=True : OVH (poll_seconds=300) doit être sauté
    vps_positions.check(notify=False, due_only=True)
    assert ssh_calls.count("100.115.89.1") == 1

    # Mot-clé nu "position" et "help"
    pos_txt = vps_positions.handle_telegram_command("position")
    assert "Honor Démo 200k" in pos_txt
    assert "OVH Réel #1" in pos_txt
    assert "OVH Réel #2" in pos_txt
    assert "EURUSD BUY 1.0" in pos_txt
    assert "XAUUSD SELL 0.5" in pos_txt

    help_txt = vps_positions.handle_telegram_command("help")
    assert "OVH Réel #1 #700100" in help_txt
    assert "OVH Réel #2 #700200" in help_txt

    ftmo_txt = vps_positions.handle_telegram_command("ftmo")
    assert "Réel 100k" in ftmo_txt
    assert "Démo 200k" in ftmo_txt


def test_extended_telegram_commands_and_mute(monkeypatch, tmp_path):
    _setup_env(monkeypatch, tmp_path)
    vps_positions.save_telegram_config({"enabled": True, "bot_token": "123456789:ABCDEF_TEST_TOKEN", "chat_id": "999888"})

    payload = {
        "ok": True,
        "terminal_running": True,
        "terminal": {"connected": True, "trade_allowed": True, "ping_ms": 22.0},
        "account": {"login": 1515472519, "server": "FTMO-Demo", "balance": 201200.0, "equity": 201350.0},
        "positions": [{"ticket": 404, "symbol": "US100.cash", "type": "BUY", "volume": 0.1, "price_open": 21000.0, "price_current": 21015.0, "sl": 0.0, "tp": 0.0, "profit": 150.0}],
        "orders_count": 0,
        "today": {
            "date": "2026-12-02",
            "opened_count": 1,
            "closed_count": 1,
            "realized_pnl": 1200.0,
            "deals": [
                {"ticket": 1, "symbol": "US100.cash", "type": "BUY", "entry": "OUT", "volume": 0.2, "price": 21100.0, "net": 1200.0, "time": "14:15:00", "comment": ""},
            ],
        },
        "error": None,
    }
    monkeypatch.setattr(
        vps_positions.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(args=["ssh"], returncode=0, stdout=json.dumps(payload).encode("utf-8"), stderr=b""),
    )

    ftmo = vps_positions.handle_telegram_command("/ftmo")
    assert "Suivi FTMO" in ftmo
    assert "11 350.00 $" in ftmo.replace("\u202f", " ")
    assert "21 350.00 $" in ftmo.replace("\u202f", " ")

    trades = vps_positions.handle_telegram_command("/trades")
    assert "US100.cash BUY 0.2" in trades
    assert "+1200.00 $" in trades

    store.add_vps_job({"job_uid": "j1", "kind": "mt5_backtest", "title": "BT Test", "status": "completed", "summary": {"net_profit": 5000, "profit_factor": 1.6}})
    bts = vps_positions.handle_telegram_command("/backtests")
    assert "BT Test" in bts
    assert "PF 1.6" in bts

    r_warn = vps_positions.handle_telegram_command("/restart_mt5")
    assert "CONFIRM" in r_warn

    m_on = vps_positions.handle_telegram_command("/mute 2h")
    assert "sourdine" in m_on
    assert vps_positions._is_muted() is True
    assert vps_positions.notify_job_finished({"kind": "mt5_backtest", "status": "completed", "title": "X"}) is None
    m_off = vps_positions.handle_telegram_command("/mute off")
    assert "réactivées" in m_off
    assert vps_positions._is_muted() is False


def test_thermal_sensor_commands_and_watchdog(monkeypatch, tmp_path):
    _setup_env(monkeypatch, tmp_path)
    vps_positions.save_telegram_config({"enabled": True, "bot_token": "123456789:ABCDEF_TEST_TOKEN", "chat_id": "999888"})
    sent = _mock_telegram_post(monkeypatch)

    # 1) /temp et /vps affichent CPU Package + cœurs + SSD + anti-veille
    monkeypatch.setattr(
        vps_positions.vps,
        "probe_health",
        lambda cfg: {
            "ok": True,
            "metrics": {
                "os": "Microsoft Windows 11",
                "cpu_pct": 12.0,
                "ram_free_mb": 7200,
                "ram_total_mb": 16000,
                "disk_free_gb": 120.5,
                "mt5_processes": 1,
                "cpu_temp_c": 54.0,
                "cpu_core_avg_c": 50.5,
                "core_temps": {"CPU Core #1": 49.0, "CPU Core #2": 54.0},
                "ssd_temp_c": 41.0,
                "ssd_max_c": 83.0,
                "temp_source": "librehardwaremonitor",
                "keep_awake": True,
            },
        },
    )

    temp_txt = vps_positions.handle_telegram_command("température")
    assert "54.0 °C" in temp_txt
    assert "41.0 °C" in temp_txt
    assert "Anti-veille : actif" in temp_txt
    assert "Core #1: 49°C" in temp_txt

    vps_txt = vps_positions.handle_telegram_command("/vps")
    assert "CPU 54.0 °C" in vps_txt
    assert "SSD 41.0 °C" in vps_txt

    # 2) Watchdog thermique : 2 lignes (_thermal + JSON MT5), surchauffe >= 88°C puis retour <= 80°C
    hot_line = json.dumps({"_thermal": {"cpu_temp_c": 91.5, "ssd_temp_c": 44.0, "source": "librehardwaremonitor", "sampled_at": 1}})
    cool_line = json.dumps({"_thermal": {"cpu_temp_c": 62.0, "ssd_temp_c": 41.0, "source": "librehardwaremonitor", "sampled_at": 2}})
    mt5_line = json.dumps({
        "ok": True, "terminal_running": True,
        "terminal": {"connected": True, "trade_allowed": True},
        "account": {"login": 1515472519, "equity": 200000.0, "balance": 200000.0},
        "positions": [], "orders_count": 0, "error": None,
    })
    outs = [f"{hot_line}\n{mt5_line}", f"{cool_line}\n{mt5_line}"]
    monkeypatch.setattr(
        vps_positions.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(args=["ssh"], returncode=0, stdout=outs.pop(0).encode("utf-8"), stderr=b""),
    )

    st_hot = vps_positions.check(notify=True)
    assert st_hot["thermal"]["honor"]["cpu_temp_c"] == 91.5
    assert any("Surchauffe CPU (91.5 °C" in body["text"] for _, body in sent)

    st_cool = vps_positions.check(notify=True)
    assert st_cool["thermal"]["honor"]["cpu_temp_c"] == 62.0
    assert any("revenue à la normale (62.0 °C)" in body["text"] for _, body in sent)


def test_failed_node_retries_after_every_s_and_ovh_setup_has_unattended(monkeypatch, tmp_path):
    nodes = [
        {"id": "ovh", "label": "OVHCloud VPS", "host": "100.115.89.1", "port": 22, "user": "Administrator", "identity_file": "~/.ssh/honor_horacle", "enabled": True, "poll_seconds": 300, "expected_accounts": 2, "account_labels": ["OVH #1", "OVH #2"]},
    ]
    _setup_env(monkeypatch, tmp_path, nodes=nodes)
    monkeypatch.setattr(vps_positions.vps, "build_ssh_argv", lambda cfg, cmd: ["ssh", cfg["host"]])

    calls = []

    def fake_run(argv, *a, **kw):
        calls.append(1)
        if len(calls) == 1:
            return subprocess.CompletedProcess(args=argv, returncode=255, stdout=b"", stderr=b"Operation timed out")
        return subprocess.CompletedProcess(
            args=argv,
            returncode=0,
            stdout=json.dumps({
                "ok": True, "terminal_running": True, "instances_count": 1,
                "instances": [{"ok": True, "terminal": {"connected": True, "trade_allowed": True}, "account": {"login": 510350436, "server": "FTMO-Server", "account_type": "Réel", "balance": 100000.0, "equity": 100000.0}, "positions": [], "orders_count": 0}],
            }).encode("utf-8"),
            stderr=b"",
        )

    monkeypatch.setattr(vps_positions.subprocess, "run", fake_run)

    st1 = vps_positions.check(notify=False, due_only=True)
    assert st1["ok"] is False
    # Simule le passage de 65 s (< 300 s) : un nœud en échec doit être retenté au tick suivant
    with vps_positions._lock:
        vps_positions._node_last_probe["ovh"] -= 65
    st2 = vps_positions.check(notify=False, due_only=True)
    assert st2["ok"] is True
    assert len(calls) == 2

    setup_cmd = vps_positions.ovh_setup_command()
    assert "--unattended" in setup_cmd
    assert "MaxDisconnectionTime" in setup_cmd
