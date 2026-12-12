"""World Monitor : la carte du monde de l'orchestrateur (page /monitor, nouvel onglet).

Par pays : données macro et publications (calendrier TradingView du Hub, `/api/intel/macro`), indice de surprise de
la zone monétaire, Tendance de sa paire, trois articles les plus proches (news du Hub, embeddings) et ses échanges
commerciaux (UN Comtrade, aperçu public : exportations et importations par partenaire, dernière année publiée).
Stocks (couche « Réserves » et volet) : masse monétaire, réserves de change, or, pétrole, gaz et mines par pays, lus
dans la vue Liquidité du Hub (`/api/intel/liq/countries`).
Carte de chaleur : sujets repris par les médias (news du Hub) et publications fortes des 72 h, par pays.

Rien n'est recalculé : les chiffres sont ceux des sources ; ici seulement le filtrage par pays, le tri et le top N.
Comtrade est mis en cache sur disque (data/world/), une année publiée ne change plus.
"""
from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime, timedelta

from .. import httpclient as httpx
from ..registry import DATA_DIR
from . import cached, hub, safe

COMTRADE = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
CACHE = DATA_DIR / "world"
EURO = {"FR", "DE", "IT", "ES", "NL", "BE", "AT", "IE", "PT", "FI", "GR"}
# iso numérique (world-atlas) → iso2, nom, devise ; code Comtrade quand il diffère de l'iso numérique
COUNTRIES = {
    840: ("US", "États-Unis", "USD"), 124: ("CA", "Canada", "CAD"), 484: ("MX", "Mexique", "MXN"), 76: ("BR", "Brésil", "BRL"),
    32: ("AR", "Argentine", "ARS"), 152: ("CL", "Chili", "CLP"), 826: ("GB", "Royaume-Uni", "GBP"), 372: ("IE", "Irlande", "EUR"),
    250: ("FR", "France", "EUR"), 276: ("DE", "Allemagne", "EUR"), 380: ("IT", "Italie", "EUR"), 724: ("ES", "Espagne", "EUR"),
    620: ("PT", "Portugal", "EUR"), 528: ("NL", "Pays-Bas", "EUR"), 56: ("BE", "Belgique", "EUR"), 40: ("AT", "Autriche", "EUR"),
    246: ("FI", "Finlande", "EUR"), 300: ("GR", "Grèce", "EUR"), 756: ("CH", "Suisse", "CHF"), 578: ("NO", "Norvège", "NOK"),
    752: ("SE", "Suède", "SEK"), 208: ("DK", "Danemark", "DKK"), 616: ("PL", "Pologne", "PLN"), 203: ("CZ", "Tchéquie", "CZK"),
    348: ("HU", "Hongrie", "HUF"), 792: ("TR", "Turquie", "TRY"), 643: ("RU", "Russie", "RUB"), 804: ("UA", "Ukraine", "UAH"),
    682: ("SA", "Arabie saoudite", "SAR"), 784: ("AE", "Émirats arabes unis", "AED"), 376: ("IL", "Israël", "ILS"),
    818: ("EG", "Égypte", "EGP"), 710: ("ZA", "Afrique du Sud", "ZAR"), 566: ("NG", "Nigeria", "NGN"), 356: ("IN", "Inde", "INR"),
    156: ("CN", "Chine", "CNY"), 344: ("HK", "Hong Kong", "HKD"), 158: ("TW", "Taïwan", "TWD"), 392: ("JP", "Japon", "JPY"),
    410: ("KR", "Corée du Sud", "KRW"), 702: ("SG", "Singapour", "SGD"), 360: ("ID", "Indonésie", "IDR"),
    458: ("MY", "Malaisie", "MYR"), 764: ("TH", "Thaïlande", "THB"), 704: ("VN", "Viêt Nam", "VND"), 608: ("PH", "Philippines", "PHP"),
    36: ("AU", "Australie", "AUD"), 554: ("NZ", "Nouvelle-Zélande", "NZD"), 634: ("QA", "Qatar", "QAR"), 364: ("IR", "Iran", "IRR"),
    398: ("KZ", "Kazakhstan", "KZT"), 368: ("IQ", "Irak", "IQD"), 862: ("VE", "Venezuela", "VES"), 170: ("CO", "Colombie", "COP"),
    604: ("PE", "Pérou", "PEN"), 12: ("DZ", "Algérie", "DZD"), 504: ("MA", "Maroc", "MAD"), 586: ("PK", "Pakistan", "PKR"),
    414: ("KW", "Koweït", "KWD"), 512: ("OM", "Oman", "OMR"), 434: ("LY", "Libye", "LYD"), 24: ("AO", "Angola", "AOA"),
    642: ("RO", "Roumanie", "RON"), 218: ("EC", "Équateur", "USD"), 328: ("GY", "Guyana", "GYD"), 31: ("AZ", "Azerbaïdjan", "AZN"),
    860: ("UZ", "Ouzbékistan", "UZS"), 288: ("GH", "Ghana", "GHS"), 404: ("KE", "Kenya", "KES"), 180: ("CD", "RD Congo", "CDF"),
    894: ("ZM", "Zambie", "ZMW"), 50: ("BD", "Bangladesh", "BDT"),
}
TO_CMT = {840: 842, 250: 251, 356: 699, 756: 757, 578: 579}
FROM_CMT = {v: k for k, v in TO_CMT.items()} | {490: 158}
BY_ISO2 = {v[0]: k for k, v in COUNTRIES.items()}
# lignes de calendrier sans portée macro (adjudications, comptages) : retirées du volet
NOISE = re.compile(r"auction|rig count|bill|bond yield|mortgage rate", re.IGNORECASE)
PAIR = {"EUR": "EURUSD", "GBP": "GBPUSD", "JPY": "USDJPY", "CHF": "USDCHF", "AUD": "AUDUSD", "CAD": "USDCAD",
        "NZD": "NZDUSD", "USD": "EURUSD", "CNY": "USDCNH", "MXN": "USDMXN", "ZAR": "USDZAR"}
TOPIC_EN = {"US": "United States economy Fed", "CN": "China economy PBOC", "JP": "Japan economy Bank of Japan",
            "GB": "UK economy Bank of England", "DE": "Germany economy", "FR": "France economy", "IT": "Italy economy",
            "EU": "eurozone ECB", "CA": "Canada economy Bank of Canada", "AU": "Australia economy RBA",
            "NZ": "New Zealand economy RBNZ", "CH": "Switzerland SNB franc", "IN": "India economy RBI",
            "RU": "Russia", "UA": "Ukraine war", "SA": "Saudi Arabia oil OPEC", "AE": "United Arab Emirates",
            "IR": "Iran", "IL": "Israel", "TR": "Turkey lira", "BR": "Brazil economy", "MX": "Mexico peso", "KR": "South Korea",
            "TW": "Taiwan", "ZA": "South Africa rand"}


def _name(iso: int) -> str | None:
    return (COUNTRIES.get(iso) or (None, None))[1]


def _iso_of(code: str | None) -> list[int]:
    """Pays d'un code du calendrier (iso2, ou EU pour toute la zone euro)."""
    if not code:
        return []
    if code == "EU":
        return [BY_ISO2[c] for c in EURO]
    return [BY_ISO2[code]] if code in BY_ISO2 else []


def _isos_of_ccy(ccy: str | None) -> list[int]:
    return [k for k, v in COUNTRIES.items() if v[2] == ccy]


# ── échanges commerciaux (UN Comtrade) ──────────────────────────────────────────────────────────────────────────
def _comtrade(reporter: int, flow: str, year: int) -> list[dict] | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"comtrade_{reporter}_{flow}_{year}.json"
    if f.exists():
        return json.loads(f.read_text())
    params = {"reporterCode": reporter, "period": year, "flowCode": flow, "cmdCode": "TOTAL", "partnerCode": ""}
    for wait in (0, 2, 5):  # l'aperçu public limite le débit (429) : on espace les appels
        time.sleep(wait)
        r = httpx.get(COMTRADE, params=params, timeout=30)
        if r.status_code != 429:
            break
    r.raise_for_status()
    rows = [x for x in (r.json().get("data") or []) if x.get("partnerCode") and x.get("primaryValue")]
    if rows:  # une année vide (pas encore publiée) n'est pas mise en cache
        f.write_text(json.dumps([{"p": x["partnerCode"], "v": x["primaryValue"]} for x in rows]))
        return json.loads(f.read_text())
    return None


@safe
@cached(86400, swr=86400)
def trade(iso: int, top: int = 8) -> dict:
    rep = TO_CMT.get(iso, iso)
    this = datetime.now(UTC).year
    for year in (this - 1, this - 2, this - 3):
        x = _comtrade(rep, "X", year)
        if x:
            m = _comtrade(rep, "M", year) or []
            break
    else:
        return {"ok": False, "error": "Comtrade : aucune année publiée pour ce pays"}

    def top_n(rows):
        tot = sum(r["v"] for r in rows) or 1
        out = sorted(rows, key=lambda r: -r["v"])[:top]
        return [{"iso": FROM_CMT.get(r["p"], r["p"]), "name": _name(FROM_CMT.get(r["p"], r["p"])),
                 "usd": r["v"], "share": round(100 * r["v"] / tot, 1)} for r in out], tot

    ex, ex_tot = top_n(x)
    im, im_tot = top_n(m)
    return {"ok": True, "year": year, "exports": ex, "imports": im, "exports_total": ex_tot, "imports_total": im_tot,
            "source": f"UN Comtrade (aperçu public), {year}, biens, valeurs en dollars US déclarées par le pays"}


# ── chaleur : sujets repris et publications fortes, par pays ────────────────────────────────────────────────────
@safe
@cached(300, swr=900)
def heat() -> dict:
    news = hub.intel("news", hours=24)
    mac = hub.intel("macro")
    score: dict[int, dict] = {}

    def bump(iso, k, n=1, label=None):
        d = score.setdefault(iso, {"iso": iso, "name": _name(iso), "news": 0, "events": 0, "labels": []})
        d[k] += n
        if label and len(d["labels"]) < 3 and label not in d["labels"]:
            d["labels"].append(label)

    for c in (news.get("clusters") or []) if news.get("ok") else []:
        for z in c.get("zones") or []:
            isos = [BY_ISO2["US"]] if z == "USD" else _isos_of_ccy(z)[:1] if z != "EUR" else [BY_ISO2["DE"], BY_ISO2["FR"]]
            for iso in isos:
                bump(iso, "news", c.get("n_media") or 1, c.get("title"))
    now = datetime.now(UTC)
    upcoming = []
    for e in (mac.get("events") or []) if mac.get("ok") else []:
        try:
            t = datetime.fromisoformat(str(e.get("t")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if now - timedelta(hours=24) <= t <= now + timedelta(hours=72) and e.get("impact") == "fort":
            for iso in _iso_of(e.get("country"))[:1] if e.get("country") != "EU" else [BY_ISO2["DE"]]:
                bump(iso, "events", 1)
            if t >= now:
                upcoming.append({"t": e.get("t"), "country": e.get("country"), "ccy": e.get("ccy"),
                                 "title": e.get("title_fr") or e.get("title"), "forecast": e.get("forecast")})
    rows = sorted(score.values(), key=lambda d: -(d["news"] + 3 * d["events"]))
    for d in rows:
        d["heat"] = d["news"] + 3 * d["events"]
    upcoming.sort(key=lambda x: x["t"])
    return {"ok": True, "asof": now.isoformat(timespec="seconds"), "rows": rows, "upcoming": upcoming[:15],
            "countries": {str(k): {"iso2": v[0], "name": v[1], "ccy": v[2]} for k, v in COUNTRIES.items()},
            "method": "chaleur = médias qui reprennent un sujet de la zone (24 h) + 3 × publications fortes (−24 h à +72 h)"}


# ── stocks par pays : monnaie, réserves de change, or, pétrole, gaz, mines (Hub, vue Liquidité) ─────────────────────
@safe
@cached(900, swr=3600)
def reserves() -> dict:
    d = hub.intel("liq/countries")
    if not d.get("ok"):
        return d
    return {"ok": True, "asof": d.get("asof"), "source": d.get("source"), "rows": {str(r["num"]): r for r in d.get("rows") or [] if r.get("num")}}


def _stocks(iso: int) -> dict | None:
    d = reserves()
    return (d.get("rows") or {}).get(str(iso)) if d.get("ok") else None


# ── fiche d'un pays (volet de gauche) ───────────────────────────────────────────────────────────────────────────
@safe
@cached(180, swr=900)
def country(iso: int) -> dict:
    if iso not in COUNTRIES:
        st = _stocks(iso) or {}
        return {"ok": True, "iso": iso, "known": False, "name": st.get("name"), "iso2": st.get("iso2"), "stocks": st or None,
                "note": "Pays hors de la liste suivie : échanges commerciaux et réserves seulement.", "trade": trade(iso)}
    iso2, name, ccy = COUNTRIES[iso]
    codes = {iso2} | ({"EU"} if iso2 in EURO else set())
    mac = hub.intel("macro")
    now = datetime.now(UTC)
    done, nxt = [], []
    for e in (mac.get("events") or []) if mac.get("ok") else []:
        if e.get("country") not in codes or NOISE.search(str(e.get("title") or "")):
            continue
        row = {"t": e.get("t"), "title": e.get("title_fr") or e.get("title"), "impact": e.get("impact"),
               "actual": e.get("actual"), "forecast": e.get("forecast"), "previous": e.get("previous"),
               "unit": e.get("unit"), "period": e.get("period"), "sigma": e.get("sigma"), "country": e.get("country")}
        if e.get("actual") is not None and (row["t"] or "") <= now.isoformat()[:16]:
            done.append(row)
        elif e.get("actual") is None:
            nxt.append(row)
    done.sort(key=lambda r: (r["t"] or ""), reverse=True)
    nxt = [r for r in nxt if (r["t"] or "") >= now.isoformat()[:16]]
    nxt.sort(key=lambda r: (r["t"] or ""))
    eco = next((r for r in ((mac.get("economies") or {}).get("rows") or []) if r.get("ccy") == ccy), None)
    q = TOPIC_EN.get(iso2) or f"{name} economy"
    news = hub.intel("news/related", q=q, hours=72, limit=3)
    pair = PAIR.get(ccy)
    tr = hub.intel("trend")
    trow = next((r for r in tr.get("rows") or [] if r.get("symbol") == pair), None) if tr.get("ok") and pair else None
    return {"ok": True, "iso": iso, "known": True, "iso2": iso2, "name": name, "ccy": ccy,
            "macro": done[:10],
            "upcoming": [r for r in nxt if r["impact"] in ("fort", "moyen")][:8] or nxt[:8],
            "surprise": {"level": eco.get("level"), "chg5": eco.get("chg5")} if eco else None,
            "trend": {"symbol": pair, "global": trow.get("global"), "verdict": trow.get("verdict"), "d5": trow.get("d5")} if trow else None,
            "news": (news.get("results") or [])[:3] if news.get("ok") else [],
            "news_error": None if news.get("ok") else news.get("error"),
            "stocks": _stocks(iso),
            "trade": trade(iso), "asof": now.isoformat(timespec="seconds"),
            "sources": "Calendrier TradingView et indice de surprise (Hub · Macro), Tendance (Hub), news (Hub, embeddings), "
                       "stocks et réserves (FMI, banques centrales, JODI, USGS ; Hub · Liquidité), échanges (UN Comtrade)"}


# ── direct Bloomberg : l'identifiant de la vidéo change à chaque diffusion, on le relit sur la chaîne ────────────────
LIVE_CHANNELS = (  # (nom affiché, page /live de la chaîne) : la première qui diffuse en direct gagne
    ("Bloomberg Television", "https://www.youtube.com/@markets/live"),
    ("Bloomberg Television", "https://www.youtube.com/channel/UCIALMKvObZNtJ6AmdCLP7Lg/live"),
    ("Bloomberg Originals", "https://www.youtube.com/@business/live"),
)
LIVE_FALLBACK = "https://www.bloomberg.com/live"
_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
       "Chrome/131.0 Safari/537.36")
_CANON = re.compile(r'<link rel="canonical" href="https://www\.youtube\.com/watch\?v=([\w-]{11})"')
_TITLE = re.compile(r'<meta name="title" content="([^"]*)"')


def _live_probe(url: str) -> dict | None:
    # Cookie de consentement en en-tête (le client partagé refuse les cookies) : sans lui, page vide hors des US
    r = httpx.get(url, timeout=12, follow_redirects=True,
                  headers={"User-Agent": _UA, "Accept-Language": "en-US,en", "Cookie": "SOCS=CAI; CONSENT=YES+1"})
    if r.status_code != 200:
        return None
    html = r.text
    m = _CANON.search(html)
    if not m or '"isLive":true' not in html:
        return None                                   # page /live sans direct : YouTube renvoie vers la chaîne
    t = _TITLE.search(html)
    return {"video_id": m.group(1), "title": t.group(1) if t else None,
            "embeddable": '"playableInEmbed":false' not in html}


@safe
@cached(600, swr=1800)
def live() -> dict:
    """Direct Bloomberg du moment, relu toutes les 10 min sur la page /live de la chaîne (la vidéo d'hier n'existe
    plus le lendemain). Rien trouvé : lien vers bloomberg.com/live, jamais une vidéo morte."""
    tried = []
    for name, url in LIVE_CHANNELS:
        try:
            v = _live_probe(url)
        except Exception as e:
            tried.append(f"{url} : {type(e).__name__}")
            continue
        if v and v["embeddable"]:
            vid = v["video_id"]
            return {"ok": True, "channel": name, **v, "watch": f"https://www.youtube.com/watch?v={vid}",
                    "embed": f"https://www.youtube.com/embed/{vid}?autoplay=1&mute=1",
                    "checked_at": datetime.now(UTC).isoformat(timespec="seconds"), "source": url}
        tried.append(f"{url} : pas de direct intégrable")
    return {"ok": False, "error": "aucun direct Bloomberg trouvé", "tried": tried, "fallback": LIVE_FALLBACK,
            "checked_at": datetime.now(UTC).isoformat(timespec="seconds")}


# ── en direct : dépêches, squawk et publications, rattachées à un pays ──────────────────────────────────────────
# Rattachement par mots du titre (pays, adjectif, banque centrale, dirigeant, devise) : un repère, pas une analyse.
_EN = {"US": r"U\.S\.|US|USA|United States|America|American|Fed|FOMC|Powell|Treasury|White House|Trump|Wall Street|Nasdaq|S&P ?500|Dow",
       "CA": r"Canada|Canadian|BoC|Bank of Canada|Ottawa|loonie", "MX": r"Mexico|Mexican|Banxico",
       "BR": r"Brazil|Brazilian|Lula", "AR": r"Argentina|Argentine|Milei",
       "GB": r"U\.K\.|UK|Britain|British|BoE|Bank of England|Bailey|Reeves|sterling|gilts?",
       "DE": r"ECB|Lagarde|euro ?zone|euro area|Germany|German|Bundesbank|Bunds?|Merz|Frankfurt",
       "FR": r"France|French|Macron|OATs?", "IT": r"Italy|Italian|BTPs?|Meloni", "ES": r"Spain|Spanish",
       "BE": r"European Union|EU|European Commission|Brussels|von der Leyen", "NL": r"Netherlands|Dutch",
       "CH": r"Swiss|Switzerland|SNB", "NO": r"Norway|Norwegian|Norges", "SE": r"Sweden|Swedish|Riksbank",
       "PL": r"Poland|Polish", "TR": r"Turkey|Turkish|Erdogan|lira", "RU": r"Russia|Russian|Kremlin|Putin|Moscow|ruble",
       "UA": r"Ukraine|Ukrainian|Zelensky|Kyiv", "SA": r"Saudi|Riyadh|OPEC\+?|Aramco", "AE": r"UAE|Emirates|Dubai|Abu Dhabi",
       "IL": r"Israel|Israeli|Netanyahu|Gaza|Hamas|Hezbollah", "IR": r"Iran|Iranian|Tehran|Hormuz", "EG": r"Egypt|Egyptian|Suez",
       "ZA": r"South Africa|SARB", "NG": r"Nigeria", "IN": r"India|Indian|RBI|Modi|rupee",
       "CN": r"China|Chinese|PBOC|PBoC|Beijing|Xi Jinping|yuan|renminbi", "HK": r"Hong Kong|Hang Seng", "TW": r"Taiwan|TSMC",
       "JP": r"Japan|Japanese|BoJ|BOJ|Ueda|Takaichi|Tokyo|yen|JGBs?|Nikkei", "KR": r"Korea|Korean|Seoul",
       "SG": r"Singapore", "ID": r"Indonesia", "AU": r"Australia|Australian|RBA|Bullock|Aussie",
       "NZ": r"New Zealand|RBNZ", "VE": r"Venezuela|Maduro", "QA": r"Qatar|Doha", "IQ": r"Iraq|Iraqi", "PK": r"Pakistan"}
_TAG = [(BY_ISO2[k], re.compile(rf"(?<![A-Za-z])(?:{v})(?![A-Za-z])")) for k, v in _EN.items() if k in BY_ISO2]
_FR = [(k, re.compile(rf"(?<![A-Za-zÀ-ÿ]){re.escape(v[1])}(?![A-Za-zÀ-ÿ])", re.IGNORECASE)) for k, v in COUNTRIES.items()]


def _tag(text: str) -> list[int]:
    out = []
    for iso, rx in _TAG + _FR:
        if iso not in out and rx.search(text or ""):
            out.append(iso)
    return out[:3]


@safe
@cached(15, swr=30)
def pulse(hours: float = 6.0) -> dict:
    """Dernières dépêches, squawk et publications des `hours` dernières heures, chacune rattachée à 0 à 3 pays.
    Niveau : 3 = alerte ou publication forte, 2 = squawk ou publication moyenne, 1 = presse."""
    from . import live as live_bridge
    now = time.time()
    since = now - hours * 3600
    items = []
    f = live_bridge.feed(limit=150)
    for it in (f.get("items") or []) if f.get("ok") else []:
        ts = float(it.get("ts") or 0)
        if ts < since:
            continue
        level = 3 if it.get("alert") else 2 if it.get("kind") == "squawk" else 1
        items.append({"id": it["id"], "ts": ts, "kind": it.get("kind") or "news", "source": it.get("source"),
                      "title": it.get("title"), "url": it.get("url"), "level": level, "alert": bool(it.get("alert")),
                      "isos": _tag(f"{it.get('title') or ''} {it.get('summary') or ''}")})
    cal = live_bridge.calendar(days_back=1, days_ahead=0)
    for e in (cal.get("events") or []) if cal.get("ok") else []:
        ts = float(e.get("ts") or 0)
        imp = e.get("importance_label")
        if (not e.get("released") or ts < since or ts > now or e.get("actual") is None or imp == "faible"
                or NOISE.search(e.get("title") or "")):
            continue
        unit = e.get("unit") or ""
        det = f"{e.get('actual')}{unit}" + (f" contre {e.get('forecast')}{unit} attendu" if e.get("forecast") is not None else "")
        items.append({"id": f"cal:{e['id']}", "ts": ts, "kind": "macro", "source": "calendrier", "ccy": e.get("ccy"),
                      "title": f"{e.get('country')} · {e.get('title')}" + (f" ({e['period']})" if e.get("period") else ""),
                      "detail": det, "surprise": e.get("surprise"), "level": 3 if imp == "fort" else 2, "alert": False, "url": None,
                      "isos": _iso_of(e.get("country"))[:1] if e.get("country") != "EU" else [BY_ISO2["DE"]]})
    items.sort(key=lambda x: -x["ts"])
    return {"ok": True, "asof": datetime.now(UTC).isoformat(timespec="seconds"), "hours": hours, "items": items[:120],
            "method": "presse et squawk (Veille temps réel) + publications moyennes et fortes du calendrier ; pays tirés du titre"}

