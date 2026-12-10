"""Desk macro : la doctrine de trading (`docs/DOCTRINE_TRADING.md`, partie C) appliqué aux données du Hub et de Research Platform.

Six étapes, une carte chacune : analyse (candidats Edge Finder, consensus, agenda, publications), thèses du Hub avec
la checklist du plan, positions ouvertes (journal saisi à la main), journal clos. Les chiffres des projets sont repris
tels quels ; seules les règles du plan (comparaisons à des seuils) et l'arithmétique du journal (R, P&L, drawdown
du compte saisi) sont faites ici. Chaque source porte sa date : la fraîcheur s'affiche, une source périmée se voit.
"""

from __future__ import annotations

import re
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from .. import freshness, store
from .. import httpclient as httpx
from . import cached, hub, research, safe

# la doctrine de trading porte le bloc ```toml des paramètres du desk (§14) : un seul document, aucune copie
PLAN_PATH = Path(__file__).resolve().parents[2] / "docs" / "DOCTRINE_TRADING.md"
DOCTRINE_PATH = PLAN_PATH
PLAN_DEFAULTS = {
    "version": "?", "capital_eur": 0.0, "risque_par_trade_pct": 1.0, "risque_ouvert_max_pct": 3.0, "positions_max": 3,
    "veto_catalyseur_h": 2, "ecart_entree_max_atr": 1.0, "tp1_part_pct": 50, "time_stop_j": 20,
    "disjoncteur_dd_pct": 10, "arret_dd_pct": 20, "fraicheur_max_h": 26, "contradicteur_min": 70,
    "cot_contexte_seuil": 1.0, "retail_foule_max_pct": 70, "saison_t_max": 1.5,
}
# périmètre où l'Edge Finder a été testé (doctrine de trading T-65) : le biais relatif des devises G8 ; ailleurs, contexte
G8 = frozenset({"USD", "EUR", "JPY", "GBP", "CHF", "AUD", "CAD", "NZD"})
LIVE_THESES = ("EN_COURS", "EN_ATTENTE")
# sources dont dépend l'exécution (doctrine de trading §16, case 5) : périmées, elles bloquent la checklist ; les
# autres (Edge Finder, retail, saisonnalité, consensus des zones : valeurs affichées, T-21 et T-24) sont signalées
DESK_FRESH_CRITICAL = {"Cours (barre 1d LSE)", "Agenda ForexFactory (Hub)"}
EVENTS_WINDOW_H = 48
FX = re.compile(r"^[A-Z]{6}$")


# ── plan ───────────────────────────────────────────────────────────────────────────────────────────

def load_plan(path: Path = PLAN_PATH) -> dict:
    """Paramètres du bloc ```toml du plan ; valeurs par défaut (et l'erreur) si le bloc manque ou est invalide."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        return {**PLAN_DEFAULTS, "_error": f"plan introuvable : {e}", "_path": str(path)}
    m = re.search(r"```toml\n(.*?)```", text, re.DOTALL)
    if not m:
        return {**PLAN_DEFAULTS, "_error": "bloc ```toml absent du plan", "_path": str(path)}
    try:
        got = tomllib.loads(m.group(1))
    except tomllib.TOMLDecodeError as e:
        return {**PLAN_DEFAULTS, "_error": f"bloc toml invalide : {e}", "_path": str(path)}
    return {**PLAN_DEFAULTS, **got, "_path": str(path), "_mtime": path.stat().st_mtime}


# ── lectures du Hub propres au desk (le reste passe par bridges/hub.py) ────────────────────────────

def _hub(path: str, timeout: float = 10.0, **params):
    """GET sur le Hub, une nouvelle tentative si la connexion coupe (le Hub recalcule parfois en séance)."""
    for attempt in (1, 2):
        try:
            r = httpx.get(f"{hub.BASE}{path}", params=params, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except httpx.TransportError:
            if attempt == 2:
                raise
            time.sleep(0.4)


@cached(30)
def _edge_finder() -> tuple[dict | None, dict]:
    d, meta = hub._data("edge_finder")
    if d is None and meta.get("status") == "error":
        time.sleep(0.4)
        d, meta = hub._data("edge_finder")
    return d, meta


@safe
@cached(30)
def price(symbol: str) -> dict:
    """Dernière barre 1d (LSE) et ATR(14) du Hub, tels quels."""
    d = _hub("/api/risk_reward/sizing/price", symbol=symbol)
    return {"ok": d.get("status") == "ok", **d, "read_at": time.time()}


@safe
@cached(30)
def size(symbol: str, capital: float, risk_pct: float, entry: float, stop: float) -> dict:
    """Lots pour un budget de risque (calcul du Hub, arrondi au lot inférieur)."""
    d = _hub("/api/risk_reward/sizing/size", symbol=symbol, account_ccy="EUR", capital=capital, risk_pct=risk_pct,
             entry=entry, stop=stop)
    keep = ("lots", "risk_budget", "risk_actual", "risk_actual_pct", "risk_per_lot", "stop_pips", "pip_value_per_lot",
            "notional", "min_lot", "warnings", "verified")
    return {"ok": d.get("status") == "ok", **{k: d.get(k) for k in keep}, "status": d.get("status")}


@safe
@cached(60, swr=600)
def events() -> dict:
    return {"ok": True, "by_ccy": _hub("/api/events"), "read_at": time.time()}


@safe
@cached(120, swr=600)
def consensus() -> dict:
    d = _hub("/api/desk/consensus")
    zones = [{"zone": z.get("zone"), "agreement": z.get("agreement"), "n": z.get("n_models"),
              "dirs": [s.get("direction") for s in z.get("signals") or []],
              "signals": z.get("signals") or [],
              "asof": max([s.get("asof") or "" for s in z.get("signals") or []] or [""])} for z in d.get("zones") or []]
    return {"ok": True, "asof": d.get("asof"), "regime": d.get("regime"), "zones": zones}


UNIFIED_ZONES = ("USD", "EUR", "GBP", "JPY", "CHF", "AUD", "CAD", "NZD")
UNIFIED_INDICATORS = (
    "policy_rate", "cpi_yoy", "core_cpi_yoy", "pce_yoy", "gdp_yoy", "gdp_qoq",
    "unemployment", "pmi_mfg", "pmi_svc", "retail_sales",
)


@safe
@cached(120, swr=600)
def unified_macro(days: int = 14) -> dict:
    """Vue unifiée D4 : consensus Hub (ELSM + Zones monétaires) × faits datés Research par zone."""
    with ThreadPoolExecutor(2) as ex:
        f_co = ex.submit(consensus)
        f_mb = ex.submit(research.macro_board, days)
        co, mb = f_co.result(), f_mb.result()

    hub_by_zone = {z["zone"]: z for z in (co.get("zones") or []) if z.get("zone")}
    facts_by_zone: dict[str, list[dict]] = {}
    for r in mb.get("rows") or []:
        z = str(r.get("zone") or "").upper()
        if z:
            facts_by_zone.setdefault(z, []).append(r)

    prio = {ind: idx for idx, ind in enumerate(UNIFIED_INDICATORS)}
    ordered_zones = list(UNIFIED_ZONES) + [z for z in sorted(hub_by_zone) if z not in UNIFIED_ZONES]
    zones_out = []
    for z in ordered_zones:
        hz = hub_by_zone.get(z) or {}
        raw_facts = facts_by_zone.get(z) or []
        raw_facts.sort(key=lambda r: (
            prio.get(str(r.get("indicator") or ""), 99),
            0 if r.get("last_actual") else 1,
            str(r.get("indicator") or ""),
        ))
        facts_keep = [
            {
                "geo": f.get("geo"),
                "indicator": f.get("indicator"),
                "family": f.get("family"),
                "unit": f.get("unit"),
                "last_actual": f.get("last_actual"),
                "consensus": f.get("consensus"),
                "surprise": f.get("surprise"),
                "previous": f.get("previous"),
                "decision": f.get("decision"),
                "forecasts": (f.get("forecasts") or [])[:2],
            }
            for f in raw_facts[:5]
        ]
        zones_out.append({
            "zone": z,
            "agreement": hz.get("agreement"),
            "n_models": hz.get("n") or 0,
            "signals": [
                {
                    "model": s.get("model"),
                    "direction": s.get("direction"),
                    "strength": s.get("strength"),
                    "score": s.get("score") if s.get("score") is not None else s.get("expected_return_21j"),
                    "bias": s.get("bias"),
                    "rank": s.get("rank"),
                    "asof": s.get("asof"),
                }
                for s in (hz.get("signals") or [])
            ],
            "facts": facts_keep,
        })

    return {
        "ok": True,
        "hub_ok": bool(co.get("ok")),
        "research_ok": bool(mb.get("ok")),
        "hub_error": co.get("error"),
        "research_error": mb.get("error"),
        "asof": co.get("asof"),
        "regime": co.get("regime"),
        "window_days": mb.get("window_days", days),
        "facts_in_window": mb.get("facts_in_window"),
        "zones": zones_out,
    }


@safe
@cached(60, swr=600)
def thesis_alerts() -> dict:
    d = _hub("/api/theses/alerts")
    return {"ok": True, "asof": d.get("asof"),
            "alerts": [{k: a.get(k) for k in ("thesis_id", "ticker", "type", "message", "created_at")}
                       for a in d.get("alerts") or []]}


@safe
@cached(300, swr=600)
def retail() -> dict:
    """Part de la foule retail longue par instrument (Hub, `/api/retail_sentiment`), telle quelle."""
    d = _hub("/api/retail_sentiment")
    return {"ok": True, "asof": d.get("fetched_at"), "source": d.get("source"),
            "long_pct": {(x.get("symbol") or "").replace("/", "").upper(): x.get("long_pct")
                         for x in d.get("instruments") or [] if x.get("long_pct") is not None}}


@safe
@cached(3600, swr=600)
def seasonality() -> dict:
    """Saisonnalité du mois en cours sur 10 ans (Hub, `/api/seasonality/scanner`) : moyenne, réussite, t."""
    d = _hub("/api/seasonality/scanner", timeout=20.0)
    return {"ok": True, "asof": d.get("as_of"), "month": (d.get("labels") or {}).get("month_now"),
            "rows": {(x.get("symbol") or "").replace("/", "").upper(): x.get("month_now")
                     for x in d.get("rows") or [] if x.get("month_now")}}


@safe
@cached(180, swr=600)
def publications(days: int, categories: tuple, sort: str, limit: int = 60) -> dict:
    """Research Platform : publications d'une famille de sources (banques centrales et desks, ou fil macro)."""
    d = research._get("/mcp/papers_search", horizon_days=days, sort=sort, limit=limit, categories=list(categories))
    return {"ok": True, "papers": [research._paper(x) for x in d.get("papers", [])]}


INSTITUTIONS = ("central_bank", "commercial_bank", "fund", "multilateral")
NOISE = re.compile(r"Dataset: updated|Payment and Settlement Statistics", re.IGNORECASE)
# Le fil macro de Research est classé « GLB » : on le rattache aux devises par des mots du titre (sélection, pas un chiffre)
CCY_WORDS = {
    "USD": r"\bFed\b|FOMC|Powell|U\.S\.|\bUS\b|Treasur|dollar|Payrolls|Wall Street",
    "EUR": r"\bECB\b|Lagarde|euro|Eurozone|euro area|Germany|German|France|French|Ital",
    "GBP": r"\bBoE\b|Bank of England|Bailey|sterling|pound|\bUK\b|Britain|British|gilt",
    "JPY": r"\bBoJ\b|Bank of Japan|Ueda|\byen\b|Japan",
    "CHF": r"\bSNB\b|Swiss|franc|Switzerland",
    "CAD": r"\bBoC\b|Bank of Canada|Macklem|Canad|loonie",
    "AUD": r"\bRBA\b|Reserve Bank of Australia|Bullock|Australia|Aussie",
    "NZD": r"\bRBNZ\b|New Zealand|kiwi",
}


def about(paper: dict, currencies: list[str]) -> list[str]:
    title = paper.get("title") or ""
    return [c for c in currencies if c in CCY_WORDS and re.search(CCY_WORDS[c], title)]


# ── utilitaires ────────────────────────────────────────────────────────────────────────────────────

def ccys(symbol: str) -> list[str]:
    s = (symbol or "").upper().replace("/", "")
    return [s[:3], s[3:]] if FX.match(s) else [s[-3:]] if len(s) > 3 else [s]


def is_long(direction: str | None) -> bool:
    return bool(re.search(r"bull|long|achat|hauss", direction or "", re.IGNORECASE))


def r_of(direction: str, entry: float, stop: float, px: float | None) -> float | None:
    """R d'un cours : (cours − entrée) / |entrée − stop|, signé par le sens."""
    if px is None or entry is None or stop is None or entry == stop:
        return None
    return round((1 if direction == "long" else -1) * (px - entry) / abs(entry - stop), 2)


def upcoming(evs: dict, currencies: list[str], hours: float, impacts: tuple = ("red", "ora")) -> list[dict]:
    out = []
    for c in currencies:
        for e in (evs or {}).get(c) or []:
            h = e.get("hours_until")
            if h is not None and 0 <= h <= hours and e.get("impact") in impacts:
                out.append({"ccy": c, "event": e.get("event"), "hours": h, "impact": e.get("impact"), "date": e.get("date"),
                            "forecast": e.get("forecast"), "previous": e.get("previous")})
    return sorted(out, key=lambda x: x["hours"])


def _age_h(at) -> float | None:
    """Âge en heures d'un horodatage (epoch, ISO, ou date seule = fin de journée UTC non supposée : début du jour)."""
    if at is None or at == "":
        return None
    if isinstance(at, (int, float)):
        t = float(at)
    else:
        s = str(at).strip().replace(" UTC", "").replace(" ", "T")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            s += "T00:00:00"
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
        t = (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).timestamp()
    return round((time.time() - t) / 3600, 2)


def account(plan: dict, closed: list[dict], open_: list[dict]) -> dict:
    """Capital du plan + P&L du journal (trades clos, dans l'ordre) ; drawdown depuis le plus haut."""
    cap = float(plan.get("capital_eur") or 0)
    eq, peak, dd = cap, cap, 0.0
    for t in sorted(closed, key=lambda x: x.get("closed_at") or 0):
        eq += t.get("pnl_eur") or 0
        peak = max(peak, eq)
        dd = min(dd, (eq - peak) / peak * 100 if peak else 0)
    cur_dd = (eq - peak) / peak * 100 if peak else 0.0
    halved = cur_dd <= -float(plan.get("disjoncteur_dd_pct") or 1e9)
    risk_pct = float(plan.get("risque_par_trade_pct") or 0) / (2 if halved else 1)
    open_risk = sum(t.get("risk_eur") or 0 for t in open_)
    return {"capital_plan": cap, "equity": round(eq, 2), "pnl": round(eq - cap, 2), "dd_pct": round(cur_dd, 2),
            "max_dd_pct": round(dd, 2), "breaker": halved, "risk_pct": risk_pct,
            "risk_eur": round(eq * risk_pct / 100, 2), "open_risk_eur": round(open_risk, 2),
            "open_risk_pct": round(open_risk / eq * 100, 2) if eq else None,
            "open_risk_max_eur": round(eq * float(plan.get("risque_ouvert_max_pct") or 0) / 100, 2),
            "n_open": len(open_), "positions_max": int(plan.get("positions_max") or 0)}


def journal_stats(closed: list[dict]) -> dict:
    rs = [t["r_result"] for t in closed if t.get("r_result") is not None]
    fp = [t["followed_plan"] for t in closed if t.get("followed_plan") is not None]
    wins = [r for r in rs if r > 0]
    return {"n": len(closed), "hit_pct": round(len(wins) / len(rs) * 100, 1) if rs else None,
            "avg_r": round(sum(rs) / len(rs), 2) if rs else None, "sum_r": round(sum(rs), 2) if rs else None,
            "pnl": round(sum(t.get("pnl_eur") or 0 for t in closed), 2),
            "plan_pct": round(sum(fp) / len(fp) * 100, 0) if fp else None}


# ── checklist du plan ──────────────────────────────────────────────────────────────────────────────

def is_g8_pair(symbol: str | None) -> bool:
    """Paire de deux devises G8 : le seul périmètre où la valeur de l'Edge Finder a été testée (T-65)."""
    sym = (symbol or "").replace("/", "").upper()
    return bool(FX.match(sym)) and sym[:3] in G8 and sym[3:] in G8


def checklist(plan: dict, *, direction: str, score: float | None, evs: list[dict], px: float | None, atr: float | None,
              entry: float | None, zone: tuple | None, acct: dict, new_risk: float | None,
              cot: float | None = None, crowd_long_pct: float | None = None, seas: dict | None = None,
              notes: dict | None = None, symbol: str | None = None) -> dict:
    """Les cases de l'étape 4 (doctrine de trading §16) : trois conditions bloquantes (catalyseur, zone, risque), puis
    des lignes d'information (Edge Finder, COT, retail, saisonnalité).

    Chaque case : ok (True / False / None = donnée absente) et le pourquoi. Une condition absente bloque. L'Edge Finder
    n'indique que des valeurs testées (T-24, correction de Léo du 2026-12-10) : ni veto, ni seuil, ni sens exigé ; sa
    ligne est informative (ok None). Le contexte ne bloque jamais et ne pèse pas (T-21) : ok False = risque nommé
    (squeeze, vent contraire), affiché pour mémoire.
    """
    sgn = 1 if direction == "long" else -1
    ef_item = _edge_finder_info(score, sgn, symbol)
    red = [e for e in evs if e["impact"] == "red" and e["hours"] <= float(plan["veto_catalyseur_h"])]
    gap_atr = round(abs(px - entry) / atr, 2) if None not in (px, entry, atr) and atr else None
    in_zone = bool(zone and zone[0] is not None and zone[1] is not None and zone[0] != zone[1]
                   and min(zone) <= (px or 0) <= max(zone))
    c3 = None if gap_atr is None else (in_zone or gap_atr <= float(plan["ecart_entree_max_atr"]))
    room = acct["open_risk_max_eur"] - acct["open_risk_eur"]
    c4 = (acct["n_open"] < acct["positions_max"]) and (new_risk is None or new_risk <= room + 1e-9)
    items = [
        {"key": "catalyseur", "ok": not red, "label": f"Pas de publication rouge sous {plan['veto_catalyseur_h']:g} h",
         "why": ", ".join(f"{e['ccy']} {e['event']} dans {e['hours']:.1f} h" for e in red) or "rien"},
        {"key": "zone", "ok": c3, "label": "Cours dans la zone d'entrée",
         "why": "cours ou ATR absent" if gap_atr is None else f"écart {gap_atr:g} ATR · max {plan['ecart_entree_max_atr']:g}"},
        {"key": "risque", "ok": c4, "label": "Risque ouvert et nombre de positions",
         "why": f"{acct['n_open']}/{acct['positions_max']} positions · reste {max(0, room):.0f} €"},
    ]
    context = [ef_item] + _context(plan, sgn, cot, crowd_long_pct, seas, notes or {})
    return {"items": items + context,
            "ok": all(i["ok"] is True for i in items),
            "missing": any(i["ok"] is None for i in items), "gap_atr": gap_atr}


def add_freshness(cl: dict, stale: list[str]) -> dict:
    """Case « données fraîches » (bloquante) : aucune source dont dépend la décision ne doit être périmée."""
    item = {"key": "fraicheur", "ok": not stale, "label": "Données fraîches",
            "why": "périmé : " + ", ".join(stale) if stale else "toutes les sources du desk sont à jour"}
    cl["items"] = [i for i in cl["items"] if i["key"] != "fraicheur"] + [item]
    cl["ok"] = cl["ok"] and not stale
    return cl


def _edge_finder_info(score: float | None, sgn: int, symbol: str | None) -> dict:
    """Ligne d'information : la valeur testée de l'Edge Finder, citée sans jugement (T-24). Jamais bloquante."""
    if score is None:
        why = "score absent"
    else:
        rel = "dans le sens" if score * sgn > 0 else "contre le sens" if score * sgn < 0 else "neutre"
        scope = "biais G8 à 21 j, testé" if symbol is None or is_g8_pair(symbol) else "hors G8 : non testé, contexte"
        why = f"score {score:+g} · {rel} · {scope} · information, ne bloque pas"
    return {"key": "signal", "info": True, "context": True, "filter": True, "ok": None,
            "label": "Information · Edge Finder (valeur testée)", "why": why}


def _context(plan: dict, sgn: int, cot: float | None, crowd_long_pct: float | None, seas: dict | None,
             notes: dict) -> list[dict]:
    """Contexte de la doctrine de trading (T-21) : ok False = risque nommé ; jamais bloquant, jamais un poids.

    Le COT est déjà une composante du score Edge Finder : il ne se compte pas une seconde fois (T-67)."""
    cmax, rmax, tmax = float(plan["cot_contexte_seuil"]), float(plan["retail_foule_max_pct"]), float(plan["saison_t_max"])
    # composante COT de l'Edge Finder : contribution signée au score (positive = haussière pour l'instrument)
    c_ok = None if cot is None else not (cot * sgn <= -cmax)
    crowd = None if crowd_long_pct is None else (crowd_long_pct if sgn > 0 else 100 - crowd_long_pct)
    r_ok = None if crowd is None else crowd < rmax
    mean, t = (seas or {}).get("mean"), (seas or {}).get("t")
    s_ok = None if mean is None or t is None else not (mean * sgn < 0 and abs(t) >= tmax)
    na = "indisponible"
    ctx = "contexte, ne bloque pas"
    return [
        {"key": "cot", "filter": True, "context": True, "ok": c_ok, "label": "Contexte · COT (déjà dans le score)",
         "why": na if cot is None else f"composante {cot * sgn:+.2f} dans le sens · signalé à {-cmax:+g} · {ctx}"},
        {"key": "retail", "filter": True, "context": True, "ok": r_ok, "label": "Contexte · foule retail",
         "why": notes.get("retail", na) if crowd is None
         else f"{crowd:.0f} % de la foule dans le sens · risque de squeeze à {rmax:g} % · {ctx}"},
        {"key": "saison", "filter": True, "context": True, "ok": s_ok, "label": "Contexte · saisonnalité",
         "why": na if s_ok is None
         else f"mois : {mean * sgn:+.2f} % dans le sens · t {t:+.2f} · vent contraire à |t| ≥ {tmax:g} · {ctx}"},
    ]


# ── vue ────────────────────────────────────────────────────────────────────────────────────────────

def _short(err) -> str:
    """« HTTPStatusError: Server error '500 …' for url … » → « HTTP 500 » ; une ligne, 80 caractères au plus."""
    s = str(err or "")
    m = re.search(r"'(\d{3}) ", s)
    if m:
        return f"HTTP {m.group(1)}"
    return s.splitlines()[0][:80] if s else ""


THESIS_DECISIONS = ("PRENDRE", "ATTENDRE")
GRADE_MIN = 70  # doctrine de trading T-28 (contradicteur_min) : aucune thèse sous 70 n'entre au desk


def analysis_theses(today: str | None = None) -> list[dict]:
    """Thèses nées des analyses (doctrine) : la dernière analyse de chaque instrument, si elle est PRENDRE ou
    ATTENDRE, porte des niveaux et n'a pas dépassé son horizon. Même forme que les thèses du Hub pour le desk."""
    today = today or datetime.now(UTC).strftime("%Y-%m-%d")
    latest: dict[str, dict] = {}
    for a in store.analyses(days=90, limit=500):
        if a.get("instrument") and a["instrument"] not in latest and a.get("kind") in ("these", "revue"):
            latest[a["instrument"]] = a
    out = []
    for sym, a in latest.items():
        lv = a.get("levels") or {}
        if a.get("decision") not in THESIS_DECISIONS or not lv or (a.get("horizon_date") or "9999") < today:
            continue
        full = store.analysis(a["id"]) or {}
        fals = [w["text"] for w in full.get("watch") or [] if w.get("kind") == "falsification"
                and w.get("status") in ("open", "pending")]
        out.append({"id": f"AN-{a['id']}", "analysis_id": a["id"], "source": "analyse", "ticker": sym,
                    "title": a.get("verdict") or "", "status": a["decision"], "direction": a.get("direction"),
                    "entry_price": lv.get("entry"), "entry_zone_low": lv.get("entry_low"),
                    "entry_zone_high": lv.get("entry_high"), "invalidation_price": lv.get("stop"),
                    "target_price": lv.get("tp1"), "target_price_2": lv.get("tp2"), "r_multiple": lv.get("r1"),
                    "target_date": a.get("horizon_date"), "created_at": a.get("day"), "conclusion": a.get("summary"),
                    "inval_potential": " · ".join(fals) or None, "levels_basis": lv.get("basis"),
                    "decision": a["decision"], "grade": a.get("grade"), "veto": bool(a.get("veto")),
                    "balance": a.get("balance"),
                    "review": a.get("review")})
    return out


def add_analysis_case(cl: dict, t: dict) -> dict:
    """Case « analyse validée » (bloquante) : PRENDRE, note du contradicteur ≥ 70 (doctrine de trading §16, T-28).

    Plus de solde de points ni de veto (T-22, version 0.5) : la conviction est jugée dans l'analyse, sur sa chaîne."""
    g = t.get("grade")
    ok = t.get("decision") == "PRENDRE" and g is not None and g >= GRADE_MIN
    why = (f"décision {t.get('decision')}" + (f" · note {g:g}/100" if g is not None else " · note du contradicteur absente")
           + f" · exige PRENDRE et une note ≥ {GRADE_MIN}")
    cl["items"] = [{"key": "analyse", "ok": ok, "label": "Analyse validée (doctrine)", "why": why}] + cl["items"]
    cl["ok"] = cl["ok"] and ok
    return cl


def _last_analysis(sym: str) -> dict | None:
    """Dernière analyse enregistrée de l'instrument (mémoire, doctrine §11), en résumé."""
    a = store.last_analysis(sym)
    return {k: a.get(k) for k in ("id", "day", "kind", "decision", "direction", "grade", "balance", "veto", "verdict",
                                  "watch_open")} if a else None


def _scores(ef: dict | None) -> dict[str, dict]:
    return {(x.get("symbol") or "").replace("/", "").upper(): x for x in (ef or {}).get("scoreboard") or []}


@safe
def overview(refresh: bool = False) -> dict:
    plan = load_plan()
    open_, closed = store.trades("open"), store.trades("closed")
    # Le Hub sert mal les rafales (connexions coupées au-delà de quelques requêtes simultanées) : 4 à la fois.
    with ThreadPoolExecutor(4) as ex:
        f_ef = ex.submit(_edge_finder, refresh=refresh)
        f_th = ex.submit(hub.theses, refresh=refresh)
        f_ev = ex.submit(events, refresh=refresh)
        f_co = ex.submit(consensus, refresh=refresh)
        f_al = ex.submit(thesis_alerts, refresh=refresh)
        f_rt = ex.submit(retail, refresh=refresh)
        f_se = ex.submit(seasonality, refresh=refresh)
        f_rs = ex.submit(publications, 7, INSTITUTIONS, "date", refresh=refresh)
        f_rl = ex.submit(publications, 2, ("macro_news",), "impact", 200, refresh=refresh)
        ef, ef_meta = f_ef.result()
        th, ev, co, al, rt, se, rs, rl = (f.result() for f in (f_th, f_ev, f_co, f_al, f_rt, f_se, f_rs, f_rl))
    scores = _scores(ef)
    evs = ev.get("by_ccy") if ev.get("ok") else {}
    acct = account(plan, closed, open_)
    lim = float(plan["fraicheur_max_h"])
    # une foule lue il y a des jours ne dit rien du positionnement actuel : le filtre retail la tient pour absente
    rt_age = _age_h(rt.get("asof")) if rt.get("ok") else None
    rt_fresh = rt_age is not None and rt_age <= lim
    rt_note = {} if rt_fresh or not rt.get("ok") else {"retail": f"donnée périmée ({rt_age or 0:.0f} h), ne bloque pas"}
    # thèses nées des analyses d'abord (doctrine), puis celles du Hub s'il en reste
    from_analyses = analysis_theses()
    hub_live = [t for t in (th.get("theses") or []) if t.get("status") in LIVE_THESES] if th.get("ok") else []
    live = from_analyses + [t for t in hub_live if (t.get("ticker") or "").upper() not in {x["ticker"] for x in from_analyses}]
    # candidats : les paires FX classées par |score| Edge Finder, pour information (T-24 : aucun seuil)
    cands = [x for x in scores.values() if x.get("asset_class") in ("fx_major", "fx_cross") and x.get("score")]
    cands.sort(key=lambda x: -abs(x.get("score") or 0))
    syms = {t["symbol"] for t in open_} | {(t.get("ticker") or "").upper() for t in live} | \
        {(x.get("symbol") or "").replace("/", "").upper() for x in cands[:8]}
    syms.discard("")
    with ThreadPoolExecutor(4) as ex:
        prices = dict(zip(syms, ex.map(lambda s: price(s, refresh=refresh), syms)))

    def ef_row(x):
        sym = (x.get("symbol") or "").replace("/", "").upper()
        ev_ = (x.get("event_risk") or {})
        return {"symbol": sym, "bias": x.get("bias"), "score": x.get("score"), "d1": x.get("score_delta_1d"),
                "d1w": x.get("score_delta_1w"), "drivers": hub._drivers(x), "validated": x.get("validated"),
                "next_event": {k: ev_.get(k) for k in ("level", "next_event", "next_hours", "next_zone")},
                "has_thesis": any((t.get("ticker") or "").upper() == sym for t in live),
                "is_open": any(t["symbol"] == sym for t in open_)}

    theses_out = []
    for t in live:
        sym = (t.get("ticker") or "").upper()
        direction = t["direction"] if t.get("source") == "analyse" else "long" if is_long(t.get("direction")) else "short"
        p = prices.get(sym) or {}
        row = scores.get(sym) or {}
        sc = row.get("score")
        entry, stop = t.get("entry_price"), t.get("invalidation_price")
        # entrée au marché (plan, étape 3) : la taille se calcule au cours, à défaut au prix de la thèse
        at = p.get("price") or entry
        sz = size(sym, acct["equity"], acct["risk_pct"], at, stop) if at and stop and (at - stop) * (
            1 if direction == "long" else -1) > 0 else {"ok": False, "error": "cours au-delà du stop"}
        cl = checklist(plan, direction=direction, score=sc, evs=upcoming(evs, ccys(sym), EVENTS_WINDOW_H),
                       px=p.get("price"), atr=p.get("atr"), entry=entry,
                       zone=(t.get("entry_zone_low"), t.get("entry_zone_high")), acct=acct,
                       new_risk=sz.get("risk_actual") if sz.get("ok") else None,
                       cot=(row.get("components") or {}).get("cot"),
                       crowd_long_pct=(rt.get("long_pct") or {}).get(sym) if rt_fresh else None, notes=rt_note,
                       seas=(se.get("rows") or {}).get(sym) if se.get("ok") else None, symbol=sym)
        if t.get("source") == "analyse":
            add_analysis_case(cl, t)
        theses_out.append({**{k: t.get(k) for k in ("id", "ticker", "title", "status", "horizon", "entry_price",
                                                     "entry_zone_low", "entry_zone_high", "invalidation_price",
                                                     "target_price", "target_price_2", "r_multiple", "target_date",
                                                     "created_at", "conclusion", "inval_potential", "source",
                                                     "analysis_id", "levels_basis", "grade")},
                           "symbol": sym, "direction": direction, "score": sc, "price": p.get("price"),
                           "atr": p.get("atr"), "price_asof": p.get("asof"), "size": sz, "checklist": cl,
                           "events": upcoming(evs, ccys(sym), EVENTS_WINDOW_H), "analysis": _last_analysis(sym),
                           "is_open": any(o["symbol"] == sym for o in open_)})

    positions = []
    for t in open_:
        p = prices.get(t["symbol"]) or {}
        sc = (scores.get(t["symbol"]) or {}).get("score")
        sgn = 1 if t["direction"] == "long" else -1
        px = p.get("price")
        days = (time.time() - t["opened_at"]) / 86400
        flags = []
        if sc is not None and sc * sgn < 0 and is_g8_pair(t["symbol"]):
            flags.append("Edge Finder contre la position (pour mémoire)")  # information, plus une sortie (T-47, T-24)
        if px is not None and (px - t["stop"]) * sgn <= 0:
            flags.append("stop atteint")
        if px is not None and t.get("tp1") is not None and (px - t["tp1"]) * sgn >= 0:
            flags.append("objectif 1 atteint")
        if days >= float(plan["time_stop_j"]):
            flags.append("durée maximale atteinte")
        positions.append({**t, "price": px, "price_asof": p.get("asof"), "score_now": sc, "days": round(days, 1),
                          "r_live": r_of(t["direction"], t["entry"], t["stop_initial"], px),
                          "events": upcoming(evs, ccys(t["symbol"]), EVENTS_WINDOW_H), "flags": flags})

    focus = sorted({c for s in syms for c in ccys(s)})
    # banques centrales et desks : tout ce qui touche une devise suivie (ou sans zone) ; fil macro : devises suivies
    pubs = [x for x in ((rs.get("papers") or []) if rs.get("ok") else [])
            if (not x.get("zone") or x["zone"] in focus) and not NOISE.search(x.get("title") or "")][:8]
    news = [{**x, "ccys": about(x, focus)} for x in ((rl.get("papers") or []) if rl.get("ok") else [])]
    news = [x for x in news if x["ccys"]][:8]

    n_events = sum(len(v or []) for v in (evs or {}).values())
    price_asof = sorted({p.get("asof") for p in prices.values() if p.get("asof")})
    fresh = [
        {"name": "Edge Finder (Hub)", "at": ef_meta.get("computed_at"), "model": "edge_finder",
         "status": ef_meta.get("status"), "age_h": ef_meta.get("cache_age_hours")},
        {"name": "Consensus des zones (Hub)", "at": co.get("asof") if co.get("ok") else None},
        {"name": "Alertes des thèses (Hub)", "at": al.get("asof") if al.get("ok") else None},
        {"name": "Cours (barre 1d LSE)", "at": price_asof[0] if price_asof else None, "daily": True,
         "note": " · ".join(price_asof)},
        {"name": "Agenda ForexFactory (Hub)", "at": ev.get("read_at") if ev.get("ok") else None, "read": True,
         "note": f"{n_events} publications lues", "empty": ev.get("ok") and n_events == 0},
        {"name": "Retail (Hub)", "at": rt.get("asof") if rt.get("ok") else None},
        {"name": "Saisonnalité (Hub)", "at": se.get("asof") if se.get("ok") else None, "daily": True},
        {"name": "Publications (Research)", "at": max([x.get("published") or "" for x in pubs + news] or [""]) or None},
    ]
    for f in fresh:
        if f.get("age_h") is None:
            f["age_h"] = _age_h(f["at"])
        # une barre 1d datée d'aujourd'hui est la plus fraîche possible (le Hub la met à jour en séance)
        f["stale"] = bool(f["age_h"] is None or f["age_h"] > (lim + 24 if f.get("daily") else lim) or f.get("empty"))

    # case « données fraîches » : sources du desk périmées ici, et sources critiques du Hub (garde de fraîcheur)
    desk_stale = [f["name"] for f in fresh if f["stale"] and f["name"] in DESK_FRESH_CRITICAL]
    hub_stale = [f"{i['label']} (Hub)" for i in freshness.critical_stale()]
    stale_now = sorted(set(desk_stale + hub_stale))
    for t in theses_out:
        add_freshness(t["checklist"], stale_now)
    errors = {k: _short(v.get("error")) for k, v in (("theses", th), ("events", ev), ("consensus", co), ("alerts", al),
                                             ("retail", rt), ("seasonality", se), ("research", rs), ("news", rl)) if v.get("ok") is False}
    if ef is None:
        errors["edge_finder"] = _short(ef_meta.get("error") or ef_meta.get("status"))
    return {
        "ok": True, "read_at": time.time(), "plan": {k: v for k, v in plan.items() if not k.startswith("_")},
        "plan_error": plan.get("_error"), "plan_mtime": plan.get("_mtime"), "account": acct,
        "regime": (ef or {}).get("global_meta", {}).get("regime") if ef else None,
        "consensus": co if co.get("ok") else None, "candidates": [ef_row(x) for x in cands[:8]],
        "n_candidates": len(cands), "theses": theses_out, "positions": positions,
        "alerts": al.get("alerts") if al.get("ok") else [],
        "agenda": upcoming(evs, focus or sorted(evs), EVENTS_WINDOW_H), "focus": focus,
        "publications": pubs, "news": news,
        "journal": closed[:50], "stats": journal_stats(closed),
        "theses_kpis": (th.get("kpis") or {}).get("track_record"),
        "freshness": fresh, "stale_blocking": stale_now, "errors": errors,
    }


def close_values(t: dict, exit_price: float, r_override: float | None = None) -> dict:
    """R (sur le stop initial) et P&L en € (R × risque engagé) d'une clôture."""
    r = r_override if r_override is not None else r_of(t["direction"], t["entry"], t["stop_initial"], exit_price)
    pnl = round(r * t["risk_eur"], 2) if r is not None and t.get("risk_eur") is not None else None
    return {"r_result": r, "pnl_eur": pnl}
