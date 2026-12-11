"""Mémoire de l'analyse : les briefs du matin du Hub et les lectures des banques centrales, découpés en passages
vectorisés (Ollama local, `qwen3-embedding:0.6b`, le modèle d'EmbeddingProp de Research Platform).

Une analyse ne relit pas tout : `search()` ne rend que les passages assez proches de sa question (similarité
cosinus ≥ MIN_SIM), du plus proche au moins proche. Le brief reste la propriété du Hub (data/intel_brief/) ; ici
seulement son découpage et ses vecteurs, recalculables.

Briefs : un passage par axe, par classe d'actifs et un pour les points à surveiller ; chaque passage garde le texte
des lignes qu'il cite (N, D, M, J, A), pour qu'une relecture retrouve les chiffres sources.
Semaine : `week(end)` rassemble les briefs des 7 jours finissant à `end` (5 jours ouvrés, et le week-end s'il y en a),
matière de la routine hebdomadaire (docs/ROUTINE_HEBDO.md).
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import UTC, date, datetime, timedelta

import numpy as np

from . import httpclient as httpx
from . import store
from .bridges import hub

log = logging.getLogger("orchestrator.memory")

OLLAMA = "http://127.0.0.1:11434"
MODEL = "qwen3-embedding:0.6b"
MIN_SIM = 0.5
EVERY_S = 1800
KINDS = ("brief", "cb", "evidence")


# ---------------------------------------------------------------- vecteurs


def embed(texts: list[str]) -> np.ndarray | None:
    """Vecteurs normés (une ligne par texte), ou None si Ollama est muet."""
    if not texts:
        return np.zeros((0, 0), dtype=np.float32)
    try:
        r = httpx.post(f"{OLLAMA}/api/embed", json={"model": MODEL, "input": [t[:4000] for t in texts]}, timeout=120)
        r.raise_for_status()
        v = np.asarray(r.json()["embeddings"], dtype=np.float32)
    except Exception as e:  # Ollama arrêté ou modèle absent : la mémoire attend
        log.warning("embeddings indisponibles : %s", e)
        return None
    n = np.linalg.norm(v, axis=1, keepdims=True)
    return v / np.where(n == 0, 1, n)


def add(kind: str, cid: str, day: str, title: str, text: str, meta: dict | None = None) -> bool:
    """Range un passage (remplace s'il existe) ; False si les vecteurs sont indisponibles."""
    v = embed([f"{title}\n{text}"])
    if v is None:
        return False
    with store._LOCK, store._connect() as con:
        con.execute("INSERT OR REPLACE INTO memory_chunks(id, kind, day, title, text, meta, vec, model, created_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (cid, kind, day, title[:300], text[:6000], json.dumps(meta or {}, ensure_ascii=False),
                     v[0].tobytes(), MODEL, datetime.now(UTC).isoformat(timespec="seconds")))
    return True


def search(query: str, k: int = 6, kinds: tuple[str, ...] = KINDS, days: int | None = None,
           min_sim: float = MIN_SIM, exclude_day: str | None = None) -> dict:
    """Passages les plus proches de `query` au-dessus du seuil ; rien n'est rendu s'ils sont tous loin."""
    q = embed([query])
    if q is None:
        return {"ok": False, "error": "embeddings indisponibles (Ollama)", "hits": []}
    marks = ",".join("?" * len(kinds))
    sql = f"SELECT id, kind, day, title, text, meta, vec FROM memory_chunks WHERE vec IS NOT NULL AND kind IN ({marks})"
    args: list = list(kinds)
    if days:
        sql += " AND day >= ?"
        args.append((date.today() - timedelta(days=days)).isoformat())
    with store._connect() as con:
        rows = con.execute(sql, args).fetchall()
    rows = [r for r in rows if r["day"] != exclude_day]
    if not rows:
        return {"ok": True, "hits": [], "searched": 0}
    m = np.vstack([np.frombuffer(r["vec"], dtype=np.float32) for r in rows])
    if m.shape[1] != q.shape[1]:
        return {"ok": False, "error": "vecteurs d'un autre modèle : réindexer", "hits": []}
    sims = m @ q[0]
    order = np.argsort(-sims)
    hits = []
    for i in order[: max(k * 3, k)]:
        if sims[i] < min_sim or len(hits) >= k:
            break
        r = rows[i]
        hits.append({"id": r["id"], "kind": r["kind"], "day": r["day"], "title": r["title"], "text": r["text"],
                     "meta": json.loads(r["meta"] or "{}"), "similarity": round(float(sims[i]), 3)})
    return {"ok": True, "hits": hits, "searched": len(rows), "min_sim": min_sim}


# ---------------------------------------------------------------- briefs du Hub


def _brief(day: str | None = None) -> dict:
    try:
        return hub.intel("brief/llm", **({"date": day} if day else {}))
    except Exception as e:  # Hub arrêté
        return {"ok": False, "error": f"{type(e).__name__}: {e}"[:200]}


def _cited(src: dict, ids: list[str]) -> str:
    out = []
    for s in ids or []:
        line = src.get(s)
        if isinstance(line, dict):
            line = line.get("label") or line.get("text") or json.dumps(line, ensure_ascii=False)
        if line:
            out.append(f"[{s}] {str(line)[:300]}")
    return "\n".join(out)


def brief_chunks(b: dict) -> list[dict]:
    """Passages d'un brief : axes, classes, points à surveiller ; avec le texte des lignes citées."""
    day, src = b["date"], b.get("sources") or {}
    out = []
    for i, a in enumerate(b.get("axes") or [], 1):
        out.append({"id": f"brief:{day}:axe{i}", "title": f"Brief du {day} · axe : {a.get('title')}",
                    "text": f"{a.get('text')}\n{_cited(src, a.get('sources'))}".strip(), "meta": {"part": "axe", "sources": a.get("sources")}})
    for c in b.get("classes") or []:
        out.append({"id": f"brief:{day}:{c.get('id')}", "title": f"Brief du {day} · {c.get('label')}",
                    "text": f"{c.get('text')}\n{_cited(src, c.get('sources'))}".strip(), "meta": {"part": "classe", "sources": c.get("sources")}})
    w = b.get("watch") or []
    if w:
        out.append({"id": f"brief:{day}:watch", "title": f"Brief du {day} · à surveiller",
                    "text": "\n".join(f"- {x.get('text')}" for x in w), "meta": {"part": "watch"}})
    return out


def index_briefs(force: bool = False) -> dict:
    """Indexe les briefs du Hub absents de la mémoire. Appeler le brief du jour sans date le fait aussi rédiger
    s'il manque (le Hub le lance au premier passage du matin, week-end compris)."""
    cur = _brief()
    if not cur.get("ok") and not cur.get("dates"):
        return {"ok": False, "error": cur.get("error") or "Hub sans brief"}
    with store._connect() as con:
        done = {r[0] for r in con.execute("SELECT DISTINCT day FROM memory_chunks WHERE kind='brief'")}
    added, days = 0, []
    for day in cur.get("dates") or []:
        if day in done and not force:
            continue
        b = cur if cur.get("date") == day else _brief(day)
        if not b.get("ok") or not b.get("axes"):
            continue
        for c in brief_chunks(b):
            if add("brief", c["id"], day, c["title"], c["text"], c["meta"]):
                added += 1
        days.append(day)
    return {"ok": True, "indexed_days": days, "chunks": added}


def briefs() -> dict:
    """Briefs disponibles (date, titre, axes) : l'historique."""
    cur = _brief()
    out = []
    for day in cur.get("dates") or []:
        b = cur if cur.get("date") == day else _brief(day)
        if b.get("ok"):
            out.append({"date": day, "title": b.get("title"), "axes": [a.get("title") for a in b.get("axes") or []],
                        "written_at": b.get("written_at"), "engine": b.get("engine")})
    return {"ok": True, "briefs": out, "running": cur.get("running"), "last_error": cur.get("last_error")}


def week(end: str | None = None) -> dict:
    """Les briefs des 7 jours finissant à `end` (par défaut aujourd'hui), en texte pour un LLM, du plus ancien au
    plus récent. Matière de la routine hebdomadaire : relier, puis ouvrir analyses et thèses."""
    end_d = date.fromisoformat(end) if end and re.fullmatch(r"\d{4}-\d{2}-\d{2}", end) else date.today()
    days = [(end_d - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    cur = _brief()
    have = set(cur.get("dates") or [])
    parts, used = [], []
    for day in days:
        if day not in have:
            continue
        b = cur if cur.get("date") == day else _brief(day)
        if not b.get("ok"):
            continue
        used.append(day)
        wd = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")[date.fromisoformat(day).weekday()]
        parts.append(f"## Brief du {wd} {day} : {b.get('title') or ''}")
        for c in brief_chunks(b):
            parts.append(f"### {c['title'].split(' · ', 1)[-1]}\n{c['text']}")
    missing = [d for d in days if d not in used and date.fromisoformat(d).weekday() < 5]
    head = (f"Semaine du {days[0]} au {days[-1]} : {len(used)} brief(s)"
            + (f" ; manquants (jours ouvrés) : {', '.join(missing)}" if missing else "") + ".\n"
            "Règle : ne citer que les lignes entre crochets ; aucun autre chiffre.\n")
    return {"ok": True, "from": days[0], "to": days[-1], "days": used, "missing": missing,
            "text": head + "\n\n".join(parts)}


def key(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]
