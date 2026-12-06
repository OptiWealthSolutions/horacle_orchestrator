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
    monkeypatch.setattr(digest.research, "latest", lambda *a, **k: {"ok": True, "items": []})
    monkeypatch.setattr(digest.thanos, "overview", lambda **k: {"ok": True, "runs": []})
    monkeypatch.setattr(digest.proplab, "overview", lambda **k: {"ok": True})
    monkeypatch.setattr(digest.proplab, "baskets", lambda **k: {"ok": True, "baskets": []})
    monkeypatch.setattr(digest.store, "save_digest", lambda *a: None)
    monkeypatch.setattr(digest, "_write_markdown", lambda d: None)
    monkeypatch.setattr(digest, "_thanos", lambda t: t)
    monkeypatch.setattr(digest, "_proplab", lambda o, b: o)
    out = digest.build()
    assert state["bias"] == 2 and out["bias"]["ok"] is True
