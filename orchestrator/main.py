"""Horacle Orchestrator — API + UI statique. Boucle locale uniquement (127.0.0.1)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from . import (
    activity,
    agenda,
    alerts,
    analyses,
    analysis_engine,
    apply_reminder,
    backups,
    causal_maps,
    cb_watch,
    changes,
    control,
    digest,
    drift,
    edge,
    evidence,
    freshness,
    github_tracker,
    health,
    learn_hub,
    learning,
    memory,
    morning,
    perso,
    refresh,
    registry,
    scorecard,
    screentime,
    sentinel,
    settings,
    store,
    today,
    track_live,
    vps,
    vps_positions,
)
from .bridges import activity as activity_bridge
from .bridges import (
    applytracker,
    capitalis,
    desk,
    equity,
    facts,
    horacle_os,
    hub,
    live,
    portfolio,
    proplab,
    research,
    thanos,
    track,
)
from .bridges import vps as vps_bridge
from .bridges import world as world_bridge
from .fastjson import FastJSONRoute

log = logging.getLogger("orchestrator")
WEB = Path(__file__).resolve().parents[1] / "web"
REG = registry.load()
causal_maps.RESOLVER = research.cite  # une source RP-xxxxxxxx d'agent devient un lien cliquable
SETTINGS_ERRORS = settings.init(REG)  # Réglages › Variables : data/settings.json par-dessus services.toml
PREVIEW = bool(os.environ.get("HORACLE_PREVIEW"))  # copie de prévisualisation : pas d'actualisation planifiée
DIGEST_HOUR = 7  # le digest du jour se construit seul à partir de 07:00 (heure locale)
CHANGES_EVERY = 300  # journal git + ECOSYSTEM.md toutes les 5 min
DRIFT_EVERY = 300    # écarts git (≈ 0,8 s de CPU par passage) : toutes les 5 min, pas à chaque échantillon
HISTORY_TTL = 60     # la bande 24 h ne change qu'à chaque échantillon (60 s)
_hist_cache: tuple[float, dict] | None = None


def history_cached() -> dict:
    global _hist_cache
    if _hist_cache is None or time.monotonic() - _hist_cache[0] > HISTORY_TTL:
        _hist_cache = (time.monotonic(), store.history(24, 48))
    return _hist_cache[1]

_probe_cache: tuple[float, dict] | None = None
_probe_lock = asyncio.Lock()


async def states(max_age: float = 8.0) -> dict[str, dict]:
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
            global _probe_cache
            async with _probe_lock:
                raw = await health.probe_all(REG)
                _probe_cache = (time.monotonic(), raw)  # l'UI réutilise cette sonde
            if time.time() - _changes_at > CHANGES_EVERY:
                await _changes_once()
            else:
                await drift_state(DRIFT_EVERY)
            store.add_samples([(sid, st["state"], st["latency_ms"]) for sid, st in raw.items()], REG.retention_days)
            # sauvegarde quotidienne des bases (lecture seule), à partir de backup_hour ou au réveil du Mac
            if datetime.now().hour >= REG.backup_hour and not backups.has_today():
                await _backup_once("automatique")
            # vérification hebdomadaire d'intégrité complète des archives (.db.gz -> integrity_check + SHA-256)
            if not PREVIEW and backups.needs_verify() and not _backup_lock.locked():
                await _verify_backups_once("hebdomadaire")
            # actualisation commune (07:00, 12:00, 20:00) : rattrape le dernier créneau échu non fait
            slot = refresh.due_slot(REG.refresh_hours)
            if slot and not PREVIEW and slot != refresh.last_slot() and not _refresh_lock.locked():
                asyncio.create_task(_refresh_once(slot, "boucle de l'orchestrateur"))
            if datetime.now().hour >= DIGEST_HOUR and store.load_digest(date.today().isoformat()) is None:
                await asyncio.to_thread(digest.build)
                store.log_event("digest", "build", True, "construction automatique")
        except Exception:  # la boucle ne doit jamais mourir
            log.exception("sampler")
        await asyncio.sleep(REG.sample_seconds)


_backup_lock = asyncio.Lock()
_refresh_lock = asyncio.Lock()
DIGEST_SECOND_PASS = 600  # le Hub calcule ses modèles en tâche de fond : second digest 10 min après


async def _refresh_once(slot: str | None, why: str) -> dict:
    if _refresh_lock.locked():
        return {"busy": "actualisation déjà en cours"}
    async with _refresh_lock:
        if slot and slot == refresh.last_slot():
            return {"skipped": f"créneau {slot} déjà fait"}
        res = await asyncio.to_thread(refresh.run, slot, why)

    async def second_pass():
        await asyncio.sleep(DIGEST_SECOND_PASS)
        try:
            await asyncio.to_thread(digest.build, True)
        except Exception:
            log.exception("digest (second passage)")
    asyncio.create_task(second_pass())
    return res


async def _backup_once(why: str) -> dict:
    if _backup_lock.locked():
        return {"busy": "sauvegarde déjà en cours"}
    async with _backup_lock:
        m = await asyncio.to_thread(backups.run, REG)
    bad = [r for r in m["results"] if not r.get("ok")]
    store.log_event("backup", "run", not bad, f"{why} · {len(m['results']) - len(bad)}/{len(m['results'])} bases"
                    + (" · échecs : " + ", ".join(f"{r['id']} ({r.get('error')})" for r in bad) if bad else ""))
    return m


async def _verify_backups_once(why: str) -> dict:
    if _backup_lock.locked():
        return {"busy": "sauvegarde ou vérification déjà en cours"}
    async with _backup_lock:
        v = await asyncio.to_thread(backups.verify_latest, REG)
    res = v.get("results") or []
    bad = [r for r in res if not r.get("ok")]
    ok = bool(v.get("ok"))
    detail = f"{why} ({v.get('day', '—')}) · {len(res) - len(bad)}/{len(res)} intégrité OK"
    if not ok:
        detail += " · " + (v.get("error") or ", ".join(f"{r['id']} ({r.get('error')})" for r in bad))
    store.log_event("backup", "verify", ok, detail)
    return v


async def _freshness_loop():
    """Garde de fraîcheur (Hub + Research) toutes les 5 min : alerte ERROR [STALE], journal, notification macOS."""
    while True:
        try:
            await asyncio.to_thread(freshness.check, not PREVIEW)
        except Exception:  # la boucle ne doit jamais mourir
            log.exception("freshness")
        await asyncio.sleep(freshness.EVERY_S)


async def _activity_loop():
    """Échantillonnage continu de l'activité Mac (60 s) + détection des retours d'absence."""
    while True:
        try:
            if not PREVIEW:
                await asyncio.to_thread(activity.sample_once, REG)
        except Exception:  # la boucle ne doit jamais mourir
            log.exception("activity")
        await asyncio.sleep(60)


async def _vps_positions_loop():
    """Cron Python (60 s) : vérifie les nœuds VPS arrivés à échéance (Honor 60s, OVH 5-10 min)."""
    while True:
        try:
            await asyncio.to_thread(vps_positions.check, not PREVIEW, due_only=True)
        except Exception:  # la boucle ne doit jamais mourir
            log.exception("vps_positions")
        await asyncio.sleep(vps_positions.EVERY_S)


async def _telegram_cmd_loop():
    """Long-polling Telegram pour les commandes /status, /positions, /vps."""
    while True:
        try:
            if not PREVIEW:
                await asyncio.to_thread(vps_positions.poll_telegram_commands, 20)
            else:
                await asyncio.sleep(30)
        except Exception:
            log.exception("telegram_cmd")
            await asyncio.sleep(5)


async def _edge_loop():
    """Moteur Edge (5 min) : rapatrie les backtests OOS vierge terminés, met en file la jambe suivante le samedi."""
    await asyncio.sleep(90)
    while True:
        try:
            if not PREVIEW:
                await asyncio.to_thread(edge.tick)
        except Exception:  # la boucle ne doit jamais mourir
            log.exception("edge")
        await asyncio.sleep(300)


PREWARM_EVERY_S = 180


def _prewarm_views() -> list:
    """Vues en lecture seule dont le calcul est mis en cache (ponts `@cached`, Edge) : appelées comme les routes
    les appellent, pour tomber sur les mêmes clés de cache. Rien qui écrive (pas de PolyGlot, ni d'Aujourd'hui)."""
    return [
        thanos_view, proplab_view, proplab_baskets, proplab_fonds_propres, hub_view, hub_models_view, desk_view, macro_unified_view,
        research_view, research_articles, apply_view, capitalis_view, live_calendar, activity_view, lambda: activity_bridge.overview(REG, period="7d"), os_view,
        lambda: edge.overview(False), apply_reminder._fetch_all_offers, apply_reminder._fetch_suggestions,
    ]


def _prewarm_once() -> float:
    from concurrent.futures import ThreadPoolExecutor

    def run(fn):
        try:
            fn()
        except Exception:  # noqa: S110 - un pont en panne se dira à l'affichage
            pass

    t0 = time.perf_counter()
    with ThreadPoolExecutor(6, thread_name_prefix="prewarm") as ex:
        list(ex.map(run, _prewarm_views()))
    return time.perf_counter() - t0


async def _prewarm_loop():
    """Préchauffage (3 min) : l'UI trouve toujours un cache chaud. Passé le TTL, un pont rend sa valeur et se
    recalcule en tâche de fond (stale-while-revalidate) : aucun affichage n'attend un autre projet."""
    await asyncio.sleep(2)
    while True:
        try:
            dt = await asyncio.to_thread(_prewarm_once)
            log.debug("préchauffage %.2f s", dt)
        except Exception:  # la boucle ne doit jamais mourir
            log.exception("prewarm")
        await asyncio.sleep(PREWARM_EVERY_S)


async def _apply_reminder_loop():
    """Rappel quotidien ApplyTracker (09 h matin + 18 h si objectif 2/3 non atteint)."""
    while True:
        try:
            await asyncio.to_thread(apply_reminder.check, not PREVIEW)
        except Exception:
            log.exception("apply_reminder")
        await asyncio.sleep(apply_reminder.EVERY_S)


async def _alerts_loop():
    """Boîte d'alertes : relève le fil toutes les 30 s ; cours des instruments analysés toutes les heures."""
    await asyncio.sleep(20)
    last_marks = last_prune = 0.0
    while True:
        try:
            if not PREVIEW:
                await asyncio.to_thread(alerts.collect)
                if time.time() - last_marks > 3600:
                    await asyncio.to_thread(scorecard.record_marks)
                    last_marks = time.time()
                if time.time() - last_prune > 86400:
                    await asyncio.to_thread(store.prune_alerts, alerts.KEEP_DAYS)
                    last_prune = time.time()
        except Exception:  # la boucle ne doit jamais mourir
            log.exception("alerts")
        await asyncio.sleep(alerts.EVERY_S)


async def _analysis_loop():
    """Veille des analyses : maillons vivants réévalués toutes les 15 min, une rupture devient une alerte."""
    await asyncio.sleep(90)
    while True:
        try:
            if not PREVIEW:
                await asyncio.to_thread(analysis_engine.watch)
        except Exception:  # la boucle ne doit jamais mourir
            log.exception("analysis watch")
        await asyncio.sleep(analysis_engine.EVERY_S)


async def _memory_loop():
    """Mémoire : briefs du Hub indexés (le premier appel du matin fait aussi rédiger le brief du jour, week-end
    compris) toutes les 30 min ; banques centrales lues dès parution, toutes les 10 min."""
    await asyncio.sleep(120)
    last_mem = 0.0
    while True:
        try:
            if not PREVIEW:
                if time.time() - last_mem >= memory.EVERY_S:
                    await asyncio.to_thread(memory.index_briefs)
                    last_mem = time.time()
                await asyncio.to_thread(cb_watch.scan)
        except Exception:  # la boucle ne doit jamais mourir
            log.exception("memory / cb")
        await asyncio.sleep(cb_watch.EVERY_S)


async def _sentinel_loop():
    """Battement du Mac vers les veilles des VPS (30 s) : tant qu'il bat, c'est le Mac qui répond au bot Telegram."""
    while True:
        try:
            if not PREVIEW:
                await asyncio.to_thread(sentinel.heartbeat)
        except Exception:  # la boucle ne doit jamais mourir
            log.exception("sentinel")
        await asyncio.sleep(sentinel.EVERY_S)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    store.init()
    tasks = [
        asyncio.create_task(_sampler()),
        asyncio.create_task(_freshness_loop()),
        asyncio.create_task(_activity_loop()),
        asyncio.create_task(_vps_positions_loop()),
        asyncio.create_task(_telegram_cmd_loop()),
        asyncio.create_task(_apply_reminder_loop()),
        asyncio.create_task(_edge_loop()),
        asyncio.create_task(_alerts_loop()),
        asyncio.create_task(_sentinel_loop()),
        asyncio.create_task(_analysis_loop()),
        asyncio.create_task(_memory_loop()),
        asyncio.create_task(_prewarm_loop()),
    ]
    try:
        yield
    finally:
        for t in tasks:
            t.cancel()
        vps.stop_all_tunnels()


app = FastAPI(title="UMAMI (Horacle Orchestrator)", lifespan=lifespan, docs_url="/api/docs", redoc_url=None)
app.router.route_class = FastJSONRoute  # réponses sérialisées par orjson (voir fastjson.py)
ALLOWED_ORIGINS = {f"http://127.0.0.1:{REG.port}", f"http://localhost:{REG.port}"}
if PREVIEW and os.environ.get("PORT", "").isdigit():  # copie de prévisualisation : ses propres écritures passent
    ALLOWED_ORIGINS |= {f"http://127.0.0.1:{os.environ['PORT']}", f"http://localhost:{os.environ['PORT']}"}


@app.middleware("http")
async def same_origin_writes(request: Request, call_next):
    # Une page d'un autre port local ne doit pas pouvoir éteindre un serveur (CSRF). Un client sans
    # en-tête Origin (curl, serveur MCP) n'est pas un navigateur : il passe.
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = request.headers.get("origin")
        if origin and origin not in ALLOWED_ORIGINS:
            return JSONResponse({"detail": "origine refusée"}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/static/vendor/"):
        response.headers["Cache-Control"] = "max-age=2592000"  # bibliothèques à version figée : 30 jours sans requête
    elif request.url.path.startswith(("/static/", "/ui/")):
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
    hist = history_cached()
    projects = []
    for p in REG.projects.values():
        svcs = []
        dp = (_drift or {}).get("projects", {}).get(p.id, {})
        ds = (_drift or {}).get("services", {})
        for s in REG.by_project(p.id):
            svcs.append({"id": s.id, "name": s.name, "kind": s.kind, "control": s.control, "port": s.port,
                         "open": s.open, "label": s.label, "role": s.role, "enabled": s.enabled,
                         "status": st.get(s.id), "history": hist.get(s.id), "drift": ds.get(s.id)})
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


@app.get("/api/proplab/fonds-propres")
def proplab_fonds_propres(refresh: bool = False):
    return proplab.fonds_propres(refresh=refresh)


@app.get("/api/hub/context")
def hub_context(symbol: str | None = None, q: str | None = None, refresh: bool = False):
    """Composants du Hub autour d'un actif ou d'une question (pont analyses ↔ Hub)."""
    if not symbol and not q:
        return {"ok": False, "error": "symbol ou q requis"}
    return hub.context(symbol, q, refresh=refresh)


@app.get("/api/hub/intel/{path:path}")
def hub_intel(path: str, request: Request):
    """Relais en lecture d'une vue intel du Hub (liste fermée de vues, voir bridges/hub.INTEL_PATHS)."""
    params = {k: v for k, v in request.query_params.items() if k in ("q", "limit", "hours", "back", "fwd", "tf", "n", "years", "days")}
    return hub.intel(path, **params)


@app.get("/api/hub")
def hub_view(refresh: bool = False, date: str | None = None):
    if date is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        return {"ok": False, "error": "date attendue au format AAAA-MM-JJ"}
    return hub.desk(date, refresh=refresh)


@app.get("/api/hub/models")
def hub_models_view():
    return hub.models()


@app.post("/api/hub/refresh/{model_id}")
def hub_refresh(model_id: str):
    res = hub.refresh(model_id)
    store.log_event(f"hub:{model_id}", "refresh", res.get("ok", False), res.get("error") or res.get("status", ""))
    return res


@app.post("/api/hub/refresh-all")
def hub_refresh_all():
    out = {mid: hub.refresh(mid) for mid in hub.DESK_MODELS}  # le desk ne rafraîchit que ses modèles
    store.log_event("hub:*", "refresh", all(v.get("ok") for v in out.values()), f"{len(out)} modèles du desk")
    return {"ok": True, "results": out}


# ── desk macro : plan de trading + journal du compte manuel ─────────────────

@app.get("/api/desk")
def desk_view(refresh: bool = False):
    return desk.overview(refresh=refresh)


@app.get("/api/macro/unified")
def macro_unified_view(days: int = 14, refresh: bool = False):
    return desk.unified_macro(days=max(1, min(days, 90)), refresh=refresh)


@app.get("/api/desk/plan", response_class=PlainTextResponse)
def desk_plan():
    try:
        return desk.PLAN_PATH.read_text(encoding="utf-8")
    except OSError:
        raise HTTPException(404, "plan introuvable")


@app.get("/api/desk/guide", response_class=PlainTextResponse)
def desk_guide():
    """Le guide des thèses : la méthode macro en vigueur (docs/macroanalysis.md)."""
    return desk_method()


@app.get("/api/desk/method", response_class=PlainTextResponse)
def desk_method():
    """Méthode d'analyse macro et de rédaction des thèses, en vigueur pour tous les agents."""
    try:
        return desk.METHOD_PATH.read_text(encoding="utf-8")
    except OSError:
        raise HTTPException(404, "méthode introuvable")


@app.get("/api/desk/doctrine", response_class=PlainTextResponse)
def desk_doctrine():
    try:
        return desk.DOCTRINE_PATH.read_text(encoding="utf-8")
    except OSError:
        raise HTTPException(404, "doctrine introuvable")


@app.get("/api/desk/size")
def desk_size(symbol: str, entry: float, stop: float):
    plan = desk.load_plan()
    acct = desk.account(plan, store.trades("closed"), store.trades("open"))
    return {**desk.size(_symbol(symbol), acct["equity"], acct["risk_pct"], entry, stop), "capital": acct["equity"],
            "risk_pct": acct["risk_pct"]}


def _symbol(v) -> str:
    s = str(v or "").upper().replace("/", "").strip()
    if not re.fullmatch(r"[A-Z0-9]{3,10}", s):
        raise HTTPException(400, "symbole invalide")
    return s


def _price(v, name: str, required: bool = True) -> float | None:
    if v in (None, ""):
        if required:
            raise HTTPException(400, f"{name} manquant")
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise HTTPException(400, f"{name} : nombre attendu")
    if not f > 0:
        raise HTTPException(400, f"{name} : doit être positif")
    return f


async def _json(request: Request) -> dict:
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400, "JSON attendu")
    if not isinstance(body, dict):
        raise HTTPException(400, "objet JSON attendu")
    return body


@app.get("/api/desk/trades")
def desk_trades(status: str | None = None):
    if status not in (None, "open", "closed"):
        raise HTTPException(400, "status : open | closed")
    return {"ok": True, "trades": store.trades(status)}


@app.post("/api/desk/trades")
async def desk_open(request: Request):
    """Ouvre une position au journal. Le risque engagé vient du calcul de taille du Hub (lots × risque par lot)."""
    b = await _json(request)
    sym, direction = _symbol(b.get("symbol")), str(b.get("direction", "")).lower()
    if direction not in ("long", "short"):
        raise HTTPException(400, "direction : long | short")
    entry, stop = _price(b.get("entry"), "entrée"), _price(b.get("stop"), "stop")
    tp1, tp2 = _price(b.get("tp1"), "objectif 1", False), _price(b.get("tp2"), "objectif 2", False)
    if (stop - entry) * (1 if direction == "long" else -1) >= 0:
        raise HTTPException(400, "stop du mauvais côté de l'entrée")
    lots = _price(b.get("lots"), "lots", False)
    risk = b.get("risk_eur")
    if lots is not None and risk in (None, ""):
        sz = desk.size(sym, 10000.0, 1.0, entry, stop)  # risque par lot, indépendant du capital
        risk = round(lots * sz["risk_per_lot"], 2) if sz.get("ok") and sz.get("risk_per_lot") else None
    t = store.add_trade({
        "symbol": sym, "direction": direction, "thesis_id": str(b.get("thesis_id") or "")[:80] or None,
        "entry": entry, "stop_initial": stop, "stop": stop, "tp1": tp1, "tp2": tp2, "lots": lots,
        "risk_eur": _price(risk, "risque", False), "score_at_entry": b.get("score_at_entry"),
        "checklist": b.get("checklist") if isinstance(b.get("checklist"), dict) else {},
        "plan_ok": 1 if b.get("plan_ok") else 0, "note": str(b.get("note") or "")[:2000]})
    store.log_event(f"desk:{sym}", "open", True, f"{direction} {lots or '?'} lots @ {entry} · stop {stop}")
    return {"ok": True, "trade": t}


@app.post("/api/desk/trades/{tid}")
async def desk_update(tid: int, request: Request):
    """Stop déplacé (au prix d'entrée après l'objectif 1), objectifs, note."""
    t = store.trade(tid)
    if not t or t["status"] != "open":
        raise HTTPException(404, "position ouverte introuvable")
    b = await _json(request)
    f = {}
    if "stop" in b:
        f["stop"] = _price(b["stop"], "stop")
    for k in ("tp1", "tp2"):
        if k in b:
            f[k] = _price(b[k], k, False)
    if "note" in b:
        f["note"] = str(b["note"] or "")[:2000]
    return {"ok": True, "trade": store.update_trade(tid, f)}


@app.post("/api/desk/trades/{tid}/close")
async def desk_close(tid: int, request: Request):
    t = store.trade(tid)
    if not t or t["status"] != "open":
        raise HTTPException(404, "position ouverte introuvable")
    b = await _json(request)
    exit_px = _price(b.get("exit_price"), "prix de sortie")
    r_over = None
    if b.get("r_result") not in (None, ""):
        try:
            r_over = float(b["r_result"])
        except (TypeError, ValueError):
            raise HTTPException(400, "R : nombre attendu")
    vals = desk.close_values(t, exit_px, r_over)
    done = store.update_trade(tid, {
        "status": "closed", "closed_at": time.time(), "exit_price": exit_px,
        "exit_reason": str(b.get("exit_reason") or "")[:80], "followed_plan": 1 if b.get("followed_plan") else 0,
        "lesson": str(b.get("lesson") or "")[:2000], **vals})
    store.log_event(f"desk:{t['symbol']}", "close", True, f"sortie {exit_px} · {vals['r_result']} R")
    return {"ok": True, "trade": done}


# ── garde de fraîcheur ─────────────────────────────────────────────────────

@app.get("/api/freshness")
async def freshness_view(refresh: bool = False):
    if refresh or freshness.state()["checked_at"] is None:
        return await asyncio.to_thread(freshness.check, False)
    return freshness.state()


# ── mémoire des analyses macro ──────────────────────────────

def _instr(v) -> str | None:
    try:
        return analyses.symbol(v)
    except analyses.Invalid as e:
        raise HTTPException(400, str(e))


@app.get("/api/analyses")
def analyses_list(instrument: str | None = None, kind: str | None = None, days: int = 60, moves: bool = True):
    rows = store.analyses(instrument=_instr(instrument), kind=kind or None, days=max(1, min(days, 3650)))
    return {"ok": True, "analyses": analyses.with_moves(rows) if moves else rows,
            "open_watch": store.watch_items(_instr(instrument))}


@app.get("/api/macro/{kind}")
def macro_note(kind: str, id: int | None = None):
    """Daily ou weekly macro : note choisie ou la plus récente, historique, position du jour."""
    try:
        return analyses.macro(kind, id)
    except analyses.Invalid as e:
        raise HTTPException(400, str(e))


@app.get("/api/analyses/memory")
def analyses_memory(instrument: str | None = None, days: int = 30, subject: str | None = None):
    try:
        return analyses.memory(_instr(instrument), max(1, min(days, 365)), analyses.subject(subject))
    except analyses.Invalid as e:
        raise HTTPException(400, str(e))


# ── thèses macro sans ticker : registre et fiche complète ─────────────────────────────────
@app.get("/api/theses_macro")
def theses_macro(status: str | None = None):
    st = {"open": "ouverte", "ouverte": "ouverte", "closed": "close", "close": "close", "ecartee": "écartée",
          "écartée": "écartée", "all": None, "": None, None: None}
    if status not in st:
        raise HTTPException(400, "status : ouverte, close, écartée ou all")
    rows = analyses.macro_theses(st[status])
    return {"ok": True, "theses": rows, "counts": {k: sum((r.get("macro") or {}).get("status") == k for r in rows)
                                                   for k in ("ouverte", "close", "écartée")}}


@app.get("/api/settings")
def settings_view():
    return settings.overview() | {"errors": SETTINGS_ERRORS}


@app.post("/api/settings")
async def settings_save(request: Request):
    body = await _json(request)
    try:
        res = settings.save(body)
    except settings.Invalid as e:
        raise HTTPException(400, str(e))
    store.log_event("reglages", "variables", True, ", ".join(f"{k}={v}" for k, v in body.items())[:300])
    return res


@app.get("/api/theses/board")
def theses_board(days: int | None = None):
    """Vue unique des thèses : macro → classes → tickers, analyses par ticker et thèses du Hub, classées."""
    return analyses.board(max(1, min(days, 365)) if days else None)


@app.get("/api/theses_macro/{subj}")
def theses_macro_one(subj: str):
    try:
        return analyses.macro_thesis(analyses.subject(subj))
    except analyses.Invalid as e:
        raise HTTPException(404, str(e))


@app.get("/api/analyses/{aid}")
def analyses_one(aid: int):
    a = store.analysis(aid)
    if not a:
        raise HTTPException(404, "analyse introuvable")
    chain, cur = [], a
    while cur and cur.get("parent_id") and len(chain) < 30:  # le fil de l'instrument, du plus récent au plus ancien
        cur = store.analysis(cur["parent_id"])
        if cur:
            chain.append({k: cur.get(k) for k in ("id", "day", "kind", "direction", "decision", "conviction", "balance",
                                                  "grade", "verdict", "price")})
    later = [x for x in store.analyses(instrument=a["instrument"], limit=50) if x.get("parent_id") == aid] \
        if a.get("instrument") else []
    return {"ok": True, "analysis": analyses.with_moves([a])[0], "chain": chain,
            "next": [{k: x.get(k) for k in ("id", "day", "decision")} for x in later]}


@app.get("/api/analyses/{aid}/hub")
def analyses_hub(aid: int, refresh: bool = False):
    """Composants du Hub d'une analyse : son instrument, puis les actifs et questions joints (champ `hub`)."""
    a = store.analysis(aid)
    if not a:
        raise HTTPException(404, "analyse introuvable")
    refs = a.get("hub") or []
    keys: list[tuple[str | None, str | None]] = []
    if a.get("instrument"):
        keys.append((a["instrument"], None))
    for r in refs:
        k = (r.get("symbol"), r.get("q") if not r.get("symbol") else None)
        if k not in keys:
            keys.append(k)
    keys = keys[:4]
    with ThreadPoolExecutor(4) as ex:
        ctx = list(ex.map(lambda k: hub.context(k[0], k[1], refresh=refresh), keys))
    return {"ok": True, "id": aid, "refs": refs, "contexts": ctx,
            "hint": None if keys else "Aucun instrument ni composant du Hub joint (champ hub de l'analyse)."}


@app.post("/api/analyses")
async def analyses_save(request: Request):
    try:
        return analyses.save(await _json(request))
    except analyses.Invalid as e:
        raise HTTPException(400, str(e))


@app.post("/api/analyses/watch/{wid}")
async def analyses_watch(wid: int, request: Request):
    if not store.watch_item(wid):
        raise HTTPException(404, "point de suivi introuvable")
    b = await _json(request)
    status = analyses.WATCH_ALIASES.get(analyses._norm(b.get("status"))) or str(b.get("status") or "")
    if status not in store.WATCH_STATUS:
        raise HTTPException(400, f"statut : {', '.join(store.WATCH_STATUS)}")
    return {"ok": True, "watch": store.resolve_watch(wid, status, str(b.get("resolution") or "")[:600] or None)}


# ---------------------------------------------------------------- Macro Research › Recherche macro (cartes causales)


@app.get("/api/maps/assets/{name}")
def maps_asset(name: str):
    p = causal_maps.asset_path(name)
    if not p:
        raise HTTPException(404, "image introuvable")
    return FileResponse(p, headers={"Cache-Control": "max-age=86400"})


@app.post("/api/maps/assets")
async def maps_asset_upload(request: Request, name: str = "image.png"):
    try:
        return {"ok": True, "file": causal_maps.save_asset(name, await request.body())}
    except causal_maps.Invalid as e:
        raise HTTPException(400, str(e))


@app.get("/api/maps")
def maps_list(q: str = "", thesis: str = "", docs: bool = False):
    return causal_maps.list_maps(q, thesis, docs)


@app.post("/api/maps")
async def maps_create(request: Request):
    try:
        return {"ok": True, "map": causal_maps.save_map(await _json(request))}
    except causal_maps.Invalid as e:
        raise HTTPException(400, str(e))


def _map_or_404(mid: str) -> dict:
    m = causal_maps.get_map(mid)
    if not m:
        raise HTTPException(404, "carte introuvable")
    return m


@app.get("/api/maps/{mid}")
def maps_get(mid: str, format: str = "json"):
    m = _map_or_404(mid)
    if format == "canvas":  # JSON Canvas pur, lisible par Obsidian
        return Response(json.dumps(m["doc"], ensure_ascii=False, indent=1), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{m["id"]}.canvas"'})
    text = causal_maps.to_text(m["doc"], m["title"], m)
    if format == "text":
        return PlainTextResponse(text)
    return {"ok": True, "map": m, "text": text, "loops": causal_maps.feedback_loops(m["doc"])}


@app.put("/api/maps/{mid}")
async def maps_save(mid: str, request: Request):
    try:
        return {"ok": True, "map": causal_maps.save_map(await _json(request), mid)}
    except KeyError:
        raise HTTPException(404, "carte introuvable")
    except causal_maps.ConflictError as e:
        raise HTTPException(409, str(e))
    except causal_maps.Invalid as e:
        raise HTTPException(400, str(e))


@app.post("/api/maps/{mid}/edit")
async def maps_edit(mid: str, request: Request):
    b = await _json(request)
    try:
        return causal_maps.edit(mid, b.get("ops") or [], str(b.get("author") or "agent"), str(b.get("note") or ""),
                                b.get("version"))
    except KeyError:
        raise HTTPException(404, "carte introuvable")
    except causal_maps.ConflictError as e:
        raise HTTPException(409, str(e))
    except causal_maps.Invalid as e:
        raise HTTPException(400, str(e))


@app.post("/api/maps/{mid}/propagate")
async def maps_propagate(mid: str, request: Request):
    m = _map_or_404(mid)
    b = await _json(request)
    shocks = {}
    for k, v in (b.get("shocks") or {}).items():
        n = causal_maps._find(m["doc"], k)
        if not n:
            raise HTTPException(400, f"nœud introuvable : {k}")
        shocks[n["id"]] = 1 if str(v).lower() in ("1", "+1", "+", "up", "hausse") else -1
    if not shocks:
        raise HTTPException(400, "shocks : {nœud: up|down}")
    return {"ok": True, **causal_maps.propagate(m["doc"], shocks)}


# ── moteur d'analyse : maillons vivants, contexte LLM, analyse → thèse, liens retour du Hub ─────────────────

@app.get("/api/analysis/facts")
def analysis_facts():
    """Ce qu'un maillon peut lire dans le Hub : types de faits, sens de « up », symboles, contrats COT, zones."""
    return analysis_engine.catalog()


@app.get("/api/analysis/board")
def analysis_board():
    """Analyses (cartes avec fiche ou maillons vivants) et leur verdict : tenue, à revoir, invalidée."""
    return analysis_engine.board()


@app.get("/api/analysis/cites")
def analysis_cites(key: str, kind: str = ""):
    """Analyses dont un maillon lit ce fait (symbole, contrat COT, zone) : liens retour des vues du Hub."""
    if kind and kind not in analysis_engine.FACTS:
        raise HTTPException(400, f"kind parmi {', '.join(analysis_engine.FACTS)}")
    return {"ok": True, "key": key, "analyses": analysis_engine.cites(kind, key)}


@app.post("/api/analysis/watch")
def analysis_watch_now():
    """Relance la veille des maillons (sinon toutes les 15 min) : un maillon qui casse dépose une alerte."""
    return analysis_engine.watch()


@app.get("/api/maps/{mid}/live")
def maps_live(mid: str):
    """Maillons vivants de la carte : fait du Hub du moment, état affirmé, tenu / rompu / inconnu."""
    return analysis_engine.evaluate(_map_or_404(mid)["doc"])


@app.get("/api/maps/{mid}/context")
def maps_context(mid: str):
    """L'analyse rendue pour un LLM : fiche, maillons L1… avec valeurs, carte, sources. Texte brut."""
    return PlainTextResponse(analysis_engine.context(_map_or_404(mid)))


@app.post("/api/maps/{mid}/thesis")
async def maps_thesis(mid: str, request: Request):
    """Crée (ou complète) la thèse macro née de l'analyse : question, invalidation, expressions, échéance, registre
    POUR / CONTRE tiré des maillons vivants, déclencheur, pricé, taux de base et niveaux de la fiche."""
    m = _map_or_404(mid)
    b = await _json(request)
    try:
        r = analyses.save(analysis_engine.thesis_payload(m, b))
    except analyses.Invalid as e:
        raise HTTPException(400, str(e))
    meta = dict(m["doc"].get("analysis") or {})
    meta.update(status="these", thesis_subject=r["subject"])
    try:
        causal_maps.save_map({"doc": {**m["doc"], "analysis": meta}, "thesis": r["subject"], "author": b.get("agent") or "léo",
                              "note": f"thèse {r['subject']} ouverte"}, mid)
    except causal_maps.Invalid as e:  # la thèse existe ; la carte garde son ancienne fiche
        log.warning("fiche de l'analyse %s non mise à jour : %s", mid, e)
    return {**r, "map": mid}


@app.get("/api/maps/{mid}/score")
def maps_score(mid: str):
    """Indice de confiance et risque de l'analyse, avec leur décomposition (docs/CONFIANCE_RISQUE.md)."""
    return analysis_engine.assess(_map_or_404(mid))


@app.get("/api/maps/{mid}/evidence")
def maps_evidence(mid: str):
    """Preuves de l'analyse (news, banques centrales, briefs) : fait daté, interprétation, sens, statut."""
    _map_or_404(mid)
    return evidence.state(mid)


@app.post("/api/maps/{mid}/evidence")
async def maps_evidence_post(mid: str, request: Request):
    """{"search": true} lance la recherche de preuves (LLM, 1 à 3 min) ; {"items": [...]} ajoute des pièces lues ;
    {"id", "status"|"side"|"weight"|"interpretation"} en modifie une."""
    m = _map_or_404(mid)
    b = await _json(request)
    if b.get("search"):
        return {"ok": True, "started": evidence.start(m)}
    if b.get("items"):
        return evidence.add(mid, b["items"], b.get("agent") or "léo")
    if b.get("id"):
        return evidence.update(int(b["id"]), b.get("status"), b.get("side"), b.get("weight"), b.get("interpretation"))
    raise HTTPException(400, "search, items ou id attendu")


# ── mémoire : briefs du Hub et lectures des banques centrales, relus par similarité ─────────────────────

@app.get("/api/memory/search")
def memory_search(q: str, k: int = 6, kinds: str = "brief,cb,evidence", days: int = 0):
    """Passages de mémoire proches de la question (similarité ≥ 0,5) ; rien quand tout est loin."""
    ks = tuple(x for x in kinds.split(",") if x in memory.KINDS) or memory.KINDS
    return memory.search(q, k=max(1, min(20, k)), kinds=ks, days=days or None)


@app.get("/api/memory/briefs")
def memory_briefs():
    """Historique des briefs du Hub (une entrée par jour écrit)."""
    return memory.briefs()


@app.post("/api/memory/index")
def memory_index():
    """Indexe les briefs absents de la mémoire (sinon toutes les 30 min)."""
    return memory.index_briefs()


@app.get("/api/memory/week")
def memory_week(end: str = ""):
    """Les briefs des 7 jours finissant à `end` en texte : matière de la routine hebdomadaire."""
    return memory.week(end or None)


@app.get("/api/cb/reads")
def cb_reads(limit: int = 40, zone: str = ""):
    """Lectures des banques centrales : décision, ton, inflexion, points clés, lecture de marché."""
    return cb_watch.reads(max(1, min(200, limit)), zone or None)


@app.post("/api/cb/scan")
def cb_scan():
    """Relance la lecture des documents de politique monétaire nouveaux (sinon toutes les 10 min)."""
    return {"ok": True, "started": cb_watch.start()}


@app.delete("/api/maps/{mid}")
def maps_delete(mid: str):
    if not causal_maps.archive_map(mid):
        raise HTTPException(404, "carte introuvable")
    return {"ok": True}


@app.get("/api/maps/{mid}/versions")
def maps_versions(mid: str, version: int | None = None):
    _map_or_404(mid)
    if version is not None:
        d = causal_maps.version_doc(mid, version)
        if d is None:
            raise HTTPException(404, "version introuvable")
        return {"ok": True, "version": version, "doc": d}
    return {"ok": True, "versions": causal_maps.versions(mid)}


@app.get("/api/research/search")
def research_search(q: str = "", days: int = 30, limit: int = 25):
    """Articles de la Research Platform pour la palette de la carte (titre, source, date, lien)."""
    return research.search(q, days, limit)


# ---------------------------------------------------------------- routine matinale (Macro Research › Analyses)


@app.get("/api/morning")
def morning_brief(day: str = "", refresh: bool = False):
    return morning.brief(day or None, refresh)


@app.get("/api/morning/days")
def morning_days():
    return {"ok": True, "days": morning.days()}


@app.post("/api/morning/read")
async def morning_read(request: Request):
    b = await _json(request)
    try:
        return morning.save_read(str(b.get("day") or morning.today()), str(b.get("ref") or ""),
                                 str(b.get("opinion") or ""), b.get("stance") or None)
    except KeyError:
        raise HTTPException(404, "lecture introuvable")
    except morning.Invalid as e:
        raise HTTPException(400, str(e))


@app.post("/api/morning/ideas")
async def morning_idea_add(request: Request):
    b = await _json(request)
    try:
        return morning.add_idea(str(b.get("text") or ""), str(b.get("source") or "agent"), b.get("refs") or [],
                                b.get("day") or None)
    except morning.Invalid as e:
        raise HTTPException(400, str(e))


@app.post("/api/morning/ideas/{iid}")
async def morning_idea_judge(iid: int, request: Request):
    b = await _json(request)
    try:
        return morning.judge_idea(iid, str(b.get("stance") or ""), str(b.get("opinion") or ""))
    except KeyError:
        raise HTTPException(404, "idée introuvable")
    except morning.Invalid as e:
        raise HTTPException(400, str(e))


@app.get("/api/research")
def research_view(refresh: bool = False):
    w = research.WINDOWS
    return {"windows": w, "overview": research.overview(refresh=refresh),
            "top": research.top_papers(w["top_hours"], 15, refresh=refresh),
            "institutional": research.institutional(w["institutional_days"], 15, refresh=refresh),
            "arxiv": research.arxiv_latest(10, refresh=refresh), "board": research.board(w["board_days"], refresh=refresh),
            "events": research.events(10, refresh=refresh)}


@app.get("/api/research/articles")
def research_articles(hours: int = research.CATALOG_HOURS, min_score: float | None = None, types: str | None = None,
                      zone: str | None = None, collapse: bool = False, format: str = "json"):
    """Catalogue des articles de Research Platform ; `format=csv` le renvoie en fichier à télécharger."""
    if format != "csv":
        return research.articles(hours, min_score, types, zone, collapse)
    r = research.articles_csv(hours, min_score, types, zone, collapse)
    if not r.get("ok"):
        raise HTTPException(502, r.get("error") or "Research Platform injoignable")
    name = f"research_articles_{date.today().isoformat()}_{hours}h.csv"
    return Response(r["csv"], media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.post("/api/research/ingest")
def research_ingest():
    res = research.ingest()
    store.log_event("research", "ingest", res.get("ok", False), str(res.get("result") or res.get("error"))[:300])
    return res


@app.get("/api/apply")
def apply_view(refresh: bool = False):
    return applytracker.overview(refresh=refresh)


@app.get("/api/apply/reminder")
def apply_reminder_get(refresh: bool = False):
    return apply_reminder.build_daily_plan(refresh=refresh)


@app.post("/api/apply/reminder")
async def apply_reminder_save(request: Request):
    b = await _json(request)
    cfg = await asyncio.to_thread(apply_reminder.save_config, b)
    store.log_event("apply_reminder", "config", True, f"enabled={cfg['enabled']} target={cfg['daily_target']}")
    return {"ok": True, "config": cfg}


@app.post("/api/apply/reminder/send")
async def apply_reminder_send():
    return await asyncio.to_thread(apply_reminder.send_now, kind="manual", notify_macos=True)


@app.get("/api/track")
def track_view(refresh: bool = False):
    return track.overview(refresh=refresh)


@app.get("/api/track/live")
async def track_live_view(refresh: bool = False):
    return await asyncio.to_thread(track_live.overview, refresh=refresh)


@app.get("/api/trading/trade-record")
async def trading_trade_record_view(
    refresh: bool = False,
    login: str = "",
    symbol: str = "",
    strategy: str = "",
    outcome: str = "",
):
    return await asyncio.to_thread(
        track_live.trade_record,
        refresh=refresh,
        login=login,
        symbol=symbol,
        strategy=strategy,
        outcome=outcome,
    )


@app.post("/api/track/live/import")
async def track_live_import(request: Request):
    b = await _json(request)
    login = str(b.get("login") or "").strip()
    filename = str(b.get("filename") or "statement.html").strip()
    content = str(b.get("content") or "")
    if not login or not content.strip():
        raise HTTPException(400, "login et contenu du relevé requis")
    try:
        res = await asyncio.to_thread(track_live.import_statement, login, filename, content)
    except (ValueError, vps.VpsError) as e:
        raise HTTPException(400, str(e))
    store.log_event("track_live", "import", True, f"{login} · {filename}")
    return res


@app.get("/api/track/accounts/{login}")
def track_account(login: int):
    return track.account(login)


# ── portefeuille : plan du socle Capitalis face au détenu (bridges/portfolio.py) ───────────────────────────
@app.get("/api/portfolio")
def portfolio_view():
    return portfolio.overview()


@app.post("/api/portfolio/holdings")
async def portfolio_holdings(request: Request):
    """Détenu d'un compte : {account, positions: [{symbol, invested_eur | market_value_eur, qty?, avg_price?}],
    source: "déclaré" | "relevé IBKR", asof?, replace?}."""
    b = await _json(request)
    if not isinstance(b, dict) or not isinstance(b.get("positions"), list):
        raise HTTPException(422, "positions (liste) requis")
    try:
        r = portfolio.save_holdings(str(b.get("account") or ""), b["positions"], source=str(b.get("source") or "déclaré"),
                                    asof=b.get("asof"), replace=bool(b.get("replace")))
    except (ValueError, TypeError) as e:
        raise HTTPException(422, str(e))
    store.log_event("portfolio", "holdings", True, f"{r['account']} · {r['n']} ligne(s) · {b.get('source') or 'déclaré'}")
    return r


@app.post("/api/portfolio/holdings/{account}/{symbol}/delete")
def portfolio_holding_delete(account: str, symbol: str):
    return portfolio.clear_holding(account, symbol)


# ── veille temps réel : squawk, flux du Hub, calendrier économique (bridges/live.py) ────────────────────────
@app.get("/api/live/feed")
def live_feed(limit: int = 120, refresh: bool = False):
    return live.feed(limit, refresh=refresh)


@app.get("/api/live/calendar")
def live_calendar(days_back: int = 1, days_ahead: int = 7, refresh: bool = False):
    return live.calendar(max(0, min(days_back, 7)), max(1, min(days_ahead, 21)), refresh=refresh)


# ── Aujourd'hui, boîte d'alertes, bilan des analyses ───────────────────────────────────────────────────────
@app.get("/api/today")
def today_view():
    return today.build(reg=REG)


@app.get("/api/alerts")
def alerts_view(status: str = "open", limit: int = 200, days: int = 14):
    return alerts.inbox(None if status == "all" else status, limit, days)


@app.post("/api/alerts/mark")
async def alerts_mark(request: Request):
    """{ids: [..] | absent (toutes celles de where_status), status: new | read | done, where_status?}."""
    b = await _json(request)
    if not isinstance(b, dict):
        raise HTTPException(422, "objet attendu")
    r = alerts.mark(b.get("ids"), str(b.get("status") or ""), b.get("where_status"))
    if not r.get("ok"):
        raise HTTPException(422, r["error"])
    return r


@app.post("/api/alerts/collect")
def alerts_collect():
    return alerts.collect()


@app.get("/api/alerts/rules")
def alerts_rules():
    return {"ok": True, **live.load_rules(), "defaults": live._default_rules()}


@app.post("/api/alerts/rules")
async def alerts_rules_save(request: Request):
    """{rules?: [{label, pattern, on}], sources?: {squawk, presse, donnees}, reset?: true}."""
    b = await _json(request)
    if not isinstance(b, dict):
        raise HTTPException(422, "objet attendu")
    try:
        r = live.save_rules(b.get("rules"), b.get("sources"), bool(b.get("reset")))
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    store.log_event("alerts", "rules", True, "défaut rétabli" if b.get("reset") else f"{len(r['rules'])} règles")
    return r


@app.get("/api/scorecard")
def scorecard_view(days: int = 365):
    return scorecard.bilan(max(7, min(days, 3650)))


@app.get("/api/capitalis")
def capitalis_view(refresh: bool = False):
    return capitalis.overview(refresh=refresh)


# ── notes de recherche actions (doctrine d'investissement, docs/DOCTRINE_INVESTISSEMENT.md, §9) ──────────────────────
@app.get("/api/equity")
def equity_notes():
    return equity.notes()


@app.get("/api/equity/doctrine", response_class=PlainTextResponse)
def equity_doctrine():
    try:
        return equity.DOCTRINE.read_text(encoding="utf-8")
    except OSError:
        raise HTTPException(404, "doctrine d'investissement introuvable")


@app.post("/api/equity/upload")
async def equity_upload(request: Request, name: str, overwrite: bool = False):
    """Dépôt d'une note PDF : corps brut (application/pdf), nom de fichier en paramètre."""
    data = await request.body()
    res = equity.save_pdf(name, data, overwrite=overwrite)
    store.log_event("investissement", "note_pdf", bool(res.get("ok")), res.get("id") or res.get("error", ""))
    if not res.get("ok"):
        raise HTTPException(400, res.get("error", "dépôt refusé"))
    return res


@app.get("/api/equity/{nid}/pdf")
def equity_pdf(nid: str):
    path = equity.pdf_path(nid)
    if path is None:
        raise HTTPException(404, "PDF introuvable")
    return FileResponse(path, media_type="application/pdf", filename=path.name, content_disposition_type="inline",
                        headers={"Cache-Control": "no-cache"})


@app.get("/api/equity/{nid}")
def equity_note(nid: str, refresh: bool = False):
    return equity.note(nid, refresh=refresh)


INVESTMENT_DOMAINS = [
    "Photonique",
    "Quantique",
    "IA & Semiconducteurs",
    "Serveurs & Datacenters",
    "Énergie & Nucléaire",
    "Matières premières critiques",
    "Défense & Spatial",
    "Robotique & Industrie",
]
PICKS_DIR = registry.DATA_DIR / "investment_picks"


def _read_pick_md_files() -> list[dict]:
    if not PICKS_DIR.exists():
        return []
    files = [p for p in PICKS_DIR.glob("*.md") if p.is_file()]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    out = []
    for p in files[:30]:
        text = p.read_text(encoding="utf-8", errors="replace")[:40000]
        first_h1 = next((ln[2:].strip() for ln in text.splitlines() if ln.startswith("# ")), p.stem)
        out.append({
            "filename": p.name,
            "title": first_h1,
            "mtime": datetime.fromtimestamp(p.stat().st_mtime, tz=store.UTC).isoformat(),
            "size": p.stat().st_size,
            "is_test": "TEST" in p.name.upper() or "[TEST]" in first_h1.upper(),
            "content": text,
        })
    return out


@app.get("/api/capitalis/picks")
def capitalis_picks(week: str | None = None, domain: str | None = None,
                    status: str | None = None, limit: int = 100):
    return {
        "ok": True,
        "domains": INVESTMENT_DOMAINS,
        "picks": store.investment_picks(week=week, domain=domain, status=status, limit=limit),
        "md_files": _read_pick_md_files(),
    }


@app.post("/api/capitalis/picks")
async def capitalis_picks_save(request: Request):
    b = await _json(request)
    items = b.get("picks") if isinstance(b, dict) and isinstance(b.get("picks"), list) else [b]
    if not items:
        raise HTTPException(422, "aucune proposition fournie")
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise HTTPException(422, f"élément {idx} invalide")
        for req in ("ticker", "company", "domain", "thesis"):
            if not str(item.get(req) or "").strip():
                raise HTTPException(422, f"champ requis manquant : {req}")
    created = [store.add_investment_pick(item) for item in items]
    store.log_event("capitalis", "pick", True, ", ".join(p["ticker"] for p in created))
    return {"ok": True, "picks": created}


@app.post("/api/capitalis/picks/{pid}/status")
async def capitalis_pick_status(pid: int, request: Request):
    b = await _json(request)
    status = str(b.get("status") or "").strip().lower()
    if status not in store.PICK_STATUSES:
        raise HTTPException(422, f"statut invalide ({', '.join(sorted(store.PICK_STATUSES))})")
    updated = store.update_investment_pick_status(pid, status)
    if not updated:
        raise HTTPException(404, "proposition introuvable")
    store.log_event("capitalis", "pick_status", True, f"{updated['ticker']} -> {status}")
    return {"ok": True, "pick": updated}


@app.get("/api/facts")
def facts_view():
    return facts.all_facts()


@app.get("/api/os")
def os_view(refresh: bool = False):
    return horacle_os.overview(refresh=refresh)


# ── Moteur Edge : alpha decay & OOS vierge ──────────────────────────────────

@app.get("/api/edge")
async def edge_view(refresh: bool = False):
    return await asyncio.to_thread(edge.overview, refresh)


@app.get("/api/edge/oos")
async def edge_oos_view():
    return await asyncio.to_thread(edge.oos_overview)


@app.post("/api/edge/oos/run")
async def edge_oos_run(request: Request):
    """Met en file (ou prépare, `dry_run`) une semaine de la fenêtre OOS vierge, une jambe à la fois."""
    b = await _json(request)
    week = str(b.get("week") or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", week):
        raise HTTPException(400, "week attendu au format AAAA-MM-JJ (lundi)")
    monday = date.fromisoformat(week)
    if monday.weekday() != 0:
        raise HTTPException(400, "week doit être un lundi")
    if monday < date.fromisoformat(edge.load_config()["start"]):
        raise HTTPException(400, "semaine antérieure à l'ouverture de la fenêtre OOS vierge")
    if monday + timedelta(days=5) > date.today():
        raise HTTPException(400, "semaine pas encore close : rejouable à partir du samedi")
    legs = [str(x) for x in (b.get("legs") or [])] or None
    res = await asyncio.to_thread(edge.queue_week, monday, dry_run=bool(b.get("dry_run", False)), legs=legs,
                                  max_jobs=int(b.get("max_jobs") or 1))
    store.log_event("edge", "oos_run", True, f"{week} {len(res)} jambe(s)")
    return {"ok": True, "queued": res}


@app.post("/api/edge/oos/targets/{leg}")
async def edge_oos_target(leg: str, request: Request):
    b = await _json(request)
    try:
        return {"ok": True, "target": await asyncio.to_thread(edge.save_target, leg, b)}
    except KeyError as exc:
        raise HTTPException(404, f"jambe inconnue : {leg}") from exc


# ── Perso : objectifs, habitudes, tâches, capture (orchestrator/perso.py) ──────────────────────

async def _perso(fn, *args):
    try:
        return await asyncio.to_thread(fn, *args)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(404, f"introuvable : {exc}") from exc


@app.get("/api/perso/goals")
async def perso_goals():
    return await asyncio.to_thread(perso.goals_view)


@app.post("/api/perso/goals")
async def perso_goal_save(request: Request):
    return await _perso(perso.save_goal, await _json(request))


@app.post("/api/perso/goals/{goal_id}/checkin")
async def perso_goal_checkin(goal_id: int, request: Request):
    b = await _json(request)
    return await _perso(perso.checkin_goal, goal_id, b.get("value"), b.get("day"), b.get("note") or "")


@app.post("/api/perso/goals/{goal_id}/status")
async def perso_goal_status(goal_id: int, request: Request):
    return await _perso(perso.set_goal_status, goal_id, (await _json(request)).get("status"))


@app.post("/api/perso/habits")
async def perso_habit_save(request: Request):
    return await _perso(perso.save_habit, await _json(request))


@app.post("/api/perso/habits/{habit_id}/toggle")
async def perso_habit_toggle(habit_id: int, request: Request):
    return await _perso(perso.toggle_habit, habit_id, (await _json(request)).get("day"))


@app.get("/api/perso/tasks")
async def perso_tasks():
    return await asyncio.to_thread(perso.tasks_view)


@app.post("/api/perso/tasks")
async def perso_task_save(request: Request):
    return await _perso(perso.save_task, await _json(request))


@app.post("/api/perso/tasks/{task_id}/status")
async def perso_task_status(task_id: int, request: Request):
    return await _perso(perso.set_task_status, task_id, (await _json(request)).get("status"))


@app.post("/api/perso/captures")
async def perso_capture_add(request: Request):
    b = await _json(request)
    return await _perso(perso.add_capture, b.get("body"), b.get("context") or "GENERAL")


@app.post("/api/perso/captures/{capture_id}/process")
async def perso_capture_process(capture_id: int, request: Request):
    b = await _json(request)
    return await _perso(perso.process_capture, capture_id, b.get("action"), b.get("quadrant"), b.get("due_date"))


@app.post("/api/perso/import_hos")
async def perso_import_hos():
    res = await asyncio.to_thread(perso.import_hos)
    store.log_event("perso", "import_hos", bool(res.get("ok")), str(res.get("tables") or res.get("error"))[:500])
    return res


# ── Agenda & calendrier (orchestrator/agenda.py) ─────────────────────────────

@app.get("/api/agenda")
async def agenda_view(start: str = "", end: str = "", category: str = ""):
    return await _perso(agenda.view, start or None, end or None, category or None)


@app.post("/api/agenda/events")
async def agenda_event_save(request: Request):
    return await _perso(agenda.save_event, await _json(request))


@app.post("/api/agenda/events/{event_id}/toggle")
async def agenda_event_toggle(event_id: int, request: Request):
    b = await _json(request)
    return await _perso(agenda.toggle_done, event_id, b.get("occurrence_date"))


@app.post("/api/agenda/events/{event_id}/move")
async def agenda_event_move(event_id: int, request: Request):
    b = await _json(request)
    return await _perso(
        agenda.move_event,
        event_id,
        b.get("start_date"),
        b.get("start_time"),
        b.get("end_time"),
        b.get("scope") or "series",
        b.get("occurrence_date"),
    )


@app.delete("/api/agenda/events/{event_id}")
async def agenda_event_delete(event_id: int, scope: str = "series", occurrence_date: str = ""):
    return await _perso(agenda.delete_event, event_id, scope, occurrence_date or None)


@app.post("/api/agenda/events/{event_id}/checklist")
async def agenda_event_checklist(event_id: int, request: Request):
    b = await _json(request)
    return await _perso(
        agenda.update_checklist,
        event_id,
        b.get("action") or "toggle",
        b.get("item_id"),
        b.get("text") or "",
        b.get("items"),
    )


@app.post("/api/agenda/events/{event_id}/timer")
async def agenda_event_timer(event_id: int, request: Request):
    b = await _json(request)
    return await _perso(
        agenda.log_session_time,
        event_id,
        b.get("actual_min") or 0,
        b.get("occurrence_date"),
        bool(b.get("mark_done")),
    )


@app.post("/api/agenda/import_revisions")
async def agenda_import_revisions():
    res = await asyncio.to_thread(agenda.import_revisions)
    store.log_event("agenda", "import_revisions", bool(res.get("ok")), f"+{res.get('inserted', 0)} éléments")
    return res


@app.get("/api/agenda/ics")
async def agenda_export_ics(start: str = "", end: str = ""):
    ics = await _perso(agenda.export_ics, start or None, end or None)
    return Response(
        content=ics,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="horacle-agenda.ics"'},
    )


# ── Learning › Apprendre : hub d'apprentissage (orchestrator/learn_hub.py) ─────────────────────

@app.get("/api/learn")
async def learn_overview():
    return await asyncio.to_thread(learn_hub.overview)


@app.get("/api/learn/review")
async def learn_review_due(
    topic_id: int = 0,
    limit: int = 100,
    deck: str = "",
    due_only: bool = True,
    errors_only: bool = False,
    search: str = "",
    engine: str = "fsrs",
):
    return await asyncio.to_thread(
        learn_hub.due_cards,
        topic_id or None,
        limit,
        deck or None,
        due_only,
        errors_only,
        search,
        engine,
    )


@app.get("/api/learn/topics/{topic_id}")
async def learn_topic(topic_id: int):
    return await _perso(learn_hub.topic, topic_id)


@app.post("/api/learn/topics")
async def learn_topic_save(request: Request):
    return await _perso(learn_hub.save_topic, await _json(request))


@app.post("/api/learn/topics/{topic_id}/steps")
async def learn_step_add(topic_id: int, request: Request):
    b = await _json(request)
    return await _perso(learn_hub.add_step, topic_id, b.get("title"), b.get("detail") or "")


@app.post("/api/learn/steps/{step_id}/toggle")
async def learn_step_toggle(step_id: int):
    return await _perso(learn_hub.toggle_step, step_id)


@app.post("/api/learn/topics/{topic_id}/items")
async def learn_item_add(topic_id: int, request: Request):
    b = await _json(request)
    return await _perso(learn_hub.add_item, topic_id, b.get("kind"), b.get("title"), b.get("url") or "", b.get("body") or "")


@app.post("/api/learn/items/{item_id}")
async def learn_item_update(item_id: int, request: Request):
    return await _perso(learn_hub.update_item, item_id, await _json(request))


@app.post("/api/learn/topics/{topic_id}/cards")
async def learn_cards_add(topic_id: int, request: Request):
    b = await _json(request)
    cards = b.get("cards") if isinstance(b.get("cards"), list) else [b]
    return await _perso(learn_hub.add_cards, topic_id, cards)


@app.post("/api/learn/topics/{topic_id}/import")
async def learn_topic_import(topic_id: int, request: Request):
    b = await _json(request)
    return await _perso(
        learn_hub.import_text,
        topic_id,
        b.get("content") or "",
        b.get("filename") or "import.csv",
        b.get("due"),
    )


@app.post("/api/learn/cards/{card_id}/review")
async def learn_card_review(card_id: int, request: Request):
    b = await _json(request)
    return await _perso(learn_hub.review, card_id, b.get("grade"), b.get("duration_ms"), b.get("engine") or "sm2")


@app.delete("/api/learn/{kind}/{entry_id}")
async def learn_delete(kind: str, entry_id: int):
    return await _perso(learn_hub.delete_entry, kind, entry_id)


@app.post("/api/learn/import_hos")
async def learn_import_hos():
    res = await asyncio.to_thread(learn_hub.import_hos)
    store.log_event("learning", "import_hos", bool(res.get("ok")), str({k: res.get(k) for k in ("topics", "cards", "steps", "error")})[:300])
    return res


# ── Learning & PolyGlot ─────────────────────────────────────────────────────

@app.get("/api/learning/polyglot")
async def learning_polyglot_view():
    return await asyncio.to_thread(learning.overview)


@app.post("/api/learning/polyglot/draw")
async def learning_polyglot_draw():
    res = await asyncio.to_thread(learning.draw_new_daily)
    store.log_event("learning", "polyglot_draw", bool(res.get("ok")), str(res.get("error") or res.get("count") or "")[:200])
    return res


@app.post("/api/learning/polyglot/discover")
async def learning_polyglot_discover(request: Request):
    b = await _json(request)
    res = await asyncio.to_thread(
        learning.discover_wikipedia_topics,
        theme=str(b.get("theme") or "all"),
        count=int(b.get("count") or 3),
    )
    store.log_event("learning", "polyglot_discover", bool(res.get("ok")), str(res.get("error") or len(res.get("added") or []))[:200])
    return res


@app.post("/api/learning/polyglot/topics")
async def learning_polyglot_add_topic(request: Request):
    b = await _json(request)
    try:
        return await asyncio.to_thread(
            learning.add_custom_topic,
            title=b.get("title") or "",
            domain=b.get("domain") or "Général",
            why_to_read=b.get("why_to_read") or "",
            url_fr=b.get("url_fr") or "",
            url_en=b.get("url_en") or "",
            url_es=b.get("url_es") or "",
            queue_now=bool(b.get("queue_now", True)),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/learning/polyglot/preview")
async def learning_polyglot_preview(url: str):
    try:
        return await asyncio.to_thread(learning.fetch_preview, url)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, f"Aperçu Wikipédia indisponible : {exc}") from exc


@app.post("/api/learning/polyglot/articles/{article_id}/complete")
async def learning_polyglot_complete(article_id: int, request: Request):
    b = await _json(request)
    try:
        return await asyncio.to_thread(
            learning.complete_step,
            article_id,
            target_lang=str(b.get("target_lang") or "en"),
            oral_score=int(b.get("oral_score") or 4),
            written_score=int(b.get("written_score") or 4),
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/learning/polyglot/articles/{article_id}/skip")
async def learning_polyglot_skip(article_id: int):
    try:
        return await asyncio.to_thread(learning.skip_article, article_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/learning/polyglot/articles/{article_id}/enqueue")
async def learning_polyglot_enqueue(article_id: int):
    try:
        return await asyncio.to_thread(learning.enqueue_article, article_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/learning/polyglot/vocab")
async def learning_polyglot_add_vocab(request: Request):
    b = await _json(request)
    try:
        return await asyncio.to_thread(
            learning.add_vocab,
            word=b.get("word") or "",
            translation=b.get("translation") or "",
            lang=b.get("lang") or "en",
            article_id=b.get("article_id"),
            note=b.get("note") or "",
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.delete("/api/learning/polyglot/vocab/{vocab_id}")
async def learning_polyglot_del_vocab(vocab_id: int):
    return await asyncio.to_thread(learning.delete_vocab, vocab_id)


# ── productivité, Temps d'écran Mac/iPhone, GitHub & rendement ──────────────

ALLOWED_SETTINGS_URLS = {
    "full_disk": "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles",
    "accessibility": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
}


@app.get("/api/activity")
def activity_view(period: str = "today", day: str = "", refresh: bool = False):
    if period not in ("today", "7d", "30d"):
        raise HTTPException(400, "period : today | 7d | 30d")
    if day and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise HTTPException(400, "day attendu au format AAAA-MM-JJ")
    if refresh:
        activity_bridge.invalidate()
        return activity.dashboard(REG, period=period, day=day, refresh=True)
    return activity_bridge.overview(REG, period=period, day=day)


@app.get("/api/activity/github")
def activity_github(days: int = 30, refresh: bool = False):
    d = max(1, min(days, 90))
    if refresh:
        activity_bridge.invalidate()
        return github_tracker.summary(REG, days=d, refresh=True)
    return activity_bridge.github(REG, days=d)


@app.post("/api/activity/sync")
async def activity_sync():
    activity.ensure_default_rules()
    rules = store.activity_rules()
    st_res = await asyncio.to_thread(
        screentime.sync_to_store,
        30,
        lambda b, a, t: activity.classify_activity(b, a, t, rules=rules),
    )
    gh_res = await asyncio.to_thread(github_tracker.summary, REG, 30, True)
    activity_bridge.invalidate()
    store.log_event(
        "activity",
        "sync",
        bool(st_res.get("ok") or gh_res.get("ok")),
        f"ScreenTime={st_res.get('ok')} · GitHub={gh_res.get('remote_ok')}",
    )
    return {"ok": True, "screentime": st_res, "github_ok": gh_res.get("remote_ok", False)}


@app.post("/api/activity/gaps/{gap_id}/resolve")
async def activity_gap_resolve(gap_id: int, request: Request):
    b = await _json(request)
    status = str(b.get("status") or "resolved").strip()
    project = str(b.get("project") or "perso").strip()
    kind = str(b.get("kind") or activity.project_meta(project)["kind"]).strip().upper()
    if kind not in ("VALUE", "WASTE", "NEUTRAL"):
        raise HTTPException(400, "kind : VALUE | WASTE | NEUTRAL")
    note = str(b.get("note") or "").strip()
    try:
        gap = store.resolve_activity_gap(gap_id, project=project, kind=kind, note=note, status=status)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not gap:
        raise HTTPException(404, "absence introuvable")
    activity_bridge.invalidate()
    return {"ok": True, "gap": gap}


@app.post("/api/activity/manual")
async def activity_manual(request: Request):
    b = await _json(request)
    day_s = str(b.get("day") or date.today().isoformat()).strip()
    start_s = str(b.get("start_time") or "09:00").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day_s) or not re.fullmatch(r"\d{2}:\d{2}", start_s):
        raise HTTPException(400, "day (AAAA-MM-JJ) et start_time (HH:MM) attendus")
    try:
        dur_min = int(b.get("duration_min") or 0)
    except (TypeError, ValueError):
        raise HTTPException(400, "duration_min entier attendu")
    if dur_min < 1 or dur_min > 16 * 60:
        raise HTTPException(400, "duration_min doit être entre 1 et 960")
    project = str(b.get("project") or "edhec").strip()
    kind = str(b.get("kind") or activity.project_meta(project)["kind"]).strip().upper()
    if kind not in ("VALUE", "WASTE", "NEUTRAL"):
        raise HTTPException(400, "kind : VALUE | WASTE | NEUTRAL")
    note = str(b.get("note") or "Saisie hors-Mac").strip()
    ts = datetime.strptime(f"{day_s} {start_s}", "%Y-%m-%d %H:%M").timestamp()
    sid = store.add_activity_sample(
        ts=ts,
        day=day_s,
        duration_s=dur_min * 60,
        source="manual",
        device="Hors-Mac",
        bundle_id="offmac.manual",
        app_name=note,
        window_title="",
        project=project,
        kind=kind,
    )
    activity_bridge.invalidate()
    return {"ok": True, "id": sid}


@app.post("/api/activity/rules")
async def activity_rule_add(request: Request):
    b = await _json(request)
    match_type = str(b.get("match_type") or "").strip()
    bundle_id = str(b.get("bundle_id") or "").strip()
    pattern = str(b.get("pattern") or "").strip()
    project = str(b.get("project") or "").strip()
    if not project:
        raise HTTPException(400, "project requis")
    kind = str(b.get("kind") or activity.project_meta(project)["kind"]).strip().upper()
    if kind not in ("VALUE", "WASTE", "NEUTRAL"):
        raise HTTPException(400, "kind : VALUE | WASTE | NEUTRAL")
    if match_type in ("title_contains", "app_name") and not pattern:
        raise HTTPException(400, "pattern requis")
    if match_type == "bundle_id" and not bundle_id:
        raise HTTPException(400, "bundle_id requis")
    if match_type == "bundle_title" and (not bundle_id or not pattern):
        raise HTTPException(400, "bundle_id et pattern requis")
    try:
        prio = int(b.get("priority") or 20)
        rule = store.upsert_activity_rule(match_type, bundle_id, pattern, project, kind=kind, priority=prio, builtin=0)
    except ValueError as e:
        raise HTTPException(400, str(e))
    reclassified = 0
    if b.get("reclassify", True):
        reclassified = store.reclassify_activity(
            bundle_id if match_type in ("bundle_id", "bundle_title") else "",
            pattern if match_type in ("title_contains", "bundle_title", "app_name") else "",
            project,
            kind,
        )
    activity_bridge.invalidate()
    return {"ok": True, "rule": rule, "reclassified": reclassified}


@app.delete("/api/activity/rules/{rule_id}")
def activity_rule_delete(rule_id: int):
    if not store.delete_activity_rule(rule_id):
        raise HTTPException(404, "règle introuvable ou règle intégrée protégée")
    activity_bridge.invalidate()
    return {"ok": True}


@app.post("/api/activity/block-reclassify")
async def activity_block_reclassify(request: Request):
    b = await _json(request)
    day_s = str(b.get("day") or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day_s):
        raise HTTPException(400, "day attendu au format AAAA-MM-JJ")
    try:
        start_ts = float(b.get("start_ts"))
        end_ts = float(b.get("end_ts"))
    except (TypeError, ValueError):
        raise HTTPException(400, "start_ts et end_ts numériques attendus")
    if end_ts < start_ts:
        raise HTTPException(400, "end_ts doit être >= start_ts")
    project = str(b.get("project") or "").strip()
    if not project:
        raise HTTPException(400, "project requis")
    kind = str(b.get("kind") or activity.project_meta(project)["kind"]).strip().upper()
    if kind not in ("VALUE", "WASTE", "NEUTRAL"):
        raise HTTPException(400, "kind : VALUE | WASTE | NEUTRAL")
    res = store.upsert_activity_override(day_s, start_ts, end_ts, project, kind)
    activity_bridge.invalidate()
    return {"ok": True, **res}


@app.post("/api/activity/open-settings")
async def activity_open_settings(request: Request):
    b = await _json(request)
    pane = str(b.get("pane") or "").strip()
    url = ALLOWED_SETTINGS_URLS.get(pane)
    if not url:
        raise HTTPException(400, "pane : full_disk | accessibility")
    await asyncio.create_subprocess_exec("open", url, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    return {"ok": True, "pane": pane}


# ── VPS : pont SSH, backtests MT5, tâches déléguées ────────────────────────

@app.get("/api/vps")
def vps_view(refresh: bool = False):
    return vps_bridge.overview(refresh=refresh)


@app.get("/api/vps/sentinel")
def vps_sentinel_status():
    return sentinel.status()


@app.post("/api/vps/sentinel/deploy/{node_id}")
def vps_sentinel_deploy(node_id: str):
    r = sentinel.deploy(node_id)
    store.log_event(f"sentinel:{node_id}", "deploy", bool(r.get("ok")), r.get("error") or "veille en place")
    return r


@app.post("/api/vps/sentinel/send_links")
def vps_sentinel_send_links():
    return sentinel.send_links()


@app.post("/api/vps/sentinel/uninstall/{node_id}")
def vps_sentinel_uninstall(node_id: str):
    r = sentinel.uninstall(node_id)
    store.log_event(f"sentinel:{node_id}", "uninstall", bool(r.get("ok")), r.get("error") or r.get("detail") or "")
    return r


@app.get("/api/vps/positions")
async def vps_positions_view(refresh: bool = False):
    if refresh or vps_positions.state()["checked_at"] is None:
        return await asyncio.to_thread(vps_positions.check, False, due_only=False)
    return vps_positions.state()


@app.get("/api/vps/nodes")
def vps_nodes_get():
    return {
        "ok": True,
        "nodes": vps_positions.load_nodes(),
        "ovh_setup_command": vps_positions.ovh_setup_command(),
    }


@app.post("/api/vps/nodes")
async def vps_nodes_save(request: Request):
    b = await _json(request)
    try:
        nodes = await asyncio.to_thread(vps_positions.upsert_node, b)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    nid = str(b.get("id") or "")
    with vps_positions._lock:
        vps_positions._node_last_probe.pop(nid, None)
        vps_positions._node_cache.pop(nid, None)
    store.log_event("vps_positions", "node_config", True, f"id={nid}")
    return {"ok": True, "nodes": nodes}


@app.post("/api/vps/nodes/{nid}/test")
async def vps_node_test(nid: str):
    nodes = vps_positions.load_nodes()
    node = next((n for n in nodes if n["id"] == nid), None)
    if not node:
        raise HTTPException(404, f"nœud inconnu : {nid}")
    cfg = vps_positions._node_to_vps_cfg(node)
    try:
        res = await asyncio.to_thread(vps.test_connection, cfg)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    store.log_event("vps_positions", "node_test", bool(res.get("ok")), f"{nid} : {res.get('detail', '')}"[:300])
    return res


@app.get("/api/vps/telegram")
def vps_telegram_get():
    return {"ok": True, "telegram": vps_positions.public_telegram_config()}


@app.post("/api/vps/telegram")
async def vps_telegram_save(request: Request):
    b = await _json(request)
    tg = await asyncio.to_thread(vps_positions.save_telegram_config, b)
    store.log_event("vps_positions", "telegram_config", True, f"enabled={tg['enabled']} ready={tg['ready']}")
    return {"ok": True, "telegram": tg}


@app.post("/api/vps/telegram/test")
async def vps_telegram_test():
    res = await asyncio.to_thread(
        vps_positions.send_telegram,
        "✅ UMAMI : notifications Telegram VPS MT5 opérationnelles.",
        force=True,
    )
    if not res.get("ok"):
        raise HTTPException(400, res.get("error") or "échec envoi Telegram")
    return res


@app.get("/api/vps/config")
def vps_config_get():
    cfg = vps.load_config()
    return {"ok": True, "config": cfg, "status": vps.config_status(cfg), "ssh_env": vps.discover_ssh_environment()}


@app.post("/api/vps/config")
async def vps_config_save(request: Request):
    b = await _json(request)
    try:
        cfg = vps.save_config(b)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    vps_bridge.invalidate()
    st = vps.config_status(cfg)
    store.log_event("vps", "config", True, f"{st['connection_state']} · {st['target_display']}")
    return {"ok": True, "config": cfg, "status": st}


@app.post("/api/vps/test")
async def vps_test():
    try:
        res = await asyncio.to_thread(vps.test_connection)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    store.log_event("vps", "test", bool(res.get("ok")), str(res.get("detail") or "")[:300])
    return res


@app.post("/api/vps/health")
async def vps_health():
    try:
        res = await asyncio.to_thread(vps.probe_health)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    store.log_event("vps", "health", bool(res.get("ok")), str(res.get("error") or "ok")[:300])
    return res


@app.get("/api/vps/profiles")
def vps_profiles():
    return {"ok": True, "profiles": vps.list_profiles()}


@app.post("/api/vps/preview")
async def vps_preview(request: Request):
    b = await _json(request)
    kind = str(b.get("kind") or "mt5_backtest").strip()
    params = b.get("params") if isinstance(b.get("params"), dict) else b
    try:
        return vps.preview_task(kind, params)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))


@app.get("/api/vps/jobs")
def vps_jobs_list(kind: str | None = None, status: str | None = None, limit: int = 100):
    return {"ok": True, "jobs": store.vps_jobs(kind=kind or None, status=status or None, limit=max(1, min(limit, 200)))}


@app.post("/api/vps/jobs/import")
async def vps_job_import(request: Request):
    b = await _json(request)
    content = b.get("content")
    if not isinstance(content, str) or not content.strip():
        raise HTTPException(400, "contenu de résultat manquant")
    try:
        job = vps.import_result(
            str(b.get("filename") or "result.json"),
            content,
            fmt=str(b.get("fmt") or "auto"),
            title=str(b.get("title") or ""),
            strategy_id=str(b.get("strategy_id") or ""),
            symbol=str(b.get("symbol") or ""),
            timeframe=str(b.get("timeframe") or ""),
        )
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    vps_bridge.invalidate()
    return {"ok": True, "job": job}


@app.get("/api/vps/jobs/{job_uid}")
def vps_job_detail(job_uid: str):
    detail = vps.get_job_detail(job_uid)
    if not detail:
        raise HTTPException(404, "job VPS introuvable")
    return {"ok": True, "job": detail}


@app.post("/api/vps/jobs")
async def vps_job_create(request: Request):
    b = await _json(request)
    kind = str(b.get("kind") or "mt5_backtest").strip()
    params = b.get("params") if isinstance(b.get("params"), dict) else b
    dry_run = bool(b.get("dry_run", True))
    try:
        job = vps.create_job(
            kind,
            params,
            dry_run=dry_run,
            title=str(b.get("title") or ""),
            strategy_id=str(b.get("strategy_id") or ""),
        )
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    vps_bridge.invalidate()
    return {"ok": True, "job": job}


@app.post("/api/vps/jobs/{job_uid}/run")
def vps_job_run(job_uid: str):
    try:
        job = vps.run_prepared_job(job_uid)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    vps_bridge.invalidate()
    return {"ok": True, "job": job}


@app.post("/api/vps/jobs/{job_uid}/cancel")
def vps_job_cancel(job_uid: str):
    try:
        job = vps.cancel_job(job_uid)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    vps_bridge.invalidate()
    return {"ok": True, "job": job}


@app.get("/api/vps/jobs/{job_uid}/download/{artifact}")
def vps_job_download(job_uid: str, artifact: str):
    try:
        path = vps.artifact_path(job_uid, artifact)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    return FileResponse(path, filename=path.name)


@app.get("/api/vps/tunnels")
def vps_tunnels_list():
    return {"ok": True, "tunnels": vps.list_tunnels()}


@app.post("/api/vps/tunnels")
async def vps_tunnel_create(request: Request):
    b = await _json(request)
    try:
        t = vps.create_tunnel(
            str(b.get("name") or ""),
            b.get("local_port") or 0,
            b.get("remote_port") or 0,
            str(b.get("remote_host") or "127.0.0.1"),
            str(b.get("note") or ""),
        )
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    vps_bridge.invalidate()
    return {"ok": True, "tunnel": t}


@app.post("/api/vps/tunnels/{tid}/start")
def vps_tunnel_start(tid: int):
    try:
        t = vps.start_tunnel(tid)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    vps_bridge.invalidate()
    return {"ok": True, "tunnel": t}


@app.post("/api/vps/tunnels/{tid}/stop")
def vps_tunnel_stop(tid: int):
    try:
        t = vps.stop_tunnel(tid)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    vps_bridge.invalidate()
    return {"ok": True, "tunnel": t}


@app.delete("/api/vps/tunnels/{tid}")
def vps_tunnel_delete(tid: int):
    try:
        ok = vps.delete_tunnel(tid)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    vps_bridge.invalidate()
    return {"ok": ok}


@app.post("/api/vps/bootstrap")
async def vps_bootstrap():
    try:
        res = await asyncio.to_thread(vps.bootstrap_remote)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    vps_bridge.invalidate()
    return res


@app.get("/api/vps/processes")
async def vps_processes():
    try:
        return await asyncio.to_thread(vps.list_remote_processes)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))


@app.get("/api/vps/fs")
async def vps_fs_browse(path: str = ""):
    try:
        return await asyncio.to_thread(vps.browse_remote, path)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))


@app.get("/api/vps/fs/preview")
async def vps_fs_preview(path: str):
    try:
        return await asyncio.to_thread(vps.read_remote_file, path)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))


@app.get("/api/vps/fs/download")
async def vps_fs_download(path: str, background_tasks: BackgroundTasks):
    try:
        local = await asyncio.to_thread(vps.download_remote_file, path)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    orig = Path(path.replace("\\", "/")).name or local.name
    background_tasks.add_task(local.unlink, missing_ok=True)
    return FileResponse(local, filename=orig)


@app.post("/api/vps/fs/mkdir")
async def vps_fs_mkdir(request: Request):
    b = await _json(request)
    try:
        return await asyncio.to_thread(vps.mkdir_remote, str(b.get("path") or ""))
    except vps.VpsError as e:
        raise HTTPException(400, str(e))


@app.post("/api/vps/fs/upload")
async def vps_fs_upload(request: Request):
    b = await _json(request)
    remote_dir = str(b.get("remote_dir") or "")
    local_dir = str(b.get("local_dir") or "").strip()
    local_path = str(b.get("local_path") or "").strip()
    try:
        if local_dir or (local_path and Path(os.path.expanduser(local_path)).is_dir()):
            return await asyncio.to_thread(vps.upload_dir_to_vps, local_dir or local_path, remote_dir)
        return await asyncio.to_thread(
            vps.upload_file_to_vps,
            remote_dir,
            str(b.get("filename") or ""),
            content_b64=str(b.get("content_b64") or ""),
            local_path=local_path,
        )
    except vps.VpsError as e:
        raise HTTPException(400, str(e))


@app.post("/api/vps/fs/import")
async def vps_fs_import(request: Request):
    b = await _json(request)
    try:
        job = await asyncio.to_thread(
            vps.import_remote_file,
            str(b.get("remote_path") or ""),
            title=str(b.get("title") or ""),
            strategy_id=str(b.get("strategy_id") or ""),
            symbol=str(b.get("symbol") or ""),
            timeframe=str(b.get("timeframe") or ""),
        )
    except vps.VpsError as e:
        raise HTTPException(400, str(e))
    vps_bridge.invalidate()
    return {"ok": True, "job": job}


@app.delete("/api/vps/fs")
async def vps_fs_delete(path: str):
    try:
        return await asyncio.to_thread(vps.delete_remote_file, path)
    except vps.VpsError as e:
        raise HTTPException(400, str(e))


# ── paysages des tuiles (photos facultatives : web/landscapes/<projet>.jpg) ──────

@app.get("/api/landscapes")
def landscapes():
    d = WEB / "landscapes"
    out: dict[str, str] = {}
    if d.is_dir():
        for f in sorted(d.iterdir()):
            if f.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"} and f.stem in REG.projects:
                out[f.stem] = f"/static/landscapes/{f.name}"
    return out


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


@app.post("/api/backups/verify")
async def backups_verify():
    v = await _verify_backups_once("manuelle")
    if "busy" in v:
        raise HTTPException(409, v["busy"])
    return {"ok": bool(v.get("ok")), "verify": v}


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


# ── actualisation commune ─────────────────────────────────────────────────

@app.get("/api/refresh")
async def refresh_status():
    hours = REG.refresh_hours
    job = (await health.launchd_table()).get(refresh.LABEL)
    return {"hours": list(hours), "due": refresh.due_slot(hours), "last_slot": refresh.last_slot(),
            "next": refresh.next_slot(hours), "running": _refresh_lock.locked(),
            "actions": [{"project": p, "what": w} for p, w, _ in refresh.ACTIONS],
            "launchd": {"label": refresh.LABEL, "loaded": job is not None},
            "runs": store.events_of("refresh", 40)}


@app.post("/api/refresh/run")
async def refresh_run(slot: str = "manual"):
    """slot=auto : créneau échu du jour, une seule fois (agent launchd) ; sinon actualisation manuelle immédiate."""
    if _refresh_lock.locked():
        return {"ok": True, "busy": True}
    if slot == "auto":
        due = refresh.due_slot(REG.refresh_hours)
        if not due or due == refresh.last_slot():
            return {"ok": True, "skipped": due or "aucun créneau échu"}
        asyncio.create_task(_refresh_once(due, "agent launchd"))
        return {"ok": True, "started": due}
    asyncio.create_task(_refresh_once(None, "manuel"))
    return {"ok": True, "started": "manuel"}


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
        if d and d.get("version") == digest.VERSION:
            return d
    d = digest.build(refresh=refresh)
    store.log_event("digest", "build", True, "manuel" if refresh else "à la demande")
    return d


@app.get("/api/digest/days")
def digest_days():
    return store.digest_days()


# ── World Monitor (page /monitor, nouvel onglet) ──────────────────────────────

@app.get("/api/world/heat")
def world_heat():
    """Chaleur par pays : sujets repris par les médias (24 h) et publications fortes (−24 h à +72 h)."""
    return world_bridge.heat()


@app.get("/api/world/country/{iso}")
def world_country(iso: int):
    """Fiche d'un pays : publications passées et à venir, surprise, Tendance, 3 articles, échanges commerciaux."""
    if not 0 < iso < 1000:
        raise HTTPException(400, "code pays iso numérique attendu")
    return world_bridge.country(iso)


@app.get("/api/world/reserves")
def world_reserves():
    """Stocks par pays (iso numérique) : monnaie, réserves de change, or, pétrole, gaz, mines. Source : Hub, Liquidité."""
    return world_bridge.reserves()


@app.get("/api/world/pulse")
def world_pulse(hours: float = 6.0):
    """World Monitor en direct : dépêches, squawk et publications des dernières heures, rattachées aux pays."""
    return world_bridge.pulse(max(0.5, min(float(hours), 24.0)))


@app.get("/api/world/live")
def world_live(refresh: bool = False):
    """Direct Bloomberg du moment (identifiant YouTube relu sur la chaîne toutes les 10 min) ou lien de repli."""
    return world_bridge.live(refresh=refresh)


@app.get("/monitor")
def monitor_page():
    return FileResponse(WEB / "monitor.html", headers={"Cache-Control": "no-cache"})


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
