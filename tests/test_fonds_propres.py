"""Tests de l'onglet Fonds propres (pont proplab.fonds_propres + route API)."""

from __future__ import annotations

import math

from fastapi.testclient import TestClient

from orchestrator.bridges import proplab
from orchestrator.main import app


def test_fonds_propres_reads_export() -> None:
    d = proplab.fonds_propres(refresh=True)
    assert d["ok"] is True
    assert d["max_ecart_kelly_pct"] < 5.0
    paniers = d["paniers"]
    assert len(paniers) == 5
    for p in paniers:
        assert p["vol_reco_pct"] == 25
        assert p["equity_hist"]["dates"], f"dates manquantes sur {p['id']}"
        assert len(p["equity_hist"]["fixe_by_vol"]["25"]) == len(p["equity_hist"]["dates"])
        assert abs(sum(j["poids"] for j in p["jambes"]) - 1.0) < 1e-2
        for v in ("15", "20", "25", "30", "40", "50", "60", "70"):
            assert v in p["vols"]
            vobj = p["vols"][v]
            for bt_key in ("backtest_1000", "backtest_10000"):
                bt = vobj[bt_key]
                assert len(bt["annuel"]) == 5
                assert [a["an"] for a in bt["annuel"]] == [2022, 2023, 2024, 2025, 2026]
                assert math.isfinite(bt["fixe_22_26"]["solde_fin_eur"])
            mondes = vobj["mondes"]
            assert {"central", "moitie", "prudent", "backtest", "sans_avantage"} <= set(mondes)
            for m_nom in mondes:
                cone = mondes[m_nom]["cone"]
                assert len(cone["p50"]) == 37
                assert len(cone["paths"]) == 5
                horizons = mondes[m_nom]["horizons"]
                for h in ("1 mois", "3 mois", "6 mois", "1 an", "2 ans", "3 ans"):
                    assert h in horizons
                    assert math.isfinite(horizons[h]["mult_med"])
        assert p["vols"]["25"]["mondes"]["central"]["horizons"]["3 ans"]["mult_med"] < 5.0


def test_fonds_propres_handles_missing_and_corrupt_file(monkeypatch, tmp_path) -> None:
    missing = tmp_path / "absent.json"
    monkeypatch.setattr(proplab, "FONDS_PROPRES_FILE", missing)
    r1 = proplab.fonds_propres(refresh=True)
    assert r1["ok"] is False
    assert "introuvable" in r1["error"]

    bad = tmp_path / "corrupt.json"
    bad.write_text("{not valid json", encoding="utf-8")
    monkeypatch.setattr(proplab, "FONDS_PROPRES_FILE", bad)
    r2 = proplab.fonds_propres(refresh=True)
    assert r2["ok"] is False
    assert "invalide" in r2["error"]


def test_api_proplab_fonds_propres_route() -> None:
    client = TestClient(app)
    resp = client.get("/api/proplab/fonds-propres?refresh=1")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert len(body["paniers"]) == 5
