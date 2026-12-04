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

from . import analyses, freshness, learn_hub, perso, store, vps_positions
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


def build() -> dict:
    now = time.time()
    today = datetime.now().strftime("%Y-%m-%d")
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
    return {"ok": True, "today": today, "now": now, "exposures": expo, "parts": parts, "n": n,
            "utc": datetime.now(UTC).strftime("%H:%M")}
