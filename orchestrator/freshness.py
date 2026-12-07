"""Garde de fraîcheur de l'écosystème : aucune donnée périmée ne doit passer inaperçue.

Toutes les 5 minutes (boucle de l'orchestrateur), lit la garde du Hub (`/api/status` : une ligne par source, avec
seuil, âge, statut et, quand le Hub le fournit, `fix` = où corriger) et la santé de Research Platform. Chaque source
qui passe périmée ou en échec produit :
- une ligne ERROR `[STALE]` dans le log de l'orchestrateur (source, âge, seuil, où corriger) ;
- un événement dans le journal (`fresh:<source>`), visible dans la vue Journal ;
- une notification macOS (une seule fois par passage en périmé, pas à chaque sondage).
Le retour à la normale est journalisé de la même façon. L'UI affiche une bannière rouge sur toutes les pages, et le
desk bloque un trade dont une source critique est périmée (`DESK_CRITICAL`).
"""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta

from . import edge, store, track_live
from . import httpclient as httpx
from .bridges import hub, research

log = logging.getLogger("orchestrator.freshness")

EVERY_S = 300
BAD = ("périmé", "échec", "erreur", "error", "stale", "failed")
WARN = ("dégradé", "degraded", "warning")
# Sources du Hub dont le desk dépend : périmées, elles bloquent la checklist (case « données fraîches »)
DESK_CRITICAL = {
    "model:edge_finder": "Edge Finder", "data:edge_finder_v2": "entrées de l'Edge Finder", "data:daily_bars": "cours 1d",
    "data:calendar": "agenda", "cot:report": "COT", "data:positioning": "positionnement COT",
    "retail:sentiment": "retail", "model:seasonality": "saisonnalité", "desk:consensus": "consensus des zones",
}
# Où corriger, quand le Hub ne le dit pas lui-même
HUB_FIX = ("Hub : `curl -s http://127.0.0.1:8000/api/status` (champ detail), logs du service io.horacle.hub "
           "(vue Système › Journal), puis relance de la source (`POST /api/refresh/<model>` ou job du Hub) ; "
           "un correctif se fait dans une session du dépôt Horacle Hub.")

_state: dict = {"checked_at": None, "items": [], "errors": {}}
_known: dict[str, str] = {}  # id → niveau déjà signalé (pour n'alerter qu'au changement)
_lock = threading.Lock()


def _level(status: str | None, stale: bool | None) -> str:
    s = str(status or "").lower()
    if stale or any(b in s for b in BAD):
        return "error"
    if any(w in s for w in WARN):
        return "warn"
    return "ok"


def _hub_items() -> tuple[list[dict], str | None]:
    try:
        r = httpx.get(f"{hub.BASE}/api/status", timeout=20)
        r.raise_for_status()
        d = r.json()
    except (httpx.HTTPError, ValueError) as e:
        return [{"id": "hub:status", "project": "hub", "label": "Garde de fraîcheur du Hub", "level": "error",
                 "status": "injoignable", "detail": str(e)[:200], "critical": True,
                 "fix": "Le Hub ne répond pas : vue Dashboard › Horacle Hub (état du service io.horacle.hub), "
                        "relancer par l'orchestrateur ; logs du service dans la vue Système › Journal."}], str(e)[:200]
    out = []
    for s in d.get("sources") or []:
        lvl = _level(s.get("status"), s.get("stale"))
        out.append({
            "id": s.get("id"), "project": "hub", "label": s.get("label"), "group": s.get("group"),
            "cadence": s.get("cadence"), "level": lvl, "status": s.get("status"), "age_h": s.get("age_hours"),
            "threshold_h": s.get("threshold_hours"), "last_update": s.get("last_update"),
            "detail": s.get("detail") or ", ".join(str(x) for x in s.get("defects") or [])[:200] or None,
            "since": s.get("since"), "fix": s.get("fix") or (HUB_FIX if lvl != "ok" else None),
            "critical": s.get("id") in DESK_CRITICAL,
        })
    return out, None


def _research_items() -> list[dict]:
    o = research.overview()
    if not o.get("ok"):
        return [{"id": "research:api", "project": "research", "label": "Research Platform", "level": "error",
                 "status": "injoignable", "detail": o.get("error"), "critical": False,
                 "fix": "Research Platform ne répond pas : vue Dashboard › Research Platform, relancer l'API :8001."}]
    items = [{"id": "research:ingestion", "project": "research", "label": "Ingestion des publications (24 h)",
              "level": "error" if not o.get("in_24h") else "ok", "status": f"{o.get('in_24h') or 0} en 24 h",
              "critical": False, "detail": None,
              "fix": None if o.get("in_24h") else "Aucune publication en 24 h : agents launchd io.optiwealth.research.*, "
                                                  "bouton « Lancer l'ingestion » (vue Recherche), logs de Research."}]
    for f in o.get("failing") or []:
        items.append({"id": f"research:src:{f['name']}", "project": "research", "label": f"Source Research : {f['name']}",
                      "level": "warn", "status": f.get("status"), "age_h": (f.get("days_since_last") or 0) * 24 or None,
                      "detail": (f.get("error") or "")[:200] or None, "critical": False,
                      "fix": f.get("fix") or "Research Platform : `GET /mcp/platform_health` (last_error de la "
                                              "source) ; correctif dans une session du dépôt Research Platform."})
    return items


def _track_live_items(now: datetime | None = None) -> list[dict]:
    """Fraîcheur du relevé MT5 live (local `track_history.json`, sans appel SSH)."""
    now_dt = now or datetime.now()
    data = track_live._load_store()
    accs = list((data.get("accounts") or {}).values())
    with_ts = [float(a["updated_at"]) for a in accs if a.get("updated_at")]
    if not with_ts:
        return [{"id": "track:live", "project": "track", "label": "Relevé MT5 live (VPS)",
                 "level": "ok", "status": "aucun relevé", "critical": False, "detail": None, "fix": None}]
    latest_ts = max(with_ts)
    age_h = round(max(0.0, (now_dt.timestamp() - latest_ts) / 3600.0), 1)
    is_weekday = 0 <= now_dt.weekday() <= 4
    stale_warn = is_weekday and age_h > 2.0
    return [{
        "id": "track:live",
        "project": "track",
        "label": "Relevé MT5 live (VPS)",
        "level": "warn" if stale_warn else "ok",
        "status": f"relevé vieux de {age_h:.1f} h" if stale_warn else ("à jour" if age_h <= 2.0 else "marché fermé (week-end)"),
        "age_h": age_h,
        "threshold_h": 2,
        "critical": False,
        "detail": f"{len(with_ts)} compte(s) suivis",
        "fix": "Trading › Comptes live : cliquer Actualiser historique MT5 (--history) ou vérifier Honor/OVH." if stale_warn else None,
    }]


def _edge_oos_items(now: datetime | None = None) -> list[dict]:
    """Fraîcheur de la passe hebdomadaire OOS vierge (moteur Edge, lecture seule)."""
    now_dt = now or datetime.now()
    cfg = edge.load_config()
    due = edge.due_weeks(now_dt, cfg)
    if not due:
        return [{"id": "edge:oos", "project": "proplab", "label": "OOS vierge hebdomadaire",
                 "level": "ok", "status": f"ouverture {cfg.get('start')}", "critical": False, "detail": None, "fix": None}]
    wk_dt = due[-1]
    wk = wk_dt.isoformat()
    latest = edge._latest_entries()
    targets = [leg for leg, t in (cfg.get("targets") or {}).items() if t.get("enabled") and t.get("expert")]
    if not targets:
        return []
    done = sum(1 for leg in targets if (latest.get((wk, leg)) or {}).get("status") == "done")
    failed = sum(1 for leg in targets if (latest.get((wk, leg)) or {}).get("status") == "failed")
    running = sum(1 for leg in targets if (latest.get((wk, leg)) or {}).get("status") in ("queued", "running"))
    missing = len(targets) - done - failed - running
    run_at = datetime.combine(wk_dt + timedelta(days=int(cfg.get("run_weekday", 5))), datetime.min.time()) \
        + timedelta(hours=int(cfg.get("run_hour", 6)))
    overdue = (now_dt - run_at) >= timedelta(hours=12)

    if failed:
        lvl = "warn"
        status = f"{failed} échec(s) · {wk}"
        fix = "Trading › Alpha & OOS : vérifier les jambes en échec et la connexion VPS MT5."
    elif missing and not running and overdue:
        lvl = "warn"
        status = f"{missing} jambe(s) manquante(s) · {wk}"
        fix = "Trading › Alpha & OOS : lancer la passe hebdomadaire OOS vierge."
    else:
        lvl = "ok"
        status = f"{done}/{len(targets)} fait(s) · {wk}"
        fix = None
    return [{"id": "edge:oos", "project": "proplab", "label": "OOS vierge hebdomadaire",
             "level": lvl, "status": status, "critical": False, "detail": f"{done}/{len(targets)} terminées", "fix": fix}]


def _notify(title: str, text: str) -> None:
    """Notification macOS (Centre de notifications). Arguments passés à osascript, jamais par un shell."""
    if sys.platform != "darwin":
        return
    clean = lambda s: str(s).replace("\\", " ").replace('"', "'")[:180]
    script = f'display notification "{clean(text)}" with title "{clean(title)}" sound name "Basso"'
    try:
        subprocess.run(["osascript", "-e", script], timeout=5, check=False, capture_output=True)
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("notification macOS impossible : %s", e)


def check(notify: bool = True) -> dict:
    """Une passe : lit les gardes, alerte sur chaque changement de niveau, garde l'état pour l'UI et le desk."""
    items, err = _hub_items()
    items += _research_items()
    items += _track_live_items()
    items += _edge_oos_items()
    changed = []
    with _lock:
        for it in items:
            prev = _known.get(it["id"], "ok")
            if it["level"] != prev:
                changed.append((it, prev))
            _known[it["id"]] = it["level"]
        for gone in set(_known) - {i["id"] for i in items}:
            _known.pop(gone, None)
        _state.update({"checked_at": time.time(), "items": items, "errors": {"hub": err} if err else {}})
    new_bad = []
    for it, prev in changed:
        parts = [f"[STALE] {it['project']}:{it['id']} {it['label']} : {it.get('status')}"]
        if it.get("age_h") is not None:
            parts.append(f"âge {it['age_h']:.0f} h" + (f" / seuil {it['threshold_h']:.0f} h" if it.get("threshold_h") else ""))
        if it.get("detail"):
            parts.append(str(it["detail"]))
        parts.append(f"OÙ CORRIGER : {it.get('fix') or '—'}")
        msg = " · ".join(parts)
        if it["level"] == "error":
            log.error(msg)
            store.log_event(f"fresh:{it['id']}", "stale", False, msg[9:][:500])
            new_bad.append(it)
        elif it["level"] == "warn":
            log.warning(msg)
        elif prev == "error":
            log.info("[FRESH] %s:%s %s : de nouveau à jour", it["project"], it["id"], it["label"])
            store.log_event(f"fresh:{it['id']}", "recovered", True, f"{it['label']} de nouveau à jour")
    if notify and new_bad:
        crit = [i for i in new_bad if i.get("critical")]
        _notify("Horacle : données périmées",
                f"{len(new_bad)} source(s) : " + ", ".join(i["label"] for i in (crit or new_bad)[:3])
                + (" · bloque le desk" if crit else ""))
    return state()


def state() -> dict:
    with _lock:
        items = list(_state["items"])
        out = {"ok": True, "checked_at": _state["checked_at"], "errors": dict(_state["errors"]), "every_s": EVERY_S}
    bad = [i for i in items if i["level"] == "error"]
    out.update({"n_sources": len(items), "stale": bad, "warnings": [i for i in items if i["level"] == "warn"],
                "critical": [i for i in bad if i.get("critical")], "items": items})
    return out


def critical_stale() -> list[dict]:
    """Sources critiques du desk périmées à la dernière passe (vide si aucune passe n'a encore eu lieu)."""
    return state()["critical"]
