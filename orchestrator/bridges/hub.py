"""Horacle Hub : API FastAPI sur :8000. Modèles (`/api/models`, `/api/status/{id}`, `/api/refresh/{id}`)
et daily macro (`/api/daily_digest`). Accès admin local via `HH_LOCAL_ADMIN=1` côté Hub (boucle locale).

Le desk lit la Tendance du Hub (`/api/intel/trend`), les Zones monétaires (`DESK_MODELS`), le Daily Macro et les
thèses du Hub (`/api/theses`). Les vues « intel » (Tendance, COT, graphiques, calendrier, news) passent par `intel()`. Les chiffres sont repris tels quels ; seuls le tri, la coupe (top N),
l'échantillonnage hebdomadaire des séries et le passage fraction → % (CPI, taux réel) sont faits ici.
Caches courts (30 s) servis périmés pendant le recalcul (stale-while-revalidate, 10 min) : une analyse régénérée
côté Hub (Claude, Gemini) apparaît dans la vue Macro à l'affichage suivant, sans faire attendre celui-ci."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

from .. import httpclient as httpx
from . import cached, safe

BASE = "http://127.0.0.1:8000"
TIMEOUT = 8.0
DESK_MODELS = ("monetary_zones",)
INTEL_TIMEOUT = 90.0  # Tendance et COT se recalculent à la première lecture après publication
INTEL_PATHS = ("universe", "trend", "micro", "cot", "news", "news/related", "calendar", "theses", "chart", "quotes",
               "bars", "markets", "fx", "macro", "brief/llm", "liq/countries")


@safe
@cached(60, swr=900)
def intel(path: str, **params) -> dict:
    """Lecture d'une vue « intel » du nouveau Hub (`/api/intel/<path>`), telle quelle. `path` est pris dans une liste
    fermée (premier segment) : aucune URL construite librement à partir d'une requête."""
    head = path.split("/")[0]
    if head not in {x.split("/")[0] for x in INTEL_PATHS} or ".." in path:
        return {"ok": False, "error": f"vue intel inconnue : {path}"}
    r = httpx.get(f"{BASE}/api/intel/{path}", params={k: v for k, v in params.items() if v is not None},
                  timeout=INTEL_TIMEOUT)
    r.raise_for_status()
    d = r.json()
    return {"ok": True, **d} if isinstance(d, dict) else {"ok": True, "data": d}


def trend_board(limit: int = 12) -> dict:
    """Tendance : résumé du régime et les actifs au plus fort |score global|, valeurs du Hub."""
    d = intel("trend")
    if not d.get("ok"):
        return d
    rows = sorted(d.get("rows") or [], key=lambda r: -abs(r.get("global") or 0))
    keep = ("symbol", "name", "cls", "global", "verdict", "d5", "quadrant", "n_agree")
    return {"ok": True, "asof": d.get("asof"), "summary": d.get("summary"), "means": d.get("means"),
            "pillars": d.get("pillars"), "n": len(rows),
            "rows": [{**{k: r.get(k) for k in keep},
                      "pillars": {k: (v or {}).get("v") for k, v in (r.get("pillars") or {}).items()}}
                     for r in rows[:limit]]}


def _get(path: str, **params):
    r = httpx.get(f"{BASE}{path}", params=params, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


@safe
@cached(60, swr=1800)
def models() -> dict:
    lst = _get("/api/models")

    def status(m):
        try:
            return _get(f"/api/status/{m['id']}")
        except httpx.HTTPError as e:
            return {"status": "error", "ref": type(e).__name__}

    with ThreadPoolExecutor(4) as ex:  # le Hub sert en série : au-delà de 4, les requêtes s'attendent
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


@safe
def model_status(model_id: str) -> dict:
    st = _get(f"/api/status/{model_id}")
    return {"ok": True, "model": model_id, "status": st.get("status"), "computed_at": st.get("computed_at"),
            "cache_age_hours": st.get("cache_age_hours"), "error": st.get("ref") if st.get("status") == "error" else None}


@safe
def data_tiers() -> dict:
    """Familles de données du planificateur du Hub (`/api/admin/data/schedule`) croisées avec la fraîcheur
    (`/api/status`, sources `data:<famille>`) : dernière exécution, âge, cadence, périmé ou non."""
    sched = _get("/api/admin/data/schedule")
    st = {s["id"]: s for s in (_get("/api/status").get("sources") or [])}
    out = []
    for t in sched.get("tiers") or []:
        src = st.get(f"data:{t['id']}") or {}
        out.append({"id": t["id"], "label": t.get("label"), "last_run": t.get("last_run"), "next_run": t.get("next_run"),
                    "cadence": src.get("cadence"), "age_hours": src.get("age_hours"), "status": src.get("status"),
                    "stale": bool(src.get("stale")), "refreshable": src.get("refreshable", True)})
    return {"ok": True, "tiers": out}


@safe
def morning_brief() -> dict:
    """Brief du matin rédigé par LLM côté Hub : sa lecture le lance s'il manque celui du jour (après 05:00 UTC)."""
    r = httpx.get(f"{BASE}/api/intel/brief/llm", timeout=30)
    r.raise_for_status()
    d = r.json()
    state = "en rédaction" if d.get("running") else f"du {d.get('date')} prêt" if d.get("ok") else "pas encore dû"
    return {"ok": True, "detail": f"brief du matin {state}"}


@safe
def refresh_tier(tier_id: str) -> dict:
    """Relance une famille de données du Hub (tâche de fond côté Hub : la réponse revient tout de suite)."""
    r = httpx.post(f"{BASE}/api/admin/data/refresh/{tier_id}", timeout=TIMEOUT)
    r.raise_for_status()
    return {"ok": True, "tier": tier_id}


def _strip_md(s: str) -> str:
    return s.replace("**", "").replace("`", "")


@safe
@cached(60, swr=600)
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


# Composantes du score Edge Finder : on garde les trois plus fortes (valeurs du Hub, telles quelles)
DRIVER_SKIP = {"crowd_raw", "ef_v2", "ef_mom"}
EF_KEEP = ("symbol", "kind", "asset_class", "bias", "score", "raw_score", "score_delta_1d", "score_delta_1w",
           "score_impulse", "mom20", "vol_ann", "macro_score", "convergence", "conv_total", "hrp_weight_pct",
           "validated")


def _drivers(x: dict) -> list:
    off = set(x.get("no_data") or []) | set(x.get("muted") or []) | DRIVER_SKIP
    comps = [(k, v) for k, v in (x.get("components") or {}).items()
             if k not in off and isinstance(v, (int, float)) and v]
    return [[k, round(v, 2)] for k, v in sorted(comps, key=lambda kv: -abs(kv[1]))[:3]]


def _edge_row(x: dict) -> dict:
    ev, vs, ca = x.get("event_risk") or {}, x.get("vol_sizing") or {}, x.get("carry") or {}
    return {**{k: x.get(k) for k in EF_KEEP}, "drivers": _drivers(x),
            "carry": ca.get("value") if ca.get("available") else None,
            "size": vs.get("leverage"), "vol_regime": vs.get("regime"),
            "event": {k: ev.get(k) for k in ("level", "next_event", "next_hours", "next_zone", "next_impact")}}


def _edge(d: dict | None) -> dict | None:
    if not d:
        return None
    board = sorted(d.get("scoreboard") or [], key=lambda x: -abs(x.get("score") or 0))
    return {"kpis": d.get("kpis") or {}, "regime": (d.get("global_meta") or {}).get("regime"),
            "prob_crise": (d.get("global_meta") or {}).get("prob_crise"),
            "allocation": d.get("hrp_allocation") or [], "degraded": d.get("degraded"),
            "board": [_edge_row(x) for x in board[:16]], "n": len(board)}


ELSM_PILLARS = ("Inflation", "Croissance", "Emploi", "Taux", "Confiance")
ELSM_PAIR_KEEP = ("pair", "base", "quote", "score", *ELSM_PILLARS, "top_pillar", "q50", "ratio_q50",
                  "pct_rank_252", "sig_now_q50", "d5", "d21", "acc_21j", "wf_top5")


def _elsm(d: dict | None) -> dict | None:
    """Classement des zones avec la valeur de chaque pilier ; paires validées sans Sharpe ni DSR."""
    if not d:
        return None
    zones = {z.get("zone"): z for z in d.get("zones") or []}
    ranks = [{**r, **{k: (zones.get(r.get("zone")) or {}).get(k) for k in (*ELSM_PILLARS, "d5", "data_date")}}
             for r in d.get("rank_table") or []]
    pairs = [p for p in d.get("pairs") or [] if p.get("edge_validated")]
    pairs.sort(key=lambda p: -abs(p.get("score") or 0))
    return {"asof": d.get("asof"), "ranks": ranks, "wf_top5": d.get("wf_top5") or [], "half_lives": d.get("half_lives") or {},
            "pairs": [{k: p.get(k) for k in ELSM_PAIR_KEEP} for p in pairs[:12]]}


@safe
@cached(60, swr=600)
def bias_top(n: int = 3) -> dict:
    """Zones et paires au biais le plus fort (modèle monetary_zones), valeurs du Hub telles quelles."""
    d, meta = _data("monetary_zones")
    if not d:
        why = meta.get("error") or meta.get("status")  # « ConnectError » plutôt que « error »
        return {"ok": False, "error": f"zones monétaires : {why}"}
    zkeep = ("zone", "name", "rang", "bias", "expected_return_21j", "expected_return_5j", "inflation_pct", "growth_pct",
             "employment_pct", "health_status")
    pkeep = ("pair", "base", "quote", "spread_21j_pb", "strategic_pb", "tactical_pb", "vol_21j", "conviction", "score_10", "accord")
    zones = sorted(d.get("zones") or [], key=lambda z: -abs(z.get("expected_return_21j") or 0))[:n]
    pairs = sorted(d.get("pairs") or [], key=lambda x: -abs(x.get("spread_21j_pb") or 0))[:n]
    return {"ok": True, "as_of": d.get("as_of"), "zones": [{k: z.get(k) for k in zkeep} for z in zones],
            "pairs": [{k: x.get(k) for k in pkeep} for x in pairs]}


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
@cached(30, swr=600)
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
            "theses_levels": an.get("theses") or {}, "refs": refs, "movers": movers, "window": an.get("window"),
            "ust_curve": an.get("ust_curve"), "analytics": _analytics(an),
            "errors": rep.get("errors") or [], "warnings": rep.get("warnings") or []}


# Analyses du daily macro reprises pour les graphiques (chaque bloc est facultatif : l'UI ne montre que ce qui existe)
ANALYTICS_KEEP = ("fx_vs_usd_pct", "decomposition_bp", "global_10y_last", "cpi_last", "stock_bond_corr_63d", "net_liquidity_tn",
                  "rates_context", "cross_correlations", "oil_physical_premium")


def _analytics(an: dict) -> dict:
    out = {k: an[k] for k in ANALYTICS_KEEP if an.get(k)}
    se = an.get("seasonality") or {}
    if se.get("assets"):
        out["seasonality"] = {"window_2w": se.get("window_2w"), "assets": {
            a: {h: {k: v.get(k) for k in ("n", "mean", "median", "hit_rate_pct", "t_stat", "first_year", "last_year")}
                for h, v in hs.items() if isinstance(v, dict)} for a, hs in se["assets"].items() if isinstance(hs, dict)}}
    ex = an.get("extreme_move_study") or {}
    if ex:
        out["extreme_move_study"] = {a: {k: ({kk: vv for kk, vv in v.items() if kk != "dates"} if isinstance(v, dict) else v)
                                         for k, v in st.items()} for a, st in ex.items() if isinstance(st, dict)}
    if an.get("hub_m2"):
        out["regimes"] = an["hub_m2"]
    ens = an.get("hub_m2_ensemble") or {}
    if ens:
        out["posture"] = {k: ens.get(k) for k in ("posture", "risk_bias", "asof")}
    return out


THESIS_KEEP = ("id", "ticker", "title", "direction", "status", "horizon", "entry_price", "target_price", "target_price_2",
               "invalidation_price", "entry_zone_low", "entry_zone_high", "spot_live", "created_at", "activated_at",
               "target_date", "closed_at", "exit_reason", "r_multiple", "r_realized", "confidence_pct",
               "confidence_label", "macro_quality_score", "macro_pure", "quant_pure", "conclusion", "inval_potential",
               "execution_mode")
LIVE_STATUS = {"EN_COURS": 0, "EN_ATTENTE": 1}


@safe
@cached(30, swr=600)
def theses() -> dict:
    """Thèses du Hub : actives d'abord (en cours, en attente), puis les plus récentes."""
    d = _get("/api/theses")
    lst = [{k: t.get(k) for k in THESIS_KEEP} for t in d.get("theses") or []]
    lst.sort(key=lambda t: t.get("created_at") or "", reverse=True)
    lst.sort(key=lambda t: LIVE_STATUS.get(t.get("status"), 9))
    return {"ok": True, "theses": lst, "kpis": d.get("kpis") or {}}


@safe
@cached(30, swr=600)
def desk(date: str | None = None) -> dict:
    """Les blocs du desk, en parallèle ; un bloc absent n'empêche pas les autres."""
    with ThreadPoolExecutor(5) as ex:
        futs = {m: ex.submit(_data, m) for m in DESK_MODELS}
        dig = ex.submit(digest, date)
        th = ex.submit(theses)
        got = {m: f.result() for m, f in futs.items()}
        tr = trend_board()
    return {"ok": True, "models": [got[m][1] for m in DESK_MODELS], "trend": tr if tr.get("ok") else None,
            "zones": _zones(got["monetary_zones"][0]), "digest": dig.result(), "theses": th.result()}


# ── pont analyses ↔ Hub : les composants « intel » autour d'un actif (graphique, Tendance, COT, agenda, news) ────

HUB_REF_TYPES = ("chart", "trend", "cot", "calendar", "news")


def _ccys(sym: str | None) -> list[str]:
    return [sym[:3], sym[3:]] if sym and len(sym) == 6 and sym.isalpha() else []


# mots-clés anglais du moteur d'embeddings de Research Platform (les titres indexés sont surtout en anglais)
TOPIC = {"USD": "dollar Fed US economy", "EUR": "euro ECB eurozone", "GBP": "sterling pound Bank of England UK",
         "JPY": "yen Bank of Japan", "CHF": "Swiss franc SNB", "AUD": "Australian dollar RBA", "CAD": "Canadian dollar Bank of Canada",
         "NZD": "New Zealand dollar RBNZ", "XAU": "gold bullion", "XAG": "silver", "MXN": "Mexican peso Banxico",
         "ZAR": "South African rand", "CNH": "yuan China PBOC"}


def _topic(sym: str | None) -> str | None:
    if not sym:
        return None
    parts = _ccys(sym) or [sym[:3]]
    words = [TOPIC[c] for c in parts if c in TOPIC and c != "USD"] or [TOPIC[c] for c in parts if c in TOPIC]
    return " ".join(words) or None


def _cot_net(share):
    return None if share is None else round(2.0 * share - 100.0, 1)  # part longue → (long − short) / (long + short)


def _cot_rows(rows: list[dict], sym: str | None) -> list[dict]:
    """Contrats COT liés à l'actif : le sien d'abord, sinon ceux d'une de ses devises (FX)."""
    own = [r for r in rows if ((r.get("asset") or {}).get("symbol") or "").upper() == sym]
    ccy = set(_ccys(sym)) - {"USD"}  # le dollar est dans toutes les paires du COT : il ne relie rien
    rel = [r for r in rows if r not in own and r.get("cls") == "fx" and ccy
           and ccy & set(_ccys(((r.get("asset") or {}).get("symbol") or "").upper()))]
    out = []
    for r in (own + rel)[:2]:
        band = [x for x in r.get("band") or [] if isinstance(x, (int, float))]
        out.append({"code": r.get("code"), "name": r.get("name"), "asset": (r.get("asset") or {}).get("label"),
                    "date": r.get("date"), "stale": r.get("stale"), "net": _cot_net(r.get("net_pct")),
                    "pct": r.get("pct"), "chg1": r.get("chg1"), "chg4": r.get("chg4"), "sigma": r.get("sigma"),
                    "streak": r.get("streak"), "extreme": r.get("extreme"), "against_price": r.get("against_price"),
                    "net_series": [_cot_net(x) for x in band]})
    return out


def _ideas(sym: str | None, tr: dict | None, cot: list[dict], events: list[dict]) -> list[dict]:
    """Idées tirées des chiffres du Hub, rédigées sans nouveau chiffre (seules soustractions : variation du cours)."""
    out = []
    row = (tr or {}).get("row") or {}
    g = row.get("global")
    if g is not None:
        pil = sorted(((p.get("label"), p.get("v")) for p in (tr or {}).get("pillars") or [] if p.get("v") is not None),
                     key=lambda x: -abs(x[1]))
        lead = f" ; pilier le plus fort : {pil[0][0]} {pil[0][1]:+.0f}" if pil else ""
        out.append({"kind": "tendance", "text": f"Tendance {g:+.0f} ({row.get('verdict')}), {row.get('quadrant') or ''}"
                    f"{lead} ; {row.get('n_agree')}/4 piliers d'accord.", "source": "Hub · Tendance"})
        ys = [y for y in ((tr or {}).get("price_series") or {}).get("y") or [] if y is not None]
        if len(ys) > 21 and abs(g) >= 20:
            move = ys[-1] / ys[-21] - 1
            if move * g < 0:
                out.append({"kind": "divergence", "text": f"Le cours a {'monté' if move > 0 else 'baissé'} de "
                            f"{abs(move) * 100:.1f} % sur 20 séances contre une Tendance {g:+.0f} : divergence à examiner.",
                            "source": "Hub · Tendance et cours"})
    for c in cot:
        bits = []
        if c.get("extreme"):
            bits.append(f"positionnement extrême ({c['extreme']})")
        if c.get("against_price"):
            bits.append("positionnement contre le cours sur 4 semaines")
        if c.get("streak") and abs(c["streak"]) >= 4:
            bits.append(f"{abs(c['streak'])} semaines de {'hausse' if c['streak'] > 0 else 'baisse'} de la part longue")
        if bits:
            out.append({"kind": "cot", "text": f"COT {c['name']} : net {c['net']:+.0f} %, percentile {c.get('pct')} ; "
                        + ", ".join(bits) + ".", "source": f"Hub · COT ({c.get('date')})"})
    nxt = [e for e in events if e.get("upcoming") and e.get("impact") == "red"]
    if nxt:
        e = nxt[0]
        out.append({"kind": "agenda", "text": f"Prochaine publication à fort impact : {e.get('ccy')} {e.get('event')} "
                    f"({e.get('date')}), consensus {e.get('forecast') if e.get('forecast') is not None else '—'}.",
                    "source": "Hub · Calendrier"})
    return out


@safe
@cached(120, swr=900)
def context(symbol: str | None = None, q: str | None = None) -> dict:
    """Composants du Hub autour d'un actif ou d'une question : Tendance et ses séries (cours, score global), COT lié,
    publications des devises concernées, articles proches (moteur d'embeddings de Research Platform), idées."""
    sym = (symbol or "").replace("/", "").upper().strip()[:12] or None
    q = (q or "").strip()[:300] or None
    with ThreadPoolExecutor(3) as ex:
        f_tr = ex.submit(intel, f"trend/{sym}") if sym else None
        f_cot = ex.submit(intel, "cot")
        f_cal = ex.submit(intel, "calendar", back=3, fwd=7)
        tr = f_tr.result() if f_tr else None
        cot, cal = f_cot.result(), f_cal.result()
    if tr is not None and not tr.get("ok", True):
        tr = None
    if tr is not None and "row" not in tr:
        tr = None
    name = ((tr or {}).get("row") or {}).get("name")
    query = q or _topic(sym) or name or sym
    news = intel("news/related", q=query, limit=6, hours=336) if query and len(query) >= 3 else {"ok": False}
    ccy = _ccys(sym)
    evs = [e for e in cal.get("events") or [] if not ccy or e.get("ccy") in ccy] if cal.get("ok") else []
    evs = sorted((e for e in evs if e.get("upcoming")), key=lambda e: e.get("t") or "") + \
        sorted((e for e in evs if not e.get("upcoming")), key=lambda e: e.get("t") or "", reverse=True)
    cots = _cot_rows(cot.get("rows") or [], sym) if cot.get("ok") and sym else []
    trend_out = None
    if tr:
        trend_out = {"row": {k: tr["row"].get(k) for k in ("symbol", "name", "cls", "global", "verdict", "d5",
                                                              "quadrant", "n_agree")},
                     "pillars": [{k: p.get(k) for k in ("id", "label", "v", "d5", "p")} for p in tr.get("pillars") or []],
                     "global_series": tr.get("global_series"), "price_series": tr.get("price_series"),
                     "price_meta": tr.get("price_meta"), "sources": tr.get("sources")}
    return {"ok": True, "symbol": sym, "q": q, "query": query, "trend": trend_out, "cot": cots,
            "events": evs[:10], "news": (news.get("results") or [])[:6] if news.get("ok") else [],
            "news_error": None if news.get("ok") else news.get("error"),
            "ideas": _ideas(sym, tr, cots, evs), "hub_url": f"{BASE}/#tendance/{sym}" if sym else f"{BASE}/#brief",
            "read_at": time.time()}
