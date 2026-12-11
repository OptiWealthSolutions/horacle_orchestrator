"""Veille temps réel : fil d'annonces (squawk) et calendrier économique.

Trois sources, toutes en lecture :

- **Squawk** : l'aperçu web public des canaux Telegram FinancialJuice et Walter Bloomberg (`t.me/s/<canal>`), relu
  toutes les 20 s. C'est la voie que le Hub utilise déjà (`src/news/scraper.py`) ; elle est relue ici sans passer par
  le cache de 10 min du Hub pour descendre sous la minute.
- **Flux du Hub** (`/api/news/feed`) : 48 sources RSS dédoublonnées et notées par le Hub, reprises telles quelles.
- **Calendrier** : le calendrier économique public de TradingView (publié, consensus, précédent), relu toutes les
  60 s. Le chiffre publié y apparaît dans la minute qui suit la publication.

Les alertes sont une règle de mots-clés (défaut `ALERT_TERMS`, réglable dans Réglages › Alertes) : elles signalent,
elles ne notent pas. Une donnée
publiée sur le squawk (« ACTUAL x (FORECAST y, PREVIOUS z) ») est reprise telle quelle ; l'écart au consensus est
une soustraction, rien de plus.
"""

from __future__ import annotations

import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from .. import httpclient as httpx
from ..registry import DATA_DIR
from . import cached, hub, safe

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"
SQUAWK_CHANNELS = {"financialjuice": "FinancialJuice", "Walter_Bloomberg": "Walter Bloomberg"}
CAL_URL = "https://economic-calendar.tradingview.com/events"
CAL_COUNTRIES = ["US", "EU", "DE", "FR", "IT", "GB", "JP", "CA", "AU", "NZ", "CH", "CN"]
CAL_IMPORTANCE = {-1: "faible", 0: "moyen", 1: "fort"}
TIMEOUT = 8.0

# Règle fermée : (étiquette, motif). Un titre qui en contient un est une alerte. Ordre = priorité d'affichage.
ALERT_TERMS: list[tuple[str, str]] = [
    ("banque centrale", r"\b(FED|FOMC|POWELL|ECB|BCE|LAGARDE|BOE|BAILEY|BOJ|UEDA|SNB|RBA|BOC|RBNZ|PBOC)\b"),
    ("décision de taux", r"RATE DECISION|RATE CUT|RATE HIKE|HIKES? RATES?|CUTS? RATES?|HOLDS? RATES?|BASIS POINTS?"),
    ("intervention", r"INTERVEN|JAWBON|MOF\b|KATO\b|MIMURA"),
    ("géopolitique", r"MISSILE|STRIKE[SD]?\b|CEASEFIRE|INVASION|NUCLEAR|HORMUZ|SANCTION|ATTACK|WAR\b"),
    ("commerce", r"TARIFF|TRADE DEAL|EXPORT CONTROL|EMBARGO"),
    ("crédit", r"DOWNGRADE|DEFAULT|BANKRUPT|CHAPTER 11|LIQUIDITY|BAILOUT|MARGIN CALL"),
    ("urgence", r"BREAKING|EMERGENCY|HALT(ED)?\b|FLASH CRASH|CIRCUIT BREAKER"),
]
# Règles réglables (Réglages › Alertes) : `data/alert_rules.json` remplace la liste ci-dessus, qui reste le défaut.
RULES_PATH = DATA_DIR / "alert_rules.json"
SOURCES = {"squawk": "Squawk (FinancialJuice, Walter Bloomberg)", "presse": "Presse du Hub",
           "donnees": "Données publiées à fort impact (calendrier)",
           "cot": "COT : bascule net vendeur ↔ net acheteur (Hub)"}
MAX_RULES, MAX_PATTERN = 40, 300
_RULES_CACHE: dict = {"mtime": None, "rules": None, "rx": None, "sources": None}


def _default_rules() -> list[dict]:
    return [{"label": lab, "pattern": rx, "on": True} for lab, rx in ALERT_TERMS]


def load_rules() -> dict:
    """Règles et sources d'alerte en vigueur (fichier s'il existe et se lit, sinon le défaut)."""
    try:
        mt = RULES_PATH.stat().st_mtime
    except OSError:
        mt = None
    if _RULES_CACHE["rules"] is None or _RULES_CACHE["mtime"] != mt:
        rules, sources = _default_rules(), dict.fromkeys(SOURCES, True)
        if mt is not None:
            try:
                d = json.loads(RULES_PATH.read_text(encoding="utf-8"))
                rules = check_rules(d.get("rules"))
                sources.update({k: bool(v) for k, v in (d.get("sources") or {}).items() if k in SOURCES})
            except (OSError, ValueError):
                pass  # fichier illisible ou règle refusée : le défaut s'applique
        _RULES_CACHE.update(mtime=mt, rules=rules, sources=sources,
                            rx=[(r["label"], re.compile(r["pattern"], re.IGNORECASE)) for r in rules if r["on"]])
    return {"rules": _RULES_CACHE["rules"], "sources": _RULES_CACHE["sources"], "custom": mt is not None,
            "source_labels": SOURCES}


def check_rules(rows) -> list[dict]:
    """Valide une liste de règles {label, pattern, on}. Lève ValueError avec le motif du refus."""
    if not isinstance(rows, list) or not 0 < len(rows) <= MAX_RULES:
        raise ValueError(f"liste de 1 à {MAX_RULES} règles attendue")
    out = []
    for i, r in enumerate(rows, 1):
        if not isinstance(r, dict):
            raise ValueError(f"règle {i} : objet attendu")  # noqa: TRY004 - les appelants attendent ValueError
        label = str(r.get("label") or "").strip()[:40]
        pat = str(r.get("pattern") or "").strip()
        if not label or not pat:
            raise ValueError(f"règle {i} : étiquette et motif obligatoires")
        if len(pat) > MAX_PATTERN:
            raise ValueError(f"règle {i} : motif de {MAX_PATTERN} caractères au plus")
        try:
            re.compile(pat, re.IGNORECASE)
        except re.error as e:
            raise ValueError(f"règle {i} ({label}) : motif invalide ({e})") from None
        out.append({"label": label, "pattern": pat, "on": r.get("on", True) is not False})
    return out


def save_rules(rules=None, sources=None, reset: bool = False) -> dict:
    if reset:
        RULES_PATH.unlink(missing_ok=True)
        return {"ok": True, **load_rules()}
    cur = load_rules()
    new_rules = check_rules(rules) if rules is not None else cur["rules"]
    new_src = {**cur["sources"], **{k: bool(v) for k, v in (sources or {}).items() if k in SOURCES}}
    RULES_PATH.parent.mkdir(parents=True, exist_ok=True)
    RULES_PATH.write_text(json.dumps({"rules": new_rules, "sources": new_src}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"ok": True, **load_rules()}
_DATA_RX = re.compile(r"ACTUAL\s+([-+]?[\d.,]+)\s*([%KMB]?)\s*\(\s*FORECAST\s+([-+]?[\d.,]+|-)\s*[%KMB]?\s*,\s*PREVIOUS\s+([-+]?[\d.,]+|-)", re.IGNORECASE)


def _num(s: str | None) -> float | None:
    if s is None or s.strip() in ("", "-"):
        return None
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def tag(title: str) -> dict:
    """Étiquettes d'alerte et donnée publiée lue dans un titre. Pur : testable sans réseau."""
    load_rules()
    tags = [lab for lab, rx in _RULES_CACHE["rx"] if rx.search(title or "")]
    out: dict = {"tags": tags, "alert": bool(tags), "data": None}
    m = _DATA_RX.search(title or "")
    if m:
        actual, forecast, previous = _num(m.group(1)), _num(m.group(3)), _num(m.group(4))
        out["data"] = {"actual": actual, "forecast": forecast, "previous": previous, "unit": m.group(2) or "",
                       "surprise": None if actual is None or forecast is None else round(actual - forecast, 6)}
    return out


def parse_telegram(page: str, channel: str) -> list[dict]:
    """Messages de l'aperçu public `t.me/s/<canal>` (20 derniers). Pur : testable sur une page enregistrée."""
    out = []
    label = SQUAWK_CHANNELS.get(channel, channel)
    for block in re.split(r'<div class="tgme_widget_message_wrap', page)[1:]:
        pid = re.search(r'data-post="([^"]+)"', block)
        txt = re.search(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', block, re.DOTALL)
        tm = re.search(r'<time[^>]*datetime="([^"]+)"', block)
        if not (pid and txt):
            continue
        title = html.unescape(re.sub(r"<br\s*/?>", " ", txt.group(1)))
        title = re.sub(r"<[^>]+>", " ", title)
        title = re.sub(r"\s+", " ", title).strip().lstrip("🚨🔴⚠️").strip()
        title = re.sub(r"\s*\|\s*FJ\s*$", "", title)
        if len(title) < 8:
            continue
        try:
            ts = datetime.fromisoformat(tm.group(1)).timestamp() if tm else None
        except ValueError:
            ts = None
        out.append({"id": f"tg:{pid.group(1)}", "ts": ts, "source": label, "domain": "squawk", "tier": 2,
                    "kind": "squawk", "title": title, "url": f"https://t.me/{pid.group(1)}", **tag(title)})
    return out


@cached(ttl=20, swr=20)
@safe
def squawk() -> dict:
    def one(ch: str):
        try:
            r = httpx.get(f"https://t.me/s/{ch}", headers={"User-Agent": UA}, timeout=TIMEOUT, follow_redirects=True)
            r.raise_for_status()
            return ch, parse_telegram(r.text, ch), None
        except Exception as e:
            return ch, [], f"{type(e).__name__}: {e}"

    with ThreadPoolExecutor(max_workers=len(SQUAWK_CHANNELS)) as ex:
        res = list(ex.map(one, SQUAWK_CHANNELS))
    items = [x for _, its, _ in res for x in its]
    errors = {SQUAWK_CHANNELS[ch]: err for ch, _, err in res if err}
    if not items and errors:
        return {"ok": False, "error": " · ".join(f"{k} : {v}" for k, v in errors.items())}
    items.sort(key=lambda x: x["ts"] or 0, reverse=True)
    return {"ok": True, "items": items, "errors": errors, "read_at": time.time()}


@cached(ttl=120, swr=300)
@safe
def hub_feed() -> dict:
    d = hub._get("/api/news/feed", top_n=200, max_age_hours=24)
    if not isinstance(d, dict):
        return {"ok": False, "error": "réponse inattendue du Hub"}
    items = []
    for x in d.get("items") or []:
        if str(x.get("source", "")).startswith("telegram:"):
            continue  # déjà relu en direct par squawk()
        try:
            ts = datetime.fromisoformat(x["published"]).timestamp() if x.get("published") else None
        except ValueError:
            ts = None
        title = x.get("title") or ""
        items.append({"id": f"hub:{x.get('url_canon') or x.get('url') or title}", "ts": ts, "source": x.get("source"),
                      "domain": x.get("domain"), "tier": x.get("tier"), "kind": "news", "title": title,
                      "summary": x.get("summary") or "", "url": x.get("url"), "n_sources": x.get("n_sources"),
                      "score": x.get("score"), **tag(title)})
    return {"ok": True, "status": d.get("status"), "asof": d.get("asof"), "n_unique": d.get("n_unique"),
            "items": items, "read_at": time.time()}


def feed(limit: int = 120, refresh: bool = False) -> dict:
    """Squawk et flux du Hub fusionnés, du plus récent au plus ancien ; chaque source dit son état."""
    sq, hf = squawk(refresh=refresh), hub_feed(refresh=refresh)
    seen, items = set(), []
    for x in (sq.get("items") or []) + (hf.get("items") or []):
        x = {**x, **tag(x.get("title") or "")}  # règles relues à chaque lecture : une modification vaut tout de suite
        k = re.sub(r"\W+", "", (x.get("title") or "").lower())[:90]
        if k in seen:
            continue
        seen.add(k)
        items.append(x)
    items.sort(key=lambda x: x.get("ts") or 0, reverse=True)
    items = items[: max(1, min(limit, 400))]
    return {"ok": bool(sq.get("ok") or hf.get("ok")), "items": items, "n_alerts": sum(1 for x in items if x["alert"]),
            "sources": {"squawk": {"ok": sq.get("ok", False), "error": sq.get("error"), "errors": sq.get("errors"),
                                   "read_at": sq.get("read_at"), "every_s": 20},
                        "hub": {"ok": hf.get("ok", False), "error": hf.get("error"), "status": hf.get("status"),
                                "asof": hf.get("asof"), "n_unique": hf.get("n_unique"), "every_s": 120}},
            "alert_terms": [r["label"] for r in load_rules()["rules"] if r["on"]], "read_at": time.time()}


def _cal_row(x: dict, now: float) -> dict:
    try:
        ts = datetime.fromisoformat(str(x.get("date")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        ts = None
    a, f = x.get("actual"), x.get("forecast")
    return {"id": x.get("id"), "ts": ts, "country": x.get("country"), "ccy": x.get("currency"),
            "title": x.get("title"), "period": x.get("period"), "importance": x.get("importance"),
            "importance_label": CAL_IMPORTANCE.get(x.get("importance"), "—"), "actual": a, "forecast": f,
            "previous": x.get("previous"), "unit": x.get("unit") or "", "scale": x.get("scale") or "",
            "released": a is not None, "surprise": None if a is None or f is None else round(a - f, 6),
            "in_hours": None if ts is None else round((ts - now) / 3600, 2)}


@cached(ttl=60, swr=60)
@safe
def calendar(days_back: int = 1, days_ahead: int = 7) -> dict:
    now = datetime.now(UTC)
    start = (now - timedelta(days=days_back)).replace(hour=0, minute=0, second=0, microsecond=0)
    end = now + timedelta(days=days_ahead)
    r = httpx.get(CAL_URL, timeout=TIMEOUT, headers={"Origin": "https://www.tradingview.com", "User-Agent": UA},
                  params={"from": start.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "to": end.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                          "countries": ",".join(CAL_COUNTRIES)})
    r.raise_for_status()
    d = r.json()
    rows = d.get("result") if isinstance(d, dict) else d
    if not isinstance(rows, list):
        return {"ok": False, "error": "réponse inattendue du calendrier"}
    t = time.time()
    events = sorted((_cal_row(x, t) for x in rows), key=lambda e: (e["ts"] or 0, -(e["importance"] or 0)))
    nxt = next((e for e in events if e["importance"] == 1 and not e["released"] and (e["in_hours"] or 0) > -0.25), None)
    return {"ok": True, "events": events, "next_high": nxt, "countries": CAL_COUNTRIES,
            "source": "calendrier économique public de TradingView", "read_at": t}
