"""Aujourd'hui : une seule liste de ce qui demande une action dans la journée, tous projets confondus.

Cinq sources, chacune lue telle quelle et isolée (une source en panne n'empêche pas les autres) :

1. publications du calendrier économique (36 h) qui touchent une devise exposée : positions MT5 du VPS, trades
   ouverts du desk, thèses PRENDRE / ATTENDRE ; sans exposition, les publications à fort impact ;
2. plan Capitalis : tranche à passer, reste à placer, plan périmé ;
3. points de suivi d'analyse arrivés à échéance ;
4. données périmées (garde de fraîcheur) ;
5. alertes non traitées (boîte d'alertes).

Rien n'est recalculé : les montants, dates et niveaux sont ceux des projets.
"""

from __future__ import annotations

import re
import time
from datetime import UTC, date, datetime, timedelta

from . import analyses, freshness, learn_hub, perso, registry, store, track_live, vps_positions
from .bridges import activity as activity_bridge
from .bridges import live, portfolio

WINDOW_H = 36
TRANCHE_AHEAD_D = 7
INDEX_CCY = (("US", "USD"), ("SPX", "USD"), ("NAS", "USD"), ("DJ", "USD"), ("GER", "EUR"), ("DE", "EUR"),
             ("EU", "EUR"), ("FRA", "EUR"), ("UK", "GBP"), ("JP", "JPY"), ("AUS", "AUD"), ("HK", "HKD"))
METALS = {"XAU", "XAG", "XPT", "XPD"}


def ccys_of(symbol: str) -> list[str]:
    """EURUSD → EUR, USD ; XAUUSD → XAU, USD ; US100.cash → USD ; GER40 → EUR. Pur."""
    s = re.sub(r"[^A-Z0-9]", "", (symbol or "").upper().split(".")[0])
    if re.fullmatch(r"[A-Z]{6}", s):
        return [s[:3], s[3:]]
    for pre, ccy in INDEX_CCY:
        if s.startswith(pre):
            return [ccy]
    return [s[-3:]] if len(s) > 3 and s[-3:].isalpha() else []


def exposures() -> dict[str, list[str]]:
    """Devise → ce qui y est exposé (« VPS US100.cash », « desk EURUSD long », « thèse USDJPY PRENDRE »)."""
    out: dict[str, list[str]] = {}

    def add(sym: str, why: str):
        for c in ccys_of(sym):
            if c not in METALS:
                out.setdefault(c, [])
                if why not in out[c]:
                    out[c].append(why)

    try:
        for p in vps_positions.state().get("positions") or []:
            add(p.get("symbol") or "", f"VPS {p.get('symbol')}")
    except Exception:  # noqa: S110 - une source absente ne bloque pas les autres
        pass
    for t in store.trades("open"):
        add(t["symbol"], f"desk {t['symbol']} {t['direction']}")
    try:
        for a in analyses.position().get("active") or []:
            add(a["instrument"], f"thèse {a['instrument']} {a['decision'].replace('_', ' ')}")
    except Exception:  # noqa: S110
        pass
    return out


def calendar_items(events: list[dict], expo: dict[str, list[str]], now: float) -> list[dict]:
    """Publications à venir (WINDOW_H) sur une devise exposée ; sans exposition, celles à fort impact. Pur."""
    out = []
    for e in events:
        if e.get("released") or e.get("ts") is None or not -900 <= e["ts"] - now <= WINDOW_H * 3600:
            continue
        imp = e.get("importance")
        hit = expo.get(e.get("ccy") or "")
        if (expo and not hit) or (expo and imp is not None and imp < 0) or (not expo and imp != 1):
            continue
        out.append({"kind": "publication", "level": "warn" if imp == 1 else "info", "ts": e["ts"],
                    "title": f"{e.get('ccy')} · {e.get('title')}",
                    "detail": " · ".join(x for x in (
                        f"impact {e.get('importance_label')}",
                        f"consensus {e['forecast']:g}{e.get('scale') or ''}{e.get('unit') or ''}" if e.get("forecast") is not None else "",
                        f"précédent {e['previous']:g}{e.get('scale') or ''}{e.get('unit') or ''}" if e.get("previous") is not None else "",
                        f"touche : {', '.join(hit)}" if hit else "aucune position : publication forte") if x),
                    "href": "#recherche/veille"})
    return out


def _eur(x: float) -> str:
    return f"{x:,.0f} €".replace(",", "\u202f")


def capitalis_items(ov: dict, today: str) -> list[dict]:
    """Plan Capitalis : plan périmé, tranche proche ou passée, reste à placer. Pur."""
    if not ov.get("ok"):
        return [{"kind": "capitalis", "level": "warn", "title": "Plan Capitalis illisible", "detail": ov.get("error") or "",
                 "href": "#investissement/portefeuille"}]
    p, out = ov["plan"], []
    t0 = date.fromisoformat(today)
    lines = [ln for a in ov["accounts"] for ln in a["lines"]]
    sat = [ln for ln in lines if ln.get("block") == "satellite" and ln["status"] in ("à acheter", "partiel")]
    for d in p.get("tranche_dates") or []:
        try:
            gap = (date.fromisoformat(d[:10]) - t0).days
        except ValueError:
            continue
        if 0 <= gap <= TRANCHE_AHEAD_D and sat:
            out.append({"kind": "capitalis", "level": "warn" if gap <= 1 else "info", "title": f"Tranche satellites du {d[:10]}",
                        "detail": f"{len(sat)} ligne(s) satellites ouvertes, {_eur(sum(ln['gap_eur'] for ln in sat))} restant",
                        "href": "#investissement/portefeuille"})
            break
    todo = [ln for ln in lines if ln["gap_eur"] > 1 and ln["status"] != "suspendu"]
    if todo:
        out.append({"kind": "capitalis", "level": "info", "title": "Reste à placer selon le plan Capitalis",
                    "detail": f"{_eur(sum(ln['gap_eur'] for ln in todo))} sur {len(todo)} ligne(s), plan du {p.get('date')}",
                    "href": "#investissement/portefeuille"})
    if p.get("stale"):
        out.append({"kind": "capitalis", "level": "warn", "title": f"Plan Capitalis du {p.get('date')} : le plan du mois n'est pas produit",
                    "detail": "les cibles affichées restent celles du " + str(p.get("date")), "href": "#investissement/capitalis"})
    return out


def watch_items(rows: list[dict], today: str) -> list[dict]:
    tomorrow = (date.fromisoformat(today) + timedelta(days=1)).isoformat()
    out = []
    for w in rows:
        if not w.get("due") or w["due"] > tomorrow:
            continue
        when = ("échu le " if w["due"] < today else "échéance ") + w["due"]
        out.append({"kind": "suivi", "level": "warn" if w["due"] <= today else "info",
                    "title": f"{w.get('instrument') or w.get('subject') or 'macro'} · {w['text']}",
                    "detail": " · ".join(x for x in (when, w.get("kind") or "") if x), "href": "#macro/theses"})
    return out


def stale_items(st: dict) -> list[dict]:
    return [{"kind": "donnees", "level": "neg" if i.get("critical") else "warn", "title": f"Données périmées · {i.get('project')} · {i.get('label')}",
             "detail": " · ".join(x for x in (i.get("status") or "", f"où corriger : {i['fix']}" if i.get("fix") else "") if x),
             "href": "#reglages/surveillance"} for i in st.get("stale") or []]


def task_items(rows: list[dict], today: str) -> list[dict]:
    out = []
    for t in rows:
        due = t.get("due_date")
        when = "sans échéance" if not due else f"en retard depuis le {due}" if due < today else "aujourd'hui"
        out.append({"kind": "tache", "level": "neg" if due and due < today else "warn" if t["quadrant"] == "Q1" else "info",
                    "title": t["title"], "detail": " · ".join(x for x in (t["quadrant"], t.get("context") or "", when) if x),
                    "href": "#perso/taches", "id": t["id"]})
    return out


def learn_items(n_due: int) -> list[dict]:
    if not n_due:
        return []
    return [{"kind": "apprendre", "level": "info", "title": f"{n_due} carte{'s' if n_due > 1 else ''} à réviser",
             "detail": "révision espacée, Learning › Apprendre", "href": "#learning/apprendre"}]


def _part(fn):
    try:
        return {"ok": True, "items": fn()}
    except Exception as e:
        return {"ok": False, "items": [], "error": f"{type(e).__name__}: {e}"}


def _productivity_block(reg: registry.Registry) -> dict:
    """Métriques Productivité du jour (daily) et sur 7 jours (weekly) via le pont en cache."""
    d_ov = activity_bridge.overview(reg, period="today")
    w_ov = activity_bridge.overview(reg, period="7d")
    if not d_ov.get("ok") and not w_ov.get("ok"):
        return {"ok": False, "error": d_ov.get("error") or w_ov.get("error") or "indisponible"}

    dk = d_ov.get("kpis") or {}
    wk = w_ov.get("kpis") or {}
    return {
        "ok": True,
        "daily": {
            "total_s": dk.get("total_s") or 0,
            "value_s": dk.get("value_s") or 0,
            "waste_s": dk.get("waste_s") or 0,
            "neutral_s": dk.get("neutral_s") or 0,
            "value_ratio": dk.get("value_ratio"),
            "deep_work_s": dk.get("deep_work_s") or 0,
            "deep_work_pct": dk.get("deep_work_pct"),
            "commits": dk.get("commits") or 0,
            "deliverables_count": dk.get("deliverables_count") or 0,
            "top_projects": [
                {"id": p["id"], "name": p["name"], "total_s": p["total_s"], "share": p.get("share")}
                for p in (d_ov.get("work_summary") or [])[:3]
            ],
        },
        "weekly": {
            "total_s": wk.get("total_s") or 0,
            "value_s": wk.get("value_s") or 0,
            "waste_s": wk.get("waste_s") or 0,
            "neutral_s": wk.get("neutral_s") or 0,
            "value_ratio": wk.get("value_ratio"),
            "deep_work_s": wk.get("deep_work_s") or 0,
            "deep_work_pct": wk.get("deep_work_pct"),
            "commits": wk.get("commits") or 0,
            "deliverables_count": wk.get("deliverables_count") or 0,
            "streak_days": wk.get("streak_days") or 0,
            "days": [
                {
                    "day": x["day"],
                    "value_s": x.get("value_s") or 0,
                    "waste_s": x.get("waste_s") or 0,
                    "neutral_s": x.get("neutral_s") or 0,
                    "commits": x.get("commits") or 0,
                }
                for x in (w_ov.get("daily_trend") or [])[-7:]
            ],
        },
    }


def _vps_block() -> dict:
    """Statut des nœuds VPS (Honor, OVHCloud), thermique et jobs MT5 en cours."""
    st = vps_positions.state()
    nodes_cfg = {n["id"]: n for n in vps_positions.load_nodes() if n.get("id")}
    st_nodes = {n.get("id"): n for n in (st.get("nodes") or []) if n.get("id")}
    thermal = st.get("thermal") or {}
    accs = st.get("accounts") or []

    nodes_out: list[dict] = []
    for nid in sorted(set(nodes_cfg) | set(st_nodes), key=lambda k: (k != "honor", k)):
        cfg = nodes_cfg.get(nid) or {}
        sn = st_nodes.get(nid) or {}
        if cfg and not cfg.get("enabled", True):
            continue
        th = thermal.get(nid) or {}
        n_accs = [a for a in accs if a.get("node_id") == nid]
        nodes_out.append({
            "id": nid,
            "label": sn.get("label") or cfg.get("label") or nid,
            "host": sn.get("host") or cfg.get("host") or "",
            "ok": bool(sn.get("ok")) if sn else None,
            "checked_at": sn.get("checked_at"),
            "error": sn.get("error"),
            "terminal_running": sn.get("terminal_running"),
            "accounts_count": len(n_accs) if n_accs else int(cfg.get("expected_accounts") or 0),
            "online_accounts": sum(1 for a in n_accs if a.get("online")),
            "positions_count": sum(len(a.get("positions") or []) for a in n_accs),
            "cpu_temp_c": th.get("cpu_temp_c"),
            "ssd_temp_c": th.get("ssd_temp_c"),
        })

    running_jobs = store.vps_jobs(status="running", limit=10)
    queued_jobs = store.vps_jobs(status="queued", limit=10)
    return {
        "ok": True,
        "checked_at": st.get("checked_at"),
        "online_nodes": sum(1 for n in nodes_out if n.get("ok") is True),
        "total_nodes": len(nodes_out),
        "jobs_active": len(running_jobs) + len(queued_jobs),
        "nodes": nodes_out,
    }


def _trading_block() -> dict:
    """Statut des comptes de trading live et positions en cours."""
    tr = track_live.overview(refresh=False)
    accs_out: list[dict] = []
    open_positions: list[dict] = []
    for a in tr.get("accounts") or []:
        m = a.get("metrics") or {}
        ft = a.get("ftmo_rules")
        pos = a.get("open_positions") or []
        accs_out.append({
            "login": a.get("login"),
            "label": a.get("label"),
            "category": a.get("category"),
            "account_type": a.get("account_type"),
            "currency": a.get("currency") or "USD",
            "online": bool(a.get("online")),
            "equity": m.get("equity"),
            "balance": m.get("balance"),
            "floating": m.get("floating"),
            "net_profit": m.get("net_profit"),
            "return_pct": m.get("return_pct"),
            "ftmo_status": ft.get("status") if ft else None,
            "daily_loss_pct": ft.get("daily_loss_pct") if ft else None,
            "total_loss_pct": ft.get("total_loss_pct") if ft else None,
            "positions_count": len(pos),
        })
        for p in pos:
            open_positions.append({
                "account_label": a.get("label"),
                "login": a.get("login"),
                "currency": a.get("currency") or "USD",
                "symbol": p.get("symbol"),
                "type": p.get("type"),
                "volume": p.get("volume"),
                "price_open": p.get("price_open"),
                "price_current": p.get("price_current"),
                "profit": p.get("profit"),
                "strategy_name": p.get("strategy_name") or p.get("comment") or (f"magic:{p['magic']}" if p.get("magic") else "Manuel"),
            })
    gl = tr.get("global") or {}
    gm = gl.get("metrics") or {}
    return {
        "ok": bool(tr.get("ok")),
        "updated_at": tr.get("updated_at"),
        "accounts_count": gl.get("accounts_count") or len(accs_out),
        "online_count": gl.get("online_count") or sum(1 for a in accs_out if a["online"]),
        "open_positions_count": gl.get("open_positions_count") or len(open_positions),
        "total_equity": gm.get("equity"),
        "total_net_profit": gm.get("net_profit"),
        "total_floating": gm.get("floating"),
        "accounts": accs_out,
        "open_positions": open_positions,
        "net_exposure": gl.get("net_exposure") or [],
    }


def _todo_block(today_s: str) -> dict:
    """Todo liste prioritaire : tâches ouvertes (en retard, du jour, Q1/Q2) + compteurs."""
    tv = perso.tasks_view(done_days=7)
    quads = tv.get("quadrants") or {}
    flat: list[dict] = []
    seen: set[int] = set()
    for q in ("Q1", "Q2", "Q3", "Q4"):
        for t in quads.get(q) or []:
            if t["id"] not in seen:
                seen.add(t["id"])
                flat.append(t)
    flat.sort(key=lambda t: (
        0 if t.get("overdue") else (1 if t.get("due_today") else 2),
        0 if t.get("status") == "IN_PROGRESS" else 1,
        {"Q1": 0, "Q2": 1, "Q3": 2, "Q4": 3}.get(t.get("quadrant") or "Q4", 9),
        t.get("due_date") or "9999-12-31",
        t["id"],
    ))
    items = [
        {
            "id": t["id"],
            "title": t["title"],
            "quadrant": t.get("quadrant") or "Q2",
            "context": t.get("context") or "GENERAL",
            "due_date": t.get("due_date"),
            "overdue": bool(t.get("overdue")),
            "due_today": bool(t.get("due_today")),
            "status": t.get("status") or "TODO",
        }
        for t in flat[:6]
    ]
    return {
        "ok": True,
        "today": today_s,
        "items": items,
        "counts": tv.get("counts") or {},
        "learn_due": learn_hub.due_count(),
        "pending_gaps": len(store.pending_activity_gaps(days=7)),
    }


def _block_safe(fn):
    try:
        return fn()
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def build(reg: registry.Registry | None = None) -> dict:
    now = time.time()
    today = datetime.now().strftime("%Y-%m-%d")
    reg = reg or registry.load()
    expo = {}

    def cal():
        nonlocal expo
        expo = exposures()
        c = live.calendar(0, 2)
        if not c.get("ok"):
            raise RuntimeError(c.get("error") or "calendrier indisponible")
        return calendar_items(c.get("events") or [], expo, now)

    parts = {
        "publications": _part(cal),
        "capitalis": _part(lambda: capitalis_items(portfolio.overview(), today)),
        "suivi": _part(lambda: watch_items(store.watch_items(), today)),
        "taches": _part(lambda: task_items(perso.today_items(), today)),
        "apprendre": _part(lambda: learn_items(learn_hub.due_count())),
        "donnees": _part(lambda: stale_items(freshness.state())),
    }
    counts = store.alert_counts()
    parts["alertes"] = {"ok": True, "items": [
        {"kind": "alerte", "level": "info", "ts": a.get("ts"), "title": a["title"],
         "detail": " · ".join(x for x in (a.get("source") or "", ", ".join(a.get("tags") or [])) if x), "href": "#recherche/alertes",
         "id": a["id"], "url": a.get("url")} for a in store.alerts("new", limit=6, days=2)],
        "counts": counts}
    n = sum(len(p["items"]) for k, p in parts.items() if k != "alertes") + counts.get("new", 0)
    dashboard = {
        "productivity": _block_safe(lambda: _productivity_block(reg)),
        "vps": _block_safe(_vps_block),
        "trading": _block_safe(_trading_block),
        "todo": _block_safe(lambda: _todo_block(today)),
    }
    return {"ok": True, "today": today, "now": now, "exposures": expo, "parts": parts, "n": n,
            "dashboard": dashboard, "utc": datetime.now(UTC).strftime("%H:%M")}
