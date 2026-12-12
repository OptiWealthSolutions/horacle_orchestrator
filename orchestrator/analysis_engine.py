"""Moteur d'analyse de Macro Research › Analyse : une carte causale devient une analyse vivante.

Une analyse = une carte causale (causal_maps.py) + une fiche (clé `analysis` du document) :
question, expressions (instruments et sens, sans prix), échéance, invalidation (texte et maillons qui la portent),
taux de base conditionnel (chiffres tels que calculés, rien n'est recalculé ici).

Un maillon vivant = un nœud `variable` ou `instrument` lié à un fait du Hub (`horacle.bind`). Son état affirmé
(`horacle.state` : up / down / flat) ou son seuil (`horacle.expect` : {op, value}) est confronté au fait du moment :
**tenu**, **rompu** ou **inconnu** (fait absent, Hub muet). Rien n'est noté : le moteur dit seulement si ce que la
carte affirme est encore vrai, et quand un maillon bascule de tenu à rompu, il dépose une alerte dans la boîte.

Faits disponibles (FACTS) : cours (rendement sur un horizon), Tendance, COT (variation 4 semaines ou percentile),
surprise économique d'une zone, sentiment des news d'une zone (fil pondéré ou indicateur calibré de Research
Platform), dernière publication d'un indicateur. Tous lus dans le Hub (`/api/intel/*`), mémorisés deux minutes.

Lecture par un LLM : `context()` rend la fiche, chaque maillon numéroté avec sa valeur et son état, les liens
causaux et les sources, dans le même esprit que le brief du matin (lignes citables, aucun autre chiffre admis).
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import unicodedata
from datetime import UTC, date, datetime

import numpy as np

from . import store
from .bridges import hub
from .registry import DATA_DIR

log = logging.getLogger("orchestrator.analysis")

HUB_UI = "http://127.0.0.1:8000/#/"
H_LABEL = {"d1": "1 j", "w1": "1 sem.", "m1": "1 mois", "m3": "3 mois"}
ZONES = ("USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD", "CNY")
# type → (libellé, paramètres attendus, ce que veut dire « up », bande neutre du signal)
FACTS = {
    "price": {"label": "Cours", "params": ("symbol", "h"), "band": 0.1, "unit": "%",
              "up": "rendement > +0,1 % sur l'horizon", "info": "rendement du Hub (Marchés) sur 1 j, 1 sem., 1 mois ou 3 mois"},
    "trend": {"label": "Tendance", "params": ("symbol",), "band": 20.0, "unit": "pts",
              "up": "Tendance > +20 (hors bande neutre)", "info": "score global de la Tendance du Hub (−100 à +100)"},
    "cot": {"label": "COT", "params": ("code", "field"), "band": 1.0, "unit": "pts",
            "up": "chg4 : part longue +1 pt ou plus en 4 semaines ; pct : percentile 3 ans > 80",
            "info": "positionnement des non-commerciaux (CFTC), variation sur 4 semaines ou percentile sur 3 ans"},
    "surprise": {"label": "Surprise économique", "params": ("ccy",), "band": 0.1, "unit": "σ",
                 "up": "indice de surprise > +0,1", "info": "indice de surprise de la zone (Hub › Macro)"},
    "news": {"label": "Sentiment des news", "params": ("zone", "field"), "band": 0.05, "unit": "",
             "up": "rel : fil plus positif que la moyenne des zones (+0,05) ; rpz : Research Platform > +0,5 σ",
             "info": "sentiment par zone (Hub › Infos) : écart du fil à la moyenne, ou indicateur calibré de RP en σ"},
    "release": {"label": "Publication", "params": ("ccy", "q"), "band": 0.5, "unit": "σ",
                "up": "dernière publication au-dessus du consensus (+0,5 σ)",
                "info": "dernier chiffre publié d'un indicateur (titre contenant q), surprise en σ (calendrier TradingView du Hub)"},
}
OPS = (">", "<", ">=", "<=")
STATUS = ("brouillon", "suivie", "these")
CACHE_TTL = 120
EVERY_S = 900
STATE_FILE = DATA_DIR / "analysis_watch.json"

_cache: dict = {}
_lock = threading.Lock()


class Invalid(ValueError):
    """Liaison ou fiche refusée : le message dit quoi corriger."""


# ---------------------------------------------------------------- validation (appelée par causal_maps.normalize)


def _s(v, n: int) -> str:
    return str(v if v is not None else "").strip()[:n]


def _sym(v) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(v or "").upper())[:12]


def norm_bind(b, nid: str) -> dict | None:
    if b in (None, "", {}):
        return None
    if not isinstance(b, dict) or b.get("type") not in FACTS:
        raise Invalid(f"nœud {nid} : bind.type parmi {', '.join(FACTS)}")
    t = b["type"]
    out = {"type": t}
    if t in ("price", "trend"):
        out["symbol"] = _sym(b.get("symbol"))
        if not out["symbol"]:
            raise Invalid(f"nœud {nid} : bind.symbol requis (ex. EURUSD)")
        if t == "price":
            out["h"] = b.get("h") if b.get("h") in H_LABEL else "w1"
    elif t == "cot":
        out["code"] = _sym(b.get("code"))[:4]
        if not out["code"]:
            raise Invalid(f"nœud {nid} : bind.code COT requis (ex. E6, CL, GC)")
        out["field"] = b.get("field") if b.get("field") in ("chg4", "pct") else "chg4"
    elif t == "surprise":
        out["ccy"] = _sym(b.get("ccy"))[:3]
        if out["ccy"] not in ZONES:
            raise Invalid(f"nœud {nid} : bind.ccy parmi {', '.join(ZONES)}")
    elif t == "news":
        out["zone"] = _sym(b.get("zone"))[:3]
        if out["zone"] not in ZONES:
            raise Invalid(f"nœud {nid} : bind.zone parmi {', '.join(ZONES)}")
        out["field"] = b.get("field") if b.get("field") in ("rel", "rpz") else "rel"
    else:  # release
        out["ccy"] = _sym(b.get("ccy"))[:3]
        out["q"] = _s(b.get("q"), 80)
        if out["ccy"] not in ZONES or not out["q"]:
            raise Invalid(f"nœud {nid} : bind.ccy (zone) et bind.q (mot du titre, ex. CPI) requis")
    return out


def norm_expect(e, nid: str) -> dict | None:
    if e in (None, "", {}):
        return None
    if not isinstance(e, dict) or e.get("op") not in OPS:
        raise Invalid(f"nœud {nid} : expect.op parmi {' '.join(OPS)}")
    try:
        v = float(e.get("value"))
    except (TypeError, ValueError):
        raise Invalid(f"nœud {nid} : expect.value nombre attendu") from None
    return {"op": e["op"], "value": v}


def norm_meta(m) -> dict | None:
    """Fiche de l'analyse (docs/macroanalysis.md §4). Les niveaux (`measure`) servent à juger la thèse, pas à passer un
    ordre : la prise de position viendra plus tard."""
    if m in (None, "", {}):
        return None
    if not isinstance(m, dict):
        raise Invalid("analysis : objet attendu {question, expressions, horizon_date, invalidation…}")
    out = {"question": _s(m.get("question"), 300), "invalidation": _s(m.get("invalidation"), 600),
           "status": m.get("status") if m.get("status") in STATUS else "brouillon",
           "thesis_subject": _s(m.get("thesis_subject"), 80) or None}
    for k, lim in (("trigger", 300), ("priced", 800)):
        if _s(m.get(k), lim):
            out[k] = _s(m.get(k), lim)
    me = m.get("measure") if isinstance(m.get("measure"), dict) else None
    if me:
        try:
            lv = {k: float(me[k]) for k in ("entry", "target", "stop") if me.get(k) not in (None, "")}
        except (TypeError, ValueError):
            raise Invalid("analysis.measure : entry, target et stop sont des nombres") from None
        out["measure"] = {**{k: _s(me.get(k), 200) for k in ("name", "source") if me.get(k)},
                          **({"unit": _s(me["unit"], 20)} if me.get("unit") else {}),
                          **({"asof": _s(me["asof"], 20)} if me.get("asof") else {}), **lv}
    h = _s(m.get("horizon_date"), 10)
    if h and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", h):
        raise Invalid("analysis.horizon_date : AAAA-MM-JJ")
    out["horizon_date"] = h or None
    ex = []
    for e in (m.get("expressions") or [])[:8]:
        e = {"instrument": e} if isinstance(e, str) else e
        if not isinstance(e, dict) or not _sym(e.get("instrument")):
            continue
        d = str(e.get("direction") or "").lower()
        ex.append({"instrument": _sym(e.get("instrument")), "direction": d if d in ("long", "short") else None})
    out["expressions"] = ex
    out["invalidation_nodes"] = [_s(x, 64) for x in (m.get("invalidation_nodes") or []) if _s(x, 64)][:12]
    br = m.get("base_rate") if isinstance(m.get("base_rate"), dict) else None
    if br:
        def num(k):
            try:
                return None if br.get(k) in (None, "") else float(br[k])
            except (TypeError, ValueError):
                raise Invalid(f"analysis.base_rate.{k} : nombre attendu") from None
        out["base_rate"] = {k: num(k) for k in ("p", "p0", "lo", "hi", "n")}
        out["base_rate"]["method"] = _s(br.get("method"), 300)
    return out


# ---------------------------------------------------------------- faits du Hub


def _view(name: str, **params) -> dict:
    key = name + json.dumps(params, sort_keys=True)
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_TTL:
            return hit[1]
    try:
        d = hub.intel(name, **params)
    except Exception as e:
        d = {"ok": False, "error": f"{type(e).__name__}: {e}"[:200]}
    with _lock:
        _cache[key] = (time.time(), d)
    return d


def _row(view: str, key: str, val: str) -> dict | None:
    d = _view(view)
    return next((r for r in d.get("rows") or [] if str(r.get(key)).upper() == val), None) if d.get("ok") else None


def fact(b: dict) -> dict:
    """Valeur du moment d'une liaison : {ok, value, signal, label, unit, asof, detail, url}."""
    t = b["type"]
    meta = FACTS[t]
    out = {"type": t, "unit": meta["unit"], "band": meta["band"]}
    try:
        if t == "price":
            r = _row("markets", "symbol", b["symbol"])
            if not r or r.get(b["h"]) is None:
                return {**out, "ok": False, "label": f"{b['symbol']} {H_LABEL[b['h']]}", "error": "cours absent du Hub"}
            v = float(r[b["h"]])
            return {**out, "ok": True, "value": v, "signal": v, "label": f"{b['symbol']} {H_LABEL[b['h']]}",
                    "detail": f"dernier {r.get('price')}", "asof": r.get("last"),
                    "url": f"{HUB_UI}graphique?s={b['symbol']}&tf=1d"}
        if t == "trend":
            r = _row("trend", "symbol", b["symbol"])
            if not r or r.get("global") is None:
                return {**out, "ok": False, "label": f"Tendance {b['symbol']}", "error": "pas de Tendance pour ce symbole"}
            v = float(r["global"])
            d5 = r.get("d5")
            return {**out, "ok": True, "value": v, "signal": v, "label": f"Tendance {b['symbol']}",
                    "detail": f"{r.get('verdict') or ''} · {'+' if (d5 or 0) > 0 else ''}{d5} pts en 5 j".strip(" ·"),
                    "asof": (_view("trend").get("asof") or "")[:10], "url": f"{HUB_UI}tendance?sel={b['symbol']}"}
        if t == "cot":
            r = _row("cot", "code", b["code"])
            if not r:
                return {**out, "ok": False, "label": f"COT {b['code']}", "error": "contrat absent du COT du Hub"}
            if b["field"] == "pct":
                v = float(r["pct"])
                return {**out, "ok": True, "value": v, "signal": v - 50, "band": 30.0, "unit": "pctl",
                        "label": f"COT {r.get('name') or b['code']} percentile", "detail": f"part longue {r.get('net_pct')} %",
                        "asof": r.get("date"), "url": f"{HUB_UI}cot?c={b['code']}"}
            v = float(r.get("chg4") or 0)
            return {**out, "ok": True, "value": v, "signal": v, "label": f"COT {r.get('name') or b['code']} 4 sem.",
                    "detail": f"part longue {r.get('net_pct')} %, percentile {r.get('pct')}", "asof": r.get("date"),
                    "url": f"{HUB_UI}cot?c={b['code']}"}
        if t == "surprise":
            d = _view("macro")
            r = next((x for x in ((d.get("economies") or {}).get("rows") or []) if x.get("ccy") == b["ccy"]), None) if d.get("ok") else None
            if not r or r.get("level") is None:
                return {**out, "ok": False, "label": f"Surprise {b['ccy']}", "error": "zone non couverte"}
            v = float(r["level"])
            return {**out, "ok": True, "value": v, "signal": v, "label": f"Surprise économique {b['ccy']}",
                    "detail": f"{'+' if (r.get('chg5') or 0) > 0 else ''}{r.get('chg5')} en 5 j", "asof": (d.get("asof") or "")[:10],
                    "url": f"{HUB_UI}macro"}
        if t == "news":
            d = _view("news/zones")
            r = next((x for x in d.get("zones") or [] if x.get("zone") == b["zone"]), None) if d.get("ok") else None
            if not r:
                return {**out, "ok": False, "label": f"News {b['zone']}", "error": "sentiment par zone indisponible"}
            if b["field"] == "rpz":
                z = (r.get("rp") or {}).get("z")
                if z is None:
                    return {**out, "ok": False, "label": f"News {b['zone']} (RP)", "error": "Research Platform sans mesure"}
                return {**out, "ok": True, "value": float(z), "signal": float(z), "band": 0.5, "unit": "σ",
                        "label": f"Sentiment {b['zone']} · Research Platform", "detail": f"percentile {(r.get('rp') or {}).get('pct')}",
                        "asof": (d.get("asof") or "")[:16], "url": f"{HUB_UI}infos?z={b['zone']}"}
            v = r.get("feed_rel")
            if v is None:
                return {**out, "ok": False, "label": f"News {b['zone']}", "error": "pas de dépêche sur la fenêtre"}
            return {**out, "ok": True, "value": float(v), "signal": float(v), "label": f"Sentiment {b['zone']} · fil",
                    "detail": f"{r.get('n')} dépêches, lecture {r.get('reading')}", "asof": (d.get("asof") or "")[:16],
                    "url": f"{HUB_UI}infos?z={b['zone']}"}
        # release
        d = _view("macro")
        q = b["q"].lower()
        evs = [e for e in d.get("events") or [] if e.get("ccy") == b["ccy"] and e.get("actual") is not None
               and (q in str(e.get("title") or "").lower() or q in str(e.get("title_fr") or "").lower())] if d.get("ok") else []
        if not evs:
            return {**out, "ok": False, "label": f"{b['ccy']} « {b['q']} »", "error": "aucune publication récente de ce titre"}
        scored = [x for x in evs if x.get("sigma") is not None or x.get("forecast") is not None]
        e = max(scored or evs, key=lambda x: x.get("t") or "")   # un chiffre avec consensus d'abord
        sg = e.get("sigma")
        lab = f"{b['ccy']} {e.get('title_fr') or e.get('title')}"
        det = f"{e.get('actual')}{e.get('unit') or ''} contre {e.get('forecast')} attendu · {e.get('period') or ''}".strip(" ·")
        if sg is None:
            sv = None if e.get("forecast") is None else float(e["actual"]) - float(e["forecast"])
            return {**out, "ok": sv is not None, "value": sv, "signal": sv, "band": 0.0, "unit": e.get("unit") or "",
                    "label": lab, "detail": det, "asof": (e.get("t") or "")[:16], "url": f"{HUB_UI}macro",
                    **({} if sv is not None else {"error": "ni consensus ni σ"})}
        return {**out, "ok": True, "value": float(sg), "signal": float(sg), "label": lab, "detail": det,
                "asof": (e.get("t") or "")[:16], "url": f"{HUB_UI}macro"}
    except Exception as e:
        return {**out, "ok": False, "label": t, "error": f"{type(e).__name__}: {e}"[:200]}


def judge(f: dict, state: str | None, expect: dict | None) -> tuple[str, str]:
    """(statut, raison) : tenu | rompu | inconnu."""
    if not f.get("ok") or f.get("value") is None:
        return "inconnu", f.get("error") or "fait indisponible"
    v = f["value"]
    if expect:
        ok = {">": v > expect["value"], "<": v < expect["value"], ">=": v >= expect["value"], "<=": v <= expect["value"]}[expect["op"]]
        return ("tenu" if ok else "rompu"), f"{_fmt(v)} {expect['op']} {_fmt(expect['value'])} attendu"
    if state not in ("up", "down", "flat"):
        return "inconnu", "aucun état affirmé (↑ ↓ =) ni seuil"
    s, band = f["signal"], f.get("band") or 0.0
    obs = "up" if s > band else "down" if s < -band else "flat"
    word = {"up": "hausse", "down": "baisse", "flat": "neutre"}
    return ("tenu" if obs == state else "rompu"), f"affirmé {word[state]}, observé {word[obs]} ({_fmt(v)})"


def _fmt(v) -> str:
    return f"{v:+.2f}".replace(".", ",") if isinstance(v, (int, float)) and abs(v) < 10 else f"{v:+.1f}".replace(".", ",")


# ---------------------------------------------------------------- évaluation d'une carte


def evaluate(doc: dict) -> dict:
    """Maillons vivants de la carte et verdict d'ensemble (aucune note : des comptes)."""
    meta = doc.get("analysis") or {}
    links = []
    for n in doc.get("nodes") or []:
        h = n.get("horacle") or {}
        if not h.get("bind"):
            continue
        f = fact(h["bind"])
        st, why = judge(f, h.get("state"), h.get("expect"))
        links.append({"node": n["id"], "name": _name(n), "state": h.get("state"), "expect": h.get("expect"),
                      "bind": h["bind"], "fact": f, "status": st, "why": why,
                      "invalidates": n["id"] in (meta.get("invalidation_nodes") or [])})
    n = {k: sum(1 for x in links if x["status"] == k) for k in ("tenu", "rompu", "inconnu")}
    broken_inv = [x for x in links if x["invalidates"] and x["status"] == "rompu"]
    verdict = ("invalidée" if broken_inv else "à revoir" if n["rompu"] else "tenue" if n["tenu"] else
               "sans maillon vivant" if not links else "en attente des faits")
    return {"ok": True, "links": links, "counts": n, "verdict": verdict, "meta": meta or None,
            "checked_at": datetime.now(UTC).isoformat(timespec="seconds")}


def _name(n: dict) -> str:
    t = re.sub(r"[#*_`>\[\]]", "", n.get("text") or n.get("label") or n["id"]).replace("\n", " ").strip()
    return t[:90]


def context(m: dict) -> str:
    """Rendu pour un LLM : fiche, maillons numérotés L1… avec valeur et état, puis la carte (causal_maps.to_text)."""
    from . import causal_maps
    doc = m["doc"]
    ev = evaluate(doc)
    meta = doc.get("analysis") or {}
    out = [f"Analyse « {m['title']} » (carte {m['id']}, v{m['version']}, {str(m.get('updated_at') or '')[:16]})"]
    if meta.get("question"):
        out.append(f"Question : {meta['question']}")
    if meta.get("expressions"):
        out.append("Expressions : " + ", ".join(f"{e['instrument']} {e.get('direction') or ''}".strip() for e in meta["expressions"]))
    for k, lab in (("trigger", "Déclencheur"), ("priced", "Pricé contre nous")):
        if meta.get(k):
            out.append(f"{lab} : {meta[k]}")
    me = meta.get("measure") or {}
    if me:
        out.append("Niveaux : " + " · ".join(f"{lab} {me[k]:g}" for k, lab in (("entry", "entrée"), ("target", "cible"), ("stop", "invalidation"))
                                              if me.get(k) is not None) + f" ({me.get('name') or 'mesure'})")
    if meta.get("horizon_date"):
        out.append(f"Échéance : {meta['horizon_date']}")
    if meta.get("invalidation"):
        out.append(f"Invalidation : {meta['invalidation']}")
    br = meta.get("base_rate")
    if br and br.get("p") is not None:
        out.append(f"Taux de base conditionnel : {br['p']:.0%} sur {int(br.get('n') or 0)} cas (sans condition "
                   f"{(br.get('p0') or 0):.0%}, intervalle {(br.get('lo') or 0):.0%}–{(br.get('hi') or 0):.0%}) · {br.get('method') or ''}")
    out.append(f"Verdict des maillons vivants : {ev['verdict']} ({ev['counts']['tenu']} tenus, {ev['counts']['rompu']} rompus, "
               f"{ev['counts']['inconnu']} inconnus), relu {ev['checked_at'][:16]} UTC")
    for i, x in enumerate(ev["links"], 1):
        f = x["fact"]
        out.append(f"- L{i} [{x['node']}] {x['name']} ← {f.get('label')} = "
                   + (f"{_fmt(f['value'])} {f.get('unit') or ''} ({f.get('detail') or ''}, {f.get('asof') or ''})" if f.get("ok") else f"inconnu : {f.get('error')}")
                   + f" → {x['status'].upper()} : {x['why']}" + (" · porte l'invalidation" if x["invalidates"] else ""))
    out.append("")
    out.append(causal_maps.to_text(doc, m["title"], m))
    out.append("Règle : ne citer que les maillons L… et les sources ci-dessus ; aucun autre chiffre.")
    return "\n".join(out)


def cites(kind: str, key: str) -> list[dict]:
    """Analyses dont un maillon lit ce fait (liens retour du Hub : un symbole, un contrat COT, une zone)."""
    from . import causal_maps
    key = _sym(key)
    out = []
    for m in causal_maps.list_maps(docs=True)["maps"]:
        hits = []
        for n in m["doc"]["nodes"]:
            b = (n.get("horacle") or {}).get("bind") or {}
            vals = {b.get("symbol"), b.get("code"), b.get("ccy"), b.get("zone")}
            if (not kind or b.get("type") == kind) and key in vals:
                hits.append(_name(n))
        meta = m["doc"].get("analysis") or {}
        if not hits and key in {e["instrument"] for e in meta.get("expressions") or []}:
            hits.append("expression de l'analyse")
        if hits:
            out.append({"id": m["id"], "title": m["title"], "question": meta.get("question"), "status": meta.get("status"),
                        "nodes": hits[:6], "url": f"http://127.0.0.1:8700/#macro/recherche/{m['id']}"})
    return out


def board() -> dict:
    """Toutes les analyses (cartes avec fiche ou maillons vivants) et leur verdict."""
    from . import causal_maps
    rows = []
    for m in causal_maps.list_maps(docs=True)["maps"]:
        doc = m.pop("doc")
        if not doc.get("analysis") and not any((n.get("horacle") or {}).get("bind") for n in doc["nodes"]):
            continue
        ev = evaluate(doc)
        rows.append({**m, "analysis": doc.get("analysis"), "verdict": ev["verdict"], "links": ev["counts"]})
    return {"ok": True, "analyses": rows}


# ---------------------------------------------------------------- confiance et risque (docs/CONFIANCE_RISQUE.md)
# Une mesure, pas une règle : les poids sont un point de départ, à recalibrer sur le bilan des thèses closes
# (score de Brier, Macro › Bilan) dès une trentaine de cas.

SHRINK_K = 20          # taux de base : rétréci vers le taux sans condition, comme s'il valait K cas de plus
LINK_W = 0.12          # pas en log-cote d'un maillon tenu ou rompu, × la force de sa preuve
PRICE_W = 0.06         # le maillon « cours de l'instrument » (déjà en partie dans le taux de base)
EVID_W = 0.05          # pas d'une preuve retenue, × son poids (1 à 3)
SHIFT_MAX = 0.75       # déplacement maximal dû aux preuves (≈ ±18 points autour de 50 %)
INVALID_CAP = 0.25     # un maillon d'invalidation rompu plafonne la confiance
PROOF_F = {"valide": 1.0, "documente": 0.7, "hypothese": 0.4}
COT_OF = {"EUR": "E6", "GBP": "B6", "AUD": "A6", "NZD": "N6", "CAD": "D6", "CHF": "S6", "JPY": "J6", "MXN": "M6",
          "ZAR": "T6", "USD": "DX", "XAUUSD": "GC", "XAGUSD": "SI", "WTIUSD": "CL", "BRENT": "BZ", "COPPER": "HG",
          "NATGAS": "NG", "SPX": "ES", "US500": "ES", "NAS100": "NQ", "US30": "YM"}
CB_RX = re.compile(r"interest rate decision|rate decision|monetary policy|cash rate|policy rate|ocr|fomc|press conference|bank rate", re.IGNORECASE)


def _logit(p: float) -> float:
    p = min(0.99, max(0.01, p))
    return float(np.log(p / (1 - p)))


def _sigmoid(x: float) -> float:
    return float(1 / (1 + np.exp(-x)))


def _proof_of(doc: dict, nid: str) -> str | None:
    best = None
    for e in doc.get("edges") or []:
        h = e.get("horacle") or {}
        if h.get("sign") and nid in (e["fromNode"], e["toNode"]) and (
                best is None or PROOF_F.get(h.get("proof"), 0.4) > PROOF_F.get(best, 0.4)):
            best = h.get("proof") or "hypothese"
    return best


def _zones(doc: dict, meta: dict) -> set[str]:
    z = set()
    for e in meta.get("expressions") or []:
        s = e["instrument"]
        if re.fullmatch(r"[A-Z]{6}", s) and s[:3] in COT_OF and s[3:] in COT_OF:
            z |= {s[:3], s[3:]}
        elif s.endswith("USD") or s in ("WTIUSD", "BRENT"):
            z.add("USD")
    for n in doc.get("nodes") or []:
        b = (n.get("horacle") or {}).get("bind") or {}
        z |= {b.get("ccy"), b.get("zone")} - {None}
    return z


def _crowding(meta: dict) -> tuple[float | None, str]:
    """Encombrement du positionnement dans le sens de la thèse (0 : personne, 100 : tout le monde y est déjà)."""
    cot = _view("cot")
    pct = {r["code"]: r.get("pct") for r in cot.get("rows") or []} if cot.get("ok") else {}
    vals, why = [], []
    for e in meta.get("expressions") or []:
        d = 1 if e.get("direction") == "long" else -1 if e.get("direction") == "short" else 0
        s = e["instrument"]
        if not d:
            continue
        legs = [(s[:3], 1), (s[3:], -1)] if re.fullmatch(r"[A-Z]{6}", s) and s[:3] in COT_OF and s[3:] in COT_OF else [(s, 1)]
        for leg, sgn in legs:
            p = pct.get(COT_OF.get(leg, ""))
            if p is None:
                continue
            vals.append(max(0.0, min(100.0, (p - 50) * 2 * d * sgn)))
            why.append(f"{leg} {COT_OF[leg]} centile {p:.0f}")
    return (sum(vals) / len(vals) if vals else None), ", ".join(why)


def _events(doc: dict, meta: dict) -> tuple[float | None, list[str]]:
    from .bridges import live as live_bridge
    zones = _zones(doc, meta)
    try:
        h = date.fromisoformat(meta["horizon_date"]) if meta.get("horizon_date") else None
    except ValueError:
        h = None
    days = max(1, min(21, (h - date.today()).days + 1)) if h else 14
    try:
        cal = live_bridge.calendar(days_back=0, days_ahead=days)
    except Exception:  # calendrier muet : composante absente
        return None, []
    if not cal.get("ok") or not zones:
        return None, []
    hits, n = [], 0.0
    for e in cal.get("events") or []:
        if e.get("released") or e.get("importance_label") != "fort" or e.get("ccy") not in zones:
            continue
        cb = bool(CB_RX.search(e.get("title") or ""))
        n += 2 if cb else 1
        if len(hits) < 8:
            hits.append(f"{datetime.fromtimestamp(e['ts'], UTC):%d/%m} {e.get('ccy')} {e.get('title')}")
    return min(100.0, n * 7.5), hits


def assess(m: dict, ev: dict | None = None) -> dict:
    """Indice de confiance (probabilité que la thèse soit gagnée à l'échéance) et risque (faible, moyen, élevé),
    chacun avec sa décomposition. Aucune règle de décision : une mesure à confronter au bilan."""
    from . import evidence
    doc = m["doc"]
    meta = doc.get("analysis") or {}
    ev = ev or evaluate(doc)
    br = meta.get("base_rate") or {}
    parts = []
    if br.get("p") is not None:
        p, n = br["p"], max(0.0, br.get("n") or 0)
        p0 = br.get("p0") if br.get("p0") is not None else 0.5
        prior = (p * n + p0 * SHRINK_K) / (n + SHRINK_K)
        parts.append({"what": f"taux de base {p:.0%} sur {int(n)} cas, rétréci vers {p0:.0%}", "value": round(prior, 3)})
    else:
        prior = 0.5
        parts.append({"what": "pas de taux de base : 50 %", "value": 0.5})
    shift = 0.0
    for x in ev["links"]:
        if x["status"] == "inconnu":
            continue
        s = 1 if x["status"] == "tenu" else -1
        if x["bind"]["type"] == "price":
            w, how = PRICE_W, "cours"
        else:
            pr = _proof_of(doc, x["node"]) or "hypothese"
            w, how = LINK_W * PROOF_F.get(pr, 0.4), pr
        shift += s * w
        parts.append({"what": f"maillon {x['status']} · {x['name'][:60]} ({how})", "logit": round(s * w, 3)})
    for e in evidence.rows(m["id"], "retenue") if m.get("id") else []:
        s = 1 if e["side"] == "POUR" else -1
        shift += s * EVID_W * e["weight"]
        parts.append({"what": f"preuve {e['side']} ({e['kind_label']}, poids {e['weight']}) · {e['fact'][:60]}", "logit": round(s * EVID_W * e["weight"], 3)})
    clamped = max(-SHIFT_MAX, min(SHIFT_MAX, shift))
    p = _sigmoid(_logit(prior) + clamped)
    capped = any(x["invalidates"] and x["status"] == "rompu" for x in ev["links"])
    if capped:
        p = min(p, INVALID_CAP)
    conf = {"p": round(p, 3), "pct": round(p * 100), "prior": round(prior, 3), "shift": round(clamped, 3),
            "raw_shift": round(shift, 3), "capped": capped, "parts": parts,
            "basis": (f"{'taux de base rétréci' if br.get('p') is not None else 'a priori 50 %'} {prior:.0%}, "
                      f"maillons et preuves {clamped:+.2f} en log-cote" + (", plafonnée : invalidation rompue" if capped else ""))}

    comp = {}
    ex = (meta.get("expressions") or [{}])[0].get("instrument") if meta.get("expressions") else None
    mk = _row("markets", "symbol", ex) if ex else None
    if mk and mk.get("vol21_p") is not None:
        comp["volatilité"] = {"score": float(mk["vol21_p"]), "why": f"vol. 21 j {mk.get('vol21')} %, centile {mk['vol21_p']:.0f} sur un an ({ex})"}
    ev_s, ev_list = _events(doc, meta)
    if ev_s is not None:
        comp["événements"] = {"score": ev_s, "why": (f"{len(ev_list)} publication(s) forte(s) avant l'échéance : " + " ; ".join(ev_list)) if ev_list else "aucune publication forte avant l'échéance"}
    cr, cr_why = _crowding(meta)
    if cr is not None:
        comp["positionnement"] = {"score": cr, "why": f"encombrement dans le sens de la thèse : {cr_why}"}
    causal = [e for e in doc.get("edges") or [] if (e.get("horacle") or {}).get("sign")]
    hyp = sum(1 for e in causal if (e["horacle"].get("proof") or "hypothese") == "hypothese") / len(causal) if causal else 1.0
    unk = ev["counts"]["inconnu"] / len(ev["links"]) if ev["links"] else 1.0
    nb = br.get("n") or 0
    small = 1.0 if br.get("p") is None or nb < 30 else 0.5 if nb < 60 else 0.0
    comp["fragilité"] = {"score": round(100 * (0.5 * hyp + 0.25 * unk + 0.25 * small), 1),
                         "why": f"{hyp:.0%} des liens causaux en hypothèse, {unk:.0%} des maillons inconnus, taux de base sur {int(nb)} cas"}
    score = sum(c["score"] for c in comp.values()) / len(comp)
    level = "faible" if score < 35 else "moyen" if score < 60 else "élevé"
    risk = {"score": round(score, 1), "level": level, "components": comp}
    return {"ok": True, "confidence": conf, "risk": risk}


# ---------------------------------------------------------------- analyse → thèse


def thesis_payload(m: dict, body: dict) -> dict:
    """Charge d'une thèse macro (analyses.validate_macro) tirée de l'analyse : question, invalidation, expressions,
    échéance, déclencheur, pricé, taux de base, niveaux de la fiche, registre POUR / CONTRE des maillons, sources."""
    doc, meta = m["doc"], m["doc"].get("analysis") or {}
    ev = evaluate(doc)
    subj = body.get("subject") or meta.get("thesis_subject") or re.sub(r"[^A-Z0-9]+", "-", unicodedata.normalize("NFKD", m["title"]).encode("ascii", "ignore").decode().upper()).strip("-")[:40]
    rows = []
    for x in ev["links"]:
        if x["status"] == "inconnu":
            continue
        f = x["fact"]
        rows.append({"side": "POUR" if x["status"] == "tenu" else "CONTRE", "weight": 2, "priced": "partiel",
                     "reason": f"{x['name']} : {f.get('label')} {_fmt(f['value'])} {f.get('unit') or ''} ({x['why']})"[:600],
                     "category": FACTS[x["bind"]["type"]]["label"], "ref": f"carte {m['id']} · {x['node']}", "date": str(f.get("asof") or "")[:10]})
    # notes de la carte qui commencent par « Pour : » ou « Contre : » : preuves écrites (articles, positionnement)
    for n in doc["nodes"]:
        h = n.get("horacle") or {}
        mt = re.match(r"\s*(pour|contre)\s*:\s*(.+)", n.get("text") or "", re.IGNORECASE | re.DOTALL) if h.get("kind") == "note" else None
        if mt:
            rows.append({"side": mt.group(1).upper(), "weight": 1, "priced": "partiel", "reason": mt.group(2).strip()[:600],
                         "category": "source", "ref": f"carte {m['id']} · {n['id']}", "date": ev["checked_at"][:10]})
    macro = {"question": meta.get("question") or m["title"], "domain": body.get("domain"), "form": body.get("form") or "maintien",
             "invalidation": meta.get("invalidation"), "expressions": meta.get("expressions") or [],
             "zones": sorted({x["bind"].get("ccy") or x["bind"].get("zone") for x in ev["links"]} - {None})}
    if body.get("expected"):
        macro["expected"] = body["expected"]
    macro.update({k: meta[k] for k in ("trigger", "priced", "measure", "base_rate") if meta.get(k)})
    sc = assess(m, ev)
    conf, risk = sc["confidence"], sc["risk"]
    macro["confidence"] = max(1, min(99, conf["pct"]))
    macro["confidence_basis"] = conf["basis"][:400]
    macro["risk"] = risk["level"]
    macro["risk_basis"] = (f"score {risk['score']:.0f}/100 : " + " ; ".join(
        f"{k} {v['score']:.0f}" for k, v in risk["components"].items()))[:600]
    # ce qui changerait cette vue : les maillons d'invalidation et l'invalidation écrite
    wc = [f"Si ce maillon se retourne : {x['name']} (aujourd'hui {x['why']})" for x in ev["links"] if x["invalidates"]][:5]
    if meta.get("invalidation"):
        wc.append(meta["invalidation"])
    if wc:
        macro["would_change"] = [w[:300] for w in wc]
    from . import evidence
    rows += evidence.as_pros_cons(m["id"])
    hub_refs = []
    for x in ev["links"]:
        b = x["bind"]
        t = {"price": "chart", "trend": "trend", "cot": "cot", "release": "calendar", "surprise": "calendar", "news": "news"}[b["type"]]
        sym, q = b.get("symbol"), None
        if b["type"] == "cot":
            sym = None
            q = b["code"]
        elif b["type"] in ("release", "surprise", "news"):
            q = f"{b.get('ccy') or b.get('zone')} {b.get('q') or ''}".strip()
        if len(hub_refs) < 12:
            hub_refs.append({"type": t, "symbol": sym, "q": q, "note": x["name"][:300]})
    srcs = [{"title": f"Analyse « {m['title']} » (carte causale v{m['version']})", "url": f"#macro/recherche/{m['id']}", "origin": "UMAMI"}]
    for n in doc["nodes"]:
        if n["type"] == "link":
            srcs.append({"title": (n["horacle"].get("title") or n["horacle"].get("ref") or "")[:400], "url": n["url"], "origin": "carte"})
    # thèse déjà ouverte : le registre grandit sans se répéter (même maillon, même sens, déjà inscrit)
    from . import analyses
    prev = analyses.last_macro(subj) if analyses.SUBJECT.match(subj) else None
    seen = {(r.get("ref"), r.get("side")) for r in (prev or {}).get("pros_cons") or []}
    rows = [r for r in rows if (r["ref"], r["side"]) not in seen]
    return {"kind": analyses.MACRO_THESIS, "subject": subj, "decision": "OUVERTE", "macro": macro, "horizon_date": meta.get("horizon_date"),
            "pros_cons": rows, "sources": srcs[:200], "hub": hub_refs, "agent": body.get("agent") or "léo",
            "summary": (f"Née de l'analyse « {m['title']} » : {ev['counts']['tenu']} maillon(s) tenu(s), "
                        f"{ev['counts']['rompu']} rompu(s) au {ev['checked_at'][:10]} ; verdict {ev['verdict']}.")}


# ---------------------------------------------------------------- veille : un maillon qui casse = une alerte


def _state_load() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        return {}


def watch() -> dict:
    """Réévalue toutes les analyses ; un maillon passé de tenu à rompu (ou rétabli) dépose une alerte."""
    from . import causal_maps
    prev, cur, alerts = _state_load(), {}, []
    for m in causal_maps.list_maps(docs=True)["maps"]:
        doc = m["doc"]
        if not any((n.get("horacle") or {}).get("bind") for n in doc["nodes"]):
            continue
        ev = evaluate(doc)
        cur[m["id"]] = {}
        for x in ev["links"]:
            if x["status"] == "inconnu":
                cur[m["id"]][x["node"]] = (prev.get(m["id"]) or {}).get(x["node"])
                continue
            cur[m["id"]][x["node"]] = x["status"]
            was = (prev.get(m["id"]) or {}).get(x["node"])
            if was and was != x["status"]:
                broke = x["status"] == "rompu"
                alerts.append({"id": f"analysis:{m['id']}:{x['node']}:{x['status']}:{datetime.now(UTC):%Y%m%d%H}",
                               "ts": time.time(), "source": "Analyse", "kind": "analysis",
                               "title": (f"Maillon {'rompu' if broke else 'rétabli'} · {m['title']} : {x['name']} "
                                         f"({x['why']})" + (" · porte l'invalidation" if x["invalidates"] and broke else "")),
                               "tags": ["analyse", "rompu" if broke else "rétabli"] + (["invalidation"] if x["invalidates"] and broke else []),
                               "url": f"#macro/recherche/{m['id']}", "data": {"map": m["id"], "node": x["node"], "fact": x["fact"]}})
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(cur, ensure_ascii=False))
    except OSError as e:
        log.warning("état de la veille des analyses non écrit : %s", e)
    n = store.add_alerts(alerts) if alerts else 0
    return {"ok": True, "maps": len(cur), "alerts": n}


def catalog() -> dict:
    """Ce qu'un maillon peut lire : types de faits, sens de « up », valeurs possibles (symboles, contrats, zones)."""
    mk, cot = _view("markets"), _view("cot")
    return {"ok": True, "facts": FACTS, "horizons": H_LABEL, "ops": OPS, "zones": ZONES,
            "symbols": [r["symbol"] for r in mk.get("rows") or []] if mk.get("ok") else [],
            "cot": [{"code": r["code"], "name": r.get("name")} for r in cot.get("rows") or []] if cot.get("ok") else []}
