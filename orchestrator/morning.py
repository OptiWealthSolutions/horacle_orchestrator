"""Routine matinale : lectures obligatoires du jour et avis de Léo (Macro Research › Analyses).

Chaque matin : l'ING Think FX Daily le plus récent, puis les trois meilleurs articles des dernières 24 h du
catalogue Research Platform (une seule pièce par événement, vues signées et banques centrales d'abord). Léo écrit
son avis sur chacun (accord, nuance, désaccord + pourquoi) et tranche les idées clés que les agents proposent. Les
agents lisent le tout par l'outil MCP `morning_brief` avant d'écrire le daily : sans avis, pas de daily.
"""

from __future__ import annotations

import json
from datetime import date

import httpx

from . import store
from .bridges import research

STANCES = ("accord", "nuance", "desaccord")
TOP_N = 3
SIGNED = {"central_bank": 0, "commercial_bank": 0, "fund": 0, "multilateral": 1, "academic": 1}
TYPES = {"cb": 0, "opinion": 0, "research": 1, "data": 1, "policy": 1, "flows": 1, "market": 2}


class Invalid(ValueError):
    pass


def today() -> str:
    return date.today().isoformat()


def _fx_daily() -> dict | None:
    """Dernier ING Think FX Daily (3 jours au plus), lu dans la Research Platform."""
    try:
        r = httpx.get(f"{research.BASE}/mcp/papers_search", timeout=10,
                      params={"source": "ING THINK", "horizon_days": 3, "sort": "date", "limit": 40})
        r.raise_for_status()
        papers = r.json()
        papers = papers.get("papers", []) if isinstance(papers, dict) else papers
    except (httpx.HTTPError, ValueError):
        return None
    for p in papers:
        if str(p.get("title", "")).lower().startswith("fx daily"):
            return {"ref": p.get("ref"), "title": p.get("title"), "source": p.get("source"),
                    "url": p.get("source_url"), "published": p.get("published_date"),
                    "zones": p.get("area") or []}
    return None


def _top(exclude: set[str]) -> list[dict]:
    """Les trois meilleurs articles des dernières 24 h : score, puis vues signées et banques centrales, un par événement."""
    d = research.articles(hours=24)
    if not d.get("ok"):
        return []
    seen_grp, out = set(), []
    arts = [a for a in d.get("articles", []) if a.get("ref") not in exclude and (a.get("score") or 0) >= 60
            and a.get("type") not in ("company", "other")]
    arts.sort(key=lambda a: (-(round(a.get("score") or 0) // 5), SIGNED.get(a.get("category"), 2),
                             TYPES.get(a.get("type"), 3), a.get("source_tier") or 9))
    for a in arts:
        g = a.get("grp") or a.get("ref")
        if g in seen_grp or str(a.get("title", "")).lower().startswith("fx daily"):
            continue
        seen_grp.add(g)
        out.append({"ref": a.get("ref"), "title": a.get("title"), "source": a.get("source"), "url": a.get("url"),
                    "published": a.get("published"), "zones": a.get("zones") or []})
        if len(out) == TOP_N:
            break
    return out


def _reads(day: str) -> list[dict]:
    with store._connect() as con:
        rows = con.execute("SELECT * FROM morning_reads WHERE day=? ORDER BY rank", (day,)).fetchall()
    return [{**dict(r), "zones": json.loads(r["zones"] or "[]")} for r in rows]


def _ideas(day: str) -> list[dict]:
    with store._connect() as con:
        rows = con.execute("SELECT * FROM morning_ideas WHERE day=? ORDER BY id", (day,)).fetchall()
    return [{**dict(r), "refs": json.loads(r["refs"] or "[]")} for r in rows]


def pick(day: str | None = None, force: bool = False) -> int:
    """Choisit les lectures du jour (une seule fois ; `force` remplace celles qui n'ont pas encore d'avis)."""
    day = day or today()
    have = _reads(day)
    if have and not force:
        return 0
    keep = {r["ref"] for r in have if r.get("opinion")}
    picks = []
    fx = _fx_daily()
    if fx and fx["ref"]:
        picks.append(("ing", fx))
    picks += [("top", a) for a in _top(keep | {fx["ref"] if fx else ""})]
    now = store.now_utc()
    with store._LOCK, store._connect() as con:
        con.execute("DELETE FROM morning_reads WHERE day=? AND (opinion IS NULL OR opinion='')", (day,))
        rank = len(keep)
        for slot, a in picks:
            if a["ref"] in keep:
                continue
            rank += 1
            con.execute("INSERT OR IGNORE INTO morning_reads(day,ref,slot,rank,title,source,url,published,zones,updated_at) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (day, a["ref"], slot, 0 if slot == "ing" else rank, a["title"], a.get("source"), a.get("url"),
                         a.get("published"), json.dumps(a.get("zones") or []), now))
    return len(picks)


def brief(day: str | None = None, refresh: bool = False) -> dict:
    """Lectures du jour avec l'avis de Léo, idées clés et leur verdict ; `complete` = tout est tranché."""
    day = day or today()
    if day == today():
        pick(day, force=refresh)
    reads, ideas = _reads(day), _ideas(day)
    done = sum(1 for r in reads if (r.get("opinion") or "").strip())
    idone = sum(1 for i in ideas if i.get("stance"))
    return {"ok": True, "day": day, "reads": reads, "ideas": ideas,
            "progress": {"reads": [done, len(reads)], "ideas": [idone, len(ideas)]},
            "complete": bool(reads) and done == len(reads) and idone == len(ideas),
            "rule": "Avant tout daily : Léo a lu et donné son avis sur chaque lecture et tranché chaque idée clé. "
                    "Un agent reprend ces avis tels quels et dit où il s'en écarte."}


def save_read(day: str, ref: str, opinion: str, stance: str | None) -> dict:
    if stance and stance not in STANCES:
        raise Invalid(f"position : {', '.join(STANCES)}")
    with store._LOCK, store._connect() as con:
        n = con.execute("UPDATE morning_reads SET opinion=?, stance=?, read_at=COALESCE(read_at,?), updated_at=? "
                        "WHERE day=? AND ref=?",
                        ((opinion or "").strip()[:2000], stance, store.now_utc(), store.now_utc(), day, ref)).rowcount
    if not n:
        raise KeyError(ref)
    return brief(day)


def add_idea(text: str, source: str = "agent", refs: list[str] | None = None, day: str | None = None) -> dict:
    text = (text or "").strip()
    if len(text) < 8:
        raise Invalid("idée clé : une phrase au moins")
    day = day or today()
    with store._LOCK, store._connect() as con:
        con.execute("INSERT INTO morning_ideas(day,text,source,refs,created_at) VALUES (?,?,?,?,?)",
                    (day, text[:600], (source or "agent")[:40], json.dumps((refs or [])[:8]), store.now_utc()))
    return brief(day)


def judge_idea(iid: int, stance: str, opinion: str = "") -> dict:
    if stance not in STANCES:
        raise Invalid(f"position : {', '.join(STANCES)}")
    with store._LOCK, store._connect() as con:
        r = con.execute("SELECT day FROM morning_ideas WHERE id=?", (iid,)).fetchone()
        if not r:
            raise KeyError(iid)
        con.execute("UPDATE morning_ideas SET stance=?, opinion=?, updated_at=? WHERE id=?",
                    (stance, (opinion or "").strip()[:1200], store.now_utc(), iid))
    return brief(r["day"])


def days(limit: int = 30) -> list[dict]:
    with store._connect() as con:
        rows = con.execute("SELECT day, count(*) n, sum(CASE WHEN coalesce(opinion,'')<>'' THEN 1 ELSE 0 END) done "
                           "FROM morning_reads GROUP BY day ORDER BY day DESC LIMIT ?", (limit,)).fetchall()
    return [{"day": r["day"], "reads": r["n"], "done": r["done"]} for r in rows]
