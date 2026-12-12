"""Moteur Edge : diagnostics d'usure et cycle hebdomadaire de la fenêtre OOS vierge (VPS simulé)."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from orchestrator import edge


def _trades(mu_is: float, mu_oos: float, n_is: int = 400, n_oos: int = 200, seed: int = 1):
    rng = np.random.default_rng(seed)
    ts_is = pd.date_range("2022-01-03", "2025-12-30", periods=n_is)
    ts_oos = pd.date_range("2026-01-02", "2026-10-01", periods=n_oos)
    r = np.concatenate([rng.normal(mu_is, 1.0, n_is), rng.normal(mu_oos, 1.0, n_oos)])
    return r, pd.DatetimeIndex(ts_is.append(ts_oos))


def test_decay_calibration_false_alarms_and_detection():
    """Sur 60 tirages : une stratégie stable reste « intact » au moins 85 fois sur 100, une stratégie dont
    l'espérance tombe à zéro hors échantillon est signalée au moins 90 fois sur 100."""
    stable = [edge.decay_trades(*_trades(0.30, 0.30, seed=s))["status"] for s in range(60)]
    dead = [edge.decay_trades(*_trades(0.30, 0.0, seed=s))["status"] for s in range(60)]
    assert stable.count("intact") / 60 >= 0.85
    assert sum(st in ("erosion", "epuise") for st in dead) / 60 >= 0.90


def test_decay_exhausted_reasons():
    r, ts = _trades(0.30, -0.25)
    dead = edge.decay_trades(r, ts)
    assert dead["status"] == "epuise" and dead["ratio_oos_is"] < 0
    assert any("douze derniers mois" in w for w in dead["why"])
    assert dead["n"] == 600 and dead["n_oos"] == 200


def test_decay_without_is_edge_and_too_few():
    r, ts = _trades(-0.2, 0.3)
    assert edge.decay_trades(r, ts)["status"] == "sans_avantage"
    assert edge.decay_trades(r[:10], ts[:10])["status"] == "insuffisant"


def test_decay_daily_detects_regime_change():
    rng = np.random.default_rng(3)
    idx = pd.bdate_range("2022-01-03", "2026-10-02")
    x = rng.normal(0.08, 1.0, len(idx))
    x[idx > "2025-12-31"] = rng.normal(-0.10, 1.0, int((idx > "2025-12-31").sum()))
    d = edge.decay_daily(pd.Series(x, index=idx), edge.LAB_IS_END)
    assert d["status"] in ("erosion", "epuise") and d["sharpe_is"] > 0.8 and d["sharpe_oos"] < 0
    ok = edge.decay_daily(pd.Series(rng.normal(0.08, 1.0, len(idx)), index=idx), edge.LAB_IS_END)
    assert ok["status"] == "intact" and ok["spark"]


@pytest.fixture
def lab(tmp_path, monkeypatch):
    cat = pd.DataFrame(
        {"nom": ["Leg A", "Leg F"], "actif": ["US100", "NQ"], "UT": ["M5", "M5"],
         "EA": ["Horacle_PF_ses", None], "réglages": ['{"InpMeca": 1}', "{}"], "statut": ["candidate"] * 2,
         "E[R] IS": [0.2, 0.2]},
        index=pd.Index(["legA", "legF"], name="ligne"))
    cat.to_parquet(tmp_path / "catalogue.parquet")
    (tmp_path / "paniers.json").write_text(json.dumps(
        [{"nom": "P", "code": "CFD_X", "jambes": ["legA", "legF"], "poids": {"legA": 1.0, "legF": 1.0}, "archivé": None},
         {"nom": "Old", "code": "CFD_OLD", "jambes": ["legA"], "poids": {}, "archivé": {"le": "x"}}]), encoding="utf-8")
    monkeypatch.setattr(edge, "LAB_CATALOGUE", tmp_path / "catalogue.parquet")
    monkeypatch.setattr(edge, "LAB_BASKETS", tmp_path / "paniers.json")
    monkeypatch.setattr(edge, "EDGE_DIR", tmp_path / "edge")
    monkeypatch.setattr(edge, "OOS_CONFIG", tmp_path / "edge" / "oos_config.json")
    monkeypatch.setattr(edge, "OOS_LEDGER", tmp_path / "edge" / "oos_ledger.jsonl")
    return tmp_path


def test_config_targets_only_active_baskets_and_mt5_legs(lab):
    cfg = edge.load_config()
    assert cfg["start"] == "2026-12-07" and set(cfg["targets"]) == {"legA", "legF"}
    a, f = cfg["targets"]["legA"], cfg["targets"]["legF"]
    assert a["enabled"] and a["expert"] == "HoraclePF\\Horacle_PF_ses.ex5" and a["symbol"] == "US100.cash"
    assert not f["enabled"] and "pas d'EA" in f["note"]


def test_due_weeks_open_on_saturday_only():
    cfg = {"start": "2026-12-07", "run_weekday": 5, "run_hour": 6}
    assert edge.due_weeks(datetime(2026, 12, 4, 12), cfg) == []
    assert edge.due_weeks(datetime(2026, 12, 12, 5, 59), cfg) == []
    assert edge.due_weeks(datetime(2026, 12, 12, 6, 0), cfg) == [date(2026, 12, 7)]
    assert edge.due_weeks(datetime(2026, 12, 20, 9), cfg) == [date(2026, 12, 7), date(2026, 12, 14)]


def test_weekly_cycle_one_job_at_a_time_then_R(lab, monkeypatch):
    from orchestrator import store, vps
    jobs: dict[str, dict] = {}

    def fake_create(kind, params, *, dry_run, title, strategy_id):
        uid = f"job{len(jobs) + 1}"
        d = lab / uid
        d.mkdir()
        jobs[uid] = {"job_uid": uid, "status": "queued", "local_dir": str(d), "params": params}
        return jobs[uid]

    monkeypatch.setattr(vps, "create_job", fake_create)
    monkeypatch.setattr(store, "vps_job", lambda uid: jobs.get(uid))
    sat = datetime(2026, 12, 12, 7)

    r1 = edge.tick(sat)
    assert r1["queued"] == ["legA"]  # legF (pas d'EA) consigné « skipped », legA en file
    p = jobs["job1"]["params"]
    assert (p["from_date"], p["to_date"]) == ("2026-12-07", "2026-12-11")
    assert p["inputs"]["InpRisquePct"] == "1.0" and p["inputs"]["InpMeca"] == 1
    assert edge.tick(sat)["queued"] == []  # job en cours : rien de plus

    (Path(jobs["job1"]["local_dir"]) / "trades.csv").write_text(
        "Heure,Opération,Symbole,Type,Direction,Volume,Prix,Ordre,Commission,Echange,Profit,Solde,Commentaire\n"
        "2026.12.08 10:00,1,US100.cash,buy,in,1,100,1,0,0,0,100 000.00,\n"
        "2026.12.08 15:00,2,US100.cash,sell,out,1,101,2,-5.00,0,\"2 005.00\",102 000.00,\n"
        "2026.12.09 15:00,3,US100.cash,sell,out,1,99,3,0,0,-1 000.00,101 000.00,\n", encoding="utf-8")
    jobs["job1"]["status"] = "completed"  # le statut que vps.py écrit
    edge.tick(sat)
    o = edge.oos_overview()
    leg = next(x for x in o["legs"] if x["id"] == "legA")
    cell = leg["cells"]["2026-12-07"]
    assert cell["status"] == "done" and cell["trades"] == 2 and cell["R_sum"] == pytest.approx(1.0)
    assert next(x for x in o["legs"] if x["id"] == "legF")["cells"]["2026-12-07"]["status"] == "skipped"
    basket = o["baskets"][0]
    assert basket["id"] == "CFD_X" and basket["weekly"][0]["R"] == pytest.approx(1.0)
    assert all(b["id"] != "CFD_OLD" for b in o["baskets"])


def test_param_change_after_opening_is_marked(lab, monkeypatch):
    from orchestrator import store, vps
    monkeypatch.setattr(vps, "create_job", lambda *a, **k: {"job_uid": "j"})
    monkeypatch.setattr(store, "vps_job", lambda uid: None)
    edge.load_config()
    edge.queue_week(date(2026, 12, 7))
    edge.save_target("legA", {"inputs": {"InpMeca": 2}})
    second = edge.queue_week(date(2026, 12, 14))
    assert second[0]["contaminated"] is True


def test_failed_job_stops_after_two_attempts(lab, monkeypatch):
    """Un testeur en panne ne relance pas le même job toutes les 5 minutes (alertes Telegram du 2026-12-12)."""
    from orchestrator import store, vps
    jobs: dict[str, dict] = {}

    def fake_create(kind, params, *, dry_run, title, strategy_id):
        uid = f"job{len(jobs) + 1}"
        jobs[uid] = {"job_uid": uid, "status": "failed", "local_dir": str(lab), "error": "code retour 1"}
        return jobs[uid]

    monkeypatch.setattr(vps, "create_job", fake_create)
    monkeypatch.setattr(store, "vps_job", lambda uid: jobs.get(uid))
    sat = datetime(2026, 12, 12, 7)
    for _ in range(10):
        edge.tick(sat)
    assert len(jobs) == edge.MAX_ATTEMPTS
    assert edge.blocked_legs("2026-12-07", edge.load_config()) == ["legA"]
    edge.queue_week(date(2026, 12, 7))  # à la main : repart
    assert len(jobs) == edge.MAX_ATTEMPTS + 1
