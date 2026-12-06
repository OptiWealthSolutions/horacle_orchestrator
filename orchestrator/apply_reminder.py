"""Rappel quotidien ApplyTracker : objectif 2-3 candidatures/jour + ciblage réaliste Europe.

Fonctionnement :
- Le matin (09 h 00 par défaut) : sélectionne 3 postes accessibles et ciblés en
  Europe (Paris, Monaco, Genève, Luxembourg, Londres) depuis `/api/offers`, en
  excluant le bruit bancaire retail/back-office (conseiller clientèle, audit, ESG,
  compliance, alternance, CDI), les programmes US/ultra-sélectifs hors d'atteinte,
  les dates hors-fenêtre (janvier/février 2027, fin d'études) et les doublons.
- En fin d'après-midi (18 h 00 par défaut) : rappel uniquement si `< daily_target`.
- Mémorise les `offer_id` déjà proposés pendant 7 jours dans `data/apply_reminder.json`.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
import threading
from datetime import datetime, timedelta

from . import httpclient as httpx
from . import store, vps_positions
from .bridges import applytracker, cached
from .registry import DATA_DIR

log = logging.getLogger("orchestrator.apply_reminder")

STATE_PATH = DATA_DIR / "apply_reminder.json"
EVERY_S = 300
REPEAT_COOLDOWN_DAYS = 7
SUGGESTION_COOLDOWN_DAYS = 14

NON_EUROPE_LOCS = (
    "new york", "chicago", "san francisco", "boston", "austin", "miami",
    "united states", "usa", ", ny", ", il", ", ca", ", tx", "hong kong",
    "singapore", "tokyo", "toronto", "canada",
)
EXCLUDED_TITLE_KW = (
    "clientèle", "clientele", "conseiller", "agence", "accueil",
    "audit", "contrôleur", "controleur", "contrôle de gestion", "controle de gestion",
    "comptab", "compliance", "conformité", "conformite", "ressources humaines",
    "juridique", "environnement", "marketing",
    "communication", "forêts", "forets", "administration & finance",
    "alternance", "apprentissage", "apprentice", "graduate",
    "targetjobs", "2027 | emea", "fin d'études", "fin detudes",
    "janvier 2027", "février 2027", "fevrier 2027", "mars 2027",
    "sponsor coverage", "restructuring", "actuariat",
    "sw & hw", "tech asset", "it asset", "hardware", "software",
    "radar", "parts trading", "settlement", "product owner",
    "reconciliation", "réconciliation", "middle-office", "middle office",
    "reporting réglementaire", "risque de crédit", "credit risk",
)
EXCLUDED_WORD_RE = re.compile(r"\b(pmo|rse|esg|cdi|cdd|moa|rh|vie|tax|legal|m&a)\b", re.IGNORECASE)
EXCLUDED_COMPANIES = ("jll", "kering", "thales", "euroapi", "klm", "cnp assurances", "axa")
EARLY_START_KW = (
    "janvier 2027", "février 2027", "fevrier 2027", "mars 2027", "avril 2027",
    "january 2027", "february 2027", "march 2027", "april 2027",
    "jan 2027", "feb 2027", "mar 2027", "apr 2027",
    "01/2027", "02/2027", "03/2027", "04/2027", "q1 2027", "spring 2027",
    "dès janvier", "dès février", "dès mars", "dès avril",
    "à partir de janvier", "à partir de février", "à partir de mars", "à partir d'avril",
    "janvier ou février", "immédiat", "asap", "dès que possible",
)
TARGET_START_KW = ("mai 2027", "juin 2027", "may 2027", "june 2027", "summer 2027")
CORE_FINANCE_KW = (
    # Wealth & Private Banking
    "wealth", "banque privée", "private bank", "gérant d'actifs", "gerant d'actifs",
    "salle des marchés", "salle des marches", "gestion d'actifs", "gestion d’actifs",
    "assistant(e) de gestion", "assistant de gestion", "gestion de fortune",
    "gestion sous mandat",
    # Asset & Portfolio Management
    "asset management", "portfolio manager", "portfolio management",
    "gérant de portefeuille", "gerant de portefeuille", "gestion actions",
    "fixed income", "multi-asset", "fund analyst", "investment specialist",
    "analyste investissements", "marchés financiers", "marches financiers",
    "analyste risques investissement",
    # Trading & Algorithmic Trading
    "assistant trader", "sales trader", "trading", "algo", "systematic",
    "market making", "négociateur", "negociateur", "derivatives", "dérivés",
    "fx/ird", "rates", "commodit",
    # Macro Research & Macro
    "macro", "research analyst", "market analysis", "market intelligence",
    "strategist", "stratégiste", "economist", "économiste", "global markets",
)
TARGET_PILLARS_BOOST = (
    "wealth", "private bank", "banque privée", "gérant", "gerant",
    "assistant(e) de gestion", "assistant de gestion",
    "asset management", "portfolio", "gestion actions", "multi-asset",
    "trading", "trader", "algo", "systematic", "market making",
    "macro", "research", "market analysis", "salle des marchés", "négociateur",
)
ULTRA_SELECTIVE_BB = (
    "point72", "citadel", "jane street", "two sigma", "de shaw",
    "millennium", "jpmorgan", "goldman sachs", "morgan stanley",
    "lazard investment banking",
)
LOWER_PRIORITY_KW = ()

DEFAULT_CFG = {
    "enabled": True,
    "daily_target": 2,
    "offers_per_day": 3,
    "spontaneous_per_day": 2,
    "morning_hour": 9,
    "morning_minute": 0,
    "evening_hour": 18,
    "evening_minute": 0,
    "prefer_no_login": True,
    "realistic_filter": True,
    "last_morning_date": "",
    "last_evening_date": "",
    "recent_offer_ids": {},
    "recent_suggestion_ids": {},
}

_lock = threading.Lock()


def _load_state() -> dict:
    st = {**DEFAULT_CFG, "recent_offer_ids": {}, "recent_suggestion_ids": {}}
    if STATE_PATH.exists():
        try:
            raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k in DEFAULT_CFG:
                    if k in raw and raw[k] is not None:
                        st[k] = raw[k]
                if not isinstance(st.get("recent_offer_ids"), dict):
                    st["recent_offer_ids"] = {}
                if not isinstance(st.get("recent_suggestion_ids"), dict):
                    st["recent_suggestion_ids"] = {}
        except (OSError, ValueError) as e:
            log.warning("lecture apply_reminder.json impossible : %s", e)
    return st


def _save_state(st: dict) -> dict:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_PATH)
    return st


def get_config() -> dict:
    with _lock:
        st = _load_state()
    return {
        "enabled": bool(st["enabled"]),
        "daily_target": int(st["daily_target"]),
        "offers_per_day": int(st["offers_per_day"]),
        "spontaneous_per_day": int(st.get("spontaneous_per_day", 2)),
        "morning_hour": int(st["morning_hour"]),
        "morning_minute": int(st["morning_minute"]),
        "evening_hour": int(st["evening_hour"]),
        "evening_minute": int(st["evening_minute"]),
        "prefer_no_login": bool(st["prefer_no_login"]),
        "realistic_filter": bool(st.get("realistic_filter", True)),
        "last_morning_date": st.get("last_morning_date") or "",
        "last_evening_date": st.get("last_evening_date") or "",
    }


def save_config(patch: dict) -> dict:
    with _lock:
        st = _load_state()
        for k in ("enabled", "prefer_no_login", "realistic_filter"):
            if k in patch:
                st[k] = bool(patch[k])
        for k, lo, hi in (
            ("daily_target", 1, 10),
            ("offers_per_day", 1, 10),
            ("spontaneous_per_day", 0, 10),
            ("morning_hour", 0, 23),
            ("morning_minute", 0, 59),
            ("evening_hour", 0, 23),
            ("evening_minute", 0, 59),
        ):
            if k in patch and patch[k] is not None:
                st[k] = max(lo, min(int(patch[k]), hi))
        _save_state(st)
    return get_config()


def _notify_macos(title: str, text: str) -> None:
    if sys.platform != "darwin":
        return
    clean = lambda s: str(s).replace("\\", " ").replace('"', "'")[:180]
    script = f'display notification "{clean(text)}" with title "{clean(title)}" sound name "Glass"'
    try:
        subprocess.run(["osascript", "-e", script], timeout=5, check=False, capture_output=True)
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("notification macOS impossible : %s", e)


def _prune_recent(recent: dict[str, str], today: datetime, days: int = REPEAT_COOLDOWN_DAYS) -> dict[str, str]:
    cutoff = (today - timedelta(days=days)).date().isoformat()
    return {str(k): v for k, v in recent.items() if isinstance(v, str) and v >= cutoff}


@cached(60, swr=900)
def _get_list(path: str, limit: int | None = None) -> list:
    """GET d'une liste de l'Apply Tracker, en cache court (le plan, PolyGlot et l'aperçu la relisent à chaque
    affichage ; `/api/offers` coûte ~170 ms côté Apply). Une erreur lève : elle n'est jamais mise en cache."""
    params = {"limit": limit} if limit else None
    r = httpx.get(f"{applytracker.BASE}{path}", params=params, timeout=applytracker.TIMEOUT)
    r.raise_for_status()
    rows = r.json()
    return rows if isinstance(rows, list) else []


def _fetch_suggestions() -> list[dict]:
    """Récupère les entreprises/boutiques pour candidatures spontanées (`/api/suggestions`)."""
    try:
        return _get_list("/api/suggestions")
    except Exception:
        return []


def _pick_spontaneous(suggestions: list[dict], apps: list[dict], recent_sug: dict[str, str], limit: int) -> list[dict]:
    if limit <= 0 or not suggestions:
        return []
    applied_companies = {re.sub(r"\W+", "", (a.get("company") or "").lower()) for a in apps if a.get("company")}
    ultra_quant = ("xtx_markets", "hudson_river_trading", "quadrature_capital", "g_research", "rokos_capital", "capula_im", "marshall_wace")
    candidates: list[tuple[int, int, str, dict]] = []

    for s in suggestions:
        sid = str(s.get("id") or "").strip()
        name = str(s.get("name") or "").strip()
        if not sid or not name:
            continue
        if s.get("is_tracked"):
            continue
        if re.sub(r"\W+", "", name.lower()) in applied_companies:
            continue
        email = str(s.get("best_email") or s.get("spontaneous_email") or "").strip()
        loc = str(s.get("location") or "").lower()
        cat = str(s.get("category") or "").lower()

        is_recent = 1 if sid in recent_sug else 0
        # Priorité : 1) email direct dispo, 2) Monaco/Paris/Genève avant Londres/Amsterdam, 3) hors ultra-quant HF
        score = 0
        if email:
            score += 20
        if any(h in loc for h in ("monaco", "paris")):
            score += 10
        elif any(h in loc for h in ("genève", "geneve", "zurich", "luxembourg")):
            score += 6
        if any(k in cat for k in ("wealth", "asset management", "macro", "structur")):
            score += 5
        if sid in ultra_quant:
            score -= 10
        candidates.append((is_recent, -score, name.lower(), {
            "id": sid,
            "name": name,
            "category": s.get("category") or "",
            "location": s.get("location") or "",
            "target_role": s.get("target_role") or "",
            "email": email,
            "url": s.get("careers_url") or s.get("website_url") or "",
            "angle": s.get("leo_fit_angle") or "",
        }))

    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    return [c[3] for c in candidates[:limit]]


def _fetch_all_offers() -> list[dict]:
    """Récupère le catalogue complet depuis `/api/offers` (normalisé comme `_offer`)."""
    try:
        rows = _get_list("/api/offers", 500)
        out = []
        for o in rows:
            if o.get("is_dismissed") or o.get("is_applied"):
                continue
            plat = str(o.get("ats_platform") or "").lower()
            out.append({
                "id": o.get("id"),
                "title": o.get("title"),
                "company": o.get("company"),
                "desk": o.get("desk"),
                "location": o.get("location"),
                "contract": o.get("contract_type"),
                "start": o.get("start_date"),
                "url": o.get("url"),
                "source": o.get("source"),
                "posted": o.get("date_posted"),
                "description": (o.get("description") or "")[:600],
                "score": o.get("qwen_score"),
                "fresh": "",
                "platform": plat,
                "login": plat in {"linkedin", "workday", "taleo", "icims"},
                "reasons": [],
            })
        return out
    except Exception:
        return []


def _is_offer_eligible(o: dict) -> bool:
    t = (o.get("title") or "").lower()
    c = (o.get("company") or "").lower()
    loc = (o.get("location") or "").lower()
    sd = (o.get("start") or "").lower()
    desc = (o.get("description") or "").lower()
    if not t or not c:
        return False
    if any(ex in c for ex in EXCLUDED_COMPANIES):
        return False
    if any(x in loc for x in NON_EUROPE_LOCS):
        return False
    if any(x in t or x in c for x in EXCLUDED_TITLE_KW):
        return False
    if EXCLUDED_WORD_RE.search(t):
        return False
    # Exclut tout début antérieur à mai/juin 2027 (2025/2026) ou 2028+
    if re.search(r"\b202[0-689]\b", sd) or re.search(r"\b202[0-689]\b", t):
        return False
    blob = f"{sd} {t} {desc}"
    if any(x in blob for x in EARLY_START_KW):
        return False
    return any(k in t for k in CORE_FINANCE_KW)


def _adjusted_score(o: dict, prefer_no_login: bool) -> float:
    t = (o.get("title") or "").lower()
    c = (o.get("company") or "").lower()
    loc = (o.get("location") or "").lower()
    sd = (o.get("start") or "").lower()
    desk = (o.get("desk") or "").lower()
    plat = (o.get("platform") or "").lower()
    score = float(o.get("score") or 0.0)
    if any(b in c or b in t for b in ULTRA_SELECTIVE_BB):
        score -= 12.0
    if any(k in f"{t} {c} {desk}" for k in TARGET_PILLARS_BOOST):
        score += 5.0
    if any(k in f"{sd} {t}" for k in TARGET_START_KW):
        score += 4.0
    if any(p in loc for p in ("paris", "monaco", "marseille", "luxembourg", "genève", "geneve", "zurich")):
        score += 4.0
    if prefer_no_login and not o.get("login"):
        score += 2.0
    if plat in ("direct", "greenhouse", "ashby", "lever", "avature", "talentsoft", "efinancialcareers"):
        score += 1.5
    return score


def build_daily_plan(*, refresh: bool = False, now: datetime | None = None) -> dict:
    """Construit la sélection du jour (3 postes ciblés Europe + relances dues + compteur)."""
    cur_dt = now or datetime.now()
    today_str = cur_dt.date().isoformat()

    ov = applytracker.overview(refresh=refresh)
    if not ov.get("ok"):
        return {
            "ok": False,
            "date": today_str,
            "error": ov.get("error") or "ApplyTracker injoignable (:8002)",
            "config": get_config(),
            "applied_today": 0,
            "due_follow_ups": [],
            "picks": [],
        }

    with _lock:
        st = _load_state()
    recent = _prune_recent(st.get("recent_offer_ids") or {}, cur_dt, REPEAT_COOLDOWN_DAYS)
    recent_sug = _prune_recent(st.get("recent_suggestion_ids") or {}, cur_dt, SUGGESTION_COOLDOWN_DAYS)

    apps = ov.get("applications") or []
    applied_today = sum(1 for a in apps if str(a.get("applied_date") or "").startswith(today_str))
    due_follow_ups = [
        a for a in apps
        if a.get("follow_up_date")
        and str(a["follow_up_date"])[:10] <= today_str
        and a.get("status") in {"applied", "follow_up_needed"}
    ]

    # Catalogue complet si joignable, sinon repli sur top+gems+latest d'overview
    raw_pool = _fetch_all_offers()
    if not raw_pool:
        for bucket in (ov.get("top") or [], ov.get("gems") or [], ov.get("latest") or []):
            raw_pool.extend(bucket)

    prefer_no_login = bool(st.get("prefer_no_login", True))
    realistic = bool(st.get("realistic_filter", True))

    seen_ids: set[int] = set()
    seen_sig: set[tuple[str, str]] = set()
    candidates: list[tuple[int, float, dict]] = []

    for o in raw_pool:
        oid = o.get("id")
        if oid is None or oid in seen_ids:
            continue
        seen_ids.add(oid)
        if realistic and not _is_offer_eligible(o):
            continue
        comp_key = re.sub(r"\W+", "", (o.get("company") or "").lower())
        title_key = re.sub(r"\W+", "", (o.get("title") or "").lower())[:42]
        if (comp_key, title_key) in seen_sig:
            continue
        seen_sig.add((comp_key, title_key))

        is_recent = 1 if str(oid) in recent else 0
        adj = _adjusted_score(o, prefer_no_login)
        candidates.append((is_recent, -adj, o))

    candidates.sort(key=lambda item: (item[0], item[1]))

    limit = int(st.get("offers_per_day") or 3)
    picks: list[dict] = []
    picked_companies: set[str] = set()
    for _, _, o in candidates:
        comp_key = re.sub(r"\W+", "", (o.get("company") or "").lower())
        if comp_key in picked_companies:
            continue
        picked_companies.add(comp_key)
        picks.append(o)
        if len(picks) >= limit:
            break

    # Si moins de `limit` entreprises distinctes, complète sans contrainte d'entreprise
    if len(picks) < limit:
        picked_ids = {p.get("id") for p in picks}
        for _, _, o in candidates:
            if o.get("id") not in picked_ids:
                picks.append(o)
                if len(picks) >= limit:
                    break

    spontaneous_limit = int(st.get("spontaneous_per_day", 2))
    spontaneous_picks = _pick_spontaneous(_fetch_suggestions(), apps, recent_sug, spontaneous_limit)

    return {
        "ok": True,
        "date": today_str,
        "config": get_config(),
        "applied_today": applied_today,
        "daily_target": int(st.get("daily_target") or 2),
        "total_applications": len(apps),
        "total_offers": ov.get("total_offers") or 0,
        "eligible_count": len(candidates),
        "no_login_count": ov.get("no_login") or 0,
        "due_follow_ups": due_follow_ups[:5],
        "picks": picks,
        "spontaneous_picks": spontaneous_picks,
    }


def format_telegram_message(plan: dict, *, kind: str = "morning") -> str:
    if not plan.get("ok"):
        return f"❌ ApplyTracker indisponible : {plan.get('error')}"
    done = int(plan.get("applied_today") or 0)
    target = int(plan.get("daily_target") or 2)
    picks = plan.get("picks") or []
    spont = plan.get("spontaneous_picks") or []
    follow_ups = plan.get("due_follow_ups") or []

    if kind == "evening":
        header = f"⏰ Rappel candidatures ({plan['date']}) : {done}/{target} envoyée(s) aujourd'hui"
    else:
        header = f"🎯 Objectif stage du {plan['date']} : {done}/{target} candidature(s) aujourd'hui"

    lines = [header]
    if follow_ups:
        lines.append(f"\n📩 {len(follow_ups)} relance(s) à faire :")
        for f in follow_ups[:3]:
            lines.append(f"• {f.get('company')} — {f.get('job_title')} (relance prévue {str(f.get('follow_up_date'))[:10]})")

    if picks:
        lines.append(f"\n📌 {len(picks)} offre(s) ciblées Europe :")
        for idx, o in enumerate(picks, 1):
            mode = "⚡ Sans login" if not o.get("login") else (o.get("platform") or "ATS")
            score_s = f"{float(o['score']):.0f}/100" if o.get("score") is not None else "—"
            loc = f" · {o['location']}" if o.get("location") else ""
            lines.append(
                f"{idx}. {o.get('company')} — {o.get('title')}\n"
                f"   {o.get('desk') or 'Finance'}{loc} · {mode} · score {score_s}\n"
                f"   {o.get('url') or 'http://127.0.0.1:8002'}"
            )
    else:
        lines.append("\nAucune nouvelle offre ciblée détectée — lance un sync sur ApplyTracker (:8002).")

    if spont:
        lines.append(f"\n✉️ {len(spont)} candidature(s) spontanée(s) (hors offres publiées) :")
        for idx, s in enumerate(spont, 1):
            contact = f"📧 {s['email']}" if s.get("email") else "Portail/LinkedIn"
            lines.append(
                f"{idx}. {s.get('name')} ({s.get('location') or 'Europe'}) — {s.get('category')}\n"
                f"   Cible : {s.get('target_role') or 'Stage Finance'} · {contact}\n"
                f"   {s.get('url') or 'http://127.0.0.1:8002'}"
            )
    return "\n".join(lines)


def send_now(*, kind: str = "manual", notify_macos: bool = True) -> dict:
    """Envoie immédiatement le rappel du jour sur Telegram (+ macOS) et mémorise les offres proposées."""
    now = datetime.now()
    plan = build_daily_plan(refresh=True, now=now)
    if not plan.get("ok"):
        return {"ok": False, "error": plan.get("error"), "plan": plan}

    msg = format_telegram_message(plan, kind=kind)
    tg_res = vps_positions.send_telegram(msg, force=False)
    if notify_macos:
        picks = plan.get("picks") or []
        summary = ", ".join(f"{p.get('company')}" for p in picks[:3]) or "Voir ApplyTracker"
        _notify_macos(
            f"ApplyTracker · Objectif {plan['applied_today']}/{plan['daily_target']}",
            summary,
        )

    today_str = plan["date"]
    with _lock:
        st = _load_state()
        recent = _prune_recent(st.get("recent_offer_ids") or {}, now, REPEAT_COOLDOWN_DAYS)
        for p in plan.get("picks") or []:
            if p.get("id") is not None:
                recent[str(p["id"])] = today_str
        st["recent_offer_ids"] = recent
        recent_sug = _prune_recent(st.get("recent_suggestion_ids") or {}, now, SUGGESTION_COOLDOWN_DAYS)
        for s in plan.get("spontaneous_picks") or []:
            if s.get("id"):
                recent_sug[str(s["id"])] = today_str
        st["recent_suggestion_ids"] = recent_sug
        if kind == "morning":
            st["last_morning_date"] = today_str
        elif kind == "evening":
            st["last_evening_date"] = today_str
        _save_state(st)

    store.log_event("apply_reminder", kind, bool(tg_res.get("ok") or tg_res.get("skipped")), f"{len(plan.get('picks') or [])} offres · {plan['applied_today']}/{plan['daily_target']}")
    return {"ok": True, "telegram": tg_res, "plan": plan, "message": msg}


def check(notify: bool = True, *, now: datetime | None = None) -> dict:
    """Vérifie si un créneau de rappel quotidien (matin 09h / soir 18h) est dû."""
    cur_dt = now or datetime.now()
    with _lock:
        st = _load_state()
    if not st.get("enabled") or not notify:
        return {"ok": True, "skipped": "disabled"}

    today_str = cur_dt.date().isoformat()
    hhmm = (cur_dt.hour, cur_dt.minute)
    morning_hm = (int(st.get("morning_hour", 9)), int(st.get("morning_minute", 0)))
    evening_hm = (int(st.get("evening_hour", 18)), int(st.get("evening_minute", 0)))

    if hhmm >= morning_hm and st.get("last_morning_date") != today_str:
        return send_now(kind="morning", notify_macos=True)

    if hhmm >= evening_hm and st.get("last_evening_date") != today_str:
        plan = build_daily_plan(refresh=True, now=cur_dt)
        if not plan.get("ok"):
            return {"ok": False, "error": plan.get("error")}
        if plan["applied_today"] >= plan["daily_target"]:
            with _lock:
                st2 = _load_state()
                st2["last_evening_date"] = today_str
                _save_state(st2)
            return {"ok": True, "skipped": "target_reached", "applied_today": plan["applied_today"]}
        return send_now(kind="evening", notify_macos=True)

    return {"ok": True, "skipped": "not_due"}
