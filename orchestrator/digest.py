"""Daily digest : une page par jour qui agrège tout l'écosystème, archivée en SQLite et en Markdown."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime

from . import store
from .bridges import applytracker, horacle_os, hub, proplab, research, thanos
from .registry import DATA_DIR

DIGEST_DIR = DATA_DIR / "digests"


WINDOW_HOURS = 36  # « depuis hier » : fenêtre des runs, hypothèses et commits repris dans le digest


def _since_yesterday(iso: str | None) -> bool:
    if not iso:
        return False
    try:
        t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return False
    if t.tzinfo is None:
        t = t.replace(tzinfo=UTC)
    return (datetime.now(UTC) - t).total_seconds() < WINDOW_HOURS * 3600


def build(refresh: bool = False) -> dict:
    jobs = {
        "papers": lambda: research.top_papers(research.WINDOWS["top_hours"], 10, refresh=refresh),
        "institutional": lambda: research.institutional(research.WINDOWS["institutional_days"], 10, refresh=refresh),
        "arxiv": lambda: research.arxiv_latest(8, refresh=refresh),
        "board": lambda: research.board(research.WINDOWS["board_days"], refresh=refresh),
        "events": lambda: research.events(8, refresh=refresh),
        "macro": lambda: hub.daily_macro(refresh=refresh),
        "thanos": lambda: thanos.overview(refresh=refresh),
        "proplab": lambda: proplab.overview(refresh=refresh),
        "os": lambda: horacle_os.overview(refresh=refresh),
        "apply": lambda: applytracker.overview(refresh=refresh),
    }
    with ThreadPoolExecutor(len(jobs)) as ex:
        futs = {k: ex.submit(fn) for k, fn in jobs.items()}
        r = {k: f.result() for k, f in futs.items()}

    th = r["thanos"] if r["thanos"].get("ok") else {}
    pl = r["proplab"] if r["proplab"].get("ok") else {}
    payload = {
        "day": date.today().isoformat(),
        "generated_at": store.now_utc(),
        "window_hours": WINDOW_HOURS,
        "research": {"windows": research.WINDOWS, "top": r["papers"], "institutional": r["institutional"], "arxiv": r["arxiv"],
                     "board": r["board"], "events": r["events"]},
        "macro": r["macro"],
        "thanos": {
            "ok": bool(th),
            "error": r["thanos"].get("error"),
            "recent_runs": [x for x in th.get("runs", []) if _since_yesterday(x["at"])][:8] or th.get("runs", [])[:3],
            "recent_hypotheses": [h for h in th.get("hypotheses", []) if _since_yesterday(h["updated"])][:8],
            "recent_strategies": th.get("strategies", [])[:4],
            "commits": [c for c in th.get("git", []) if _since_yesterday(c["at"])],
        },
        "proplab": {
            "ok": bool(pl),
            "error": r["proplab"].get("error"),
            "source": pl.get("source"),
            "n_strategies": pl.get("n_strategies"), "n_passing": pl.get("n_passing"),
            "commits": [c for c in pl.get("git", []) if _since_yesterday(c["at"])] or pl.get("git", [])[:3],
            "docs": pl.get("docs", [])[:5],
        },
        "os": r["os"],
        "apply": _apply_digest(r["apply"]),
    }
    store.save_digest(payload["day"], payload)
    _write_markdown(payload)
    return payload


def _apply_digest(a: dict) -> dict:
    if not a.get("ok"):
        return {"ok": False, "error": a.get("error")}
    return {"ok": True, "total_offers": a["total_offers"], "new_offers": a["new_offers"],
            "window_days": a["window_days"], "follow_ups": a["follow_ups"], "interviews": a["interviews"],
            "applications": len(a["applications"]), "top": a["top"][:6], "gems": a["gems"][:3]}


def _write_markdown(d: dict) -> None:
    DIGEST_DIR.mkdir(parents=True, exist_ok=True)
    L = [f"# Digest Horacle — {d['day']}", "", f"Généré {d['generated_at']} (UTC).", ""]
    m = d["macro"]
    if m.get("ok"):
        L += [f"## {m.get('title') or 'Daily macro'}", ""]
        for s in m.get("sections", [])[:1]:
            L += [f"- {c}" for c in s.get("callouts", [])]
        L.append("")
    top = d["research"]["top"]
    if top.get("ok"):
        L += ["## Research Platform — impact 24 h", ""]
        L += [f"- [{p['ref']}] {p['title']} · {p['source']} · {p['sentiment']}" for p in top["papers"]]
        L.append("")
    ax = d["research"]["arxiv"]
    if ax.get("ok"):
        L += ["## arXiv q-fin — derniers PDF", ""]
        L += [f"- {p['title']} · {p['authors']} · {p['pdf']}" for p in ax["papers"]]
        L.append("")
    t = d["thanos"]
    L += ["## Thanos", ""]
    L += [f"- run {x['strategy']}@{x['version']} {x['symbol']} · Sharpe {x['metrics'].get('Sharpe')}"
          for x in t.get("recent_runs", [])]
    L += [f"- {h['id']} {h['title']} · {h['status']}" for h in t.get("recent_hypotheses", [])]
    L.append("")
    p = d["proplab"]
    L += ["## PropFirm Research Lab", ""]
    if p.get("n_strategies") is not None:
        L.append(f"- Banc ({p.get('source')}) : {p['n_strategies']} stratégies, {p.get('n_passing')} recommandables")
    L += [f"- {c['hash']} {c['subject']}" for c in p.get("commits", [])]
    L.append("")
    ap = d.get("apply") or {}
    if ap.get("ok"):
        L += ["## Apply Tracker", "", (f"- {ap['new_offers']} nouvelles offres sur {ap['window_days']} j "
              f"({ap['total_offers']} au total) · {ap['applications']} candidatures · {ap['follow_ups']} relances")]
        L += [f"- {o['title']} · {o['company']} · score {o['score']}" for o in ap["top"]]
        L.append("")
    o = d["os"]
    if o.get("ok"):
        rt = o["ratio_today"]
        L += ["## Horacle OS", "",
              f"- Value ratio : {rt['ratio'] if rt['ratio'] is not None else '—'} ({rt['logged']} créneaux)",
              f"- Tâches ouvertes : {o['tasks']['open']} · faites aujourd'hui : {o['tasks']['done_today']}",
              f"- Anki à réviser : {o['anki']['due']} · quant : {o['quant']['done']}/{o['quant']['total']}", ""]
    (DIGEST_DIR / f"{d['day']}.md").write_text("\n".join(L), encoding="utf-8")
