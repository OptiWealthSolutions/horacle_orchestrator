"""Horacle Hub : API FastAPI sur :8000. Modèles (`/api/models`, `/api/status/{id}`, `/api/refresh/{id}`)
et daily macro (`/api/daily_digest`). Accès admin local via `HH_LOCAL_ADMIN=1` côté Hub (boucle locale).

Le desk ne lit que quatre blocs du Hub : Edge Finder, ELSM, Zones monétaires, Daily Macro (`DESK_MODELS`),
plus les thèses du Hub (`/api/theses`). Les chiffres sont repris tels quels ; seuls le tri, la coupe (top N),
l'échantillonnage hebdomadaire des séries et le passage fraction → % (CPI, taux réel) sont faits ici.
Caches courts (30 s) : une analyse régénérée côté Hub (Claude, Gemini) apparaît dans la vue Macro à la sonde suivante."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import httpx

from . import cached, safe

BASE = "http://127.0.0.1:8000"
TIMEOUT = 8.0
DESK_MODELS = ("edge_finder", "elsm", "monetary_zones")


def _get(path: str, **params):
    r = httpx.get(f"{BASE}{path}", params=params, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


@safe
def models() -> dict:
    lst = _get("/api/models")

    def status(m):
        try:
            return _get(f"/api/status/{m['id']}")
        except httpx.HTTPError as e:
            return {"status": "error", "ref": type(e).__name__}

    with ThreadPoolExecutor(8) as ex:
        sts = list(ex.map(status, lst))
    out = []
    for m, st in zip(lst, sts):
        out.append({
            "id": m["id"], "name": m.get("name"), "version": m.get("version"),
            "description": (m.get("description") or "")[:240],
            "status": st.get("status"), "computed_at": st.get("computed_at"),
            "cache_age_hours": st.get("cache_age_hours"), "error": st.get("ref"),
        })
    return {"ok": True, "models": out}


@safe
def refresh(model_id: str) -> dict:
    # Le Hub calcule en tâche de fond : la réponse revient tout de suite avec status=computing.
    r = httpx.post(f"{BASE}/api/refresh/{model_id}", timeout=TIMEOUT)
    r.raise_for_status()
    body = r.json()
    return {"ok": True, "model": model_id, "status": body.get("status", "ok") if isinstance(body, dict) else "ok"}


def _strip_md(s: str) -> str:
    return s.replace("**", "").replace("`", "")


@safe
@cached(60)
def daily_macro() -> dict:
    d = _get("/api/daily_digest")
    rep = d.get("report") or {}
    parsed = rep.get("parsed") or {}
    sections = []
    for sec in (parsed.get("sections") or [])[:4]:
        sections.append({"title": sec.get("title"),
                         "callouts": [_strip_md(c) for c in (sec.get("callouts") or [])][:4]})
    theses = rep.get("theses") or rep.get("hub_theses") or []
    if isinstance(theses, dict):
        theses = list(theses.values())
    return {"ok": True, "date": rep.get("date"), "title": parsed.get("title"), "subtitle": parsed.get("subtitle"),
            "sections": sections, "n_theses": len(theses) if isinstance(theses, list) else None}


def _data(model_id: str) -> tuple[dict | None, dict]:
    """(données, méta) d'un modèle ; données None s'il n'est pas prêt."""
    try:
        d = _get(f"/api/data/{model_id}")
    except httpx.HTTPError as e:
        return None, {"id": model_id, "status": "error", "error": type(e).__name__}
    data = d.get("data") if isinstance(d, dict) else None
    meta = {"id": model_id, "status": d.get("status") if isinstance(d, dict) else None,
            "computed_at": (data or {}).get("computed_at"), "cache_age_hours": (data or {}).get("cache_age_hours")}
    return (data if d.get("status") == "ready" else None), meta


def _edge(d: dict | None) -> dict | None:
    if not d:
        return None
    board = sorted(d.get("scoreboard") or [], key=lambda x: -abs(x.get("score") or 0))
    keep = ("symbol", "kind", "bias", "score", "convergence", "conv_total", "mom20", "macro_score")
    return {"kpis": d.get("kpis") or {}, "regime": (d.get("global_meta") or {}).get("regime"),
            "prob_crise": (d.get("global_meta") or {}).get("prob_crise"),
            "allocation": d.get("hrp_allocation") or [], "degraded": d.get("degraded"),
            "board": [{k: x.get(k) for k in keep} for x in board[:14]], "n": len(board)}


def _elsm(d: dict | None) -> dict | None:
    if not d:
        return None
    pairs = [p for p in d.get("pairs") or [] if p.get("edge_validated")]
    pairs.sort(key=lambda p: -abs(p.get("score") or 0))
    keep = ("pair", "score", "wf_top5", "top_pillar", "sh_oos", "dsr_6", "pct_rank_252", "sig_now_q50")
    return {"asof": d.get("asof"), "kpis": d.get("kpis") or {}, "ranks": d.get("rank_table") or [],
            "wf_top5": d.get("wf_top5") or [], "portfolio": (d.get("portfolios") or {}).get("wf5_q50"),
            "pairs": [{k: p.get(k) for k in keep} for p in pairs[:10]]}


# Séries macro par zone (`macro_data` du modèle monetary_zones) : (clé, libellé, facteur vers %)
SERIES = (("CPI_YOY", "Inflation a/a", 100.0), ("RATE", "Taux directeur", 1.0), ("REAL_RATE", "Taux réel", 100.0))
SERIES_WEEKS = 156  # trois ans, un point par semaine (une séance sur cinq)


def _series(mz: dict) -> dict:
    dates = mz.get("dates") or []
    idx = list(range(len(dates) - 1, -1, -5))[:SERIES_WEEKS][::-1]
    out = {}
    for key, label, mult in SERIES:
        vals = (mz.get(key) or {}).get("values") or []
        if len(vals) != len(dates) or not idx:
            continue
        out[key] = {"label": label, "unit": "%", "dates": [dates[i] for i in idx],
                    "values": [None if vals[i] is None else round(vals[i] * mult, 3) for i in idx]}
    return out


def _zones(d: dict | None) -> dict | None:
    if not d:
        return None
    keep = ("zone", "name", "rang", "bias", "expected_return_5j", "expected_return_21j",
            "inflation_score", "inflation_pct", "growth_score", "growth_pct", "employment_score", "employment_pct",
            "health_score", "health_status", "strategic_pb", "tactical_pb")
    md = d.get("macro_data") or {}
    zones = sorted(d.get("zones") or [], key=lambda z: z.get("rang") or 99)
    return {"as_of": d.get("as_of"), "kpis": d.get("kpis") or {},
            "zones": [{**{k: z.get(k) for k in keep}, "series": _series(md.get(z.get("zone")) or {})} for z in zones]}


@safe
@cached(30)
def digest(date: str | None = None) -> dict:
    """Daily macro complet, tel que la page Daily Digest du Hub l'affiche (mêmes sections, mêmes thèses)."""
    d = _get("/api/daily_digest", **({"date": date} if date else {}))
    rep = d.get("report") or {}
    if rep.get("status") != "ok":
        return {"ok": False, "error": f"daily digest du Hub : {rep.get('status') or d.get('status')}"}
    parsed = rep.get("parsed") or {}
    an = rep.get("analytics") or {}
    z, ch = an.get("zscores") or {}, an.get("window_change_pct") or {}
    movers = [{"name": k, "pct": ch[k], "z": v} for k, v in z.items() if v is not None and ch.get(k) is not None]
    movers.sort(key=lambda x: -abs(x["z"]))
    refs = {k: {f: r.get(f) for f in ("title", "institution", "source", "url", "published_date")}
            for k, r in (rep.get("research_refs") or {}).items() if isinstance(r, dict)}
    return {"ok": True, "date": rep.get("date"), "available_dates": rep.get("available_dates") or [],
            "generated_utc": d.get("generated_utc"), "title": parsed.get("title"), "subtitle": parsed.get("subtitle"),
            "sections": parsed.get("sections") or [], "theses": (rep.get("theses") or {}).get("theses") or [],
            "theses_levels": an.get("theses") or {}, "refs": refs, "movers": movers[:16], "window": an.get("window"),
            "ust_curve": an.get("ust_curve"), "errors": rep.get("errors") or [], "warnings": rep.get("warnings") or []}


THESIS_KEEP = ("id", "ticker", "title", "direction", "status", "horizon", "entry_price", "target_price", "target_price_2",
               "invalidation_price", "entry_zone_low", "entry_zone_high", "spot_live", "created_at", "activated_at",
               "target_date", "closed_at", "exit_reason", "r_multiple", "r_realized", "confidence_pct",
               "confidence_label", "macro_quality_score", "macro_pure", "quant_pure", "conclusion", "inval_potential",
               "execution_mode")
LIVE_STATUS = {"EN_COURS": 0, "EN_ATTENTE": 1}


@safe
@cached(30)
def theses() -> dict:
    """Thèses du Hub : actives d'abord (en cours, en attente), puis les plus récentes."""
    d = _get("/api/theses")
    lst = [{k: t.get(k) for k in THESIS_KEEP} for t in d.get("theses") or []]
    lst.sort(key=lambda t: t.get("created_at") or "", reverse=True)
    lst.sort(key=lambda t: LIVE_STATUS.get(t.get("status"), 9))
    return {"ok": True, "theses": lst, "kpis": d.get("kpis") or {}}


@safe
@cached(30)
def desk(date: str | None = None) -> dict:
    """Les blocs du desk, en parallèle ; un bloc absent n'empêche pas les autres."""
    with ThreadPoolExecutor(5) as ex:
        futs = {m: ex.submit(_data, m) for m in DESK_MODELS}
        dig = ex.submit(digest, date)
        th = ex.submit(theses)
        got = {m: f.result() for m, f in futs.items()}
    return {"ok": True, "models": [got[m][1] for m in DESK_MODELS],
            "edge_finder": _edge(got["edge_finder"][0]), "elsm": _elsm(got["elsm"][0]),
            "zones": _zones(got["monetary_zones"][0]), "digest": dig.result(), "theses": th.result()}
