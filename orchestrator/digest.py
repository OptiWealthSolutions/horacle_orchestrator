"""Digest du jour, affiché sur le Dashboard et archivé (SQLite + Markdown). Quatre blocs, rien d'autre :
biais les plus forts (zones et paires du Hub), dernières news de Research Platform, derniers backtests de Thanos,
paniers et stratégies du banc PropFirm. Chiffres repris tels quels (règle 7)."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from . import store
from .bridges import hub, proplab, research, thanos
from .registry import DATA_DIR

DIGEST_DIR = DATA_DIR / "digests"
N_BIAS = 3        # zones et paires au biais le plus fort
RETRY_AFTER_S = 20  # seconde tentative des blocs en erreur (projet qui redémarre)
N_RUNS = 8        # derniers backtests Thanos
N_STRATS = 6      # stratégies recommandables du banc
WINDOW_HOURS = 36  # conservé pour les anciens digests archivés


def _thanos(t: dict) -> dict:
    if not t.get("ok"):
        return {"ok": False, "error": t.get("error")}
    runs = sorted(t.get("runs") or [], key=lambda r: r.get("at") or "", reverse=True)[:N_RUNS]
    return {"ok": True, "n_runs": t.get("n_runs"), "runs": runs}


def _proplab(ov: dict, bk: dict) -> dict:
    if not ov.get("ok") and not bk.get("ok"):
        return {"ok": False, "error": ov.get("error") or bk.get("error")}
    bkeep = ("name", "legs", "plan", "sharpe_is", "sharpe_oos", "r_is", "r_oos", "dd_r", "trades_month", "spark", "note")
    skeep = ("nom", "actif", "classe", "UT", "statut", "Sharpe IS", "Sharpe OOS", "R/an", "Calmar", "trades/mois", "taux de gain", "spark")
    cat = [c for c in ov.get("catalogue") or [] if c.get("statut") == "recommandable"]
    cat.sort(key=lambda c: -(c.get("Sharpe OOS") or 0))
    return {"ok": True, "source": ov.get("source") or bk.get("source"), "plan": bk.get("plan"),
            "n_strategies": ov.get("n_strategies"), "n_passing": ov.get("n_passing"),
            "baskets": [{k: b.get(k) for k in bkeep} for b in bk.get("baskets") or []],
            "recommendation": bk.get("recommendation"),
            "strategies": [{k: c.get(k) for k in skeep} for c in cat[:N_STRATS]]}


def build(refresh: bool = False) -> dict:
    w = research.WINDOWS
    jobs_fresh = {
        "bias": lambda: hub.bias_top(N_BIAS, refresh=True),
        "news": lambda: research.latest(w["latest_n"], w["latest_days"], refresh=True),
        "thanos": lambda: thanos.overview(refresh=True),
        "proplab": lambda: proplab.overview(refresh=True),
        "baskets": lambda: proplab.baskets(refresh=True),
    }
    jobs = {
        "bias": lambda: hub.bias_top(N_BIAS, refresh=refresh),
        "news": lambda: research.latest(w["latest_n"], w["latest_days"], refresh=refresh),
        "thanos": lambda: thanos.overview(refresh=refresh),
        "proplab": lambda: proplab.overview(refresh=refresh),
        "baskets": lambda: proplab.baskets(refresh=refresh),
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
        "version": 2,
        "day": date.today().isoformat(),
        "generated_at": store.now_utc(),
        "bias": r["bias"],
        "news": r["news"],
        "thanos": _thanos(r["thanos"]),
        "proplab": _proplab(r["proplab"], r["baskets"]),
    }
    store.save_digest(payload["day"], payload)
    _write_markdown(payload)
    return payload


def _write_markdown(d: dict) -> None:
    DIGEST_DIR.mkdir(parents=True, exist_ok=True)
    L = [f"# Digest Horacle — {d['day']}", "", f"Généré {d['generated_at']} (UTC).", ""]
    b = d["bias"]
    if b.get("ok"):
        L += [f"## Biais les plus forts (zones monétaires, au {b.get('as_of')})", ""]
        L += [f"- {z['zone']} {z['bias']} · {z['expected_return_21j']} pb sur 21 j" for z in b["zones"]]
        L += [f"- {p['pair']} · écart {p['spread_21j_pb']} pb sur 21 j · conviction {p['conviction']}" for p in b["pairs"]]
        L.append("")
    n = d["news"]
    if n.get("ok"):
        L += ["## Research Platform — dernières news", ""]
        L += [f"- [{p['ref']}] {p['title']} · {p['source']} · {p['published']}" for p in n["papers"]]
        L.append("")
    t = d["thanos"]
    if t.get("ok"):
        L += ["## Thanos — derniers backtests", ""]
        L += [f"- {x['strategy']}@{x['version']} {x['symbol']} · Sharpe {x['metrics'].get('Sharpe')}" for x in t["runs"]]
        L.append("")
    p = d["proplab"]
    if p.get("ok"):
        L += ["## PropFirm Research Lab — paniers et stratégies", ""]
        L += [f"- panier {x['name']} · Sharpe IS {x['sharpe_is']} / OOS {x['sharpe_oos']}" for x in p["baskets"]]
        L += [f"- {s['nom']} · Sharpe OOS {s['Sharpe OOS']}" for s in p["strategies"]]
        L.append("")
    (DIGEST_DIR / f"{d['day']}.md").write_text("\n".join(L), encoding="utf-8")
