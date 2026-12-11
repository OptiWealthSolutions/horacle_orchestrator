"""Preuves d'une analyse, sur le modèle du registre public de Hawkline : chaque pièce est un fait daté et sourcé
(une dépêche, une publication, un communiqué de banque centrale, un passage de brief) suivi de son interprétation,
ce qu'il veut dire pour la thèse. Pas seulement des prix.

Recherche (`propose`) : la question de l'analyse et ses variables servent de requête ; les candidats viennent des
dépêches de Research Platform (recherche sémantique, texte intégral relu) et de la mémoire (briefs, lectures des
banques centrales). Un LLM (CLI locale) range chaque candidat POUR, CONTRE ou HORS SUJET, avec un poids de 1 à 3,
reformule le fait (avec ses chiffres, tirés du texte seulement) et écrit l'interprétation. Rien n'entre au registre
sans être retenu : une proposition attend Léo (ou un agent) ; `add` sert à un agent qui apporte sa propre pièce.
"""

from __future__ import annotations

import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from . import httpclient as httpx
from . import llm, memory, store

log = logging.getLogger("orchestrator.evidence")

RP = "http://127.0.0.1:8001"
KINDS = {"news": "News", "publication": "Publication", "banque_centrale": "Banque centrale", "brief": "Brief",
         "donnees_marche": "Données de marché", "taux_de_base": "Taux de base", "tendance": "Tendance", "cot": "COT"}
SIDES = ("POUR", "CONTRE")
STATUS = ("proposée", "retenue", "écartée")
HOURS = 120
_running: dict[str, dict] = {}
_lock = threading.Lock()

PROMPT = """Tu tiens le registre des preuves d'une thèse macro d'un desk (Horacle), en français.

Thèse : {question}
Expressions : {expressions}
Invalidation : {invalidation}
Chaîne causale (variables de la carte) : {nodes}

Pour chaque pièce C1… ci-dessous, décide :
- "side" : "POUR" si elle soutient la thèse, "CONTRE" si elle va à l'encontre, "HORS" si elle n'a pas de lien net ;
- "weight" : 1 (indice), 2 (élément solide), 3 (élément décisif) ;
- "fact" : 1 ou 2 phrases qui disent ce qui s'est passé, avec la date et les chiffres du texte, recopiés tels quels ;
- "interpretation" : 1 phrase, ce que cela implique pour la thèse et par quel mécanisme (pas de recommandation).

Règles : aucun chiffre ni fait absent du texte de la pièce ; nombres à la française (3,7 %) ; phrases simples, pas de
tirets cadratins. Une pièce ambiguë est HORS. Réponds par un seul tableau JSON, sans texte autour :
[{{"id": "C1", "side": "POUR", "weight": 2, "fact": "...", "interpretation": "..."}}]

Pièces :
{pieces}
"""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _row(r) -> dict:
    d = dict(r)
    d["kind_label"] = KINDS.get(d["kind"], d["kind"])
    return d


def rows(map_id: str, status: str | None = None) -> list[dict]:
    sql, args = "SELECT * FROM analysis_evidence WHERE map_id=?", [map_id]
    if status:
        sql += " AND status=?"
        args.append(status)
    with store._connect() as con:
        out = [_row(r) for r in con.execute(sql + " ORDER BY COALESCE(ts, created_at) DESC", args)]
    return out


def state(map_id: str) -> dict:
    return {"ok": True, "map": map_id, "running": bool(_running.get(map_id, {}).get("running")),
            "last": _running.get(map_id, {}).get("last"), "evidence": rows(map_id)}


def _insert(map_id: str, items: list[dict], status: str, author: str) -> int:
    n = 0
    with store._LOCK, store._connect() as con:
        for it in items:
            side = str(it.get("side") or "").upper()
            if side not in SIDES or not str(it.get("fact") or "").strip():
                continue
            kind = it.get("kind") if it.get("kind") in KINDS else "news"
            try:
                w = max(1, min(3, int(it.get("weight") or 1)))
            except (TypeError, ValueError):
                w = 1
            cur = con.execute(
                "INSERT OR IGNORE INTO analysis_evidence(map_id, key, kind, side, weight, fact, interpretation, "
                "source_title, source_url, source_origin, ts, status, author, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (map_id, it.get("key") or memory.key(map_id, it.get("source_url") or it["fact"]), kind, side, w,
                 str(it["fact"]).strip()[:900], str(it.get("interpretation") or "").strip()[:600] or None,
                 (it.get("source_title") or "")[:300] or None, it.get("source_url") or None, it.get("source_origin") or None,
                 it.get("ts"), status, author, _now()))
            n += cur.rowcount
    return n


def add(map_id: str, items: list[dict], author: str = "agent") -> dict:
    """Pièces apportées par un agent ou par Léo : retenues d'emblée (elles ont déjà été lues)."""
    return {"ok": True, "added": _insert(map_id, items, "retenue", author)}


def update(eid: int, status: str | None = None, side: str | None = None, weight: int | None = None,
           interpretation: str | None = None) -> dict:
    sets, args = [], []
    if status:
        if status not in STATUS:
            return {"ok": False, "error": f"status parmi {', '.join(STATUS)}"}
        sets.append("status=?")
        args.append(status)
    if side:
        if side.upper() not in SIDES:
            return {"ok": False, "error": "side POUR ou CONTRE"}
        sets.append("side=?")
        args.append(side.upper())
    if weight is not None:
        sets.append("weight=?")
        args.append(max(1, min(3, int(weight))))
    if interpretation is not None:
        sets.append("interpretation=?")
        args.append(interpretation.strip()[:600])
    if not sets:
        return {"ok": False, "error": "rien à changer"}
    with store._LOCK, store._connect() as con:
        n = con.execute(f"UPDATE analysis_evidence SET {', '.join(sets)} WHERE id=?", [*args, eid]).rowcount
    return {"ok": bool(n), **({} if n else {"error": "preuve introuvable"})}


# ---------------------------------------------------------------- recherche des candidats


def _query(m: dict) -> str:
    doc, meta = m["doc"], m["doc"].get("analysis") or {}
    names = [str(n.get("text") or "").split("\n")[0][:80] for n in doc["nodes"]
             if n.get("type") == "text" and (n.get("horacle") or {}).get("kind") in ("variable", "instrument")]
    ex = " ".join(e["instrument"] for e in meta.get("expressions") or [])
    return f"{meta.get('question') or m['title']} {ex} " + " ; ".join(names[:8])


def _rp_news(q: str, hours: int, limit: int) -> list[dict]:
    try:
        r = httpx.get(f"{RP}/mcp/semantic_search", params={"q": q[:500], "track": "news", "limit": limit * 3}, timeout=30)
        r.raise_for_status()
        res = r.json().get("results") or []
    except Exception as e:  # RP arrêtée : pas de candidat news
        log.warning("recherche RP : %s", e)
        return []
    lim = (datetime.now(UTC) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out, seen = [], set()
    for x in res:
        rec = x.get("record") or {}
        pub = rec.get("published_at") or rec.get("available_at") or ""
        t = (rec.get("title") or "").strip()
        if not t or pub < lim or t.lower() in seen or (x.get("similarity_score") or 0) < 0.5:
            continue
        seen.add(t.lower())
        out.append({"kind": "news", "source_title": t, "source_url": rec.get("url"), "source_origin": rec.get("source"),
                    "ts": pub, "ref": rec.get("ref"), "text": x.get("matched_excerpt") or t})
        if len(out) >= limit:
            break
    return out


def _fulltext(c: dict) -> dict:
    if not c.get("ref"):
        return c
    try:
        r = httpx.get(f"{RP}/mcp/paper_fulltext", params={"paper_id": c["ref"]}, timeout=40)
        if r.status_code == 200 and (r.json().get("text") or "").strip():
            c["text"] = r.json()["text"][:2500]
    except Exception as e:  # le titre suffit à défaut
        log.debug("texte intégral %s : %s", c["ref"], e)
    return c


def candidates(m: dict, hours: int = HOURS, limit: int = 8) -> list[dict]:
    q = _query(m)
    news = _rp_news(q, hours, limit)
    with ThreadPoolExecutor(4) as ex:
        news = list(ex.map(_fulltext, news))
    mem = memory.search(q, k=4, kinds=("cb", "brief"), days=21, min_sim=0.55).get("hits") or []
    for h in mem:
        news.append({"kind": "banque_centrale" if h["kind"] == "cb" else "brief", "source_title": h["title"],
                     "source_url": (h.get("meta") or {}).get("url"), "source_origin": "UMAMI" if h["kind"] == "brief" else (h.get("meta") or {}).get("bank"),
                     "ts": h["day"], "text": h["text"][:2500], "key": f"mem:{h['id']}"})
    known = {r["key"] for r in rows(m["id"])}
    for c in news:
        c["key"] = c.get("key") or memory.key(m["id"], c.get("source_url") or c["source_title"])
    return [c for c in news if c["key"] not in known]


def propose(m: dict, hours: int = HOURS, limit: int = 8) -> dict:
    """Cherche, fait lire et ranger les pièces ; les range en « proposée ». Bloquant (1 à 3 min) : voir start()."""
    cands = candidates(m, hours, limit)
    if not cands:
        return {"ok": True, "proposed": 0, "note": "aucune pièce nouvelle"}
    meta = m["doc"].get("analysis") or {}
    nodes = [str(n.get("text") or "")[:90] for n in m["doc"]["nodes"] if (n.get("horacle") or {}).get("kind") in ("variable", "instrument")]
    pieces = "\n\n".join(f"C{i} · {c['source_origin'] or ''} · {str(c['ts'])[:16]} · {c['source_title']}\n{c['text']}"
                         for i, c in enumerate(cands, 1))
    prompt = PROMPT.format(question=meta.get("question") or m["title"],
                           expressions=", ".join(f"{e['instrument']} {e.get('direction') or ''}".strip() for e in meta.get("expressions") or []) or "—",
                           invalidation=meta.get("invalidation") or "—", nodes=" ; ".join(nodes) or "—", pieces=pieces)
    r = llm.ask_json(prompt)
    if not r["ok"]:
        return r
    by = {f"C{i}": c for i, c in enumerate(cands, 1)}
    items = []
    for x in r["data"] if isinstance(r["data"], list) else []:
        c = by.get(str(x.get("id")))
        if not c or str(x.get("side") or "").upper() not in SIDES:
            continue
        items.append({**{k: c.get(k) for k in ("kind", "source_title", "source_url", "source_origin", "ts", "key")},
                      "side": x["side"], "weight": x.get("weight"), "fact": x.get("fact"), "interpretation": x.get("interpretation")})
    n = _insert(m["id"], items, "proposée", f"llm:{r.get('model')}")
    return {"ok": True, "candidates": len(cands), "proposed": n, "engine": r.get("engine")}


def start(m: dict) -> bool:
    """Lance la recherche en tâche de fond (une par carte)."""
    with _lock:
        if _running.get(m["id"], {}).get("running"):
            return False
        _running[m["id"]] = {"running": True, "last": _running.get(m["id"], {}).get("last")}

    def run():
        try:
            res = propose(m)
        except Exception as e:  # la tâche ne doit pas mourir en silence
            log.exception("preuves %s", m["id"])
            res = {"ok": False, "error": f"{type(e).__name__}: {e}"[:300]}
        _running[m["id"]] = {"running": False, "last": {**res, "at": _now()}}

    threading.Thread(target=run, name=f"evidence-{m['id']}", daemon=True).start()
    return True


def as_pros_cons(map_id: str) -> list[dict]:
    """Pièces retenues, au format du registre d'une thèse (analyses.pros_cons) : fait puis interprétation."""
    out = []
    for e in rows(map_id, "retenue"):
        src = f" ({e['source_origin'] or ''}{', ' if e['source_origin'] else ''}{str(e['ts'] or '')[:10]})" if e["source_origin"] or e["ts"] else ""
        out.append({"side": e["side"], "weight": e["weight"], "priced": "partiel",
                    "reason": (f"{e['fact']}{src} {e['interpretation'] or ''}").strip()[:600],
                    "category": e["kind_label"], "ref": (e["source_url"] or f"preuve {e['id']}")[:80],
                    "date": str(e["ts"] or e["created_at"])[:10]})
    return out


def as_json(e: dict) -> str:
    return json.dumps(e, ensure_ascii=False)
