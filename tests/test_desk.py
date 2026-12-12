"""Desk macro : plan, checklist, compte et journal (sans réseau)."""

from __future__ import annotations

import sqlite3

import pytest

from orchestrator import store
from orchestrator.bridges import desk


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "t.db"

    def connect(p=path):
        con = sqlite3.connect(p, timeout=5)
        con.row_factory = sqlite3.Row
        return con

    monkeypatch.setattr(store, "_connect", connect)
    store.init(path)
    return path


def test_real_plan_parses():
    plan = desk.load_plan()
    assert "_error" not in plan, plan.get("_error")
    assert plan["capital_eur"] > 0 and plan["positions_max"] >= 1 and "score_min" not in plan


def test_plan_errors_fall_back_to_defaults(tmp_path):
    assert desk.load_plan(tmp_path / "absent.md")["_error"]
    bad = tmp_path / "p.md"
    bad.write_text("# plan\n\n```toml\npositions_max = \n```\n", "utf-8")
    p = desk.load_plan(bad)
    assert "invalide" in p["_error"] and p["positions_max"] == desk.PLAN_DEFAULTS["positions_max"]


PLAN = {**desk.PLAN_DEFAULTS, "capital_eur": 10000, "risque_par_trade_pct": 1, "risque_ouvert_max_pct": 3,
        "positions_max": 3, "veto_catalyseur_h": 2, "ecart_entree_max_atr": 1, "disjoncteur_dd_pct": 10}


def test_account_breaker_halves_risk():
    closed = [{"closed_at": 1, "pnl_eur": 500}, {"closed_at": 2, "pnl_eur": -1700}]
    a = desk.account(PLAN, closed, [{"risk_eur": 50}])
    assert a["equity"] == 8800 and a["dd_pct"] == pytest.approx(-16.19, abs=0.01)
    assert a["breaker"] and a["risk_pct"] == 0.5 and a["risk_eur"] == 44.0
    assert a["open_risk_eur"] == 50 and a["n_open"] == 1


def test_checklist_cases():
    # doctrine v0.6 (T-32) : seule la limite de risque bloque ; publications et écart à l'entrée informent
    acct = desk.account(PLAN, [], [])
    ok = desk.checklist(PLAN, direction="long", score=6, evs=[], px=1.1005, atr=0.005, entry=1.1000, zone=(None, None),
                        acct=acct, new_risk=100)
    assert ok["ok"] and ok["gap_atr"] == 0.1
    assert [i["key"] for i in ok["items"] if not i.get("context")] == ["risque"]
    red = [{"ccy": "USD", "event": "CPI", "hours": 1.5, "impact": "red"}]
    near = desk.checklist(PLAN, direction="long", score=6, evs=red, px=1.11, atr=0.005, entry=1.1, zone=None,
                          acct=acct, new_risk=100)
    info = {i["key"]: i for i in near["items"] if i.get("info")}
    assert near["ok"] and info["catalyseur"]["ok"] is None and "CPI" in info["catalyseur"]["why"]
    assert info["zone"]["ok"] is None and "2 ATR" in info["zone"]["why"]
    missing = desk.checklist(PLAN, direction="long", score=None, evs=[], px=None, atr=None, entry=1.1, zone=None,
                             acct=acct, new_risk=None)
    assert missing["ok"] and not missing["missing"]
    full = desk.account(PLAN, [], [{"risk_eur": 290}])
    over = desk.checklist(PLAN, direction="long", score=6, evs=[], px=1.1, atr=0.005, entry=1.1, zone=None,
                          acct=full, new_risk=100)
    assert over["items"][0]["ok"] is False and not over["ok"]


def test_trend_is_information_only():
    # la Tendance du Hub est affichée, ni veto, ni seuil, ni sens exigé
    acct = desk.account(PLAN, [], [])
    base = {"evs": [], "px": 1.1, "atr": 0.005, "entry": 1.1, "zone": None, "acct": acct, "new_risk": 100}

    def ef(**kw):
        cl = desk.checklist(PLAN, direction="long", **base, **kw)
        return cl, next(i for i in cl["items"] if i["key"] == "signal")

    for score in (6, 0.5, 0, -7, None):
        cl, item = ef(score=score, symbol="EURUSD")
        assert cl["ok"] and not cl["missing"] and item["ok"] is None and item["info"] and item["context"]
    assert "contre le sens" in ef(score=-7, symbol="EURUSD")[1]["why"]
    assert "neutre (±20)" in ef(score=3, symbol="XAUUSD")[1]["why"]
    assert desk.is_g8_pair("eur/jpy") and desk.is_g8_pair("AUDNZD")
    assert not desk.is_g8_pair("USDCNH") and not desk.is_g8_pair("XAUUSD") and not desk.is_g8_pair(None)


def test_analysis_case_is_leo_decision():
    # T-28 (v0.6) : ni note, ni solde, ni veto ; seule la décision PRENDRE de Léo ouvre le desk
    def case(**t):
        return desk.add_analysis_case({"items": [], "ok": True}, t)

    assert case(decision="PRENDRE")["ok"]
    assert case(decision="PRENDRE", grade=40, balance=-2, veto=True)["ok"]
    assert not case(decision="ATTENDRE", grade=90)["ok"]


def test_plan_has_no_blocking_score_threshold():
    plan = desk.load_plan()
    assert plan["version"] == "general-0.3" and "cot_contre_max" not in plan and "_error" not in plan
    assert "score_min" not in plan and "score_min" not in desk.PLAN_DEFAULTS
    assert desk.DESK_FRESH_CRITICAL == {"Cours (barre 1d LSE)"}


def test_r_and_close_values():
    assert desk.r_of("long", 1.10, 1.09, 1.12) == 2.0
    assert desk.r_of("short", 1.10, 1.11, 1.12) == -2.0
    assert desk.r_of("long", 1.10, 1.10, 1.12) is None
    t = {"direction": "long", "entry": 1.10, "stop_initial": 1.09, "risk_eur": 80}
    assert desk.close_values(t, 1.115) == {"r_result": 1.5, "pnl_eur": 120.0}
    assert desk.close_values(t, 1.09, r_override=0.7) == {"r_result": 0.7, "pnl_eur": 56.0}


def test_upcoming_and_ccys():
    evs = {"USD": [{"hours_until": 3, "event": "NFP", "impact": "red"}, {"hours_until": -1, "event": "old", "impact": "red"},
                   {"hours_until": 5, "event": "low", "impact": "yel"}],
           "JPY": [{"hours_until": 1, "event": "BoJ", "impact": "ora"}]}
    got = desk.upcoming(evs, desk.ccys("USDJPY"), 48)
    assert [e["event"] for e in got] == ["BoJ", "NFP"]
    assert desk.ccys("EUR/USD") == ["EUR", "USD"]


def test_trade_journal_api(db, monkeypatch):
    from fastapi.testclient import TestClient

    from orchestrator.main import app

    monkeypatch.setattr(desk, "size", lambda *a, **k: {"ok": True, "risk_per_lot": 1000.0})
    c = TestClient(app)
    bad = c.post("/api/desk/trades", json={"symbol": "EURUSD", "direction": "long", "entry": 1.10, "stop": 1.12, "lots": 0.1})
    assert bad.status_code == 400  # stop du mauvais côté
    r = c.post("/api/desk/trades", json={"symbol": "eur/usd", "direction": "long", "entry": 1.10, "stop": 1.09,
                                          "tp1": 1.115, "lots": 0.08, "plan_ok": True, "checklist": {"signal": True}})
    t = r.json()["trade"]
    assert t["symbol"] == "EURUSD" and t["risk_eur"] == 80.0 and t["checklist"] == {"signal": True}
    assert c.post(f"/api/desk/trades/{t['id']}", json={"stop": 1.10}).json()["trade"]["stop"] == 1.10
    done = c.post(f"/api/desk/trades/{t['id']}/close", json={"exit_price": 1.115, "exit_reason": "objectif 1",
                                                             "followed_plan": True, "lesson": "ok"}).json()["trade"]
    assert done["status"] == "closed" and done["r_result"] == 1.5 and done["pnl_eur"] == 120.0  # R sur le stop initial
    assert c.post(f"/api/desk/trades/{t['id']}/close", json={"exit_price": 1.1}).status_code == 404
    assert c.post("/api/desk/trades", json={"symbol": "EURUSD", "direction": "long", "entry": 1.1, "stop": 1.09},
                  headers={"Origin": "http://evil.test"}).status_code == 403


def test_news_matched_to_currencies():
    assert desk.about({"title": "Bank of Canada holds; loonie slips"}, ["CAD", "USD"]) == ["CAD"]
    assert desk.about({"title": "Fed's Powell sees cuts as dollar weakens"}, ["CAD", "USD"]) == ["USD"]
    assert desk.about({"title": "Copper extends gains"}, ["CAD", "USD"]) == []


def test_doctrine_served():
    from fastapi.testclient import TestClient

    from orchestrator.main import app

    r = TestClient(app).get("/api/desk/doctrine")
    assert r.status_code == 200 and "§5.5" in r.text and "```toml" in r.text
    # la méthode macro en vigueur est celle que lisent les agents et la page Guide
    m = TestClient(app).get("/api/desk/method")
    assert m.status_code == 200 and "En vigueur" in m.text and "Taux de base" in m.text
    assert TestClient(app).get("/api/desk/guide").text == m.text
