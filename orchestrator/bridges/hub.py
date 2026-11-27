"""Horacle Hub : API FastAPI sur :8000. Modèles (`/api/models`, `/api/status/{id}`, `/api/refresh/{id}`)
et daily macro (`/api/daily_digest`). Accès admin local via `HH_LOCAL_ADMIN=1` côté Hub (boucle locale)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import httpx

from . import cached, safe

BASE = "http://127.0.0.1:8000"
TIMEOUT = 8.0


def _get(path: str, **params):
    r = httpx.get(f"{BASE}{path}", params=params, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


@safe
def models() -> dict:
    lst = _get("/api/models")

    def status(m):
        try:
            return _get(f"/api/status/{m['id']}")
        except httpx.HTTPError as e:
            return {"status": "error", "ref": type(e).__name__}

    with ThreadPoolExecutor(8) as ex:
        sts = list(ex.map(status, lst))
    out = []
    for m, st in zip(lst, sts):
        out.append({
            "id": m["id"], "name": m.get("name"), "version": m.get("version"),
            "description": (m.get("description") or "")[:240],
            "status": st.get("status"), "computed_at": st.get("computed_at"),
            "cache_age_hours": st.get("cache_age_hours"), "error": st.get("ref"),
        })
    return {"ok": True, "models": out}


@safe
def refresh(model_id: str) -> dict:
    # Le Hub calcule en tâche de fond : la réponse revient tout de suite avec status=computing.
    r = httpx.post(f"{BASE}/api/refresh/{model_id}", timeout=TIMEOUT)
    r.raise_for_status()
    body = r.json()
    return {"ok": True, "model": model_id, "status": body.get("status", "ok") if isinstance(body, dict) else "ok"}


def _strip_md(s: str) -> str:
    return s.replace("**", "").replace("`", "")


@safe
@cached(600)
def daily_macro() -> dict:
    d = _get("/api/daily_digest")
    rep = d.get("report") or {}
    parsed = rep.get("parsed") or {}
    sections = []
    for sec in (parsed.get("sections") or [])[:4]:
        sections.append({"title": sec.get("title"),
                         "callouts": [_strip_md(c) for c in (sec.get("callouts") or [])][:4]})
    theses = rep.get("theses") or rep.get("hub_theses") or []
    if isinstance(theses, dict):
        theses = list(theses.values())
    return {"ok": True, "date": rep.get("date"), "title": parsed.get("title"), "subtitle": parsed.get("subtitle"),
            "sections": sections, "n_theses": len(theses) if isinstance(theses, list) else None}
