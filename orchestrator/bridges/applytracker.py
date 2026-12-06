"""Apply Tracker (AlphaTracker, `~/Documents/apply_tracker_H`) : API FastAPI sur :8002.

Lecture : `/api/analytics` (candidatures), `/api/digest` (offres scorées), `/api/applications`.
Action : `POST /api/sync` (relève des offres), déclenchée par l'actualisation commune.
"""

from __future__ import annotations

from .. import httpclient as httpx
from . import cached, git_log, safe

BASE = "http://127.0.0.1:8002"
REPO = "/Users/leolombardini/Documents/apply_tracker_H"
TIMEOUT = 10.0


def _get(path: str, **params):
    r = httpx.get(f"{BASE}{path}", params=params, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def _offer(x: dict) -> dict:
    o = x.get("offer") or {}
    return {
        "id": o.get("id"), "title": o.get("title"), "company": o.get("company"), "desk": o.get("desk"),
        "location": o.get("location"), "contract": o.get("contract_type"), "start": o.get("start_date"),
        "url": o.get("url"), "source": o.get("source"), "posted": o.get("date_posted"),
        "score": x.get("qwen_score"), "fresh": x.get("freshness_label"), "platform": x.get("ats_platform"),
        "login": x.get("login_required"), "reasons": (x.get("match_reasons") or [])[:3],
    }


@safe
@cached(120, swr=900)
def overview() -> dict:
    from pathlib import Path

    an = _get("/api/analytics")
    dg = _get("/api/digest")
    apps = _get("/api/applications")
    return {
        "ok": True,
        "analytics": an,
        "engine": dg.get("engine_name"), "ollama": dg.get("ollama_active"),
        "target": dg.get("target_start_period"),
        "total_offers": dg.get("total_available"), "new_offers": dg.get("new_in_window_count"),
        "window_days": dg.get("window_days"), "no_login": dg.get("no_login_count"),
        "follow_ups": dg.get("follow_up_alerts_count"), "interviews": dg.get("active_interviews_count"),
        "platforms": dict(sorted((dg.get("platform_counts") or {}).items(), key=lambda kv: -kv[1])),
        "top": [_offer(x) for x in (dg.get("top_qwen_picks") or [])[:12]],
        "gems": [_offer(x) for x in (dg.get("serendipity_gems") or [])[:8]],
        "latest": [_offer(x) for x in (dg.get("latest_offers") or [])[:10]],
        "applications": [{k: a.get(k) for k in ("id", "company", "job_title", "desk", "status", "applied_date",
                                                 "follow_up_date", "interview_date", "application_url")}
                         for a in apps],
        "git": git_log(Path(REPO), 5),
    }


@safe
def sync() -> dict:
    """Relève des offres exposée par l'API (flux ATS, vérification des liens, scoring) : peut durer plusieurs minutes."""
    r = httpx.post(f"{BASE}/api/sync", timeout=900)
    r.raise_for_status()
    body = r.json()
    return {"ok": True, "result": {k: v for k, v in body.items() if not isinstance(v, (list, dict))} if isinstance(body, dict) else body}
