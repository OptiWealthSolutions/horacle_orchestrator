"""Optimisations de vitesse : mêmes sorties qu'avant."""

from __future__ import annotations

import math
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
