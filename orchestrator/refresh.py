"""Actualisation commune de l'écosystème, aux heures de `refresh_hours` (services.toml : 07:00, 12:00, 20:00).

D'abord, les services tombés sont relancés (launchd déchargé, serveur arrêté ; jamais l'app Horacle OS). Puis chaque
projet relance ce que SON API expose, rien d'autre (règle 1) : familles de données périmées et modèles vieillis du Hub
(planificateur `/api/admin/data/*`, `/api/refresh/{modèle}`), ingestion de Research Platform, relevés MT5 du Track
Record, relève des offres d'Apply Tracker ; Thanos, le banc PropFirm et Horacle OS sont relus (fichiers, banc, SQLite
en lecture seule). Puis le digest du jour est reconstruit. Chaque résultat va au journal (`refresh:<projet>`).

Déclenchement : l'agent launchd `io.horacle.refresh` (StartCalendarInterval, plus un passage toutes les 15 min
qui relance l'orchestrateur s'il est tombé et rattrape le créneau échu ; un créneau manqué pendant la veille est
rattrapé au réveil) et, en secours, la boucle de l'orchestrateur, qui rattrape le dernier créneau échu non
fait (Mac éteint, orchestrateur arrêté). Un créneau ne tourne qu'une fois par jour.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from . import control, digest, health, registry, store
from .bridges import applytracker, horacle_os, hub, proplab, research, thanos, track

HUB_DATA_MAX_AGE = 4.0  # h : une famille de données plus vieille est relancée à chaque créneau (hebdo : si périmée)
HUB_MODEL_MAX_AGE = 4.0  # h : idem pour les modèles ; les modèles du desk sont toujours recalculés
HUB_DATA_WAIT = 900  # s : attente des familles relancées avant de recalculer les modèles
HUB_MODEL_WAIT = 600  # s : attente d'un modèle en calcul
HUB_WORKERS = 3  # modèles calculés en même temps (le Hub calcule en tâche de fond : ne pas tout lancer d'un coup)
POLL = 10.0
_sleep = time.sleep


def _old(age, limit: float) -> bool:
    return age is None or age >= limit


def hub_tiers_due(tiers: list[dict]) -> list[str]:
    """Familles à relancer : périmées, en erreur, ou plus vieilles que HUB_DATA_MAX_AGE (sauf hebdomadaires)."""
    return [t["id"] for t in tiers if t.get("refreshable", True) and (
        t.get("stale") or t.get("status") not in (None, "ok")
        or (t.get("cadence") != "hebdomadaire" and _old(t.get("age_hours"), HUB_DATA_MAX_AGE)))]


def hub_models_due(models: list[dict]) -> list[str]:
    due = [m["id"] for m in models if m.get("status") == "error" or _old(m.get("cache_age_hours"), HUB_MODEL_MAX_AGE)]
    return sorted(set(due) | set(hub.DESK_MODELS), key=lambda m: (m not in hub.DESK_MODELS, m))


def _wait_tiers(ids: list[str], before: dict[str, str | None]) -> list[str]:
    """Attend que chaque famille relancée ait une nouvelle date d'exécution ; renvoie celles restées en plan."""
    left, t0 = set(ids), time.monotonic()
    while left and time.monotonic() - t0 < HUB_DATA_WAIT:
        _sleep(POLL)
        d = hub.data_tiers()
        if d.get("ok"):
            left -= {t["id"] for t in d["tiers"] if t["id"] in left and t.get("last_run") != before.get(t["id"])}
    return sorted(left)


def _model(mid: str) -> dict:
    r = hub.refresh(mid)
    if not r.get("ok"):
        return {"model": mid, "ok": False, "error": r.get("error")}
    t0 = time.monotonic()
    while time.monotonic() - t0 < HUB_MODEL_WAIT:
        _sleep(POLL)
        st = hub.model_status(mid)
        if st.get("ok") and st.get("status") != "computing":
            ok = st.get("status") == "ready"
            return {"model": mid, "ok": ok, "error": None if ok else (st.get("error") or st.get("status"))}
    return {"model": mid, "ok": False, "error": f"toujours en calcul après {HUB_MODEL_WAIT // 60} min"}


def _hub() -> dict:
    """Données périmées du Hub, puis ses modèles (tous ceux qui ont vieilli, et toujours ceux du desk)."""
    d = hub.data_tiers()
    tiers = hub_tiers_due(d["tiers"]) if d.get("ok") else []
    before = {t["id"]: t.get("last_run") for t in d.get("tiers") or []}
    launched = [t for t in tiers if hub.refresh_tier(t).get("ok")]
    late = _wait_tiers(launched, before) if launched else []
    m = hub.models()
    ids = hub_models_due(m["models"]) if m.get("ok") else list(hub.DESK_MODELS)
    with ThreadPoolExecutor(HUB_WORKERS) as ex:
        res = list(ex.map(_model, ids))
    bad = [r for r in res if not r["ok"]]
    errs = ([f"planificateur : {d.get('error')}"] if not d.get("ok") else []) \
        + [f"famille {t} non relancée" for t in tiers if t not in launched] \
        + [f"famille {t} sans nouvelle exécution" for t in late] + [f"{r['model']} : {r['error']}" for r in bad]
    detail = (f"données : {len(launched)} famille(s) relancée(s){' (' + ', '.join(launched) + ')' if launched else ''}"
              f" · modèles : {len(res) - len(bad)}/{len(res)} prêts")
    return {"ok": not errs, "error": "; ".join(errs) or None, "detail": detail}


def _reread(fn: Callable[..., dict]) -> Callable[[], dict]:
    def go() -> dict:
        r = fn(refresh=True)
        return {"ok": bool(r.get("ok")), "error": r.get("error"), "detail": "relu"}
    return go


LABEL = "io.horacle.refresh"  # agent launchd installé par scripts/refresh_job.sh


# (projet, ce qui est actualisé, action)
ACTIONS: tuple[tuple[str, str, Callable[[], dict]], ...] = (
    ("hub", "données périmées et modèles du Hub", _hub),
    ("hub", "brief du matin (LLM)", hub.morning_brief),
    ("research", "ingestion des sources", research.ingest),
    ("track", "relevés MT5 du VPS", track.ingest),
    ("apply", "relève des offres", applytracker.sync),
    ("proplab", "catalogue et paniers du banc", _reread(proplab.overview)),
    ("thanos", "ledger, stratégies, hypothèses", _reread(thanos.overview)),
    ("os", "journée Horacle OS", _reread(horacle_os.overview)),
)


ENSURE_CONTROLS = ("launchd", "process")  # l'app Horacle OS (control « app ») n'est jamais ouverte d'office
ENSURE_ROLES = {"ui", "api", "job"}  # pas les serveurs « dev » ni les outils annexes


async def _ensure_up() -> list[dict]:
    """Relance les services tombés (launchd déchargé, serveur arrêté) avant d'actualiser : sans eux, rien ne suit."""
    reg = registry.load()
    states = await health.probe_all(reg)
    out = []
    for svc in reg.services.values():
        st = states.get(svc.id) or {}
        if not svc.enabled or svc.control not in ENSURE_CONTROLS or svc.role not in ENSURE_ROLES:
            continue
        ld = st.get("launchd") or {}
        down = (svc.kind == "job" and not ld.get("loaded")) or (svc.kind == "server" and st.get("state") == "down")
        if not down:
            continue
        try:
            out.append({"service": svc.id, "ok": True, "detail": await control.act(svc, "start")})
        except Exception as e:  # journalisé par control.act
            out.append({"service": svc.id, "ok": False, "detail": f"{type(e).__name__}: {e}"})
    return out


def ensure_up() -> list[dict]:
    try:
        res = asyncio.run(_ensure_up())
    except Exception as e:
        store.log_event("refresh", "services", False, f"{type(e).__name__}: {e}")
        return []
    if res:
        _sleep(20)  # laisser les serveurs ouvrir leur port avant d'interroger leurs API
    return res


def slot_id(day: str, hour: int) -> str:
    return f"{day} {hour:02d}:00"


def due_slot(hours: tuple[int, ...], now: datetime | None = None) -> str | None:
    """Dernier créneau échu aujourd'hui (07:00, 12:00 ou 20:00), ou None avant le premier."""
    now = now or datetime.now()
    past = [h for h in hours if h <= now.hour]
    return slot_id(now.date().isoformat(), past[-1]) if past else None


def next_slot(hours: tuple[int, ...], now: datetime | None = None) -> str | None:
    now = now or datetime.now()
    nxt = [h for h in hours if h > now.hour]
    if nxt:
        return slot_id(now.date().isoformat(), nxt[0])
    return slot_id((now.date() + timedelta(days=1)).isoformat(), hours[0]) if hours else None


def last_slot() -> str | None:
    e = store.last_event("refresh", "slot")
    return e["detail"].split(" · ")[0] if e else None


def run(slot: str | None, why: str) -> dict:
    """Lance toutes les actions en parallèle ; chaque résultat va au journal. Ne lève jamais."""
    def one(item):
        pid, what, fn = item
        try:
            r = fn() or {}
        except Exception as e:  # une action ne doit pas faire tomber les autres
            r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        ok = bool(r.get("ok"))
        store.log_event(f"refresh:{pid}", "actualisation", ok, f"{what} · {r.get('error') or r.get('detail') or 'ok'}")
        return {"project": pid, "what": what, "ok": ok, "error": r.get("error")}

    started = ensure_up()
    with ThreadPoolExecutor(len(ACTIONS)) as ex:
        results = list(ex.map(one, ACTIONS))
    try:
        digest.build(refresh=True)
        dg = True
    except Exception:
        dg = False
    n_ok = sum(r["ok"] for r in results)
    detail = f"{slot or 'hors créneau'} · {why} · {n_ok}/{len(results)} projets" + ("" if dg else " · digest en échec")
    if started:
        detail += " · relancés : " + ", ".join(f"{r['service']}{'' if r['ok'] else ' (échec)'}" for r in started)
    store.log_event("refresh", "slot" if slot else "manual", n_ok == len(results) and dg, detail)
    return {"slot": slot, "why": why, "results": results, "digest": dg, "started": started}
