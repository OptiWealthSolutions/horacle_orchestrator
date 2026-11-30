"""Garde de fraîcheur : niveaux, alerte au changement seulement, sources critiques du desk, case bloquante."""

from __future__ import annotations

import logging
import sqlite3

import pytest

from orchestrator import freshness, store
from orchestrator.bridges import desk


@pytest.fixture
def env(tmp_path, monkeypatch):
    path = tmp_path / "t.db"

    def connect(p=path):
        con = sqlite3.connect(p, timeout=5)
        con.row_factory = sqlite3.Row
        return con

    monkeypatch.setattr(store, "_connect", connect)
    store.init(path)
    freshness._known.clear()
    hub_sources = {"sources": [
        {"id": "cot:report", "label": "COT", "status": "périmé", "stale": True, "age_hours": 255, "threshold_hours": 192,
         "fix": "relancer le job COT"},
        {"id": "model:edge_finder", "label": "Edge Finder", "status": "ok", "stale": False, "age_hours": 1},
        {"id": "ef2:inputs", "label": "Entrées EF", "status": "dégradé", "stale": False, "defects": ["COT périmé"]},
        {"id": "data:catalog", "label": "Catalogue", "status": "échec", "stale": True},
    ]}

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return hub_sources

    monkeypatch.setattr(freshness.httpx, "get", lambda *a, **k: R())
    monkeypatch.setattr(freshness.research, "overview", lambda: {"ok": True, "in_24h": 12, "failing": [
        {"name": "Fed Press", "status": "error", "days_since_last": 3, "error": "403"}]})
    sent = []
    monkeypatch.setattr(freshness, "_notify", lambda title, text: sent.append(text))
    return hub_sources, sent


def test_levels():
    assert freshness._level("périmé", True) == "error"
    assert freshness._level("échec", False) == "error"
    assert freshness._level("dégradé", False) == "warn"
    assert freshness._level("ok", False) == "ok"


def test_check_alerts_once_and_recovers(env, caplog):
    hub_sources, sent = env
    with caplog.at_level(logging.WARNING, logger="orchestrator.freshness"):
        s = freshness.check()
    assert {i["id"] for i in s["stale"]} == {"cot:report", "data:catalog"}
    assert [i["id"] for i in s["critical"]] == ["cot:report"]
    assert {i["id"] for i in s["warnings"]} == {"ef2:inputs", "research:src:Fed Press"}
    errs = [r.message for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errs) == 2 and any("[STALE]" in m and "OÙ CORRIGER : relancer le job COT" in m for m in errs)
    assert len(sent) == 1 and "bloque le desk" in sent[0]
    assert store.events_of("fresh:cot:report")[0]["ok"] == 0

    caplog.clear()
    freshness.check()  # même état : aucune nouvelle alerte, aucune notification
    assert not [r for r in caplog.records if r.levelno == logging.ERROR] and len(sent) == 1

    hub_sources["sources"][0].update(status="ok", stale=False)
    s = freshness.check()
    assert "cot:report" not in {i["id"] for i in s["stale"]} and not s["critical"]
    assert store.events_of("fresh:cot:report")[0]["action"] == "recovered"


def test_hub_down_is_critical(env, monkeypatch):
    def boom(*a, **k):
        raise freshness.httpx.ConnectError("refused")
    monkeypatch.setattr(freshness.httpx, "get", boom)
    s = freshness.check(notify=False)
    assert [i["id"] for i in s["critical"]] == ["hub:status"]


def test_desk_freshness_case_blocks():
    acct = desk.account({**desk.PLAN_DEFAULTS, "capital_eur": 10000}, [], [])
    cl = desk.checklist({**desk.PLAN_DEFAULTS}, direction="long", score=6, evs=[], px=1.1, atr=0.005, entry=1.1,
                        zone=None, acct=acct, new_risk=10)
    assert cl["ok"]
    assert desk.add_freshness(dict(cl, items=list(cl["items"])), [])["ok"]
    blocked = desk.add_freshness(cl, ["COT (Hub)"])
    assert not blocked["ok"] and blocked["items"][-1]["key"] == "fraicheur" and "COT" in blocked["items"][-1]["why"]
