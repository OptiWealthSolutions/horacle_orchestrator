"""Moteur d'analyse : liaisons des maillons, jugement tenu / rompu, fiche, passage à la thèse, veille."""
import pytest

from orchestrator import analysis_engine as E
from orchestrator import causal_maps as C

MARKETS = {"ok": True, "rows": [{"symbol": "WTIUSD", "price": 57.1, "last": "2026-12-11", "d1": -1.2, "w1": -3.0, "m1": -10.9, "m3": -14.0}]}
TREND = {"ok": True, "asof": "2026-12-11", "rows": [{"symbol": "BRENT", "global": -42.3, "verdict": "baissier", "d5": -26.5}]}
COT = {"ok": True, "rows": [{"code": "CL", "name": "Pétrole WTI", "net_pct": 53.9, "pct": 1.3, "chg4": -2.5, "date": "2026-12-08"}]}
MACRO = {"ok": True, "asof": "2026-12-11", "economies": {"rows": [{"ccy": "USD", "level": 0.3, "chg5": 0.1}]},
         "events": [{"ccy": "USD", "title": "CPI YoY", "title_fr": "IPC", "actual": 3.1, "forecast": 2.9, "sigma": 1.4, "t": "2026-12-10T13:30Z"}]}
ZONES = {"ok": True, "asof": "2026-12-11", "zones": [{"zone": "USD", "feed_rel": 0.12, "n": 40, "reading": "positif", "rp": {"z": 0.67, "pct": 74}}]}
VIEWS = {"markets": MARKETS, "trend": TREND, "cot": COT, "macro": MACRO, "news/zones": ZONES}


@pytest.fixture(autouse=True)
def fake_hub(monkeypatch):
    E._cache.clear()
    monkeypatch.setattr(E.hub, "intel", lambda name, **p: VIEWS.get(name, {"ok": False, "error": "absent"}))
    from orchestrator import evidence
    monkeypatch.setattr(E, "_events", lambda doc, meta: (None, []))
    monkeypatch.setattr(evidence, "rows", lambda mid, status=None: [])


def node(nid, bind, state=None, expect=None, kind="variable"):
    h = {"kind": kind, "bind": bind}
    if state:
        h["state"] = state
    if expect:
        h["expect"] = expect
    return {"id": nid, "type": "text", "text": nid, "x": 0, "y": 0, "width": 200, "height": 60, "horacle": h}


def test_bind_validation():
    with pytest.raises(C.Invalid):
        C.normalize({"nodes": [node("a", {"type": "price"})], "edges": []})
    with pytest.raises(C.Invalid):
        C.normalize({"nodes": [node("a", {"type": "nope"})], "edges": []})
    d = C.normalize({"nodes": [node("a", {"type": "price", "symbol": "wti usd", "h": "zz"})], "edges": []})
    assert d["nodes"][0]["horacle"]["bind"] == {"type": "price", "symbol": "WTIUSD", "h": "w1"}


def test_judge_state_and_expect():
    doc = C.normalize({"nodes": [
        node("wti", {"type": "price", "symbol": "WTIUSD", "h": "m1"}, "down", kind="instrument"),
        node("tr", {"type": "trend", "symbol": "BRENT"}, "up"),
        node("cot", {"type": "cot", "code": "CL", "field": "pct"}, expect={"op": "<", "value": 10}),
        node("cpi", {"type": "release", "ccy": "USD", "q": "CPI"}, "up"),
        node("usd", {"type": "news", "zone": "USD", "field": "rpz"}, "down"),
        node("eur", {"type": "surprise", "ccy": "EUR"}, "up"),
    ], "edges": []})
    ev = E.evaluate(doc)
    st = {x["node"]: x["status"] for x in ev["links"]}
    assert st == {"wti": "tenu", "tr": "rompu", "cot": "tenu", "cpi": "tenu", "usd": "rompu", "eur": "inconnu"}
    assert ev["counts"] == {"tenu": 3, "rompu": 2, "inconnu": 1}
    assert ev["verdict"] == "à revoir"


def test_invalidation_node_breaks_the_analysis():
    doc = C.normalize({"nodes": [node("tr", {"type": "trend", "symbol": "BRENT"}, "up")], "edges": [],
                       "analysis": {"question": "Q ?", "invalidation_nodes": ["tr", "absent"], "expressions": ["wtiusd short"]}})
    assert doc["analysis"]["invalidation_nodes"] == ["tr"]
    assert E.evaluate(doc)["verdict"] == "invalidée"


def test_meta_has_no_prices():
    m = E.norm_meta({"question": "Q", "expressions": [{"instrument": "AUDJPY", "direction": "short", "entry": 99}],
                     "horizon_date": "2027-01-29", "stop": 1, "target": 2})
    assert m["expressions"] == [{"instrument": "AUDJPY", "direction": "short"}]
    assert not {"stop", "target", "entry"} & set(m)
    with pytest.raises(E.Invalid):
        E.norm_meta({"horizon_date": "29/01/2027"})


def test_ops_bind_and_set_analysis():
    doc, log = C.apply_ops({"nodes": [], "edges": []}, [
        {"op": "add_node", "id": "w", "label": "WTI", "kind": "instrument", "state": "down",
         "bind": {"type": "price", "symbol": "WTIUSD", "h": "m1"}},
        {"op": "set_analysis", "question": "Le WTI baisse-t-il ?", "horizon_date": "2027-01-29", "invalidation_nodes": ["w"]},
    ])
    assert doc["nodes"][0]["horacle"]["bind"]["symbol"] == "WTIUSD"
    assert doc["analysis"]["question"] == "Le WTI baisse-t-il ?"
    doc, _ = C.apply_ops(doc, [{"op": "update_node", "id": "w", "bind": None}])
    assert "bind" not in doc["nodes"][0]["horacle"]


def test_thesis_payload_registers_links(monkeypatch):
    from orchestrator import analyses
    monkeypatch.setattr(analyses, "last_macro", lambda s: None)
    doc = C.normalize({"nodes": [node("wti", {"type": "price", "symbol": "WTIUSD", "h": "m1"}, "down"),
                                 node("tr", {"type": "trend", "symbol": "BRENT"}, "up"),
                                 {"id": "n1", "type": "text", "text": "Contre : COT déjà au plus court", "x": 0, "y": 0,
                                  "width": 200, "height": 60, "horacle": {"kind": "note"}}], "edges": [],
                       "analysis": {"question": "Le WTI baisse-t-il ?", "invalidation": "WTI 1 mois positif",
                                    "expressions": [{"instrument": "WTIUSD", "direction": "short"}], "horizon_date": "2027-01-29",
                                    "trigger": "Séance à −2,5 σ", "priced": "Pricé : 5 %. Nous : plus.",
                                    "measure": {"name": "WTIUSD", "entry": 77.38, "target": 71.86, "stop": 84.74},
                                    "base_rate": {"p": 0.63, "n": 81, "p0": 0.45, "lo": 0.52, "hi": 0.73}}})
    p = E.thesis_payload({"id": "m1", "title": "Pétrole : la baisse", "version": 3, "doc": doc}, {"domain": "matières premières"})
    assert p["kind"] == "these_macro" and p["subject"] == "PETROLE-LA-BAISSE"
    assert [r["side"] for r in p["pros_cons"]] == ["POUR", "CONTRE", "CONTRE"]
    assert p["pros_cons"][2]["reason"] == "COT déjà au plus court"
    assert "levels" not in p and p["macro"]["expressions"][0]["instrument"] == "WTIUSD"
    monkeypatch.setattr(analyses, "macro_theses", lambda *_: [])
    a, _, _ = analyses.validate(p)
    assert a["macro"]["question"] == "Le WTI baisse-t-il ?"
    assert a["macro"]["measure"]["stop"] == 84.74 and a["macro"]["base_rate"]["n"] == 81 and not a["warnings"]


def test_watch_alerts_on_flip(monkeypatch, tmp_path):
    monkeypatch.setattr(E, "STATE_FILE", tmp_path / "w.json")
    sent = []
    monkeypatch.setattr(E.store, "add_alerts", lambda rows: sent.extend(rows) or len(rows))
    doc = C.normalize({"nodes": [node("tr", {"type": "trend", "symbol": "BRENT"}, "down")], "edges": []})
    maps = {"maps": [{"id": "m1", "title": "Brent", "doc": doc}]}
    monkeypatch.setattr(C, "list_maps", lambda *a, **k: maps)
    E.watch()
    assert sent == []
    TREND["rows"][0]["global"] = 35.0
    E._cache.clear()
    try:
        E.watch()
    finally:
        TREND["rows"][0]["global"] = -42.3
    assert len(sent) == 1 and "rompu" in sent[0]["title"] and sent[0]["kind"] == "analysis"
