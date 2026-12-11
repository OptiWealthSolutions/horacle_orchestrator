"""Mémoire (briefs vectorisés), preuves façon Hawkline, lectures des banques centrales, confiance et risque."""
import sqlite3

import numpy as np
import pytest

from orchestrator import analyses, cb_watch, evidence, memory, store
from orchestrator import analysis_engine as E
from orchestrator import causal_maps as C


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "t.db"

    def connect(p=path):
        con = sqlite3.connect(p)
        con.row_factory = sqlite3.Row
        return con

    monkeypatch.setattr(store, "DB_PATH", path)
    monkeypatch.setattr(store, "_connect", connect)
    store.init(path)
    return path


def fake_embed(texts):
    """Vecteur jouet : sac de mots sur un petit vocabulaire, normé."""
    voc = ["fed", "inflation", "pétrole", "bns", "franc", "or", "taux"]
    v = np.array([[t.lower().count(w) for w in voc] for t in texts], dtype=np.float32) + 1e-3
    return v / np.linalg.norm(v, axis=1, keepdims=True)


BRIEF = {"ok": True, "date": "2026-12-11", "title": "T", "dates": ["2026-12-11"],
         "axes": [{"title": "Fed et inflation", "text": "La Fed monte, inflation 3,7 %.", "sources": ["N1"]}],
         "classes": [{"id": "energie", "label": "Énergie", "text": "Le pétrole recule.", "sources": []}],
         "watch": [{"text": "BNS jeudi"}], "sources": {"N1": {"label": "US CPI 3.7%", "kind": "news"}}}


def test_brief_chunks_carry_cited_lines():
    ch = memory.brief_chunks(BRIEF)
    assert [c["id"] for c in ch] == ["brief:2026-12-11:axe1", "brief:2026-12-11:energie", "brief:2026-12-11:watch"]
    assert "[N1] US CPI 3.7%" in ch[0]["text"]


def test_memory_index_and_search_threshold(db, monkeypatch):
    monkeypatch.setattr(memory, "embed", fake_embed)
    monkeypatch.setattr(memory, "_brief", lambda day=None: BRIEF)
    assert memory.index_briefs()["chunks"] == 3
    assert memory.index_briefs()["indexed_days"] == []  # déjà indexé
    hits = memory.search("fed inflation", k=3)["hits"]
    assert hits and hits[0]["id"] == "brief:2026-12-11:axe1"
    assert all(h["similarity"] >= memory.MIN_SIM for h in hits)
    assert memory.search("franc bns", k=3, min_sim=0.99)["hits"] == []  # rien d'assez proche : rien
    w = memory.week("2026-12-11")
    assert w["days"] == ["2026-12-11"] and "2026-12-08" in w["missing"] and "[N1]" in w["text"]


def test_evidence_lifecycle_and_registry(db):
    items = [{"side": "POUR", "weight": 3, "kind": "news", "fact": "Le 10 décembre, l'or recule de 3 %.",
              "interpretation": "Une Fed plus dure pèse sur l'or.", "source_url": "https://x.test/a", "source_origin": "FXStreet",
              "ts": "2026-12-10T18:00Z"},
             {"side": "PEUT-ÊTRE", "fact": "ignorée"}]
    assert evidence._insert("m1", items, "proposée", "llm") == 1
    assert evidence._insert("m1", items[:1], "proposée", "llm") == 0  # même source : une fois
    e = evidence.rows("m1")[0]
    assert e["status"] == "proposée" and evidence.as_pros_cons("m1") == []
    assert evidence.update(e["id"], status="retenue")["ok"]
    assert not evidence.update(e["id"], status="peut-être")["ok"]
    pc = evidence.as_pros_cons("m1")
    assert pc[0]["side"] == "POUR" and pc[0]["category"] == "News" and "Une Fed plus dure" in pc[0]["reason"]
    assert evidence.add("m1", [{"side": "CONTRE", "fact": "BNS neutre", "kind": "banque_centrale"}])["added"] == 1
    assert {r["status"] for r in evidence.rows("m1")} == {"retenue"}


def test_cb_candidates_filter_policy_documents(monkeypatch):
    zones = {"zones": [
        {"zone": "CHF", "authority": "Swiss National Bank", "latest": [
            {"ref": "RP-1", "title": "2026-12-10 - Monetary policy assessment of 10 December 2026", "published_date": "2026-12-10T08:30:00Z"},
            {"ref": "RP-2", "title": "2026-12-10 - Press release - Monetary policy assessment of 10 December 2026", "published_date": "2026-12-10T08:30:00Z"},
            {"ref": "RP-3", "title": "2026-12-01 - Data portal - Interest rates and exchange rates", "published_date": "2026-12-01T13:30:00Z"}]},
        {"zone": "INR", "authority": "RBI", "latest": [{"ref": "RP-4", "title": "Monetary Policy Statement", "published_date": "2026-12-05"}]},
        {"zone": "NZD", "authority": "RBNZ", "latest": [{"ref": "RP-5", "title": "OCR increased by 25 basis points to 3%", "published_date": "2026-12-09"}]}]}
    monkeypatch.setattr(cb_watch, "_rp", lambda path, **p: zones)
    assert sorted(c["ref"] for c in cb_watch.candidates()) == ["RP-1", "RP-5"]


def test_assess_confidence_and_risk(db, monkeypatch):
    E._cache.clear()
    views = {"markets": {"ok": True, "rows": [{"symbol": "XAUUSD", "vol21": 30, "vol21_p": 90, "m1": -4, "w1": -2, "d1": 1}]},
             "cot": {"ok": True, "rows": [{"code": "GC", "pct": 80, "chg4": -5}]}}
    monkeypatch.setattr(E.hub, "intel", lambda name, **p: views.get(name, {"ok": False}))
    monkeypatch.setattr(E, "_events", lambda doc, meta: (30.0, ["15/12 USD PPI"]))
    doc = C.normalize({"nodes": [{"id": "x", "type": "text", "text": "Or", "x": 0, "y": 0, "width": 200, "height": 60,
                                  "horacle": {"kind": "instrument", "state": "down", "bind": {"type": "price", "symbol": "XAUUSD", "h": "m1"}}}],
                       "edges": [], "analysis": {"question": "L or baisse-t-il ?", "invalidation": "Or au-dessus de sa moyenne 50 jours", "horizon_date": "2026-12-31", "expressions": [{"instrument": "XAUUSD", "direction": "short"}],
                                                 "base_rate": {"p": 0.6, "p0": 0.5, "n": 80}}})
    m = {"id": "m1", "title": "Or en baisse", "version": 1, "doc": doc}
    r = E.assess(m)
    c, k = r["confidence"], r["risk"]
    assert c["prior"] == pytest.approx((0.6 * 80 + 0.5 * 20) / 100)
    assert c["shift"] == pytest.approx(E.PRICE_W) and c["p"] > c["prior"]
    # COT au centile 80 : longs nombreux, une vente n'est pas encombrée
    assert k["components"]["positionnement"]["score"] == 0
    assert k["components"]["volatilité"]["score"] == 90 and k["level"] in ("faible", "moyen", "élevé")
    evidence.add("m1", [{"side": "CONTRE", "weight": 3, "fact": "f"}] * 1)
    assert E.assess(m)["confidence"]["p"] < c["p"]
    monkeypatch.setattr(analyses, "last_macro", lambda s: None)
    p = E.thesis_payload(m, {"domain": "banques centrales"})
    a, _, _ = analyses.validate(p)
    assert a["macro"]["risk"] == k["level"] and a["macro"]["confidence"] >= 1
    assert any(r["category"] == "News" for r in p["pros_cons"])
    assert a["macro"]["would_change"] == [] or isinstance(a["macro"]["would_change"], list)
