"""Perso : objectifs, habitudes, tâches (matrice d'Eisenhower) et capture, dans `data/orchestrator.db`.

Réplique propre de Horacle OS, pour tout avoir sur une seule plate-forme. La base de l'app reste en LECTURE SEULE
(`mode=ro`, règle 6) : `import_hos()` recopie ses lignes (source_ref « hos:<table>:<id> ») et peut être relancée.
Une ligne importée que l'on n'a pas touchée ici suit l'app ; une ligne modifiée ici garde la version locale.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta

from . import store
from .bridges import horacle_os

HORIZONS = ("1W", "1M", "3M", "1Y", "3Y")
METRICS = ("NUMERIC", "LEVEL", "MILESTONE")
GOAL_STATUS = ("ACTIVE", "DONE", "ARCHIVED")
QUADRANTS = {"Q1": "Urgent et important", "Q2": "Important, pas urgent", "Q3": "Urgent, pas important",
             "Q4": "Ni urgent ni important"}
TASK_STATUS = ("TODO", "IN_PROGRESS", "DONE", "ARCHIVED")
CAPTURE_STATUS = ("INBOX", "DONE", "ARCHIVED")

SCHEMA = """
CREATE TABLE IF NOT EXISTS perso_goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id INTEGER,
    title TEXT NOT NULL,
    domain TEXT NOT NULL DEFAULT 'PERSO',
    horizon TEXT NOT NULL DEFAULT '3M',
    metric TEXT NOT NULL DEFAULT 'NUMERIC',
    start_value REAL NOT NULL DEFAULT 0,
    target_value REAL NOT NULL DEFAULT 1,
    current_value REAL NOT NULL DEFAULT 0,
    unit TEXT NOT NULL DEFAULT '',
    start_day TEXT NOT NULL,
    due_day TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    source_ref TEXT UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    imported_at TEXT,
    local_edit INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS perso_goal_checkins (
    goal_id INTEGER NOT NULL,
    day TEXT NOT NULL,
    value REAL NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (goal_id, day)
);
CREATE TABLE IF NOT EXISTS perso_habits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    pillar TEXT NOT NULL DEFAULT 'PERSO',
    target_per_week INTEGER NOT NULL DEFAULT 7,
    active INTEGER NOT NULL DEFAULT 1,
    sort_order INTEGER NOT NULL DEFAULT 0,
    source_ref TEXT UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT,
    imported_at TEXT,
    local_edit INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS perso_habit_logs (
    habit_id INTEGER NOT NULL,
    day TEXT NOT NULL,
    PRIMARY KEY (habit_id, day)
);
CREATE TABLE IF NOT EXISTS perso_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    quadrant TEXT NOT NULL DEFAULT 'Q2',
    context TEXT NOT NULL DEFAULT 'GENERAL',
    status TEXT NOT NULL DEFAULT 'TODO',
    estimated_min INTEGER NOT NULL DEFAULT 30,
    due_date TEXT,
    goal_id INTEGER,
    source_ref TEXT UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT,
    imported_at TEXT,
    local_edit INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_perso_tasks ON perso_tasks(status, quadrant, due_date);
CREATE TABLE IF NOT EXISTS perso_captures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    body TEXT NOT NULL,
    context TEXT NOT NULL DEFAULT 'GENERAL',
    status TEXT NOT NULL DEFAULT 'INBOX',
    task_id INTEGER,
    source_ref TEXT UNIQUE,
    created_at TEXT NOT NULL,
    processed_at TEXT,
    updated_at TEXT,
    imported_at TEXT,
    local_edit INTEGER NOT NULL DEFAULT 0
);
"""

_TASK_MIGRATIONS = (
    ("agenda_event_id", "INTEGER"),
)


def _con() -> sqlite3.Connection:
    con = store._connect()
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(perso_tasks)").fetchall()}
    for name, ddl in _TASK_MIGRATIONS:
        if name not in cols:
            con.execute(f"ALTER TABLE perso_tasks ADD COLUMN {name} {ddl}")
    con.execute("CREATE INDEX IF NOT EXISTS ix_perso_tasks_agenda ON perso_tasks(agenda_event_id)")
    return con


def _sync_linked_agenda(con: sqlite3.Connection, task_id: int, status: str, now: str) -> None:
    """Répercute le statut DONE/TODO d'une tâche vers son événement d'agenda lié."""
    row = con.execute("SELECT agenda_event_id FROM perso_tasks WHERE id = ?", (task_id,)).fetchone()
    if not row or not row["agenda_event_id"]:
        return
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='agenda_events'").fetchone():
        return
    ev_id = int(row["agenda_event_id"])
    ev = con.execute("SELECT status, recurrence_type FROM agenda_events WHERE id = ?", (ev_id,)).fetchone()
    if not ev:
        return
    new_ev_status = "DONE" if status == "DONE" else "PLANNED"
    if ev["recurrence_type"] == "NONE" and ev["status"] != new_ev_status:
        con.execute("UPDATE agenda_events SET status = ?, updated_at = ? WHERE id = ?", (new_ev_status, now, ev_id))
    from . import agenda
    agenda._refresh_subject_goals(con, now)


def _rows(con, sql, *args) -> list[dict]:
    return [dict(r) for r in con.execute(sql, args).fetchall()]


def _day(v, field: str, required: bool = False) -> str | None:
    if v in (None, ""):
        if required:
            raise ValueError(f"{field} : date AAAA-MM-JJ attendue")
        return None
    try:
        return date.fromisoformat(str(v)[:10]).isoformat()
    except ValueError as exc:
        raise ValueError(f"{field} : date AAAA-MM-JJ attendue") from exc


def _pick(v, allowed, field: str, default=None) -> str:
    v = (str(v).upper() if v not in (None, "") else default)
    if v not in allowed:
        raise ValueError(f"{field} : {' | '.join(allowed)}")
    return v


def _text(v, field: str, limit: int = 2000) -> str:
    v = str(v or "").strip()
    if not v:
        raise ValueError(f"{field} requis")
    return v[:limit]


# ── objectifs ────────────────────────────────────────────────────────────────

def progress(g: dict, today: date | None = None) -> dict:
    """Avancement (0..1) et retard : avancement moins la part du délai écoulée (négatif = en retard)."""
    today = today or date.today()
    s, t, c = g["start_value"], g["target_value"], g["current_value"]
    if g["metric"] == "MILESTONE":
        p = 1.0 if c >= t else 0.0
    else:
        p = (c - s) / (t - s) if t != s else (1.0 if c >= t else 0.0)
    p = max(0.0, min(1.0, p))
    try:
        d0, d1 = date.fromisoformat(g["start_day"]), date.fromisoformat(g["due_day"])
        elapsed = max(0.0, min(1.0, (today - d0).days / max(1, (d1 - d0).days)))
        days_left = (d1 - today).days
    except (TypeError, ValueError):
        elapsed, days_left = None, None
    return {"progress": round(p, 3), "elapsed": None if elapsed is None else round(elapsed, 3),
            "pace": None if elapsed is None or g["status"] != "ACTIVE" else round(p - elapsed, 3),
            "days_left": days_left}


def _week_days(today: date) -> list[str]:
    monday = today - timedelta(days=today.weekday())
    return [(monday + timedelta(days=i)).isoformat() for i in range(7)]


def goals_view() -> dict:
    today = date.today()
    since = (today - timedelta(days=27)).isoformat()
    week = _week_days(today)
    with store._LOCK, _con() as con:
        goals = _rows(con, "SELECT * FROM perso_goals WHERE status != 'ARCHIVED' ORDER BY status, due_day")
        checks = _rows(con, "SELECT goal_id, day, value, note FROM perso_goal_checkins ORDER BY day")
        habits = _rows(con, "SELECT * FROM perso_habits WHERE active = 1 ORDER BY sort_order, name")
        logs = _rows(con, "SELECT habit_id, day FROM perso_habit_logs WHERE day >= ?", min(since, week[0]))
        tasks = _rows(con, """SELECT goal_id, COUNT(*) AS n, SUM(status = 'DONE') AS done FROM perso_tasks
                              WHERE goal_id IS NOT NULL AND status != 'ARCHIVED' GROUP BY goal_id""")
        n_archived = con.execute("SELECT COUNT(*) FROM perso_goals WHERE status = 'ARCHIVED'").fetchone()[0]
    by_goal: dict[int, list] = {}
    for c in checks:
        by_goal.setdefault(c["goal_id"], []).append({"day": c["day"], "value": c["value"], "note": c["note"]})
    tk = {t["goal_id"]: {"n": t["n"], "done": t["done"] or 0} for t in tasks}
    for g in goals:
        g.update(progress(g, today))
        g["checkins"] = by_goal.get(g["id"], [])[-30:]
        g["tasks"] = tk.get(g["id"], {"n": 0, "done": 0})
    days28 = [(today - timedelta(days=i)).isoformat() for i in range(27, -1, -1)]
    done: dict[int, set] = {}
    for x in logs:
        done.setdefault(x["habit_id"], set()).add(x["day"])
    for h in habits:
        d = done.get(h["id"], set())
        h["days"] = [1 if k in d else 0 for k in days28]
        h["week"] = sum(1 for k in week if k in d)
        h["today"] = today.isoformat() in d
        h["rate_28"] = round(sum(h["days"]) / max(1, min(28, h["target_per_week"] * 4)), 3)
    return {"ok": True, "today": today.isoformat(), "days": days28, "week": week, "goals": goals, "habits": habits,
            "n_archived": n_archived, "horizons": HORIZONS, "metrics": METRICS}


def _num(b: dict, k: str, default: float) -> float:
    v = b.get(k)
    if v in (None, ""):
        return default
    try:
        return float(str(v).replace(",", ".").replace(" ", ""))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{k} : nombre attendu") from exc


def save_goal(b: dict) -> dict:
    """Crée un objectif, ou modifie les seuls champs fournis si b.id est donné."""
    upd = bool(b.get("id"))
    has = (lambda *ks: not upd or any(k in b for k in ks))
    vals: dict = {}
    if has("title"):
        vals["title"] = _text(b.get("title"), "title", 300)
    if has("domain"):
        vals["domain"] = str(b.get("domain") or "PERSO").upper()[:40]
    if has("horizon"):
        vals["horizon"] = _pick(b.get("horizon"), HORIZONS, "horizon", "3M")
    if has("metric"):
        vals["metric"] = _pick(b.get("metric"), METRICS, "metric", "NUMERIC")
    if has("start_value"):
        vals["start_value"] = _num(b, "start_value", 0.0)
    if has("target_value"):
        vals["target_value"] = _num(b, "target_value", 1.0)
    if not upd or "current_value" in b:
        vals["current_value"] = _num(b, "current_value", vals.get("start_value", 0.0))
    if has("unit"):
        vals["unit"] = str(b.get("unit") or "")[:20]
    if has("start_day"):
        vals["start_day"] = _day(b.get("start_day"), "start_day") or date.today().isoformat()
    if has("due_day", "horizon"):
        due = _day(b.get("due_day"), "due_day")
        if not due and not upd:
            span = {"1W": 7, "1M": 30, "3M": 91, "1Y": 365, "3Y": 1095}[vals["horizon"]]
            due = (date.fromisoformat(vals["start_day"]) + timedelta(days=span)).isoformat()
        if due:
            vals["due_day"] = due
    if has("parent_id"):
        vals["parent_id"] = int(b["parent_id"]) if b.get("parent_id") else None
    now = store.now_utc()
    with store._LOCK, _con() as con:
        if upd:
            gid = int(b["id"])
            if not con.execute("SELECT 1 FROM perso_goals WHERE id = ?", (gid,)).fetchone():
                raise KeyError(gid)
            if vals:
                sets = ", ".join(f"{k} = ?" for k in vals)
                con.execute(f"UPDATE perso_goals SET {sets}, updated_at = ?, local_edit = 1 WHERE id = ?", (*vals.values(), now, gid))
        else:
            cols = ", ".join(vals)
            gid = con.execute(f"INSERT INTO perso_goals ({cols}, status, created_at, updated_at) "
                              f"VALUES ({', '.join('?' * len(vals))}, 'ACTIVE', ?, ?)", (*vals.values(), now, now)).lastrowid
        return {"ok": True, "goal": _rows(con, "SELECT * FROM perso_goals WHERE id = ?", gid)[0]}


def checkin_goal(goal_id: int, value, day=None, note: str = "") -> dict:
    if value in (None, ""):
        raise ValueError("value : nombre attendu")
    value = _num({"value": value}, "value", 0.0)
    day = _day(day, "day") or date.today().isoformat()
    with store._LOCK, _con() as con:
        if not con.execute("SELECT 1 FROM perso_goals WHERE id = ?", (goal_id,)).fetchone():
            raise KeyError(goal_id)
        con.execute("INSERT OR REPLACE INTO perso_goal_checkins(goal_id, day, value, note) VALUES (?,?,?,?)",
                    (goal_id, day, value, str(note or "")[:500]))
        last = con.execute("SELECT value FROM perso_goal_checkins WHERE goal_id = ? ORDER BY day DESC LIMIT 1",
                           (goal_id,)).fetchone()[0]
        con.execute("UPDATE perso_goals SET current_value = ?, updated_at = ?, local_edit = 1 WHERE id = ?",
                    (last, store.now_utc(), goal_id))
    return {"ok": True, "goal_id": goal_id, "day": day, "value": value}


def set_goal_status(goal_id: int, status: str) -> dict:
    status = _pick(status, GOAL_STATUS, "status")
    with store._LOCK, _con() as con:
        if not con.execute("UPDATE perso_goals SET status = ?, updated_at = ?, local_edit = 1 WHERE id = ?",
                           (status, store.now_utc(), goal_id)).rowcount:
            raise KeyError(goal_id)
    return {"ok": True, "id": goal_id, "status": status}


# ── habitudes ────────────────────────────────────────────────────────────────

def save_habit(b: dict) -> dict:
    name = _text(b.get("name"), "name", 200)
    try:
        target = max(1, min(7, int(b.get("target_per_week") or 7)))
    except (TypeError, ValueError) as exc:
        raise ValueError("target_per_week : entier 1..7") from exc
    pillar = str(b.get("pillar") or "PERSO").upper()[:40]
    with store._LOCK, _con() as con:
        try:
            if b.get("id"):
                if not con.execute("UPDATE perso_habits SET name = ?, pillar = ?, target_per_week = ?, active = ?, updated_at = ?, local_edit = 1 "
                                   "WHERE id = ?", (name, pillar, target, int(b.get("active", 1)), store.now_utc(), int(b["id"]))).rowcount:
                    raise KeyError(b["id"])
                hid = int(b["id"])
            else:
                order = con.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM perso_habits").fetchone()[0]
                hid = con.execute("INSERT INTO perso_habits(name, pillar, target_per_week, sort_order, created_at) "
                                  "VALUES (?,?,?,?,?)", (name, pillar, target, order, store.now_utc())).lastrowid
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"habitude déjà présente : {name}") from exc
    return {"ok": True, "id": hid}


def toggle_habit(habit_id: int, day=None) -> dict:
    day = _day(day, "day") or date.today().isoformat()
    with store._LOCK, _con() as con:
        if not con.execute("SELECT 1 FROM perso_habits WHERE id = ?", (habit_id,)).fetchone():
            raise KeyError(habit_id)
        if con.execute("DELETE FROM perso_habit_logs WHERE habit_id = ? AND day = ?", (habit_id, day)).rowcount:
            return {"ok": True, "id": habit_id, "day": day, "done": False}
        con.execute("INSERT INTO perso_habit_logs(habit_id, day) VALUES (?, ?)", (habit_id, day))
    return {"ok": True, "id": habit_id, "day": day, "done": True}


# ── tâches et capture ────────────────────────────────────────────────────────

def _quadrant(b: dict, default: str = "Q2") -> str:
    if b.get("quadrant"):
        return _pick(b["quadrant"], tuple(QUADRANTS), "quadrant")
    if "important" in b or "urgent" in b:
        imp, urg = bool(b.get("important")), bool(b.get("urgent"))
        return "Q1" if imp and urg else "Q2" if imp else "Q3" if urg else "Q4"
    return default


def tasks_view(done_days: int = 7) -> dict:
    today = date.today().isoformat()
    since = (date.today() - timedelta(days=done_days)).isoformat()
    with store._LOCK, _con() as con:
        open_ = _rows(con, """SELECT t.*, g.title AS goal_title FROM perso_tasks t LEFT JOIN perso_goals g ON g.id = t.goal_id
                              WHERE t.status IN ('TODO', 'IN_PROGRESS')
                              ORDER BY t.status = 'IN_PROGRESS' DESC, t.due_date IS NULL, t.due_date, t.created_at""")
        done = _rows(con, """SELECT id, title, quadrant, context, status, agenda_event_id, completed_at FROM perso_tasks
                             WHERE status = 'DONE' AND completed_at >= ? ORDER BY completed_at DESC""", since)
        inbox = _rows(con, "SELECT * FROM perso_captures WHERE status = 'INBOX' ORDER BY created_at DESC")
        goals = _rows(con, "SELECT id, title FROM perso_goals WHERE status = 'ACTIVE' ORDER BY title")
        ctx = [r["context"] for r in con.execute("SELECT DISTINCT context FROM perso_tasks ORDER BY context")]
    for t in open_:
        t["overdue"] = bool(t["due_date"] and t["due_date"] < today)
        t["due_today"] = t["due_date"] == today
    quads = {q: [t for t in open_ if t["quadrant"] == q] for q in QUADRANTS}
    return {"ok": True, "today": today, "quadrants": quads, "labels": QUADRANTS, "inbox": inbox, "done": done,
            "goals": goals, "contexts": ctx or ["GENERAL"],
            "counts": {"open": len(open_), "overdue": sum(t["overdue"] for t in open_),
                       "due_today": sum(t["due_today"] for t in open_), "inbox": len(inbox), "done_7d": len(done)}}


def save_task(b: dict) -> dict:
    """Crée une tâche, ou modifie les seuls champs fournis si b.id est donné (déplacer de quadrant, replanifier…)."""
    upd = bool(b.get("id"))
    has = (lambda *ks: not upd or any(k in b for k in ks))
    vals: dict = {}
    if has("title"):
        vals["title"] = _text(b.get("title"), "title", 500)
    if has("notes"):
        vals["notes"] = str(b.get("notes") or "")[:4000]
    if has("quadrant", "important", "urgent"):
        vals["quadrant"] = _quadrant(b)
    if has("context"):
        vals["context"] = str(b.get("context") or "GENERAL").upper()[:40]
    if has("due_date"):
        vals["due_date"] = _day(b.get("due_date"), "due_date")
    if has("goal_id"):
        vals["goal_id"] = int(b["goal_id"]) if b.get("goal_id") else None
    if has("estimated_min"):
        try:
            vals["estimated_min"] = max(0, int(b.get("estimated_min") or 30))
        except (TypeError, ValueError) as exc:
            raise ValueError("estimated_min : entier attendu") from exc
    if "agenda_event_id" in b:
        vals["agenda_event_id"] = int(b["agenda_event_id"]) if b.get("agenda_event_id") else None
    now = store.now_utc()
    if upd and "status" in b:
        vals["status"] = _pick(b["status"], TASK_STATUS, "status")
        vals["completed_at"] = now if vals["status"] == "DONE" else None
    with store._LOCK, _con() as con:
        if upd:
            tid = int(b["id"])
            if not con.execute("SELECT 1 FROM perso_tasks WHERE id = ?", (tid,)).fetchone():
                raise KeyError(tid)
            if vals:
                sets = ", ".join(f"{k} = ?" for k in vals)
                con.execute(f"UPDATE perso_tasks SET {sets}, updated_at = ?, local_edit = 1 WHERE id = ?", (*vals.values(), now, tid))
            if "status" in vals:
                _sync_linked_agenda(con, tid, vals["status"], now)
        else:
            cols = ", ".join(vals)
            tid = con.execute(f"INSERT INTO perso_tasks ({cols}, status, created_at, updated_at) "
                              f"VALUES ({', '.join('?' * len(vals))}, 'TODO', ?, ?)", (*vals.values(), now, now)).lastrowid
        return {"ok": True, "task": _rows(con, "SELECT * FROM perso_tasks WHERE id = ?", tid)[0]}


def set_task_status(task_id: int, status: str) -> dict:
    status = _pick(status, TASK_STATUS, "status")
    now = store.now_utc()
    with store._LOCK, _con() as con:
        if not con.execute("UPDATE perso_tasks SET status = ?, updated_at = ?, completed_at = ?, local_edit = 1 WHERE id = ?",
                           (status, now, now if status == "DONE" else None, task_id)).rowcount:
            raise KeyError(task_id)
        _sync_linked_agenda(con, task_id, status, now)
    return {"ok": True, "id": task_id, "status": status}


def add_capture(body: str, context: str = "GENERAL") -> dict:
    body = _text(body, "body", 4000)
    with store._LOCK, _con() as con:
        cid = con.execute("INSERT INTO perso_captures(body, context, created_at) VALUES (?,?,?)",
                          (body, str(context or "GENERAL").upper()[:40], store.now_utc())).lastrowid
    return {"ok": True, "id": cid}


def process_capture(capture_id: int, action: str, quadrant: str | None = None, due_date=None) -> dict:
    """task : la capture devient une tâche ; done : réglée sans tâche ; archive : écartée."""
    if action not in ("task", "done", "archive"):
        raise ValueError("action : task | done | archive")
    with store._LOCK, _con() as con:
        rows = _rows(con, "SELECT * FROM perso_captures WHERE id = ?", capture_id)
    if not rows:
        raise KeyError(capture_id)
    c = rows[0]
    task_id = None
    if action == "task":
        first, _, rest = c["body"].partition("\n")
        task_id = save_task({"title": first.strip()[:500] or c["body"][:500], "notes": rest.strip(),
                             "quadrant": quadrant or "Q2", "context": c["context"], "due_date": due_date})["task"]["id"]
    with store._LOCK, _con() as con:
        now = store.now_utc()
        con.execute("UPDATE perso_captures SET status = ?, processed_at = ?, task_id = ?, updated_at = ?, local_edit = 1 WHERE id = ?",
                    ("ARCHIVED" if action == "archive" else "DONE", now, task_id, now, capture_id))
    return {"ok": True, "id": capture_id, "action": action, "task_id": task_id}


def today_items(limit: int = 8) -> list[dict]:
    """Pour « Aujourd'hui » : tâches en retard ou dues aujourd'hui, puis le quadrant 1 sans échéance."""
    today = date.today().isoformat()
    with store._LOCK, _con() as con:
        rows = _rows(con, """SELECT id, title, quadrant, context, due_date FROM perso_tasks
                             WHERE status IN ('TODO', 'IN_PROGRESS') AND ((due_date IS NOT NULL AND due_date <= ?)
                               OR (quadrant = 'Q1' AND due_date IS NULL))
                             ORDER BY due_date IS NULL, due_date, created_at LIMIT ?""", today, limit)
    return rows


# ── import Horacle OS (lecture seule) ────────────────────────────────────────

def _hos_rows(hos, sql) -> list[dict]:
    try:
        return [dict(r) for r in hos.execute(sql).fetchall()]
    except sqlite3.OperationalError:
        return []  # table absente dans cette version du schéma de l'app


def _upsert(con, table: str, ref: str, vals: dict, now: str, stats: dict) -> int:
    """Insère une ligne importée, ou la met à jour si elle n'a pas été modifiée ici depuis le dernier import."""
    row = con.execute(f"SELECT * FROM {table} WHERE source_ref = ?", (ref,)).fetchone()
    if row is None:
        cols = [*vals, "source_ref", "imported_at", "updated_at"]
        rid = con.execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                          [*vals.values(), ref, now, now]).lastrowid
        stats["inserted"] += 1
        return rid
    row = dict(row)
    if row.get("local_edit"):
        stats["kept_local"] += 1  # modifiée ici : la version locale l'emporte
    else:
        sets = ", ".join(f"{k} = ?" for k in vals)
        con.execute(f"UPDATE {table} SET {sets}, imported_at = ?, updated_at = ? WHERE id = ?",
                    (*vals.values(), now, now, row["id"]))
        stats["updated"] += 1
    return row["id"]


def import_hos() -> dict:
    db = horacle_os.DB
    if not db.exists():
        return {"ok": False, "error": f"base Horacle OS absente : {db}"}
    hos = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=3)
    hos.row_factory = sqlite3.Row
    try:
        src = {t: _hos_rows(hos, f"SELECT * FROM {t}")
               for t in ("goals", "goal_checkins", "habits", "habit_logs", "tasks", "captures")}
    finally:
        hos.close()
    now = store.now_utc()
    out = {}
    with store._LOCK, _con() as con:
        st = out["goals"] = {"inserted": 0, "updated": 0, "kept_local": 0}
        gmap = {}
        for g in src["goals"]:
            gmap[g["id"]] = _upsert(con, "perso_goals", f"hos:goals:{g['id']}", {
                "title": g["title"], "domain": g.get("domain") or "PERSO", "horizon": g.get("horizon") or "3M",
                "metric": g.get("metric") or "NUMERIC", "start_value": g.get("start_value") or 0,
                "target_value": g.get("target_value") if g.get("target_value") is not None else 1,
                "current_value": g.get("current_value") or 0, "unit": g.get("unit") or "",
                "start_day": g["start_day"], "due_day": g["due_day"], "status": g.get("status") or "ACTIVE",
                "created_at": g.get("created_at") or now}, now, st)
        for g in src["goals"]:  # parents une fois tous les identifiants connus
            if g.get("parent_id") in gmap:
                con.execute("UPDATE perso_goals SET parent_id = ? WHERE id = ?", (gmap[g["parent_id"]], gmap[g["id"]]))
        n = 0
        for c in src["goal_checkins"]:
            if c["goal_id"] in gmap:
                n += con.execute("INSERT OR IGNORE INTO perso_goal_checkins(goal_id, day, value) VALUES (?,?,?)",
                                 (gmap[c["goal_id"]], c["day_key"], c["value"])).rowcount
        out["goal_checkins"] = {"inserted": n}
        st = out["habits"] = {"inserted": 0, "updated": 0, "kept_local": 0}
        hmap = {}
        for h in src["habits"]:
            same = con.execute("SELECT id FROM perso_habits WHERE name = ? AND (source_ref IS NULL OR source_ref != ?)",
                               (h["name"], f"hos:habits:{h['id']}")).fetchone()
            if same:  # même nom créé ici : on rattache les coches à l'habitude locale
                hmap[h["id"]] = same[0]
                st["kept_local"] += 1
                continue
            hmap[h["id"]] = _upsert(con, "perso_habits", f"hos:habits:{h['id']}", {
                "name": h["name"], "pillar": h.get("pillar") or "PERSO", "target_per_week": h.get("target_per_week") or 7,
                "active": h.get("active", 1), "sort_order": h.get("sort_order") or 0,
                "created_at": h.get("created_at") or now}, now, st)
        n = 0
        for x in src["habit_logs"]:
            if x["habit_id"] in hmap and x.get("completed", 1):
                n += con.execute("INSERT OR IGNORE INTO perso_habit_logs(habit_id, day) VALUES (?, ?)",
                                 (hmap[x["habit_id"]], x["day_key"])).rowcount
        out["habit_logs"] = {"inserted": n}
        st = out["tasks"] = {"inserted": 0, "updated": 0, "kept_local": 0}
        for t in src["tasks"]:
            _upsert(con, "perso_tasks", f"hos:tasks:{t['id']}", {
                "title": t["title"], "notes": t.get("notes") or "", "quadrant": t.get("quadrant") or "Q2",
                "context": (t.get("context") or "GENERAL").upper(), "status": t.get("status") or "TODO",
                "estimated_min": t.get("estimated_min") or 30, "due_date": t.get("due_date"),
                "goal_id": gmap.get(t.get("goal_id")), "created_at": t.get("created_at") or now,
                "completed_at": t.get("completed_at")}, now, st)
        st = out["captures"] = {"inserted": 0, "updated": 0, "kept_local": 0}
        for c in src["captures"]:
            _upsert(con, "perso_captures", f"hos:captures:{c['id']}", {
                "body": c["body"], "context": (c.get("context") or "GENERAL").upper(), "status": c.get("status") or "INBOX",
                "created_at": c.get("created_at") or now, "processed_at": c.get("processed_at")}, now, st)
    return {"ok": True, "at": datetime.now().isoformat(timespec="seconds"), "source": str(db), "tables": out}
