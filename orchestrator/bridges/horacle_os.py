"""Horacle OS (app macOS Swift) : base SQLite WAL de l'app, ouverte en LECTURE SEULE (`mode=ro`).

L'app est propriétaire du schéma (`SQLiteStore.schemaVersion`). L'orchestrateur n'écrit jamais dedans :
une écriture concurrente d'un autre processus pourrait casser une migration en cours.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from . import cached, git_log, safe

DB = Path(os.path.expanduser("~/Library/Application Support/Horacle OS/horacle.db"))
REPO = Path("/Users/leolombardini/Projets/horacle_ecosystem")


def _con() -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=3)
    con.row_factory = sqlite3.Row
    return con


def _q(con, sql, *args):
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    except sqlite3.OperationalError:
        return []  # table absente dans une version plus ancienne du schéma


def _ratio(con, day: str) -> dict:
    rows = _q(con, """SELECT c.kind AS kind, COUNT(*) AS n FROM time_slots s
                      JOIN time_categories c ON c.id = s.category_id WHERE s.day_key = ? GROUP BY c.kind""", day)
    k = {r["kind"]: r["n"] for r in rows}
    v, w = k.get("VALUE", 0), k.get("WASTE", 0)
    return {"day": day, "value": v, "waste": w, "neutral": k.get("NEUTRAL", 0),
            "logged": sum(k.values()), "ratio": round(v / (v + w), 3) if v + w else None}


@safe
@cached(30, swr=300)
def overview() -> dict:
    if not DB.exists():
        return {"ok": False, "error": f"base absente : {DB}"}
    today = date.today()
    tkey = today.isoformat()
    week = [(today - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    now_epoch = datetime.now(UTC).timestamp()
    with _con() as con:
        ratios = [_ratio(con, d) for d in week]
        cats_today = _q(con, """SELECT c.label AS label, c.kind AS kind, COUNT(*) AS n FROM time_slots s
                                JOIN time_categories c ON c.id = s.category_id WHERE s.day_key = ?
                                GROUP BY c.id ORDER BY n DESC""", tkey)
        tasks_open = _q(con, """SELECT id, title, quadrant, importance, urgency, due_date FROM tasks
                                WHERE status != 'DONE' ORDER BY importance DESC, urgency DESC, due_date LIMIT 12""")
        n_open = _q(con, "SELECT COUNT(*) AS n FROM tasks WHERE status != 'DONE'")
        done_today = _q(con, "SELECT COUNT(*) AS n FROM tasks WHERE status = 'DONE' AND substr(completed_at,1,10) = ?",
                        tkey)
        goals = _q(con, """SELECT id, title, domain, horizon, metric, start_value, target_value, current_value, unit,
                           due_day FROM goals WHERE status = 'ACTIVE' ORDER BY due_day""")
        anki_due = _q(con, """SELECT COUNT(*) AS n FROM anki_cards WHERE card_state != 'NEW'
                              AND ((due_at > 0 AND due_at <= ?) OR (due_at = 0 AND due_date <= ?))""", now_epoch, tkey)
        anki_new = _q(con, "SELECT COUNT(*) AS n FROM anki_cards WHERE card_state = 'NEW'")
        anki_decks = _q(con, """SELECT deck, COUNT(*) AS n, SUM(card_state = 'REVIEW') AS review FROM anki_cards
                                GROUP BY deck ORDER BY n DESC""")
        reviews_today = _q(con, "SELECT COUNT(*) AS n FROM anki_reviews WHERE day_key = ?", tkey)
        quant = _q(con, """SELECT block_id, COUNT(*) AS n, SUM(is_done) AS done FROM quant_learning
                           GROUP BY block_id ORDER BY block_id""")
        quant_titles = _q(con, "SELECT block_id, title FROM quant_learning WHERE kind = 'THEORY'")
        edhec = _q(con, """SELECT course, chapter_code, title, exam_weight, mastery_level, blank_page_pct,
                           next_review_day FROM edhec_chapters ORDER BY course, id""")
        focus = _q(con, """SELECT day_key, SUM(duration_min) AS minutes FROM focus_sessions WHERE day_key >= ?
                           GROUP BY day_key""", week[0])
        checkin = _q(con, "SELECT * FROM daily_checkins WHERE day_key = ?", tkey)
        habits = _q(con, """SELECT h.name AS name, h.pillar AS pillar, h.target_per_week AS target,
                            (SELECT COUNT(*) FROM habit_logs l WHERE l.habit_id = h.id AND l.completed = 1
                             AND l.day_key >= ?) AS done
                            FROM habits h WHERE h.active = 1 ORDER BY h.sort_order""", week[0])

    for g in goals:
        s, t, c = g["start_value"] or 0, g["target_value"], g["current_value"] or 0
        g["progress"] = round(max(0.0, min(1.0, (c - s) / (t - s))), 3) if t not in (None, s) else None
    titles = {r["block_id"]: r["title"] for r in quant_titles}
    for q in quant:
        q["title"] = titles.get(q["block_id"], f"Bloc {q['block_id']}")
    qn = sum(q["n"] for q in quant)
    qd = sum(q["done"] or 0 for q in quant)
    fmap = {r["day_key"]: r["minutes"] for r in focus}
    mastery = [e["mastery_level"] for e in edhec if e["mastery_level"] is not None]
    return {
        "ok": True,
        "today": tkey,
        "ratio_today": ratios[-1],
        "ratio_week": ratios,
        "categories_today": cats_today,
        "tasks": {"open": n_open[0]["n"] if n_open else 0, "done_today": done_today[0]["n"] if done_today else 0,
                  "top": tasks_open},
        "goals": goals,
        "anki": {"due": anki_due[0]["n"] if anki_due else 0, "new": anki_new[0]["n"] if anki_new else 0,
                 "reviews_today": reviews_today[0]["n"] if reviews_today else 0, "decks": anki_decks},
        "quant": {"done": qd, "total": qn, "blocks": quant},
        "edhec": {"chapters": edhec, "mean_mastery": round(sum(mastery) / len(mastery), 2) if mastery else None,
                  "due": [e for e in edhec if e["next_review_day"] and e["next_review_day"] <= tkey]},
        "focus_week": [{"day": d, "minutes": fmap.get(d, 0) or 0} for d in week],
        "checkin": checkin[0] if checkin else None,
        "habits": habits,
        "git": git_log(REPO, 5),
    }
