"""Faits courts par projet pour les tuiles du Dashboard : 2 à 3 lignes chacun, toutes en cache."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from . import applytracker, horacle_os, hub, proplab, research, thanos, track


def _f(label: str, value, sub: str = "") -> dict:
    return {"label": label, "value": value, "sub": sub}


def _thanos():
    d = thanos.overview()
    if not d.get("ok"):
        return {"error": d.get("error")}
    last = d["runs"][0] if d["runs"] else None
    return {"facts": [_f("Stratégies", len(d["strategies"])), _f("Hypothèses", d["n_hypotheses"]),
                      _f("Dernier run", f"{last['strategy']}" if last else "—", last["at"] if last else "")]}


def _proplab():
    d = proplab.overview()
    if not d.get("ok"):
        return {"error": d.get("error")}
    src = {"live": "banc", "cache": "cache", "none": "banc éteint"}[d["source"]]
    return {"facts": [_f("Stratégies", d["n_strategies"] if d["n_strategies"] is not None else "—"),
                      _f("Recommandables", d["n_passing"] if d["n_passing"] is not None else "—"),
                      _f("Source", src)]}


def _hub():
    d = hub.desk()
    if not d.get("ok"):
        return {"error": d.get("error")}
    ready = sum(m.get("status") == "ready" for m in d["models"])
    tr = d.get("trend") or {}
    sm, rows = tr.get("summary") or {}, tr.get("rows") or []
    top = rows[0] if rows else {}
    return {"facts": [_f("Régime", sm.get("regime") or "—"),
                      _f("Plus forte tendance", top.get("symbol") or "—",
                         f"{top['global']:+.0f}" if top.get("global") is not None else ""),
                      _f("Modèles du desk", f"{ready}/{len(d['models'])}")]}


def _research():
    o = research.overview()
    if not o.get("ok"):
        return {"error": o.get("error")}
    return {"facts": [_f("Documents", o["total"]), _f("Nouveaux 24 h", o["in_24h"]),
                      _f("Santé sources", o["health"]["overall"])]}


def _os():
    d = horacle_os.overview()
    if not d.get("ok"):
        return {"error": d.get("error")}
    r = d["ratio_today"]["ratio"]
    return {"facts": [_f("Value ratio", f"{round(r * 100)} %" if r is not None else "—"),
                      _f("Anki dus", d["anki"]["due"]), _f("Tâches ouvertes", d["tasks"]["open"])]}


def _apply():
    d = applytracker.overview()
    if not d.get("ok"):
        return {"error": d.get("error")}
    return {"facts": [_f("Offres", d["total_offers"]), _f(f"Nouvelles {d['window_days']} j", d["new_offers"]),
                      _f("Candidatures", d["analytics"].get("total_applications"))]}


def _track():
    d = track.overview()
    if not d.get("ok"):
        return {"error": d.get("error")}
    accs = [a for a in d["accounts"] if not a.get("synthetic")]
    mute = sum(1 for a in accs if a.get("stale"))
    margins = [a["rules"]["daily"]["distance_pct"] for a in accs if (a.get("rules") or {}).get("daily")]
    worst = min(margins) if margins else None
    return {"facts": [_f("Comptes suivis", len(accs), f"{mute} muet(s)" if mute else ""),
                      _f("Marge journalière min.", f"{worst * 100:.2f} %" if worst is not None else "—"),
                      _f("Source", "API" if d["source"] == "live" else "cache")]}


JOBS = {"track": _track, "thanos": _thanos, "proplab": _proplab, "hub": _hub, "research": _research, "os": _os, "apply": _apply}


def all_facts() -> dict:
    def run(fn):
        try:
            return fn()
        except Exception as e:
            return {"error": f"{type(e).__name__}: {e}"}

    with ThreadPoolExecutor(len(JOBS)) as ex:
        futs = {k: ex.submit(run, fn) for k, fn in JOBS.items()}
        return {k: f.result() for k, f in futs.items()}
