"""Veille Telegram des VPS : configuration, passage de main, commandes (sans réseau)."""

import importlib.util
import sys
import time
from pathlib import Path

from orchestrator import sentinel

ROOT = Path(__file__).resolve().parents[1]


def _agent(cfg: dict):
    spec = importlib.util.spec_from_file_location("vps_sentinel_t", ROOT / "scripts" / "vps_sentinel.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["vps_sentinel_t"] = mod
    spec.loader.exec_module(mod)
    mod.CFG.clear()
    mod.CFG.update({"stale_s": 90, "listen_port": 8790, "announce": True, "token": "t", **cfg})
    mod._beats.clear()
    return mod


def test_node_config_peers_and_secrets():
    nodes = [{"id": "honor", "label": "Honor", "host": "100.1.1.1", "priority": 1},
             {"id": "ovh", "label": "OVH", "host": "100.2.2.2", "priority": 2}]
    c = sentinel.node_config(nodes[1], nodes, {"port": 8790, "stale_s": 90, "announce": True, "token": "x"},
                             {"bot_token": "b", "chat_id": "42"})
    assert c["bind"] == "100.2.2.2" and c["priority"] == 2 and c["chat_id"] == "42"
    assert c["peers"] == [{"id": "honor", "label": "Honor", "host": "100.1.1.1", "port": 8790, "priority": 1}]


def test_install_script_only_kills_sentinel():
    ps = sentinel.install_script(8790)
    assert "vps_sentinel.py" in ps and "100.64.0.0/10" in ps and "S4U" in ps
    assert "Stop-Process" in ps and "*vps_sentinel.py*" in ps  # seuls les processus de la veille


def test_leadership_order():
    m = _agent({"node_id": "ovh", "label": "OVH", "priority": 2, "peers": [{"id": "honor", "host": "h", "priority": 1}]})
    m._state["started"] = time.time() - 1000
    assert m.should_lead()  # personne ne bat
    m._beats["honor"] = time.time()
    assert not m.should_lead()  # Honor passe avant OVH
    m._beats["honor"] = time.time() - 500
    m._beats["mac"] = time.time() - 10
    assert not m.should_lead()  # le Mac passe avant tout le monde
    m._beats["mac"] = time.time() - 200
    assert m.should_lead()
    h = _agent({"node_id": "honor", "label": "Honor", "priority": 1, "peers": [{"id": "ovh", "host": "o", "priority": 2}]})
    h._state["started"] = time.time() - 1000
    h._beats["ovh"] = time.time()
    assert h.should_lead()  # OVH est moins prioritaire
    h._state["started"] = time.time()
    assert not h.should_lead()  # au démarrage, laisser aux autres le temps de battre


def test_commands_and_positions_text():
    m = _agent({"node_id": "honor", "label": "Honor", "priority": 1, "peers": []})
    snaps = [{"node": "honor", "label": "Honor", "ok": True, "positions": [{"profit": -5}], "instances": [
        {"ok": True, "account": {"login": 1, "account_type": "Démo", "equity": 200000},
         "positions": [{"symbol": "XAUUSD", "type": "BUY", "volume": 1, "price_open": 2000, "price_current": 1995,
                        "profit": -5, "ticket": 9}]}]},
             {"node": "ovh", "label": "OVH", "ok": False, "error": "injoignable (URLError)", "instances": []}]
    txt = m.text_positions(snaps)
    assert "XAUUSD BUY 1" in txt and "OVH : hors ligne" in txt and "-5.00 $" in txt
    assert "indisponible en veille" in m.handle("/backtests")
    assert m.handle("bonjour") is None
    assert "/positions" in m.handle("/help")


def test_mobile_data_flattens_accounts_and_brief(monkeypatch):
    m = _agent({"node_id": "honor", "label": "Honor", "priority": 1, "peers": [], "view_token": "v"})
    snaps = [{"node": "honor", "label": "Honor", "ok": True, "instances": [
        {"ok": True, "account": {"login": 7, "account_type": "Démo", "balance": 100.0, "equity": 95.0, "profit": -5.0},
         "terminal": {"connected": True, "trade_allowed": False}, "today": {"realized_pnl": 2.0, "opened_count": 1},
         "positions": [{"symbol": "EURUSD", "type": "SELL", "volume": 1, "profit": -5.0, "ticket": 3}]}]},
             {"node": "ovh", "label": "OVH", "ok": False, "error": "injoignable", "instances": []}]
    monkeypatch.setattr(m, "all_snapshots_cached", lambda: snaps)
    m.set_brief.__globals__["BRIEF"] = Path("/nonexistent/brief.json")  # écriture refusée : ignorée
    m.set_brief({"today": [{"title": "x"}]})
    d = m.mobile_data()
    assert d["totals"] == {"equity": 95.0, "balance": 100.0, "floating": -5.0, "n_positions": 1}
    assert d["accounts"][0]["autotrading"] is False and d["positions"][0]["login"] == 7
    assert d["offline"] == [{"label": "OVH", "error": "injoignable"}] and d["brief"]["today"][0]["title"] == "x"
    assert d["by_type"] == [{"type": "Démo", "equity": 95.0, "balance": 100.0, "floating": -5.0, "realized_today": 2.0,
                             "n_accounts": 1, "n_positions": 1}]


def test_mobile_url_carries_view_token():
    url = sentinel.mobile_url({"host": "100.1.1.1"}, {"port": 8790, "view_token": "abc"})
    assert url == "http://100.1.1.1:8790/m?k=abc"
