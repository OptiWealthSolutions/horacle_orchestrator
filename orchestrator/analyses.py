"""Mémoire des analyses macro (doctrine `docs/DOCTRINE_ANALYSE.md`, §11).

Les LLM enregistrent chaque analyse (y compris « pas de thèse ») et lisent la mémoire avant la suivante : dernières
analyses de l'instrument, de ses voisins de devise, dernier daily, points de suivi ouverts, mouvement du cours depuis.
Ici, aucun chiffre de marché n'est produit : le cours vient du Hub (barre 1d) ; seuls le solde du tableau POUR /
CONTRE (règle §8 de la doctrine) et le mouvement signé depuis l'analyse sont calculés.
"""

from __future__ import annotations

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime

from . import store
from .bridges import desk

log = logging.getLogger(__name__)

KINDS = ("daily", "weekly", "these", "revue")
MACRO_KINDS = ("daily", "weekly")  # notes générales : sans instrument, lues dans les onglets Daily et Weekly macro
DECISIONS = ("PRENDRE", "ATTENDRE", "NE_PAS_PRENDRE", "PAS_DE_THESE")
CONVICTIONS = ("faible", "moyenne", "forte")
REVIEWS = ("acceptee", "a_reprendre", "rejetee")
SIDES = ("POUR", "CONTRE")
PRICED = {"non": 1.0, "partiel": 0.5, "oui": 0.0}
WATCH_KINDS = ("falsification", "catalyseur", "confirmation", "autre")
# statuts de la doctrine (§11) → statuts stockés
WATCH_ALIASES = {"CONFIRME": "confirmed", "INFIRME": "invalidated", "EN_ATTENTE": "pending", "CADUC": "expired",
                 "ABANDONNE": "dropped"}
BALANCE_MIN = 3  # doctrine §8 : PRENDRE exige un solde d'au moins 3, sans veto
MAX_BODY = 200_000
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SYMBOL = re.compile(r"^[A-Z0-9]{3,10}$")


class Invalid(ValueError):
    """Charge refusée : le message dit quel champ et pourquoi."""


def _norm(v: str | None) -> str:
    """« Ne pas prendre » → NE_PAS_PRENDRE ; « thèse » → THESE ; « acceptée » → ACCEPTEE."""
    s = str(v or "").strip().upper()
    for a, b in (("É", "E"), ("È", "E"), ("Ê", "E"), ("À", "A"), ("Ç", "C")):
        s = s.replace(a, b)
    return re.sub(r"[\s\-/]+", "_", s)


def _choice(v, allowed: tuple, name: str, required: bool = False) -> str | None:
    if v in (None, ""):
        if required:
            raise Invalid(f"{name} manquant")
        return None
    n = _norm(v)
    for a in allowed:
        if _norm(a) == n:
            return a
    raise Invalid(f"{name} : une valeur parmi {', '.join(allowed)}")


def _num(v, name: str) -> float | None:
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        raise Invalid(f"{name} : nombre attendu") from None


def _text(v, name: str, limit: int) -> str | None:
    if v in (None, ""):
        return None
    s = str(v).strip()
    if len(s) > limit:
        raise Invalid(f"{name} : {limit} caractères au plus")
    return s


def symbol(v) -> str | None:
    if v in (None, ""):
        return None
    s = str(v).upper().replace("/", "").strip()
    if not SYMBOL.match(s):
        raise Invalid("instrument invalide (ex. USDCAD, XAUUSD, NAS100)")
    return s


def pros_cons(rows) -> list[dict]:
    """Lignes du tableau final (doctrine §8). Poids 1 à 3 ou « veto » ; déjà pricé : non / partiel / oui."""
    if rows in (None, ""):
        return []
    if not isinstance(rows, list) or len(rows) > 60:
        raise Invalid("pros_cons : liste de 60 lignes au plus")
    out = []
    for i, r in enumerate(rows, 1):
        if not isinstance(r, dict):
            raise Invalid(f"pros_cons ligne {i} : objet attendu")
        reason = _text(r.get("reason"), f"pros_cons ligne {i} raison", 600)
        if not reason:
            raise Invalid(f"pros_cons ligne {i} : raison manquante")
        side = _choice(r.get("side"), SIDES, f"pros_cons ligne {i} sens", required=True)
        w = r.get("weight")
        if str(w).strip().lower() == "veto":
            weight = "veto"
        else:
            weight = _num(w, f"pros_cons ligne {i} poids")
            if weight not in (1, 2, 3):
                raise Invalid(f"pros_cons ligne {i} : poids 1, 2, 3 ou « veto »")
            weight = int(weight)
        priced = str(r.get("priced") or "non").strip().lower()
        if weight != "veto" and priced not in PRICED:
            raise Invalid(f"pros_cons ligne {i} : déjà pricé = non, partiel ou oui")
        out.append({"reason": reason, "side": side, "weight": weight, "priced": None if weight == "veto" else priced,
                    "category": _text(r.get("category"), "catégorie", 80), "horizon": _text(r.get("horizon"), "horizon", 40),
                    "ref": _text(r.get("ref"), "renvoi", 80)})
    return out


def balance(rows: list[dict]) -> dict:
    """Solde du tableau final selon la doctrine (§8) : poids × pricing (non 1, partiel ½, oui 0), POUR − CONTRE."""
    pro = sum(r["weight"] * PRICED[r["priced"]] for r in rows if r["weight"] != "veto" and r["side"] == "POUR")
    con = sum(r["weight"] * PRICED[r["priced"]] for r in rows if r["weight"] != "veto" and r["side"] == "CONTRE")
    veto = any(r["weight"] == "veto" and r["side"] == "CONTRE" for r in rows)
    return {"pro": pro, "con": con, "balance": round(pro - con, 2), "veto": veto}


def _watch(rows) -> list[dict]:
    if rows in (None, ""):
        return []
    if not isinstance(rows, list) or len(rows) > 20:
        raise Invalid("watch : liste de 20 points au plus")
    out = []
    for i, w in enumerate(rows, 1):
        w = {"text": w} if isinstance(w, str) else w
        if not isinstance(w, dict):
            raise Invalid(f"watch point {i} : texte ou objet attendu")
        text = _text(w.get("text"), f"watch point {i}", 400)
        if not text:
            raise Invalid(f"watch point {i} : texte manquant")
        due = _text(w.get("due"), "échéance", 10)
        if due and not DATE.match(due):
            raise Invalid(f"watch point {i} : échéance AAAA-MM-JJ")
        out.append({"text": text, "due": due, "kind": _choice(w.get("kind"), WATCH_KINDS, f"watch point {i} type")})
    return out


def _resolve(rows) -> list[dict]:
    if rows in (None, ""):
        return []
    if not isinstance(rows, list) or len(rows) > 50:
        raise Invalid("resolve : liste attendue")
    out = []
    for i, r in enumerate(rows, 1):
        if not isinstance(r, dict) or not isinstance(r.get("id"), int):
            raise Invalid(f"resolve {i} : objet {{id, status, resolution}} attendu")
        if not store.watch_item(r["id"]):
            raise Invalid(f"resolve {i} : point de suivi {r['id']} inconnu")
        status = WATCH_ALIASES.get(_norm(r.get("status")))
        status = status or _choice(r.get("status"), store.WATCH_STATUS[1:], f"resolve {i} statut", required=True)
        out.append({"id": r["id"], "status": status, "resolution": _text(r.get("resolution"), "résolution", 600)})
    return out


def levels(v, direction: str | None) -> dict | None:
    """Niveaux d'une thèse née de l'analyse (plan, étape 3) : entrée (et zone), stop, objectifs 1 et 2.

    Contrôles : nombres positifs, stop du bon côté de l'entrée, objectifs au-delà de l'entrée dans le sens du trade.
    """
    if v in (None, "", {}):
        return None
    if not isinstance(v, dict):
        raise Invalid("levels : objet {entry, entry_low, entry_high, stop, tp1, tp2, basis} attendu")
    if direction not in ("long", "short"):
        raise Invalid("levels : direction long ou short obligatoire")
    out = {}
    for k in ("entry", "entry_low", "entry_high", "stop", "tp1", "tp2"):
        x = _num(v.get(k), f"levels.{k}")
        if x is not None and not x > 0:
            raise Invalid(f"levels.{k} : doit être positif")
        out[k] = x
    for k in ("entry", "stop", "tp1"):
        if out[k] is None:
            raise Invalid(f"levels.{k} manquant")
    sgn = 1 if direction == "long" else -1
    if (out["entry"] - out["stop"]) * sgn <= 0:
        raise Invalid("levels : le stop doit être sous l'entrée pour un achat, au-dessus pour une vente")
    for k in ("tp1", "tp2"):
        if out[k] is not None and (out[k] - out["entry"]) * sgn <= 0:
            raise Invalid(f"levels.{k} : doit être au-delà de l'entrée dans le sens du trade")
    if (out["entry_low"] is None) != (out["entry_high"] is None):
        raise Invalid("levels : entry_low et entry_high vont ensemble")
    out["r1"] = round((out["tp1"] - out["entry"]) / (out["entry"] - out["stop"]), 2)
    out["basis"] = _text(v.get("basis"), "levels.basis", 400)
    return out


def _sources(rows) -> list[dict]:
    if rows in (None, ""):
        return []
    if not isinstance(rows, list) or len(rows) > 200:
        raise Invalid("sources : liste de 200 au plus")
    out = []
    for i, r in enumerate(rows, 1):
        r = {"title": r} if isinstance(r, str) else r
        if not isinstance(r, dict):
            raise Invalid(f"source {i} : texte ou objet attendu")
        out.append({"n": _text(r.get("n") or i, "n", 10), "title": _text(r.get("title"), "titre", 400),
                    "url": _text(r.get("url"), "url", 1000), "date": _text(r.get("date"), "date", 40),
                    "origin": _text(r.get("origin") or r.get("source"), "origine", 120)})
    return out


def validate(b: dict) -> tuple[dict, list[dict], list[dict]]:
    """Charge d'un enregistrement → (analyse, points de suivi, points revus). Lève Invalid."""
    kind = _choice(b.get("kind"), KINDS, "kind", required=True)
    instr = symbol(b.get("instrument"))
    if kind not in MACRO_KINDS and not instr:
        raise Invalid("instrument manquant (seuls un daily et un weekly peuvent s'en passer)")
    decision = _choice(b.get("decision"), DECISIONS, "decision", required=True)
    direction = str(b.get("direction") or "").strip().lower() or None
    if direction and direction not in ("long", "short"):
        direction = "long" if desk.is_long(direction) else "short" if re.search(r"bear|short|vente|baiss", direction) else None
        if direction is None:
            raise Invalid("direction : long ou short")
    if decision == "PRENDRE" and not direction:
        raise Invalid("direction obligatoire pour PRENDRE")
    rows = pros_cons(b.get("pros_cons"))
    bal = balance(rows) if rows else None
    warnings = []
    if decision == "PRENDRE":
        if not rows:
            warnings.append("PRENDRE sans tableau POUR / CONTRE")
        elif bal["veto"]:
            warnings.append("PRENDRE malgré un veto (doctrine §8 : NE PAS PRENDRE)")
        elif bal["balance"] < BALANCE_MIN:
            warnings.append(f"PRENDRE avec un solde de {bal['balance']:g} (doctrine §8 : au moins {BALANCE_MIN})")
    grade = _num(b.get("grade"), "grade")
    if grade is not None and not 0 <= grade <= 100:
        raise Invalid("grade : note du contradicteur sur 100")
    review = _choice(b.get("review"), REVIEWS, "review")
    if decision == "PRENDRE" and grade is not None and grade < 75:
        warnings.append(f"PRENDRE avec une note de {grade:g} (doctrine §10 : 75 au moins)")
    body = b.get("body_md")
    if body is not None and len(str(body)) > MAX_BODY:
        raise Invalid(f"body_md : {MAX_BODY} caractères au plus")
    horizon = _text(b.get("horizon_date"), "horizon_date", 10)
    if horizon and not DATE.match(horizon):
        raise Invalid("horizon_date : AAAA-MM-JJ")
    a = {
        "day": datetime.now(UTC).strftime("%Y-%m-%d"), "kind": kind, "instrument": instr, "direction": direction,
        "decision": decision, "conviction": _choice(b.get("conviction"), CONVICTIONS, "conviction"),
        "balance": bal["balance"] if bal else None, "veto": int(bal["veto"]) if bal else None,
        "grade": grade, "review": review, "regime": _text(b.get("regime"), "regime", 200),
        "verdict": _text(b.get("verdict"), "verdict", 600), "summary": _text(b.get("summary"), "summary", 2000),
        "body_md": str(body) if body else None, "pros_cons": rows, "sources": _sources(b.get("sources")),
        "warnings": warnings, "ef_score": _num(b.get("ef_score"), "ef_score"),
        "model": _text(b.get("model"), "model", 80), "agent": _text(b.get("agent"), "agent", 80),
        "thesis_id": _text(b.get("thesis_id"), "thesis_id", 80), "horizon_date": horizon,
        "trade_id": int(b["trade_id"]) if str(b.get("trade_id") or "").isdigit() else None,
        "levels": levels(b.get("levels"), direction),
    }
    return a, _watch(b.get("watch")), _resolve(b.get("resolve"))


def _price(instr: str | None) -> dict:
    if not instr:
        return {}
    p = desk.price(instr)
    return p if p.get("ok") and p.get("price") is not None else {}


def save(b: dict) -> dict:
    """Valide, date le cours (Hub), relie à l'analyse précédente de l'instrument, enregistre."""
    a, watch, resolve = validate(b)
    prev = store.last_analysis(a["instrument"]) if a["instrument"] else None
    a["parent_id"] = prev["id"] if prev else None
    p = _price(a["instrument"])
    a["price"], a["price_asof"] = p.get("price"), p.get("asof")
    if a["instrument"] and a["ef_score"] is None:
        try:
            ef, _ = desk._edge_finder()
            a["ef_score"] = (desk._scores(ef).get(a["instrument"]) or {}).get("score")
        except Exception as e:  # le Hub absent ne bloque pas l'enregistrement
            log.warning("score Edge Finder illisible pour %s : %s", a["instrument"], e)
    aid = store.add_analysis(a, watch, resolve)
    store.log_event(f"analysis:{a['instrument'] or a['kind']}", "save", True,
                    f"{a['kind']} {a['decision']} {a['direction'] or ''}".strip())
    return {"ok": True, "id": aid, "parent_id": a["parent_id"], "balance": a["balance"], "veto": bool(a["veto"]),
            "warnings": a["warnings"], "price": a["price"], "watch": len(watch), "resolved": len(resolve)}


def move(a: dict, now: dict) -> float | None:
    """Mouvement du cours depuis l'analyse, en %, signé par le sens (positif = l'analyse avait raison)."""
    p0, p1 = a.get("price"), now.get("price")
    if not p0 or p1 is None or a.get("direction") not in ("long", "short"):
        return None
    return round((p1 / p0 - 1) * 100 * (1 if a["direction"] == "long" else -1), 2)


def _now_prices(instruments: set) -> dict:
    instruments = {i for i in instruments if i}
    with ThreadPoolExecutor(4) as ex:
        return dict(zip(instruments, ex.map(_price, instruments)))


def with_moves(rows: list[dict]) -> list[dict]:
    now = _now_prices({r.get("instrument") for r in rows if r.get("price")})
    for r in rows:
        cur = now.get(r.get("instrument")) or {}
        r["price_now"], r["move_pct"] = cur.get("price"), move(r, cur)
    return rows


def neighbours(instr: str) -> list[str]:
    """Instruments de la mémoire qui partagent une devise avec celui-ci (USDCAD → EURCAD, USDJPY…)."""
    mine = set(desk.ccys(instr))
    seen = {r["instrument"] for r in store.analyses(days=30, limit=500) if r.get("instrument")}
    return sorted(i for i in seen if i != instr and mine & set(desk.ccys(i)))


def memory(instr: str | None, days: int = 30) -> dict:
    """Ce qu'un LLM lit avant d'analyser (doctrine §11)."""
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    daily, weekly = store.analyses(kind="daily", limit=1), store.analyses(kind="weekly", limit=1)
    out = {"ok": True, "read_at": time.time(), "instrument": instr, "today": today,
           "last_daily": daily[0] if daily else None, "last_weekly": weekly[0] if weekly else None}
    if not instr:
        out["open_watch"] = store.watch_items()
        return out
    mine = with_moves(store.analyses(instrument=instr, days=days, limit=5))
    near = neighbours(instr)
    watch = store.watch_items(instr)
    out.update({
        "analyses": mine,
        "last_full": store.analysis(mine[0]["id"]) if mine else None,
        "neighbours": with_moves(store.analyses(instruments=near, days=7, limit=10)) if near else [],
        "open_watch": watch,
        "due_watch": [w for w in watch if w.get("due") and w["due"] <= today],
        "price_now": (_now_prices({instr}).get(instr) or {}).get("price"),
        "rules": "Section 0 obligatoire : revoir chaque point de suivi ouvert (confirmé, infirmé, en attente, caduc) "
                 "et le fermer par `resolve` ; changer de décision exige un fait nouveau nommé et daté.",
    })
    return out


POSITION_DAYS = 14  # « Position du jour » : dernière analyse de chaque instrument sur deux semaines


def position(days: int = POSITION_DAYS) -> dict:
    """Ce que la note du jour doit faire résonner : dernière analyse par instrument, points de suivi ouverts.

    Recalculé à chaque lecture : une thèse enregistrée dans la journée apparaît aussitôt sous le daily."""
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    latest: dict[str, dict] = {}
    for r in store.analyses(days=days, limit=500):
        if r.get("instrument") and r["kind"] in ("these", "revue") and r["instrument"] not in latest:
            latest[r["instrument"]] = r
    rank = {d: i for i, d in enumerate(DECISIONS)}  # PRENDRE, ATTENDRE, NE PAS PRENDRE, PAS DE THÈSE
    rows = with_moves(sorted(latest.values(), key=lambda r: (rank.get(r["decision"], 9), r["instrument"])))
    watch = store.watch_items()
    return {"days": days, "today": today, "theses": rows,
            "active": [r for r in rows if r["decision"] in ("PRENDRE", "ATTENDRE")],
            "watch": watch, "due": [w for w in watch if w.get("due") and w["due"] <= today]}


def macro(kind: str, aid: int | None = None) -> dict:
    """Daily ou weekly macro : la note choisie (par défaut la plus récente), l'historique et la position du jour."""
    if kind not in MACRO_KINDS:
        raise Invalid(f"kind : {', '.join(MACRO_KINDS)}")
    notes = store.analyses(kind=kind, limit=60)
    pick = aid or (notes[0]["id"] if notes else None)
    note = store.analysis(pick) if pick else None
    if note and note["kind"] != kind:
        raise Invalid(f"l'analyse {pick} n'est pas un {kind}")
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    return {"ok": True, "kind": kind, "today": today, "note": note,
            "late_days": (date.fromisoformat(today) - date.fromisoformat(notes[0]["day"])).days if notes else None,
            "history": [{k: n.get(k) for k in ("id", "day", "decision", "verdict", "grade")} for n in notes],
            "position": position()}
