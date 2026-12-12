"""Mémoire des analyses macro (daily, weekly, analyses par instrument), reliée aux composants du Hub.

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
from .bridges import desk, hub

log = logging.getLogger(__name__)

KINDS = ("daily", "weekly", "these", "revue", "these_macro")
MACRO_KINDS = ("daily", "weekly")  # notes générales : sans instrument, lues dans les onglets Daily et Weekly macro
MACRO_THESIS = "these_macro"  # thèse sur la macro elle-même (doctrine §15) : un sujet, pas un instrument
DECISIONS = ("PRENDRE", "ATTENDRE", "NE_PAS_PRENDRE", "PAS_DE_THESE")
CONVICTIONS = ("faible", "moyenne", "forte")
REVIEWS = ("acceptee", "a_reprendre", "rejetee")
SIDES = ("POUR", "CONTRE")
PRICED = {"non": 1.0, "partiel": 0.5, "oui": 0.0}
WATCH_KINDS = ("falsification", "catalyseur", "confirmation", "autre")
# statuts de la doctrine (§11) → statuts stockés
WATCH_ALIASES = {"CONFIRME": "confirmed", "INFIRME": "invalidated", "EN_ATTENTE": "pending", "CADUC": "expired",
                 "ABANDONNE": "dropped"}
MAX_BODY = 200_000
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SYMBOL = re.compile(r"^[A-Z0-9]{3,10}$")
# ── thèses macro (doctrine §15) ──
MACRO_DECISIONS = ("OUVERTE", "CLOSE", "PAS_DE_THESE")  # PAS_DE_THESE : idée examinée et écartée
MACRO_STATUS = {"OUVERTE": "ouverte", "CLOSE": "close", "PAS_DE_THESE": "écartée"}
FORMS = ("résolution", "convergence", "maintien")
DOMAINS = ("banques centrales", "inflation", "croissance", "emploi", "taux", "change", "matières premières",
           "géopolitique", "risque", "flux", "budget", "autre")
RISKS = ("faible", "moyen", "élevé")
OUTCOMES = ("gagnée", "perdue", "non concluante")
SUBJECT = re.compile(r"^[A-Z0-9][A-Z0-9-]{2,39}$")
ZONE = re.compile(r"^[A-Z]{2,10}$")
# classe de tickers : EUR/XXX = l'euro contre toutes les devises suivies, XXX/JPY = toutes contre le yen
TICKER_CLASS = re.compile(r"^(?:([A-Z]{3})/XXX|XXX/([A-Z]{3}))$")
MAJORS = ("USD", "EUR", "JPY", "GBP", "CHF", "CAD", "AUD", "NZD")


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
                    "ref": _text(r.get("ref"), "renvoi", 80), "date": _text(r.get("date"), "date du fait", 20)})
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


def _hub_refs(rows) -> list[dict]:
    """Composants du Hub joints à l'analyse : {type: chart | trend | cot | calendar | news, symbol, q, note}."""
    if rows in (None, ""):
        return []
    if not isinstance(rows, list) or len(rows) > 12:
        raise Invalid("hub : liste de 12 composants au plus")
    out = []
    for i, r in enumerate(rows, 1):
        if not isinstance(r, dict) or r.get("type") not in hub.HUB_REF_TYPES:
            raise Invalid(f"hub {i} : type parmi {', '.join(hub.HUB_REF_TYPES)}")
        sym = (_text(r.get("symbol"), "symbol", 12) or "").replace("/", "").upper() or None
        q = _text(r.get("q"), "q", 300)
        if not sym and not q:
            raise Invalid(f"hub {i} : symbol ou q requis")
        out.append({"type": r["type"], "symbol": sym, "q": q, "note": _text(r.get("note"), "note", 400)})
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


def subject(v) -> str | None:
    """« BCE mars 2027 » → BCE-MARS-2027 : l'identifiant stable d'une thèse macro (doctrine §15)."""
    if v in (None, ""):
        return None
    s = re.sub(r"-+", "-", re.sub(r"[^A-Z0-9-]", "", _norm(v).replace("_", "-"))).strip("-")
    if not SUBJECT.match(s):
        raise Invalid("subject : 3 à 40 caractères, lettres, chiffres et tirets (ex. BCE-HAUSSE-MARS-2027)")
    return s


def last_macro(subj: str) -> dict | None:
    got = store.analyses(subject=subj, kind=MACRO_THESIS, limit=1)
    return got[0] if got else None


def _zones(v) -> list[str]:
    if v in (None, ""):
        return []
    v = [v] if isinstance(v, str) else v
    if not isinstance(v, list) or len(v) > 10:
        raise Invalid("zones : liste de 10 au plus (USD, EUR, MONDE…)")
    out = [_norm(z) for z in v]
    bad = [z for z in out if not ZONE.match(z)]
    if bad:
        raise Invalid(f"zones : code invalide {bad[0]}")
    return out


def _expressions(v) -> list[dict]:
    """Instruments par lesquels la thèse pourrait s'exprimer : pistes, pas des trades (une thèse par ticker suit)."""
    if v in (None, ""):
        return []
    if not isinstance(v, list) or len(v) > 10:
        raise Invalid("expressions : liste de 10 au plus")
    out = []
    for i, e in enumerate(v, 1):
        e = {"instrument": e} if isinstance(e, str) else e
        if not isinstance(e, dict):
            raise Invalid(f"expression {i} : objet {{instrument ou class, direction, note}} attendu")
        d = str(e.get("direction") or "").strip().lower() or None
        if d and d not in ("long", "short"):
            raise Invalid(f"expression {i} : direction long ou short")
        note = _text(e.get("note"), f"expression {i} note", 300)
        cls = str(e.get("class") or e.get("instrument") or "").upper().replace(" ", "")
        if TICKER_CLASS.match(cls):
            if not d:
                raise Invalid(f"expression {i} : une classe ({cls}) a besoin d'une direction")
            if (TICKER_CLASS.match(cls).group(1) or TICKER_CLASS.match(cls).group(2)) not in MAJORS:
                raise Invalid(f"expression {i} : devise de la classe hors de {', '.join(MAJORS)}")
            out.append({"class": cls, "instrument": None, "direction": d, "note": note})
            continue
        if e.get("class"):
            raise Invalid(f"expression {i} : classe EUR/XXX ou XXX/JPY attendue")
        out.append({"instrument": symbol(e.get("instrument")), "direction": d, "note": note})
        if not out[-1]["instrument"]:
            raise Invalid(f"expression {i} : instrument manquant")
    return out


def _flip(d: str | None) -> str | None:
    return {"long": "short", "short": "long"}.get(d or "")


def expand(e: dict, universe) -> list[tuple[str, str | None]]:
    """Une expression → ses tickers. Une classe EUR/XXX short donne chaque paire de l'euro suivie par le Hub, dans le
    sens qui vend l'euro (EURGBP short, GBPEUR long) ; un ticker se donne lui-même."""
    if e.get("instrument"):
        return [(e["instrument"], e.get("direction"))]
    m = TICKER_CLASS.match(e.get("class") or "")
    if not m:
        return []
    base, quote = m.group(1), m.group(2)
    out = []
    for s in sorted(set(universe)):
        if len(s) != 6 or s[:3] not in MAJORS or s[3:] not in MAJORS:
            continue
        c = base or quote
        same = s[:3] == c if base else s[3:] == c
        other = s[3:] == c if base else s[:3] == c
        if same:
            out.append((s, e.get("direction")))
        elif other:
            out.append((s, _flip(e.get("direction"))))
    return out


def _measure(v, prev: dict | None) -> dict | None:
    """La mesure suivie (probabilité pricée, rendement, écart…) : entrée, cible, dernière valeur relevée et sa date.
    Une revue n'envoie que ce qui change (`now`, `asof`) : le reste est repris de la fiche précédente."""
    if v in (None, "", {}):
        return prev or None
    if not isinstance(v, dict):
        raise Invalid("measure : objet {name, source, unit, entry, target, stop, now, asof} attendu")
    m = dict(prev or {})
    for k, lim in (("name", 200), ("source", 200), ("unit", 20), ("asof", 20)):
        if k in v:
            m[k] = _text(v.get(k), f"measure.{k}", lim)
    for k in ("entry", "target", "stop", "now"):  # stop = niveau d'invalidation, jugé en clôture
        if k in v:
            m[k] = _num(v.get(k), f"measure.{k}")
    if m.get("now") is None and m.get("entry") is not None:
        m["now"] = m["entry"]
    return m


def progress(m: dict | None) -> float | None:
    """Part du chemin parcouru de l'entrée vers la cible, en % (relevés de l'analyste, rien d'autre)."""
    if not m or None in (m.get("entry"), m.get("target"), m.get("now")) or m["target"] == m["entry"]:
        return None
    return round((m["now"] - m["entry"]) / (m["target"] - m["entry"]) * 100, 1) + 0.0  # pas de « -0 »


def base_rate(v) -> dict | None:
    """Taux de base conditionnel (docs/macroanalysis.md §5) : p, intervalle lo-hi, n cas indépendants, p0 taux brut."""
    if v in (None, "", {}):
        return None
    if not isinstance(v, dict):
        raise Invalid("macro.base_rate : objet {p, n, p0, lo, hi, method} attendu")
    out = {k: _num(v.get(k), f"macro.base_rate.{k}") for k in ("p", "n", "p0", "lo", "hi")}
    if any(out[k] is not None and not 0 <= out[k] <= 1 for k in ("p", "p0", "lo", "hi")):
        raise Invalid("macro.base_rate : p, p0, lo et hi entre 0 et 1")
    out["method"] = _text(v.get("method"), "macro.base_rate.method", 300)
    return out


def method_gaps(m: dict, n_open: int = 0) -> list[str]:
    """Ce qui manque à la fiche d'une thèse neuve selon docs/macroanalysis.md §4 et §8. Avertit, ne bloque pas."""
    me, br, out = m.get("measure") or {}, m.get("base_rate") or {}, []
    if not m.get("trigger"):
        out.append("déclencheur (liste fermée, §3 étape 1)")
    if not m.get("priced"):
        out.append("pricé contre nous")
    if None in (br.get("p"), br.get("n"), br.get("p0")):
        out.append("taux de base (p, n, p0) : sans lui, l'idée reste une analyse")
    if None in (me.get("entry"), me.get("target")):
        out.append("niveaux (measure.entry, measure.target)")
    if m.get("form") != "résolution" and me.get("stop") is None:
        out.append("niveau d'invalidation (measure.stop)")
    warn = [f"fiche incomplète (docs/macroanalysis.md §4) : {' ; '.join(out)}"] if out else []
    if br.get("n") is not None and br["n"] < 30:
        warn.append(f"taux de base fragile : {int(br['n'])} cas (moins de 30)")
    if n_open >= 3:
        warn.append(f"{n_open} thèses déjà ouvertes : trois au plus, jamais deux sur le même moteur (docs/macroanalysis.md §8)")
    return warn


def frame(v, prev: dict | None, decision: str, today: str) -> dict:
    """Fiche d'une thèse macro : la nouvelle charge complète la précédente, champ par champ (le journal garde le reste)."""
    if v not in (None, "") and not isinstance(v, dict):
        raise Invalid("macro : objet attendu (question, domain, form, measure, invalidation…)")
    v = v or {}
    old = (prev or {}).get("macro") or {}
    if old.get("status") == "close":
        raise Invalid("thèse close : elle est figée ; ouvrir un nouveau sujet")
    m = dict(old)
    for k, lim in (("question", 300), ("expected", 120), ("invalidation", 600), ("confidence_basis", 400),
                   ("risk_basis", 600), ("closure", 3000), ("trigger", 300), ("priced", 800)):
        if k in v:
            m[k] = _text(v.get(k), f"macro.{k}", lim)
    if "would_change" in v:  # ce qui changerait cette vue : conditions numérotées, comme le registre de Hawkline
        wc = v.get("would_change") or []
        if not isinstance(wc, list) or len(wc) > 8:
            raise Invalid("macro.would_change : liste de 8 conditions au plus")
        m["would_change"] = [t for t in (_text(x, "macro.would_change", 300) for x in wc) if t]
    if "base_rate" in v:
        m["base_rate"] = base_rate(v.get("base_rate"))
    if "domain" in v:
        m["domain"] = _choice(v.get("domain"), DOMAINS, "macro.domain")
    if "form" in v:
        m["form"] = _choice(v.get("form"), FORMS, "macro.form")
    if "risk" in v:
        m["risk"] = _choice(v.get("risk"), RISKS, "macro.risk")
    if "outcome" in v:
        m["outcome"] = _choice(v.get("outcome"), OUTCOMES, "macro.outcome")
    if "zones" in v:
        m["zones"] = _zones(v.get("zones"))
    if "expressions" in v:
        m["expressions"] = _expressions(v.get("expressions"))
    if "confidence" in v:
        c = _num(v.get("confidence"), "macro.confidence")
        if c is not None and not 1 <= c <= 99:
            raise Invalid("macro.confidence : 1 à 99 (%)")
        m["confidence"] = c
    m["measure"] = _measure(v.get("measure"), old.get("measure"))
    m["progress"] = progress(m["measure"])
    m["status"] = MACRO_STATUS[decision]
    m["opened"] = old.get("opened") or today
    if decision != "OUVERTE":
        m["closed"] = today
    else:
        m.pop("closed", None)
    for k in ("question", "domain", "form"):
        if not m.get(k):
            raise Invalid(f"macro.{k} manquant")
    if m.get("confidence") is not None and not m.get("confidence_basis"):
        raise Invalid("macro.confidence sans confidence_basis : une probabilité dit sa base")
    if decision == "OUVERTE":
        if not m.get("invalidation"):
            raise Invalid("macro.invalidation manquant : ce qui mettrait fin à l'argument")
        if m["form"] == "convergence" and (not m["measure"] or None in (m["measure"].get("entry"), m["measure"].get("target"))):
            raise Invalid("convergence : measure.entry et measure.target obligatoires")
        if m["form"] == "résolution" and not m.get("expected"):
            raise Invalid("résolution : macro.expected obligatoire (OUI, NON ou l'issue attendue)")
    if decision == "CLOSE" and not (m.get("outcome") and m.get("closure")):
        raise Invalid("clôture : macro.outcome et macro.closure obligatoires (ce qui a fait le travail, ou ce qui a cédé)")
    return m


def validate(b: dict) -> tuple[dict, list[dict], list[dict]]:
    """Charge d'un enregistrement → (analyse, points de suivi, points revus). Lève Invalid."""
    kind = _choice(b.get("kind"), KINDS, "kind", required=True)
    if kind == MACRO_THESIS:
        return validate_macro(b)
    instr = symbol(b.get("instrument"))
    if kind not in MACRO_KINDS and not instr:
        raise Invalid("instrument manquant (seuls un daily, un weekly et une thèse macro peuvent s'en passer)")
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
    subj = subject(b.get("subject"))  # thèse macro dont cette analyse est une expression (§15)
    if subj and not last_macro(subj):
        warnings.append(f"thèse macro {subj} inconnue : lien gardé, à ouvrir")
    grade = _num(b.get("grade"), "grade")
    if grade is not None and not 0 <= grade <= 100:
        raise Invalid("grade : note du contradicteur sur 100")
    review = _choice(b.get("review"), REVIEWS, "review")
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
        "body_md": str(body) if body else None, "pros_cons": rows, "sources": _sources(b.get("sources")), "hub": _hub_refs(b.get("hub")),
        "warnings": warnings, "ef_score": _num(b.get("ef_score"), "ef_score"),
        "model": _text(b.get("model"), "model", 80), "agent": _text(b.get("agent"), "agent", 80),
        "thesis_id": _text(b.get("thesis_id"), "thesis_id", 80), "horizon_date": horizon,
        "trade_id": int(b["trade_id"]) if str(b.get("trade_id") or "").isdigit() else None,
        "levels": levels(b.get("levels"), direction), "subject": subj, "macro": None,
    }
    return a, _watch(b.get("watch")), _resolve(b.get("resolve"))


def validate_macro(b: dict) -> tuple[dict, list[dict], list[dict]]:
    """Thèse macro (§15) : un sujet, une question, une mesure, une invalidation ; chaque envoi suivant est une entrée
    du journal qui complète la fiche. Le registre des preuves grandit, il n'est jamais réécrit."""
    subj = subject(b.get("subject"))
    if not subj:
        raise Invalid("subject manquant (ex. BCE-HAUSSE-MARS-2027)")
    if b.get("instrument"):
        raise Invalid("une thèse macro n'a pas d'instrument : les mettre dans macro.expressions")
    if b.get("levels"):
        raise Invalid("une thèse macro n'a pas de niveaux : ils appartiennent à la thèse par ticker qui l'exprime")
    prev = last_macro(subj)
    raw = b.get("macro") if isinstance(b.get("macro"), dict) else {}
    dec = b.get("decision") or {"ouverte": "OUVERTE", "close": "CLOSE"}.get(str(raw.get("status") or "").lower())
    decision = _choice(dec or ("OUVERTE" if not prev else (prev.get("decision") or "OUVERTE")), MACRO_DECISIONS,
                       "decision (thèse macro)")
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    m = frame(b.get("macro"), prev, decision, today)
    new_rows = pros_cons(b.get("pros_cons"))
    for r in new_rows:
        r["added"] = today
    rows = ((prev or {}).get("pros_cons") or []) + new_rows
    bal = balance(rows) if rows else None
    grade = _num(b.get("grade"), "grade")
    if grade is not None and not 0 <= grade <= 100:
        raise Invalid("grade : note du contradicteur sur 100")
    warnings = []
    if decision == "OUVERTE" and not prev:
        warnings += method_gaps(m, len(macro_theses("ouverte")))
    if decision == "OUVERTE" and not any(r["side"] == "CONTRE" for r in rows):
        warnings.append("aucune preuve CONTRE : le registre doit montrer où l'argument peut casser")
    body = b.get("body_md")
    if body is not None and len(str(body)) > MAX_BODY:
        raise Invalid(f"body_md : {MAX_BODY} caractères au plus")
    horizon = _text(b.get("horizon_date"), "horizon_date", 10) or (prev or {}).get("horizon_date")
    if horizon and not DATE.match(horizon):
        raise Invalid("horizon_date : AAAA-MM-JJ")
    if decision == "OUVERTE" and not horizon:
        raise Invalid("horizon_date manquant : une thèse macro a une échéance")
    a = {
        "day": today, "kind": MACRO_THESIS, "instrument": None, "direction": None, "decision": decision,
        "conviction": _choice(b.get("conviction"), CONVICTIONS, "conviction") or (prev or {}).get("conviction"),
        "balance": bal["balance"] if bal else None, "veto": int(bal["veto"]) if bal else None,
        "grade": grade, "review": _choice(b.get("review"), REVIEWS, "review"),
        "regime": _text(b.get("regime"), "regime", 200), "verdict": _text(b.get("verdict"), "verdict", 600)
        or (prev or {}).get("verdict"), "summary": _text(b.get("summary"), "summary", 2000),
        "body_md": str(body) if body else None, "pros_cons": rows, "sources": _sources(b.get("sources")), "hub": _hub_refs(b.get("hub")),
        "warnings": warnings, "ef_score": None, "model": _text(b.get("model"), "model", 80),
        "agent": _text(b.get("agent"), "agent", 80), "thesis_id": None, "horizon_date": horizon, "trade_id": None,
        "levels": None, "subject": subj, "macro": m, "parent_id": prev["id"] if prev else None,
    }
    if not a["summary"]:
        raise Invalid("summary manquant : l'entrée du journal (ce qui a changé, ce que cela fait à la thèse)")
    return a, _watch(b.get("watch")), _resolve(b.get("resolve"))


def _price(instr: str | None) -> dict:
    if not instr:
        return {}
    p = desk.price(instr)
    return p if p.get("ok") and p.get("price") is not None else {}


def save(b: dict) -> dict:
    """Valide, date le cours (Hub), relie à l'analyse précédente de l'instrument, enregistre."""
    a, watch, resolve = validate(b)
    if a["kind"] != MACRO_THESIS:  # une thèse macro est reliée à sa fiche précédente dans validate_macro
        prev = store.last_analysis(a["instrument"]) if a["instrument"] else None
        a["parent_id"] = prev["id"] if prev else None
    p = _price(a["instrument"])
    a["price"], a["price_asof"] = p.get("price"), p.get("asof")
    if a["instrument"] and a["ef_score"] is None:
        try:
            ef, _ = desk._trend()
            a["ef_score"] = (desk._scores(ef).get(a["instrument"]) or {}).get("score")
        except Exception as e:  # le Hub absent ne bloque pas l'enregistrement
            log.warning("score de Tendance illisible pour %s : %s", a["instrument"], e)
    aid = store.add_analysis(a, watch, resolve)
    store.log_event(f"analysis:{a['instrument'] or a['subject'] or a['kind']}", "save", True,
                    f"{a['kind']} {a['decision']} {a['direction'] or ''}".strip())
    return {"ok": True, "id": aid, "parent_id": a["parent_id"], "balance": a["balance"], "veto": bool(a["veto"]),
            "warnings": a["warnings"], "price": a["price"], "watch": len(watch), "resolved": len(resolve),
            "subject": a["subject"], **({"macro": a["macro"]} if a["macro"] else {})}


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


def memory(instr: str | None, days: int = 30, subj: str | None = None) -> dict:
    """Ce qu'un LLM lit avant d'analyser (méthode : docs/macroanalysis.md) ; avec un sujet, la fiche et le journal de la thèse macro."""
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    daily, weekly = store.analyses(kind="daily", limit=1), store.analyses(kind="weekly", limit=1)
    out = {"ok": True, "read_at": time.time(), "instrument": instr, "today": today,
           "last_daily": daily[0] if daily else None, "last_weekly": weekly[0] if weekly else None,
           "macro_theses": macro_theses("ouverte")}
    if subj:
        out.update(macro_thesis(subj))
        out["rules"] = ("Section 0 : revoir chaque point « ce qui changerait l'avis » (confirmé, infirmé, en attente, "
                        "caduc) et le fermer par `resolve` ; relever la mesure (measure.now, asof) ; ajouter les "
                        "preuves nouvelles des deux côtés ; clore si l'invalidation est atteinte ou si les piliers "
                        "ont cédé (docs/macroanalysis.md §3, étape 7).")
        return out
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


def position(days: int | None = None) -> dict:
    days = days or POSITION_DAYS  # lu à l'appel : réglable (Réglages › Variables)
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
            "macro_theses": macro_theses("ouverte") + [t for t in macro_theses("close") + macro_theses("écartée")
                                                       if (t.get("macro") or {}).get("closed", "") >= _ago(days)],
            "watch": watch, "due": [w for w in watch if w.get("due") and w["due"] <= today]}


def _ago(days: int) -> str:
    return datetime.fromtimestamp(time.time() - days * 86400, UTC).strftime("%Y-%m-%d")


def macro_theses(status: str | None = None) -> list[dict]:
    """Registre des thèses macro : la dernière fiche de chaque sujet (ouvertes d'abord, puis par échéance)."""
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    latest: dict[str, dict] = {}
    count: dict[str, int] = {}
    for r in store.analyses(kind=MACRO_THESIS, limit=2000):
        count[r["subject"]] = count.get(r["subject"], 0) + 1
        latest.setdefault(r["subject"], r)
    linked: dict[str, int] = {}
    for r in store.analyses(days=365, limit=2000):
        if r.get("subject") and r["kind"] != MACRO_THESIS:
            linked[r["subject"]] = linked.get(r["subject"], 0) + 1
    watch: dict[str, int] = {}
    for w in store.watch_items():
        if w.get("subject"):
            watch[w["subject"]] = watch.get(w["subject"], 0) + 1
    out = []
    for subj, r in latest.items():
        m = r.get("macro") or {}
        if status and m.get("status") != status:
            continue
        rows = r.get("pros_cons") or []
        r.update({"log_count": count[subj], "linked_count": linked.get(subj, 0), "watch_open": watch.get(subj, 0),
                  "pro_count": sum(x["side"] == "POUR" for x in rows), "con_count": sum(x["side"] == "CONTRE" for x in rows),
                  "horizon_passed": bool(m.get("status") == "ouverte" and r.get("horizon_date")
                                         and r["horizon_date"] < today)})
        out.append(r)
    order = {"ouverte": 0, "close": 1, "écartée": 2}
    return sorted(out, key=lambda r: (order.get((r.get("macro") or {}).get("status"), 9), r.get("horizon_date") or "9999",
                                      r["subject"]))


def macro_thesis(subj: str) -> dict:
    """Une thèse macro entière : fiche courante, journal (toutes ses entrées), points de suivi, analyses par ticker
    qui l'expriment."""
    rows = store.analyses(subject=subj, limit=500)
    mine = [r for r in rows if r["kind"] == MACRO_THESIS]
    if not mine:
        raise Invalid(f"thèse macro {subj} inconnue")
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    watch = store.watch_items(subject=subj, open_only=False)
    return {"ok": True, "subject": subj, "thesis": store.analysis(mine[0]["id"]),
            "log": [{k: r.get(k) for k in ("id", "day", "created_at", "decision", "summary", "grade", "review", "agent")}
                    | {"measure": (r.get("macro") or {}).get("measure"), "progress": (r.get("macro") or {}).get("progress")}
                    for r in mine],
            "watch": watch, "watch_open": [w for w in watch if w["status"] in ("open", "pending")],
            "due_watch": [w for w in watch if w["status"] in ("open", "pending") and w.get("due") and w["due"] <= today],
            "linked": with_moves([r for r in rows if r["kind"] != MACRO_THESIS])}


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


# ── tableau des thèses (vue unique) : de la thèse macro au ticker, classées ──────────────────────────────────
BOARD_DAYS = 30  # dernière analyse par ticker retenue sur un mois
STAGES = {  # étape d'une opportunité → (ordre, libellé)
    "PRENDRE": (0, "prendre"), "ATTENDRE": (1, "attendre"), "A_ANALYSER": (2, "à analyser"),
    "A_REVOIR": (3, "à revoir"), "ECARTEE": (4, "écartée"),
}


def _dir(v: str | None) -> str | None:
    if not v:
        return None
    v = str(v).lower()
    return v if v in ("long", "short") else "long" if desk.is_long(v) else "short" if re.search(r"bear|short|vente|baiss", v) else None


def _slim(a: dict) -> dict:
    keep = ("id", "day", "kind", "decision", "direction", "grade", "review", "conviction", "balance", "veto", "verdict",
            "horizon_date", "subject", "ef_score", "move_pct", "price", "price_now")
    return {k: a.get(k) for k in keep} | {"has_levels": bool(a.get("levels")), "levels": a.get("levels") or None}


def board(days: int | None = None) -> dict:
    days = days or BOARD_DAYS  # lu à l'appel : réglable (Réglages › Variables)
    """Toutes les thèses sur une seule page (doctrine §15 et §16) : thèses macro ouvertes, leurs expressions (ticker
    ou classe EUR/XXX dépliée), dernière analyse de chaque ticker, thèses du Hub ; une ligne par ticker, classée.

    Le classement ne fabrique aucun chiffre : il ordonne par étape (prendre, attendre, à analyser, à revoir, écartée),
    puis par nombre d'accords moins désaccords entre trois lectures prises telles quelles (thèse macro, Tendance
    du Hub, foule retail du Hub), puis par note du contradicteur, puis par |score de Tendance|."""
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    errors = {}
    try:
        ef, ef_meta = desk._trend()
        scores = desk._scores(ef)
    except Exception as e:  # le Hub absent : le tableau reste lisible, sans le score
        scores, ef_meta, errors["trend"] = {}, {}, str(e)
    rt = desk.retail()
    crowd = rt.get("long_pct") or {} if rt.get("ok") else {}
    if not rt.get("ok"):
        errors["retail"] = rt.get("error") or "indisponible"
    ht = hub.theses()
    if not ht.get("ok"):
        errors["hub_theses"] = ht.get("error") or "indisponibles"
    rmax = float(desk.load_plan().get("retail_foule_max_pct", 70))
    universe = set(scores) | set(crowd)

    macros = macro_theses("ouverte")
    rows: dict[str, dict] = {}

    def row(sym: str) -> dict:
        return rows.setdefault(sym, {"instrument": sym, "macro": [], "analysis": None, "hub": None})

    for t in macros:
        for e in (t.get("macro") or {}).get("expressions") or []:
            for sym, d in expand(e, universe):
                row(sym)["macro"].append({"subject": t["subject"], "direction": d, "via": e.get("class") or sym,
                                          "note": e.get("note"), "question": (t.get("macro") or {}).get("question")})
    latest: dict[str, dict] = {}
    for a in store.analyses(days=days, limit=500):
        if a.get("instrument") and a["kind"] in ("these", "revue") and a["instrument"] not in latest:
            latest[a["instrument"]] = a
    for a in with_moves(list(latest.values())):
        row(a["instrument"])["analysis"] = _slim(a)
    for t in (ht.get("theses") or []) if ht.get("ok") else []:
        if t.get("status") in desk.LIVE_THESES and t.get("ticker"):
            row(str(t["ticker"]).upper().replace("/", ""))["hub"] = {
                k: t.get(k) for k in ("id", "title", "status", "direction", "entry_price", "target_price",
                                      "invalidation_price", "confidence_pct", "created_at")}

    opened = {t["subject"]: (t.get("macro") or {}).get("opened") or t.get("day") or "" for t in macros}
    out = []
    for sym, r in rows.items():
        a, h = r["analysis"], r["hub"]
        votes = [m["direction"] for m in r["macro"] if m["direction"]]
        direction = (a or {}).get("direction") or _dir((h or {}).get("direction")) \
            or (max(set(votes), key=votes.count) if votes else None)
        if a and a["decision"] in ("PRENDRE", "ATTENDRE"):
            stage = "A_REVOIR" if (a.get("horizon_date") or "9999") < today else a["decision"]
        elif a and r["macro"] and a["day"] < max(opened.get(x["subject"], "") for x in r["macro"]):
            stage = "A_ANALYSER"  # la thèse macro est plus récente que l'analyse : le ticker est à reprendre
        elif a:
            stage = "ECARTEE"
        else:
            stage = "A_ANALYSER" if r["macro"] or h else "ECARTEE"
        sc = (scores.get(sym) or {}).get("score")
        lp = crowd.get(sym)
        in_dir = None if lp is None or not direction else round(lp if direction == "long" else 100 - lp, 1)
        reads = {
            "macro": (True if any(m["direction"] == direction for m in r["macro"]) else
                      False if any(m["direction"] == _flip(direction) for m in r["macro"]) else None) if direction else None,
            "trend": None if sc in (None, 0) or not direction else (sc > 0) == (direction == "long"),
            "retail": None if in_dir is None else in_dir < 50,
        }
        agree, against = sum(v is True for v in reads.values()), sum(v is False for v in reads.values())
        crowd_heavy = bool(in_dir is not None and in_dir >= rmax)
        # T-21 : pas de veto ; une foule de rmax % ou plus dans notre sens pèse 2 CONTRE (1 de plus que la lecture retail)
        lean = agree - against - (1 if crowd_heavy else 0)
        out.append(r | {"direction": direction, "stage": stage, "stage_label": STAGES[stage][1], "ef_score": sc,
                        "crowd_long_pct": lp, "crowd_in_dir": in_dir, "crowd_block": crowd_heavy,
                        "reads": reads, "agree": agree, "against": against, "lean": lean,
                        "classes": sorted({m["via"] for m in r["macro"] if "/" in m["via"]})})
    out.sort(key=lambda x: (STAGES[x["stage"]][0], -x["lean"],
                            -((x["analysis"] or {}).get("grade") or 0), -abs(x["ef_score"] or 0), x["instrument"]))
    for i, x in enumerate(out, 1):
        x["rank"] = i
    count = {k: sum(x["stage"] == k for x in out) for k in STAGES}
    return {"ok": True, "today": today, "days": days, "rows": out, "counts": count, "macro": macros,
            "hub": {"ok": ht.get("ok", False), "theses": ht.get("theses") or [], "kpis": ht.get("kpis") or {}},
            "signals": {"trend_asof": (ef_meta or {}).get("computed_at") or (ef_meta or {}).get("asof"),
                        "retail_asof": rt.get("asof"), "retail_source": rt.get("source"), "retail_max_pct": rmax},
            "errors": errors, "watch_due": [w for w in store.watch_items() if w.get("due") and w["due"] <= today]}
