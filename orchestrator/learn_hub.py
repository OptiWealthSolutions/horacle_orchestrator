"""Learning › Apprendre : moteur Anki FSRS-6 + SM-2, decks, chronométrage et hub d'apprentissage.

Stocke sujets, étapes, ressources, questions et cartes dans `data/orchestrator.db`.
Intègre un moteur FSRS-6 complet (portage d'Horacle OS `FSRS.swift`) avec prévisualisation des
intervalles sur les 4 boutons (`again`, `hard`, `good`, `easy`), file d'étude proactive
(`due_only=False`, filtre par chapitre/tag, erreurs/difficiles, recherche), journalisation de la
durée par carte (`learn_review_logs`), et import CSV / Markdown / APKG / Horacle OS (lecture seule).
"""

from __future__ import annotations

import csv
import io
import math
import re
import sqlite3
import tempfile
import zipfile
from datetime import date, timedelta
from pathlib import Path

from . import store
from .bridges import horacle_os

STATUS = ("IDEE", "EN_COURS", "ACQUIS", "PAUSE")
KINDS = ("resource", "question")
GRADES = ("again", "hard", "good", "easy")
GRADE_NUM = {"again": 1, "hard": 2, "good": 3, "easy": 4}
ENGINES = ("fsrs", "sm2")

# Paramètres par défaut FSRS-6 (w0…w20), identiques à HoracleOS/Core/FSRS.swift
FSRS_W = (
    0.212, 1.2931, 2.3065, 8.2956, 6.4133, 0.8334, 3.0194, 0.001, 1.8722, 0.1666, 0.796,
    1.4835, 0.0614, 0.2629, 1.6483, 0.6014, 1.8729, 0.5425, 0.0912, 0.0658, 0.1542,
)
FSRS_RETENTION = 0.9
_FSRS_DECAY = -FSRS_W[20]
_FSRS_FACTOR = math.pow(0.9, 1.0 / _FSRS_DECAY) - 1.0

SCHEMA = """
CREATE TABLE IF NOT EXISTS learn_topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    domain TEXT NOT NULL DEFAULT '',
    why TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'IDEE',
    notes TEXT NOT NULL DEFAULT '',
    source_ref TEXT UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS learn_steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    done INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    source_ref TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS learn_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    done INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS learn_cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id INTEGER NOT NULL,
    deck TEXT NOT NULL DEFAULT '',
    level TEXT NOT NULL DEFAULT '',
    front TEXT NOT NULL,
    back TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    due TEXT NOT NULL,
    interval_days INTEGER NOT NULL DEFAULT 0,
    ease REAL NOT NULL DEFAULT 2.5,
    reps INTEGER NOT NULL DEFAULT 0,
    lapses INTEGER NOT NULL DEFAULT 0,
    card_state TEXT NOT NULL DEFAULT 'NEW',
    stability REAL NOT NULL DEFAULT 0.0,
    difficulty REAL NOT NULL DEFAULT 5.0,
    last_duration_ms INTEGER,
    last_review TEXT,
    source_ref TEXT UNIQUE,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_learn_cards_due ON learn_cards(due);
CREATE TABLE IF NOT EXISTS learn_review_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    card_id INTEGER NOT NULL,
    topic_id INTEGER NOT NULL,
    grade TEXT NOT NULL,
    duration_ms INTEGER,
    engine TEXT NOT NULL DEFAULT 'fsrs',
    stability_after REAL,
    difficulty_after REAL,
    interval_days INTEGER NOT NULL DEFAULT 0,
    reviewed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_learn_logs_topic ON learn_review_logs(topic_id, reviewed_at);
"""

_CARD_MIGRATIONS = (
    ("deck", "TEXT NOT NULL DEFAULT ''"),
    ("level", "TEXT NOT NULL DEFAULT ''"),
    ("note", "TEXT NOT NULL DEFAULT ''"),
    ("card_state", "TEXT NOT NULL DEFAULT 'NEW'"),
    ("stability", "REAL NOT NULL DEFAULT 0.0"),
    ("difficulty", "REAL NOT NULL DEFAULT 5.0"),
    ("last_duration_ms", "INTEGER"),
)


def _con() -> sqlite3.Connection:
    con = store._connect()
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(learn_cards)").fetchall()}
    for name, ddl in _CARD_MIGRATIONS:
        if name not in cols:
            con.execute(f"ALTER TABLE learn_cards ADD COLUMN {name} {ddl}")
    return con


def _rows(con, sql, *args) -> list[dict]:
    return [dict(r) for r in con.execute(sql, args).fetchall()]


def _text(v, field: str, limit: int = 2000) -> str:
    v = str(v or "").strip()
    if not v:
        raise ValueError(f"{field} requis")
    return v[:limit]


def _topic_exists(con, topic_id: int) -> None:
    if not con.execute("SELECT 1 FROM learn_topics WHERE id = ?", (topic_id,)).fetchone():
        raise KeyError(topic_id)


def _touch(con, topic_id: int) -> None:
    con.execute("UPDATE learn_topics SET updated_at = ? WHERE id = ?", (store.now_utc(), topic_id))


def _timing_stats(con, topic_id: int | None = None) -> dict:
    today = date.today().isoformat()
    where = "WHERE topic_id = ?" if topic_id else ""
    args = (topic_id,) if topic_id else ()
    agg = con.execute(
        f"""SELECT COUNT(*) AS total,
                   AVG(CASE WHEN duration_ms BETWEEN 500 AND 300000 THEN duration_ms END) AS avg_ms,
                   SUM(CASE WHEN substr(reviewed_at, 1, 10) = ? THEN 1 ELSE 0 END) AS today_n,
                   SUM(CASE WHEN grade IN ('good', 'easy') THEN 1 ELSE 0 END) AS pass_n
            FROM learn_review_logs {where}""",
        (today, *args),
    ).fetchone()
    total = int(agg["total"] or 0)
    avg_ms = round(agg["avg_ms"]) if agg["avg_ms"] is not None else None
    today_n = int(agg["today_n"] or 0)
    pass_n = int(agg["pass_n"] or 0)
    due_sql = "SELECT COUNT(*) FROM learn_cards WHERE due <= ?" + (" AND topic_id = ?" if topic_id else "")
    due_n = int(con.execute(due_sql, (today, topic_id) if topic_id else (today,)).fetchone()[0])
    est_ms = avg_ms if avg_ms else 18000
    return {
        "reviews_total": total,
        "reviewed_today": today_n,
        "avg_ms": avg_ms,
        "avg_sec": round(avg_ms / 1000.0, 1) if avg_ms else None,
        "cards_per_min": round(60000.0 / avg_ms, 1) if avg_ms else None,
        "accuracy_pct": round(100.0 * pass_n / total, 1) if total else None,
        "eta_due_min": max(1, round((due_n * est_ms) / 60000.0)) if due_n else 0,
    }


# ── sujets ───────────────────────────────────────────────────────────────────

def overview() -> dict:
    today = date.today().isoformat()
    with store._LOCK, _con() as con:
        topics = _rows(con, """SELECT t.id, t.title, t.domain, t.status, t.why, t.updated_at,
              (SELECT COUNT(*) FROM learn_steps s WHERE s.topic_id = t.id) AS n_steps,
              (SELECT COUNT(*) FROM learn_steps s WHERE s.topic_id = t.id AND s.done) AS n_steps_done,
              (SELECT COUNT(*) FROM learn_cards c WHERE c.topic_id = t.id) AS n_cards,
              (SELECT COUNT(*) FROM learn_cards c WHERE c.topic_id = t.id AND c.due <= ?) AS n_due,
              (SELECT COUNT(*) FROM learn_cards c WHERE c.topic_id = t.id AND (c.lapses > 0 OR c.difficulty >= 6.5)) AS n_hard,
              (SELECT COUNT(*) FROM learn_items i WHERE i.topic_id = t.id AND i.kind = 'question' AND NOT i.done) AS n_open_q,
              (SELECT AVG(CASE WHEN l.duration_ms BETWEEN 500 AND 300000 THEN l.duration_ms END)
               FROM learn_review_logs l WHERE l.topic_id = t.id) AS avg_ms
            FROM learn_topics t ORDER BY CASE t.status WHEN 'EN_COURS' THEN 0 WHEN 'IDEE' THEN 1 WHEN 'PAUSE' THEN 2 ELSE 3 END,
              t.updated_at DESC""", today)
        due = con.execute("SELECT COUNT(*) FROM learn_cards WHERE due <= ?", (today,)).fetchone()[0]
        reviewed = con.execute("SELECT COUNT(*) FROM learn_cards WHERE substr(last_review, 1, 10) = ?", (today,)).fetchone()[0]
        stats = _timing_stats(con)
    for t in topics:
        t["avg_sec"] = round(t["avg_ms"] / 1000.0, 1) if t.get("avg_ms") else None
    counts = {s: sum(t["status"] == s for t in topics) for s in STATUS}
    return {"ok": True, "today": today, "topics": topics, "counts": counts, "due": due,
            "reviewed_today": max(reviewed, stats["reviewed_today"]), "stats": stats,
            "domains": sorted({t["domain"] for t in topics if t["domain"]})}


def topic(topic_id: int) -> dict:
    today = date.today().isoformat()
    with store._LOCK, _con() as con:
        t = _rows(con, "SELECT * FROM learn_topics WHERE id = ?", topic_id)
        if not t:
            raise KeyError(topic_id)
        t = t[0]
        t["steps"] = _rows(con, "SELECT * FROM learn_steps WHERE topic_id = ? ORDER BY sort_order, id", topic_id)
        items = _rows(con, "SELECT * FROM learn_items WHERE topic_id = ? ORDER BY done, created_at", topic_id)
        t["resources"] = [i for i in items if i["kind"] == "resource"]
        t["questions"] = [i for i in items if i["kind"] == "question"]
        t["cards"] = _rows(con, """SELECT id, deck, level, front, back, note, due, interval_days, ease, reps, lapses,
                                          card_state, stability, difficulty, last_duration_ms, last_review
                                   FROM learn_cards WHERE topic_id = ? ORDER BY due, id""", topic_id)
        t["decks"] = _rows(con, """SELECT CASE WHEN deck = '' THEN 'Général' ELSE deck END AS deck,
                                          COUNT(*) AS total,
                                          SUM(CASE WHEN due <= ? THEN 1 ELSE 0 END) AS due
                                   FROM learn_cards WHERE topic_id = ? GROUP BY 1 ORDER BY 1""", today, topic_id)
        t["stats"] = _timing_stats(con, topic_id=topic_id)
    t["n_due"] = sum(c["due"] <= today for c in t["cards"])
    return {"ok": True, "topic": t}


def save_topic(b: dict) -> dict:
    """Crée un sujet (title requis), ou modifie les seuls champs fournis si b.id est donné.
    steps (liste de titres ou de {title, detail}) ajoute des étapes au plan."""
    upd = bool(b.get("id"))
    vals: dict = {}
    if not upd or "title" in b:
        vals["title"] = _text(b.get("title"), "title", 300)
    for k, lim in (("domain", 60), ("why", 2000), ("notes", 50000)):
        if k in b or not upd:
            vals[k] = str(b.get(k) or "")[:lim]
    if "status" in b or not upd:
        st = str(b.get("status") or "IDEE").upper()
        if st not in STATUS:
            raise ValueError(f"status : {' | '.join(STATUS)}")
        vals["status"] = st
    now = store.now_utc()
    with store._LOCK, _con() as con:
        if upd:
            tid = int(b["id"])
            _topic_exists(con, tid)
            if vals:
                sets = ", ".join(f"{k} = ?" for k in vals)
                con.execute(f"UPDATE learn_topics SET {sets}, updated_at = ? WHERE id = ?", (*vals.values(), now, tid))
        else:
            cols = ", ".join(vals)
            tid = con.execute(f"INSERT INTO learn_topics ({cols}, created_at, updated_at) "
                              f"VALUES ({', '.join('?' * len(vals))}, ?, ?)", (*vals.values(), now, now)).lastrowid
        order = con.execute("SELECT COALESCE(MAX(sort_order), 0) FROM learn_steps WHERE topic_id = ?", (tid,)).fetchone()[0]
        for s in b.get("steps") or []:
            s = s if isinstance(s, dict) else {"title": s}
            order += 1
            con.execute("INSERT INTO learn_steps(topic_id, title, detail, sort_order) VALUES (?,?,?,?)",
                        (tid, _text(s.get("title"), "step.title", 300), str(s.get("detail") or "")[:2000], order))
    return topic(tid)


# ── plan, ressources, questions ──────────────────────────────────────────────

def add_step(topic_id: int, title: str, detail: str = "") -> dict:
    with store._LOCK, _con() as con:
        _topic_exists(con, topic_id)
        order = con.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM learn_steps WHERE topic_id = ?",
                            (topic_id,)).fetchone()[0]
        sid = con.execute("INSERT INTO learn_steps(topic_id, title, detail, sort_order) VALUES (?,?,?,?)",
                          (topic_id, _text(title, "title", 300), str(detail or "")[:2000], order)).lastrowid
        _touch(con, topic_id)
    return {"ok": True, "id": sid}


def toggle_step(step_id: int) -> dict:
    with store._LOCK, _con() as con:
        r = con.execute("SELECT topic_id, done FROM learn_steps WHERE id = ?", (step_id,)).fetchone()
        if not r:
            raise KeyError(step_id)
        con.execute("UPDATE learn_steps SET done = ? WHERE id = ?", (0 if r["done"] else 1, step_id))
        _touch(con, r["topic_id"])
    return {"ok": True, "id": step_id, "done": not r["done"]}


def add_item(topic_id: int, kind: str, title: str, url: str = "", body: str = "") -> dict:
    """kind : resource (title, url facultative) ou question (title = la question, body = réponse)."""
    if kind not in KINDS:
        raise ValueError(f"kind : {' | '.join(KINDS)}")
    url = str(url or "").strip()
    if url and not url.lower().startswith(("http://", "https://")):
        raise ValueError("url : http(s) attendu")
    with store._LOCK, _con() as con:
        _topic_exists(con, topic_id)
        iid = con.execute("INSERT INTO learn_items(topic_id, kind, title, url, body, done, created_at) VALUES (?,?,?,?,?,?,?)",
                          (topic_id, kind, _text(title, "title", 1000), url[:2000], str(body or "")[:20000],
                           1 if kind == "question" and str(body or "").strip() else 0, store.now_utc())).lastrowid
        _touch(con, topic_id)
    return {"ok": True, "id": iid}


def update_item(item_id: int, b: dict) -> dict:
    vals = {}
    if "body" in b:
        vals["body"] = str(b.get("body") or "")[:20000]
    if "done" in b:
        vals["done"] = 1 if b.get("done") else 0
    if "title" in b:
        vals["title"] = _text(b.get("title"), "title", 1000)
    with store._LOCK, _con() as con:
        r = con.execute("SELECT topic_id, kind FROM learn_items WHERE id = ?", (item_id,)).fetchone()
        if not r:
            raise KeyError(item_id)
        if r["kind"] == "question" and "body" in vals and "done" not in vals:
            vals["done"] = 1 if vals["body"].strip() else 0
        if vals:
            sets = ", ".join(f"{k} = ?" for k in vals)
            con.execute(f"UPDATE learn_items SET {sets} WHERE id = ?", (*vals.values(), item_id))
        _touch(con, r["topic_id"])
    return {"ok": True, "id": item_id}


def delete_entry(kind: str, entry_id: int) -> dict:
    """Retire une étape, une ressource, une question ou une carte."""
    table = {"step": "learn_steps", "item": "learn_items", "card": "learn_cards"}.get(kind)
    if not table:
        raise ValueError("kind : step | item | card")
    with store._LOCK, _con() as con:
        if not con.execute(f"DELETE FROM {table} WHERE id = ?", (entry_id,)).rowcount:
            raise KeyError(entry_id)
    return {"ok": True}


# ── algorithmes de répétition espacée : FSRS-6 (Horacle OS) & SM-2 ──────────

def _clamp_d(d: float) -> float:
    return min(10.0, max(1.0, d))


def _fsrs_init_s(g: int) -> float:
    return max(0.1, FSRS_W[g - 1])


def _fsrs_init_d(g: int) -> float:
    return _clamp_d(FSRS_W[4] - math.exp(FSRS_W[5] * float(g - 1)) + 1.0)


def _fsrs_next_d(d: float, g: int) -> float:
    delta = -FSRS_W[6] * float(g - 3)
    damped = d + delta * (10.0 - d) / 9.0
    return _clamp_d(FSRS_W[7] * _fsrs_init_d(4) + (1.0 - FSRS_W[7]) * damped)


def _fsrs_retrievability(elapsed_days: float, stability: float) -> float:
    if stability <= 0:
        return 0.0
    return math.pow(1.0 + _FSRS_FACTOR * max(0.0, elapsed_days) / stability, _FSRS_DECAY)


def _fsrs_interval_from_s(stability: float, retention: float = FSRS_RETENTION) -> float:
    return stability / _FSRS_FACTOR * (math.pow(retention, 1.0 / _FSRS_DECAY) - 1.0)


def _interval_label(days: int) -> str:
    if days <= 0:
        return "< 1 j"
    if days < 30:
        return f"{days} j"
    if days < 365:
        return f"{max(1, round(days / 30))} mois"
    return f"{round(days / 365, 1)} an"


def fsrs_preview(card: dict, today: date | None = None, max_interval: int = 36500) -> dict[str, dict]:
    """Précalcule les 4 échéances FSRS-6 (`again`, `hard`, `good`, `easy`), portage d'Horacle OS."""
    today = today or date.today()
    state = str(card.get("card_state") or ("NEW" if (card.get("reps") or 0) == 0 else "REVIEW")).upper()
    stability = float(card.get("stability") or 0.0)
    difficulty = float(card.get("difficulty") or 5.0)
    if state != "NEW" and stability <= 0 and (card.get("interval_days") or 0) > 0:
        stability = float(card["interval_days"])

    elapsed = 0
    if card.get("last_review"):
        try:
            elapsed = max(0, (today - date.fromisoformat(str(card["last_review"])[:10])).days)
        except ValueError:
            elapsed = 0

    is_new = state == "NEW" or stability <= 0.0
    learning = state in ("LEARNING", "RELEARNING")
    raw: dict[int, dict] = {}

    for g in (1, 2, 3, 4):
        if is_new:
            s = _fsrs_init_s(g)
            d = _fsrs_init_d(g)
        else:
            d = _fsrs_next_d(difficulty, g)
            if elapsed == 0:
                inc = math.exp(FSRS_W[17] * (float(g) - 3.0 + FSRS_W[18])) * math.pow(stability, -FSRS_W[19])
                if g >= 3:
                    inc = max(inc, 1.0)
                s = stability * inc
            else:
                r = _fsrs_retrievability(float(elapsed), stability)
                if g == 1:
                    sf = FSRS_W[11] * math.pow(d, -FSRS_W[12]) * (math.pow(stability + 1.0, FSRS_W[13]) - 1.0) * math.exp(FSRS_W[14] * (1.0 - r))
                    s = min(sf, stability / math.exp(FSRS_W[17] * FSRS_W[18]))
                else:
                    hard_m = FSRS_W[15] if g == 2 else 1.0
                    easy_m = FSRS_W[16] if g == 4 else 1.0
                    s = stability * (1.0 + math.exp(FSRS_W[8]) * (11.0 - d) * math.pow(stability, -FSRS_W[9]) * (math.exp(FSRS_W[10] * (1.0 - r)) - 1.0) * hard_m * easy_m)
        s = max(0.1, s)

        if g == 1:
            nxt_state = "LEARNING" if (is_new or state == "LEARNING") else "RELEARNING"
            ivl = 0
        elif g == 2 and (is_new or learning):
            nxt_state = "LEARNING" if is_new else state
            ivl = 1
        else:
            nxt_state = "REVIEW"
            ivl = min(max_interval, max(1, round(_fsrs_interval_from_s(s))))

        raw[g] = {"stability": round(s, 4), "difficulty": round(d, 4), "card_state": nxt_state, "interval_days": ivl}

    # Garantie d'ordre Anki : hard <= good < easy
    hard, good, easy = raw[2], raw[3], raw[4]
    if hard["card_state"] == "REVIEW":
        hard["interval_days"] = min(hard["interval_days"], good["interval_days"])
    good["interval_days"] = min(max_interval, max(good["interval_days"], hard["interval_days"] + (1 if hard["card_state"] == "REVIEW" else 0)))
    easy["interval_days"] = min(max_interval, max(easy["interval_days"], good["interval_days"] + 1))

    out: dict[str, dict] = {}
    for grade, g in GRADE_NUM.items():
        r = raw[g]
        r["due"] = (today + timedelta(days=r["interval_days"])).isoformat()
        r["label"] = _interval_label(r["interval_days"])
        out[grade] = r
    return out


def fsrs_schedule(card: dict, grade: str, today: date | None = None) -> dict:
    if grade not in GRADES:
        raise ValueError(f"grade : {' | '.join(GRADES)}")
    today = today or date.today()
    chosen = fsrs_preview(card, today=today)[grade]
    reps = int(card.get("reps") or 0)
    lapses = int(card.get("lapses") or 0)
    ease = float(card.get("ease") or 2.5)
    if grade == "again":
        reps, lapses = 0, lapses + 1
    else:
        reps += 1
    return {
        "ease": round(ease, 3),
        "reps": reps,
        "lapses": lapses,
        "interval_days": chosen["interval_days"],
        "due": chosen["due"],
        "card_state": chosen["card_state"],
        "stability": chosen["stability"],
        "difficulty": chosen["difficulty"],
        "label": chosen["label"],
    }


def schedule(card: dict, grade: str, today: date | None = None) -> dict:
    """SM-2 simplifié (conservé compatible) : again 0j ; hard ×1,2 ; good ×ease ; easy ×ease×1,3."""
    if grade not in GRADES:
        raise ValueError(f"grade : {' | '.join(GRADES)}")
    today = today or date.today()
    ease, reps, ivl, lapses = card["ease"], card["reps"], card["interval_days"], card["lapses"]
    if grade == "again":
        reps, ivl, lapses, ease = 0, 0, lapses + 1, max(1.3, ease - 0.2)
    elif grade == "hard":
        reps, ivl, ease = reps + 1, max(1, round(ivl * 1.2)), max(1.3, ease - 0.15)
    elif grade == "good":
        ivl = 1 if reps == 0 else 3 if reps == 1 else max(ivl + 1, round(ivl * ease))
        reps += 1
    else:
        ivl = 3 if reps == 0 else max(ivl + 1, round(ivl * ease * 1.3))
        reps, ease = reps + 1, ease + 0.15
    return {"ease": round(ease, 3), "reps": reps, "interval_days": ivl, "lapses": lapses,
            "due": (today + timedelta(days=ivl)).isoformat(),
            "card_state": "LEARNING" if grade == "again" else "REVIEW",
            "stability": float(ivl), "difficulty": round(max(1.0, min(10.0, 10.0 - ease * 2.0)), 2),
            "label": _interval_label(ivl)}


# ── file de révision, ajout, notation & import ───────────────────────────────

def add_cards(topic_id: int, cards: list[dict], default_due: str | None = None) -> dict:
    due = default_due or date.today().isoformat()
    now = store.now_utc()
    n = 0
    with store._LOCK, _con() as con:
        _topic_exists(con, topic_id)
        for c in cards:
            con.execute(
                """INSERT INTO learn_cards(topic_id, deck, level, front, back, note, due, created_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    topic_id,
                    str(c.get("deck") or "")[:160],
                    str(c.get("level") or "")[:60],
                    _text(c.get("front"), "front", 4000),
                    _text(c.get("back"), "back", 10000),
                    str(c.get("note") or "")[:2000],
                    str(c.get("due") or due)[:10],
                    now,
                ),
            )
            n += 1
        _touch(con, topic_id)
    return {"ok": True, "added": n}


def due_cards(
    topic_id: int | None = None,
    limit: int = 50,
    deck: str | None = None,
    due_only: bool = True,
    errors_only: bool = False,
    search: str = "",
    engine: str = "fsrs",
) -> dict:
    today_d = date.today()
    today = today_d.isoformat()
    eng = engine if engine in ENGINES else "fsrs"

    sql = """SELECT c.id, c.topic_id, t.title AS topic, c.deck, c.level, c.front, c.back, c.note,
                    c.due, c.ease, c.reps, c.lapses, c.interval_days, c.card_state, c.stability,
                    c.difficulty, c.last_review, c.last_duration_ms
             FROM learn_cards c JOIN learn_topics t ON t.id = c.topic_id WHERE 1=1"""
    args: list = []
    if due_only:
        sql += " AND c.due <= ?"
        args.append(today)
    if topic_id:
        sql += " AND c.topic_id = ?"
        args.append(topic_id)
    if deck and deck != "ALL":
        if deck == "Général":
            sql += " AND (c.deck = '' OR c.deck = ?)"
        else:
            sql += " AND c.deck = ?"
        args.append(deck)
    if errors_only:
        sql += " AND (c.lapses > 0 OR c.card_state = 'RELEARNING' OR c.difficulty >= 6.5)"
    q = (search or "").strip()
    if q:
        like = f"%{q}%"
        sql += " AND (c.front LIKE ? OR c.back LIKE ? OR c.deck LIKE ? OR c.note LIKE ?)"
        args.extend([like, like, like, like])

    sql += " ORDER BY CASE WHEN c.due <= ? THEN 0 ELSE 1 END, c.due, c.reps, c.id LIMIT ?"
    args.extend([today, max(1, min(500, int(limit)))])

    with store._LOCK, _con() as con:
        cards = _rows(con, sql, *args)
        n_due_sql = "SELECT COUNT(*) FROM learn_cards WHERE due <= ?" + (" AND topic_id = ?" if topic_id else "")
        n_due = con.execute(n_due_sql, (today, topic_id) if topic_id else (today,)).fetchone()[0]
        n_tot_sql = "SELECT COUNT(*) FROM learn_cards" + (" WHERE topic_id = ?" if topic_id else "")
        n_total = con.execute(n_tot_sql, (topic_id,) if topic_id else ()).fetchone()[0]
        decks_sql = """SELECT CASE WHEN deck = '' THEN 'Général' ELSE deck END AS deck,
                              COUNT(*) AS total,
                              SUM(CASE WHEN due <= ? THEN 1 ELSE 0 END) AS due
                       FROM learn_cards""" + (" WHERE topic_id = ?" if topic_id else "") + " GROUP BY 1 ORDER BY 1"
        decks = _rows(con, decks_sql, *( (today, topic_id) if topic_id else (today,) ))
        stats = _timing_stats(con, topic_id=topic_id)

    for c in cards:
        if eng == "fsrs":
            prev = fsrs_preview(c, today=today_d)
        else:
            prev = {g: schedule(c, g, today=today_d) for g in GRADES}
        c["previews"] = {g: {"days": prev[g]["interval_days"], "label": prev[g]["label"], "due": prev[g]["due"]} for g in GRADES}

    return {"ok": True, "today": today, "engine": eng, "due_only": due_only,
            "n_due": n_due, "n_total": n_total, "cards": cards, "decks": decks, "stats": stats}


def review(card_id: int, grade: str, duration_ms: int | None = None, engine: str = "sm2") -> dict:
    if grade not in GRADES:
        raise ValueError(f"grade : {' | '.join(GRADES)}")
    eng = engine if engine in ENGINES else "sm2"
    dur = None
    if duration_ms is not None:
        try:
            dur = max(200, min(600000, int(duration_ms)))
        except (TypeError, ValueError):
            dur = None

    now = store.now_utc()
    with store._LOCK, _con() as con:
        r = con.execute("SELECT * FROM learn_cards WHERE id = ?", (card_id,)).fetchone()
        if not r:
            raise KeyError(card_id)
        card = dict(r)
        nxt = fsrs_schedule(card, grade) if eng == "fsrs" else schedule(card, grade)
        con.execute(
            """UPDATE learn_cards
               SET ease = ?, reps = ?, interval_days = ?, lapses = ?, due = ?,
                   card_state = ?, stability = ?, difficulty = ?,
                   last_duration_ms = COALESCE(?, last_duration_ms), last_review = ?
               WHERE id = ?""",
            (nxt["ease"], nxt["reps"], nxt["interval_days"], nxt["lapses"], nxt["due"],
             nxt["card_state"], nxt["stability"], nxt["difficulty"], dur, now, card_id),
        )
        con.execute(
            """INSERT INTO learn_review_logs(card_id, topic_id, grade, duration_ms, engine,
                                             stability_after, difficulty_after, interval_days, reviewed_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (card_id, card["topic_id"], grade, dur, eng, nxt["stability"], nxt["difficulty"], nxt["interval_days"], now),
        )
    return {"ok": True, "id": card_id, "engine": eng, **nxt}


def due_count() -> int:
    with store._LOCK, _con() as con:
        return con.execute("SELECT COUNT(*) FROM learn_cards WHERE due <= ?", (date.today().isoformat(),)).fetchone()[0]


def _parse_csv_cards(text: str, default_deck: str = "") -> list[dict]:
    """Lit un CSV Anki (`ChapterTag;Level;Question;Answer;Note` ou `Front,Back`)."""
    text = text.lstrip("\ufeff")
    first_line = text.splitlines()[0] if text.splitlines() else ""
    delim = ";" if first_line.count(";") >= first_line.count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    rows = [r for r in reader if any((c or "").strip() for c in r)]
    if not rows:
        return []

    hdr = [c.strip().lower() for c in rows[0]]
    has_hdr = any(k in hdr for k in ("question", "front", "recto", "answer", "back", "verso"))
    data_rows = rows[1:] if has_hdr else rows
    cards: list[dict] = []

    def col(name_opts: tuple[str, ...], fallback_idx: int | None = None) -> int | None:
        if has_hdr:
            for opt in name_opts:
                if opt in hdr:
                    return hdr.index(opt)
        return fallback_idx

    i_deck = col(("chaptertag", "deck", "chapitre", "tag"))
    i_lvl = col(("level", "niveau", "type"))
    i_front = col(("question", "front", "recto"), 0 if not has_hdr else None)
    i_back = col(("answer", "back", "verso"), 1 if not has_hdr else None)
    i_note = col(("note", "notes", "remarque"))
    if i_front is None or i_back is None:
        raise ValueError("colonnes Question/Front et Answer/Back introuvables dans le CSV")

    for r in data_rows:
        front = (r[i_front] if i_front < len(r) else "").strip()
        back = (r[i_back] if i_back < len(r) else "").strip()
        if not front or not back:
            continue
        cards.append({
            "deck": (r[i_deck].strip() if i_deck is not None and i_deck < len(r) else "") or default_deck,
            "level": r[i_lvl].strip() if i_lvl is not None and i_lvl < len(r) else "",
            "front": front,
            "back": back,
            "note": r[i_note].strip() if i_note is not None and i_note < len(r) else "",
        })
    return cards


def _parse_md_cards(text: str, default_deck: str = "") -> list[dict]:
    """Extrait des cartes depuis Markdown (`Q :: R` ou `**Terme** : Définition`)."""
    cards: list[dict] = []
    cur_deck = default_deck
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("#"):
            cur_deck = s.lstrip("# ").strip()[:120] or default_deck
            continue
        if "::" in s:
            f, b = s.split("::", 1)
            f, b = f.lstrip("-* ").strip(), b.strip()
            if f and b:
                cards.append({"deck": cur_deck, "level": "", "front": f, "back": b, "note": ""})
            continue
        m = re.match(r"^[-*]?\s*\*\*([^*]{3,140})\*\*\s*[:—-]\s*(.+)$", s)
        if m:
            cards.append({"deck": cur_deck, "level": "", "front": m.group(1).strip(), "back": m.group(2).strip(), "note": ""})
    return cards


def import_text(topic_id: int, content: str, filename: str = "import.csv", default_due: str | None = None) -> dict:
    """Importe du CSV, Markdown ou APKG-like dans un sujet existant."""
    ext = Path(filename).suffix.lower()
    stem = Path(filename).stem
    cards = _parse_md_cards(content, stem) if ext in (".md", ".markdown", ".txt") else _parse_csv_cards(content, stem)
    if not cards:
        raise ValueError("aucune carte valide détectée dans ce fichier")
    res = add_cards(topic_id, cards, default_due=default_due)
    return {"ok": True, "topic_id": topic_id, **res}


def import_apkg(topic_id: int, path: Path, default_due: str | None = None) -> dict:
    """Importe un paquet Anki `.apkg` (zip contenant collection.anki2 / anki21) sans toucher au fichier source."""
    if not path.exists():
        raise ValueError(f"fichier introuvable : {path}")
    cards: list[dict] = []
    with zipfile.ZipFile(path, "r") as zf:
        db_name = next((n for n in ("collection.anki21", "collection.anki2") if n in zf.namelist()), None)
        if not db_name:
            raise ValueError(".apkg invalide : collection.anki2 absente")
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            tmp.write(zf.read(db_name))
            tmp.flush()
            con = sqlite3.connect(f"file:{tmp.name}?mode=ro", uri=True)
            try:
                for row in con.execute("SELECT flds, tags FROM notes").fetchall():
                    parts = str(row[0] or "").split("\x1f")
                    if len(parts) < 2:
                        continue
                    front = parts[0].strip()
                    back = parts[1].strip()
                    note = parts[2].strip() if len(parts) > 2 else ""
                    deck = (str(row[1] or "").strip() or path.stem)[:120]
                    if front and back:
                        cards.append({"deck": deck, "level": "", "front": front, "back": back, "note": note})
            finally:
                con.close()
    res = add_cards(topic_id, cards, default_due=default_due)
    return {"ok": True, "topic_id": topic_id, **res}


# ── import Horacle OS (lecture seule) ────────────────────────────────────────

def import_hos() -> dict:
    """Paquets Anki → un sujet chacun, cartes avec leur échéance ; curriculum quant → un sujet et son plan."""
    db = horacle_os.DB
    if not db.exists():
        return {"ok": False, "error": f"base Horacle OS absente : {db}"}
    hos = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=3)
    hos.row_factory = sqlite3.Row
    try:
        def q(sql):
            try:
                return [dict(r) for r in hos.execute(sql).fetchall()]
            except sqlite3.OperationalError:
                return []
        anki = q("SELECT * FROM anki_cards ORDER BY deck, id")
        quant = q("SELECT * FROM quant_learning ORDER BY block_id, sort_order")
    finally:
        hos.close()
    now = store.now_utc()
    out = {"topics": 0, "cards": 0, "steps": 0}

    def topic_for(con, ref, title, domain, why):
        r = con.execute("SELECT id FROM learn_topics WHERE source_ref = ?", (ref,)).fetchone()
        if r:
            return r[0]
        out["topics"] += 1
        return con.execute("INSERT INTO learn_topics(title, domain, why, status, source_ref, created_at, updated_at) "
                           "VALUES (?,?,?,?,?,?,?)", (title, domain, why, "EN_COURS", ref, now, now)).lastrowid

    with store._LOCK, _con() as con:
        for c in anki:
            tid = topic_for(con, f"hos:anki_deck:{c['deck']}", c["deck"], c.get("subject") or "",
                            "Paquet de cartes importé de Horacle OS.")
            due = str(c.get("due_date") or date.today().isoformat())[:10]
            ivl = max(0, round(c.get("stability") or 0)) if c.get("reps") else 0
            out["cards"] += con.execute(
                """INSERT OR IGNORE INTO learn_cards
                   (topic_id, deck, front, back, due, interval_days, reps, lapses, card_state, stability,
                    difficulty, last_review, source_ref, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (tid, c.get("deck") or "", c["front"], c["back"], due, ivl, c.get("reps") or 0,
                 c.get("lapses") or 0, str(c.get("card_state") or "NEW"), float(c.get("stability") or 0.0),
                 float(c.get("difficulty") or 5.0), c.get("last_review"),
                 f"hos:anki_cards:{c['id']}", c.get("created_at") or now)).rowcount
        if quant:
            tid = topic_for(con, "hos:quant_learning", "Curriculum quant", "Quant",
                            "Curriculum importé de Horacle OS : théorie, mini-projets, drills et livrables par bloc.")
            for i, s in enumerate(quant):
                out["steps"] += con.execute(
                    "INSERT OR IGNORE INTO learn_steps(topic_id, title, detail, done, sort_order, source_ref) VALUES (?,?,?,?,?,?)",
                    (tid, f"Bloc {s['block_id']} · {s['title']}", f"{s.get('kind') or ''} {s.get('detail') or ''}".strip(),
                     1 if s.get("is_done") else 0, i + 1, f"hos:quant_learning:{s['id']}")).rowcount
    return {"ok": True, "source": str(db), **out}
