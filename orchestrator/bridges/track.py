"""Track Record (`~/Projets/Horacle Track Record`) : API :8840, vérité du live (relevés MT5 du VPS).

Lecture seule. Les chiffres sont ceux du Track Record, tels quels : l'orchestrateur ne recalcule rien.
API éteinte : dernière lecture gardée dans `data/cache/track_status.json`, servie avec son âge.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from .. import httpclient as httpx
from ..registry import DATA_DIR
from . import cached, git_log, safe

BASE = "http://127.0.0.1:8840"
REPO = Path("/Users/leolombardini/Projets/Horacle Track Record")
CACHE = DATA_DIR / "cache" / "track_status.json"


def _get(path: str, timeout: float = 8.0):
    r = httpx.get(f"{BASE}{path}", timeout=timeout)
    r.raise_for_status()
    return r.json()


@safe
@cached(20)
def overview() -> dict:
    try:
        st = _get("/api/status")
        strat = _get("/api/strategies").get("strategies", [])
        source, at = "live", time.time()
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps({"at": at, "status": st, "strategies": strat}, ensure_ascii=False), "utf-8")
    except httpx.HTTPError as e:
        try:
            c = json.loads(CACHE.read_text("utf-8"))
        except (OSError, ValueError):
            return {"ok": False, "error": f"API Track Record injoignable ({type(e).__name__}) et aucun cache"}
        st, strat, source, at = c["status"], c["strategies"], "cache", c["at"]
    return {"ok": True, "source": source, "read_at": at, "accounts": st.get("accounts", []),
            "missing": st.get("missing", []), "errors": st.get("errors", []), "ingest": st.get("ingest"),
            "ingest_error": st.get("ingest_error"), "strategies": strat, "git": git_log(REPO, 5)}


@safe
def account(login: int) -> dict:
    try:
        return {"ok": True, **_get(f"/api/accounts/{int(login)}")}
    except httpx.HTTPStatusError as e:
        return {"ok": False, "error": f"compte {login} : HTTP {e.response.status_code}"}


@safe
def ingest() -> dict:
    """Relit les relevés MT5 reçus du VPS (action exposée par l'API : POST /api/ingest)."""
    r = httpx.post(f"{BASE}/api/ingest", timeout=120)
    r.raise_for_status()
    body = r.json()
    return {"ok": True, "result": {k: body.get(k) for k in ("accounts", "files", "new", "errors") if k in body} if isinstance(body, dict) else body}
