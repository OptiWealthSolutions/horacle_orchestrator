"""Macro Digest du jour, affiché sur le Dashboard et archivé (SQLite + Markdown).

Quatre blocs purement macro et analyse (ni backtest, ni stratégies) :
1. biais les plus forts (zones monétaires et paires du Hub),
2. daily & thèses macro (doctrine : note du jour, thèses actives/macro ouvertes, points de suivi),
3. publications clés (Research Platform, triées par impact),
4. agenda macro à fort impact (calendrier économique).
Chiffres repris tels quels (règle 7).
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from . import analyses, store
from .bridges import hub, live, research
from .registry import DATA_DIR

DIGEST_DIR = DATA_DIR / "digests"
VERSION = 3
N_BIAS = 3        # zones et paires au biais le plus fort
RETRY_AFTER_S = 20  # seconde tentative des blocs en erreur (projet qui redémarre)
N_NEWS = 5        # publications macro les plus marquantes
N_CAL = 6         # prochains catalyseurs macro à fort impact
N_WATCH = 3       # points de suivi macro prioritaires
WINDOW_HOURS = 36  # conservé pour les anciens digests archivés


def _analysis() -> dict:
    """Daily macro, thèses actives (instruments et macro) et prochains points de suivi."""
    try:
        dm = analyses.macro("daily")
        pos = dm.get("position") or analyses.position()
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    n = dm.get("note")
    note_out = None
    if n:
        note_out = {
            "id": n.get("id"),
            "day": n.get("day"),
            "decision": n.get("decision"),
            "regime": n.get("regime"),
            "verdict": n.get("verdict"),
            "grade": n.get("grade"),
            "review": n.get("review"),
        }
    active = [
        {
            "id": a.get("id"),
            "instrument": a.get("instrument"),
            "decision": a.get("decision"),
            "direction": a.get("direction"),
            "grade": a.get("grade"),
            "move_pct": a.get("move_pct"),
            "day": a.get("day"),
        }
        for a in (pos.get("active") or [])[:4]
    ]
    macro_theses = []
    for t in pos.get("macro_theses") or []:
        m = t.get("macro") or {}
        if m.get("status") != "ouverte":
            continue
        me = m.get("measure") or {}
        macro_theses.append({
            "subject": t.get("subject"),
            "question": m.get("question"),
            "domain": m.get("domain"),
            "zones": m.get("zones") or [],
            "horizon_date": t.get("horizon_date"),
            "horizon_passed": bool(t.get("horizon_passed")),
            "measure_now": me.get("now"),
            "measure_target": me.get("target"),
            "measure_unit": me.get("unit"),
        })
    watch_rows = sorted(
        pos.get("watch") or [],
        key=lambda w: (0 if w.get("due") else 1, w.get("due") or "9999-12-31"),
    )
    watch_out = [
        {
            "id": w.get("id"),
            "instrument": w.get("instrument"),
            "subject": w.get("subject"),
            "text": w.get("text"),
            "due": w.get("due"),
            "kind": w.get("kind"),
        }
        for w in watch_rows[:N_WATCH]
    ]
    return {
        "ok": True,
        "today": dm.get("today"),
        "late_days": dm.get("late_days"),
        "note": note_out,
        "active": active,
        "macro_theses": macro_theses[:3],
        "watch": watch_out,
        "n_watch": len(pos.get("watch") or []),
        "n_due": len(pos.get("due") or []),
    }


def _news(refresh: bool = False) -> dict:
    """Publications les plus impactantes (24 h), avec repli sur les dernières news triées par impact."""
    top = research.top_papers(hours=24, limit=N_NEWS, refresh=refresh)
    if top.get("ok") and top.get("papers"):
        return {"ok": True, "mode": "impact", "total": top.get("total"), "papers": top["papers"][:N_NEWS]}
    w = research.WINDOWS
    lat = research.latest(limit=max(N_NEWS, w["latest_n"]), days=w["latest_days"], refresh=refresh)
    if not lat.get("ok"):
        return top if not top.get("ok") else lat
    papers = sorted(lat.get("papers") or [], key=lambda p: -(p.get("impact") or 0))[:N_NEWS]
    return {"ok": True, "mode": "latest", "total": lat.get("total"), "papers": papers}


def _calendar(refresh: bool = False) -> dict:
    """Prochains catalyseurs économiques à fort impact (et publications fortes très récentes si besoin)."""
    c = live.calendar(days_back=0, days_ahead=4, refresh=refresh)
    if not c.get("ok"):
        return {"ok": False, "error": c.get("error") or "calendrier indisponible"}
    events = c.get("events") or []
    high = [e for e in events if e.get("importance") == 1]
    upcoming = [e for e in high if not e.get("released") and (e.get("in_hours") is None or e["in_hours"] >= -0.5)]
    recent = [e for e in high if e.get("released") and e.get("in_hours") is not None and -6 <= e["in_hours"] < 0]
    picked = upcoming[:N_CAL] if len(upcoming) >= N_CAL else (recent[-2:] + upcoming)[:N_CAL]
    keep = ("id", "ts", "ccy", "title", "importance", "actual", "forecast", "previous",
            "unit", "scale", "released", "surprise", "in_hours")
    return {
        "ok": True,
        "events": [{k: e.get(k) for k in keep} for e in picked],
        "n_upcoming": len(upcoming),
        "source": c.get("source"),
    }


def build(refresh: bool = False) -> dict:
    jobs_fresh = {
        "bias": lambda: hub.bias_top(N_BIAS, refresh=True),
        "analysis": _analysis,
        "news": lambda: _news(refresh=True),
        "calendar": lambda: _calendar(refresh=True),
    }
    jobs = {
        "bias": lambda: hub.bias_top(N_BIAS, refresh=refresh),
        "analysis": _analysis,
        "news": lambda: _news(refresh=refresh),
        "calendar": lambda: _calendar(refresh=refresh),
    }
    with ThreadPoolExecutor(len(jobs)) as ex:
        futs = {k: ex.submit(fn) for k, fn in jobs.items()}
        r = {k: f.result() for k, f in futs.items()}
    failed = [k for k, v in r.items() if isinstance(v, dict) and v.get("ok") is False]
    if failed:
        # Le digest est figé pour la journée : une panne passagère (projet qui redémarre, modèle du Hub en
        # recalcul pendant l'actualisation) ne doit pas s'y inscrire. Une seconde tentative, sans cache.
        time.sleep(RETRY_AFTER_S)
        with ThreadPoolExecutor(len(failed)) as ex:
            futs = {k: ex.submit(jobs_fresh[k]) for k in failed}
            r.update({k: f.result() for k, f in futs.items()})
    payload = {
        "version": VERSION,
        "day": date.today().isoformat(),
        "generated_at": store.now_utc(),
        "bias": r["bias"],
        "analysis": r["analysis"],
        "news": r["news"],
        "calendar": r["calendar"],
    }
    store.save_digest(payload["day"], payload)
    _write_markdown(payload)
    return payload


def _write_markdown(d: dict) -> None:
    DIGEST_DIR.mkdir(parents=True, exist_ok=True)
    L = [f"# Macro Digest Horacle — {d['day']}", "", f"Généré {d['generated_at']} (UTC).", ""]
    b = d.get("bias") or {}
    if b.get("ok"):
        L += [f"## Biais les plus forts (zones monétaires, au {b.get('as_of')})", ""]
        L += [f"- {z['zone']} {z['bias']} · {z['expected_return_21j']} pb sur 21 j" for z in b.get("zones") or []]
        L += [f"- {p['pair']} · écart {p['spread_21j_pb']} pb sur 21 j · conviction {p['conviction']}" for p in b.get("pairs") or []]
        L.append("")
    a = d.get("analysis") or {}
    if a.get("ok"):
        L += ["## Analyses & thèses macro", ""]
        n = a.get("note")
        if n:
            L.append(f"- Daily ({n.get('day')}) · {n.get('decision')} : {n.get('verdict') or ''}")
        for x in a.get("active") or []:
            L.append(f"- {x['instrument']} · {x['decision']} {x.get('direction') or ''}")
        for t in a.get("macro_theses") or []:
            L.append(f"- Thèse macro {t['subject']} (échéance {t.get('horizon_date') or '—'}) : {t.get('question') or ''}")
        for w in a.get("watch") or []:
            L.append(f"- Suivi ({w.get('due') or '—'}) · {w.get('instrument') or w.get('subject') or 'macro'} : {w.get('text')}")
        L.append("")
    n = d.get("news") or {}
    if n.get("ok"):
        L += ["## Research Platform — publications clés", ""]
        L += [f"- [{p['ref']}] {p['title']} · {p['source']} · {p['published']}" for p in n.get("papers") or []]
        L.append("")
    c = d.get("calendar") or {}
    if c.get("ok"):
        L += ["## Agenda macro — fort impact", ""]
        L += [f"- {e.get('ccy')} · {e.get('title')} (cons. {e.get('forecast')} / préc. {e.get('previous')})" for e in c.get("events") or []]
        L.append("")
    (DIGEST_DIR / f"{d['day']}.md").write_text("\n".join(L), encoding="utf-8")
