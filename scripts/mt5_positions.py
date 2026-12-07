"""Sonde multi-instances MT5 exécutée sur chaque VPS Windows (Honor, OVHCloud).

Détecte automatiquement tous les processus `terminal64.exe` en cours d'exécution
(ou utilise les chemins passés en arguments CLI), s'attache à chaque instance via
`MetaTrader5.initialize(path=...)` et renvoie une liste `instances` JSON.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from datetime import time as dtime

TRADE_MODE_LABEL = {0: "Démo", 1: "Concours", 2: "Réel"}


def discover_running_terminals() -> list[str]:
    """Retourne les chemins exécutables uniques de tous les `terminal64.exe` actifs."""
    ps = (
        "Get-CimInstance Win32_Process -Filter \"Name='terminal64.exe'\" "
        "| Select-Object -ExpandProperty ExecutablePath"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        paths: list[str] = []
        for raw in (res.stdout or "").splitlines():
            p = raw.strip()
            if p and p not in paths:
                paths.append(p)
        return paths
    except Exception:
        return []


def probe_instance(mt5, exe_path: str | None, *, include_history: bool = False) -> dict:
    ok = mt5.initialize(path=exe_path) if exe_path else mt5.initialize()
    if not ok:
        return {
            "ok": False,
            "executable_path": exe_path,
            "error": f"mt5.initialize: {mt5.last_error()}",
            "terminal": None,
            "account": None,
            "positions": [],
            "orders_count": 0,
            "today": None,
        }
    try:
        term = mt5.terminal_info()
        acc = mt5.account_info()
        pos = mt5.positions_get() or ()
        orders = mt5.orders_get() or ()

        out_pos = []
        for p in pos:
            out_pos.append({
                "ticket": int(p.ticket),
                "symbol": p.symbol,
                "type": "BUY" if p.type == 0 else "SELL",
                "volume": float(p.volume),
                "price_open": float(p.price_open),
                "price_current": float(p.price_current),
                "sl": float(p.sl),
                "tp": float(p.tp),
                "profit": float(p.profit),
                "swap": float(p.swap),
                "magic": int(p.magic),
                "comment": p.comment or "",
                "time": int(p.time),
            })

        out_acc = None
        if acc is not None:
            mode = int(getattr(acc, "trade_mode", 0))
            out_acc = {
                "login": int(acc.login),
                "server": acc.server,
                "company": getattr(acc, "company", "") or "",
                "currency": getattr(acc, "currency", "USD") or "USD",
                "trade_mode": mode,
                "account_type": TRADE_MODE_LABEL.get(mode, "Démo"),
                "balance": float(acc.balance),
                "equity": float(acc.equity),
                "profit": float(acc.profit),
                "margin_free": float(acc.margin_free),
                "leverage": int(getattr(acc, "leverage", 0) or 0),
                "trade_allowed": bool(acc.trade_allowed),
            }

        out_term = None
        if term is not None:
            out_term = {
                "connected": bool(term.connected),
                "trade_allowed": bool(term.trade_allowed),
                "ping_ms": round(float(term.ping_last) / 1000.0, 1) if term.ping_last else None,
                "path": getattr(term, "path", "") or (exe_path or ""),
            }

        now = datetime.now()
        day_start = datetime.combine(now.date(), dtime.min)
        deals = mt5.history_deals_get(day_start, now) or ()
        opened_today = 0
        closed_today = 0
        realized_today = 0.0
        out_deals = []
        for d in deals:
            if d.type not in (0, 1):
                continue
            net = float(d.profit) + float(d.swap) + float(d.commission)
            if d.entry == 0:
                opened_today += 1
                entry_lbl = "IN"
            elif d.entry in (1, 2):
                closed_today += 1
                realized_today += net
                entry_lbl = "OUT" if d.entry == 1 else "INOUT"
            else:
                continue
            out_deals.append({
                "ticket": int(d.ticket),
                "symbol": d.symbol,
                "type": "BUY" if d.type == 0 else "SELL",
                "entry": entry_lbl,
                "volume": float(d.volume),
                "price": float(d.price),
                "net": round(net, 2),
                "time": datetime.fromtimestamp(int(d.time)).strftime("%H:%M:%S"),
                "comment": d.comment or "",
            })

        history_block = None
        if include_history:
            all_deals = mt5.history_deals_get(datetime(2023, 1, 1), now) or ()
            try:
                all_orders = mt5.history_orders_get(datetime(2023, 1, 1), now) or ()
            except Exception:
                all_orders = ()
            sl_tp_by_pos: dict[int, tuple[float | None, float | None]] = {}
            for o in all_orders:
                pid_o = int(getattr(o, "position_id", 0) or 0)
                if not pid_o:
                    continue
                cur_sl, cur_tp = sl_tp_by_pos.get(pid_o, (None, None))
                osl = float(getattr(o, "sl", 0.0) or 0.0)
                otp = float(getattr(o, "tp", 0.0) or 0.0)
                sl_tp_by_pos[pid_o] = (
                    osl if osl > 0 else cur_sl,
                    otp if otp > 0 else cur_tp,
                )

            deposits = 0.0
            first_deposit = None
            by_pos: dict[int, list] = {}
            for d in all_deals:
                if d.type == 2:
                    amt = float(d.profit)
                    if first_deposit is None and amt > 0:
                        first_deposit = amt
                    deposits += amt
                elif d.type in (0, 1):
                    pid = int(getattr(d, "position_id", 0) or 0) or int(d.ticket)
                    by_pos.setdefault(pid, []).append(d)

            closed_trades = []
            for pid, p_deals in by_pos.items():
                p_deals.sort(key=lambda x: (int(x.time), int(x.ticket)))
                in_deals = [x for x in p_deals if x.entry in (0, 2)]
                out_deals = [x for x in p_deals if x.entry in (1, 2, 3)]
                if not out_deals:
                    continue
                if in_deals:
                    direction = "BUY" if in_deals[0].type == 0 else "SELL"
                    vol_in = sum(float(x.volume) for x in in_deals)
                    open_price = round(sum(float(x.price) * float(x.volume) for x in in_deals) / vol_in, 5) if vol_in > 0 else float(in_deals[0].price)
                    open_time = min(int(x.time) for x in in_deals)
                    open_at = datetime.fromtimestamp(open_time).strftime("%Y-%m-%d %H:%M")
                else:
                    direction = "BUY" if out_deals[0].type == 1 else "SELL"
                    open_price = None
                    open_time = None
                    open_at = None

                vol_out = sum(float(x.volume) for x in out_deals)
                close_price = round(sum(float(x.price) * float(x.volume) for x in out_deals) / vol_out, 5) if vol_out > 0 else float(out_deals[-1].price)
                close_time = max(int(x.time) for x in out_deals)
                duration_s = max(0, close_time - open_time) if open_time is not None else None
                gross = sum(float(x.profit) for x in p_deals)
                swap = sum(float(x.swap) for x in p_deals)
                comm = sum(float(x.commission) for x in p_deals)
                net = gross + swap + comm
                points = round((close_price - open_price) * (1.0 if direction == "BUY" else -1.0), 5) if open_price is not None else None
                sl_v, tp_v = sl_tp_by_pos.get(pid, (None, None))
                magic = next((int(x.magic) for x in p_deals if int(getattr(x, "magic", 0) or 0) != 0), 0)
                comment = next(((x.comment or "").strip() for x in in_deals + out_deals if (x.comment or "").strip()), "")
                last_out = out_deals[-1]
                closed_trades.append({
                    "ticket": int(last_out.ticket),
                    "position_id": pid,
                    "symbol": last_out.symbol,
                    "type": direction,
                    "volume": round(vol_out, 4),
                    "price": close_price,
                    "open_price": open_price,
                    "close_price": close_price,
                    "points": points,
                    "sl": sl_v,
                    "tp": tp_v,
                    "profit": round(gross, 2),
                    "swap": round(swap, 2),
                    "commission": round(comm, 2),
                    "net": round(net, 2),
                    "magic": magic,
                    "comment": comment,
                    "open_time": open_time,
                    "open_at": open_at,
                    "time": close_time,
                    "close_at": datetime.fromtimestamp(close_time).strftime("%Y-%m-%d %H:%M"),
                    "duration_s": duration_s,
                    "date": datetime.fromtimestamp(close_time).strftime("%Y-%m-%d"),
                })

            closed_trades.sort(key=lambda t: (int(t["time"]), int(t["ticket"])))
            history_block = {
                "initial_balance": round(first_deposit, 2) if first_deposit is not None else None,
                "net_deposits": round(deposits, 2),
                "closed_trades": closed_trades[-1000:],
            }

        res = {
            "ok": True,
            "executable_path": exe_path or (out_term["path"] if out_term else None),
            "terminal": out_term,
            "account": out_acc,
            "positions": out_pos,
            "orders_count": len(orders),
            "today": {
                "date": now.date().isoformat(),
                "opened_count": opened_today,
                "closed_count": closed_today,
                "realized_pnl": round(realized_today, 2),
                "deals": out_deals[-25:],
            },
            "error": None,
        }
        if include_history:
            res["history"] = history_block
        return res
    finally:
        mt5.shutdown()


def main() -> None:
    try:
        import MetaTrader5 as mt5
    except Exception as e:
        print(json.dumps({
            "ok": False,
            "terminal_running": True,
            "instances": [],
            "positions": [],
            "orders_count": 0,
            "account": None,
            "error": f"import MetaTrader5: {e}",
        }))
        sys.exit(0)

    args = [a.strip() for a in sys.argv[1:] if a.strip()]
    include_history = "--history" in args
    cli_paths = [a for a in args if a != "--history"]
    paths = cli_paths or discover_running_terminals()
    if not paths:
        inst = probe_instance(mt5, None, include_history=include_history)
        instances = [inst] if inst.get("ok") else []
    else:
        instances = [probe_instance(mt5, p, include_history=include_history) for p in paths]

    any_ok = any(i.get("ok") for i in instances)
    first_ok = next((i for i in instances if i.get("ok")), instances[0] if instances else {})
    all_positions = []
    total_orders = 0
    for idx, inst in enumerate(instances):
        acc = inst.get("account") or {}
        login = acc.get("login")
        for p in inst.get("positions") or []:
            all_positions.append({**p, "account_login": login, "instance_idx": idx})
        total_orders += int(inst.get("orders_count") or 0)

    print(json.dumps({
        "ok": any_ok,
        "terminal_running": bool(instances),
        "instances_count": len(instances),
        "instances": instances,
        # Compatibilité descendante mono-instance
        "terminal": first_ok.get("terminal"),
        "account": first_ok.get("account"),
        "positions": all_positions,
        "orders_count": total_orders,
        "today": first_ok.get("today"),
        "error": None if any_ok else (first_ok.get("error") or "aucune instance MT5 active"),
    }))


if __name__ == "__main__":
    main()
