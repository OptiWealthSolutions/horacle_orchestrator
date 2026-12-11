"""Base SQLite de l'orchestrateur : journal des actions, échantillons de santé, digests quotidiens."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, date, datetime, timedelta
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
CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at REAL NOT NULL,
    day TEXT NOT NULL,
    kind TEXT NOT NULL,
    instrument TEXT,
    direction TEXT,
    decision TEXT NOT NULL,
    conviction TEXT,
    balance REAL,
    veto INTEGER,
    grade REAL,
    review TEXT,
    regime TEXT,
    verdict TEXT,
    summary TEXT,
    body_md TEXT,
    pros_cons TEXT,
    sources TEXT,
    warnings TEXT,
    ef_score REAL,
    price REAL,
    price_asof TEXT,
    model TEXT,
    agent TEXT,
    parent_id INTEGER,
    thesis_id TEXT,
    trade_id INTEGER,
    horizon_date TEXT,
    levels TEXT
);
CREATE INDEX IF NOT EXISTS analyses_instr ON analyses(instrument, created_at);
CREATE TABLE IF NOT EXISTS analysis_watch (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id INTEGER NOT NULL,
    instrument TEXT,
    text TEXT NOT NULL,
    kind TEXT,
    due TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    resolved_at REAL,
    resolution TEXT,
    resolved_in INTEGER
);
-- boîte d'alertes (orchestrator/alerts.py) : une ligne par annonce ou donnée signalée, statut new / read / done
CREATE TABLE IF NOT EXISTS alerts (
    id TEXT PRIMARY KEY,
    ts REAL,
    source TEXT,
    kind TEXT,
    title TEXT NOT NULL,
    tags TEXT,
    url TEXT,
    data TEXT,
    status TEXT NOT NULL DEFAULT 'new',
    created_at REAL NOT NULL,
    updated_at REAL
);
CREATE INDEX IF NOT EXISTS alerts_status ON alerts(status, created_at);
-- cartes causales de Macro Research › Recherche macro (orchestrator/causal_maps.py) : JSON Canvas + clé horacle
CREATE TABLE IF NOT EXISTS causal_maps (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    summary TEXT,
    thesis TEXT,
    tags TEXT,
    doc TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    author TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    archived INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS causal_map_versions (
    map_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    doc TEXT NOT NULL,
    author TEXT,
    note TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (map_id, version)
);
-- mémoire de l'analyse (orchestrator/memory.py) : briefs du Hub et lectures des banques centrales, en passages
-- vectorisés (Ollama, qwen3-embedding) ; relus par similarité quand une analyse en a besoin
CREATE TABLE IF NOT EXISTS memory_chunks (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    day TEXT NOT NULL,
    title TEXT,
    text TEXT NOT NULL,
    meta TEXT,
    vec BLOB,
    model TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS memory_chunks_kind ON memory_chunks(kind, day);
-- preuves d'une analyse (orchestrator/evidence.py) : un fait daté et sourcé, puis ce qu'il veut dire pour la thèse
CREATE TABLE IF NOT EXISTS analysis_evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    map_id TEXT NOT NULL,
    key TEXT NOT NULL,
    kind TEXT NOT NULL,
    side TEXT NOT NULL,
    weight INTEGER NOT NULL DEFAULT 1,
    fact TEXT NOT NULL,
    interpretation TEXT,
    source_title TEXT,
    source_url TEXT,
    source_origin TEXT,
    ts TEXT,
    status TEXT NOT NULL DEFAULT 'proposée',
    author TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (map_id, key)
);
-- lectures des banques centrales (orchestrator/cb_watch.py) : communiqué ou conférence lu et résumé dès parution
CREATE TABLE IF NOT EXISTS cb_reads (
    ref TEXT PRIMARY KEY,
    zone TEXT,
    bank TEXT,
    title TEXT,
    url TEXT,
    published TEXT,
    status TEXT NOT NULL,
    digest TEXT,
    chars INTEGER,
    error TEXT,
    created_at TEXT NOT NULL,
    read_at TEXT
);
-- routine matinale (orchestrator/morning.py) : lectures obligatoires du jour et avis de Léo ; idées clés à trancher
CREATE TABLE IF NOT EXISTS morning_reads (
    day TEXT NOT NULL,
    ref TEXT NOT NULL,
    slot TEXT NOT NULL,
    rank INTEGER NOT NULL,
    title TEXT NOT NULL,
    source TEXT,
    url TEXT,
    published TEXT,
    zones TEXT,
    opinion TEXT,
    stance TEXT,
    read_at TEXT,
    updated_at TEXT,
    PRIMARY KEY (day, ref)
);
CREATE TABLE IF NOT EXISTS morning_ideas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    text TEXT NOT NULL,
    source TEXT,
    refs TEXT,
    stance TEXT,
    opinion TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS morning_ideas_day ON morning_ideas(day);
-- cours relevés au Hub (barre 1d) pour juger les analyses à leur terme (orchestrator/scorecard.py)
CREATE TABLE IF NOT EXISTS price_marks (
    instrument TEXT NOT NULL,
    day TEXT NOT NULL,
    price REAL NOT NULL,
    read_at REAL NOT NULL,
    PRIMARY KEY (instrument, day)
);
CREATE TABLE IF NOT EXISTS digests (
    day TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS investment_picks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at REAL NOT NULL,
    week TEXT NOT NULL,
    ticker TEXT NOT NULL,
    company TEXT NOT NULL,
    domain TEXT NOT NULL,
    country TEXT,
    conviction TEXT,
    horizon TEXT,
    macro_context TEXT,
    financials TEXT,
    thesis TEXT NOT NULL,
    catalysts TEXT,
    risks TEXT,
    sources TEXT,
    status TEXT NOT NULL DEFAULT 'new',
    agent TEXT
);
CREATE INDEX IF NOT EXISTS ix_picks_week ON investment_picks(week, created_at);
CREATE TABLE IF NOT EXISTS vps_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_uid TEXT NOT NULL UNIQUE,
    created_at REAL NOT NULL,
    started_at REAL,
    finished_at REAL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    strategy_id TEXT,
    symbol TEXT,
    timeframe TEXT,
    status TEXT NOT NULL DEFAULT 'prepared',
    dry_run INTEGER NOT NULL DEFAULT 1,
    params_json TEXT,
    command_preview TEXT,
    ini_content TEXT,
    summary_json TEXT,
    artifacts_json TEXT,
    exit_code INTEGER,
    error TEXT,
    local_dir TEXT,
    remote_dir TEXT
);
CREATE INDEX IF NOT EXISTS ix_vps_jobs_created ON vps_jobs(created_at DESC);
CREATE TABLE IF NOT EXISTS vps_tunnels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    local_port INTEGER NOT NULL UNIQUE,
    remote_host TEXT NOT NULL DEFAULT '127.0.0.1',
    remote_port INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'stopped',
    pid INTEGER,
    created_at REAL NOT NULL,
    started_at REAL,
    last_error TEXT,
    note TEXT
);
CREATE TABLE IF NOT EXISTS activity_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    day TEXT NOT NULL,
    duration_s INTEGER NOT NULL,
    source TEXT NOT NULL,
    device TEXT NOT NULL DEFAULT 'Mac',
    bundle_id TEXT,
    app_name TEXT,
    window_title TEXT,
    project TEXT NOT NULL,
    kind TEXT NOT NULL,
    rule_id INTEGER
);
CREATE INDEX IF NOT EXISTS ix_act_samples_day ON activity_samples(day, project);
CREATE INDEX IF NOT EXISTS ix_act_samples_ts ON activity_samples(ts);
CREATE TABLE IF NOT EXISTS activity_gaps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    start_ts REAL NOT NULL,
    end_ts REAL NOT NULL,
    day TEXT NOT NULL,
    duration_s INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    suggested_project TEXT,
    suggested_label TEXT,
    project TEXT,
    kind TEXT,
    note TEXT,
    resolved_at REAL,
    UNIQUE(start_ts, end_ts)
);
CREATE INDEX IF NOT EXISTS ix_act_gaps_day ON activity_gaps(day, status);
CREATE TABLE IF NOT EXISTS activity_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    priority INTEGER NOT NULL DEFAULT 50,
    match_type TEXT NOT NULL,
    bundle_id TEXT NOT NULL DEFAULT '',
    pattern TEXT NOT NULL DEFAULT '',
    project TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'VALUE',
    builtin INTEGER NOT NULL DEFAULT 0,
    hits INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    UNIQUE(match_type, bundle_id, pattern)
);
CREATE TABLE IF NOT EXISTS screentime_sync (
    device TEXT NOT NULL,
    bundle_id TEXT NOT NULL,
    start_ts REAL NOT NULL,
    end_ts REAL NOT NULL,
    day TEXT NOT NULL,
    duration_s INTEGER NOT NULL,
    app_name TEXT,
    project TEXT NOT NULL,
    kind TEXT NOT NULL,
    PRIMARY KEY (device, bundle_id, start_ts)
);
CREATE INDEX IF NOT EXISTS ix_st_day ON screentime_sync(day, device);
CREATE TABLE IF NOT EXISTS activity_overrides (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    start_ts REAL NOT NULL,
    end_ts REAL NOT NULL,
    project TEXT NOT NULL,
    kind TEXT NOT NULL,
    created_at REAL NOT NULL,
    UNIQUE(day, start_ts, end_ts)
);
CREATE INDEX IF NOT EXISTS ix_act_ov_day ON activity_overrides(day);
CREATE TABLE IF NOT EXISTS github_cache (
    key TEXT PRIMARY KEY,
    fetched_at REAL NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS polyglot_articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL UNIQUE,
    domain TEXT NOT NULL,
    importance TEXT NOT NULL DEFAULT 'Solide',
    why_to_read TEXT NOT NULL DEFAULT '',
    url_fr TEXT NOT NULL DEFAULT '',
    url_en TEXT NOT NULL DEFAULT '',
    url_es TEXT NOT NULL DEFAULT '',
    prompt_en TEXT NOT NULL DEFAULT '',
    prompt_es TEXT NOT NULL DEFAULT '',
    current_step TEXT NOT NULL DEFAULT 'fr',
    chosen_lang TEXT,
    status TEXT NOT NULL DEFAULT 'NEW',
    review_count INTEGER NOT NULL DEFAULT 0,
    next_review TEXT,
    source TEXT NOT NULL DEFAULT 'curated_new',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_pg_status ON polyglot_articles(status, next_review);
CREATE TABLE IF NOT EXISTS polyglot_evaluations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    article_id INTEGER NOT NULL,
    lang TEXT NOT NULL,
    oral_score INTEGER NOT NULL,
    written_score INTEGER NOT NULL,
    day_key TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_pg_eval_day ON polyglot_evaluations(day_key);
CREATE TABLE IF NOT EXISTS polyglot_vocab (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    word TEXT NOT NULL,
    translation TEXT NOT NULL,
    lang TEXT NOT NULL DEFAULT 'en',
    article_id INTEGER,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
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


# colonnes ajoutées après la création d'une table : (table, colonne, type)
# subject : thèse macro sans ticker (doctrine §15) ; macro : sa fiche (question, mesure, invalidation, clôture…)
MIGRATIONS = (("analyses", "levels", "TEXT"), ("analyses", "subject", "TEXT"), ("analyses", "macro", "TEXT"),
              ("analyses", "hub", "TEXT"),
              ("analysis_watch", "subject", "TEXT"))


def init(path: Path = DB_PATH) -> None:
    with _LOCK, _connect(path) as con:
        con.executescript(SCHEMA)
        for table, col, typ in MIGRATIONS:
            if col not in {r[1] for r in con.execute(f"PRAGMA table_info({table})")}:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
        con.execute("CREATE INDEX IF NOT EXISTS analyses_subject ON analyses(subject, created_at)")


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


# ── mémoire des analyses (doctrine §11) : écrites par les LLM, lues avant chaque nouvelle analyse ───────────

ANALYSIS_FIELDS = ("day", "kind", "instrument", "direction", "decision", "conviction", "balance", "veto", "grade",
                   "review", "regime", "verdict", "summary", "body_md", "pros_cons", "sources", "warnings", "ef_score",
                   "price", "price_asof", "model", "agent", "parent_id", "thesis_id", "trade_id", "horizon_date",
                   "levels", "subject", "macro", "hub")
_JSON_COLS = ("pros_cons", "sources", "warnings", "levels", "macro", "hub")
_NULL_JSON = ("levels", "macro")  # objets : null quand absents (les autres colonnes JSON sont des listes)
WATCH_STATUS = ("open", "confirmed", "invalidated", "pending", "expired", "dropped")


def add_analysis(a: dict, watch: list[dict], resolve: list[dict]) -> int:
    """Enregistre une analyse, ses points de suivi, et ferme ceux qu'elle a revus (une seule transaction)."""
    row = {k: a.get(k) for k in ANALYSIS_FIELDS}
    for k in _JSON_COLS:
        row[k] = json.dumps(row[k] if row[k] is not None else (None if k in _NULL_JSON else []), ensure_ascii=False)
    row["created_at"] = a.get("created_at") or datetime.now(UTC).timestamp()
    with _LOCK, _connect() as con:
        cur = con.execute(f"INSERT INTO analyses(created_at,{','.join(ANALYSIS_FIELDS)}) VALUES (:created_at,"
                          + ",".join(f":{k}" for k in ANALYSIS_FIELDS) + ")", row)
        aid = cur.lastrowid
        _replace_period_note(con, a, aid)
        for w in watch:
            con.execute("INSERT INTO analysis_watch(analysis_id, instrument, subject, text, kind, due) "
                        "VALUES (?,?,?,?,?,?)", (aid, a.get("instrument"), a.get("subject") if a.get("macro") else None, w["text"], w.get("kind"),
                                                 w.get("due")))
        for r in resolve:
            con.execute("UPDATE analysis_watch SET status=?, resolution=?, resolved_at=?, resolved_in=? WHERE id=?",
                        (r["status"], r.get("resolution"), row["created_at"] if r["status"] != "pending" else None,
                         aid, r["id"]))
    return aid


def period_bounds(kind: str | None, day: str | None) -> tuple[str, str] | None:
    """Période d'une note générale : le jour d'un daily, la semaine ISO (lundi → dimanche) d'un weekly."""
    if kind not in ("daily", "weekly") or not day:
        return None
    try:
        d = date.fromisoformat(day[:10])
    except ValueError:
        return None
    if kind == "daily":
        return d.isoformat(), d.isoformat()
    monday = d - timedelta(days=d.weekday())
    return monday.isoformat(), (monday + timedelta(days=6)).isoformat()


def _replace_period_note(con: sqlite3.Connection, a: dict, aid: int) -> int:
    """Un seul daily par jour, un seul weekly par semaine (doctrine de trading T-22) : la nouvelle version remplace
    la précédente. Les points de suivi de l'ancienne passent à la nouvelle ; rien d'autre n'est perdu."""
    bounds = period_bounds(a.get("kind"), a.get("day"))
    if not bounds:
        return 0
    old = [r[0] for r in con.execute("SELECT id FROM analyses WHERE kind=? AND day BETWEEN ? AND ? AND id<>?",
                                     (a["kind"], *bounds, aid))]
    for oid in old:
        con.execute("UPDATE analysis_watch SET analysis_id=? WHERE analysis_id=?", (aid, oid))
        con.execute("UPDATE analysis_watch SET resolved_in=? WHERE resolved_in=?", (aid, oid))
        con.execute("UPDATE analyses SET parent_id=NULL WHERE parent_id=?", (oid,))
        con.execute("DELETE FROM analyses WHERE id=?", (oid,))
    return len(old)


def _analysis_row(r: sqlite3.Row, full: bool = False) -> dict:
    d = dict(r)
    for k in _JSON_COLS:
        try:
            d[k] = json.loads(d.get(k) or ("null" if k in _NULL_JSON else "[]"))
        except ValueError:
            d[k] = None if k in _NULL_JSON else []
    if not full:
        d.pop("body_md", None)
        d.pop("sources", None)
    return d


def analysis(aid: int) -> dict | None:
    with _connect() as con:
        r = con.execute("SELECT * FROM analyses WHERE id=?", (aid,)).fetchone()
        if not r:
            return None
        w = con.execute("SELECT * FROM analysis_watch WHERE analysis_id=? ORDER BY id", (aid,)).fetchall()
        closed = con.execute("SELECT * FROM analysis_watch WHERE resolved_in=? ORDER BY id", (aid,)).fetchall()
    return {**_analysis_row(r, full=True), "watch": [dict(x) for x in w], "reviewed": [dict(x) for x in closed]}


def analyses(instrument: str | None = None, kind: str | None = None, days: int | None = None,
             instruments: list[str] | None = None, limit: int = 200, subject: str | None = None) -> list[dict]:
    q, args = ["1=1"], []
    if subject:
        q.append("subject = ?")
        args.append(subject)
    if instrument:
        q.append("instrument = ?")
        args.append(instrument)
    if instruments:
        q.append(f"instrument IN ({','.join('?' * len(instruments))})")
        args += instruments
    if kind:
        q.append("kind = ?")
        args.append(kind)
    if days:
        q.append("created_at >= ?")
        args.append((datetime.now(UTC) - timedelta(days=days)).timestamp())
    with _connect() as con:
        rows = con.execute(f"SELECT a.*, (SELECT COUNT(*) FROM analysis_watch w WHERE w.analysis_id=a.id "
                           f"AND w.status IN ('open','pending')) AS watch_open FROM analyses a WHERE "
                           f"{' AND '.join(q)} ORDER BY created_at DESC LIMIT ?", (*args, limit)).fetchall()
    return [_analysis_row(r) for r in rows]


def last_analysis(instrument: str) -> dict | None:
    got = analyses(instrument=instrument, limit=1)
    return got[0] if got else None


def watch_items(instrument: str | None = None, open_only: bool = True, subject: str | None = None) -> list[dict]:
    q, args = "SELECT * FROM analysis_watch WHERE 1=1", []
    if instrument:
        q += " AND instrument = ?"
        args.append(instrument)
    if subject:
        q += " AND subject = ?"
        args.append(subject)
    if open_only:
        q += " AND status IN ('open','pending')"
    with _connect() as con:
        return [dict(r) for r in con.execute(q + " ORDER BY COALESCE(due, '9999'), id", args).fetchall()]


def watch_item(wid: int) -> dict | None:
    with _connect() as con:
        r = con.execute("SELECT * FROM analysis_watch WHERE id=?", (wid,)).fetchone()
    return dict(r) if r else None


def resolve_watch(wid: int, status: str, resolution: str | None) -> dict | None:
    with _LOCK, _connect() as con:
        con.execute("UPDATE analysis_watch SET status=?, resolution=?, resolved_at=? WHERE id=?",
                    (status, resolution, datetime.now(UTC).timestamp() if status != "pending" else None, wid))
    return watch_item(wid)


PICK_STATUSES = {"new", "watch", "bought", "passed"}


def _pick_row(r: sqlite3.Row) -> dict:
    d = dict(r)
    for k, default in (("financials", {}), ("sources", [])):
        try:
            d[k] = json.loads(d[k]) if d.get(k) else default
        except (TypeError, ValueError):
            d[k] = default
    return d


def add_investment_pick(p: dict) -> dict:
    now = datetime.now(UTC)
    week = str(p.get("week") or now.strftime("%G-W%V")).strip()
    status = str(p.get("status") or "new").strip().lower()
    if status not in PICK_STATUSES:
        status = "new"
    fin = p.get("financials")
    src = p.get("sources")
    with _LOCK, _connect() as con:
        cur = con.execute(
            """INSERT INTO investment_picks(created_at, week, ticker, company, domain, country,
               conviction, horizon, macro_context, financials, thesis, catalysts, risks, sources, status, agent)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                now.timestamp(),
                week,
                str(p["ticker"]).strip().upper(),
                str(p["company"]).strip(),
                str(p["domain"]).strip(),
                (str(p.get("country") or "").strip() or None),
                (str(p.get("conviction") or "").strip() or None),
                (str(p.get("horizon") or "").strip() or None),
                (str(p.get("macro_context") or "").strip() or None),
                json.dumps(fin if isinstance(fin, dict) else {}, ensure_ascii=False),
                str(p["thesis"]).strip(),
                (str(p.get("catalysts") or "").strip() or None),
                (str(p.get("risks") or "").strip() or None),
                json.dumps(src if isinstance(src, list) else [], ensure_ascii=False),
                status,
                (str(p.get("agent") or "").strip() or None),
            ),
        )
        row = con.execute("SELECT * FROM investment_picks WHERE id=?", (cur.lastrowid,)).fetchone()
    return _pick_row(row)


def investment_picks(week: str | None = None, domain: str | None = None,
                     status: str | None = None, limit: int = 100) -> list[dict]:
    q, args = ["1=1"], []
    if week:
        q.append("week = ?")
        args.append(week)
    if domain:
        q.append("domain = ?")
        args.append(domain)
    if status:
        q.append("status = ?")
        args.append(status)
    with _connect() as con:
        rows = con.execute(
            f"SELECT * FROM investment_picks WHERE {' AND '.join(q)} ORDER BY week DESC, created_at DESC, id DESC LIMIT ?",
            (*args, limit),
        ).fetchall()
    return [_pick_row(r) for r in rows]


def update_investment_pick_status(pid: int, status: str) -> dict | None:
    if status not in PICK_STATUSES:
        return None
    with _LOCK, _connect() as con:
        cur = con.execute("UPDATE investment_picks SET status=? WHERE id=?", (status, pid))
        if cur.rowcount == 0:
            return None
        row = con.execute("SELECT * FROM investment_picks WHERE id=?", (pid,)).fetchone()
    return _pick_row(row) if row else None


# ── pont VPS : jobs de backtest / tâches déléguées et tunnels SSH ───────────

VPS_JOB_STATUSES = {"prepared", "queued", "running", "completed", "failed", "cancelled"}
VPS_TUNNEL_STATUSES = {"stopped", "running", "error"}
_VPS_JOB_UPDATABLE = {
    "started_at", "finished_at", "status", "dry_run", "params_json", "command_preview",
    "ini_content", "summary_json", "artifacts_json", "exit_code", "error", "local_dir", "remote_dir",
}
_VPS_TUNNEL_UPDATABLE = {"name", "remote_host", "remote_port", "status", "pid", "started_at", "last_error", "note"}


def _vps_job_row(r: sqlite3.Row) -> dict:
    d = dict(r)
    for src, dst, default in (
        ("params_json", "params", {}),
        ("summary_json", "summary", None),
        ("artifacts_json", "artifacts", []),
    ):
        raw = d.get(src)
        try:
            d[dst] = json.loads(raw) if raw else default
        except (TypeError, ValueError):
            d[dst] = default
    d["dry_run"] = bool(d.get("dry_run"))
    return d


def add_vps_job(job: dict) -> dict:
    now = datetime.now(UTC).timestamp()
    status = str(job.get("status") or "prepared")
    if status not in VPS_JOB_STATUSES:
        status = "prepared"
    params = job.get("params")
    summary = job.get("summary")
    artifacts = job.get("artifacts")
    with _LOCK, _connect() as con:
        con.execute(
            """INSERT INTO vps_jobs(job_uid, created_at, started_at, finished_at, kind, title, strategy_id,
               symbol, timeframe, status, dry_run, params_json, command_preview, ini_content, summary_json,
               artifacts_json, exit_code, error, local_dir, remote_dir)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                str(job["job_uid"]),
                float(job.get("created_at") or now),
                job.get("started_at"),
                job.get("finished_at"),
                str(job["kind"]),
                str(job["title"]),
                (str(job.get("strategy_id") or "").strip() or None),
                (str(job.get("symbol") or "").strip() or None),
                (str(job.get("timeframe") or "").strip() or None),
                status,
                1 if job.get("dry_run", True) else 0,
                json.dumps(params if isinstance(params, dict) else {}, ensure_ascii=False),
                job.get("command_preview"),
                job.get("ini_content"),
                json.dumps(summary, ensure_ascii=False) if isinstance(summary, dict) else None,
                json.dumps(artifacts if isinstance(artifacts, list) else [], ensure_ascii=False),
                job.get("exit_code"),
                job.get("error"),
                job.get("local_dir"),
                job.get("remote_dir"),
            ),
        )
        row = con.execute("SELECT * FROM vps_jobs WHERE job_uid=?", (str(job["job_uid"]),)).fetchone()
    return _vps_job_row(row)


def vps_job(job_uid: str) -> dict | None:
    with _connect() as con:
        r = con.execute("SELECT * FROM vps_jobs WHERE job_uid=?", (job_uid,)).fetchone()
    return _vps_job_row(r) if r else None


def vps_jobs(kind: str | None = None, status: str | None = None, limit: int = 100) -> list[dict]:
    q, args = ["1=1"], []
    if kind:
        q.append("kind = ?")
        args.append(kind)
    if status:
        q.append("status = ?")
        args.append(status)
    with _connect() as con:
        rows = con.execute(
            f"SELECT * FROM vps_jobs WHERE {' AND '.join(q)} ORDER BY created_at DESC, id DESC LIMIT ?",
            (*args, limit),
        ).fetchall()
    return [_vps_job_row(r) for r in rows]


def update_vps_job(job_uid: str, fields: dict) -> dict | None:
    payload = dict(fields)
    if "params" in payload and "params_json" not in payload:
        p = payload.pop("params")
        payload["params_json"] = json.dumps(p if isinstance(p, dict) else {}, ensure_ascii=False)
    if "summary" in payload and "summary_json" not in payload:
        s = payload.pop("summary")
        payload["summary_json"] = json.dumps(s, ensure_ascii=False) if isinstance(s, dict) else None
    if "artifacts" in payload and "artifacts_json" not in payload:
        a = payload.pop("artifacts")
        payload["artifacts_json"] = json.dumps(a if isinstance(a, list) else [], ensure_ascii=False)
    if "dry_run" in payload:
        payload["dry_run"] = 1 if payload["dry_run"] else 0
    if "status" in payload and payload["status"] not in VPS_JOB_STATUSES:
        raise ValueError(f"statut job VPS invalide : {payload['status']}")
    sets = {k: v for k, v in payload.items() if k in _VPS_JOB_UPDATABLE}
    if not sets:
        return vps_job(job_uid)
    with _LOCK, _connect() as con:
        cur = con.execute(
            f"UPDATE vps_jobs SET {', '.join(f'{k}=:{k}' for k in sets)} WHERE job_uid=:uid",
            {**sets, "uid": job_uid},
        )
        if cur.rowcount == 0:
            return None
        row = con.execute("SELECT * FROM vps_jobs WHERE job_uid=?", (job_uid,)).fetchone()
    return _vps_job_row(row) if row else None


def add_vps_tunnel(t: dict) -> dict:
    now = datetime.now(UTC).timestamp()
    status = str(t.get("status") or "stopped")
    if status not in VPS_TUNNEL_STATUSES:
        status = "stopped"
    with _LOCK, _connect() as con:
        cur = con.execute(
            """INSERT INTO vps_tunnels(name, local_port, remote_host, remote_port, status, pid,
               created_at, started_at, last_error, note) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                str(t["name"]).strip(),
                int(t["local_port"]),
                str(t.get("remote_host") or "127.0.0.1").strip(),
                int(t["remote_port"]),
                status,
                t.get("pid"),
                float(t.get("created_at") or now),
                t.get("started_at"),
                t.get("last_error"),
                (str(t.get("note") or "").strip() or None),
            ),
        )
        row = con.execute("SELECT * FROM vps_tunnels WHERE id=?", (cur.lastrowid,)).fetchone()
    return dict(row)


def vps_tunnel(tid: int) -> dict | None:
    with _connect() as con:
        r = con.execute("SELECT * FROM vps_tunnels WHERE id=?", (tid,)).fetchone()
    return dict(r) if r else None


def vps_tunnels() -> list[dict]:
    with _connect() as con:
        rows = con.execute("SELECT * FROM vps_tunnels ORDER BY local_port ASC, id ASC").fetchall()
    return [dict(r) for r in rows]


def update_vps_tunnel(tid: int, fields: dict) -> dict | None:
    if "status" in fields and fields["status"] not in VPS_TUNNEL_STATUSES:
        raise ValueError(f"statut tunnel VPS invalide : {fields['status']}")
    sets = {k: v for k, v in fields.items() if k in _VPS_TUNNEL_UPDATABLE}
    if not sets:
        return vps_tunnel(tid)
    with _LOCK, _connect() as con:
        cur = con.execute(
            f"UPDATE vps_tunnels SET {', '.join(f'{k}=:{k}' for k in sets)} WHERE id=:id",
            {**sets, "id": tid},
        )
        if cur.rowcount == 0:
            return None
        row = con.execute("SELECT * FROM vps_tunnels WHERE id=?", (tid,)).fetchone()
    return dict(row) if row else None


def delete_vps_tunnel(tid: int) -> bool:
    with _LOCK, _connect() as con:
        cur = con.execute("DELETE FROM vps_tunnels WHERE id=?", (tid,))
        return cur.rowcount > 0


# ── suivi d'activité, Temps d'écran (Mac/iPhone) et cache GitHub ──────────────────────────────


def add_activity_sample(
    ts: float,
    day: str,
    duration_s: int,
    source: str,
    device: str = "Mac",
    bundle_id: str = "",
    app_name: str = "",
    window_title: str = "",
    project: str = "unclassified",
    kind: str = "VALUE",
    rule_id: int | None = None,
) -> int:
    with _LOCK, _connect() as con:
        cur = con.execute(
            """INSERT INTO activity_samples(ts, day, duration_s, source, device, bundle_id, app_name,
               window_title, project, kind, rule_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                float(ts),
                day,
                max(1, int(duration_s)),
                source,
                device or "Mac",
                bundle_id or "",
                app_name or "",
                (window_title or "")[:300],
                project,
                kind,
                rule_id,
            ),
        )
        if rule_id is not None:
            con.execute("UPDATE activity_rules SET hits = hits + 1 WHERE id=?", (rule_id,))
        return int(cur.lastrowid)


def activity_samples(day_from: str, day_to: str) -> list[dict]:
    with _connect() as con:
        rows = con.execute(
            "SELECT * FROM activity_samples WHERE day BETWEEN ? AND ? ORDER BY ts ASC, id ASC",
            (day_from, day_to),
        ).fetchall()
    return [dict(r) for r in rows]


def latest_activity_sample_ts(source: str = "mac_live") -> float | None:
    with _connect() as con:
        row = con.execute(
            "SELECT MAX(ts) AS mx FROM activity_samples WHERE source=?",
            (source,),
        ).fetchone()
    return float(row["mx"]) if row and row["mx"] is not None else None


def upsert_activity_gap(
    start_ts: float,
    end_ts: float,
    day: str,
    duration_s: int,
    suggested_project: str = "",
    suggested_label: str = "",
) -> int:
    with _LOCK, _connect() as con:
        con.execute(
            """INSERT INTO activity_gaps(start_ts, end_ts, day, duration_s, status, suggested_project, suggested_label)
               VALUES (?,?,?,?, 'pending', ?, ?)
               ON CONFLICT(start_ts, end_ts) DO UPDATE SET
                   duration_s = excluded.duration_s,
                   suggested_project = COALESCE(NULLIF(excluded.suggested_project, ''), activity_gaps.suggested_project),
                   suggested_label = COALESCE(NULLIF(excluded.suggested_label, ''), activity_gaps.suggested_label)""",
            (
                round(float(start_ts), 1),
                round(float(end_ts), 1),
                day,
                max(1, int(duration_s)),
                suggested_project or "",
                (suggested_label or "")[:200],
            ),
        )
        row = con.execute(
            "SELECT id FROM activity_gaps WHERE start_ts=? AND end_ts=?",
            (round(float(start_ts), 1), round(float(end_ts), 1)),
        ).fetchone()
    return int(row["id"]) if row else 0


def activity_gaps(day_from: str, day_to: str, status: str | None = None) -> list[dict]:
    with _connect() as con:
        if status:
            rows = con.execute(
                "SELECT * FROM activity_gaps WHERE day BETWEEN ? AND ? AND status=? ORDER BY start_ts DESC",
                (day_from, day_to, status),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT * FROM activity_gaps WHERE day BETWEEN ? AND ? ORDER BY start_ts DESC",
                (day_from, day_to),
            ).fetchall()
    return [dict(r) for r in rows]


def pending_activity_gaps(days: int = 7) -> list[dict]:
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    with _connect() as con:
        rows = con.execute(
            "SELECT * FROM activity_gaps WHERE status='pending' AND day >= ? ORDER BY start_ts DESC LIMIT 30",
            (cutoff,),
        ).fetchall()
    return [dict(r) for r in rows]


def resolve_activity_gap(
    gap_id: int,
    project: str,
    kind: str,
    note: str = "",
    status: str = "resolved",
) -> dict | None:
    if status not in ("resolved", "ignored"):
        raise ValueError(f"statut gap invalide : {status}")
    now = datetime.now(UTC).timestamp()
    with _LOCK, _connect() as con:
        cur = con.execute(
            """UPDATE activity_gaps SET status=?, project=?, kind=?, note=?, resolved_at=? WHERE id=?""",
            (status, project, kind, (note or "")[:300], now, int(gap_id)),
        )
        if cur.rowcount == 0:
            return None
        row = con.execute("SELECT * FROM activity_gaps WHERE id=?", (int(gap_id),)).fetchone()
    return dict(row) if row else None


def activity_rules() -> list[dict]:
    with _connect() as con:
        rows = con.execute(
            "SELECT * FROM activity_rules ORDER BY builtin ASC, priority ASC, id ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_activity_rule(
    match_type: str,
    bundle_id: str,
    pattern: str,
    project: str,
    kind: str = "VALUE",
    priority: int = 50,
    builtin: int = 0,
) -> dict:
    if match_type not in ("bundle_id", "title_contains", "bundle_title", "app_name"):
        raise ValueError(f"match_type invalide : {match_type}")
    now = datetime.now(UTC).timestamp()
    b = (bundle_id or "").strip()
    p = (pattern or "").strip()
    with _LOCK, _connect() as con:
        con.execute(
            """INSERT INTO activity_rules(priority, match_type, bundle_id, pattern, project, kind, builtin, hits, created_at)
               VALUES (?,?,?,?,?,?,?,0,?)
               ON CONFLICT(match_type, bundle_id, pattern) DO UPDATE SET
                   priority = CASE WHEN excluded.builtin = 0 THEN excluded.priority ELSE activity_rules.priority END,
                   project = CASE WHEN excluded.builtin = 0 OR activity_rules.builtin = 1 THEN excluded.project ELSE activity_rules.project END,
                   kind = CASE WHEN excluded.builtin = 0 OR activity_rules.builtin = 1 THEN excluded.kind ELSE activity_rules.kind END,
                   builtin = CASE WHEN excluded.builtin = 0 THEN 0 ELSE activity_rules.builtin END""",
            (int(priority), match_type, b, p, project, kind, int(builtin), now),
        )
        row = con.execute(
            "SELECT * FROM activity_rules WHERE match_type=? AND bundle_id=? AND pattern=?",
            (match_type, b, p),
        ).fetchone()
    return dict(row)


def delete_activity_rule(rule_id: int) -> bool:
    with _LOCK, _connect() as con:
        cur = con.execute("DELETE FROM activity_rules WHERE id=? AND builtin=0", (int(rule_id),))
        return cur.rowcount > 0


def reclassify_activity(bundle_id: str, title_substr: str, project: str, kind: str) -> int:
    """Réapplique un classement projet/kind sur l'historique local (activity_samples + screentime_sync)."""
    total = 0
    b = (bundle_id or "").strip()
    t = (title_substr or "").strip().lower()
    if not b and not t:
        return 0
    with _LOCK, _connect() as con:
        if b and t:
            c1 = con.execute(
                "UPDATE activity_samples SET project=?, kind=? WHERE bundle_id=? AND LOWER(COALESCE(window_title,'')) LIKE ?",
                (project, kind, b, f"%{t}%"),
            ).rowcount
            total += c1
        elif b:
            c1 = con.execute(
                "UPDATE activity_samples SET project=?, kind=? WHERE bundle_id=?",
                (project, kind, b),
            ).rowcount
            c2 = con.execute(
                "UPDATE screentime_sync SET project=?, kind=? WHERE bundle_id=?",
                (project, kind, b),
            ).rowcount
            total += c1 + c2
        elif t:
            c1 = con.execute(
                "UPDATE activity_samples SET project=?, kind=? WHERE LOWER(COALESCE(window_title,'')) LIKE ? OR LOWER(COALESCE(app_name,'')) LIKE ?",
                (project, kind, f"%{t}%", f"%{t}%"),
            ).rowcount
            c2 = con.execute(
                "UPDATE screentime_sync SET project=?, kind=? WHERE LOWER(COALESCE(app_name,'')) LIKE ?",
                (project, kind, f"%{t}%"),
            ).rowcount
            total += c1 + c2
    return total


def upsert_activity_override(day: str, start_ts: float, end_ts: float, project: str, kind: str) -> dict:
    """Enregistre la reclassification d'un bloc Timeline et met à jour les échantillons/lignes du créneau."""
    now = datetime.now(UTC).timestamp()
    s_ts = float(start_ts)
    e_ts = float(end_ts)
    with _LOCK, _connect() as con:
        con.execute(
            """INSERT INTO activity_overrides(day, start_ts, end_ts, project, kind, created_at)
               VALUES (?,?,?,?,?,?)
               ON CONFLICT(day, start_ts, end_ts) DO UPDATE SET
                   project = excluded.project,
                   kind = excluded.kind,
                   created_at = excluded.created_at""",
            (day, s_ts, e_ts, project, kind, now),
        )
        c1 = con.execute(
            "UPDATE activity_samples SET project=?, kind=? WHERE day=? AND ts >= ? AND ts <= ?",
            (project, kind, day, s_ts - 1.0, e_ts + 1.0),
        ).rowcount
        c2 = con.execute(
            "UPDATE screentime_sync SET project=?, kind=? WHERE day=? AND end_ts > ? AND start_ts < ?",
            (project, kind, day, s_ts - 1.0, e_ts + 1.0),
        ).rowcount
        row = con.execute(
            "SELECT * FROM activity_overrides WHERE day=? AND start_ts=? AND end_ts=?",
            (day, s_ts, e_ts),
        ).fetchone()
    return {"override": dict(row), "updated": int(c1 + c2)}


def activity_overrides(day_from: str, day_to: str) -> list[dict]:
    with _connect() as con:
        rows = con.execute(
            "SELECT * FROM activity_overrides WHERE day BETWEEN ? AND ? ORDER BY created_at ASC, id ASC",
            (day_from, day_to),
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_screentime_rows(rows: list[dict]) -> int:
    if not rows:
        return 0
    with _LOCK, _connect() as con:
        before = con.total_changes
        con.executemany(
            """INSERT INTO screentime_sync(device, bundle_id, start_ts, end_ts, day, duration_s, app_name, project, kind)
               VALUES (:device, :bundle_id, :start_ts, :end_ts, :day, :duration_s, :app_name, :project, :kind)
               ON CONFLICT(device, bundle_id, start_ts) DO UPDATE SET
                   end_ts = excluded.end_ts,
                   duration_s = excluded.duration_s,
                   app_name = COALESCE(NULLIF(excluded.app_name, ''), screentime_sync.app_name)""",
            rows,
        )
        return con.total_changes - before


def screentime_rows(day_from: str, day_to: str) -> list[dict]:
    with _connect() as con:
        rows = con.execute(
            "SELECT * FROM screentime_sync WHERE day BETWEEN ? AND ? ORDER BY start_ts ASC",
            (day_from, day_to),
        ).fetchall()
    return [dict(r) for r in rows]


def prune_activity(keep_days: int = 90) -> int:
    cutoff = (datetime.now() - timedelta(days=keep_days)).strftime("%Y-%m-%d")
    with _LOCK, _connect() as con:
        c1 = con.execute("DELETE FROM activity_samples WHERE day < ?", (cutoff,)).rowcount
        c2 = con.execute("DELETE FROM screentime_sync WHERE day < ?", (cutoff,)).rowcount
        c3 = con.execute("DELETE FROM activity_gaps WHERE day < ?", (cutoff,)).rowcount
    return c1 + c2 + c3


def get_github_cache(key: str, max_age_s: float) -> dict | None:
    now = datetime.now(UTC).timestamp()
    with _connect() as con:
        row = con.execute("SELECT fetched_at, payload FROM github_cache WHERE key=?", (key,)).fetchone()
    if not row or (now - float(row["fetched_at"])) > max_age_s:
        return None
    try:
        return json.loads(row["payload"])
    except json.JSONDecodeError:
        return None


def set_github_cache(key: str, payload: dict) -> None:
    now = datetime.now(UTC).timestamp()
    with _LOCK, _connect() as con:
        con.execute(
            "INSERT OR REPLACE INTO github_cache(key, fetched_at, payload) VALUES (?,?,?)",
            (key, now, json.dumps(payload, ensure_ascii=False, default=str)),
        )


# ── boîte d'alertes ──────────────────────────────────────────────────────────────────────────────────────────
ALERT_STATUS = ("new", "read", "done")


def add_alerts(rows: list[dict]) -> int:
    """Insère les alertes inconnues (clé = id de l'annonce) ; une alerte déjà vue garde son statut."""
    if not rows:
        return 0
    now = datetime.now(UTC).timestamp()
    with _LOCK, _connect() as con:
        before = con.total_changes
        con.executemany("INSERT OR IGNORE INTO alerts(id, ts, source, kind, title, tags, url, data, created_at) "
                        "VALUES (?,?,?,?,?,?,?,?,?)",
                        [(r["id"], r.get("ts"), r.get("source"), r.get("kind"), r["title"][:1000],
                          json.dumps(r.get("tags") or [], ensure_ascii=False), r.get("url"),
                          json.dumps(r.get("data"), ensure_ascii=False) if r.get("data") else None, now) for r in rows])
        return con.total_changes - before


def _alert_row(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["tags"] = json.loads(d.get("tags") or "[]")
    d["data"] = json.loads(d["data"]) if d.get("data") else None
    return d


def alerts(status: str | None = None, limit: int = 200, days: int = 14) -> list[dict]:
    q, args = "SELECT * FROM alerts WHERE created_at >= ?", [(datetime.now(UTC) - timedelta(days=days)).timestamp()]
    if status == "open":
        q += " AND status != 'done'"
    elif status:
        q += " AND status = ?"
        args.append(status)
    with _connect() as con:
        rows = con.execute(q + " ORDER BY COALESCE(ts, created_at) DESC LIMIT ?", (*args, limit)).fetchall()
    return [_alert_row(r) for r in rows]


def alert_counts(days: int = 14) -> dict:
    with _connect() as con:
        rows = con.execute("SELECT status, COUNT(*) FROM alerts WHERE created_at >= ? GROUP BY status",
                           ((datetime.now(UTC) - timedelta(days=days)).timestamp(),)).fetchall()
    out = dict.fromkeys(ALERT_STATUS, 0)
    out.update({r[0]: r[1] for r in rows})
    return out


def set_alert_status(ids: list[str] | None, status: str, where_status: str | None = None) -> int:
    """Change le statut d'alertes nommées, ou de toutes celles d'un statut (ids None)."""
    now = datetime.now(UTC).timestamp()
    with _LOCK, _connect() as con:
        if ids is None:
            cur = con.execute("UPDATE alerts SET status=?, updated_at=? WHERE status=?", (status, now, where_status or "new"))
        else:
            cur = con.executemany("UPDATE alerts SET status=?, updated_at=? WHERE id=?", [(status, now, i) for i in ids])
        return cur.rowcount


def prune_alerts(keep_days: int = 60) -> int:
    with _LOCK, _connect() as con:
        return con.execute("DELETE FROM alerts WHERE created_at < ?",
                           ((datetime.now(UTC) - timedelta(days=keep_days)).timestamp(),)).rowcount


# ── cours relevés pour le bilan des analyses ───────────────────────────────────────────────────────────────
def add_price_mark(instrument: str, day: str, price: float) -> None:
    with _LOCK, _connect() as con:
        con.execute("INSERT INTO price_marks(instrument, day, price, read_at) VALUES (?,?,?,?) "
                    "ON CONFLICT(instrument, day) DO UPDATE SET price=excluded.price, read_at=excluded.read_at",
                    (instrument, day, price, datetime.now(UTC).timestamp()))


def price_marks(instruments: list[str] | None = None) -> dict[str, dict[str, float]]:
    q, args = "SELECT instrument, day, price FROM price_marks", []
    if instruments:
        q += f" WHERE instrument IN ({','.join('?' * len(instruments))})"
        args = list(instruments)
    out: dict[str, dict[str, float]] = {}
    with _connect() as con:
        for r in con.execute(q, args):
            out.setdefault(r[0], {})[r[1]] = r[2]
    return out
