"""Notes de recherche actions : manifeste, PDF servi en ligne, dépôt contrôlé, régimes de taux refaits."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from orchestrator import main, store
from orchestrator.bridges import _CACHE, equity

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _hist(path, ticker, idx, close):
    path.mkdir(parents=True, exist_ok=True)
    (path / f"{ticker}.json").write_text(json.dumps({"dates": [d.strftime("%Y-%m-%d") for d in idx],
                                                    "close": [float(x) for x in close]}), encoding="utf-8")


@pytest.fixture
def notes(tmp_path, monkeypatch):
    nd, dd = tmp_path / "notes", tmp_path / "notes_data"
    nd.mkdir()
    (nd / "AAA.pdf").write_bytes(PDF)
    (nd / "loose-note.pdf").write_bytes(PDF)
    (nd / "notes.json").write_text(json.dumps({"notes": [{
        "id": "AAA", "ticker": "AAA", "name": "Alpha Inc", "pdf": "AAA.pdf", "prices_asof": "2026-11-30",
        "price_ref": 100.0, "central_value": 150, "regimes": {"tickers": ["AAA", "^NDX"]},
        "scenarios": {"rows": [{"label": "bas", "eps": 5}], "pe": [10], "central": [0, 0]}}]}), encoding="utf-8")
    idx = pd.bdate_range("2018-01-01", "2026-12-03")
    rng = np.random.default_rng(1)
    _hist(dd / "hist", "AAA", idx, 50 * np.exp(np.cumsum(rng.normal(0.0005, 0.02, len(idx)))))
    _hist(dd / "hist", "^NDX", idx, 8000 * np.exp(np.cumsum(rng.normal(0.0004, 0.012, len(idx)))))
    _hist(dd / "hist", "^TNX", idx, 3 + np.cumsum(rng.normal(0, 0.03, len(idx))))
    monkeypatch.setattr(equity, "NOTES_DIR", nd)
    monkeypatch.setattr(equity, "DATA_DIR", dd)
    monkeypatch.setattr(store, "log_event", lambda *a, **k: None)
    _CACHE.clear()
    return nd


def test_list_structured_and_loose_pdfs(notes):
    got = equity.notes()
    assert got["ok"]
    by = {n["id"]: n for n in got["notes"]}
    assert by["AAA"]["structured"] and by["AAA"]["has_pdf"] and by["AAA"]["central_value"] == 150
    assert by["loose-note"]["structured"] is False


def test_note_charts_and_regimes_without_lookahead(notes):
    d = equity.note("AAA")
    assert d["ok"] and d["note"]["name"] == "Alpha Inc"
    p = d["charts"]["price"]
    assert p["dates"][-1] <= "2026-11-30" and len(p["close"]) == len(p["sma200"]) and p["sma200"][0] is None
    rg = d["charts"]["regimes"]
    assert rg["cats"] == ["Baisse > 25 pb", "Stable", "Hausse > 25 pb"]
    assert [s["ticker"] for s in rg["series"]] == ["AAA", "^NDX"]
    assert sum(rg["series"][0]["count"]) == sum(rg["series"][1]["count"]) > 50
    assert equity.note("nope")["ok"] is False


def test_pdf_route_inline_and_traversal(notes):
    c = TestClient(main.app)
    r = c.get("/api/equity/AAA/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline")
    assert c.get("/api/equity/..%2Fnotes.json/pdf").status_code == 404
    assert equity.pdf_path("../notes") is None


def test_upload_checks(notes):
    c = TestClient(main.app)
    up = lambda name, body, **kw: c.post(f"/api/equity/upload?name={name}", content=body,
                                         headers={"content-type": "application/pdf", **kw.get("headers", {})})
    assert up("x.pdf", b"not a pdf").status_code == 400
    assert up("Horacle Capital - Apple.pdf", PDF).json()["id"] == "Horacle-Capital-Apple"
    assert (notes / "Horacle-Capital-Apple.pdf").read_bytes() == PDF
    assert up("Horacle Capital - Apple.pdf", PDF).status_code == 400  # pas d'écrasement implicite
    assert up("AAA.pdf", PDF).status_code == 400  # note structurée protégée
    assert up("y.pdf", PDF, headers={"origin": "http://evil.test"}).status_code == 403
    assert equity.save_pdf("big.pdf", PDF + b"0" * equity.MAX_PDF)["ok"] is False
