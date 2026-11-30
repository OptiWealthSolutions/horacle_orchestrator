"""Base SQLite de l'orchestrateur : journal des actions, échantillons de santé, digests quotidiens."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .registry import DATA_DIR

DB_PATH = DATA_DIR / "orchestrator.db"
_LOCK = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    target TEXT NOT NULL,
    action TEXT NOT NULL,
    ok INTEGER NOT NULL,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS health_samples (
    ts TEXT NOT NULL,
    service_id TEXT NOT NULL,
    state TEXT NOT NULL,
    latency_ms REAL
);
CREATE INDEX IF NOT EXISTS ix_health ON health_samples(service_id, ts);
CREATE TABLE IF NOT EXISTS changes (
    project TEXT NOT NULL,
    hash TEXT NOT NULL,
    at REAL NOT NULL,
    author TEXT,
    agent TEXT,
    branch TEXT,
    subject TEXT,
    files INTEGER,
    areas TEXT,
    merge INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (project, hash)
);
CREATE INDEX IF NOT EXISTS ix_changes_at ON changes(at);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at REAL NOT NULL,
    project TEXT NOT NULL,
    agent TEXT,
    branch TEXT,
    text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    opened_at REAL NOT NULL,
    symbol TEXT NOT NULL,
    direction TEXT NOT NULL,
    thesis_id TEXT,
    entry REAL NOT NULL,
    stop_initial REAL NOT NULL,
    stop REAL NOT NULL,
    tp1 REAL,
    tp2 REAL,
    lots REAL,
    risk_eur REAL,
    score_at_entry REAL,
    checklist TEXT,
    plan_ok INTEGER,
    note TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    closed_at REAL,
    exit_price REAL,
    exit_reason TEXT,
    r_result REAL,
    pnl_eur REAL,
    followed_plan INTEGER,
    lesson TEXT
);
CREATE TABLE IF NOT EXISTS digests (
    day TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    payload TEXT NOT NULL
);
"""


def now_utc() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=5)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def init(path: Path = DB_PATH) -> None:
    with _LOCK, _connect(path) as con:
        con.executescript(SCHEMA)


def log_event(target: str, action: str, ok: bool, detail: str = "") -> None:
    with _LOCK, _connect() as con:
        con.execute("INSERT INTO events(ts,target,action,ok,detail) VALUES (?,?,?,?,?)",
                    (now_utc(), target, action, int(ok), detail[:2000]))


def last_event(target: str, action: str) -> dict | None:
    with _connect() as con:
        r = con.execute("SELECT * FROM events WHERE target=? AND action=? ORDER BY id DESC LIMIT 1", (target, action)).fetchone()
    return dict(r) if r else None


def events_of(target_prefix: str, limit: int = 30) -> list[dict]:
    with _connect() as con:
        rows = con.execute("SELECT * FROM events WHERE target LIKE ? ORDER BY id DESC LIMIT ?", (target_prefix + "%", limit)).fetchall()
    return [dict(r) for r in rows]


def events(limit: int = 100) -> list[dict]:
    with _connect() as con:
        rows = con.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def add_samples(samples: list[tuple[str, str, float | None]], retention_days: int) -> None:
    ts = now_utc()
    cutoff = (datetime.now(UTC) - timedelta(days=retention_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with _LOCK, _connect() as con:
        con.executemany("INSERT INTO health_samples(ts,service_id,state,latency_ms) VALUES (?,?,?,?)",
                        [(ts, sid, st, lat) for sid, st, lat in samples])
        con.execute("DELETE FROM health_samples WHERE ts < ?", (cutoff,))


def history(hours: int = 24, buckets: int = 48) -> dict[str, dict]:
    """Par service : part du temps « up » sur la fenêtre et une bande de `buckets` états."""
    since_dt = datetime.now(UTC) - timedelta(hours=hours)
    since = since_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    with _connect() as con:
        rows = con.execute("SELECT ts, service_id, state FROM health_samples WHERE ts >= ? ORDER BY ts",
                           (since,)).fetchall()
    width = hours * 3600 / buckets
    out: dict[str, dict] = {}
    for r in rows:
        d = out.setdefault(r["service_id"], {"n": 0, "up": 0, "strip": [None] * buckets})
        d["n"] += 1
        d["up"] += r["state"] in ("up", "idle")
        t = datetime.strptime(r["ts"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        i = min(buckets - 1, int((t - since_dt).total_seconds() / width))
        prev = d["strip"][i]
        # le pire état du créneau l'emporte : une panne de 2 min doit se voir
        rank = {"down": 3, "degraded": 2, "idle": 1, "up": 0}
        if prev is None or rank.get(r["state"], 0) > rank.get(prev, 0):
            d["strip"][i] = r["state"]
    for d in out.values():
        d["uptime"] = round(d["up"] / d["n"], 4) if d["n"] else None
    return out


def save_digest(day: str, payload: dict) -> None:
    with _LOCK, _connect() as con:
        con.execute("INSERT OR REPLACE INTO digests(day,created_at,payload) VALUES (?,?,?)",
                    (day, now_utc(), json.dumps(payload, ensure_ascii=False, default=str)))


def load_digest(day: str) -> dict | None:
    with _connect() as con:
        r = con.execute("SELECT payload FROM digests WHERE day=?", (day,)).fetchone()
    return json.loads(r["payload"]) if r else None


def digest_days(limit: int = 30) -> list[str]:
    with _connect() as con:
        return [r["day"] for r in con.execute("SELECT day FROM digests ORDER BY day DESC LIMIT ?", (limit,))]


# ── journal des modifications de code (commits des dépôts + notes des agents) ─────────────────

def add_changes(rows: list[dict]) -> int:
    """Ajoute les commits encore inconnus ; renvoie le nombre de nouveaux."""
    with _LOCK, _connect() as con:
        before = con.total_changes
        con.executemany(
            "INSERT OR IGNORE INTO changes(project,hash,at,author,agent,branch,subject,files,areas,merge) "
            "VALUES (:project,:hash,:at,:author,:agent,:branch,:subject,:files,:areas,:merge)", rows)
        return con.total_changes - before


def changes(days: int = 14, project: str | None = None, limit: int = 400) -> list[dict]:
    since = datetime.now(UTC).timestamp() - days * 86400
    q, args = "SELECT * FROM changes WHERE at >= ?", [since]
    if project:
        q += " AND project = ?"
        args.append(project)
    with _connect() as con:
        rows = con.execute(q + " ORDER BY at DESC LIMIT ?", (*args, limit)).fetchall()
    return [dict(r) for r in rows]


def add_note(project: str, text: str, agent: str = "", branch: str = "") -> dict:
    at = datetime.now(UTC).timestamp()
    with _LOCK, _connect() as con:
        cur = con.execute("INSERT INTO notes(at,project,agent,branch,text) VALUES (?,?,?,?,?)",
                          (at, project, agent[:40], branch[:120], text[:2000]))
        return {"id": cur.lastrowid, "at": at, "project": project, "agent": agent, "branch": branch, "text": text[:2000]}


def notes(days: int = 14, project: str | None = None, limit: int = 200) -> list[dict]:
    since = datetime.now(UTC).timestamp() - days * 86400
    q, args = "SELECT * FROM notes WHERE at >= ?", [since]
    if project:
        q += " AND project = ?"
        args.append(project)
    with _connect() as con:
        rows = con.execute(q + " ORDER BY at DESC LIMIT ?", (*args, limit)).fetchall()
    return [dict(r) for r in rows]


# ── journal de trading (compte macro manuel) : saisi à la main depuis la vue Desk ─────────────────

TRADE_FIELDS = ("symbol", "direction", "thesis_id", "entry", "stop_initial", "stop", "tp1", "tp2", "lots", "risk_eur",
                "score_at_entry", "checklist", "plan_ok", "note")


def add_trade(t: dict) -> dict:
    row = {k: t.get(k) for k in TRADE_FIELDS}
    row["checklist"] = json.dumps(row["checklist"] or {}, ensure_ascii=False)
    row["opened_at"] = t.get("opened_at") or datetime.now(UTC).timestamp()
    with _LOCK, _connect() as con:
        cur = con.execute(f"INSERT INTO trades(opened_at,{','.join(TRADE_FIELDS)}) VALUES (:opened_at,"
                          + ",".join(f":{k}" for k in TRADE_FIELDS) + ")", row)
        tid = cur.lastrowid
    return trade(tid)


def trade(tid: int) -> dict | None:
    with _connect() as con:
        r = con.execute("SELECT * FROM trades WHERE id=?", (tid,)).fetchone()
    return _trade_row(r) if r else None


def _trade_row(r: sqlite3.Row) -> dict:
    d = dict(r)
    try:
        d["checklist"] = json.loads(d.get("checklist") or "{}")
    except ValueError:
        d["checklist"] = {}
    return d


def trades(status: str | None = None, limit: int = 500) -> list[dict]:
    q, args = "SELECT * FROM trades", []
    if status:
        q += " WHERE status = ?"
        args.append(status)
    with _connect() as con:
        rows = con.execute(q + " ORDER BY opened_at DESC LIMIT ?", (*args, limit)).fetchall()
    return [_trade_row(r) for r in rows]


def update_trade(tid: int, fields: dict) -> dict | None:
    allowed = {"stop", "tp1", "tp2", "note", "lesson", "status", "closed_at", "exit_price", "exit_reason", "r_result",
               "pnl_eur", "followed_plan", "lots", "risk_eur"}
    sets = {k: v for k, v in fields.items() if k in allowed}
    if not sets:
        return trade(tid)
    with _LOCK, _connect() as con:
        con.execute(f"UPDATE trades SET {', '.join(f'{k}=:{k}' for k in sets)} WHERE id=:id", {**sets, "id": tid})
    return trade(tid)
