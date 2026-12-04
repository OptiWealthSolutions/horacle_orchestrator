"""Portefeuille d'investissement : le plan du socle Capitalis face à ce qui est réellement détenu.

Cibles : le dernier plan mensuel du socle par régimes de Capitalis (`socle_regimes/reports/<mois>/plan.json` et
`ordres_par_compte.csv`), repris tels quels. Rien n'est recalculé ni requalifié ici : le quadrant, les rôles, les
montants par compte et les dates de tranches sont ceux du plan ; la veille hebdomadaire (`veille_*.md`) est affichée
telle quelle.

Détenu : `data/portfolio/holdings.json`, écrit seulement par `save_holdings` (relevé du connecteur IBKR passé par un
agent, ou saisie dans l'UI). Chaque ligne garde sa source : « relevé IBKR » ou « déclaré ». Sans relevé, le détenu
vaut zéro et l'UI le dit.

Arithmétique faite ici : écart = cible − détenu, avancement = détenu / cible, sommes par rôle et par compte.
"""

from __future__ import annotations

import csv
import json
import math
import re
import threading
import time
from pathlib import Path

from ..registry import DATA_DIR
from . import md_sections, safe

SOCLE = Path("/Users/leolombardini/Projets/capitalis_terminal/socle_regimes")
HOLDINGS_PATH = DATA_DIR / "portfolio" / "holdings.json"
_LOCK = threading.Lock()

ROLE_LABEL = {
    "croissance_monde": "Croissance monde", "croissance_energie": "Croissance énergie",
    "antifragile_or": "Antifragile or", "antifragile_obligations": "Antifragile obligations",
    "cash_monetaire": "Cash monétaire", "defense": "Satellite défense", "qualite_croissance": "Satellite qualité-croissance",
    "actifs_reels": "Satellite actifs réels", "defensif": "Satellite défensif",
}
# Regroupement affiché (« poches ») : la croissance du plan a deux paniers, l'utilisateur parle d'une poche.
POCKET_OF = {"croissance_monde": "croissance", "croissance_energie": "croissance", "antifragile_or": "antifragile",
             "antifragile_obligations": "antifragile", "cash_monetaire": "cash"}
POCKET_LABEL = {"croissance": "Croissance", "antifragile": "Antifragile", "cash": "Cash", "satellites": "Satellites"}
QUADRANT_LABEL = {"boom_deflation": "Boom déflationniste", "boom_inflation": "Boom inflationniste",
                  "bust_deflation": "Bust déflationniste", "bust_inflation": "Bust inflationniste"}
DONE_RATIO = 0.95  # détenu ≥ 95 % de la cible : ligne en place (frais et arrondis d'actions entières)


def pocket(block: str, role: str) -> str:
    return "satellites" if block == "satellite" else POCKET_OF.get(role, role)


def latest_month(root: Path = SOCLE) -> Path | None:
    months = sorted(p for p in (root / "reports").glob("20[0-9][0-9]-[0-9][0-9]") if (p / "plan.json").exists())
    return months[-1] if months else None


def _f(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def read_plan(month_dir: Path) -> dict:
    plan = json.loads((month_dir / "plan.json").read_text(encoding="utf-8"))
    accounts = {k: _f(v) for k, v in (plan.get("accounts") or {}).items()}
    by_line: dict[tuple[str, str, str], dict] = {}
    price = {(x.get("block"), x.get("role"), x.get("symbol")): x for x in plan.get("lines") or []}
    orders = month_dir / "ordres_par_compte.csv"
    if orders.exists():
        with orders.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                key = (row.get("block"), row.get("role"), row.get("symbol"))
                ref = price.get(key, {})
                by_line[key] = {"block": key[0], "role": key[1], "symbol": key[2],
                                "targets": {a: round(_f(row.get(a)), 2) for a in accounts},
                                "price": ref.get("price"), "currency": ref.get("currency"),
                                "max_price": ref.get("max_price"), "score": ref.get("score")}
    return {"plan": plan, "accounts": accounts, "lines": list(by_line.values())}


def read_veille(month_dir: Path) -> dict | None:
    files = sorted(month_dir.glob("veille_*.md"))
    if not files:
        return None
    f = files[-1]
    secs = md_sections(f.read_text(encoding="utf-8"))
    out = {"file": f.name, "date": re.sub(r"\D", "", f.stem)[:8], "lead": "", "items": []}
    for s in secs:
        if s["level"] == 1:
            out["lead"] = " ".join(s["paras"])
        for t in s["tables"]:
            for r in t["rows"]:
                if len(r) >= 2:
                    out["items"].append({"level": s["title"].upper(), "subject": r[0], "text": r[1],
                                         "rule": r[2] if len(r) > 2 else ""})
    out["date"] = f"{out['date'][:4]}-{out['date'][4:6]}-{out['date'][6:8]}" if len(out["date"]) == 8 else out["date"]
    return out


# ── détenu ──────────────────────────────────────────────────────────────────────────────────────────

def load_holdings(path: Path | None = None) -> dict:
    path = path or HOLDINGS_PATH
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {"accounts": {}}
    except (OSError, ValueError):
        return {"accounts": {}}


def save_holdings(account: str, positions: list[dict], source: str = "déclaré", asof: str | None = None,
                  replace: bool = False, path: Path | None = None) -> dict:
    """Enregistre le détenu d'un compte. `positions` : [{symbol, invested_eur?, market_value_eur?, qty?, avg_price?,
    currency?}]. `replace` efface d'abord les lignes du compte (relevé complet) ; sinon fusion par symbole."""
    path = path or HOLDINGS_PATH
    account = (account or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{1,40}", account):
        raise ValueError("compte invalide")
    if source not in ("déclaré", "relevé IBKR"):
        raise ValueError("source : « déclaré » ou « relevé IBKR »")
    clean = {}
    for p in positions or []:
        sym = str(p.get("symbol") or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9.\-]{1,16}", sym):
            raise ValueError(f"symbole invalide : {sym!r}")
        row = {"source": source, "at": time.time()}
        for k in ("invested_eur", "market_value_eur", "qty", "avg_price"):
            if p.get(k) not in (None, ""):
                v = float(p[k])
                if v < 0 or v > 1e8:
                    raise ValueError(f"{sym} : {k} hors bornes")
                row[k] = v
        if p.get("currency"):
            row["currency"] = str(p["currency"])[:3].upper()
        if "invested_eur" not in row and "market_value_eur" not in row:
            raise ValueError(f"{sym} : montant investi ou valeur de marché requis")
        clean[sym] = row
    with _LOCK:
        d = load_holdings(path)
        acc = d.setdefault("accounts", {}).setdefault(account, {"positions": {}})
        if replace:
            acc["positions"] = {}
        acc["positions"].update(clean)
        acc["asof"] = asof or time.strftime("%Y-%m-%d %H:%M")
        acc["source"] = source
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
    return {"ok": True, "account": account, "n": len(clean), "asof": acc["asof"]}


def clear_holding(account: str, symbol: str, path: Path | None = None) -> dict:
    path = path or HOLDINGS_PATH
    with _LOCK:
        d = load_holdings(path)
        gone = (d.get("accounts", {}).get(account, {}).get("positions") or {}).pop(symbol.upper(), None)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"ok": gone is not None}


# ── vue ─────────────────────────────────────────────────────────────────────────────────────────────

def _held(pos: dict | None) -> float:
    if not pos:
        return 0.0
    return float(pos.get("market_value_eur") if pos.get("market_value_eur") is not None else pos.get("invested_eur") or 0)


def build(plan: dict, holdings: dict, veille: dict | None = None) -> dict:
    """Croise le plan et le détenu. Pur : testable sans fichiers."""
    accounts = plan["accounts"]
    hacc = holdings.get("accounts") or {}
    suspended = set()
    for it in (veille or {}).get("items", []):
        if it["level"] == "ACTION" and re.search(r"annuler|suspendre", it["text"], re.IGNORECASE):
            suspended.update(re.findall(r"\b([A-Z][A-Z0-9.]{1,10})\b(?=\s*:)", it["text"]))
    out_acc = []
    for name, capital in accounts.items():
        pos = (hacc.get(name) or {}).get("positions") or {}
        lines = []
        # un même titre peut servir deux rôles (EQNR : croissance énergie et satellite défense) : le détenu remplit
        # les lignes dans l'ordre du plan, la dernière occurrence prend le reste
        remain = {s: _held(p) for s, p in pos.items()}
        todo = [ln for ln in plan["lines"] if ln["targets"].get(name, 0.0) > 0]
        left = {}
        for ln in todo:
            left[ln["symbol"]] = left.get(ln["symbol"], 0) + 1
        for ln in todo:
            tgt = ln["targets"][name]
            p = pos.get(ln["symbol"])
            left[ln["symbol"]] -= 1
            avail = remain.get(ln["symbol"], 0.0)
            held = avail if left[ln["symbol"]] == 0 else min(avail, tgt)
            if ln["symbol"] in remain:
                remain[ln["symbol"]] = avail - held
            status = ("en place" if held >= DONE_RATIO * tgt else "partiel" if held > 0 else
                      "suspendu" if ln["symbol"] in suspended and ln["block"] == "satellite" else "à acheter")
            lines.append({**{k: ln[k] for k in ("block", "role", "symbol", "price", "currency", "max_price", "score")},
                          "role_label": ROLE_LABEL.get(ln["role"], ln["role"]), "pocket": pocket(ln["block"], ln["role"]),
                          "target_eur": tgt, "held_eur": round(held, 2), "gap_eur": round(max(tgt - held, 0), 2),
                          "progress": round(min(held / tgt, 9.99), 4) if tgt else None, "status": status,
                          "source": (p or {}).get("source")})
        planned = {ln["symbol"] for ln in lines}
        extra = [{"symbol": s, "held_eur": round(_held(p), 2), "source": p.get("source")} for s, p in pos.items() if s not in planned]
        pockets = {}
        for ln in lines:
            k = ln["pocket"]
            pk = pockets.setdefault(k, {"pocket": k, "label": POCKET_LABEL.get(k, k), "target_eur": 0.0, "held_eur": 0.0,
                                        "n": 0, "n_done": 0, "roles": set()})
            pk["target_eur"] += ln["target_eur"]
            pk["held_eur"] += min(ln["held_eur"], ln["target_eur"] * 1.5)
            pk["n"] += 1
            pk["n_done"] += ln["status"] == "en place"
            pk["roles"].add(ln["role_label"])
        pk_list = []
        for k in ("croissance", "antifragile", "cash", "satellites"):
            if k in pockets:
                pk = pockets[k]
                pk_list.append({**pk, "roles": sorted(pk["roles"]), "target_eur": round(pk["target_eur"], 2),
                                "held_eur": round(pk["held_eur"], 2), "gap_eur": round(max(pk["target_eur"] - pk["held_eur"], 0), 2),
                                "progress": round(pk["held_eur"] / pk["target_eur"], 4) if pk["target_eur"] else None,
                                "weight": round(pk["target_eur"] / capital, 4) if capital else None})
        tgt_sum = sum(x["target_eur"] for x in lines)
        held_sum = sum(min(x["held_eur"], x["target_eur"] * 1.5) for x in lines)
        meta = hacc.get(name) or {}
        out_acc.append({"name": name, "capital_eur": capital, "target_eur": round(tgt_sum, 2), "held_eur": round(held_sum, 2),
                        "extra_eur": round(sum(x["held_eur"] for x in extra), 2),
                        "progress": round(held_sum / tgt_sum, 4) if tgt_sum else None, "pockets": pk_list, "lines": lines,
                        "extra": extra, "holdings_asof": meta.get("asof"), "holdings_source": meta.get("source")})
    p = plan["plan"]
    return {"ok": True, "accounts": out_acc,
            "plan": {"date": p.get("date"), "month": p.get("month"), "quadrant": p.get("quadrant"),
                     "quadrant_label": QUADRANT_LABEL.get(p.get("quadrant"), p.get("quadrant")),
                     "antifragile": p.get("antifragile"), "pocket": p.get("pocket"), "tranche_dates": p.get("tranche_dates") or [],
                     "base_targets": p.get("base_targets") or {}, "r16": p.get("r16") or {}, "regime": p.get("regime") or {}},
            "veille": veille}


def _finite(o):
    """NaN et infinis → None : le plan Capitalis en contient (prix maximal non calculable), JSON les refuse."""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: _finite(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_finite(v) for v in o]
    return o


@safe
def overview(root: Path | None = None, holdings_path: Path | None = None) -> dict:
    root = root or SOCLE
    month = latest_month(root)
    if month is None:
        return {"ok": False, "error": f"aucun plan mensuel dans {root / 'reports'}"}
    plan = read_plan(month)
    out = build(plan, load_holdings(holdings_path), read_veille(month))
    today = time.strftime("%Y-%m")
    out["plan"]["dir"] = str(month)
    out["plan"]["stale"] = (out["plan"].get("date") or "")[:7] < today
    out["read_at"] = time.time()
    return _finite(out)
