"""Tests unitaires et API pour orchestrator/agenda.py (révisions, récurrences, exceptions, .ics)."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from orchestrator import agenda, learn_hub, main, store
from orchestrator.bridges import horacle_os


@pytest.fixture()
def env(monkeypatch, tmp_path):
    db_path = tmp_path / "orch.db"
    orig = store._connect
    monkeypatch.setattr(store, "DB_PATH", db_path)
    monkeypatch.setattr(store, "_connect", lambda path=db_path: orig(db_path))
    store.init(db_path)

    hos = tmp_path / "horacle.db"
    con = sqlite3.connect(hos)
    con.executescript("""
        CREATE TABLE edhec_chapters (
            id INTEGER PRIMARY KEY, course TEXT, chapter_code TEXT, title TEXT,
            exam_weight REAL, mastery_level INTEGER, blank_page_pct INTEGER, next_review_day TEXT
        );
        INSERT INTO edhec_chapters VALUES (1, 'Portfolio Construction', 'Ch3', 'GMV', 1.5, 0, 45, '2026-12-08');
        INSERT INTO edhec_chapters VALUES (2, 'Econometrics', 'E1', 'OLS', 1.3, 1, 55, '2026-12-09');
    """)
    con.commit()
    con.close()
    monkeypatch.setattr(horacle_os, "DB", hos)
    horacle_os.overview.cache_clear() if hasattr(horacle_os.overview, "cache_clear") else None
    return db_path


def test_seed_once_and_does_not_resurrect_after_delete(env):
    v1 = agenda.view()
    assert v1["ok"] is True
    assert len(v1["events"]) >= 6
    assert any(e["category"] == "EDHEC" for e in v1["events"])

    # Supprimer tout ne doit pas re-seeder sur la lecture suivante
    for ev in v1["events"]:
        agenda.delete_event(ev["id"], scope="series")
    v2 = agenda.view()
    assert v2["events"] == []
    assert v2["occurrences"] == []


def test_crud_and_validation(env):
    r = agenda.save_event({
        "title": "Révision Futures & Options",
        "category": "EDHEC",
        "subject": "Derivatives · Ch5",
        "start_date": "2026-12-10",
        "start_time": "14:00",
        "end_time": "15:30",
        "priority": "HIGH",
        "location": "Bureau",
        "notes": "Revoir Black-Scholes",
    })
    ev = r["event"]
    assert ev["title"] == "Révision Futures & Options"
    assert ev["category"] == "EDHEC"
    assert ev["priority"] == "HIGH"

    # Mise à jour partielle : garde le titre et la date
    r2 = agenda.save_event({"id": ev["id"], "start_time": "16:00", "end_time": "17:30"})
    assert r2["event"]["title"] == "Révision Futures & Options"
    assert r2["event"]["start_time"] == "16:00"

    with pytest.raises(ValueError):
        agenda.save_event({"title": "Invalide", "start_date": "2026-12-10", "start_time": "15:00", "end_time": "14:00"})


def test_recurrences_expansion_and_month_end(env):
    # SPACED : J+0, J+1, J+3, J+7, J+14, J+30
    sp = agenda.save_event({
        "title": "Rappel GMV",
        "start_date": "2026-12-01",
        "recurrence_type": "SPACED",
        "start_time": "09:00",
        "end_time": "09:45",
    })["event"]
    v = agenda.view(start="2026-12-01", end="2026-12-31")
    sp_dates = [o["occurrence_date"] for o in v["occurrences"] if o["id"] == sp["id"]]
    assert sp_dates == ["2026-12-01", "2026-12-02", "2026-12-04", "2026-12-08", "2026-12-15", "2026-12-31"]

    # WEEKLY multi-jours (Lun=0, Jeu=3) avec limite de 4 séances
    wk = agenda.save_event({
        "title": "Drills Quant",
        "category": "QUANT",
        "start_date": "2026-12-07",  # Lundi
        "recurrence_type": "WEEKLY",
        "recurrence_days": "0,3",
        "recurrence_count": 4,
    })["event"]
    v_wk = agenda.view(start="2026-12-07", end="2026-12-31")
    wk_dates = [o["occurrence_date"] for o in v_wk["occurrences"] if o["id"] == wk["id"]]
    assert wk_dates == ["2026-12-07", "2026-12-10", "2026-12-14", "2026-12-17"]

    # MONTHLY le 31 janvier -> 28 février
    mo = agenda.save_event({
        "title": "Bilan mensuel",
        "category": "TRADING",
        "start_date": "2026-01-31",
        "recurrence_type": "MONTHLY",
        "recurrence_count": 3,
    })["event"]
    v_mo = agenda.view(start="2026-01-01", end="2026-04-30")
    mo_dates = [o["occurrence_date"] for o in v_mo["occurrences"] if o["id"] == mo["id"]]
    assert mo_dates == ["2026-01-31", "2026-02-28", "2026-03-31"]


def test_occurrence_toggle_detach_move_and_delete(env):
    ev = agenda.save_event({
        "title": "Anki matin",
        "start_date": "2026-12-07",
        "start_time": "08:30",
        "end_time": "09:00",
        "recurrence_type": "WEEKDAYS",
    })["event"]

    # Toggle uniquement le 8 décembre
    agenda.toggle_done(ev["id"], "2026-12-08")
    v = agenda.view(start="2026-12-07", end="2026-12-11")
    occs = {o["occurrence_date"]: o["status"] for o in v["occurrences"] if o["id"] == ev["id"]}
    assert occs["2026-12-07"] == "PLANNED"
    assert occs["2026-12-08"] == "DONE"
    assert occs["2026-12-09"] == "PLANNED"

    # Déplacer l'occurrence du 9 décembre vers le samedi 12 décembre à 10:00 (détachement + durée 30m conservée)
    moved = agenda.move_event(ev["id"], "2026-12-12", start_time="10:00", scope="occurrence", occurrence_date="2026-12-09")
    assert moved["detached_from"] == ev["id"]
    assert moved["event"]["start_date"] == "2026-12-12"
    assert moved["event"]["start_time"] == "10:00"
    assert moved["event"]["end_time"] == "10:30"
    assert moved["event"]["recurrence_type"] == "NONE"

    v2 = agenda.view(start="2026-12-07", end="2026-12-12")
    parent_dates = [o["occurrence_date"] for o in v2["occurrences"] if o["id"] == ev["id"]]
    assert "2026-12-09" not in parent_dates

    # Exclure une autre occurrence sans casser la série
    agenda.delete_event(ev["id"], scope="occurrence", occurrence_date="2026-12-10")
    v3 = agenda.view(start="2026-12-07", end="2026-12-12")
    parent_dates3 = [o["occurrence_date"] for o in v3["occurrences"] if o["id"] == ev["id"]]
    assert "2026-12-10" not in parent_dates3
    assert "2026-12-11" in parent_dates3


def test_api_routes_and_ics_export(env):
    # Assure un Learning topic avec carte due
    learn_hub.save_topic({"title": "Calcul stochastique", "domain": "Quant", "status": "EN_COURS"})
    client = TestClient(main.app)

    r_get = client.get("/api/agenda")
    assert r_get.status_code == 200 and r_get.json()["ok"] is True

    r_post = client.post("/api/agenda/events", json={
        "title": "Simulation Monte Carlo",
        "category": "QUANT",
        "start_date": "2026-12-08",
        "start_time": "11:00",
        "end_time": "12:30",
    })
    assert r_post.status_code == 200
    eid = r_post.json()["event"]["id"]

    r_tog = client.post(f"/api/agenda/events/{eid}/toggle", json={})
    assert r_tog.status_code == 200 and r_tog.json()["status"] == "DONE"

    r_mv = client.post(f"/api/agenda/events/{eid}/move", json={"start_date": "2026-12-09", "start_time": "14:00"})
    assert r_mv.status_code == 200 and r_mv.json()["event"]["start_date"] == "2026-12-09"

    r_imp = client.post("/api/agenda/import_revisions")
    assert r_imp.status_code == 200 and r_imp.json()["ok"] is True

    r_ics = client.get("/api/agenda/ics?start=2026-12-07&end=2026-12-14")
    assert r_ics.status_code == 200
    assert "BEGIN:VCALENDAR" in r_ics.text
    assert "Simulation Monte Carlo" in r_ics.text

    r_del = client.delete(f"/api/agenda/events/{eid}")
    assert r_del.status_code == 200 and r_del.json()["deleted"] is True


def test_agenda_checklists_and_timer_efficiency(env):
    client = TestClient(main.app)
    ev = client.post("/api/agenda/events", json={
        "title": "ECO-01 L1 + L2",
        "category": "EDHEC",
        "start_date": "2026-12-08",
        "start_time": "07:00",
        "end_time": "09:20",  # 140 min
        "checklist": [{"text": "Check L1"}, {"text": "Preuve FOC OLS"}],
    }).json()["event"]
    assert len(ev["checklist"]) == 2 and ev["duration_min"] == 140

    t1 = client.post(f"/api/agenda/events/{ev['id']}/checklist", json={"action": "toggle", "item_id": "c1"}).json()
    assert t1["checklist"][0]["done"] is True and t1["checklist"][1]["done"] is False
    t2 = client.post(f"/api/agenda/events/{ev['id']}/checklist", json={"action": "add", "text": "Sheet 1"}).json()
    assert len(t2["checklist"]) == 3

    # Log 105 min vs 140 min estimated (pace_ratio = 0.75)
    tm = client.post(f"/api/agenda/events/{ev['id']}/timer", json={"actual_min": 105, "occurrence_date": "2026-12-08", "mark_done": True}).json()
    assert tm["actual_min"] == 105

    v = client.get("/api/agenda?start=2026-12-07&end=2026-12-14").json()
    eff = v["efficiency"]
    assert eff["sessions_logged"] == 1
    assert eff["avg_session_min"] == 105.0
    assert eff["pace_ratio"] == 0.75
    assert eff["by_category"]["EDHEC"]["avg_min"] == 105.0


def test_agenda_todo_sync_and_subject_progress(env):
    client = TestClient(main.app)
    v0 = client.get("/api/agenda?start=2026-12-07&end=2026-12-14").json()
    base_eco = next(p for p in v0["subject_progress"] if p["key"] == "ECO")
    base_fav = next(p for p in v0["subject_progress"] if p["key"] == "FAV")

    r_eco = client.post("/api/agenda/events", json={
        "title": "[ECO-T1] Econometrics Preuves",
        "category": "EDHEC",
        "subject": "Econometrics · L2",
        "start_date": "2026-12-08",
        "start_time": "14:00",
        "end_time": "16:00",
        "checklist": [{"text": "Preuve BLUE"}, {"text": "Gauss-Markov"}],
    }).json()["event"]
    client.post("/api/agenda/events", json={
        "title": "[FAV-T1] FAV DCF",
        "category": "EDHEC",
        "subject": "FAV · DCF",
        "start_date": "2026-12-09",
        "start_time": "10:00",
        "end_time": "12:00",
        "checklist": [{"text": "Bridge EV"}],
    })

    # Tâche créée automatiquement dans perso_tasks et liée via agenda_event_id
    tasks = client.get("/api/perso/tasks").json()
    linked = [t for t in tasks["inbox"] + [x for q in tasks["quadrants"].values() for x in q] if t.get("agenda_event_id") == r_eco["id"]]
    assert len(linked) == 1
    task_id = linked[0]["id"]
    assert linked[0]["status"] == "TODO"

    # Cocher 1 étape -> +1 done sur ECO (+2 total), puis tout cocher -> +2 done & tâche DONE
    client.post(f"/api/agenda/events/{r_eco['id']}/checklist", json={"action": "toggle", "item_id": "c1"})
    v1 = client.get("/api/agenda?start=2026-12-07&end=2026-12-14").json()
    eco_prog1 = next(p for p in v1["subject_progress"] if p["key"] == "ECO")
    assert eco_prog1["done_items"] == base_eco["done_items"] + 1
    assert eco_prog1["total_items"] == base_eco["total_items"] + 2

    client.post(f"/api/agenda/events/{r_eco['id']}/checklist", json={"action": "toggle", "item_id": "c2"})
    v2 = client.get("/api/agenda?start=2026-12-07&end=2026-12-14").json()
    eco_prog2 = next(p for p in v2["subject_progress"] if p["key"] == "ECO")
    assert eco_prog2["done_items"] == base_eco["done_items"] + 2
    assert eco_prog2["sessions_done"] == base_eco["sessions_done"] + 1

    tasks2 = client.get("/api/perso/tasks").json()
    assert any(t.get("agenda_event_id") == r_eco["id"] and t["status"] == "DONE" for t in tasks2["done"])

    # Cocher / rouvrir côté To-do répercute côté Agenda
    client.post(f"/api/perso/tasks/{task_id}/status", json={"status": "TODO"})
    v3 = client.get("/api/agenda?start=2026-12-07&end=2026-12-14").json()
    ev_after = next(e for e in v3["events"] if e["id"] == r_eco["id"])
    assert ev_after["status"] == "PLANNED"

    # Synchronisation automatique dans perso_goals
    goals = client.get("/api/perso/goals").json()["goals"]
    assert any(g.get("source_ref") == "edhec:goal:FAV" and g["target_value"] == float(base_fav["total_items"] + 1) for g in goals)

    # Suppression de l'événement supprime aussi la tâche liée
    client.delete(f"/api/agenda/events/{r_eco['id']}")
    tasks3 = client.get("/api/perso/tasks").json()
    all_t3 = tasks3["inbox"] + tasks3["done"] + [x for q in tasks3["quadrants"].values() for x in q]
    assert not any(t.get("agenda_event_id") == r_eco["id"] for t in all_t3)
