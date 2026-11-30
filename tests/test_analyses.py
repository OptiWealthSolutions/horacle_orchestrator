"""Mémoire des analyses (doctrine §11) : validation, solde du tableau final, fil, points de suivi, API."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from orchestrator import analyses, main, store


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "t.db"

    def connect(p=path):
        con = sqlite3.connect(p, timeout=5)
        con.row_factory = sqlite3.Row
        return con

    monkeypatch.setattr(store, "_connect", connect)
    store.init(path)
    # pas de réseau : cours et score du Hub simulés
    prices = {"USDCAD": 1.40}
    monkeypatch.setattr(analyses, "_price", lambda i: {"ok": True, "price": prices.get(i), "asof": "2026-11-30"}
                        if prices.get(i) else {})
    monkeypatch.setattr(analyses.desk, "_edge_finder", lambda: ({"scoreboard": [{"symbol": "USDCAD", "score": 6}]}, {}))
    return prices


ROWS = [
    {"reason": "BoC coupera plus que pricé", "side": "POUR", "weight": 3, "priced": "partiel"},
    {"reason": "Carry porteur, risk-on", "side": "POUR", "weight": 2, "priced": "non"},
    {"reason": "Pétrole +6 % sur 5 j", "side": "CONTRE", "weight": 1, "priced": "non"},
    {"reason": "Déjà joué", "side": "POUR", "weight": 3, "priced": "oui"},
]


def test_balance_follows_doctrine():
    b = analyses.balance(analyses.pros_cons(ROWS))
    assert b == {"pro": 3.5, "con": 1.0, "balance": 2.5, "veto": False}
    v = analyses.balance(analyses.pros_cons([*ROWS, {"reason": "Foule 74 % longue", "side": "CONTRE", "weight": "veto"}]))
    assert v["veto"] and v["balance"] == 2.5


@pytest.mark.parametrize("bad, msg", [
    ({"kind": "these", "decision": "PRENDRE"}, "instrument"),
    ({"kind": "these", "instrument": "USDCAD", "decision": "acheter"}, "decision"),
    ({"kind": "these", "instrument": "USDCAD", "decision": "PRENDRE"}, "direction"),
    ({"kind": "these", "instrument": "USD CAD!", "decision": "ATTENDRE"}, "instrument"),
    ({"kind": "these", "instrument": "USDCAD", "decision": "ATTENDRE", "pros_cons": [{"reason": "x", "side": "POUR",
                                                                                      "weight": 5}]}, "poids"),
    ({"kind": "these", "instrument": "USDCAD", "decision": "ATTENDRE", "watch": [{"text": "x", "due": "16/12"}]},
     "échéance"),
    ({"kind": "these", "instrument": "USDCAD", "decision": "ATTENDRE", "grade": 140}, "grade"),
])
def test_validation_rejects(bad, msg):
    with pytest.raises(analyses.Invalid, match=msg):
        analyses.validate(bad)


def test_save_chain_memory_and_watch(db):
    first = analyses.save({"kind": "these", "instrument": "usd/cad", "direction": "long", "decision": "Prendre",
                           "pros_cons": ROWS, "grade": 70, "verdict": "Long USD/CAD : la BoC coupera plus que pricé",
                           "watch": [{"text": "CPI services > 3,5 % : invalide", "due": "2026-12-16",
                                      "kind": "falsification"}, "BoC du 10/12"]})
    assert first["ok"] and first["parent_id"] is None and first["balance"] == 2.5 and first["price"] == 1.40
    assert any("solde" in w for w in first["warnings"]) and any("note" in w for w in first["warnings"])
    one = store.analysis(first["id"])
    assert one["ef_score"] == 6 and len(one["watch"]) == 2 and one["instrument"] == "USDCAD"

    db["USDCAD"] = 1.414  # +1 % : une analyse longue avait raison
    mem = analyses.memory("USDCAD")
    assert mem["analyses"][0]["move_pct"] == 1.0 and len(mem["open_watch"]) == 2 and mem["last_full"]["body_md"] is None
    wid = mem["open_watch"][0]["id"]

    second = analyses.save({"kind": "revue", "instrument": "USDCAD", "decision": "ATTENDRE",
                            "resolve": [{"id": wid, "status": "en attente", "resolution": "publication le 16/12"},
                                        {"id": mem["open_watch"][1]["id"], "status": "confirmé"}]})
    assert second["parent_id"] == first["id"] and second["resolved"] == 2
    left = store.watch_items("USDCAD")
    assert [w["status"] for w in left] == ["pending"]  # « en attente » reste ouvert, « confirmé » se ferme
    assert store.analysis(second["id"])["reviewed"][0]["resolved_in"] == second["id"]

    with pytest.raises(analyses.Invalid, match="inconnu"):
        analyses.save({"kind": "revue", "instrument": "USDCAD", "decision": "ATTENDRE", "resolve": [{"id": 999,
                                                                                                    "status": "caduc"}]})


def test_neighbours_share_a_currency(db):
    for i in ("USDCAD", "EURCAD", "AUDNZD"):
        analyses.save({"kind": "these", "instrument": i, "decision": "PAS_DE_THESE"})
    assert analyses.neighbours("USDCAD") == ["EURCAD"]
    assert [x["instrument"] for x in analyses.memory("USDCAD")["neighbours"]] == ["EURCAD"]


def test_api_roundtrip(db):
    c = TestClient(main.app)
    r = c.post("/api/analyses", json={"kind": "these", "instrument": "USDCAD", "direction": "short",
                                      "decision": "NE PAS PRENDRE", "pros_cons": ROWS, "body_md": "## Verdict\n\nRien."})
    assert r.status_code == 200 and r.json()["ok"]
    aid = r.json()["id"]
    assert c.post("/api/analyses", json={"kind": "these", "decision": "ATTENDRE"}).status_code == 400
    assert c.post("/api/analyses", json={"kind": "daily", "decision": "PAS_DE_THESE"},
                  headers={"origin": "http://evil.test"}).status_code == 403
    got = c.get(f"/api/analyses/{aid}").json()
    assert got["analysis"]["decision"] == "NE_PAS_PRENDRE" and got["analysis"]["body_md"].startswith("## Verdict")
    assert c.get("/api/analyses?instrument=USDCAD").json()["analyses"][0]["id"] == aid
    assert c.get("/api/analyses/memory?instrument=USDCAD").json()["analyses"][0]["id"] == aid
    assert c.get("/api/analyses/9999").status_code == 404


def test_levels_and_desk_theses(db):
    from orchestrator.bridges import desk
    with pytest.raises(analyses.Invalid, match="stop"):
        analyses.levels({"entry": 1.40, "stop": 1.41, "tp1": 1.42}, "long")
    with pytest.raises(analyses.Invalid, match="tp1"):
        analyses.levels({"entry": 1.40, "stop": 1.41, "tp1": 1.42}, "short")
    lv = analyses.levels({"entry": 1.40, "stop": 1.39, "tp1": 1.415, "tp2": 1.43, "basis": "2,5 ATR"}, "long")
    assert lv["r1"] == 1.5
    analyses.save({"kind": "these", "instrument": "USDCAD", "direction": "long", "decision": "PRENDRE", "grade": 80,
                   "pros_cons": ROWS, "levels": lv, "horizon_date": "2099-01-01",
                   "watch": [{"text": "CPI > 3,5 %", "kind": "falsification"}]})
    analyses.save({"kind": "these", "instrument": "EURCAD", "decision": "PAS_DE_THESE"})
    th = desk.analysis_theses()
    assert [t["ticker"] for t in th] == ["USDCAD"] and th[0]["target_price"] == 1.415 and th[0]["inval_potential"]
    cl = desk.add_analysis_case({"items": [], "ok": True}, th[0])
    assert cl["ok"] is False and "solde +2.5" in cl["items"][0]["why"]  # PRENDRE et 80/100, mais solde < 3
    good = desk.add_analysis_case({"items": [], "ok": True}, {**th[0], "balance": 3.5})
    assert good["ok"] and good["items"][0]["key"] == "analyse"
    assert not desk.add_analysis_case({"items": [], "ok": True}, {**th[0], "balance": 4, "veto": True})["ok"]


def test_weekly_needs_no_instrument_and_feeds_macro(db):
    w = analyses.save({"kind": "weekly", "decision": "PAS_DE_THESE", "body_md": "## Semaine\nRien.", "verdict": "Calme."})
    assert w["ok"]
    with pytest.raises(analyses.Invalid):
        analyses.save({"kind": "these", "decision": "PAS_DE_THESE"})
    m = analyses.macro("weekly")
    assert m["note"]["id"] == w["id"] and m["late_days"] == 0 and m["history"][0]["verdict"] == "Calme."
    assert analyses.memory(None)["last_weekly"]["id"] == w["id"]
    with pytest.raises(analyses.Invalid):
        analyses.macro("these")
    with pytest.raises(analyses.Invalid):
        analyses.macro("daily", w["id"])  # un weekly n'est pas un daily


def test_position_of_the_day_follows_new_analyses(db):
    analyses.save({"kind": "daily", "decision": "PAS_DE_THESE", "watch": [{"text": "NFP", "due": "2026-12-04"}]})
    assert analyses.macro("daily")["position"]["theses"] == []
    analyses.save({"kind": "these", "instrument": "USDCAD", "direction": "long", "decision": "NE_PAS_PRENDRE"})
    analyses.save({"kind": "these", "instrument": "USDCAD", "direction": "long", "decision": "ATTENDRE",
                   "watch": [{"text": "BoC", "due": "2000-01-01", "kind": "catalyseur"}]})
    p = analyses.macro("daily")["position"]
    assert [(t["instrument"], t["decision"]) for t in p["theses"]] == [("USDCAD", "ATTENDRE")]  # la dernière seulement
    assert len(p["active"]) == 1 and len(p["watch"]) == 2 and [w["text"] for w in p["due"]] == ["BoC"]


def test_macro_route(db):
    c = TestClient(main.app)
    assert c.get("/api/macro/daily").json()["note"] is None
    assert c.get("/api/macro/nope").status_code == 400
