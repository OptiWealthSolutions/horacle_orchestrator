"""Lecture des banques centrales dès parution : communiqué de décision, évaluation de politique monétaire, déclaration
d'ouverture de conférence, compte rendu, minutes.

Source : Research Platform, qui ingère les sites officiels (Fed, BCE, BoE, BoJ, BNS, BoC, RBA, RBNZ, Riksbank, Norges
Bank) et rend le texte intégral, PDF compris (`/mcp/paper_fulltext`). Toutes les 10 minutes, les documents de
politique monétaire nouveaux sont lus par un LLM (CLI locale) qui en tire la décision, le ton et son inflexion par
rapport à la lecture précédente de la même banque, les points clés, les indications sur la suite et la lecture de
marché. Quand le calendrier montre une décision publiée dans les 3 dernières heures, une ingestion de Research est
demandée, pour que le communiqué arrive sans attendre son passage normal.

Chaque lecture entre en mémoire (memory.py, kind « cb ») : une analyse la retrouve par similarité. Une alerte
« Banque centrale » est déposée à chaque lecture.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from datetime import UTC, datetime, timedelta

from . import httpclient as httpx
from . import llm, memory, store

log = logging.getLogger("orchestrator.cb_watch")

RP = "http://127.0.0.1:8001"
EVERY_S = 600
DAYS = 14
ZONES = ("USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD", "SEK", "NOK")
POLICY = re.compile(
    r"monetary policy (assessment|decision|statement|report|summary|meeting)|policy rate|interest rate announcement|"
    r"rate announcement|\bfomc\b|federal open market committee|press conference|introductory statement|"
    r"opening statement|summary of opinions|\bocr\b|cash rate|\bbank rate\b|statement on monetary policy|"
    r"account of the monetary policy|monetary policy accounts|minutes of the (monetary|federal)|"
    r"policy decision|interest rate decision|key interest rate|policy interest rate", re.IGNORECASE)
SKIP = re.compile(r"data portal|statistics|web-?tv|enforcement|penalt|appointment|nominated|scam|museum", re.IGNORECASE)
CAL = re.compile(r"interest rate decision|rate decision|monetary policy|cash rate|policy rate|\bocr\b|fomc|bank rate|press conference", re.IGNORECASE)
_lock = threading.Lock()
_state = {"running": False, "last": None}

PROMPT = """Tu lis pour un desk macro (Horacle) un document officiel de {bank}, publié le {published} :
« {title} ».

{previous}
Rends un seul objet JSON, en français, sans texte autour :
{{
 "kind": "décision" | "conférence" | "minutes" | "discours" | "rapport" | "autre",
 "decision": "hausse" | "baisse" | "statu quo" | "sans objet",
 "rate": "niveau du taux directeur s'il est écrit (ex. 0,00 %), sinon null",
 "tone": "restrictif" | "neutre" | "accommodant",
 "shift": "plus restrictif" | "inchangé" | "plus accommodant" | "inconnu",
 "headline": "une phrase : ce que la banque a fait ou dit d'essentiel",
 "key_points": ["4 à 6 points, chacun une phrase avec les chiffres du texte (inflation prévue, croissance, change...)"],
 "guidance": "ce que la banque dit de la suite (prochaines décisions, conditions)",
 "risks": "risques qu'elle cite",
 "quotes": ["au plus 2 phrases clés recopiées du texte, en anglais si le texte l'est, 25 mots au plus"],
 "market_read": "1 à 2 phrases : implication pour la devise {zone} et les taux courts, par quel mécanisme ; pas de recommandation"
}}
Règles : aucun chiffre absent du texte ; nombres à la française ; pas de tirets cadratins. « shift » compare à la
lecture précédente si elle est donnée, sinon au ton que le texte lui-même dit avoir changé, sinon « inconnu ».

Texte :
{text}
"""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _row(r) -> dict:
    d = dict(r)
    d["digest"] = json.loads(d["digest"]) if d.get("digest") else None
    return d


def reads(limit: int = 40, zone: str | None = None) -> dict:
    sql, args = "SELECT * FROM cb_reads", []
    if zone:
        sql += " WHERE zone=?"
        args.append(zone.upper())
    with store._connect() as con:
        rows = [_row(r) for r in con.execute(sql + " ORDER BY published DESC LIMIT ?", [*args, limit])]
    return {"ok": True, "reads": rows, "running": _state["running"], "last": _state["last"]}


def read_one(ref: str) -> dict | None:
    with store._connect() as con:
        r = con.execute("SELECT * FROM cb_reads WHERE ref=?", (ref,)).fetchone()
    return _row(r) if r else None


def _rp(path: str, **params) -> dict:
    r = httpx.get(f"{RP}{path}", params=params, timeout=60)
    r.raise_for_status()
    return r.json()


def candidates(days: int = DAYS) -> list[dict]:
    d = _rp("/mcp/get_central_banks", days=days, per_zone=20)
    out = []
    for z in d.get("zones") or []:
        if z.get("zone") not in ZONES:
            continue
        for p in z.get("latest") or []:
            t = p.get("title") or ""
            if POLICY.search(t) and not SKIP.search(t):
                out.append({"ref": p["ref"], "zone": z["zone"], "bank": z.get("authority"), "title": t[:300],
                            "url": p.get("source_url") or p.get("pdf_url"), "published": p.get("published_date")})
    # un même communiqué publié sous deux rubriques (ex. « SNB Press » et « SNB Press Releases ») : un seul
    seen, uniq = set(), []
    for c in sorted(out, key=lambda c: c["published"] or ""):
        k = (c["zone"], re.sub(r"\W+", " ", re.sub(r"(?i)press release", "", c["title"])).strip().lower()[-60:], (c["published"] or "")[:10])
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    return uniq


def _previous(zone: str, before: str) -> str:
    with store._connect() as con:
        r = con.execute("SELECT title, published, digest FROM cb_reads WHERE zone=? AND status='lue' AND published < ? "
                        "ORDER BY published DESC LIMIT 1", (zone, before or "9")).fetchone()
    if not r or not r["digest"]:
        return ""
    d = json.loads(r["digest"])
    return (f"Lecture précédente de la même banque ({r['published'][:10]}, « {r['title']} ») : ton {d.get('tone')}, "
            f"décision {d.get('decision')}, {d.get('headline')}\n")


def read_doc(c: dict) -> dict:
    """Lit un document (texte intégral de Research, puis LLM) et range la lecture."""
    with store._LOCK, store._connect() as con:
        con.execute("INSERT OR IGNORE INTO cb_reads(ref, zone, bank, title, url, published, status, created_at) "
                    "VALUES (?,?,?,?,?,?,?,?)", (c["ref"], c["zone"], c["bank"], c["title"], c["url"], c["published"], "en cours", _now()))
    try:
        ft = _rp("/mcp/paper_fulltext", paper_id=c["ref"])
        text = (ft.get("text") or "").strip()
    except Exception as e:  # Research muette : on réessaiera
        return _fail(c["ref"], f"texte intégral : {type(e).__name__}")
    if len(text) < 300:
        return _fail(c["ref"], f"texte trop court ({len(text)} car.)", retry=True)
    r = llm.ask_json(PROMPT.format(bank=c["bank"], published=(c["published"] or "")[:16].replace("T", " "), title=c["title"],
                                   previous=_previous(c["zone"], c["published"] or ""), zone=c["zone"], text=text[:24000]))
    if not r["ok"] or not isinstance(r.get("data"), dict):
        return _fail(c["ref"], r.get("error") or "réponse sans objet", retry=True)
    dg = r["data"]
    dg["engine"] = r.get("model")
    with store._LOCK, store._connect() as con:
        con.execute("UPDATE cb_reads SET status='lue', digest=?, chars=?, error=NULL, read_at=? WHERE ref=?",
                    (json.dumps(dg, ensure_ascii=False), len(text), _now(), c["ref"]))
    body = "\n".join([dg.get("headline") or "", *[f"- {p}" for p in dg.get("key_points") or []],
                      f"Suite : {dg.get('guidance') or ''}", f"Lecture : {dg.get('market_read') or ''}"])
    memory.add("cb", f"cb:{c['ref']}", (c["published"] or _now())[:10], f"{c['bank']} · {c['title']}", body,
               {"url": c["url"], "bank": c["bank"], "zone": c["zone"], "tone": dg.get("tone"), "shift": dg.get("shift")})
    store.add_alerts([{"id": f"cb:{c['ref']}", "ts": time.time(), "source": "Banque centrale", "kind": "cb",
                       "title": f"{c['bank']} · {dg.get('headline') or c['title']} (ton {dg.get('tone')}, {dg.get('shift')})",
                       "tags": [c["zone"]], "url": c["url"], "data": {"ref": c["ref"]}}])
    return {"ok": True, "ref": c["ref"]}


def _fail(ref: str, err: str, retry: bool = False) -> dict:
    with store._LOCK, store._connect() as con:
        con.execute("UPDATE cb_reads SET status=?, error=? WHERE ref=?", ("à relire" if retry else "échec", err[:300], ref))
    return {"ok": False, "ref": ref, "error": err}


def _nudge() -> bool:
    """Décision publiée dans les 3 dernières heures au calendrier : demande une ingestion à Research."""
    from .bridges import live
    try:
        cal = live.calendar(days_back=1, days_ahead=0)
    except Exception:
        return False
    now = time.time()
    hot = [e for e in cal.get("events") or [] if e.get("ccy") in ZONES and CAL.search(e.get("title") or "")
           and e.get("ts") and 0 <= now - e["ts"] <= 3 * 3600]
    if not hot:
        return False
    try:
        httpx.post(f"{RP}/mcp/ingest_trigger", timeout=10)
    except Exception:
        return False
    return True


def scan(days: int = DAYS, max_reads: int = 6) -> dict:
    """Un passage : documents nouveaux (ou à relire) lus l'un après l'autre."""
    with _lock:
        if _state["running"]:
            return {"ok": True, "skipped": "déjà en cours"}
        _state["running"] = True
    try:
        nudged = _nudge()
        try:
            cands = candidates(days)
        except Exception as e:
            return {"ok": False, "error": f"Research : {type(e).__name__}"}
        with store._connect() as con:
            st = {r[0]: r[1] for r in con.execute("SELECT ref, status FROM cb_reads")}
        todo = [c for c in cands if st.get(c["ref"]) in (None, "à relire", "en cours")][-max_reads:]
        done = [read_doc(c) for c in todo]
        res = {"ok": True, "candidates": len(cands), "read": sum(1 for d in done if d["ok"]),
               "failed": [d for d in done if not d["ok"]], "nudged": nudged, "at": _now()}
        _state["last"] = res
        return res
    finally:
        _state["running"] = False


def start() -> bool:
    if _state["running"]:
        return False
    threading.Thread(target=scan, name="cb-scan", daemon=True).start()
    return True


def since(hours: int = 72) -> list[dict]:
    lim = (datetime.now(UTC) - timedelta(hours=hours)).isoformat()
    return [r for r in reads(80)["reads"] if (r["published"] or "") >= lim[:19]]
