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
    assert plan["capital_eur"] > 0 and plan["score_min"] > 0 and plan["positions_max"] >= 1


def test_plan_errors_fall_back_to_defaults(tmp_path):
    assert desk.load_plan(tmp_path / "absent.md")["_error"]
    bad = tmp_path / "p.md"
    bad.write_text("# plan\n\n```toml\nscore_min = \n```\n", "utf-8")
    p = desk.load_plan(bad)
    assert "invalide" in p["_error"] and p["score_min"] == desk.PLAN_DEFAULTS["score_min"]


PLAN = {**desk.PLAN_DEFAULTS, "capital_eur": 10000, "risque_par_trade_pct": 1, "risque_ouvert_max_pct": 3,
        "positions_max": 3, "score_min": 5, "veto_catalyseur_h": 2, "ecart_entree_max_atr": 1, "disjoncteur_dd_pct": 10}


def test_account_breaker_halves_risk():
    closed = [{"closed_at": 1, "pnl_eur": 500}, {"closed_at": 2, "pnl_eur": -1700}]
    a = desk.account(PLAN, closed, [{"risk_eur": 50}])
    assert a["equity"] == 8800 and a["dd_pct"] == pytest.approx(-16.19, abs=0.01)
    assert a["breaker"] and a["risk_pct"] == 0.5 and a["risk_eur"] == 44.0
    assert a["open_risk_eur"] == 50 and a["n_open"] == 1


def test_checklist_cases():
    acct = desk.account(PLAN, [], [])
    ok = desk.checklist(PLAN, direction="long", score=6, evs=[], px=1.1005, atr=0.005, entry=1.1000, zone=(None, None),
                        acct=acct, new_risk=100)
    assert ok["ok"] and ok["gap_atr"] == 0.1
    # le sens suffit, sans seuil d'amplitude (doctrine de trading T-24, v0.5)
    weak = desk.checklist(PLAN, direction="long", score=0.5, evs=[], px=1.1, atr=0.005, entry=1.1, zone=None,
                          acct=acct, new_risk=100, symbol="EURUSD")
    assert weak["items"][0]["ok"] is True and weak["ok"]
    against = desk.checklist(PLAN, direction="short", score=6, evs=[], px=1.1, atr=0.005, entry=1.1, zone=None,
                             acct=acct, new_risk=100)
    assert against["items"][0]["ok"] is False and not against["ok"]
    flat = desk.checklist(PLAN, direction="long", score=0, evs=[], px=1.1, atr=0.005, entry=1.1, zone=None,
                          acct=acct, new_risk=100, symbol="EURUSD")
    assert flat["items"][0]["ok"] is False
    red = [{"ccy": "USD", "event": "CPI", "hours": 1.5, "impact": "red"}]
    vetoed = desk.checklist(PLAN, direction="long", score=6, evs=red, px=1.1, atr=0.005, entry=1.1, zone=None,
                            acct=acct, new_risk=100)
    assert vetoed["items"][1]["ok"] is False
    far = desk.checklist(PLAN, direction="long", score=6, evs=[], px=1.11, atr=0.005, entry=1.1, zone=None,
                         acct=acct, new_risk=100)
    assert far["items"][2]["ok"] is False
    missing = desk.checklist(PLAN, direction="long", score=None, evs=[], px=None, atr=None, entry=1.1, zone=None,
                             acct=acct, new_risk=None)
    assert missing["missing"] and not missing["ok"]
    full = desk.account(PLAN, [], [{"risk_eur": 290}])
    over = desk.checklist(PLAN, direction="long", score=6, evs=[], px=1.1, atr=0.005, entry=1.1, zone=None,
                          acct=full, new_risk=100)
    assert over["items"][3]["ok"] is False


def test_signal_only_for_g8_pairs():
    # hors des paires G8, le score Edge Finder n'est pas validé (T-25) : la case passe, sans score ou contre le sens
    acct = desk.account(PLAN, [], [])
    base = {"evs": [], "px": 2000.0, "atr": 20.0, "entry": 2000.0, "zone": None, "acct": acct, "new_risk": 100}
    gold = desk.checklist(PLAN, direction="long", score=None, symbol="XAUUSD", **base)
    assert gold["items"][0]["ok"] is True and gold["ok"] and not gold["missing"]
    assert desk.checklist(PLAN, direction="long", score=-7, symbol="NAS100", **base)["items"][0]["ok"] is True
    assert desk.checklist(PLAN, direction="long", score=None, symbol="EURUSD", **base)["items"][0]["ok"] is None
    assert desk.is_g8_pair("eur/jpy") and desk.is_g8_pair("AUDNZD")
    assert not desk.is_g8_pair("USDCNH") and not desk.is_g8_pair("XAUUSD") and not desk.is_g8_pair(None)


def test_checklist_context_never_blocks():
    acct = desk.account(PLAN, [], [])
    base = {"score": 6, "evs": [], "px": 1.1, "atr": 0.005, "entry": 1.1, "zone": None, "acct": acct, "new_risk": 100}

    def run(direction, **kw):
        cl = desk.checklist(PLAN, direction=direction, **{**base, "score": 6 if direction == "long" else -6}, **kw)
        return cl, {i["key"]: i["ok"] for i in cl["items"] if i.get("context")}

    # données absentes : signalées, ne bloquent pas et ne rendent pas la checklist incomplète
    cl, f = run("long")
    assert cl["ok"] and not cl["missing"] and f == {"cot": None, "retail": None, "saison": None}
    # tout passe
    cl, f = run("long", cot=0.5, crowd_long_pct=40, seas={"mean": 0.3, "t": 2.0})
    assert cl["ok"] and set(f.values()) == {True}
    # COT contre le sens au-delà du seuil : risque signalé, jamais bloquant (T-21) ; en deçà : rien
    assert run("long", cot=-1.2)[1]["cot"] is False and run("long", cot=-1.2)[0]["ok"]
    assert run("long", cot=-0.8)[1]["cot"] is True
    assert run("short", cot=1.4)[1]["cot"] is False
    # foule : 70 % ou plus dans le sens = risque de squeeze signalé (en short, la foule courte = 100 − long)
    assert run("long", crowd_long_pct=74)[1]["retail"] is False and run("long", crowd_long_pct=74)[0]["ok"]
    assert run("short", crowd_long_pct=74)[1]["retail"] is True
    assert run("short", crowd_long_pct=25)[1]["retail"] is False
    # saisonnalité : contre le sens avec |t| ≥ 1.5 = vent contraire signalé ; non significative : rien
    assert run("long", seas={"mean": -0.4, "t": -1.8})[1]["saison"] is False
    assert run("long", seas={"mean": -0.4, "t": -1.8})[0]["ok"]
    assert run("long", seas={"mean": -0.4, "t": -0.9})[1]["saison"] is True
    assert run("short", seas={"mean": 0.5, "t": 2.1})[1]["saison"] is False


def test_analysis_case_without_balance():
    # T-22 (v0.5) : plus de solde ni de veto ; PRENDRE et une note du contradicteur ≥ 70
    def case(**t):
        return desk.add_analysis_case({"items": [], "ok": True}, t)

    assert case(decision="PRENDRE", grade=72)["ok"]
    assert case(decision="PRENDRE", grade=72, balance=-2, veto=True)["ok"]
    assert not case(decision="PRENDRE", grade=65)["ok"]
    assert not case(decision="PRENDRE")["ok"]
    assert not case(decision="ATTENDRE", grade=90)["ok"]


def test_plan_has_no_blocking_score_threshold():
    plan = desk.load_plan()
    assert plan["version"] == "0.5" and "cot_contre_max" not in plan and plan["cot_contexte_seuil"] > 0
    assert desk.DESK_FRESH_CRITICAL == {"Edge Finder (Hub)", "Cours (barre 1d LSE)", "Agenda ForexFactory (Hub)"}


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
    assert r.status_code == 200 and "question centrale" in r.text and "```toml" in r.text
