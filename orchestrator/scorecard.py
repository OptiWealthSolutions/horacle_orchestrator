"""Bilan des analyses : ce que chaque thèse annonçait, face au cours à son terme.

Règle (affichée telle quelle dans l'UI) :

- seules les thèses et revues qui ont un sens (long / short) et un cours d'enregistrement sont jugées ;
- terme = `horizon_date` de l'analyse, à défaut le jour de l'analyse + HORIZON_DAYS (réglable) ;
- cours au terme = le premier cours connu à cette date ou après : relevé quotidien du Hub (barre 1d, table
  `price_marks`), cours enregistré par une analyse suivante du même instrument, ou cours du jour ;
- mouvement = variation du cours en %, signée par le sens (positif = le marché est allé dans le sens étudié) ;
- zone neutre = la moitié de l'ATR journalier en % (Hub) ; à défaut 0,2 % ;
- PRENDRE et ATTENDRE : juste au-delà de la zone neutre, faux en deçà ; si des niveaux existent, le premier franchi
  sur les cours relevés (objectif 1 ou stop) l'emporte ;
- NE PAS PRENDRE : le refus est juste si le marché est allé contre le sens écarté, coûteux s'il est allé dans ce sens ;
- PAS DE THÈSE : non jugée.

Rien n'est inventé : les cours sont ceux du Hub ; le taux de réussite est un comptage (juste / (juste + faux)).
"""

from __future__ import annotations

import time
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from . import store
from .bridges import desk

HORIZON_DAYS = 10
NEUTRAL_FLOOR = 0.2
JUDGED_KINDS = ("these", "revue")
BUCKETS = (("≤ 7 j", 7), ("8 à 30 j", 30), ("> 30 j", 10_000))


def _d(s: str) -> date:
    return date.fromisoformat(s[:10])


def bucket(days: int) -> str:
    return next(lab for lab, lim in BUCKETS if days <= lim)


def _crossed(direction: str, levels: dict, series: list[tuple[str, float]]) -> tuple[str, str] | None:
    """Premier niveau franchi sur des cours de clôture relevés : ('objectif' | 'stop', jour)."""
    sgn = 1 if direction == "long" else -1
    for day, px in series:
        if (px - levels["tp1"]) * sgn >= 0:
            return "objectif", day
        if (px - levels["stop"]) * sgn <= 0:
            return "stop", day
    return None


def evaluate(a: dict, series: list[tuple[str, float]], today: str, atr_pct: float | None,
             horizon_days: int | None = None) -> dict | None:
    """Une analyse → son verdict. `series` : cours connus (jour, cours) de l'instrument, triés. Pur."""
    if a.get("kind") not in JUDGED_KINDS or a.get("direction") not in ("long", "short") or not a.get("price"):
        return None
    if a.get("decision") == "PAS_DE_THESE":
        return None
    hd = horizon_days or HORIZON_DAYS
    start = a["day"]
    horizon = a.get("horizon_date") or (_d(start) + timedelta(days=hd)).isoformat()
    span = max(1, (_d(horizon) - _d(start)).days)
    sgn = 1 if a["direction"] == "long" else -1
    after = [(d, p) for d, p in series if d > start]
    band = max(atr_pct * 0.5, 0.05) if atr_pct else NEUTRAL_FLOOR
    row = {"id": a["id"], "day": start, "instrument": a.get("instrument"), "direction": a["direction"],
           "decision": a["decision"], "conviction": a.get("conviction"), "price": a["price"], "horizon": horizon,
           "horizon_days": span, "bucket": bucket(span), "band_pct": round(band, 3), "verdict_text": a.get("verdict")}
    open_ = horizon > today
    mark = None if open_ else next(((d, p) for d, p in after if d >= horizon), None)
    last = after[-1] if after else None
    ref = last if open_ else mark
    row["mark_day"], row["mark_price"] = (ref[0], ref[1]) if ref else (None, None)
    row["move_pct"] = round((ref[1] / a["price"] - 1) * 100 * sgn, 3) if ref else None
    lv = a.get("levels") or None
    hit = _crossed(a["direction"], lv, [x for x in after if x[0] <= horizon]) if lv and lv.get("tp1") and lv.get("stop") else None
    row["level_hit"] = {"level": hit[0], "day": hit[1]} if hit else None
    if open_ and not hit:
        row["outcome"] = "en cours"
        return row
    if not open_ and mark is None and not hit:
        row["outcome"] = "sans cours au terme"
        return row
    m = row["move_pct"]
    if a["decision"] == "NE_PAS_PRENDRE":
        row["outcome"] = ("juste" if m < -band else "faux" if m > band else "neutre")
        row["reading"] = {"juste": "refus juste : le marché est allé contre le sens écarté",
                          "faux": "refus coûteux : le marché est allé dans le sens écarté",
                          "neutre": "mouvement dans la zone neutre"}[row["outcome"]]
        return row
    if hit:
        row["outcome"] = "juste" if hit[0] == "objectif" else "faux"
        row["reading"] = f"{'objectif 1' if hit[0] == 'objectif' else 'stop'} franchi le {hit[1]} (cours relevés)"
        return row
    row["outcome"] = "juste" if m > band else "faux" if m < -band else "neutre"
    row["reading"] = {"juste": "le marché est allé dans le sens annoncé", "faux": "le marché est allé contre le sens annoncé",
                      "neutre": "mouvement dans la zone neutre"}[row["outcome"]]
    return row


def _tally(rows: list[dict], key) -> list[dict]:
    g: dict[str, dict] = defaultdict(lambda: {"n": 0, "juste": 0, "faux": 0, "neutre": 0, "en_cours": 0, "sans_cours": 0})
    for r in rows:
        k = key(r)
        if k is None:
            continue
        t = g[k]
        t["n"] += 1
        o = r["outcome"]
        t["juste" if o == "juste" else "faux" if o == "faux" else "neutre" if o == "neutre" else
          "en_cours" if o == "en cours" else "sans_cours"] += 1
    out = []
    for k, t in g.items():
        judged = t["juste"] + t["faux"]
        out.append({"key": k, **t, "judged": judged, "hit_rate": round(t["juste"] / judged, 4) if judged else None})
    return sorted(out, key=lambda x: (-x["judged"], -x["n"], str(x["key"])))


def series_for(instr: str, marks: dict[str, float], later: list[dict], now: dict | None) -> list[tuple[str, float]]:
    pts = dict(marks)
    for a in later:  # cours enregistré par chaque analyse de l'instrument
        if a.get("price") and a.get("price_asof"):
            pts.setdefault(a["price_asof"][:10], a["price"])
    if now and now.get("price") is not None and now.get("asof"):
        pts[now["asof"][:10]] = now["price"]
    return sorted(pts.items())


def record_marks(days: int = 180) -> dict:
    """Relève au Hub le cours du jour de chaque instrument analysé (une ligne par jour). Ne lève jamais."""
    try:
        instr = sorted({a["instrument"] for a in store.analyses(days=days, limit=2000)
                        if a.get("instrument") and a.get("direction")})
        n = 0
        for i in instr:
            p = desk.price(i)
            if p.get("ok") and p.get("price") is not None and p.get("asof"):
                store.add_price_mark(i, p["asof"][:10], float(p["price"]))
                n += 1
        return {"ok": True, "instruments": len(instr), "marked": n}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def bilan(days: int = 365) -> dict:
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    rows_a = [a for a in store.analyses(days=days, limit=5000) if a.get("kind") in JUDGED_KINDS]
    instr = sorted({a["instrument"] for a in rows_a if a.get("instrument") and a.get("direction")})
    marks = store.price_marks(instr)
    now = {}
    for i in instr:
        p = desk.price(i)
        now[i] = p if p.get("ok") else {}
    by_instr = defaultdict(list)
    for a in rows_a:
        by_instr[a.get("instrument")].append(a)
    out = []
    for a in rows_a:
        i = a.get("instrument")
        cur = now.get(i) or {}
        later = [b for b in by_instr[i] if b["created_at"] > a["created_at"]]
        r = evaluate(a, series_for(i, marks.get(i, {}), later, cur), today, cur.get("atr_pct"))
        if r:
            out.append(r)
    out.sort(key=lambda r: (r["day"], r["id"]), reverse=True)
    judged = [r for r in out if r["outcome"] in ("juste", "faux")]
    watch = store.watch_items(open_only=False)
    wk: dict[str, dict] = defaultdict(lambda: defaultdict(int))
    for w in watch:
        wk[w.get("kind") or "autre"][w["status"]] += 1
    closed: dict[str, str] = {}  # sujet → issue de sa clôture la plus récente
    for a in store.analyses(kind="these_macro", days=days, limit=2000):
        oc = (a.get("macro") or {}).get("outcome")
        if oc and a.get("subject"):
            closed.setdefault(a["subject"], oc)
    outcomes: dict[str, int] = defaultdict(int)
    for oc in closed.values():
        outcomes[oc] += 1
    return {"ok": True, "today": today, "horizon_days": HORIZON_DAYS, "neutral_floor": NEUTRAL_FLOOR,
            "n": len(out), "n_judged": len(judged),
            "hit_rate": round(sum(r["outcome"] == "juste" for r in judged) / len(judged), 4) if judged else None,
            "by_instrument": _tally(out, lambda r: r["instrument"]),
            "by_horizon": sorted(_tally(out, lambda r: r["bucket"]), key=lambda x: [b for b, _ in BUCKETS].index(x["key"])),
            "by_decision": _tally(out, lambda r: r["decision"]),
            "by_conviction": _tally(out, lambda r: r.get("conviction") or "non dite"),
            "rows": out,
            "watch": {k: dict(v) for k, v in wk.items()},
            "macro_outcomes": dict(outcomes),
            "n_marks": sum(len(v) for v in marks.values()), "read_at": time.time()}
