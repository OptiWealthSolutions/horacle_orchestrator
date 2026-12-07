"""Optimisations de vitesse : mêmes sorties qu'avant."""

from __future__ import annotations

import math
import threading
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI
from fastapi.testclient import TestClient

from orchestrator import edge, httpclient
from orchestrator.fastjson import FastJSONRoute


def _app() -> TestClient:
    app = FastAPI()
    app.router.route_class = FastJSONRoute

    @app.get("/d")
    def d(n: int = 1):
        return {"n": n, 1: "clé int", "f": 1.5, "nan": float("nan"), "np": np.float64(2.0)}

    @app.get("/p")
    def p():
        return {"path": Path("/tmp/x"), "s": {1}}

    @app.get("/a")
    async def a():
        return [1, 2]

    return TestClient(app)


def test_fastjson_meme_sortie_et_repli():
    c = _app()
    assert c.get("/d?n=3").json() == {"n": 3, "1": "clé int", "f": 1.5, "nan": None, "np": 2.0}
    assert c.get("/p").json() == {"path": "/tmp/x", "s": [1]}  # orjson ne sait pas : chemin FastAPI
    assert c.get("/a").json() == [1, 2]


def test_client_partage_sans_cookie():
    assert len(httpclient._client.cookies) == 0
    assert httpclient.HTTPError is not None and httpclient.ConnectError is not None


def test_sharpe_glissant_identique_a_la_boucle():
    rng = np.random.default_rng(7)
    x = rng.normal(0.0004, 0.01, 900)
    x[100:400] = 0.0  # fenêtres sans position : écart-type nul → NaN, comme `_sharpe`
    idx = pd.date_range("2022-01-03", periods=len(x), freq="B")
    win = 252
    ref = pd.Series(x, index=idx).rolling(win, min_periods=win).apply(lambda v: edge._sharpe(v), raw=True).dropna()
    got = edge._rolling_sharpe(x, idx, win)
    assert list(got.index) == list(ref.index)
    assert all(math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12) for a, b in zip(got, ref, strict=True))


def test_erreur_en_cache_expire_vite_et_ne_remplace_pas_une_valeur_bonne(monkeypatch):
    from orchestrator import bridges

    calls = {"n": 0, "ok": True}

    @bridges.cached(600, swr=600)
    def src() -> dict:
        calls["n"] += 1
        return {"ok": True, "v": calls["n"]} if calls["ok"] else {"ok": False, "error": "ConnectError"}

    t = [1000.0]
    monkeypatch.setattr(bridges.time, "monotonic", lambda: t[0])
    calls["ok"] = False
    assert src()["ok"] is False
    t[0] += 5
    assert src()["ok"] is False and calls["n"] == 1  # encore en cache
    t[0] += 6  # > ERROR_TTL : l'erreur a expiré
    calls["ok"] = True
    assert src() == {"ok": True, "v": 2}
    # recalcul de fond raté : la valeur bonne reste
    calls["ok"] = False
    key = next(k for k in bridges._CACHE if k.startswith(f"{src.__module__}.src:"))
    bridges._CACHE[key] = (t[0] - 700, {"ok": True, "v": 2})
    assert src() == {"ok": True, "v": 2}  # périmée servie, recalcul lancé en fond
    for _ in range(200):
        if key not in bridges._REVALIDATING:
            break
        threading.Event().wait(0.01)
    assert calls["n"] == 3  # le recalcul a bien eu lieu (et a échoué)
    assert bridges._CACHE[key][1] == {"ok": True, "v": 2}


def test_digest_retente_un_bloc_en_erreur(monkeypatch):
    from orchestrator import digest

    state = {"bias": 0}

    def bias(*a, **k):
        state["bias"] += 1
        return {"ok": state["bias"] > 1, "error": "zones monétaires : ConnectError"}

    monkeypatch.setattr(digest, "RETRY_AFTER_S", 0)
    monkeypatch.setattr(digest.hub, "bias_top", bias)
    monkeypatch.setattr(digest, "_analysis", lambda: {"ok": True, "note": None, "active": [], "macro_theses": [], "watch": []})
    monkeypatch.setattr(digest.research, "top_papers", lambda *a, **k: {"ok": True, "papers": []})
    monkeypatch.setattr(digest.research, "latest", lambda *a, **k: {"ok": True, "papers": []})
    monkeypatch.setattr(digest.live, "calendar", lambda *a, **k: {"ok": True, "events": []})
    monkeypatch.setattr(digest.store, "save_digest", lambda *a: None)
    monkeypatch.setattr(digest, "_write_markdown", lambda d: None)
    out = digest.build()
    assert state["bias"] == 2 and out["bias"]["ok"] is True
    assert out["version"] == digest.VERSION
    assert set(out) == {"version", "day", "generated_at", "bias", "analysis", "news", "calendar"}
    assert "thanos" not in out and "proplab" not in out


def test_macro_digest_blocs_et_repli_news(monkeypatch):
    from orchestrator import digest

    monkeypatch.setattr(digest, "RETRY_AFTER_S", 0)
    monkeypatch.setattr(digest.hub, "bias_top", lambda *a, **k: {"ok": True, "as_of": "2026-12-07", "zones": [], "pairs": []})
    monkeypatch.setattr(digest.analyses, "macro", lambda kind: {
        "ok": True, "today": "2026-12-07", "late_days": 0,
        "note": {"id": 1, "day": "2026-12-07", "decision": "ATTENDRE", "regime": "Neutre", "verdict": "Attente FOMC"},
        "position": {
            "active": [{"id": 2, "instrument": "EURUSD", "decision": "PRENDRE", "direction": "long", "day": "2026-12-07"}],
            "macro_theses": [{"subject": "FED-TEST", "horizon_date": "2026-12-18", "macro": {"status": "ouverte", "question": "Q?", "measure": {"now": 40, "target": 45, "unit": "%"}}}],
            "watch": [{"id": 3, "instrument": None, "subject": "FED-TEST", "text": "FOMC", "due": "2026-12-09", "kind": "catalyseur"}],
            "due": [],
        },
    })
    monkeypatch.setattr(digest.research, "top_papers", lambda *a, **k: {"ok": False, "error": "indisponible"})
    monkeypatch.setattr(digest.research, "latest", lambda *a, **k: {
        "ok": True, "total": 2,
        "papers": [{"ref": "R1", "title": "Low", "impact": 20}, {"ref": "R2", "title": "High", "impact": 90}],
    })
    monkeypatch.setattr(digest.live, "calendar", lambda *a, **k: {
        "ok": True, "source": "TV",
        "events": [
            {"id": 1, "ccy": "USD", "title": "Low impact", "importance": 0, "released": False, "in_hours": 1.0},
            {"id": 2, "ccy": "USD", "title": "FOMC", "importance": 1, "released": False, "in_hours": 5.0},
        ],
    })
    monkeypatch.setattr(digest.store, "save_digest", lambda *a: None)
    monkeypatch.setattr(digest, "_write_markdown", lambda d: None)

    out = digest.build()
    assert out["analysis"]["note"]["decision"] == "ATTENDRE"
    assert len(out["analysis"]["active"]) == 1
    assert len(out["analysis"]["macro_theses"]) == 1
    assert out["news"]["mode"] == "latest" and out["news"]["papers"][0]["ref"] == "R2"
    assert [e["title"] for e in out["calendar"]["events"]] == ["FOMC"]
