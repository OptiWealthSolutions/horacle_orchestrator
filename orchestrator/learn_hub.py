"""Learning › Apprendre : hub d'apprentissage de n'importe quelle idée, dans `data/orchestrator.db`.

Un sujet part d'une idée (« comprendre la cryptographie post-quantique ») et s'étoffe : pourquoi, plan par étapes,
ressources, questions ouvertes, notes, cartes de révision espacée. Les agents le remplissent par MCP (`learn_*`).
Import facultatif depuis Horacle OS, base en LECTURE SEULE : cartes Anki (un sujet par paquet) et curriculum quant.
"""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from . import store
from .bridges import horacle_os

STATUS = ("IDEE", "EN_COURS", "ACQUIS", "PAUSE")
KINDS = ("resource", "question")
GRADES = ("again", "hard", "good", "easy")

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
    front TEXT NOT NULL,
    back TEXT NOT NULL,
    due TEXT NOT NULL,
    interval_days INTEGER NOT NULL DEFAULT 0,
    ease REAL NOT NULL DEFAULT 2.5,
    reps INTEGER NOT NULL DEFAULT 0,
    lapses INTEGER NOT NULL DEFAULT 0,
    last_review TEXT,
    source_ref TEXT UNIQUE,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_learn_cards_due ON learn_cards(due);
"""


def _con() -> sqlite3.Connection:
    con = store._connect()
    con.executescript(SCHEMA)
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


# ── sujets ───────────────────────────────────────────────────────────────────

def overview() -> dict:
    today = date.today().isoformat()
    with store._LOCK, _con() as con:
        topics = _rows(con, """SELECT t.id, t.title, t.domain, t.status, t.why, t.updated_at,
              (SELECT COUNT(*) FROM learn_steps s WHERE s.topic_id = t.id) AS n_steps,
              (SELECT COUNT(*) FROM learn_steps s WHERE s.topic_id = t.id AND s.done) AS n_steps_done,
              (SELECT COUNT(*) FROM learn_cards c WHERE c.topic_id = t.id) AS n_cards,
              (SELECT COUNT(*) FROM learn_cards c WHERE c.topic_id = t.id AND c.due <= ?) AS n_due,
              (SELECT COUNT(*) FROM learn_items i WHERE i.topic_id = t.id AND i.kind = 'question' AND NOT i.done) AS n_open_q
            FROM learn_topics t ORDER BY CASE t.status WHEN 'EN_COURS' THEN 0 WHEN 'IDEE' THEN 1 WHEN 'PAUSE' THEN 2 ELSE 3 END,
              t.updated_at DESC""", today)
        due = con.execute("SELECT COUNT(*) FROM learn_cards WHERE due <= ?", (today,)).fetchone()[0]
        reviewed = con.execute("SELECT COUNT(*) FROM learn_cards WHERE substr(last_review, 1, 10) = ?", (today,)).fetchone()[0]
    counts = {s: sum(t["status"] == s for t in topics) for s in STATUS}
    return {"ok": True, "today": today, "topics": topics, "counts": counts, "due": due, "reviewed_today": reviewed,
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
        t["cards"] = _rows(con, "SELECT id, front, back, due, interval_days, reps, lapses FROM learn_cards "
                                "WHERE topic_id = ? ORDER BY due, id", topic_id)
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
            vals["done"] = 1 if vals["body"].strip() else 0  # une réponse écrite clôt la question
        if vals:
            sets = ", ".join(f"{k} = ?" for k in vals)
            con.execute(f"UPDATE learn_items SET {sets} WHERE id = ?", (*vals.values(), item_id))
        _touch(con, r["topic_id"])
    return {"ok": True, "id": item_id}


def delete_entry(kind: str, entry_id: int) -> dict:
    """Retire une étape, une ressource, une question ou une carte (pas un sujet entier)."""
    table = {"step": "learn_steps", "item": "learn_items", "card": "learn_cards"}.get(kind)
    if not table:
        raise ValueError("kind : step | item | card")
    with store._LOCK, _con() as con:
        if not con.execute(f"DELETE FROM {table} WHERE id = ?", (entry_id,)).rowcount:
            raise KeyError(entry_id)
    return {"ok": True}


# ── cartes : révision espacée (SM-2 simplifié) ───────────────────────────────

def add_cards(topic_id: int, cards: list[dict]) -> dict:
    today = date.today().isoformat()
    now = store.now_utc()
    n = 0
    with store._LOCK, _con() as con:
        _topic_exists(con, topic_id)
        for c in cards:
            con.execute("INSERT INTO learn_cards(topic_id, front, back, due, created_at) VALUES (?,?,?,?,?)",
                        (topic_id, _text(c.get("front"), "front", 2000), _text(c.get("back"), "back", 5000), today, now))
            n += 1
        _touch(con, topic_id)
    return {"ok": True, "added": n}


def schedule(card: dict, grade: str, today: date | None = None) -> dict:
    """Prochaine échéance d'une carte. again : à revoir aujourd'hui ; hard ×1,2 ; good ×facilité ; easy ×facilité×1,3."""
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
            "due": (today + timedelta(days=ivl)).isoformat()}


def due_cards(topic_id: int | None = None, limit: int = 50) -> dict:
    today = date.today().isoformat()
    sql = """SELECT c.id, c.topic_id, t.title AS topic, c.front, c.back, c.due, c.reps, c.interval_days
             FROM learn_cards c JOIN learn_topics t ON t.id = c.topic_id WHERE c.due <= ?"""
    args: list = [today]
    if topic_id:
        sql += " AND c.topic_id = ?"
        args.append(topic_id)
    sql += " ORDER BY c.due, c.reps, c.id LIMIT ?"
    args.append(max(1, min(500, int(limit))))
    with store._LOCK, _con() as con:
        cards = _rows(con, sql, *args)
        n = con.execute("SELECT COUNT(*) FROM learn_cards WHERE due <= ?" + (" AND topic_id = ?" if topic_id else ""),
                        (today, topic_id) if topic_id else (today,)).fetchone()[0]
    return {"ok": True, "today": today, "n_due": n, "cards": cards}


def review(card_id: int, grade: str) -> dict:
    with store._LOCK, _con() as con:
        r = con.execute("SELECT * FROM learn_cards WHERE id = ?", (card_id,)).fetchone()
        if not r:
            raise KeyError(card_id)
        nxt = schedule(dict(r), grade)
        con.execute("UPDATE learn_cards SET ease = ?, reps = ?, interval_days = ?, lapses = ?, due = ?, last_review = ? "
                    "WHERE id = ?", (nxt["ease"], nxt["reps"], nxt["interval_days"], nxt["lapses"], nxt["due"],
                                     store.now_utc(), card_id))
    return {"ok": True, "id": card_id, **nxt}


def due_count() -> int:
    with store._LOCK, _con() as con:
        return con.execute("SELECT COUNT(*) FROM learn_cards WHERE due <= ?", (date.today().isoformat(),)).fetchone()[0]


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
                "INSERT OR IGNORE INTO learn_cards(topic_id, front, back, due, interval_days, reps, lapses, last_review, "
                "source_ref, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (tid, c["front"], c["back"], due, ivl, c.get("reps") or 0, c.get("lapses") or 0, c.get("last_review"),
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
