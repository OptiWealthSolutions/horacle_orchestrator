"""Moteur de Track Record unifié (Fond propre, FTMO Free Trial, FTMO 100k × 2).

Agrège :
1. Les instances MT5 en direct sur Honor et OVHCloud (`scripts/mt5_positions.py --history`),
2. Les relevés éventuellement importés pour des comptes hors ligne (ex. Blueberry #5153484),
3. Les comptes éventuels de `Horacle Track Record` (`:8840`).

Calcule pour chaque compte et au global : Profit Factor, Win Rate, Expectancy,
Recovery Factor, Max Drawdown ($ et %), Sharpe, Sortino, Calmar, Volatilité,
VaR attendue 95% / 99% (1 jour) et Expected Shortfall (CVaR 95%).
"""

from __future__ import annotations

import json
import logging
import math
import subprocess
import threading
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from . import vps, vps_positions
from .bridges import track

log = logging.getLogger("orchestrator.track_live")

HISTORY_PATH = Path(__file__).resolve().parents[1] / "data" / "vps" / "track_history.json"
CACHE_TTL_S = 300

KNOWN_ACCOUNTS: dict[str, dict] = {
    "5153484": {
        "login": 5153484,
        "label": "Fond propre (Blueberry)",
        "category": "fond_propre",
        "server": "BlueberryMarkets-Live02",
        "account_type": "Réel",
        "currency": "EUR",
        "initial_balance": 8200.0,
        "node_id": "ovh",
    },
    "1515472519": {
        "login": 1515472519,
        "label": "FTMO Free Trial (200k)",
        "category": "ftmo_trial",
        "server": "FTMO-Demo",
        "account_type": "Démo",
        "currency": "USD",
        "initial_balance": 200000.0,
        "node_id": "honor",
    },
    "510350436": {
        "login": 510350436,
        "label": "FTMO 100k #1",
        "category": "ftmo_100k",
        "server": "FTMO-Server",
        "account_type": "Réel",
        "currency": "USD",
        "initial_balance": 100000.0,
        "node_id": "ovh",
    },
    "540346868": {
        "login": 540346868,
        "label": "FTMO 100k #2",
        "category": "ftmo_100k",
        "server": "FTMO-Server4",
        "account_type": "Réel",
        "currency": "USD",
        "initial_balance": 100000.0,
        "node_id": "ovh",
    },
}

_lock = threading.Lock()
_last_fetch_ts = 0.0


def _load_store() -> dict:
    if HISTORY_PATH.exists():
        try:
            raw = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
        except (OSError, ValueError) as e:
            log.warning("lecture track_history.json impossible : %s", e)
    return {"accounts": {}}


def _save_store(data: dict) -> None:
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = HISTORY_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(HISTORY_PATH)


def _remote_history_cmd() -> str:
    ps = r"""
$ErrorActionPreference = 'Stop'
$t = Get-Process terminal64 -ErrorAction SilentlyContinue
if (-not $t) {
  @{ok=$true; terminal_running=$false; instances=@(); error=$null} | ConvertTo-Json -Compress -Depth 4
  exit 0
}
$py = @(
  "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
  "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
  "C:\Program Files\Python312\python.exe",
  "C:\Python312\python.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $py) {
  $cmd = Get-Command python -ErrorAction SilentlyContinue
  if ($cmd -and $cmd.Source -notlike "*WindowsApps*") { $py = $cmd.Source }
}
if (-not $py) {
  @{ok=$false; terminal_running=$true; instances=@(); error="Python introuvable"} | ConvertTo-Json -Compress -Depth 4
  exit 0
}
& $py "C:\HoracleVPS\scripts\mt5_positions.py" --history
"""
    return vps_positions._ps_encoded(ps)


def _fetch_node_history(node: dict) -> dict | None:
    if not node.get("enabled"):
        return None
    cfg = vps_positions._node_to_vps_cfg(node)
    if vps.config_status(cfg).get("connection_state") != "ready":
        return None
    try:
        argv = vps.build_ssh_argv(cfg, _remote_history_cmd())
        timeout = min(int(cfg.get("connect_timeout") or 10) + 20, 35)
        res = subprocess.run(argv, capture_output=True, timeout=timeout, check=False)
        raw = res.stdout.decode("utf-8", errors="replace").strip()
        if res.returncode != 0 or not raw:
            return None
        return json.loads(raw.splitlines()[-1])
    except Exception as e:
        log.warning("historique VPS %s impossible : %s", node["id"], e)
        return None


def compute_metrics(
    trades: list[dict],
    *,
    initial_balance: float,
    balance: float | None = None,
    equity: float | None = None,
    imported_summary: dict | None = None,
) -> dict:
    """Calcule toutes les métriques quantitatives (PF, Sharpe, Sortino, VaR, CVaR, Max DD)."""
    ordered = sorted(trades, key=lambda t: (int(t.get("time") or 0), str(t.get("date") or "")))
    n = len(ordered)
    nets = [float(t.get("net") if t.get("net") is not None else t.get("profit") or 0.0) for t in ordered]

    wins = [x for x in nets if x > 0]
    losses = [x for x in nets if x < 0]
    gross_profit = round(sum(wins), 2)
    gross_loss = round(sum(losses), 2)  # négatif ou 0
    net_from_trades = round(sum(nets), 2)

    cur_bal = float(balance) if balance is not None else round(initial_balance + net_from_trades, 2)
    cur_eq = float(equity) if equity is not None else cur_bal
    floating = round(cur_eq - cur_bal, 2)
    net_profit = round(cur_eq - initial_balance, 2) if initial_balance > 0 else net_from_trades
    return_pct = round(100.0 * net_profit / initial_balance, 2) if initial_balance > 0 else None

    win_rate = round(100.0 * len(wins) / n, 2) if n > 0 else None
    avg_win = round(sum(wins) / len(wins), 2) if wins else None
    avg_loss = round(sum(losses) / len(losses), 2) if losses else None
    payoff = round(avg_win / abs(avg_loss), 2) if (avg_win is not None and avg_loss is not None and avg_loss < 0) else None
    expectancy = round(net_from_trades / n, 2) if n > 0 else None

    if gross_loss < 0:
        profit_factor = round(gross_profit / abs(gross_loss), 2)
        pf_infinite = False
    elif gross_profit > 0:
        profit_factor = None
        pf_infinite = True
    else:
        profit_factor = None
        pf_infinite = False

    # Courbe d'équité réalisée + flottant courant pour Max Drawdown
    curve = [initial_balance] if initial_balance > 0 else [0.0]
    running = curve[0]
    for x in nets:
        running += x
        curve.append(running)
    if equity is not None and abs(cur_eq - running) > 1e-6:
        curve.append(cur_eq)

    peak = curve[0]
    max_dd_usd = 0.0
    max_dd_pct = 0.0
    for val in curve:
        peak = max(peak, val)
        dd = max(0.0, peak - val)
        max_dd_usd = max(max_dd_usd, dd)
        if peak > 0:
            dd_p = 100.0 * dd / peak
            max_dd_pct = max(max_dd_pct, dd_p)

    max_dd_usd = round(max_dd_usd, 2)
    max_dd_pct = round(max_dd_pct, 2)
    recovery = round(net_profit / max_dd_usd, 2) if max_dd_usd > 0 else None

    # Rendements journaliers pour Sharpe, Sortino, Calmar, Volatilité & VaR
    daily_pnl: dict[str, float] = defaultdict(float)
    for t, net_v in zip(ordered, nets):
        d = str(t.get("date") or "")[:10]
        if d:
            daily_pnl[d] += net_v
    if abs(floating) > 1e-6:
        today_s = datetime.now().date().isoformat()
        daily_pnl[today_s] += floating

    daily_returns: list[float] = []
    eq_cursor = initial_balance if initial_balance > 0 else 100_000.0
    for d in sorted(daily_pnl):
        pnl_d = daily_pnl[d]
        if eq_cursor > 0:
            daily_returns.append(pnl_d / eq_cursor)
        eq_cursor += pnl_d

    n_days = len(daily_returns)
    sharpe = None
    sortino = None
    calmar = None
    vol_ann_pct = None
    var_95_pct = None
    var_95_usd = None
    var_99_pct = None
    var_99_usd = None
    cvar_95_pct = None
    cvar_95_usd = None

    if n_days >= 2:
        mean_r = sum(daily_returns) / n_days
        var_r = sum((r - mean_r) ** 2 for r in daily_returns) / (n_days - 1)
        std_r = math.sqrt(var_r) if var_r > 0 else 0.0
        if std_r > 0:
            sharpe = round((mean_r / std_r) * math.sqrt(252), 2)
            vol_ann_pct = round(std_r * math.sqrt(252) * 100.0, 2)
            ref_eq = cur_eq if cur_eq > 0 else initial_balance
            v95 = max(0.0, -(mean_r - 1.6448536 * std_r))
            v99 = max(0.0, -(mean_r - 2.3263479 * std_r))
            var_95_pct = round(v95 * 100.0, 2)
            var_95_usd = round(v95 * ref_eq, 2)
            var_99_pct = round(v99 * 100.0, 2)
            var_99_usd = round(v99 * ref_eq, 2)

            # CVaR / Expected Shortfall 95% (historique si >= 20 j, sinon normal analytique cohérent avec VaR paramétrique)
            if n_days >= 20:
                sorted_r = sorted(daily_returns)
                k_tail = max(1, math.floor(0.05 * n_days))
                v95 = max(0.0, -sorted_r[k_tail - 1])
                k_99 = max(1, math.floor(0.01 * n_days))
                v99 = max(0.0, -sorted_r[k_99 - 1])
                es95 = max(0.0, -(sum(sorted_r[:k_tail]) / k_tail))
                var_95_pct = round(v95 * 100.0, 2)
                var_95_usd = round(v95 * ref_eq, 2)
                var_99_pct = round(v99 * 100.0, 2)
                var_99_usd = round(v99 * ref_eq, 2)
            else:
                phi_z = math.exp(-0.5 * (1.6448536 ** 2)) / math.sqrt(2.0 * math.pi)
                es95 = max(0.0, -mean_r + std_r * (phi_z / 0.05))
            cvar_95_pct = round(es95 * 100.0, 2)
            cvar_95_usd = round(es95 * ref_eq, 2)

        downside = [min(0.0, r) ** 2 for r in daily_returns]
        down_dev = math.sqrt(sum(downside) / n_days)
        if down_dev > 0:
            sortino = round((mean_r / down_dev) * math.sqrt(252), 2)

        if max_dd_pct > 0:
            ann_ret_pct = mean_r * 252.0 * 100.0
            calmar = round(ann_ret_pct / max_dd_pct, 2)

    # Complément depuis un rapport MT5 importé s'il n'y a pas encore assez de deals individuels
    if imported_summary and n == 0:
        if profit_factor is None and imported_summary.get("profit_factor") is not None:
            profit_factor = round(float(imported_summary["profit_factor"]), 2)
        if sharpe is None and imported_summary.get("sharpe_ratio") is not None:
            sharpe = round(float(imported_summary["sharpe_ratio"]), 2)
        if win_rate is None and imported_summary.get("win_rate_pct") is not None:
            win_rate = round(float(imported_summary["win_rate_pct"]), 2)
        if not max_dd_pct and imported_summary.get("max_drawdown_pct") is not None:
            max_dd_pct = round(float(imported_summary["max_drawdown_pct"]), 2)
        if not max_dd_usd and imported_summary.get("max_drawdown_abs") is not None:
            max_dd_usd = round(float(imported_summary["max_drawdown_abs"]), 2)
        if imported_summary.get("total_trades") is not None:
            n = int(imported_summary["total_trades"])

    # Ventilation par stratégie (commentaire EA ou magic)
    by_strat_raw: dict[str, list[float]] = defaultdict(list)
    for t, net_v in zip(ordered, nets):
        label = str(t.get("comment") or "").strip()
        if not label:
            mg = t.get("magic")
            label = f"magic:{mg}" if mg else "Manuel"
        by_strat_raw[label].append(net_v)

    strategies = []
    for sname, vals in by_strat_raw.items():
        sw = [v for v in vals if v > 0]
        sl = [v for v in vals if v < 0]
        gp, gl = sum(sw), sum(sl)
        pf_s = round(gp / abs(gl), 2) if gl < 0 else (None if gp == 0 else "∞")
        strategies.append({
            "strategy": sname,
            "trades": len(vals),
            "net": round(sum(vals), 2),
            "win_rate_pct": round(100.0 * len(sw) / len(vals), 1) if vals else None,
            "profit_factor": pf_s,
        })
    strategies.sort(key=lambda x: -x["trades"])

    return {
        "initial_balance": round(initial_balance, 2),
        "balance": round(cur_bal, 2),
        "equity": round(cur_eq, 2),
        "floating": floating,
        "net_profit": net_profit,
        "return_pct": return_pct,
        "trades_count": n,
        "trading_days": n_days,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": win_rate,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "payoff_ratio": payoff,
        "expectancy": expectancy,
        "profit_factor": profit_factor,
        "pf_infinite": pf_infinite,
        "recovery_factor": recovery,
        "max_dd_usd": max_dd_usd,
        "max_dd_pct": max_dd_pct,
        "sharpe": sharpe,
        "sortino": sortino,
        "calmar": calmar,
        "volatility_ann_pct": vol_ann_pct,
        "var_95_pct": var_95_pct,
        "var_95_usd": var_95_usd,
        "var_99_pct": var_99_pct,
        "var_99_usd": var_99_usd,
        "cvar_95_pct": cvar_95_pct,
        "cvar_95_usd": cvar_95_usd,
        "strategies": strategies,
    }


def _merge_trades(existing: list[dict], incoming: list[dict]) -> list[dict]:
    by_ticket: dict[str, dict] = {}
    for t in existing + incoming:
        key = str(t.get("ticket") or f"{t.get('date')}:{t.get('symbol')}:{t.get('net')}")
        by_ticket[key] = t
    return sorted(by_ticket.values(), key=lambda x: (int(x.get("time") or 0), str(x.get("date") or "")))[-2000:]


def _sync_from_vps(force: bool = False) -> None:
    global _last_fetch_ts
    now = time.time()
    with _lock:
        if not force and (now - _last_fetch_ts) < CACHE_TTL_S:
            return

    nodes = vps_positions.load_nodes()
    with _lock:
        data = _load_store()
    accs_store: dict[str, dict] = data.setdefault("accounts", {})

    # Assure la présence des 4 comptes attendus (dont Fond propre Blueberry)
    for k, meta in KNOWN_ACCOUNTS.items():
        if k not in accs_store:
            accs_store[k] = {**meta, "closed_trades": [], "open_positions": [], "online": False, "updated_at": None}

    fetched_online_by_node: dict[str, set[str]] = {}
    for node in nodes:
        res = _fetch_node_history(node)
        if not res:
            continue
        nid = node["id"]
        node_online: set[str] = set()
        for inst in res.get("instances") or []:
            acc = inst.get("account") or {}
            login = acc.get("login")
            if not login:
                continue
            k = str(login)
            if inst.get("ok"):
                node_online.add(k)
            known = KNOWN_ACCOUNTS.get(k, {})
            hist = inst.get("history") or {}
            prev = accs_store.get(k, {})
            merged_trades = _merge_trades(prev.get("closed_trades") or [], hist.get("closed_trades") or [])
            init_bal = hist.get("initial_balance") or prev.get("initial_balance") or known.get("initial_balance") or acc.get("balance") or 0.0
            accs_store[k] = {
                "login": int(login),
                "label": prev.get("label") or known.get("label") or f"{node['label']} #{login}",
                "category": known.get("category") or ("ftmo" if "ftmo" in str(acc.get("server") or "").lower() else "other"),
                "server": acc.get("server") or prev.get("server") or "",
                "account_type": acc.get("account_type") or prev.get("account_type") or "Démo",
                "currency": acc.get("currency") or prev.get("currency") or "USD",
                "node_id": nid,
                "online": bool(inst.get("ok")),
                "initial_balance": float(init_bal),
                "balance": float(acc.get("balance") or 0.0),
                "equity": float(acc.get("equity") or 0.0),
                "open_positions": inst.get("positions") or [],
                "closed_trades": merged_trades,
                "imported_summary": prev.get("imported_summary"),
                "updated_at": now,
            }
        fetched_online_by_node[nid] = node_online

    # Marque hors ligne uniquement les comptes d'un nœud sondé avec succès (ici ou dans vps_positions)
    # dont l'instance MT5 ne tourne plus, sans jamais écraser un nœud fraîchement récupéré par un cache périmé.
    live_pos = vps_positions.state()
    live_online = {str(a.get("login")) for a in (live_pos.get("accounts") or []) if a.get("online") and a.get("login")}
    live_nodes = {n.get("id"): n for n in (live_pos.get("nodes") or []) if n.get("id")}
    for k, rec in accs_store.items():
        nid = rec.get("node_id") or ""
        if nid in fetched_online_by_node:
            rec["online"] = k in fetched_online_by_node[nid]
        elif nid in live_nodes:
            ln = live_nodes[nid]
            if ln.get("ok"):
                rec["online"] = k in live_online
            else:
                rec["online"] = False

    with _lock:
        _save_store(data)
        _last_fetch_ts = time.time()


def import_statement(login: str, filename: str, content: str) -> dict:
    """Importe un relevé MT5 HTML/XML/CSV pour un compte (utile si le terminal est fermé)."""
    key = str(login).strip()
    if not key:
        raise ValueError("numéro de compte requis")
    ext = Path(filename or "report.html").suffix.lower()
    if ext == ".csv":
        parsed = vps.parse_csv_result(content)
    else:
        parsed = vps.parse_mt5_report(content)

    raw_trades = parsed.get("trades") or []
    norm_trades = []
    for idx, r in enumerate(raw_trades):
        net_val = None
        for col in ("Profit", "profit", "Net", "net"):
            if col in r:
                net_val = vps._to_float(r[col])
                if net_val is not None:
                    break
        if net_val is None:
            continue
        date_raw = str(r.get("Heure") or r.get("Time") or r.get("Date") or r.get("date") or "")[:10].replace(".", "-")
        norm_trades.append({
            "ticket": str(r.get("Ordre") or r.get("Order") or r.get("Deal") or f"imp_{idx}"),
            "symbol": r.get("Symbole") or r.get("Symbol") or "?",
            "type": str(r.get("Type") or "").upper(),
            "volume": vps._to_float(r.get("Volume") or r.get("volume")) or 0.0,
            "net": round(float(net_val), 2),
            "profit": round(float(net_val), 2),
            "comment": r.get("Commentaire") or r.get("Comment") or "Import relevé",
            "date": date_raw,
            "time": idx,
        })

    with _lock:
        data = _load_store()
        accs = data.setdefault("accounts", {})
        meta = KNOWN_ACCOUNTS.get(key, {"login": key, "label": f"Compte {key}", "category": "other", "account_type": "Réel", "currency": "USD", "initial_balance": 0.0})
        cur = accs.get(key, {**meta, "closed_trades": [], "open_positions": [], "online": False})
        cur["closed_trades"] = _merge_trades(cur.get("closed_trades") or [], norm_trades)
        cur["imported_summary"] = parsed.get("summary") or {}
        if parsed.get("summary", {}).get("net_profit") is not None and cur.get("initial_balance"):
            cur["balance"] = round(float(cur["initial_balance"]) + float(parsed["summary"]["net_profit"]), 2)
            cur["equity"] = cur["balance"]
        cur["updated_at"] = time.time()
        accs[key] = cur
        _save_store(data)
    return overview(refresh=False)


_bg_sync = threading.Event()


def _sync_in_background() -> None:
    """Relève SSH des nœuds hors du chemin de la requête : la page s'affiche avec le dernier relevé connu."""
    if _bg_sync.is_set():
        return
    _bg_sync.set()

    def run() -> None:
        try:
            _sync_from_vps(force=False)
        except Exception as exc:  # un relevé raté n'empêche pas d'afficher le précédent
            log.warning("relevé VPS en tâche de fond : %s", exc)
        finally:
            _bg_sync.clear()

    threading.Thread(target=run, name="track-live-sync", daemon=True).start()


def overview(*, refresh: bool = False) -> dict:
    """Retourne le Track Record complet par compte + agrégé global.

    `refresh=True` relève les nœuds avant de répondre. Sinon, si le relevé a plus de CACHE_TTL_S, il est relancé
    en tâche de fond et la réponse part tout de suite avec le dernier état stocké (horodaté `updated_at`).
    """
    if refresh or (_last_fetch_ts == 0.0 and not HISTORY_PATH.exists()):
        _sync_from_vps(force=refresh)
    elif time.time() - _last_fetch_ts >= CACHE_TTL_S:
        _sync_in_background()
    live_state = vps_positions.state()
    live_by_login = {str(a.get("login")): a for a in (live_state.get("accounts") or []) if a.get("login")}
    live_nodes = {n.get("id"): n for n in (live_state.get("nodes") or []) if n.get("id")}

    with _lock:
        data = _load_store()
    accs_store = data.get("accounts") or {}

    # Fusionne l'état live 60s (équité, positions en cours) sur les comptes en cache
    accounts_out: list[dict] = []
    all_trades: list[dict] = []
    total_init = 0.0
    total_bal = 0.0
    total_eq = 0.0
    total_open_pos = 0

    order_keys = list(KNOWN_ACCOUNTS.keys()) + [k for k in accs_store if k not in KNOWN_ACCOUNTS]
    for k in order_keys:
        rec = accs_store.get(k)
        if not rec:
            continue
        live_a = live_by_login.get(k)
        nid = rec.get("node_id") or ""
        live_node = live_nodes.get(nid)
        if live_a is not None:
            online = bool(live_a.get("online"))
        elif live_node and (live_node.get("checked_at") or 0) >= (rec.get("updated_at") or 0):
            online = False if not live_node.get("ok") else bool(rec.get("online"))
        else:
            online = bool(rec.get("online"))
        bal = live_a.get("balance") if (live_a and live_a.get("balance") is not None) else rec.get("balance")
        eq = live_a.get("equity") if (live_a and live_a.get("equity") is not None) else rec.get("equity")
        open_pos = (live_a.get("positions") if (live_a and live_a.get("positions") is not None) else rec.get("open_positions")) or []
        closed = rec.get("closed_trades") or []
        init_bal = float(rec.get("initial_balance") or 0.0)

        metrics = compute_metrics(
            closed,
            initial_balance=init_bal,
            balance=bal,
            equity=eq,
            imported_summary=rec.get("imported_summary"),
        )
        accounts_out.append({
            "login": rec.get("login") or k,
            "label": rec.get("label") or k,
            "category": rec.get("category") or "other",
            "server": rec.get("server") or "",
            "account_type": rec.get("account_type") or "Démo",
            "currency": rec.get("currency") or "USD",
            "node_id": rec.get("node_id") or "",
            "online": online,
            "updated_at": rec.get("updated_at"),
            "open_positions": open_pos,
            "recent_trades": closed[-20:][::-1],
            "metrics": metrics,
        })

        # Agrégation globale (sur tous les comptes ayant un capital connu)
        if init_bal > 0:
            total_init += init_bal
            total_bal += float(metrics["balance"])
            total_eq += float(metrics["equity"])
        total_open_pos += len(open_pos)
        all_trades.extend(closed)

    global_metrics = compute_metrics(
        all_trades,
        initial_balance=total_init,
        balance=total_bal,
        equity=total_eq,
    )

    # Lecture optionnelle de Horacle Track Record (:8840) pour compatibilité
    tr_base = track.overview()

    return {
        "ok": True,
        "updated_at": time.time(),
        "accounts": accounts_out,
        "global": {
            "accounts_count": len(accounts_out),
            "online_count": sum(1 for a in accounts_out if a["online"]),
            "open_positions_count": total_open_pos,
            "metrics": global_metrics,
        },
        "track_record_api": tr_base if tr_base.get("ok") else None,
    }
