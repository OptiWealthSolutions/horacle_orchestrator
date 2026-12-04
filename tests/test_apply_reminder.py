"""Tests unitaires du rappel quotidien ApplyTracker (`orchestrator.apply_reminder`)."""

from __future__ import annotations

from datetime import datetime

from orchestrator import apply_reminder, store, vps_positions


class _FrozenDateTime(datetime):
    """Horloge figée au 2026-12-02 : les scénarios sont écrits pour cette journée."""

    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 2, 18, 15, tzinfo=tz)


def _setup(monkeypatch, tmp_path):
    monkeypatch.setattr(apply_reminder, "datetime", _FrozenDateTime)
    db_path = tmp_path / "orch.db"
    orig_connect = store._connect
    monkeypatch.setattr(store, "DB_PATH", db_path)
    monkeypatch.setattr(store, "_connect", lambda path=db_path: orig_connect(db_path))
    store.init(db_path)

    monkeypatch.setattr(apply_reminder, "STATE_PATH", tmp_path / "apply_reminder.json")
    monkeypatch.setattr(apply_reminder, "_notify_macos", lambda title, text: None)
    monkeypatch.setattr(apply_reminder, "_fetch_all_offers", list)
    monkeypatch.setattr(apply_reminder, "_fetch_suggestions", list)
    sent = []
    monkeypatch.setattr(vps_positions, "send_telegram", lambda msg, **kw: (sent.append(msg), {"ok": True, "message_id": len(sent)})[1])
    return sent


def test_daily_plan_filters_noise_and_us_and_avoids_repeats(monkeypatch, tmp_path):
    sent = _setup(monkeypatch, tmp_path)

    fake_overview = {
        "ok": True,
        "total_offers": 7,
        "no_login": 4,
        "top": [
            {"id": 10, "title": "2027 Summer Internship - Sector Analyst", "company": "Point72", "desk": "Macro", "location": "New York, NY", "score": 95.0, "login": False, "platform": "greenhouse", "url": "https://ex/ny"},
            {"id": 11, "title": "Conseil clientèle essentiel", "company": "Société Générale", "desk": "Retail", "location": "Paris", "score": 94.0, "login": False, "platform": "direct", "url": "https://ex/cc"},
            {"id": 1, "title": "2027 Global Markets Summer Internship", "company": "JPMorganChase", "desk": "Markets", "location": "Paris", "score": 90.0, "login": True, "platform": "linkedin", "url": "https://ex/1"},
            {"id": 2, "title": "Stagiaire Assistant Gestion Actions", "company": "Groupe Covéa", "desk": "AM", "location": "Paris", "score": 88.0, "login": False, "platform": "efinancialcareers", "url": "https://ex/2"},
            {"id": 3, "title": "Stage Assistant Trader Rates", "company": "Natixis", "desk": "Rates", "location": "Paris", "score": 86.0, "login": False, "platform": "direct", "url": "https://ex/3"},
            {"id": 4, "title": "Stage Macro Research & Stratégie", "company": "HSBC", "desk": "Macro", "location": "Paris", "score": 84.0, "login": False, "platform": "direct", "url": "https://ex/4"},
            {"id": 5, "title": "Stage Négociateur", "company": "Groupe Covéa", "desk": "AM", "location": "Paris", "score": 87.0, "login": False, "platform": "efinancialcareers", "url": "https://ex/5"},
        ],
        "gems": [],
        "latest": [],
        "applications": [
            {"id": 10, "company": "Monterra", "job_title": "PM Intern", "status": "applied", "applied_date": "2026-11-24", "follow_up_date": "2026-12-01"},
        ],
    }
    monkeypatch.setattr(apply_reminder.applytracker, "overview", lambda refresh=False: fake_overview)

    # Matin 09h10 -> Point72 NY & Conseil clientèle exclus, max 1 offre par entreprise -> id 2, 3, 4 + relance Monterra
    r1 = apply_reminder.check(notify=True, now=datetime(2026, 12, 2, 9, 10))
    assert r1["ok"] is True
    assert len(sent) == 1
    assert "Point72" not in sent[0]
    assert "Conseil clientèle" not in sent[0]
    assert "Groupe Covéa" in sent[0]
    assert "Natixis" in sent[0]
    assert "HSBC" in sent[0]
    assert "Monterra" in sent[0]

    # Deuxième appel le même matin -> pas de doublon
    r2 = apply_reminder.check(notify=True, now=datetime(2026, 12, 2, 10, 0))
    assert r2.get("skipped") == "not_due"
    assert len(sent) == 1

    # Le lendemain matin -> id 5 (Covéa #2) et id 1 (JPM) non encore proposés passent en tête
    plan_next = apply_reminder.build_daily_plan(now=datetime(2026, 12, 3, 9, 5))
    next_ids = [p["id"] for p in plan_next["picks"]]
    assert 5 in next_ids
    assert 1 in next_ids


def test_evening_reminder_skipped_when_target_reached(monkeypatch, tmp_path):
    sent = _setup(monkeypatch, tmp_path)
    apply_reminder.save_config({"daily_target": 2})

    st = apply_reminder._load_state()
    st["last_morning_date"] = "2026-12-02"
    apply_reminder._save_state(st)

    fake_overview = {
        "ok": True,
        "total_offers": 2,
        "no_login": 2,
        "top": [{"id": 5, "title": "Assistant Trader Intern", "company": "Prop X", "location": "Paris", "score": 90.0, "login": False, "url": "https://ex/5"}],
        "gems": [],
        "latest": [],
        "applications": [
            {"id": 1, "company": "A", "status": "applied", "applied_date": "2026-12-02"},
            {"id": 2, "company": "B", "status": "applied", "applied_date": "2026-12-02"},
        ],
    }
    monkeypatch.setattr(apply_reminder.applytracker, "overview", lambda refresh=False: fake_overview)

    r_eve = apply_reminder.check(notify=True, now=datetime(2026, 12, 2, 18, 15))
    assert r_eve.get("skipped") == "target_reached"
    assert sent == []

    txt = vps_positions.handle_telegram_command("stage")
    assert "2/2 candidature(s) aujourd'hui" in txt
    assert "Prop X" in txt


def test_excludes_early_start_dates_before_may_2027(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    fake_overview = {
        "ok": True,
        "total_offers": 5,
        "no_login": 5,
        "top": [
            {"id": 1, "title": "Stage Assistant Trader", "company": "Natixis", "location": "Paris", "start": "Janvier 2027", "score": 95.0, "login": False},
            {"id": 2, "title": "Stage Commodity Structured", "company": "HSBC", "location": "Paris", "start": "Février 2027", "score": 94.0, "login": False},
            {"id": 3, "title": "Stage Quant XVA", "company": "SG", "location": "Paris", "start": "Avril 2027", "score": 93.0, "login": False},
            {"id": 4, "title": "Stage Investment Specialist", "company": "Ostrum", "location": "Paris", "start": "Juin 2026", "score": 92.0, "login": False},
            {"id": 5, "title": "Stage Gestion Actions", "company": "Covéa", "location": "Paris", "start": "Mai 2027", "score": 85.0, "login": False},
            {"id": 6, "title": "Stage Rates Systematic Trading", "company": "BNP Paribas", "location": "Paris", "start": "Flexible / Non précisée", "score": 86.0, "login": False},
        ],
        "gems": [],
        "latest": [],
        "applications": [],
    }
    monkeypatch.setattr(apply_reminder.applytracker, "overview", lambda refresh=False: fake_overview)
    plan = apply_reminder.build_daily_plan()
    ids = [p["id"] for p in plan["picks"]]
    assert ids == [5, 6]


def test_spontaneous_picks_skip_tracked_and_prioritize_email(monkeypatch, tmp_path):
    sent = _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(apply_reminder.applytracker, "overview", lambda refresh=False: {
        "ok": True, "total_offers": 0, "no_login": 0, "top": [], "gems": [], "latest": [],
        "applications": [{"id": 1, "company": "Monterra Wealth Management", "status": "applied", "applied_date": "2026-11-24"}],
    })
    monkeypatch.setattr(apply_reminder, "_fetch_suggestions", lambda: [
        {"id": "monterra_monaco", "name": "Monterra Wealth Management", "category": "Wealth Management", "location": "Monaco", "best_email": "x@monterra.mc", "is_tracked": True},
        {"id": "pictet_group", "name": "Pictet Group", "category": "Wealth Management", "location": "Genève", "best_email": None, "is_tracked": False},
        {"id": "monaco_asset_mgmt", "name": "Monaco Asset Management", "category": "Wealth Management", "location": "Monaco", "best_email": "info@monacoasset.com", "target_role": "Assistant Gérant", "is_tracked": False},
        {"id": "syquant_capital", "name": "Syquant Capital", "category": "Asset Management Boutique", "location": "Paris", "best_email": "contact@syquant.com", "target_role": "Quant Analyst", "is_tracked": False},
    ])

    r = apply_reminder.check(notify=True, now=datetime(2026, 12, 2, 9, 10))
    assert r["ok"] is True
    spont_ids = [s["id"] for s in r["plan"]["spontaneous_picks"]]
    assert spont_ids == ["monaco_asset_mgmt", "syquant_capital"]
    assert "Monterra" not in sent[0]
    assert "info@monacoasset.com" in sent[0]
    assert "contact@syquant.com" in sent[0]

    # Le lendemain, Pictet (pas encore proposé) passe devant ceux déjà proposés la veille
    plan_next = apply_reminder.build_daily_plan(now=datetime(2026, 12, 3, 9, 10))
    assert plan_next["spontaneous_picks"][0]["id"] == "pictet_group"
