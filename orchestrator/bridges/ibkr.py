"""Relevé IBKR local, en lecture seule, par l'API de TWS ou d'IB Gateway (127.0.0.1).

Pourquoi : le connecteur IBKR de Claude ne voit qu'un compte, choisi à son autorisation ; s'il est relié au mauvais
identifiant, il lit un compte vide. L'API locale lit le compte réellement ouvert dans TWS ou IB Gateway sur ce Mac.

Règles :
- connexion `readonly=True` : l'API refuse tout ordre, et ce module n'en construit aucun ;
- rien ne se lance ni ne s'authentifie d'ici : si aucune session TWS / Gateway n'écoute, le relevé le dit et s'arrête ;
- les montants sont ceux d'IBKR (valeur de marché, prix moyen) convertis en euros par les taux de change du compte ;
  seule la répartition d'un compte IBKR entre plusieurs comptes du plan est calculée ici (au prorata des cibles).

Correspondance compte IBKR → comptes du plan : `data/portfolio/ibkr_map.json`, par exemple
`{"U1234567": ["IBKR_20k", "IBKR_10k"]}` ; la clé `"*"` vaut pour tout compte non listé. Par défaut, le
portefeuille de 30 000 € (comptes du plan IBKR_20k et IBKR_10k).
"""

from __future__ import annotations

import asyncio
import json
import socket
import time
from pathlib import Path

from ..registry import DATA_DIR
from . import portfolio, safe

HOST = "127.0.0.1"
# Gateway réel, TWS réel, puis Gateway et TWS papier
PORTS = [(4001, "IB Gateway", "réel"), (7496, "TWS", "réel"), (4002, "IB Gateway", "papier"), (7497, "TWS", "papier")]
CLIENT_ID = 73
MAP_PATH = DATA_DIR / "portfolio" / "ibkr_map.json"
STATE_PATH = DATA_DIR / "portfolio" / "ibkr_last.json"
DEFAULT_MAP = {"*": ["IBKR_20k", "IBKR_10k"]}


def listening() -> tuple[int, str, str] | None:
    for port, app, mode in PORTS:
        try:
            with socket.create_connection((HOST, port), timeout=0.4):
                return port, app, mode
        except OSError:
            continue
    return None


async def _read(port: int) -> dict:
    from ib_async import IB

    ib = IB()
    await ib.connectAsync(HOST, port, clientId=CLIENT_ID, timeout=8, readonly=True)
    try:
        accounts = list(ib.managedAccounts())
        out = {}
        for acct in accounts:
            await ib.reqAccountUpdatesAsync(acct)
            vals = ib.accountValues(acct)
            base = next((v.currency for v in vals if v.tag == "NetLiquidation" and v.currency not in ("", "BASE")), "EUR")
            fx = {v.currency: float(v.value) for v in vals if v.tag == "ExchangeRate" and v.currency not in ("", "BASE")}
            fx[base] = 1.0

            def tag(name, _vals=vals, _base=base):
                for v in _vals:
                    if v.tag == name and v.currency == _base:
                        try:
                            return float(v.value)
                        except ValueError:
                            return None
                return None

            pos = []
            for it in ib.portfolio(acct):
                c = it.contract
                rate = fx.get(c.currency)
                pos.append({"symbol": c.symbol, "local_symbol": c.localSymbol, "sec_type": c.secType, "exchange": c.primaryExchange or c.exchange,
                            "currency": c.currency, "qty": float(it.position), "avg_price": float(it.averageCost),
                            "market_price": float(it.marketPrice), "market_value": float(it.marketValue),
                            "market_value_eur": (round(float(it.marketValue) * rate / fx["EUR"], 2)
                                                 if rate is not None and fx.get("EUR") else None),
                            "unrealized": float(it.unrealizedPNL)})
            out[acct] = {"base": base, "net_liq": tag("NetLiquidation"), "cash": tag("TotalCashValue"), "positions": pos}
        return {"accounts": out}
    finally:
        ib.disconnect()


@safe
def snapshot() -> dict:
    hit = listening()
    if not hit:
        return {"ok": False, "error": "aucune session TWS ou IB Gateway n'écoute sur ce Mac (ports 4001, 7496, 4002, 7497)",
                "hint": "ouvrir IB Gateway, se connecter avec l'identifiant du compte investi, API activée (lecture seule)"}
    port, app, mode = hit
    data = asyncio.run(_read(port))
    return {"ok": True, "port": port, "app": app, "mode": mode, "read_at": time.time(), **data}


def load_map() -> dict:
    try:
        d = json.loads(MAP_PATH.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and d else DEFAULT_MAP
    except (OSError, ValueError):
        return DEFAULT_MAP


def _plan_symbol(sym: str, plan_syms: set[str]) -> str:
    """NVDA → NVDA ; ASML (Euronext) → ASML.AS si le plan l'écrit ainsi ; sinon le symbole IBKR."""
    if sym in plan_syms:
        return sym
    for p in plan_syms:
        if p.split(".")[0] == sym:
            return p
    return sym


def allocate(snap: dict, plan: dict, mapping: dict) -> dict[str, list[dict]]:
    """Répartit les positions de chaque compte IBKR entre ses comptes du plan, au prorata des cibles de la ligne
    (au prorata du capital pour un titre hors plan). Pur : testable sans IBKR."""
    plan_syms = {ln["symbol"] for ln in plan["lines"]}
    target = {}
    for ln in plan["lines"]:
        for acc, v in ln["targets"].items():
            target[(ln["symbol"], acc)] = target.get((ln["symbol"], acc), 0.0) + v
    out: dict[str, dict[str, dict]] = {}
    for ib_acct, a in (snap.get("accounts") or {}).items():
        dest = [x for x in (mapping.get(ib_acct) or mapping.get("*") or []) if x in plan["accounts"]]
        if not dest:
            continue
        for p in a["positions"]:
            if not p.get("qty") or p.get("market_value_eur") is None:
                continue
            sym = _plan_symbol(p["symbol"], plan_syms)
            w = {d: target.get((sym, d), 0.0) for d in dest}
            if sum(w.values()) <= 0:
                w = {d: plan["accounts"][d] for d in dest}
            tot = sum(w.values()) or 1.0
            for d in dest:
                share = w[d] / tot
                if share <= 0:
                    continue
                row = out.setdefault(d, {}).setdefault(sym, {"symbol": sym, "market_value_eur": 0.0, "qty": 0.0,
                                                             "avg_price": p["avg_price"], "currency": p["currency"]})
                row["market_value_eur"] = round(row["market_value_eur"] + p["market_value_eur"] * share, 2)
                row["qty"] = round(row["qty"] + p["qty"] * share, 6)
    return {d: list(rows.values()) for d, rows in out.items()}


@safe
def sync() -> dict:
    """Relève IBKR et remplace le détenu des comptes du plan concernés (source « relevé IBKR »)."""
    snap = snapshot()
    if not snap.get("ok"):
        return snap
    month = portfolio.latest_month()
    if month is None:
        return {"ok": False, "error": "aucun plan Capitalis pour répartir le relevé"}
    plan = portfolio.read_plan(month)
    mapping = load_map()
    alloc = allocate(snap, plan, mapping)
    asof = time.strftime("%Y-%m-%d %H:%M")
    dests = {d for v in mapping.values() for d in v if d in plan["accounts"]}
    for d in dests:  # un compte du plan sans ligne relevée est vidé : le relevé est complet
        portfolio.save_holdings(d, alloc.get(d, []), source="relevé IBKR", asof=asof, replace=True)
    summary = {"ok": True, "asof": asof, "port": snap["port"], "app": snap["app"], "mode": snap["mode"],
               "ib_accounts": {k: {"net_liq": v["net_liq"], "cash": v["cash"], "base": v["base"], "n": len(v["positions"])}
                               for k, v in snap["accounts"].items()},
               "plan_accounts": {d: len(alloc.get(d, [])) for d in dests}, "mapping": mapping}
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps({**summary, "snapshot": snap}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return summary


def status() -> dict:
    hit = listening()
    try:
        last = json.loads(Path(STATE_PATH).read_text(encoding="utf-8"))
        last.pop("snapshot", None)
    except (OSError, ValueError):
        last = None
    return {"ok": True, "listening": {"port": hit[0], "app": hit[1], "mode": hit[2]} if hit else None,
            "last": last, "mapping": load_map()}
