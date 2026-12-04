"""Perso : objectifs, habitudes, tâches, capture, import Horacle OS (lecture seule)."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from orchestrator import main, perso, store
from orchestrator.bridges import horacle_os

HOS_SCHEMA = """
CREATE TABLE goals (id INTEGER PRIMARY KEY, parent_id INTEGER, title TEXT, domain TEXT, horizon TEXT, metric TEXT,
  source TEXT, source_filter TEXT, start_value REAL, target_value REAL, current_value REAL, unit TEXT, start_day TEXT,
  due_day TEXT, status TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE goal_checkins (goal_id INTEGER, day_key TEXT, value REAL);
CREATE TABLE habits (id INTEGER PRIMARY KEY, name TEXT, pillar TEXT, target_per_week INTEGER, active INTEGER,
  sort_order INTEGER, created_at TEXT);
CREATE TABLE habit_logs (habit_id INTEGER, day_key TEXT, completed INTEGER, logged_at TEXT);
CREATE TABLE tasks (id INTEGER PRIMARY KEY, title TEXT, notes TEXT, quadrant TEXT, context TEXT, importance INTEGER,
  urgency INTEGER, status TEXT, estimated_min INTEGER, actual_min INTEGER, due_date TEXT, source_ref TEXT,
  created_at TEXT, completed_at TEXT, goal_id INTEGER);
CREATE TABLE captures (id INTEGER PRIMARY KEY, body TEXT, context TEXT, status TEXT, created_at TEXT, processed_at TEXT);
"""


@pytest.fixture()
def env(monkeypatch, tmp_path):
    db_path = tmp_path / "orch.db"
    orig = store._connect
    monkeypatch.setattr(store, "DB_PATH", db_path)
    monkeypatch.setattr(store, "_connect", lambda path=db_path: orig(db_path))
    store.init(db_path)
    hos = tmp_path / "horacle.db"
    con = sqlite3.connect(hos)
    con.executescript(HOS_SCHEMA)
    con.execute("INSERT INTO goals VALUES (2, NULL, '10k via propfirms', 'TRADING', '1Y', 'NUMERIC', 'MANUAL', '', 0, "
                "10000, 0, '€', '2026-11-17', '2027-06-17', 'ACTIVE', '2026-11-17T07:48:46Z', '2026-11-17T07:48:46Z')")
    con.execute("INSERT INTO goal_checkins VALUES (2, '2026-11-20', 500)")
    con.execute("INSERT INTO habits VALUES (6, 'Fiche EDHEC', 'EDHEC', 6, 1, 1, '2026-11-16T08:43:05Z')")
    con.execute("INSERT INTO habit_logs VALUES (6, '2026-11-18', 1, '2026-11-18T07:20:06Z')")
    con.execute("INSERT INTO tasks VALUES (245, 'Suivi parallèle des stratégies', '', 'Q1', 'GENERAL', 5, 5, 'TODO', 30, 0, "
                "'2026-12-03', NULL, '2026-12-03T13:25:44Z', NULL, 2)")
    con.execute("INSERT INTO captures VALUES (24, 'Créer des desks de trading', 'GENERAL', 'INBOX', '2026-11-27T15:56:18Z', NULL)")
    con.commit()
    con.close()
    monkeypatch.setattr(horacle_os, "DB", hos)
    return hos


def test_tasks_matrix_partial_update_and_status(env):
    t = perso.save_task({"title": "Écrire la note", "important": True, "urgent": False, "context": "horacle"})["task"]
    assert t["quadrant"] == "Q2" and t["context"] == "HORACLE" and t["status"] == "TODO"
    # Déplacer de quadrant ne touche pas au reste
    t2 = perso.save_task({"id": t["id"], "quadrant": "Q1"})["task"]
    assert t2["quadrant"] == "Q1" and t2["title"] == "Écrire la note" and t2["context"] == "HORACLE"
    perso.set_task_status(t["id"], "DONE")
    v = perso.tasks_view()
    assert v["counts"]["open"] == 0 and v["counts"]["done_7d"] == 1
    with pytest.raises(ValueError):
        perso.save_task({"title": " "})
    with pytest.raises(ValueError):
        perso.save_task({"title": "x", "quadrant": "Q9"})
    with pytest.raises(KeyError):
        perso.set_task_status(9999, "DONE")


def test_capture_becomes_task(env):
    c = perso.add_capture("Idée : comparer les brokers\nfrais, exécution, API")
    r = perso.process_capture(c["id"], "task", quadrant="Q2")
    v = perso.tasks_view()
    assert v["counts"]["inbox"] == 0
    task = v["quadrants"]["Q2"][0]
    assert task["id"] == r["task_id"] and task["title"] == "Idée : comparer les brokers"
    assert task["notes"] == "frais, exécution, API"


def test_today_items_overdue_and_q1(env):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    perso.save_task({"title": "en retard", "quadrant": "Q3", "due_date": yesterday})
    perso.save_task({"title": "Q1 sans date", "quadrant": "Q1"})
    perso.save_task({"title": "Q2 plus tard", "quadrant": "Q2", "due_date": (date.today() + timedelta(days=5)).isoformat()})
    titles = [t["title"] for t in perso.today_items()]
    assert titles == ["en retard", "Q1 sans date"]


def test_goal_progress_pace_and_checkin(env):
    start = (date.today() - timedelta(days=50)).isoformat()
    due = (date.today() + timedelta(days=50)).isoformat()
    g = perso.save_goal({"title": "Courir 100 km", "start_value": 0, "target_value": "100", "unit": "km",
                         "start_day": start, "due_day": due})["goal"]
    perso.checkin_goal(g["id"], "20,5")
    goal = perso.goals_view()["goals"][0]
    assert goal["current_value"] == 20.5
    assert goal["progress"] == pytest.approx(0.205)
    assert goal["elapsed"] == pytest.approx(0.5)
    assert goal["pace"] < -0.2  # en retard sur le délai
    # Modification partielle : le titre seul change
    perso.save_goal({"id": g["id"], "title": "Courir 120 km"})
    goal = perso.goals_view()["goals"][0]
    assert goal["title"] == "Courir 120 km" and goal["target_value"] == 100
    m = perso.save_goal({"title": "Lancer le site", "metric": "MILESTONE", "horizon": "1M"})["goal"]
    assert m["due_day"] == (date.today() + timedelta(days=30)).isoformat()
    assert perso.progress({**m, "current_value": 1})["progress"] == 1.0


def test_habit_toggle_and_week(env):
    h = perso.save_habit({"name": "Lire 20 min", "target_per_week": 5})
    assert perso.toggle_habit(h["id"])["done"] is True
    hv = perso.goals_view()["habits"][0]
    assert hv["today"] is True and hv["week"] == 1 and hv["days"][-1] == 1
    assert perso.toggle_habit(h["id"])["done"] is False
    with pytest.raises(ValueError):
        perso.save_habit({"name": "Lire 20 min"})


def test_import_hos_idempotent_local_edit_wins(env):
    r = perso.import_hos()
    assert r["ok"] is True
    t = r["tables"]
    assert t["goals"]["inserted"] == 1 and t["tasks"]["inserted"] == 1 and t["habits"]["inserted"] == 1
    assert t["goal_checkins"]["inserted"] == 1 and t["habit_logs"]["inserted"] == 1 and t["captures"]["inserted"] == 1
    v = perso.tasks_view()
    task = v["quadrants"]["Q1"][0]
    assert task["goal_title"] == "10k via propfirms"  # objectif relié par l'identifiant importé
    # Deuxième passage : rien de neuf
    r2 = perso.import_hos()["tables"]
    assert r2["tasks"]["inserted"] == 0 and r2["goal_checkins"]["inserted"] == 0
    # L'app termine la tâche : la ligne non modifiée ici suit
    con = sqlite3.connect(env)
    con.execute("UPDATE tasks SET status = 'DONE', completed_at = '2026-12-04T10:00:00Z' WHERE id = 245")
    con.commit()
    perso.import_hos()
    assert perso.tasks_view()["counts"]["open"] == 0
    # Modifiée ici, puis rouverte dans l'app : la version locale l'emporte
    perso.save_task({"id": task["id"], "title": "Suivi parallèle (local)", "status": "TODO"})
    con.execute("UPDATE tasks SET status = 'TODO', title = 'autre titre' WHERE id = 245")
    con.commit()
    con.close()
    r3 = perso.import_hos()["tables"]["tasks"]
    assert r3["kept_local"] == 1
    assert perso.tasks_view()["quadrants"]["Q1"][0]["title"] == "Suivi parallèle (local)"


def test_import_hos_never_writes_source(env):
    before = env.read_bytes()
    perso.import_hos()
    assert env.read_bytes() == before


def test_api_routes(env):
    c = TestClient(main.app)
    r = c.post("/api/perso/tasks", json={"title": "via API", "quadrant": "Q1"})
    assert r.status_code == 200 and r.json()["task"]["quadrant"] == "Q1"
    assert c.post("/api/perso/tasks", json={"title": ""}).status_code == 400
    assert c.post("/api/perso/tasks/9999/status", json={"status": "DONE"}).status_code == 404
    assert c.get("/api/perso/tasks").json()["counts"]["open"] == 1
    assert c.post("/api/perso/captures", json={"body": "idée"}).json()["ok"] is True
    assert c.get("/api/perso/goals").json()["ok"] is True
