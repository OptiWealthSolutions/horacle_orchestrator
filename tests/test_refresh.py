from datetime import datetime

from orchestrator import refresh

H = (7, 12, 20)


def test_due_slot_before_first_is_none():
    assert refresh.due_slot(H, datetime(2026, 11, 27, 6, 59)) is None


def test_due_slot_is_last_past_hour():
    assert refresh.due_slot(H, datetime(2026, 11, 27, 7, 0)) == "2026-11-27 07:00"
    assert refresh.due_slot(H, datetime(2026, 11, 27, 13, 5)) == "2026-11-27 12:00"
    assert refresh.due_slot(H, datetime(2026, 11, 27, 23, 59)) == "2026-11-27 20:00"


def test_next_slot_rolls_to_tomorrow():
    assert refresh.next_slot(H, datetime(2026, 11, 27, 12, 0)) == "2026-11-27 20:00"
    assert refresh.next_slot(H, datetime(2026, 11, 27, 21, 0)) == "2026-11-28 07:00"


def test_registry_reads_refresh_hours():
    from orchestrator import registry
    assert registry.load().refresh_hours == H


def test_hub_tiers_due_skips_fresh_and_weekly():
    tiers = [
        {"id": "daily_bars", "cadence": "quotidien", "age_hours": 12.0, "status": "ok"},
        {"id": "calendar", "cadence": "quotidien", "age_hours": 1.0, "status": "ok"},
        {"id": "weekly_bars", "cadence": "hebdomadaire", "age_hours": 60.0, "status": "ok"},
        {"id": "catalog", "cadence": "hebdomadaire", "age_hours": 300.0, "stale": True},
        {"id": "cb_tone", "cadence": "quotidien", "age_hours": 1.0, "status": "error"},
        {"id": "manual", "cadence": "quotidien", "age_hours": 99.0, "refreshable": False},
    ]
    assert refresh.hub_tiers_due(tiers) == ["daily_bars", "catalog", "cb_tone"]


def test_hub_models_due_keeps_desk_first():
    models = [{"id": "seasonality", "cache_age_hours": 30}, {"id": "monetary_zones", "cache_age_hours": 0.5},
              {"id": "polymarket", "cache_age_hours": 1}, {"id": "nowcast", "status": "error", "cache_age_hours": 1}]
    due = refresh.hub_models_due(models)
    assert set(due[:1]) == set(refresh.hub.DESK_MODELS)
    assert set(due[1:]) == {"seasonality", "nowcast"}


def test_hub_refresh_waits_and_reports(monkeypatch):
    runs = {"daily_bars": "t0"}
    calls = []
    monkeypatch.setattr(refresh, "_sleep", lambda s: None)
    monkeypatch.setattr(refresh.hub, "data_tiers", lambda: {"ok": True, "tiers": [
        {"id": "daily_bars", "cadence": "quotidien", "age_hours": 9, "status": "ok", "last_run": runs["daily_bars"]}]})

    def refresh_tier(t):
        runs[t] = "t1"
        return {"ok": True}

    monkeypatch.setattr(refresh.hub, "refresh_tier", refresh_tier)
    monkeypatch.setattr(refresh.hub, "models", lambda: {"ok": True, "models": [{"id": "x", "cache_age_hours": 9}]})
    monkeypatch.setattr(refresh.hub, "DESK_MODELS", ("edge_finder",))
    monkeypatch.setattr(refresh.hub, "refresh", lambda m: calls.append(m) or {"ok": True})
    monkeypatch.setattr(refresh.hub, "model_status", lambda m: {"ok": True, "status": "error" if m == "x" else "ready",
                                                                "error": "boom"})
    r = refresh._hub()
    assert sorted(calls) == ["edge_finder", "x"]
    assert not r["ok"] and "x : boom" in r["error"] and "1 famille(s) relancée(s) (daily_bars)" in r["detail"]
    assert "1/2 prêts" in r["detail"]
