"""Agenda & calendrier de révisions / personnel dans `data/orchestrator.db`.

Stocke événements ponctuels et séries récurrentes (quotidien, jours ouvrés, hebdomadaire,
bi-hebdomadaire, mensuel, révision espacée J+1/3/7/14/30, intervalle personnalisé), avec
exceptions par occurrence (`excluded_dates`, `done_dates`), édition d'une occurrence isolée ou de
toute la série, export iCalendar (.ics) et import lecture-seule depuis Horacle OS / Learning.
"""

from __future__ import annotations

import calendar
import json
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta

from . import learn_hub, store
from .bridges import horacle_os

CATEGORIES = ("REVISION", "EDHEC", "QUANT", "TRADING", "PERSO")
PRIORITIES = ("HIGH", "NORMAL", "LOW")
STATUSES = ("PLANNED", "IN_PROGRESS", "DONE", "CANCELLED")
RECURRENCES = ("NONE", "DAILY", "WEEKDAYS", "WEEKLY", "BIWEEKLY", "MONTHLY", "SPACED", "CUSTOM_DAYS")
SPACED_OFFSETS = (0, 1, 3, 7, 14, 30)

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS agenda_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'REVISION',
    subject TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    start_date TEXT NOT NULL,
    end_date TEXT,
    start_time TEXT NOT NULL DEFAULT '09:00',
    end_time TEXT NOT NULL DEFAULT '10:00',
    all_day INTEGER NOT NULL DEFAULT 0,
    priority TEXT NOT NULL DEFAULT 'NORMAL',
    status TEXT NOT NULL DEFAULT 'PLANNED',
    recurrence_type TEXT NOT NULL DEFAULT 'NONE',
    recurrence_interval INTEGER NOT NULL DEFAULT 1,
    recurrence_days TEXT NOT NULL DEFAULT '',
    recurrence_end TEXT,
    recurrence_count INTEGER,
    excluded_dates TEXT NOT NULL DEFAULT '[]',
    done_dates TEXT NOT NULL DEFAULT '[]',
    checklist TEXT NOT NULL DEFAULT '[]',
    actual_min INTEGER,
    source_ref TEXT UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_agenda_start ON agenda_events(start_date, status);
CREATE TABLE IF NOT EXISTS agenda_time_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL,
    occurrence_date TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL DEFAULT '',
    estimated_min INTEGER NOT NULL DEFAULT 60,
    actual_min INTEGER NOT NULL,
    tasks_done INTEGER NOT NULL DEFAULT 0,
    tasks_total INTEGER NOT NULL DEFAULT 0,
    logged_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_agenda_logs_ev ON agenda_time_logs(event_id, logged_at);
CREATE TABLE IF NOT EXISTS agenda_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_EVENT_MIGRATIONS = (
    ("checklist", "TEXT NOT NULL DEFAULT '[]'"),
    ("actual_min", "INTEGER"),
)


def _con() -> sqlite3.Connection:
    con = store._connect()
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(agenda_events)").fetchall()}
    for name, ddl in _EVENT_MIGRATIONS:
        if name not in cols:
            con.execute(f"ALTER TABLE agenda_events ADD COLUMN {name} {ddl}")
    _ensure_perso_schema(con)
    return con


def _ensure_perso_schema(con: sqlite3.Connection) -> None:
    from . import perso
    con.executescript(perso.SCHEMA)
    tcols = {r[1] for r in con.execute("PRAGMA table_info(perso_tasks)").fetchall()}
    if "agenda_event_id" not in tcols:
        con.execute("ALTER TABLE perso_tasks ADD COLUMN agenda_event_id INTEGER")
    con.execute("CREATE INDEX IF NOT EXISTS ix_perso_tasks_agenda ON perso_tasks(agenda_event_id)")


_SUBJECT_SPECS = (
    {"key": "ECO", "label": "Econometrics", "short": "ECO", "tone": "eco", "exam_date": "2026-12-17", "goal_title": "Partiel Econometrics (L1–L4, Preuves & Exos)"},
    {"key": "FAV", "label": "FAV · Valuation", "short": "FAV", "tone": "fav", "exam_date": "2026-12-14", "goal_title": "Partiel FAV (Conso, DCF, Multiples, Mocks & A4)"},
    {"key": "CLIM", "label": "Climate Finance", "short": "CLIM", "tone": "clim", "exam_date": "2026-12-15", "goal_title": "Partiel Climate Finance (Slides, Dissert & Plans)"},
    {"key": "ANKI", "label": "Anki & Mémoire active", "short": "ANKI", "tone": "anki", "exam_date": "2026-12-17", "goal_title": "Anki & Révisions actives (Clôtures & Brain dumps)"},
)


def _classify_subject(ev: dict) -> str | None:
    """Identifie la piste de partiel/révision d'un événement (hors épreuves finales)."""
    src = str(ev.get("source_ref") or "").upper()
    title = str(ev.get("title") or "").upper()
    subj = str(ev.get("subject") or "").upper()
    if "EXAM-" in src or title.startswith("[EXAM-"):
        return None
    if src.startswith("EDHEC:PLAN:ANKI") or title.startswith("[ANKI") or src.startswith("LEARN:TOPIC:"):
        return "ANKI"
    if src.startswith("EDHEC:PLAN:CLIM") or title.startswith("[CLIM") or "CLIMATE" in subj:
        return "CLIM"
    if src.startswith("EDHEC:PLAN:FAV") or title.startswith("[FAV") or "FAV" in subj or "VALUATION" in subj or src.startswith("EDHEC:PLAN:PREP-01"):
        return "FAV"
    if src.startswith("EDHEC:PLAN:ECO") or title.startswith("[ECO") or "ECONOMETRICS" in subj or src.startswith("EDHEC:PLAN:PREP-02"):
        return "ECO"
    return None


def _compute_subject_progress(con: sqlite3.Connection, events: list[dict] | None = None) -> list[dict]:
    """Calcule les curseurs d'avancement par matière à partir des checklists et séances."""
    if events is None:
        events = [_serialize_row(r) for r in _rows(con, "SELECT * FROM agenda_events ORDER BY start_date, id")]
    today = date.today()
    stats = {
        s["key"]: {
            **s,
            "days_left": (date.fromisoformat(s["exam_date"]) - today).days,
            "done_items": 0,
            "total_items": 0,
            "sessions_done": 0,
            "sessions_total": 0,
            "actual_min": 0,
            "estimated_min": 0,
        }
        for s in _SUBJECT_SPECS
    }
    for ev in events:
        if ev.get("status") == "CANCELLED":
            continue
        key = _classify_subject(ev)
        if not key:
            continue
        b = stats[key]
        b["sessions_total"] += 1
        b["estimated_min"] += int(ev.get("duration_min") or 0)
        b["actual_min"] += int(ev.get("actual_min") or 0)
        cl = ev.get("checklist") or []
        is_done = ev.get("status") == "DONE"
        if is_done:
            b["sessions_done"] += 1
        if cl:
            b["total_items"] += len(cl)
            b["done_items"] += len(cl) if is_done else sum(1 for x in cl if x.get("done"))
        else:
            b["total_items"] += 1
            b["done_items"] += 1 if is_done else 0

    anki_meta = {"cards_total": 0, "cards_due": 0, "reviews_done": 0}
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='learn_cards'").fetchone():
        today_iso = today.isoformat()
        anki_meta["cards_total"] = con.execute("SELECT COUNT(*) FROM learn_cards").fetchone()[0]
        anki_meta["cards_due"] = con.execute("SELECT COUNT(*) FROM learn_cards WHERE due <= ?", (today_iso,)).fetchone()[0]
        anki_meta["reviews_done"] = con.execute("SELECT COUNT(*) FROM learn_cards WHERE reps > 0").fetchone()[0]

    out = []
    for s in _SUBJECT_SPECS:
        b = stats[s["key"]]
        tot = b["total_items"]
        done = b["done_items"]
        b["pct"] = round(100 * done / tot) if tot else 0
        if s["key"] == "ANKI":
            b.update(anki_meta)
        out.append(b)
    return out


def _refresh_subject_goals(con: sqlite3.Connection, now: str, events: list[dict] | None = None) -> list[dict]:
    """Met à jour les curseurs d'objectifs EDHEC dans `perso_goals` selon l'avancement réel."""
    _ensure_perso_schema(con)
    progress = _compute_subject_progress(con, events=events)
    start_day = date.today().isoformat()
    for p in progress:
        sref = f"edhec:goal:{p['key']}"
        status = "DONE" if p["total_items"] > 0 and p["done_items"] >= p["total_items"] else "ACTIVE"
        existing = con.execute("SELECT id, start_day FROM perso_goals WHERE source_ref = ?", (sref,)).fetchone()
        if existing:
            con.execute(
                """UPDATE perso_goals
                   SET title = ?, domain = 'EDHEC', horizon = '1W', metric = 'NUMERIC',
                       start_value = 0, target_value = ?, current_value = ?, unit = 'étapes',
                       due_day = ?, status = ?, updated_at = ?
                   WHERE id = ?""",
                (p["goal_title"], float(p["total_items"] or 1), float(p["done_items"]), p["exam_date"], status, now, existing["id"]),
            )
        else:
            con.execute(
                """INSERT INTO perso_goals
                   (title, domain, horizon, metric, start_value, target_value, current_value, unit,
                    start_day, due_day, status, source_ref, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (p["goal_title"], "EDHEC", "1W", "NUMERIC", 0.0, float(p["total_items"] or 1), float(p["done_items"]),
                 "étapes", start_day, p["exam_date"], status, sref, now, now),
            )
    return progress


def _event_task_notes(ev: dict) -> str:
    cl = ev.get("checklist") or []
    parts = []
    if cl:
        done_n = sum(1 for x in cl if x.get("done"))
        parts.append(f"Étapes {done_n}/{len(cl)} · " + " | ".join(f"[{'x' if x.get('done') else ' '}] {x.get('text','')}" for x in cl[:6]))
    if ev.get("subject"):
        parts.append(ev["subject"])
    if ev.get("notes"):
        parts.append(ev["notes"])
    return " — ".join(parts)[:4000]


def _task_status_for_event(ev_status: str) -> str:
    return {"DONE": "DONE", "IN_PROGRESS": "IN_PROGRESS", "CANCELLED": "ARCHIVED"}.get(ev_status, "TODO")


def _sync_task_for_event(con: sqlite3.Connection, ev: dict, now: str) -> None:
    """Crée ou met à jour la tâche `perso_tasks` associée à un événement de l'agenda."""
    _ensure_perso_schema(con)
    ev_id = int(ev["id"])
    t_status = _task_status_for_event(ev["status"])
    quad = "Q1" if ev["priority"] == "HIGH" else "Q2"
    title = ev["title"] if ev.get("all_day") else f"{ev['title']} ({ev['start_time']}–{ev['end_time']})"
    title = title[:500]
    notes = _event_task_notes(ev)
    ctx = ev["category"]
    due = ev["start_date"]
    est = int(ev.get("duration_min") or 30)
    comp = now if t_status == "DONE" else None

    row = con.execute("SELECT id, completed_at FROM perso_tasks WHERE agenda_event_id = ?", (ev_id,)).fetchone()
    if not row:
        src = str(ev.get("source_ref") or "")
        if src.startswith("edhec:plan:"):
            code = src.split("edhec:plan:", 1)[1]
            row = con.execute("SELECT id, completed_at FROM perso_tasks WHERE source_ref = ?", (f"edhec:sprint2026:{code}",)).fetchone()
    if row:
        comp_val = (row["completed_at"] or now) if t_status == "DONE" else None
        con.execute(
            """UPDATE perso_tasks
               SET title = ?, notes = ?, quadrant = ?, context = ?, due_date = ?, estimated_min = ?,
                   status = ?, completed_at = ?, agenda_event_id = ?, updated_at = ?
               WHERE id = ?""",
            (title, notes, quad, ctx, due, est, t_status, comp_val, ev_id, now, row["id"]),
        )
        return
    if ev["status"] == "CANCELLED":
        return
    con.execute(
        """INSERT OR IGNORE INTO perso_tasks
           (title, notes, quadrant, context, status, estimated_min, due_date, agenda_event_id,
            source_ref, created_at, updated_at, completed_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (title, notes, quad, ctx, t_status, est, due, ev_id, f"agenda:event:{ev_id}", now, now, comp),
    )


def _sync_missing_tasks(con: sqlite3.Connection, now: str) -> None:
    """Rattrape tous les événements d'agenda pas encore liés dans `perso_tasks`."""
    _ensure_perso_schema(con)
    missing = _rows(
        con,
        """SELECT e.* FROM agenda_events e
           WHERE NOT EXISTS (SELECT 1 FROM perso_tasks t WHERE t.agenda_event_id = e.id)
           ORDER BY e.start_date, e.id""",
    )
    for r in missing:
        _sync_task_for_event(con, _serialize_row(r), now)


def _rows(con: sqlite3.Connection, sql: str, *args) -> list[dict]:
    return [dict(r) for r in con.execute(sql, args).fetchall()]


def _text(v, field: str, limit: int = 300) -> str:
    s = str(v or "").strip()
    if not s:
        raise ValueError(f"{field} requis")
    return s[:limit]


def _day(v, field: str, required: bool = False) -> str | None:
    if v in (None, ""):
        if required:
            raise ValueError(f"{field} : date AAAA-MM-JJ attendue")
        return None
    try:
        return date.fromisoformat(str(v).strip()[:10]).isoformat()
    except ValueError as exc:
        raise ValueError(f"{field} : date AAAA-MM-JJ attendue") from exc


def _time(v, field: str, default: str = "09:00") -> str:
    s = str(v if v not in (None, "") else default).strip()[:5]
    if not _TIME_RE.match(s):
        raise ValueError(f"{field} : heure HH:MM attendue")
    return s


def _pick(v, allowed: tuple[str, ...], field: str, default: str) -> str:
    s = str(v if v not in (None, "") else default).strip().upper()
    if s not in allowed:
        raise ValueError(f"{field} : {' | '.join(allowed)}")
    return s


def _parse_days(v) -> str:
    if v in (None, "", []):
        return ""
    raw = v if isinstance(v, (list, tuple, set)) else str(v).split(",")
    days: list[int] = []
    for item in raw:
        item_s = str(item).strip()
        if not item_s:
            continue
        try:
            d = int(item_s)
        except ValueError as exc:
            raise ValueError("recurrence_days : entiers 0..6 attendus") from exc
        if d < 0 or d > 6:
            raise ValueError("recurrence_days : entiers 0..6 attendus")
        if d not in days:
            days.append(d)
    days.sort()
    return ",".join(str(d) for d in days)


def _json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        val = json.loads(raw)
        return [str(x)[:10] for x in val if x] if isinstance(val, list) else []
    except Exception:
        return []


def _parse_checklist(raw) -> list[dict]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "[]")
        except Exception:
            raw = []
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for idx, item in enumerate(raw):
        if isinstance(item, str):
            t = item.strip()[:300]
            if t:
                out.append({"id": f"c{idx + 1}", "text": t, "done": False})
        elif isinstance(item, dict):
            t = str(item.get("text") or "").strip()[:300]
            if t:
                cid = str(item.get("id") or f"c{idx + 1}")[:40]
                out.append({"id": cid, "text": t, "done": bool(item.get("done"))})
    return out


def _event_duration_min(ev: dict) -> int:
    if ev.get("all_day"):
        return 60
    return max(15, _minutes(ev["end_time"]) - _minutes(ev["start_time"]))


def _minutes(hhmm: str) -> int:
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m


def _fmt_minutes(total: int) -> str:
    total = max(0, min(23 * 60 + 59, total))
    return f"{total // 60:02d}:{total % 60:02d}"


def _add_months(anchor: date, months: int) -> date:
    total_m = (anchor.year * 12 + (anchor.month - 1)) + months
    year, month_idx = divmod(total_m, 12)
    month = month_idx + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(anchor.day, last_day))


def _serialize_row(r: dict) -> dict:
    return {
        "id": r["id"],
        "title": r["title"],
        "category": r["category"],
        "subject": r["subject"],
        "location": r["location"],
        "notes": r["notes"],
        "start_date": r["start_date"],
        "end_date": r["end_date"] or r["start_date"],
        "start_time": r["start_time"],
        "end_time": r["end_time"],
        "all_day": bool(r["all_day"]),
        "priority": r["priority"],
        "status": r["status"],
        "recurrence_type": r["recurrence_type"],
        "recurrence_interval": int(r["recurrence_interval"] or 1),
        "recurrence_days": [int(x) for x in r["recurrence_days"].split(",") if x],
        "recurrence_end": r["recurrence_end"],
        "recurrence_count": r["recurrence_count"],
        "excluded_dates": _json_list(r.get("excluded_dates")),
        "done_dates": _json_list(r.get("done_dates")),
        "checklist": _parse_checklist(r.get("checklist")),
        "actual_min": int(r["actual_min"]) if r.get("actual_min") is not None else None,
        "duration_min": max(15, _minutes(r["end_time"]) - _minutes(r["start_time"])) if not r["all_day"] else 60,
        "source_ref": r.get("source_ref"),
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
    }


def _generate_dates(ev: dict, range_start: date, range_end: date) -> list[date]:
    """Calcule les dates de début d'occurrence d'un événement dans `[range_start, range_end]`."""
    s_date = date.fromisoformat(ev["start_date"])
    rtype = ev["recurrence_type"]
    if rtype == "NONE":
        e_date = date.fromisoformat(ev["end_date"])
        return [s_date] if not (e_date < range_start or s_date > range_end) else []

    r_end = date.fromisoformat(ev["recurrence_end"]) if ev.get("recurrence_end") else None
    hard_end = min(range_end, r_end) if r_end else range_end
    if hard_end < s_date:
        return []

    max_count = ev.get("recurrence_count")
    max_emit = int(max_count) if max_count else 10000
    ivl = max(1, int(ev.get("recurrence_interval") or 1))
    dates: list[date] = []

    if rtype == "SPACED":
        for i, offset in enumerate(SPACED_OFFSETS):
            if i >= max_emit:
                break
            d = s_date + timedelta(days=offset)
            if d > hard_end:
                break
            if d >= range_start:
                dates.append(d)
        return dates

    if rtype in ("DAILY", "CUSTOM_DAYS"):
        step = ivl
        idx_start = max(0, (range_start - s_date).days // step) if max_count is None and range_start > s_date else 0
        idx = idx_start
        while idx < max_emit:
            d = s_date + timedelta(days=idx * step)
            if d > hard_end:
                break
            if d >= range_start:
                dates.append(d)
            idx += 1
        return dates

    if rtype == "WEEKDAYS":
        cur = s_date if max_count is not None else max(s_date, range_start)
        emitted = 0
        while cur <= hard_end and emitted < max_emit:
            if cur.weekday() < 5:
                emitted += 1
                if cur >= range_start:
                    dates.append(cur)
            cur += timedelta(days=1)
        return dates

    if rtype in ("WEEKLY", "BIWEEKLY"):
        step_weeks = 2 if rtype == "BIWEEKLY" else ivl
        allowed_days = set(ev.get("recurrence_days") or [s_date.weekday()])
        s_monday = s_date - timedelta(days=s_date.weekday())
        cur = s_date if max_count is not None else max(s_date, range_start)
        emitted = 0
        while cur <= hard_end and emitted < max_emit:
            cur_monday = cur - timedelta(days=cur.weekday())
            weeks_since = (cur_monday - s_monday).days // 7
            if weeks_since % step_weeks == 0 and cur.weekday() in allowed_days:
                emitted += 1
                if cur >= range_start:
                    dates.append(cur)
            cur += timedelta(days=1)
        return dates

    if rtype == "MONTHLY":
        idx = 0
        while idx < max_emit:
            d = _add_months(s_date, idx * ivl)
            if d > hard_end:
                break
            if d >= range_start:
                dates.append(d)
            idx += 1
        return dates

    return []


def _expand_event(ev: dict, range_start: date, range_end: date) -> list[dict]:
    excluded = set(ev["excluded_dates"])
    done_set = set(ev["done_dates"])
    span_days = max(0, (date.fromisoformat(ev["end_date"]) - date.fromisoformat(ev["start_date"])).days)
    is_rec = ev["recurrence_type"] != "NONE"
    out: list[dict] = []
    for d in _generate_dates(ev, range_start, range_end):
        d_iso = d.isoformat()
        if d_iso in excluded:
            continue
        end_iso = (d + timedelta(days=span_days)).isoformat()
        occ_status = ev["status"]
        if is_rec and occ_status not in ("DONE", "CANCELLED"):
            occ_status = "DONE" if d_iso in done_set else ev["status"]
        out.append({
            "id": ev["id"],
            "occurrence_id": f"{ev['id']}:{d_iso}",
            "occurrence_date": d_iso,
            "start_date": d_iso,
            "end_date": end_iso,
            "series_start_date": ev["start_date"],
            "start_time": ev["start_time"],
            "end_time": ev["end_time"],
            "all_day": ev["all_day"],
            "title": ev["title"],
            "category": ev["category"],
            "subject": ev["subject"],
            "location": ev["location"],
            "notes": ev["notes"],
            "priority": ev["priority"],
            "status": occ_status,
            "series_status": ev["status"],
            "checklist": ev["checklist"],
            "actual_min": ev["actual_min"],
            "duration_min": ev["duration_min"],
            "is_recurring": is_rec,
            "recurrence_type": ev["recurrence_type"],
            "recurrence_interval": ev["recurrence_interval"],
            "recurrence_days": ev["recurrence_days"],
            "recurrence_end": ev["recurrence_end"],
            "recurrence_count": ev["recurrence_count"],
            "source_ref": ev["source_ref"],
        })
    return out


# ── amorçage & import Horacle OS / Learning ──────────────────────────────────

def _revision_defaults(today: date) -> list[dict]:
    """Exemple concret de révisions EDHEC, Quant et revues hebdo à partir d'aujourd'hui.

    Si Horacle OS est lisible, reprend les chapitres EDHEC réels les moins maîtrisés ; sinon fournit
    les modules de référence.
    """
    edhec_chapters: list[dict] = []
    try:
        hos = horacle_os.overview()
        if hos.get("ok"):
            edhec_chapters = sorted(
                (hos.get("edhec") or {}).get("chapters") or [],
                key=lambda c: (c.get("mastery_level") if c.get("mastery_level") is not None else 9,
                               -(c.get("exam_weight") or 1.0),
                               c.get("blank_page_pct") if c.get("blank_page_pct") is not None else 100),
            )
    except Exception:  # noqa: S110 - lecture facultative
        pass

    fallback = [
        {"course": "Portfolio Construction", "chapter_code": "Ch3", "title": "Global Minimum Variance (GMV)", "exam_weight": 1.5},
        {"course": "Portfolio Construction", "chapter_code": "Ch4", "title": "Mean-Variance Frontier & Separation", "exam_weight": 1.5},
        {"course": "Portfolio Construction", "chapter_code": "Ch8", "title": "CAPM Equilibrium & Black-Litterman", "exam_weight": 1.5},
        {"course": "Econometrics", "chapter_code": "E1", "title": "OLS Gauss-Markov & Inference", "exam_weight": 1.3},
        {"course": "Principles of Finance", "chapter_code": "Ch16", "title": "Capital Structure & Modigliani-Miller", "exam_weight": 1.5},
        {"course": "Valuation", "chapter_code": "V1", "title": "WACC, UFCF & Terminal Value", "exam_weight": 1.5},
    ]
    picks = edhec_chapters[:6] if len(edhec_chapters) >= 4 else fallback
    slots = [
        (0, "14:00", "15:30", "HIGH", "NONE"),
        (1, "10:00", "11:30", "HIGH", "SPACED"),
        (2, "15:30", "17:00", "HIGH", "NONE"),
        (3, "10:00", "11:30", "NORMAL", "NONE"),
        (4, "14:00", "15:30", "HIGH", "NONE"),
        (5, "10:30", "12:00", "NORMAL", "NONE"),
    ]
    events: list[dict] = [
        {
            "title": "Cartes Anki & Vocabulaire ES/EN",
            "category": "REVISION",
            "subject": "Apprentissage espacé · Presentations & PolyGlot",
            "location": "#learning/apprendre",
            "notes": "Reprise matinale des cartes dues (SM-2) avant le bloc deep work.",
            "start_date": today.isoformat(),
            "start_time": "08:30",
            "end_time": "09:00",
            "priority": "NORMAL",
            "recurrence_type": "WEEKDAYS",
            "source_ref": "seed:rev:anki-daily",
        },
        {
            "title": "Curriculum Quant · CH02 Séries temporelles & GARCH",
            "category": "QUANT",
            "subject": "Learning Quant · Bloc 2",
            "location": "Bureau · Python notebook",
            "notes": "Théorie, dérivation stationnarité / volatilité réalisée et exercice de backtest.",
            "start_date": (today + timedelta(days=1)).isoformat(),
            "start_time": "17:30",
            "end_time": "19:00",
            "priority": "NORMAL",
            "recurrence_type": "WEEKLY",
            "recurrence_days": f"{(today + timedelta(days=1)).weekday()},{(today + timedelta(days=4)).weekday()}",
            "source_ref": "seed:rev:quant-ch02",
        },
        {
            "title": "Revue hebdomadaire desk macro & thèses",
            "category": "TRADING",
            "subject": "Weekly Macro & Watchlist FX/Taux",
            "location": "#macro/weekly",
            "notes": "Audit des positions FTMO, calibration Polymarket/centraux et rotation des paires.",
            "start_date": (today + timedelta(days=(6 - today.weekday()) % 7)).isoformat(),
            "start_time": "18:00",
            "end_time": "19:30",
            "priority": "HIGH",
            "recurrence_type": "WEEKLY",
            "recurrence_days": "6",
            "source_ref": "seed:rev:weekly-macro",
        },
    ]
    for ch, (offset, st, et, prio, rtype) in zip(picks, slots):
        code = ch.get("chapter_code") or ""
        course = ch.get("course") or "EDHEC"
        title_txt = ch.get("title") or "Chapitre"
        w = ch.get("exam_weight")
        bp = ch.get("blank_page_pct")
        meta = [f"Poids examen {w}" if w else "", f"page blanche {bp} %" if bp is not None else ""]
        events.append({
            "title": f"Révision EDHEC · {course} {code}",
            "category": "EDHEC",
            "subject": f"{course} · {code} {title_txt}".strip(),
            "location": "Bureau · Méthode page blanche",
            "notes": " · ".join(x for x in meta if x) or "Restitution feuille blanche puis correction ciblée.",
            "start_date": (today + timedelta(days=offset)).isoformat(),
            "start_time": st,
            "end_time": et,
            "priority": prio,
            "recurrence_type": rtype,
            "source_ref": f"seed:rev:edhec:{course}:{code}",
        })
    return events


def _ensure_seeded() -> None:
    now = store.now_utc()
    today = date.today()
    with store._LOCK, _con() as con:
        done = con.execute("SELECT 1 FROM agenda_meta WHERE key = 'seeded_v1'").fetchone()
        if done:
            return
        existing = con.execute("SELECT COUNT(*) FROM agenda_events").fetchone()[0]
        if existing > 0:
            con.execute("INSERT OR IGNORE INTO agenda_meta(key, value) VALUES ('seeded_v1', ?)", (now,))
            return
    # Collecte hors verrou DB (horacle_os.overview peut lire un autre SQLite en ro)
    defaults = _revision_defaults(today)
    with store._LOCK, _con() as con:
        if con.execute("SELECT 1 FROM agenda_meta WHERE key = 'seeded_v1'").fetchone():
            return
        for item in defaults:
            con.execute(
                """INSERT OR IGNORE INTO agenda_events
                   (title, category, subject, location, notes, start_date, end_date, start_time, end_time,
                    all_day, priority, status, recurrence_type, recurrence_interval, recurrence_days,
                    source_ref, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    item["title"], item.get("category", "REVISION"), item.get("subject", ""),
                    item.get("location", ""), item.get("notes", ""), item["start_date"], item["start_date"],
                    item["start_time"], item["end_time"], 0, item.get("priority", "NORMAL"), "PLANNED",
                    item.get("recurrence_type", "NONE"), 1, item.get("recurrence_days", ""),
                    item["source_ref"], now, now,
                ),
            )
        con.execute("INSERT OR IGNORE INTO agenda_meta(key, value) VALUES ('seeded_v1', ?)", (now,))


def import_revisions() -> dict:
    """Importe les chapitres EDHEC prioritaires (Horacle OS) et sujets à cartes dues (Learning)."""
    _ensure_seeded()
    today = date.today()
    hos = horacle_os.overview()
    lh = learn_hub.overview()
    candidates: list[dict] = []

    if hos.get("ok"):
        chapters = sorted(
            (hos.get("edhec") or {}).get("chapters") or [],
            key=lambda c: (c.get("mastery_level") if c.get("mastery_level") is not None else 9,
                           -(c.get("exam_weight") or 1.0)),
        )
        for i, ch in enumerate(chapters[:8]):
            course = ch.get("course") or "EDHEC"
            code = ch.get("chapter_code") or f"C{i+1}"
            candidates.append({
                "title": f"Révision EDHEC · {course} {code}",
                "category": "EDHEC",
                "subject": f"{course} · {code} {ch.get('title') or ''}".strip(),
                "location": "Bureau · Page blanche",
                "notes": f"Maîtrise {ch.get('mastery_level')}/5 · Poids {ch.get('exam_weight')} · Page blanche {ch.get('blank_page_pct')}%",
                "start_date": (today + timedelta(days=i % 7)).isoformat(),
                "start_time": "14:00" if i % 2 == 0 else "16:00",
                "end_time": "15:30" if i % 2 == 0 else "17:30",
                "priority": "HIGH" if (ch.get("mastery_level") or 0) <= 1 else "NORMAL",
                "recurrence_type": "SPACED" if (ch.get("mastery_level") or 0) == 0 else "NONE",
                "source_ref": f"hos:edhec:{course}:{code}",
            })

    for j, t in enumerate([x for x in (lh.get("topics") or []) if x.get("n_due", 0) > 0][:4]):
        candidates.append({
            "title": f"Révision Learning · {t['title']}",
            "category": "QUANT" if "quant" in (t.get("domain") or "").lower() else "REVISION",
            "subject": f"{t.get('domain') or 'Learning'} · {t['n_due']} cartes dues",
            "location": "#learning/apprendre",
            "notes": t.get("why") or "",
            "start_date": (today + timedelta(days=j)).isoformat(),
            "start_time": "09:15",
            "end_time": "09:45",
            "priority": "HIGH" if t["n_due"] >= 20 else "NORMAL",
            "recurrence_type": "NONE",
            "source_ref": f"learn:topic:{t['id']}",
        })

    now = store.now_utc()
    inserted = 0
    with store._LOCK, _con() as con:
        for c in candidates:
            cur = con.execute(
                """INSERT OR IGNORE INTO agenda_events
                   (title, category, subject, location, notes, start_date, end_date, start_time, end_time,
                    all_day, priority, status, recurrence_type, recurrence_interval, recurrence_days,
                    source_ref, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    c["title"][:300], c["category"], c["subject"][:200], c["location"][:200],
                    c["notes"][:4000], c["start_date"], c["start_date"], c["start_time"], c["end_time"],
                    0, c["priority"], "PLANNED", c["recurrence_type"], 1, "",
                    c["source_ref"], now, now,
                ),
            )
            inserted += cur.rowcount
    return {"ok": True, "inserted": inserted, "candidates": len(candidates)}


# ── lectures & CRUD ──────────────────────────────────────────────────────────

def view(start: str | None = None, end: str | None = None, category: str | None = None) -> dict:
    _ensure_seeded()
    today = date.today()
    s_iso = _day(start, "start") or (today - timedelta(days=7)).isoformat()
    e_iso = _day(end, "end") or (today + timedelta(days=35)).isoformat()
    s_d, e_d = date.fromisoformat(s_iso), date.fromisoformat(e_iso)
    if e_d < s_d:
        raise ValueError("end doit être postérieur à start")
    cat = _pick(category, CATEGORIES, "category", "REVISION") if category else None

    with store._LOCK, _con() as con:
        _sync_missing_tasks(con, store.now_utc())
        all_raw = _rows(con, "SELECT * FROM agenda_events ORDER BY start_date, all_day DESC, start_time, id")
        sql = "SELECT * FROM agenda_events"
        args: list = []
        if cat:
            sql += " WHERE category = ?"
            args.append(cat)
        sql += " ORDER BY start_date, all_day DESC, start_time, id"
        raw_rows = _rows(con, sql, *args)
        all_events = [_serialize_row(r) for r in all_raw]
        subject_progress = _refresh_subject_goals(con, store.now_utc(), events=all_events)
        logs = _rows(con, "SELECT * FROM agenda_time_logs ORDER BY id DESC LIMIT 100")

    events = [_serialize_row(r) for r in raw_rows]
    week_start_d = today - timedelta(days=today.weekday())
    week_end_d = week_start_d + timedelta(days=6)
    metric_start = min(s_d, week_start_d, today - timedelta(days=30))
    metric_end = max(e_d, week_end_d, today + timedelta(days=30))

    occurrences: list[dict] = []
    metric_occs: list[dict] = []
    for ev in events:
        expanded = _expand_event(ev, metric_start, metric_end)
        metric_occs.extend(expanded)
        occurrences.extend(o for o in expanded if s_iso <= o["start_date"] <= e_iso)
    occurrences.sort(key=lambda o: (o["start_date"], 0 if o["all_day"] else 1, o["start_time"], o["id"]))

    today_iso = today.isoformat()
    week_start = week_start_d.isoformat()
    week_end = week_end_d.isoformat()
    counts = {
        "series": len(events),
        "occurrences": len(occurrences),
        "today": sum(1 for o in metric_occs if o["start_date"] == today_iso and o["status"] != "CANCELLED"),
        "today_open": sum(1 for o in metric_occs if o["start_date"] == today_iso and o["status"] in ("PLANNED", "IN_PROGRESS")),
        "week": sum(1 for o in metric_occs if week_start <= o["start_date"] <= week_end and o["status"] != "CANCELLED"),
        "revisions_upcoming": sum(1 for o in metric_occs if o["start_date"] >= today_iso
                                  and o["category"] in ("REVISION", "EDHEC", "QUANT")
                                  and o["status"] in ("PLANNED", "IN_PROGRESS")),
        "overdue": sum(1 for o in metric_occs if o["start_date"] < today_iso and o["status"] in ("PLANNED", "IN_PROGRESS")),
    }
    subjects = sorted({ev["subject"] for ev in events if ev["subject"]})
    tot_act = sum(int(x["actual_min"]) for x in logs)
    tot_est = sum(int(x["estimated_min"]) for x in logs)
    tot_items = sum(int(x["tasks_done"]) for x in logs)
    by_cat: dict[str, dict] = {}
    for x in logs:
        c = x["category"] or "AUTRE"
        b = by_cat.setdefault(c, {"sessions": 0, "actual_min": 0, "estimated_min": 0, "tasks_done": 0})
        b["sessions"] += 1
        b["actual_min"] += int(x["actual_min"])
        b["estimated_min"] += int(x["estimated_min"])
        b["tasks_done"] += int(x["tasks_done"])
    for b in by_cat.values():
        b["avg_min"] = round(b["actual_min"] / b["sessions"], 1) if b["sessions"] else None
        b["pace_ratio"] = round(b["actual_min"] / b["estimated_min"], 2) if b["estimated_min"] else None

    efficiency = {
        "sessions_logged": len(logs),
        "total_actual_min": tot_act,
        "total_estimated_min": tot_est,
        "avg_session_min": round(tot_act / len(logs), 1) if logs else None,
        "avg_estimated_min": round(tot_est / len(logs), 1) if logs else None,
        "pace_ratio": round(tot_act / tot_est, 2) if tot_est else None,
        "avg_per_subtask_min": round(tot_act / tot_items, 1) if tot_items else None,
        "by_category": by_cat,
        "recent_logs": logs[:10],
    }
    return {
        "ok": True,
        "today": today_iso,
        "start": s_iso,
        "end": e_iso,
        "occurrences": occurrences,
        "events": events,
        "counts": counts,
        "subjects": subjects,
        "efficiency": efficiency,
        "subject_progress": subject_progress,
    }


def _normalized_payload(b: dict, base: dict | None = None) -> dict:
    """Valide et normalise les champs d'un événement pour création ou mise à jour."""
    cur = base or {}
    upd = base is not None and b.get("scope") != "occurrence"
    vals: dict = {}

    if not upd or "title" in b:
        vals["title"] = _text(b.get("title") if "title" in b else cur.get("title"), "title", 300)
    if not upd or "category" in b:
        vals["category"] = _pick(b.get("category") if "category" in b else cur.get("category"), CATEGORIES, "category", "REVISION")
    if not upd or "priority" in b:
        vals["priority"] = _pick(b.get("priority") if "priority" in b else cur.get("priority"), PRIORITIES, "priority", "NORMAL")
    if not upd or "status" in b:
        vals["status"] = _pick(b.get("status") if "status" in b else cur.get("status"), STATUSES, "status", "PLANNED")
    for k, lim in (("subject", 200), ("location", 200), ("notes", 10000)):
        if not upd or k in b:
            vals[k] = str(b.get(k) if k in b else cur.get(k, "") or "").strip()[:lim]
    if "checklist" in b or not upd:
        vals["checklist"] = json.dumps(_parse_checklist(b.get("checklist") if "checklist" in b else cur.get("checklist", [])))
    if "actual_min" in b:
        raw_act = b.get("actual_min")
        vals["actual_min"] = None if raw_act in (None, "") else max(0, min(1440, int(raw_act)))

    s_date = _day(b.get("start_date") if "start_date" in b else cur.get("start_date"), "start_date", required=True)
    raw_end = b.get("end_date") if "end_date" in b else cur.get("end_date")
    e_date = _day(raw_end, "end_date") or s_date
    if e_date < s_date:
        raise ValueError("end_date doit être >= start_date")
    vals["start_date"] = s_date
    vals["end_date"] = e_date

    all_day = bool(b.get("all_day")) if "all_day" in b else bool(cur.get("all_day"))
    vals["all_day"] = 1 if all_day else 0
    s_time = _time(b.get("start_time") if "start_time" in b else cur.get("start_time"), "start_time", "09:00")
    e_time = _time(b.get("end_time") if "end_time" in b else cur.get("end_time"), "end_time", "10:00")
    if not all_day and s_date == e_date and _minutes(e_time) <= _minutes(s_time):
        raise ValueError("end_time doit être après start_time")
    vals["start_time"] = s_time
    vals["end_time"] = e_time

    rtype = _pick(
        b.get("recurrence_type") if "recurrence_type" in b else cur.get("recurrence_type"),
        RECURRENCES, "recurrence_type", "NONE",
    )
    vals["recurrence_type"] = rtype
    ivl_raw = b.get("recurrence_interval") if "recurrence_interval" in b else cur.get("recurrence_interval", 1)
    try:
        ivl = int(ivl_raw or 1)
    except (TypeError, ValueError) as exc:
        raise ValueError("recurrence_interval : entier attendu") from exc
    vals["recurrence_interval"] = max(1, min(365, ivl))

    if "recurrence_days" in b or not upd:
        vals["recurrence_days"] = _parse_days(b.get("recurrence_days"))
    else:
        vals["recurrence_days"] = _parse_days(cur.get("recurrence_days"))

    r_end = _day(b.get("recurrence_end") if "recurrence_end" in b else cur.get("recurrence_end"), "recurrence_end")
    if r_end and r_end < s_date:
        raise ValueError("recurrence_end doit être >= start_date")
    vals["recurrence_end"] = r_end

    cnt_raw = b.get("recurrence_count") if "recurrence_count" in b else cur.get("recurrence_count")
    if cnt_raw in (None, ""):
        vals["recurrence_count"] = None
    else:
        try:
            cnt = int(cnt_raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("recurrence_count : entier >= 1 attendu") from exc
        if cnt < 1 or cnt > 500:
            raise ValueError("recurrence_count : entre 1 et 500")
        vals["recurrence_count"] = cnt
    return vals


def save_event(b: dict) -> dict:
    _ensure_seeded()
    now = store.now_utc()
    eid = b.get("id")
    scope = str(b.get("scope") or "series").lower()
    occ_date = _day(b.get("occurrence_date"), "occurrence_date") if b.get("occurrence_date") else None

    with store._LOCK, _con() as con:
        if eid:
            row = con.execute("SELECT * FROM agenda_events WHERE id = ?", (int(eid),)).fetchone()
            if not row:
                raise KeyError(eid)
            cur = _serialize_row(dict(row))
            if scope == "occurrence" and cur["recurrence_type"] != "NONE" and occ_date:
                excluded = _json_list(row["excluded_dates"])
                if occ_date not in excluded:
                    excluded.append(occ_date)
                con.execute("UPDATE agenda_events SET excluded_dates = ?, updated_at = ? WHERE id = ?",
                            (json.dumps(sorted(excluded)), now, int(eid)))
                detached_input = {**b, "recurrence_type": "NONE", "recurrence_end": None,
                                  "recurrence_count": None, "recurrence_days": ""}
                if "start_date" not in b:
                    detached_input["start_date"] = occ_date
                if "end_date" not in b:
                    span = (date.fromisoformat(cur["end_date"]) - date.fromisoformat(cur["start_date"])).days
                    detached_input["end_date"] = (date.fromisoformat(detached_input["start_date"]) + timedelta(days=span)).isoformat()
                vals = _normalized_payload(detached_input, base=cur)
                cols = ", ".join(vals)
                new_id = con.execute(
                    f"INSERT INTO agenda_events ({cols}, created_at, updated_at) VALUES ({', '.join('?' * len(vals))}, ?, ?)",
                    (*vals.values(), now, now),
                ).lastrowid
                saved = _serialize_row(dict(con.execute("SELECT * FROM agenda_events WHERE id = ?", (new_id,)).fetchone()))
                _sync_task_for_event(con, saved, now)
                _refresh_subject_goals(con, now)
                return {"ok": True, "event": saved, "detached_from": int(eid)}

            vals = _normalized_payload(b, base=cur)
            sets = ", ".join(f"{k} = ?" for k in vals)
            con.execute(f"UPDATE agenda_events SET {sets}, updated_at = ? WHERE id = ?", (*vals.values(), now, int(eid)))
            saved = _serialize_row(dict(con.execute("SELECT * FROM agenda_events WHERE id = ?", (int(eid),)).fetchone()))
            _sync_task_for_event(con, saved, now)
            _refresh_subject_goals(con, now)
            return {"ok": True, "event": saved}

        vals = _normalized_payload(b, base=None)
        cols = ", ".join(vals)
        new_id = con.execute(
            f"INSERT INTO agenda_events ({cols}, created_at, updated_at) VALUES ({', '.join('?' * len(vals))}, ?, ?)",
            (*vals.values(), now, now),
        ).lastrowid
        saved = _serialize_row(dict(con.execute("SELECT * FROM agenda_events WHERE id = ?", (new_id,)).fetchone()))
        _sync_task_for_event(con, saved, now)
        _refresh_subject_goals(con, now)
        return {"ok": True, "event": saved}


def toggle_done(event_id: int, occurrence_date: str | None = None) -> dict:
    now = store.now_utc()
    occ = _day(occurrence_date, "occurrence_date") if occurrence_date else None
    with store._LOCK, _con() as con:
        row = con.execute("SELECT * FROM agenda_events WHERE id = ?", (event_id,)).fetchone()
        if not row:
            raise KeyError(event_id)
        if row["recurrence_type"] != "NONE" and occ:
            done_dates = _json_list(row["done_dates"])
            if occ in done_dates:
                done_dates = [d for d in done_dates if d != occ]
                new_status = row["status"]
            else:
                done_dates = sorted({*done_dates, occ})
                new_status = "DONE"
            con.execute("UPDATE agenda_events SET done_dates = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(done_dates), now, event_id))
            _refresh_subject_goals(con, now)
            return {"ok": True, "id": event_id, "occurrence_date": occ, "status": new_status}

        new_status = "PLANNED" if row["status"] == "DONE" else "DONE"
        cl = _parse_checklist(row["checklist"])
        if new_status == "DONE" and cl:
            cl = [{**x, "done": True} for x in cl]
        con.execute("UPDATE agenda_events SET status = ?, checklist = ?, updated_at = ? WHERE id = ?",
                    (new_status, json.dumps(cl), now, event_id))
        saved = _serialize_row(dict(con.execute("SELECT * FROM agenda_events WHERE id = ?", (event_id,)).fetchone()))
        _sync_task_for_event(con, saved, now)
        _refresh_subject_goals(con, now)
        return {"ok": True, "id": event_id, "status": new_status}


def move_event(event_id: int, new_date: str, start_time: str | None = None, end_time: str | None = None,
               scope: str = "series", occurrence_date: str | None = None) -> dict:
    target_d = _day(new_date, "start_date", required=True)
    occ = _day(occurrence_date, "occurrence_date") if occurrence_date else None
    with store._LOCK, _con() as con:
        row = con.execute("SELECT * FROM agenda_events WHERE id = ?", (event_id,)).fetchone()
        if not row:
            raise KeyError(event_id)
        cur = _serialize_row(dict(row))

    dur_min = max(15, _minutes(cur["end_time"]) - _minutes(cur["start_time"]))
    st = _time(start_time, "start_time") if start_time else cur["start_time"]
    if end_time:
        et = _time(end_time, "end_time")
    elif start_time:
        et = _fmt_minutes(_minutes(st) + dur_min)
        if _minutes(et) <= _minutes(st):
            et = "23:59"
    else:
        et = cur["end_time"]

    span_days = (date.fromisoformat(cur["end_date"]) - date.fromisoformat(cur["start_date"])).days
    end_d = (date.fromisoformat(target_d) + timedelta(days=span_days)).isoformat()
    payload = {
        "id": event_id,
        "scope": "occurrence" if (cur["recurrence_type"] != "NONE" and scope == "occurrence" and occ) else "series",
        "occurrence_date": occ,
        "start_date": target_d,
        "end_date": end_d,
        "start_time": st,
        "end_time": et,
    }
    return save_event(payload)


def delete_event(event_id: int, scope: str = "series", occurrence_date: str | None = None) -> dict:
    occ = _day(occurrence_date, "occurrence_date") if occurrence_date else None
    now = store.now_utc()
    with store._LOCK, _con() as con:
        row = con.execute("SELECT * FROM agenda_events WHERE id = ?", (event_id,)).fetchone()
        if not row:
            raise KeyError(event_id)
        if scope == "occurrence" and row["recurrence_type"] != "NONE" and occ:
            excluded = sorted({*_json_list(row["excluded_dates"]), occ})
            con.execute("UPDATE agenda_events SET excluded_dates = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(excluded), now, event_id))
            return {"ok": True, "id": event_id, "excluded_date": occ}
        con.execute("DELETE FROM perso_tasks WHERE agenda_event_id = ?", (event_id,))
        con.execute("DELETE FROM agenda_events WHERE id = ?", (event_id,))
        _refresh_subject_goals(con, now)
        return {"ok": True, "id": event_id, "deleted": True}


def update_checklist(event_id: int, action: str, item_id: str | None = None, text: str = "", items: list | None = None) -> dict:
    """Met à jour la todo list d'une séance (toggle, add, edit, delete, replace)."""
    now = store.now_utc()
    with store._LOCK, _con() as con:
        row = con.execute("SELECT * FROM agenda_events WHERE id = ?", (event_id,)).fetchone()
        if not row:
            raise KeyError(event_id)
        cl = _parse_checklist(row["checklist"])
        if action == "replace" and items is not None:
            cl = _parse_checklist(items)
        elif action == "add":
            t = _text(text, "text", 300)
            max_n = 0
            for x in cl:
                if str(x["id"]).startswith("c") and str(x["id"])[1:].isdigit():
                    max_n = max(max_n, int(str(x["id"])[1:]))
            cl.append({"id": f"c{max_n + 1}", "text": t, "done": False})
        elif action == "toggle":
            for x in cl:
                if x["id"] == item_id:
                    x["done"] = not x["done"]
                    break
        elif action == "edit":
            t = _text(text, "text", 300)
            for x in cl:
                if x["id"] == item_id:
                    x["text"] = t
                    break
        elif action == "delete":
            cl = [x for x in cl if x["id"] != item_id]
        else:
            raise ValueError("action : toggle | add | edit | delete | replace")
        new_status = row["status"]
        if cl and row["recurrence_type"] == "NONE":
            if all(x.get("done") for x in cl):
                new_status = "DONE"
            elif new_status == "DONE" and any(not x.get("done") for x in cl):
                new_status = "IN_PROGRESS"
        con.execute("UPDATE agenda_events SET checklist = ?, status = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(cl), new_status, now, event_id))
        saved = _serialize_row(dict(con.execute("SELECT * FROM agenda_events WHERE id = ?", (event_id,)).fetchone()))
        _sync_task_for_event(con, saved, now)
        _refresh_subject_goals(con, now)
    return {"ok": True, "id": event_id, "checklist": cl, "status": new_status}


def log_session_time(event_id: int, actual_min: int, occurrence_date: str | None = None, mark_done: bool = False) -> dict:
    """Enregistre la durée réelle passée sur une séance et met à jour les métriques de vitesse."""
    mins = max(1, min(1440, int(actual_min)))
    now = store.now_utc()
    with store._LOCK, _con() as con:
        row = con.execute("SELECT * FROM agenda_events WHERE id = ?", (event_id,)).fetchone()
        if not row:
            raise KeyError(event_id)
        ev = _serialize_row(dict(row))
        occ = _day(occurrence_date, "occurrence_date") if occurrence_date else ev["start_date"]
        cl = ev["checklist"]
        done_n = sum(1 for x in cl if x.get("done"))
        new_actual = (ev["actual_min"] or 0) + mins
        con.execute("UPDATE agenda_events SET actual_min = ?, updated_at = ? WHERE id = ?", (new_actual, now, event_id))
        con.execute(
            """INSERT INTO agenda_time_logs(event_id, occurrence_date, category, subject, estimated_min,
                                            actual_min, tasks_done, tasks_total, logged_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (event_id, occ, ev["category"], ev["subject"], ev["duration_min"], mins, done_n, len(cl), now),
        )
    if mark_done and ev["status"] != "DONE":
        toggle_done(event_id, occ)
    return {"ok": True, "id": event_id, "actual_min": new_actual, "logged_min": mins}


def export_ics(start: str | None = None, end: str | None = None) -> str:
    """Exporte les occurrences de la fenêtre au format iCalendar (.ics)."""
    data = view(start=start, end=end)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Horacle Orchestrator//Agenda//FR",
        "CALSCALE:GREGORIAN",
    ]
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    for o in data["occurrences"]:
        if o["status"] == "CANCELLED":
            continue
        lines.append("BEGIN:VEVENT")
        lines.append(f"UID:horacle-agenda-{o['id']}-{o['occurrence_date']}@local")
        lines.append(f"DTSTAMP:{stamp}")
        if o["all_day"]:
            d0 = o["start_date"].replace("-", "")
            d1 = (date.fromisoformat(o["end_date"]) + timedelta(days=1)).isoformat().replace("-", "")
            lines.append(f"DTSTART;VALUE=DATE:{d0}")
            lines.append(f"DTEND;VALUE=DATE:{d1}")
        else:
            s = o["start_date"].replace("-", "") + "T" + o["start_time"].replace(":", "") + "00"
            e = o["end_date"].replace("-", "") + "T" + o["end_time"].replace(":", "") + "00"
            lines.append(f"DTSTART:{s}")
            lines.append(f"DTEND:{e}")
        summary = o["title"].replace("\n", " ")
        lines.append(f"SUMMARY:{summary}")
        desc = " — ".join(x for x in (o["subject"], o["notes"]) if x).replace("\n", "\\n")
        if desc:
            lines.append(f"DESCRIPTION:{desc}")
        if o["location"]:
            lines.append(f"LOCATION:{o['location'].replace(chr(10), ' ')}")
        lines.append(f"CATEGORIES:{o['category']}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
