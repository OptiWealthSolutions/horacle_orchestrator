"""Horacle Orchestrator — API + UI statique. Boucle locale uniquement (127.0.0.1)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from datetime import date, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import backups, changes, control, digest, drift, health, registry, shots, store
from .bridges import applytracker, facts, horacle_os, hub, proplab, research, thanos, track

log = logging.getLogger("orchestrator")
WEB = Path(__file__).resolve().parents[1] / "web"
REG = registry.load()
DIGEST_HOUR = 7  # le digest du jour se construit seul à partir de 07:00 (heure locale)
CHANGES_EVERY = 300  # journal git + ECOSYSTEM.md toutes les 5 min

_probe_cache: tuple[float, dict] | None = None
_probe_lock = asyncio.Lock()


async def states(max_age: float = 1.5) -> dict[str, dict]:
    """Sonde tout l'écosystème ; mutualisé entre onglets/clients pendant `max_age` secondes."""
    global _probe_cache
    async with _probe_lock:
        if _probe_cache and time.monotonic() - _probe_cache[0] < max_age:
            raw = _probe_cache[1]
        else:
            raw = await health.probe_all(REG)
            _probe_cache = (time.monotonic(), raw)
    return {sid: control.overlay(st) for sid, st in raw.items()}


_drift: dict | None = None
_drift_lock = asyncio.Lock()
_changes_at = 0.0


async def drift_state(max_age: float = 90) -> dict:
    """Écarts (branches, relances, chemins) ; recalculés au plus toutes les `max_age` secondes."""
    global _drift
    async with _drift_lock:
        if _drift is None or time.time() - _drift["at"] > max_age:
            _drift = await asyncio.to_thread(drift.scan, REG, await states(5))
    return _drift


async def _changes_once(why: str = "") -> dict:
    global _changes_at
    _changes_at = time.time()
    new = await asyncio.to_thread(changes.collect, REG)
    d = await drift_state(0)
    wrote = await asyncio.to_thread(changes.write_handbook, REG, d)
    return {"new_commits": new, "handbook_rewritten": wrote}


async def _sampler() -> None:
    while True:
        try:
            raw = await health.probe_all(REG)
            if time.time() - _changes_at > CHANGES_EVERY:
                await _changes_once()
            else:
                await drift_state(50)
            store.add_samples([(sid, st["state"], st["latency_ms"]) for sid, st in raw.items()], REG.retention_days)
            # sauvegarde quotidienne des bases (lecture seule), à partir de backup_hour ou au réveil du Mac
            if datetime.now().hour >= REG.backup_hour and not backups.has_today():
                await _backup_once("automatique")
            # captures des interfaces : une fois par jour (seulement les images de plus de 24 h)
            await _shots_once(raw)
            if datetime.now().hour >= DIGEST_HOUR and store.load_digest(date.today().isoformat()) is None:
                await asyncio.to_thread(digest.build)
                store.log_event("digest", "build", True, "construction automatique")
        except Exception:  # la boucle ne doit jamais mourir
            log.exception("sampler")
        await asyncio.sleep(REG.sample_seconds)


_shots_lock = asyncio.Lock()
_backup_lock = asyncio.Lock()


async def _backup_once(why: str) -> dict:
    if _backup_lock.locked():
        return {"busy": "sauvegarde déjà en cours"}
    async with _backup_lock:
        m = await asyncio.to_thread(backups.run, REG)
    bad = [r for r in m["results"] if not r.get("ok")]
    store.log_event("backup", "run", not bad, f"{why} · {len(m['results']) - len(bad)}/{len(m['results'])} bases"
                    + (" · échecs : " + ", ".join(f"{r['id']} ({r.get('error')})" for r in bad) if bad else ""))
    return m


async def _shots_once(raw: dict, only: str | None = None, force: bool = False) -> dict:
    if _shots_lock.locked():
        return {"busy": "capture déjà en cours"}
    async with _shots_lock:
        return await asyncio.to_thread(shots.capture, REG, raw, only, force)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    store.init()
    task = asyncio.create_task(_sampler())
    yield
    task.cancel()


app = FastAPI(title="Horacle Orchestrator", lifespan=lifespan, docs_url="/api/docs", redoc_url=None)
ALLOWED_ORIGINS = {f"http://127.0.0.1:{REG.port}", f"http://localhost:{REG.port}"}


@app.middleware("http")
async def same_origin_writes(request: Request, call_next):
    # Une page d'un autre port local ne doit pas pouvoir éteindre un serveur (CSRF). Un client sans
    # en-tête Origin (curl, serveur MCP) n'est pas un navigateur : il passe.
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = request.headers.get("origin")
        if origin and origin not in ALLOWED_ORIGINS:
            return JSONResponse({"detail": "origine refusée"}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith(("/static/", "/ui/")):
        response.headers["Cache-Control"] = "no-cache"  # revalidation (ETag) : une modif du front se voit tout de suite
    return response


# ── écosystème ─────────────────────────────────────────────────────────────

def _svc(sid: str) -> registry.Service:
    svc = REG.services.get(sid)
    if not svc:
        raise HTTPException(404, f"service inconnu : {sid}")
    return svc


@app.get("/api/ecosystem")
async def ecosystem():
    st = await states()
    hist = await asyncio.to_thread(store.history, 24, 48)
    projects = []
    for p in REG.projects.values():
        svcs = []
        dp = (_drift or {}).get("projects", {}).get(p.id, {})
        ds = (_drift or {}).get("services", {})
        for s in REG.by_project(p.id):
            svcs.append({"id": s.id, "name": s.name, "kind": s.kind, "control": s.control, "port": s.port,
                         "open": s.open, "label": s.label, "role": s.role, "status": st.get(s.id), "history": hist.get(s.id),
                         "drift": ds.get(s.id)})
        projects.append({"id": p.id, "name": p.name, "tagline": p.tagline, "path": p.path, "repo": p.repo,
                         "branch": p.branch, "services": svcs,
                         "drift": {k: dp.get(k) for k in ("level", "branch", "expected", "dirty", "issues")} if dp else None})
    counts: dict[str, int] = {}
    for s in st.values():
        counts[s["state"]] = counts.get(s["state"], 0) + 1
    return {"now": store.now_utc(), "counts": counts, "projects": projects}


@app.post("/api/services/{sid}/{action}")
async def service_action(sid: str, action: str):
    global _probe_cache
    svc = _svc(sid)
    try:
        detail = await control.act(svc, action)
    except control.ControlError as e:
        raise HTTPException(409, str(e))
    _probe_cache = None
    return {"ok": True, "service": sid, "action": action, "detail": detail}


@app.post("/api/projects/{pid}/{action}")
async def project_action(pid: str, action: str, scope: str = "all"):
    """scope=core : ui + api + app (interrupteur de tuile). scope=all : + outils ; + tâches à l'arrêt.
    Les serveurs de dev ne sont jamais touchés en groupe (ils appartiennent à la session qui les a lancés)."""
    global _probe_cache
    if pid not in REG.projects:
        raise HTTPException(404, f"projet inconnu : {pid}")
    if scope not in ("core", "all"):
        raise HTTPException(400, "scope : core | all")
    # les tâches planifiées ne sont pas « allumées » avec le projet : on ne déclenche pas une ingestion par accident
    targets = [s for s in REG.by_project(pid) if s.role != "dev"
               and (s.is_core or (scope == "all" and (s.role == "tool" or action == "stop")))]
    results = await asyncio.gather(*(control.act(s, action) for s in targets), return_exceptions=True)
    _probe_cache = None
    return {"ok": all(not isinstance(r, Exception) for r in results),
            "results": {s.id: (str(r) if isinstance(r, Exception) else r) for s, r in zip(targets, results)}}


@app.get("/api/services/{sid}/log")
def service_log(sid: str, lines: int = 120):
    return {"service": sid, "log": control.tail_log(_svc(sid), min(lines, 1000))}


@app.get("/api/events")
def events(limit: int = 100):
    return store.events(min(limit, 500))


# ── vues projet ────────────────────────────────────────────────────────────

@app.get("/api/thanos")
def thanos_view(refresh: bool = False):
    return thanos.overview(refresh=refresh)


@app.get("/api/proplab")
def proplab_view(refresh: bool = False):
    return proplab.overview(refresh=refresh)


@app.get("/api/proplab/baskets")
def proplab_baskets(refresh: bool = False):
    return proplab.baskets(refresh=refresh)


@app.get("/api/hub")
def hub_view():
    return {"models": hub.models(), "macro": hub.daily_macro()}


@app.post("/api/hub/refresh/{model_id}")
def hub_refresh(model_id: str):
    res = hub.refresh(model_id)
    store.log_event(f"hub:{model_id}", "refresh", res.get("ok", False), res.get("error") or res.get("status", ""))
    return res


@app.post("/api/hub/refresh-all")
def hub_refresh_all():
    m = hub.models()
    if not m.get("ok"):
        raise HTTPException(502, m.get("error"))
    out = {x["id"]: hub.refresh(x["id"]) for x in m["models"] if x["status"] != "computing"}
    store.log_event("hub:*", "refresh", all(v.get("ok") for v in out.values()), f"{len(out)} modèles")
    return {"ok": True, "results": out}


@app.get("/api/research")
def research_view(refresh: bool = False):
    return {"overview": research.overview(refresh=refresh), "top": research.top_papers(24, 15, refresh=refresh),
            "institutional": research.institutional(3, 15, refresh=refresh),
            "arxiv": research.arxiv_latest(10, refresh=refresh), "board": research.board(7, refresh=refresh),
            "events": research.events(10, refresh=refresh)}


@app.post("/api/research/ingest")
def research_ingest():
    res = research.ingest()
    store.log_event("research", "ingest", res.get("ok", False), str(res.get("result") or res.get("error"))[:300])
    return res


@app.get("/api/apply")
def apply_view(refresh: bool = False):
    return applytracker.overview(refresh=refresh)


@app.get("/api/track")
def track_view(refresh: bool = False):
    return track.overview(refresh=refresh)


@app.get("/api/track/accounts/{login}")
def track_account(login: int):
    return track.account(login)


@app.get("/api/facts")
def facts_view():
    return facts.all_facts()


@app.get("/api/os")
def os_view(refresh: bool = False):
    return horacle_os.overview(refresh=refresh)


# ── captures des interfaces ────────────────────────────────────────────────

@app.get("/api/shots")
def shots_list():
    return shots.listing(REG)


@app.get("/api/shots/{pid}.png")
def shot_png(pid: str):
    if pid not in REG.projects or not shots.path(pid).exists():
        raise HTTPException(404, "pas de capture")
    return FileResponse(shots.path(pid), media_type="image/png", headers={"Cache-Control": "max-age=86400"})


@app.post("/api/shots/refresh")
async def shots_refresh(project: str | None = None):
    if project and project not in REG.projects:
        raise HTTPException(404, f"projet inconnu : {project}")
    res = await _shots_once(await states(0), only=project, force=True)
    store.log_event(f"shots:{project or '*'}", "capture", all(v == "ok" or "hors ligne" in v for v in res.values()),
                    ", ".join(f"{k} {v}" for k, v in res.items())[:300])
    return {"ok": True, "results": res, "shots": shots.listing(REG)}


# ── sauvegardes des bases ──────────────────────────────────────────────────

@app.get("/api/backups")
def backups_view():
    return backups.status(REG)


@app.post("/api/backups/run")
async def backups_run():
    m = await _backup_once("manuelle")
    if "busy" in m:
        raise HTTPException(409, m["busy"])
    return {"ok": all(r.get("ok") for r in m["results"]), "manifest": m}


# ── code : écarts, journal des modifications, ECOSYSTEM.md ─────────────────

@app.get("/api/drift")
async def drift_view(refresh: bool = False):
    return await drift_state(0 if refresh else 90)


@app.get("/api/changes")
async def changes_view():
    return {"ok": True, **await asyncio.to_thread(changes.summary, REG)}


@app.post("/api/changes/refresh")
async def changes_refresh():
    return {"ok": True, **await _changes_once("manuel")}


@app.post("/api/changes/note")
async def changes_note(request: Request):
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400, "JSON attendu")
    pid, text = str(body.get("project", "")), str(body.get("text", "")).strip()
    if pid not in REG.projects and pid != "orchestrator":
        raise HTTPException(400, f"projet inconnu : {pid} ({', '.join(REG.projects)}, orchestrator)")
    if not text:
        raise HTTPException(400, "texte vide")
    n = store.add_note(pid, text, str(body.get("agent", ""))[:40], str(body.get("branch", ""))[:120])
    await asyncio.to_thread(changes.write_handbook, REG, _drift)
    return {"ok": True, "note": n, "handbook": str(changes.HANDBOOK)}


@app.get("/api/handbook", response_class=PlainTextResponse)
def handbook():
    try:
        return changes.HANDBOOK.read_text(encoding="utf-8")
    except OSError:
        raise HTTPException(404, "ECOSYSTEM.md pas encore généré")


# ── digest ─────────────────────────────────────────────────────────────────

@app.get("/api/digest")
def get_digest(day: str | None = None, refresh: bool = False):
    today = date.today().isoformat()
    if day and day != today:
        d = store.load_digest(day)
        if not d:
            raise HTTPException(404, f"pas de digest pour {day}")
        return d
    if not refresh:
        d = store.load_digest(today)
        if d:
            return d
    d = digest.build(refresh=refresh)
    store.log_event("digest", "build", True, "manuel" if refresh else "à la demande")
    return d


@app.get("/api/digest/days")
def digest_days():
    return store.digest_days()


# ── UI ─────────────────────────────────────────────────────────────────────

app.mount("/static", StaticFiles(directory=WEB), name="static")
app.mount("/ui", StaticFiles(directory=WEB.parent / "design" / "horacle-ui", html=True), name="ui")


@app.get("/")
def index():
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})


def serve() -> None:
    import uvicorn

    uvicorn.run("orchestrator.main:app", host=REG.host, port=REG.port, log_level="info", server_header=False)


if __name__ == "__main__":
    serve()
