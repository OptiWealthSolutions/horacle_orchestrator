"""Learning › Apprendre : sujets, plan, ressources, questions, cartes (révision espacée), import Horacle OS."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from orchestrator import learn_hub, main, store, today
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
      CREATE TABLE anki_cards (id INTEGER PRIMARY KEY, deck TEXT, subject TEXT, front TEXT, back TEXT, stability REAL,
        reps INTEGER, lapses INTEGER, due_date TEXT, last_review TEXT, created_at TEXT);
      CREATE TABLE quant_learning (id TEXT PRIMARY KEY, block_id INTEGER, kind TEXT, title TEXT, detail TEXT,
        is_done INTEGER, sort_order INTEGER);
      INSERT INTO anki_cards VALUES (317, 'Pitching', 'Communication', 'Règle d''or ?', 'Connaître son public', 1.0, 0, 0,
        '2026-11-16', NULL, '2026-11-16T08:00:00Z');
      INSERT INTO quant_learning VALUES ('q1', 1, 'THEORY', 'First principles', '', 1, 1);
    """)
    con.commit()
    con.close()
    monkeypatch.setattr(horacle_os, "DB", hos)
    return hos


def test_topic_from_idea_with_plan_items_and_notes(env):
    t = learn_hub.save_topic({"title": "Cryptographie post-quantique", "why": "comprendre le risque sur RSA",
                              "steps": ["Bases de RSA", {"title": "Algorithme de Shor", "detail": "ordre de grandeur"}]})["topic"]
    assert t["status"] == "IDEE" and [s["title"] for s in t["steps"]] == ["Bases de RSA", "Algorithme de Shor"]
    learn_hub.toggle_step(t["steps"][0]["id"])
    learn_hub.add_item(t["id"], "resource", "NIST PQC", url="https://csrc.nist.gov/projects/post-quantum-cryptography")
    q = learn_hub.add_item(t["id"], "question", "Combien de qubits pour casser RSA-2048 ?")
    learn_hub.update_item(q["id"], {"body": "de l'ordre du million de qubits physiques"})
    learn_hub.save_topic({"id": t["id"], "status": "EN_COURS", "notes": "Shor factorise en temps polynomial."})
    full = learn_hub.topic(t["id"])["topic"]
    assert full["status"] == "EN_COURS" and full["why"] == "comprendre le risque sur RSA"  # modification partielle
    assert full["steps"][0]["done"] == 1 and full["questions"][0]["done"] == 1
    ov = learn_hub.overview()
    assert ov["topics"][0]["n_steps_done"] == 1 and ov["counts"]["EN_COURS"] == 1
    with pytest.raises(ValueError):
        learn_hub.add_item(t["id"], "resource", "x", url="javascript:alert(1)")
    with pytest.raises(KeyError):
        learn_hub.add_step(999, "x")


def test_schedule_sm2():
    c = {"ease": 2.5, "reps": 0, "interval_days": 0, "lapses": 0}
    d0 = date(2026, 12, 4)
    g1 = learn_hub.schedule(c, "good", d0)
    assert g1["interval_days"] == 1 and g1["due"] == "2026-12-05"
    g2 = learn_hub.schedule({**c, **g1}, "good", d0)
    assert g2["interval_days"] == 3
    g3 = learn_hub.schedule({**c, **g2}, "good", d0)
    assert g3["interval_days"] == 8  # 3 × 2,5 arrondi
    again = learn_hub.schedule({**c, **g3}, "again", d0)
    assert again["interval_days"] == 0 and again["due"] == "2026-12-04" and again["lapses"] == 1 and again["ease"] == 2.3
    assert learn_hub.schedule(c, "easy", d0)["interval_days"] == 3
    with pytest.raises(ValueError):
        learn_hub.schedule(c, "parfait", d0)


def test_cards_review_and_today(env):
    t = learn_hub.save_topic({"title": "Kelly"})["topic"]
    learn_hub.add_cards(t["id"], [{"front": "f* pour p=0,6, b=1 ?", "back": "0,2"}, {"front": "Demi-Kelly ?", "back": "f*/2"}])
    due = learn_hub.due_cards()
    assert due["n_due"] == 2
    r = learn_hub.review(due["cards"][0]["id"], "good")
    assert r["due"] == (date.today() + timedelta(days=1)).isoformat()
    assert learn_hub.due_count() == 1
    assert today.learn_items(1)[0]["href"] == "#learning/apprendre"
    assert today.learn_items(0) == []
    with pytest.raises(ValueError):
        learn_hub.add_cards(t["id"], [{"front": "sans verso"}])


def test_import_hos_read_only_and_idempotent(env):
    before = env.read_bytes()
    r = learn_hub.import_hos()
    assert r == {"ok": True, "source": str(env), "topics": 2, "cards": 1, "steps": 1}
    assert learn_hub.import_hos()["cards"] == 0
    assert env.read_bytes() == before
    ov = learn_hub.overview()
    assert {t["title"] for t in ov["topics"]} == {"Pitching", "Curriculum quant"}
    assert ov["due"] == 1


def test_api_routes(env):
    c = TestClient(main.app)
    t = c.post("/api/learn/topics", json={"title": "Volatilité implicite"}).json()["topic"]
    assert c.post(f"/api/learn/topics/{t['id']}/cards", json={"front": "Smile ?", "back": "IV selon le strike"}).json()["added"] == 1
    card = c.get("/api/learn/review").json()["cards"][0]
    assert c.post(f"/api/learn/cards/{card['id']}/review", json={"grade": "bof"}).status_code == 400
    assert c.post(f"/api/learn/cards/{card['id']}/review", json={"grade": "easy"}).json()["interval_days"] == 3
    assert c.delete(f"/api/learn/card/{card['id']}").json()["ok"] is True
    assert c.get("/api/learn/topics/999").status_code == 404
    assert c.post("/api/learn/topics", json={"title": ""}).status_code == 400


def test_fsrs_engine_proactive_queue_timing_and_csv_import(env):
    c = TestClient(main.app)
    t = c.post("/api/learn/topics", json={"title": "EDHEC Econometrics", "domain": "EDHEC"}).json()["topic"]
    csv_body = "ChapterTag;Level;Question;Answer;Note\nCh.1;Concept;Log-return ?;\\(r_t = \\ln(P_t/P_{t-1})\\);Trap check\nCh.2;Preuve;BLUE ?;OLS optimal;A1-A5"
    imp = c.post(f"/api/learn/topics/{t['id']}/import", json={"filename": "eco.csv", "content": csv_body, "due": "2099-01-01"}).json()
    assert imp["added"] == 2

    # 0 due today, but due_only=false returns both cards with FSRS interval previews
    q_due = c.get(f"/api/learn/review?topic_id={t['id']}&due_only=true&engine=fsrs").json()
    assert len(q_due["cards"]) == 0 and q_due["n_total"] == 2
    q_all = c.get(f"/api/learn/review?topic_id={t['id']}&due_only=false&deck=Ch.1&engine=fsrs").json()
    assert len(q_all["cards"]) == 1
    card = q_all["cards"][0]
    assert set(card["previews"]) == {"again", "hard", "good", "easy"}
    assert card["previews"]["hard"]["days"] <= card["previews"]["good"]["days"] < card["previews"]["easy"]["days"]

    # Review with duration_ms + FSRS-6 logs timing metrics
    rev = c.post(f"/api/learn/cards/{card['id']}/review", json={"grade": "good", "duration_ms": 15000, "engine": "fsrs"}).json()
    assert rev["engine"] == "fsrs" and rev["card_state"] == "REVIEW" and rev["stability"] > 0
    ov = c.get("/api/learn").json()
    assert ov["stats"]["avg_sec"] == 15.0 and ov["stats"]["accuracy_pct"] == 100.0
