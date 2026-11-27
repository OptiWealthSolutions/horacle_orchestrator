"""Actualisation commune de l'écosystème, aux heures de `refresh_hours` (services.toml : 07:00, 12:00, 20:00).

Chaque projet relance ce que SON API expose, rien d'autre (règle 1) : modèles du desk du Hub, ingestion de
Research Platform, relevés MT5 du Track Record, relève des offres d'Apply Tracker ; Thanos, le banc PropFirm et
Horacle OS sont relus (fichiers, banc, SQLite en lecture seule). Puis le digest du jour est reconstruit.

Déclenchement : l'agent launchd `io.horacle.refresh` (StartCalendarInterval : un créneau manqué pendant la veille
est rattrapé au réveil) et, en secours, la boucle de l'orchestrateur, qui rattrape le dernier créneau échu non
fait (Mac éteint, orchestrateur arrêté). Un créneau ne tourne qu'une fois par jour.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from . import digest, store
from .bridges import applytracker, horacle_os, hub, proplab, research, thanos, track


def _hub() -> dict:
    out = {m: hub.refresh(m) for m in hub.DESK_MODELS}
    bad = [m for m, r in out.items() if not r.get("ok")]
    return {"ok": not bad, "error": ", ".join(f"{m} : {out[m].get('error')}" for m in bad) or None,
            "detail": f"{len(out) - len(bad)}/{len(out)} modèles relancés"}


def _reread(fn: Callable[..., dict]) -> Callable[[], dict]:
    def go() -> dict:
        r = fn(refresh=True)
        return {"ok": bool(r.get("ok")), "error": r.get("error"), "detail": "relu"}
    return go


LABEL = "io.horacle.refresh"  # agent launchd installé par scripts/refresh_job.sh


# (projet, ce qui est actualisé, action)
ACTIONS: tuple[tuple[str, str, Callable[[], dict]], ...] = (
    ("hub", "modèles du desk (Edge Finder, ELSM, zones)", _hub),
    ("research", "ingestion des sources", research.ingest),
    ("track", "relevés MT5 du VPS", track.ingest),
    ("apply", "relève des offres", applytracker.sync),
    ("proplab", "catalogue et paniers du banc", _reread(proplab.overview)),
    ("thanos", "ledger, stratégies, hypothèses", _reread(thanos.overview)),
    ("os", "journée Horacle OS", _reread(horacle_os.overview)),
)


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

    with ThreadPoolExecutor(len(ACTIONS)) as ex:
        results = list(ex.map(one, ACTIONS))
    try:
        digest.build(refresh=True)
        dg = True
    except Exception:
        dg = False
    n_ok = sum(r["ok"] for r in results)
    detail = f"{slot or 'hors créneau'} · {why} · {n_ok}/{len(results)} projets" + ("" if dg else " · digest en échec")
    store.log_event("refresh", "slot" if slot else "manual", n_ok == len(results) and dg, detail)
    return {"slot": slot, "why": why, "results": results, "digest": dg}
