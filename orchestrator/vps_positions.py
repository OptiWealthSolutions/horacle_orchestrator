"""Cron Python multi-VPS & multi-comptes MT5 (Honor + OVHCloud) + alertes & commandes Telegram.

Fonctionnalités :
1. Surveillance multi-nœuds (`data/vps/nodes.json`) :
   - Honor VPS (par défaut 60 s) + OVHCloud VPS (par défaut 300 s / 5 min, configurable 5-10 min) ;
   - détection automatique de toutes les instances `terminal64.exe` par VPS via `mt5_positions.py` ;
   - état unifié de tous les comptes (numéro, type Réel/Démo, solde, équité, PnL, positions) ;
   - notification macOS + Telegram uniquement aux ouvertures/clôtures (aucun spam) ;
   - watchdog unique (avec message « rétabli ») : SSH injoignable, `terminal64.exe`, broker, AutoTrading ;
   - résumé quotidien automatique à 22 h 15 couvrant tous les comptes.
2. Commandes Telegram (`poll_telegram_commands`, accepte `/cmd` ou mot-clé nu ex. `position`, `help`) :
   - `/status`, `/positions`, `/trades`, `/ftmo`, `/logs`, `/backtests`, `/ecosystem`, `/vps`, `/mute`, `/restart_mt5 CONFIRM`, `/help`.
3. Notification Telegram à la fin d'un job VPS (`notify_job_finished`).
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from . import httpclient as httpx
from . import registry, store, vps

log = logging.getLogger("orchestrator.vps_positions")

EVERY_S = 60  # cadence minimale de la boucle asyncio (chaque nœud filtre selon son `poll_seconds`)
VPS_DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "vps"
TELEGRAM_PATH = VPS_DATA_DIR / "telegram.json"
NODES_PATH = VPS_DATA_DIR / "nodes.json"
LOCAL_PROBE_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "mt5_positions.py"

SUMMARY_HOUR = 22
SUMMARY_MINUTE = 15
FTMO_FLOOR_BALANCE = 160_000.0
CPU_TEMP_ALERT_C = 88.0
CPU_TEMP_CLEAR_C = 80.0
SSD_TEMP_ALERT_C = 75.0
SSD_TEMP_CLEAR_C = 68.0

_state: dict = {
    "ok": False,
    "checked_at": None,
    "every_s": EVERY_S,
    "terminal_running": None,
    "terminal": None,
    "account": None,
    "positions": [],
    "orders_count": 0,
    "today": None,
    "nodes": [],
    "accounts": [],
    "totals": {"accounts_count": 0, "positions_count": 0, "balance": 0.0, "equity": 0.0, "floating_pnl": 0.0, "realized_today": 0.0},
    "error": "pas encore vérifié",
}
_node_cache: dict[str, dict] = {}
_node_last_probe: dict[str, float] = {}
_node_ever_ok: dict[str, bool] = {}
_node_thermal: dict[str, dict] = {}
_known_tickets: set[str] | None = None
_alerts: dict[str, bool] = {}
_ssh_fail_streak: dict[str, int] = {}
_last_summary_date: str = ""
_tg_offset: int | None = None
_mute_until: float = 0.0
_last_closed_at: float | None = None
_lock = threading.Lock()


def _is_muted() -> bool:
    with _lock:
        return time.time() < _mute_until


def _ps_encoded(script: str) -> str:
    b64 = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    return f"powershell -NoProfile -EncodedCommand {b64}"


# ── Registre multi-VPS (`data/vps/nodes.json`) ──────────────────────────────

def _default_nodes() -> list[dict]:
    primary = vps.load_config()
    honor_node = {
        "id": "honor",
        "label": primary.get("label") or "Honor VPS (MT5)",
        "ssh_alias": primary.get("ssh_alias") or "",
        "host": primary.get("host") or "100.72.135.100",
        "port": int(primary.get("port") or 22),
        "user": primary.get("user") or "llomb",
        "identity_file": primary.get("identity_file") or "~/.ssh/honor_horacle",
        "os_type": primary.get("os_type") or "windows",
        "strict_host_key": primary.get("strict_host_key") or "yes",
        "connect_timeout": int(primary.get("connect_timeout") or 10),
        "mt5_terminal_path": primary.get("mt5_terminal_path") or r"C:\Program Files\MetaTrader 5\terminal64.exe",
        "enabled": bool(primary.get("enabled", True)),
        "poll_seconds": 60,
        "expected_accounts": 1,
        "account_labels": ["Honor · FTMO Démo 200k"],
        "notes": "FTMO Démo 200k",
    }
    ovh_node = {
        "id": "ovh",
        "label": "OVHCloud VPS (FTMO Réel)",
        "ssh_alias": "",
        "host": "100.115.89.1",
        "port": 22,
        "user": "Administrator",
        "identity_file": primary.get("identity_file") or "~/.ssh/honor_horacle",
        "os_type": "windows",
        "strict_host_key": "accept-new",
        "connect_timeout": 20,
        "mt5_terminal_path": r"C:\Program Files\MetaTrader 5\terminal64.exe",
        "enabled": True,
        "poll_seconds": 300,
        "expected_accounts": 2,
        "account_labels": ["OVH · FTMO Réel #1 (100k)", "OVH · FTMO Réel #2 (100k)"],
        "notes": "2 instances MT5 sur comptes FTMO réels 100k (Tailscale win-7lp04gimka7)",
    }
    return [honor_node, ovh_node]


def _normalize_node(raw: dict, fallback_idx: int = 0) -> dict:
    nid = re.sub(r"[^a-z0-9_-]", "", str(raw.get("id") or f"vps{fallback_idx}").lower()) or f"vps{fallback_idx}"
    labels = raw.get("account_labels")
    if not isinstance(labels, list):
        labels = []
    poll_s = int(raw.get("poll_seconds") or 300)
    poll_s = max(30, min(poll_s, 3600))
    return {
        "id": nid,
        "label": str(raw.get("label") or nid).strip()[:80],
        "ssh_alias": str(raw.get("ssh_alias") or "").strip(),
        "host": str(raw.get("host") or "").strip(),
        "port": max(1, min(int(raw.get("port") or 22), 65535)),
        "user": str(raw.get("user") or "Administrator").strip(),
        "identity_file": str(raw.get("identity_file") or "~/.ssh/honor_horacle").strip(),
        "os_type": str(raw.get("os_type") or "windows").strip().lower(),
        "strict_host_key": "accept-new" if str(raw.get("strict_host_key") or "").strip().lower() == "accept-new" else "yes",
        "connect_timeout": max(2, min(int(raw.get("connect_timeout") or 10), 60)),
        "mt5_terminal_path": str(raw.get("mt5_terminal_path") or r"C:\Program Files\MetaTrader 5\terminal64.exe").strip(),
        "enabled": bool(raw.get("enabled", True)),
        "poll_seconds": poll_s,
        "expected_accounts": max(1, min(int(raw.get("expected_accounts") or 1), 10)),
        "account_labels": [str(x).strip()[:60] for x in labels if str(x).strip()],
        "notes": str(raw.get("notes") or "")[:300],
    }


def load_nodes() -> list[dict]:
    if not NODES_PATH.exists():
        nodes = _default_nodes()
        save_nodes(nodes)
        return nodes
    try:
        raw = json.loads(NODES_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, list) and raw:
            return [_normalize_node(item, i) for i, item in enumerate(raw) if isinstance(item, dict)]
    except (OSError, ValueError) as e:
        log.warning("lecture nodes.json impossible : %s", e)
    return _default_nodes()


def save_nodes(nodes: list[dict]) -> list[dict]:
    cleaned = [_normalize_node(n, i) for i, n in enumerate(nodes)]
    VPS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = NODES_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, NODES_PATH)
    os.chmod(NODES_PATH, 0o600)
    return cleaned


def upsert_node(patch: dict) -> list[dict]:
    if not isinstance(patch, dict):
        raise vps.VpsError("objet JSON attendu")
    nodes = load_nodes()
    nid = re.sub(r"[^a-z0-9_-]", "", str(patch.get("id") or "").lower())
    if not nid:
        raise vps.VpsError("id de nœud requis")
    idx = next((i for i, n in enumerate(nodes) if n["id"] == nid), None)
    base = nodes[idx] if idx is not None else {"id": nid}
    merged = _normalize_node({**base, **patch, "id": nid}, len(nodes))
    if idx is not None:
        nodes[idx] = merged
    else:
        nodes.append(merged)
    return save_nodes(nodes)


def ovh_setup_command(user: str = "Administrator") -> str:
    """Commande PowerShell (Admin) à exécuter une seule fois en RDP sur le VPS OVHCloud."""
    pub_path = Path.home() / ".ssh" / "honor_horacle.pub"
    pub = pub_path.read_text(encoding="utf-8").strip() if pub_path.is_file() else "<COLLEZ_VOTRE_CLE_PUB_ICI>"
    return (
        "# Exécuter dans PowerShell (Administrateur) sur le VPS OVHCloud :\n"
        "Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0\n"
        "Start-Service sshd; Set-Service -Name sshd -StartupType Automatic\n"
        "New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'OpenSSH Server (sshd)' "
        "-Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22 -ErrorAction SilentlyContinue\n"
        f'$pub = "{pub}"\n'
        '$ak = "$env:ProgramData\\ssh\\administrators_authorized_keys"\n'
        'Add-Content -Path $ak -Value $pub -Encoding utf8\n'
        'icacls $ak /inheritance:r /grant "SYSTEM:F" /grant "*S-1-5-32-544:F"\n'
        'New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\\.ssh" | Out-Null\n'
        'Add-Content -Path "$env:USERPROFILE\\.ssh\\authorized_keys" -Value $pub -Encoding utf8\n'
        "$pyExe = \"$env:TEMP\\py312.exe\"\n"
        "Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile $pyExe\n"
        "Start-Process $pyExe -ArgumentList '/quiet InstallAllUsers=1 PrependPath=1' -Wait\n"
        '& "C:\\Program Files\\Python312\\python.exe" -m pip install --quiet MetaTrader5\n'
        "New-Item -ItemType Directory -Force -Path 'C:\\HoracleVPS\\scripts' | Out-Null\n"
        "# Garder Tailscale actif sans session RDP ouverte + empêcher veille/déconnexion\n"
        "if (Test-Path 'C:\\Program Files\\Tailscale\\tailscale.exe') { & 'C:\\Program Files\\Tailscale\\tailscale.exe' set --unattended }\n"
        "powercfg /change standby-timeout-ac 0; powercfg /change hibernate-timeout-ac 0\n"
        "Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Terminal Server\\WinStations\\RDP-Tcp' -Name MaxDisconnectionTime -Value 0 -ErrorAction SilentlyContinue\n"
        "Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Terminal Server\\WinStations\\RDP-Tcp' -Name MaxIdleTime -Value 0 -ErrorAction SilentlyContinue\n"
    )


def _node_to_vps_cfg(node: dict) -> dict:
    base = vps.load_config()
    return {
        **base,
        "enabled": bool(node.get("enabled", True)),
        "label": node.get("label") or node.get("id"),
        "ssh_alias": node.get("ssh_alias") or "",
        "host": node.get("host") or "",
        "port": int(node.get("port") or 22),
        "user": node.get("user") or "Administrator",
        "identity_file": node.get("identity_file") or "~/.ssh/honor_horacle",
        "os_type": node.get("os_type") or "windows",
        "strict_host_key": node.get("strict_host_key") or "accept-new",
        "connect_timeout": int(node.get("connect_timeout") or 10),
        "mt5_terminal_path": node.get("mt5_terminal_path") or base.get("mt5_terminal_path"),
    }


def _remote_probe_cmd() -> str:
    ps = r"""
$ErrorActionPreference = 'Stop'
$hs = "C:\HoracleVPS\scripts\vps_health.ps1"
if (Test-Path $hs) { try { powershell -NoProfile -ExecutionPolicy Bypass -File $hs -ThermalOnly -CacheTtlSeconds 180 } catch {} }
$t = Get-Process terminal64 -ErrorAction SilentlyContinue
if (-not $t) {
  @{ok=$true; terminal_running=$false; instances_count=0; instances=@(); terminal=$null; positions=@(); orders_count=0; account=$null; today=$null; error=$null} | ConvertTo-Json -Compress -Depth 5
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
  @{ok=$false; terminal_running=$true; instances_count=0; instances=@(); positions=@(); orders_count=0; account=$null; error="Python introuvable sur le VPS"} | ConvertTo-Json -Compress -Depth 4
  exit 0
}
$script = "C:\HoracleVPS\scripts\mt5_positions.py"
if (-not (Test-Path $script)) {
  @{ok=$false; terminal_running=$true; instances_count=0; instances=@(); positions=@(); orders_count=0; account=$null; error="Script mt5_positions.py absent sur le VPS"} | ConvertTo-Json -Compress -Depth 4
  exit 0
}
& $py $script
"""
    return _ps_encoded(ps)


def _auto_deploy_probe_script(cfg: dict) -> bool:
    """Pousse `scripts/mt5_positions.py` vers le VPS distant via SCP."""
    if not LOCAL_PROBE_SCRIPT.is_file():
        return False
    try:
        mk = vps.build_ssh_argv(cfg, _ps_encoded("New-Item -ItemType Directory -Force -Path 'C:\\HoracleVPS\\scripts' | Out-Null"))
        subprocess.run(mk, capture_output=True, timeout=15, check=False)
        target = vps._target_spec(cfg)
        scp_argv = vps.build_scp_argv(cfg, str(LOCAL_PROBE_SCRIPT), f"{target}:C:/HoracleVPS/scripts/mt5_positions.py")
        res = subprocess.run(scp_argv, capture_output=True, timeout=20, check=False)
        return res.returncode == 0
    except Exception:
        return False


def _notify_macos(title: str, text: str, sound: str = "Glass") -> None:
    if sys.platform != "darwin":
        return
    clean = lambda s: str(s).replace("\\", " ").replace('"', "'")[:180]
    script = f'display notification "{clean(text)}" with title "{clean(title)}" sound name "{sound}"'
    try:
        subprocess.run(["osascript", "-e", script], timeout=5, check=False, capture_output=True)
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("notification macOS impossible : %s", e)


def _format_pos(p: dict) -> str:
    side = p.get("type") or "?"
    sym = p.get("symbol") or "?"
    vol = p.get("volume")
    pnl = p.get("profit")
    vol_s = f"{vol:.2f}" if isinstance(vol, (int, float)) else "?"
    pnl_s = f"{pnl:+.2f} $" if isinstance(pnl, (int, float)) else ""
    return f"{sym} {side} {vol_s}" + (f" ({pnl_s})" if pnl_s else "")


# ── Configuration & envoi Telegram ──────────────────────────────────────────

def load_telegram_config() -> dict:
    """Charge la config Telegram (`data/vps/telegram.json` ou variables d'environnement)."""
    cfg = {
        "enabled": False,
        "bot_token": os.environ.get("HORACLE_TELEGRAM_BOT_TOKEN", "").strip(),
        "chat_id": os.environ.get("HORACLE_TELEGRAM_CHAT_ID", "").strip(),
        "notify_open": True,
        "notify_close": True,
        "notify_watchdog": True,
        "notify_daily": True,
        "notify_jobs": True,
    }
    if TELEGRAM_PATH.exists():
        try:
            raw = json.loads(TELEGRAM_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k in ("enabled", "notify_open", "notify_close", "notify_watchdog", "notify_daily", "notify_jobs"):
                    if k in raw:
                        cfg[k] = bool(raw[k])
                if raw.get("bot_token"):
                    cfg["bot_token"] = str(raw["bot_token"]).strip()
                if raw.get("chat_id"):
                    cfg["chat_id"] = str(raw["chat_id"]).strip()
        except (OSError, ValueError) as e:
            log.warning("lecture telegram.json impossible : %s", e)
    elif cfg["bot_token"] and cfg["chat_id"]:
        cfg["enabled"] = True
    return cfg


def public_telegram_config() -> dict:
    """Version masquée du token pour exposition API/UI."""
    cfg = load_telegram_config()
    tok = cfg["bot_token"]
    masked = f"{tok[:6]}…{tok[-4:]}" if len(tok) > 12 else ("configuré" if tok else "")
    return {
        "enabled": cfg["enabled"],
        "has_token": bool(tok),
        "token_preview": masked,
        "chat_id": cfg["chat_id"],
        "notify_open": cfg["notify_open"],
        "notify_close": cfg["notify_close"],
        "notify_watchdog": cfg["notify_watchdog"],
        "notify_daily": cfg["notify_daily"],
        "notify_jobs": cfg["notify_jobs"],
        "ready": bool(cfg["enabled"] and tok and cfg["chat_id"]),
    }


def detect_telegram_chat_id(bot_token: str) -> str:
    """Tente de récupérer le dernier chat_id ayant écrit au bot via getUpdates."""
    tok = bot_token.strip()
    if not tok:
        return ""
    r = httpx.get(f"https://api.telegram.org/bot{tok}/getUpdates", timeout=10)
    r.raise_for_status()
    data = r.json()
    for upd in reversed(data.get("result") or []):
        msg = upd.get("message") or upd.get("channel_post") or {}
        cid = (msg.get("chat") or {}).get("id")
        if cid is not None:
            return str(cid)
    return ""


def save_telegram_config(patch: dict) -> dict:
    """Enregistre la config Telegram en 0o600. Auto-détecte le chat_id si absent."""
    cur = load_telegram_config()
    if "bot_token" in patch:
        tok = str(patch.get("bot_token") or "").strip()
        if tok and "…" not in tok:
            cur["bot_token"] = tok
    if "chat_id" in patch:
        cur["chat_id"] = str(patch.get("chat_id") or "").strip()
    for k in ("enabled", "notify_open", "notify_close", "notify_watchdog", "notify_daily", "notify_jobs"):
        if k in patch:
            cur[k] = bool(patch[k])
    if cur["bot_token"] and not cur["chat_id"]:
        try:
            cur["chat_id"] = detect_telegram_chat_id(cur["bot_token"])
        except Exception as e:
            log.warning("auto-détection chat_id Telegram impossible : %s", e)
    TELEGRAM_PATH.parent.mkdir(parents=True, exist_ok=True)
    TELEGRAM_PATH.write_text(json.dumps(cur, indent=2), encoding="utf-8")
    os.chmod(TELEGRAM_PATH, 0o600)
    return public_telegram_config()


def send_telegram(text: str, *, force: bool = False, chat_id: str | None = None) -> dict:
    """Envoie un message via l'API Bot Telegram (`sendMessage`)."""
    cfg = load_telegram_config()
    if not force and not cfg["enabled"]:
        return {"ok": False, "skipped": "telegram désactivé"}
    target_chat = (chat_id or cfg["chat_id"]).strip()
    if not cfg["bot_token"] or not target_chat:
        return {"ok": False, "error": "bot_token ou chat_id manquant"}
    try:
        r = httpx.post(
            f"https://api.telegram.org/bot{cfg['bot_token']}/sendMessage",
            json={"chat_id": target_chat, "text": text, "disable_web_page_preview": True},
            timeout=10,
        )
        body = r.json() if r.content else {}
        if r.status_code >= 400 or not body.get("ok"):
            err = body.get("description") or f"HTTP {r.status_code}"
            log.warning("envoi Telegram échoué : %s", err)
            return {"ok": False, "error": err}
        return {"ok": True, "message_id": (body.get("result") or {}).get("message_id")}
    except (httpx.HTTPError, ValueError) as e:
        log.warning("envoi Telegram impossible : %s", e)
        return {"ok": False, "error": str(e)[:200]}


# ── Watchdog MT5 / SSH / AutoTrading par nœud ───────────────────────────────

def _set_alert(key: str, active: bool, fail_msg: str, ok_msg: str, notify: bool, *, critical: bool = False) -> None:
    with _lock:
        prev = _alerts.get(key, False)
        if active == prev:
            return
        _alerts[key] = active
    event_action = f"watchdog_{key}_{'down' if active else 'up'}"
    msg = fail_msg if active else ok_msg
    if active:
        log.warning("[VPS WATCHDOG] %s", msg)
    else:
        log.info("[VPS WATCHDOG] %s", msg)
    store.log_event("vps_watchdog", event_action, not active, msg[:400])
    if notify:
        if active:
            _notify_macos("Horacle VPS · Alerte", msg, sound="Basso")
        tg_cfg = load_telegram_config()
        if tg_cfg["enabled"] and tg_cfg["notify_watchdog"] and (critical or not _is_muted()):
            send_telegram(msg)


def _evaluate_watchdog(node: dict, data: dict | None, ssh_error: str | None, notify: bool) -> None:
    nid = node["id"]
    nlabel = node["label"]
    if ssh_error:
        with _lock:
            _ssh_fail_streak[nid] = _ssh_fail_streak.get(nid, 0) + 1
            streak = _ssh_fail_streak[nid]
            ever = _node_ever_ok.get(nid, False)
        # Ne pas spammer tant qu'un nouveau VPS (ex: OVHCloud) n'a pas encore été initialisé une 1re fois
        if ever and streak >= 2:
            _set_alert(f"{nid}:ssh", True, f"🚨 {nlabel} · Injoignable en SSH ({ssh_error[:110]})", "", notify, critical=True)
        return

    with _lock:
        _ssh_fail_streak[nid] = 0
        was_ever = _node_ever_ok.get(nid, False)
        _node_ever_ok[nid] = True
    if was_ever:
        _set_alert(f"{nid}:ssh", False, "", f"✅ {nlabel} · Connexion SSH rétablie", notify, critical=True)

    if not data:
        return
    thermal = data.get("thermal") if isinstance(data.get("thermal"), dict) else None
    if thermal:
        with _lock:
            _node_thermal[nid] = thermal
        cpu_t = thermal.get("cpu_temp_c")
        if isinstance(cpu_t, (int, float)):
            cpu_val = float(cpu_t)
            if cpu_val >= CPU_TEMP_ALERT_C:
                _set_alert(
                    f"{nid}:temp_cpu",
                    True,
                    f"🔥 {nlabel} · Surchauffe CPU ({cpu_val:.1f} °C ≥ {CPU_TEMP_ALERT_C:.0f} °C) ! Vérifie la ventilation / capot.",
                    "",
                    notify,
                    critical=True,
                )
            elif cpu_val <= CPU_TEMP_CLEAR_C:
                _set_alert(
                    f"{nid}:temp_cpu",
                    False,
                    "",
                    f"✅ {nlabel} · Température CPU revenue à la normale ({cpu_val:.1f} °C)",
                    notify,
                    critical=True,
                )
        ssd_t = thermal.get("ssd_temp_c")
        if isinstance(ssd_t, (int, float)):
            ssd_val = float(ssd_t)
            if ssd_val >= SSD_TEMP_ALERT_C:
                _set_alert(
                    f"{nid}:temp_ssd",
                    True,
                    f"🔥 {nlabel} · SSD chaud ({ssd_val:.1f} °C ≥ {SSD_TEMP_ALERT_C:.0f} °C)",
                    "",
                    notify,
                    critical=True,
                )
            elif ssd_val <= SSD_TEMP_CLEAR_C:
                _set_alert(
                    f"{nid}:temp_ssd",
                    False,
                    "",
                    f"✅ {nlabel} · Température SSD revenue à la normale ({ssd_val:.1f} °C)",
                    notify,
                    critical=True,
                )

    term_running = data.get("terminal_running")
    if term_running is False:
        _set_alert(f"{nid}:terminal", True, f"🚨 {nlabel} · terminal64.exe est arrêté !", "", notify, critical=True)
        return
    if term_running is True:
        _set_alert(f"{nid}:terminal", False, "", f"✅ {nlabel} · terminal64.exe actif", notify, critical=True)

    if not data.get("ok"):
        return

    instances = data.get("instances") or ([{
        "terminal": data.get("terminal"),
        "account": data.get("account"),
    }] if data.get("terminal") else [])
    for idx, inst in enumerate(instances):
        acc = inst.get("account") or {}
        login = acc.get("login") or f"#{idx + 1}"
        term = inst.get("terminal") or {}
        if "connected" in term:
            connected = bool(term["connected"])
            _set_alert(
                f"{nid}:broker:{login}",
                not connected,
                f"⚠️ {nlabel} ({login}) · MT5 déconnecté du serveur",
                f"✅ {nlabel} ({login}) · MT5 reconnecté au serveur",
                notify,
            )
        if "trade_allowed" in term:
            allowed = bool(term["trade_allowed"])
            _set_alert(
                f"{nid}:autotrading:{login}",
                not allowed,
                f"🛑 {nlabel} ({login}) · AutoTrading MT5 désactivé",
                f"✅ {nlabel} ({login}) · AutoTrading MT5 réactivé",
                notify,
            )


# ── Normalisation des comptes & calcul FTMO ─────────────────────────────────

def _infer_ftmo_tier(balance: float, start_hint: float | None = None) -> float:
    if start_hint and start_hint > 0:
        return float(start_hint)
    for tier in (10_000.0, 25_000.0, 50_000.0, 100_000.0, 200_000.0, 400_000.0):
        if balance <= tier * 1.35:
            return tier
    return 200_000.0


def _build_node_accounts(node: dict, data: dict | None, ssh_error: str | None) -> tuple[list[dict], list[dict]]:
    """Construit la liste des comptes normalisés et positions annotées pour un nœud."""
    nid = node["id"]
    nlabel = node["label"]
    labels = node.get("account_labels") or []
    accounts: list[dict] = []
    all_pos: list[dict] = []

    instances = (data or {}).get("instances") or []
    if not instances and data and data.get("account"):
        instances = [{
            "ok": data.get("ok"),
            "terminal": data.get("terminal"),
            "account": data.get("account"),
            "positions": data.get("positions") or [],
            "orders_count": data.get("orders_count") or 0,
            "today": data.get("today"),
            "error": data.get("error"),
        }]

    if instances:
        for idx, inst in enumerate(instances):
            acc = inst.get("account") or {}
            term = inst.get("terminal") or {}
            pos = list(inst.get("positions") or [])
            today = inst.get("today") or {}
            login = acc.get("login")
            acc_type = acc.get("account_type") or ("Réel" if acc.get("trade_mode") == 2 else "Démo")
            default_lbl = f"{nlabel} #{idx + 1}" if len(instances) > 1 else nlabel
            custom_lbl = labels[idx] if idx < len(labels) else default_lbl
            floating = sum(float(p.get("profit") or 0.0) for p in pos)

            annotated_pos = []
            for p in pos:
                ap = {
                    **p,
                    "node_id": nid,
                    "node_label": nlabel,
                    "account_label": custom_lbl,
                    "account_login": login,
                    "account_type": acc_type,
                }
                annotated_pos.append(ap)
                all_pos.append(ap)

            accounts.append({
                "key": f"{nid}:{login or idx}",
                "node_id": nid,
                "node_label": nlabel,
                "label": custom_lbl,
                "online": bool(inst.get("ok") and not ssh_error),
                "login": login,
                "server": acc.get("server") or "",
                "account_type": acc_type,
                "currency": acc.get("currency") or "USD",
                "balance": acc.get("balance"),
                "equity": acc.get("equity"),
                "floating_pnl": round(floating, 2),
                "margin_free": acc.get("margin_free"),
                "connected": term.get("connected"),
                "trade_allowed": term.get("trade_allowed"),
                "ping_ms": term.get("ping_ms"),
                "positions": annotated_pos,
                "positions_count": len(annotated_pos),
                "orders_count": int(inst.get("orders_count") or 0),
                "today": today,
                "poll_seconds": node["poll_seconds"],
                "error": ssh_error or inst.get("error"),
            })
        return accounts, all_pos

    # Aucune instance active ou SSH pas encore branché : cartes d'attente propres
    exp = max(1, int(node.get("expected_accounts") or 1))
    for idx in range(exp):
        custom_lbl = labels[idx] if idx < len(labels) else (f"{nlabel} #{idx + 1}" if exp > 1 else nlabel)
        accounts.append({
            "key": f"{nid}:pending:{idx}",
            "node_id": nid,
            "node_label": nlabel,
            "label": custom_lbl,
            "online": False,
            "login": None,
            "server": "",
            "account_type": "Réel" if "réel" in custom_lbl.lower() else "Démo",
            "currency": "USD",
            "balance": None,
            "equity": None,
            "floating_pnl": 0.0,
            "margin_free": None,
            "connected": False,
            "trade_allowed": None,
            "ping_ms": None,
            "positions": [],
            "positions_count": 0,
            "orders_count": 0,
            "today": None,
            "poll_seconds": node["poll_seconds"],
            "error": ssh_error or (data or {}).get("error") or "terminal64.exe arrêté",
        })
    return accounts, all_pos


# ── Sonde par nœud ──────────────────────────────────────────────────────────

def _parse_probe_stdout(raw: str) -> dict:
    """Extrait le JSON MT5 (dernière ligne) et fusionne l'éventuel bloc `_thermal`."""
    lines = [ln.strip() for ln in (raw or "").splitlines() if ln.strip()]
    if not lines:
        raise ValueError("réponse sonde vide")
    data = json.loads(lines[-1])
    if len(lines) >= 2 and lines[0].startswith('{"_thermal":'):
        try:
            t_obj = json.loads(lines[0]).get("_thermal")
            if isinstance(t_obj, dict) and "thermal" not in data:
                data["thermal"] = t_obj
        except ValueError:
            pass
    return data


def _probe_single_node(node: dict, notify: bool) -> dict:
    nid = node["id"]
    cfg = _node_to_vps_cfg(node)
    st = vps.config_status(cfg)
    if st.get("connection_state") != "ready":
        err = "VPS SSH non prêt" if cfg.get("enabled") else "nœud désactivé"
        accounts, _ = _build_node_accounts(node, None, err)
        return {
            "id": nid,
            "label": node["label"],
            "host": node["host"],
            "enabled": node["enabled"],
            "poll_seconds": node["poll_seconds"],
            "ok": False,
            "checked_at": time.time(),
            "terminal_running": None,
            "accounts": accounts,
            "positions": [],
            "orders_count": 0,
            "error": err,
        }

    try:
        argv = vps.build_ssh_argv(cfg, _remote_probe_cmd())
        timeout = min(int(cfg.get("connect_timeout") or 10) + 15, 45)
        res = subprocess.run(argv, capture_output=True, timeout=timeout, check=False)
        raw = res.stdout.decode("utf-8", errors="replace").strip()
        if res.returncode != 0 or not raw:
            err_txt = res.stderr.decode("utf-8", errors="replace").strip() or f"SSH exit {res.returncode}"
            raise RuntimeError(err_txt[:220])
        data = _parse_probe_stdout(raw)
        if "Script mt5_positions.py absent" in str(data.get("error") or "") and _auto_deploy_probe_script(cfg):
            res2 = subprocess.run(argv, capture_output=True, timeout=timeout, check=False)
            raw2 = res2.stdout.decode("utf-8", errors="replace").strip()
            if res2.returncode == 0 and raw2:
                data = _parse_probe_stdout(raw2)
    except (subprocess.SubprocessError, ValueError, RuntimeError, vps.VpsError) as e:
        err_msg = str(e)[:220]
        _evaluate_watchdog(node, None, err_msg, notify)
        accounts, _ = _build_node_accounts(node, None, err_msg)
        return {
            "id": nid,
            "label": node["label"],
            "host": node["host"],
            "enabled": node["enabled"],
            "poll_seconds": node["poll_seconds"],
            "ok": False,
            "checked_at": time.time(),
            "terminal_running": None,
            "accounts": accounts,
            "positions": [],
            "orders_count": 0,
            "error": err_msg,
        }

    _evaluate_watchdog(node, data, None, notify)
    accounts, all_pos = _build_node_accounts(node, data, None)
    return {
        "id": nid,
        "label": node["label"],
        "host": node["host"],
        "enabled": node["enabled"],
        "poll_seconds": node["poll_seconds"],
        "ok": bool(data.get("ok")),
        "checked_at": time.time(),
        "terminal_running": data.get("terminal_running"),
        "terminal": data.get("terminal"),
        "account": data.get("account"),
        "today": data.get("today"),
        "thermal": data.get("thermal") or _node_thermal.get(nid),
        "accounts": accounts,
        "positions": all_pos,
        "orders_count": int(data.get("orders_count") or 0),
        "error": data.get("error"),
    }


# ── Résumé quotidien (22 h 15) ──────────────────────────────────────────────

def _format_daily_summary(st: dict) -> str:
    accounts = st.get("accounts") or []
    day_str = datetime.now().date().isoformat()
    totals = st.get("totals") or {}
    lines = [f"📊 Bilan MT5 du {day_str} · {len(accounts)} compte(s)"]
    for a in accounts:
        lbl = a.get("label") or a.get("node_label")
        if not a.get("online"):
            lines.append(f"• {lbl} : hors ligne ({a.get('error') or '—'})")
            continue
        today = a.get("today") or {}
        bal = float(a.get("balance") or 0.0)
        eq = float(a.get("equity") or 0.0)
        realized = float(today.get("realized_pnl") or 0.0)
        fl = float(a.get("floating_pnl") or 0.0)
        tier = _infer_ftmo_tier(bal)
        floor10 = tier * 0.90
        lines.append(
            f"• {lbl} (#{a.get('login')}, {a.get('account_type')}) : "
            f"éq {eq:,.2f} $ | jour {realized:+.2f} $ | fl {fl:+.2f} $ | "
            f"{today.get('opened_count', 0)}/{today.get('closed_count', 0)} tr | marge 10% {eq - floor10:+,.0f} $".replace(",", " ")
        )
    if totals.get("equity"):
        lines.append(f"Total : solde {totals['balance']:,.2f} $ · équité {totals['equity']:,.2f} $".replace(",", " "))
    return "\n".join(lines)


def _maybe_send_daily_summary(st: dict, notify: bool) -> None:
    global _last_summary_date
    if not notify or not st.get("ok"):
        return
    now = datetime.now()
    if (now.hour, now.minute) < (SUMMARY_HOUR, SUMMARY_MINUTE):
        return
    day_str = now.date().isoformat()
    with _lock:
        if _last_summary_date == day_str:
            return
    recent = store.events_of("vps_positions", 30)
    if any(e.get("action") == "daily_summary" and day_str in str(e.get("detail") or "") for e in recent):
        with _lock:
            _last_summary_date = day_str
        return

    tg_cfg = load_telegram_config()
    if not (tg_cfg["enabled"] and tg_cfg["notify_daily"]) or _is_muted():
        return
    res = send_telegram(_format_daily_summary(st))
    if res.get("ok"):
        with _lock:
            _last_summary_date = day_str
        store.log_event("vps_positions", "daily_summary", True, day_str)


# ── Sonde globale multi-VPS ─────────────────────────────────────────────────

def _ticket_uid(p: dict) -> str:
    return f"{p.get('node_id', 'honor')}:{p.get('account_login', '')}:{p.get('ticket')}"


def check(notify: bool = True, *, due_only: bool = False) -> dict:
    """Sonde les nœuds VPS actifs (ou uniquement ceux arrivés à échéance si `due_only=True`)."""
    global _known_tickets, _last_closed_at
    nodes = load_nodes()
    now_ts = time.time()
    enabled_nodes = [n for n in nodes if n.get("enabled")]

    # Compatibilité avec les tests unitaires qui mockent `vps.load_config` / `vps.config_status`
    primary_cfg = vps.load_config()
    primary_st = vps.config_status(primary_cfg)
    if not enabled_nodes or (len(nodes) == 2 and nodes[0]["id"] == "honor" and primary_st.get("connection_state") != "ready" and not nodes[1].get("enabled")):
        err = "VPS SSH non prêt" if primary_cfg.get("enabled") else "pont SSH VPS désactivé"
        with _lock:
            _state.update({
                "ok": False,
                "checked_at": now_ts,
                "every_s": EVERY_S,
                "terminal_running": None,
                "terminal": None,
                "positions": [],
                "orders_count": 0,
                "error": err,
            })
        return state()

    node_results: list[dict] = []
    for node in nodes:
        nid = node["id"]
        if not node.get("enabled"):
            accounts, _ = _build_node_accounts(node, None, "désactivé")
            node_results.append({
                "id": nid, "label": node["label"], "host": node["host"],
                "enabled": False, "poll_seconds": node["poll_seconds"],
                "ok": False, "checked_at": None, "terminal_running": None,
                "accounts": accounts, "positions": [], "orders_count": 0, "error": "désactivé",
            })
            continue
        with _lock:
            last_t = _node_last_probe.get(nid, 0.0)
            cached = _node_cache.get(nid)
        effective_interval = (
            min(node["poll_seconds"], EVERY_S)
            if (cached is not None and not cached.get("ok"))
            else node["poll_seconds"]
        )
        if due_only and cached is not None and (now_ts - last_t) < effective_interval:
            node_results.append(cached)
            continue
        res = _probe_single_node(node, notify)
        with _lock:
            _node_last_probe[nid] = time.time()
            _node_cache[nid] = res
        node_results.append(res)

    all_accounts: list[dict] = []
    all_positions: list[dict] = []
    total_orders = 0
    for nr in node_results:
        all_accounts.extend(nr.get("accounts") or [])
        all_positions.extend(nr.get("positions") or [])
        total_orders += int(nr.get("orders_count") or 0)

    tot_bal = round(sum(float(a["balance"]) for a in all_accounts if isinstance(a.get("balance"), (int, float))), 2)
    tot_eq = round(sum(float(a["equity"]) for a in all_accounts if isinstance(a.get("equity"), (int, float))), 2)
    tot_fl = round(sum(float(a.get("floating_pnl") or 0.0) for a in all_accounts), 2)
    tot_real = round(sum(float((a.get("today") or {}).get("realized_pnl") or 0.0) for a in all_accounts), 2)

    honor_res = next((r for r in node_results if r["id"] == "honor"), node_results[0] if node_results else {})
    any_ok = any(r.get("ok") for r in node_results)

    tickets = {_ticket_uid(p) for p in all_positions if p.get("ticket") is not None}
    pos_by_uid = {_ticket_uid(p): p for p in all_positions if p.get("ticket") is not None}

    with _lock:
        prev = _known_tickets
        _known_tickets = tickets
        _state.update({
            "ok": any_ok,
            "checked_at": now_ts,
            "every_s": EVERY_S,
            "terminal_running": honor_res.get("terminal_running"),
            "terminal": honor_res.get("terminal"),
            "account": honor_res.get("account"),
            "positions": all_positions,
            "orders_count": total_orders,
            "today": honor_res.get("today"),
            "nodes": node_results,
            "accounts": all_accounts,
            "totals": {
                "accounts_count": len(all_accounts),
                "online_count": sum(1 for a in all_accounts if a.get("online")),
                "positions_count": len(all_positions),
                "balance": tot_bal,
                "equity": tot_eq,
                "floating_pnl": tot_fl,
                "realized_today": tot_real,
            },
            "error": None if any_ok else (honor_res.get("error") or "aucun VPS joignable"),
        })

    if any_ok:
        if prev is None:
            if all_positions:
                summary = ", ".join(f"[{p.get('account_label')}] {_format_pos(p)}" for p in all_positions[:4])
                store.log_event("vps_positions", "snapshot", True, f"{len(all_positions)} position(s) : {summary}"[:400])
        else:
            opened_uids = tickets - prev
            closed_uids = prev - tickets
            if opened_uids:
                opened = [pos_by_uid[u] for u in sorted(opened_uids) if u in pos_by_uid]
                summary = ", ".join(f"[{p.get('account_label')}] {_format_pos(p)}" for p in opened[:4])
                msg = f"{len(opened)} nouvelle(s) position(s) MT5 : {summary}"
                log.info("[VPS POS] %s", msg)
                store.log_event("vps_positions", "opened", True, msg[:400])
                if notify:
                    _notify_macos("Horacle VPS · Position ouverte", summary)
                    tg_cfg = load_telegram_config()
                    if tg_cfg["enabled"] and tg_cfg["notify_open"] and not _is_muted():
                        lines = [f"📈 {len(opened)} nouvelle(s) position(s) MT5"]
                        for p in opened[:6]:
                            sl_s = p.get("sl") or "—"
                            tp_s = p.get("tp") or "—"
                            lines.append(
                                f"• [{p.get('account_label')} #{p.get('account_login')}] "
                                f"{p.get('symbol')} {p.get('type')} {p.get('volume')} "
                                f"@ {p.get('price_open')} (SL {sl_s} / TP {tp_s}) #{p.get('ticket')}"
                            )
                        lines.append(f"Équité cumulée : {tot_eq:,.2f} $".replace(",", " "))
                        send_telegram("\n".join(lines))
            if closed_uids:
                with _lock:
                    _last_closed_at = time.time()
                msg = f"{len(closed_uids)} position(s) MT5 clôturée(s) · reste {len(all_positions)} ouverte(s)"
                log.info("[VPS POS] %s", msg)
                store.log_event("vps_positions", "closed", True, msg[:400])
                try:
                    from . import track_live

                    track_live.sync_background(force=True)
                except Exception as exc:
                    log.debug("sync track_live après clôture : %s", exc)
                if notify:
                    tg_cfg = load_telegram_config()
                    if tg_cfg["enabled"] and tg_cfg["notify_close"] and not _is_muted():
                        eq_s = f"\nÉquité cumulée : {tot_eq:,.2f} $".replace(",", " ") if tot_eq else ""
                        send_telegram(f"🔔 {msg}{eq_s}")

    cur_state = state()
    _maybe_send_daily_summary(cur_state, notify)
    return cur_state


def state() -> dict:
    with _lock:
        return {
            "ok": _state["ok"],
            "checked_at": _state["checked_at"],
            "every_s": _state["every_s"],
            "terminal_running": _state["terminal_running"],
            "terminal": dict(_state["terminal"]) if isinstance(_state["terminal"], dict) else None,
            "account": dict(_state["account"]) if isinstance(_state["account"], dict) else None,
            "positions": list(_state["positions"]),
            "orders_count": _state["orders_count"],
            "today": dict(_state["today"]) if isinstance(_state["today"], dict) else None,
            "nodes": list(_state["nodes"]),
            "accounts": list(_state["accounts"]),
            "totals": dict(_state["totals"]),
            "thermal": {k: dict(v) for k, v in _node_thermal.items()},
            "alerts": dict(_alerts),
            "last_closed_at": _last_closed_at,
            "error": _state["error"],
        }


# ── Commandes Telegram (/status, /positions, /ftmo, /vps, /help…) ──────────

def _cmd_positions_text() -> str:
    st = check(notify=False)
    accounts = st.get("accounts") or []
    totals = st.get("totals") or {}
    if not accounts:
        return f"❌ Aucun compte configuré ({st.get('error') or '—'})."
    eq_tot = float(totals.get("equity") or 0.0)
    fl_tot = float(totals.get("floating_pnl") or 0.0)
    lines = [
        f"📊 Positions par compte · {totals.get('positions_count', 0)} ouverte(s) · "
        f"PnL {fl_tot:+.2f} $ · Équité {eq_tot:,.2f} $".replace(",", " ")
    ]
    for a in accounts:
        lbl = a.get("label") or a.get("node_label")
        if not a.get("online"):
            lines.append(f"\n▸ {lbl} — ⚠️ hors ligne ({str(a.get('error') or '—')[:60]})")
            continue
        eq = float(a.get("equity") or 0.0)
        lines.append(f"\n▸ {lbl} (#{a.get('login')} · {a.get('account_type')} · {eq:,.2f} $)".replace(",", " "))
        pos = a.get("positions") or []
        if not pos:
            lines.append("  Aucune position ouverte")
        else:
            for p in pos[:8]:
                lines.append(
                    f"  • {p.get('symbol')} {p.get('type')} {p.get('volume')} "
                    f"@ {p.get('price_open')} → {p.get('price_current')} | {float(p.get('profit') or 0):+.2f} $ (#{p.get('ticket')})"
                )
            if len(pos) > 8:
                lines.append(f"  … +{len(pos) - 8} autre(s)")
    return "\n".join(lines)


def _temp_badge(cpu_t: float | None, ssd_t: float | None) -> str:
    parts = []
    if isinstance(cpu_t, (int, float)):
        ic = "🔥" if cpu_t >= CPU_TEMP_ALERT_C else ("🟠" if cpu_t >= 72.0 else "🌡")
        parts.append(f"{ic} CPU {cpu_t:.1f} °C")
    if isinstance(ssd_t, (int, float)):
        parts.append(f"SSD {ssd_t:.1f} °C")
    return " · ".join(parts)


def _cmd_status_text() -> str:
    st = check(notify=False)
    accounts = st.get("accounts") or []
    totals = st.get("totals") or {}
    if not accounts:
        return f"🚨 Aucune donnée VPS ({st.get('error') or '—'})"
    lines = [
        f"🟢 Statut Multi-VPS · {totals.get('online_count', 0)}/{totals.get('accounts_count', 0)} comptes en ligne",
        f"• Total Solde : {totals.get('balance', 0):,.2f} $ · Équité : {totals.get('equity', 0):,.2f} $ · Flottant : {totals.get('floating_pnl', 0):+.2f} $".replace(",", " "),
    ]
    honor_th = (st.get("thermal") or {}).get("honor") or next(
        (n.get("thermal") for n in (st.get("nodes") or []) if n.get("id") == "honor" and n.get("thermal")),
        None,
    )
    if isinstance(honor_th, dict):
        t_str = _temp_badge(honor_th.get("cpu_temp_c"), honor_th.get("ssd_temp_c"))
        if t_str:
            lines.append(f"• Honor thermique : {t_str}")
    for a in accounts:
        lbl = a.get("label") or a.get("node_label")
        if not a.get("online"):
            lines.append(f"\n🔴 {lbl} : hors ligne ({str(a.get('error') or '—')[:70]})")
            continue
        today = a.get("today") or {}
        bal = float(a.get("balance") or 0.0)
        eq = float(a.get("equity") or 0.0)
        at = "OUI" if a.get("trade_allowed") else "NON"
        br = "OK" if a.get("connected") else "OFF"
        lines.append(
            f"\n🟢 {lbl} (#{a.get('login')} · {a.get('account_type')})\n"
            f"  Solde {bal:,.2f} $ · Éq {eq:,.2f} $ · Pos {a.get('positions_count', 0)} ({a.get('floating_pnl', 0):+.2f} $)\n"
            f"  Broker {br} ({a.get('ping_ms', '—')} ms) · AutoTrading {at} · Jour {today.get('opened_count', 0)}/{today.get('closed_count', 0)} ({today.get('realized_pnl', 0.0):+.2f} $)".replace(",", " ")
        )
    return "\n".join(lines)


def _fmt_cpu_pct(val: object) -> str:
    return f"{float(val):.1f}" if isinstance(val, float) else str(val if val is not None else "—")


def _cmd_vps_text() -> str:
    nodes = [n for n in load_nodes() if n.get("enabled")]
    lines = []
    for n in nodes:
        cfg = _node_to_vps_cfg(n)
        try:
            h = vps.probe_health(cfg)
            if not h.get("ok"):
                lines.append(f"🖥 {n['label']} ({n['host']}) : ❌ {h.get('error')}")
                continue
            m = h.get("metrics") or {}
            t_str = _temp_badge(m.get("cpu_temp_c"), m.get("ssd_temp_c"))
            temp_line = f"\n• {t_str}" if t_str else ""
            lines.append(
                f"🖥 {n['label']} ({n['host']} · poll {n['poll_seconds']}s)\n"
                f"• {m.get('os', '—')} · CPU {_fmt_cpu_pct(m.get('cpu_pct'))}%\n"
                f"• RAM {m.get('ram_free_mb', '—')}/{m.get('ram_total_mb', '—')} Mo · C: {m.get('disk_free_gb', '—')} Go · MT5 {m.get('mt5_processes', '—')}"
                f"{temp_line}"
            )
        except vps.VpsError as e:
            lines.append(f"🖥 {n['label']} ({n['host']}) : ❌ {e}")
    return "\n\n".join(lines) or "❌ Aucun VPS activé."


def _cmd_temp_text() -> str:
    nodes = [n for n in load_nodes() if n.get("enabled")]
    if not nodes:
        return "❌ Aucun VPS activé."
    lines = ["🌡 Sonde thermique VPS :"]
    for n in nodes:
        cfg = _node_to_vps_cfg(n)
        try:
            h = vps.probe_health(cfg)
        except vps.VpsError as e:
            lines.append(f"\n▸ {n['label']} : ❌ {e}")
            continue
        if not h.get("ok"):
            lines.append(f"\n▸ {n['label']} : ❌ {h.get('error')}")
            continue
        m = h.get("metrics") or {}
        cpu_t = m.get("cpu_temp_c")
        ssd_t = m.get("ssd_temp_c")
        cpu_pct_s = _fmt_cpu_pct(m.get("cpu_pct"))
        if isinstance(cpu_t, (int, float)) or isinstance(ssd_t, (int, float)):
            with _lock:
                _node_thermal[n["id"]] = {
                    "cpu_temp_c": cpu_t,
                    "ssd_temp_c": ssd_t,
                    "source": m.get("temp_source"),
                    "sampled_at": int(time.time()),
                }
            if isinstance(cpu_t, (int, float)):
                status_lbl = "🔥 Surchauffe" if cpu_t >= CPU_TEMP_ALERT_C else ("🟠 Tiède" if cpu_t >= 72.0 else "🟢 Normal")
                avg_s = f" (moy. {m['cpu_core_avg_c']:.1f} °C)" if isinstance(m.get("cpu_core_avg_c"), (int, float)) else ""
                lines.append(f"\n▸ {n['label']} — {status_lbl}\n• CPU Package : {cpu_t:.1f} °C{avg_s} · Charge {cpu_pct_s}%")
            else:
                lines.append(f"\n▸ {n['label']}\n• Charge CPU : {cpu_pct_s}%")
            cores = m.get("core_temps") or {}
            if isinstance(cores, dict) and cores:
                core_bits = " · ".join(f"{k.replace('CPU ', '')}: {v:.0f}°C" for k, v in sorted(cores.items()) if isinstance(v, (int, float)))
                if core_bits:
                    lines.append(f"• Cœurs : {core_bits}")
            if isinstance(ssd_t, (int, float)):
                max_s = f" (seuil {m['ssd_max_c']:.0f} °C)" if isinstance(m.get("ssd_max_c"), (int, float)) else ""
                lines.append(f"• SSD NVMe : {ssd_t:.1f} °C{max_s}")
            ka_s = "actif" if m.get("keep_awake") else "inactif"
            lines.append(f"• MT5 : {m.get('mt5_processes', '—')} proc. · Anti-veille : {ka_s} · Alerte ≥ {CPU_TEMP_ALERT_C:.0f} °C")
        else:
            lines.append(f"\n▸ {n['label']} : ℹ️ Aucune sonde matérielle (VM cloud) · CPU {cpu_pct_s}%")
    return "\n".join(lines)


def _cmd_logs_text(n_raw: str = "") -> str:
    try:
        n = max(1, min(int(n_raw), 30)) if n_raw.strip() else 15
    except ValueError:
        n = 15
    cfg = vps.load_config()
    if vps.config_status(cfg).get("connection_state") != "ready":
        return "❌ Pont SSH VPS non prêt."
    ps = f"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$mq = Join-Path $env:APPDATA "MetaQuotes\\Terminal"
$f = Get-ChildItem $mq -Directory -ErrorAction SilentlyContinue |
  Where-Object {{ $_.Name -notin @("Common","Community","Help") }} |
  ForEach-Object {{ Get-ChildItem (Join-Path $_.FullName "MQL5\\Logs") -Filter "*.log" -File -ErrorAction SilentlyContinue }} |
  Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $f) {{ Write-Output "Aucun fichier MQL5\\Logs trouvé."; exit 0 }}
Write-Output ("LOG: " + $f.Name + " (" + $f.LastWriteTime.ToString("dd/MM HH:mm:ss") + ")")
Get-Content $f.FullName -Tail {n}
"""
    try:
        argv = vps.build_ssh_argv(cfg, _ps_encoded(ps))
        res = subprocess.run(argv, capture_output=True, timeout=20, check=False)
        out = res.stdout.decode("utf-8", errors="replace").strip()
        if res.returncode != 0 and not out:
            return f"❌ Erreur SSH : {res.stderr.decode('utf-8', errors='replace').strip()[:200]}"
        if not out:
            return "📭 Log MQL5 vide."
        return f"📜 MQL5 Logs Honor ({n} dern. lignes) :\n{out[-3400:]}"
    except (subprocess.SubprocessError, vps.VpsError) as e:
        return f"❌ Lecture logs impossible : {e}"


def _cmd_trades_text() -> str:
    st = check(notify=False)
    accounts = [a for a in (st.get("accounts") or []) if a.get("online")]
    if not accounts:
        return f"❌ Aucun compte MT5 en ligne ({st.get('error') or '—'})."
    lines = ["🧾 Trades du jour par compte :"]
    any_deals = False
    for a in accounts:
        today = a.get("today") or {}
        deals = today.get("deals") or []
        lines.append(
            f"\n▸ {a.get('label')} (#{a.get('login')}) · {today.get('opened_count', 0)} IN / {today.get('closed_count', 0)} OUT · {today.get('realized_pnl', 0.0):+.2f} $"
        )
        if not deals:
            lines.append("  Aucun deal aujourd'hui")
            continue
        any_deals = True
        for d in deals[-10:]:
            net_s = f" | {float(d.get('net') or 0):+.2f} $" if d.get("entry") != "IN" else ""
            lines.append(f"  • {d.get('time')} [{d.get('entry')}] {d.get('symbol')} {d.get('type')} {d.get('volume')} @ {d.get('price')}{net_s}")
    if not any_deals:
        return "\n".join(lines)
    return "\n".join(lines)


def _cmd_ftmo_text() -> str:
    st = check(notify=False)
    accounts = [a for a in (st.get("accounts") or []) if a.get("online")]
    if not accounts:
        return f"❌ Aucun compte MT5 en ligne ({st.get('error') or '—'})."
    lines = ["🏦 Suivi FTMO par compte :"]
    for a in accounts:
        bal = float(a.get("balance") or 0.0)
        eq = float(a.get("equity") or 0.0)
        today = a.get("today") or {}
        realized = float(today.get("realized_pnl") or 0.0)
        floating = float(a.get("floating_pnl") or 0.0)
        day_pnl = realized + floating
        tier = _infer_ftmo_tier(bal)
        daily_rem = tier * 0.05 + day_pnl
        floor10 = tier * 0.90
        target10 = tier * 1.10
        lines.append(
            f"\n▸ {a.get('label')} (#{a.get('login')} · {a.get('account_type')} {int(tier // 1000)}k)\n"
            f"  Solde {bal:,.2f} $ · Éq {eq:,.2f} $ · Jour {day_pnl:+,.2f} $\n"
            f"  Marge jour (5%) : {daily_rem:,.2f} $ · Marge DD 10% : {eq - floor10:+,.2f} $ · Obj +10% : {target10 - eq:,.2f} $".replace(",", " ")
        )
    return "\n".join(lines)


def _cmd_backtests_text() -> str:
    jobs = store.vps_jobs(limit=5)
    if not jobs:
        return "📭 Aucun job VPS enregistré."
    icons = {"completed": "✅", "failed": "❌", "running": "⏳", "queued": "🕒", "prepared": "📝", "cancelled": "🚫"}
    lines = ["🧪 5 derniers jobs VPS :"]
    for j in jobs:
        ic = icons.get(j.get("status"), "•")
        s = j.get("summary") or {}
        extra = ""
        if j.get("kind") == "mt5_backtest" and s:
            bits = []
            if s.get("net_profit") is not None:
                bits.append(f"{float(s['net_profit']):+.0f}$")
            if s.get("profit_factor") is not None:
                bits.append(f"PF {s['profit_factor']}")
            if s.get("max_drawdown_pct") is not None:
                bits.append(f"DD {s['max_drawdown_pct']}%")
            if s.get("total_trades") is not None:
                bits.append(f"{s['total_trades']} tr")
            if bits:
                extra = " · " + " | ".join(bits)
        elif j.get("kind") == "mt5_compile" and s:
            extra = f" · {s.get('errors', '?')} err / {s.get('warnings', '?')} warn"
        elif j.get("error"):
            extra = f" · {str(j['error'])[:60]}"
        lines.append(f"{ic} {j.get('title') or j.get('job_uid')} [{j.get('status')}]{extra}")
    return "\n".join(lines)


def _cmd_ecosystem_text() -> str:
    try:
        port = registry.load().port
        r = httpx.get(f"http://127.0.0.1:{port}/api/ecosystem", timeout=8)
        r.raise_for_status()
        d = r.json()
    except Exception as e:
        return f"❌ Écosystème injoignable : {e}"
    counts = d.get("counts") or {}
    lines = [f"🧭 Écosystème Horacle · up {counts.get('up', 0)} · down {counts.get('down', 0)} · idle {counts.get('idle', 0)}"]
    for p in d.get("projects") or []:
        svcs = []
        for s in p.get("services") or []:
            st_val = (s.get("status") or {}).get("state") or "idle"
            if s.get("role") == "dev" and st_val != "up":
                continue
            svcs.append((s.get("id"), st_val))
        if not svcs:
            continue
        states_str = ", ".join(f"{sid}:{st_val}" for sid, st_val in svcs)
        bad = any(st_val == "down" for _, st_val in svcs)
        ic = "🔴" if bad else ("🟢" if any(st_val == "up" for _, st_val in svcs) else "⚪")
        lines.append(f"{ic} {p.get('name')} — {states_str}")
    return "\n".join(lines)


def _cmd_mute_text(arg: str = "") -> str:
    global _mute_until
    tok = arg.strip().lower()
    if not tok:
        with _lock:
            until = _mute_until
        if time.time() < until:
            rem_min = max(1, int((until - time.time()) // 60))
            return f"🔕 Alertes non critiques en pause ({rem_min} min restantes). Envoie `/mute off` pour réactiver."
        return "🔔 Alertes actives. Usage : `/mute 2h`, `/mute 30m`, `/mute off`."
    if tok in ("off", "0", "stop", "non"):
        with _lock:
            _mute_until = 0.0
        return "🔔 Notifications Telegram réactivées."
    m = re.match(r"^(\d+)\s*([mhd])$", tok)
    if not m:
        return "❓ Durée invalide. Exemples : `/mute 30m`, `/mute 2h`, `/mute 1d`, `/mute off`."
    val, unit = int(m.group(1)), m.group(2)
    mult = {"m": 60, "h": 3600, "d": 86400}[unit]
    secs = min(val * mult, 7 * 86400)
    with _lock:
        _mute_until = time.time() + secs
    until_s = datetime.fromtimestamp(_mute_until).strftime("%d/%m %H:%M")
    return f"🔕 Alertes non critiques en sourdine jusqu'au {until_s} (le watchdog critique SSH/MT5 reste actif)."


def _cmd_restart_mt5_text(arg: str = "") -> str:
    if arg.strip().upper() != "CONFIRM":
        return "⚠️ Action sensible : redémarrer `terminal64.exe` sur Honor coupe et relance MT5.\nConfirme avec : `/restart_mt5 CONFIRM`"
    cfg = vps.load_config()
    if vps.config_status(cfg).get("connection_state") != "ready":
        return "❌ Pont SSH VPS non prêt."
    mt_path = cfg.get("mt5_terminal_path") or r"C:\Program Files\MetaTrader 5\terminal64.exe"
    ps = f"""
$ErrorActionPreference = 'Stop'
Stop-Process -Name terminal64 -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2
$exe = '{mt_path.replace("'", "''")}'
if (-not (Test-Path $exe)) {{ throw "terminal64 introuvable : $exe" }}
$tname = "HoracleRestartMT5"
$act = New-ScheduledTaskAction -Execute $exe
$pr = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $tname -Action $act -Principal $pr -Force | Out-Null
Start-ScheduledTask -TaskName $tname
Start-Sleep -Seconds 4
Unregister-ScheduledTask -TaskName $tname -Confirm:$false -ErrorAction SilentlyContinue
$p = Get-Process terminal64 -ErrorAction SilentlyContinue
if ($p) {{ Write-Output ("OK PID=" + $p.Id) }} else {{ Write-Output "WARN: processus non détecté après 4s" }}
"""
    try:
        argv = vps.build_ssh_argv(cfg, _ps_encoded(ps))
        res = subprocess.run(argv, capture_output=True, timeout=30, check=False)
        out = res.stdout.decode("utf-8", errors="replace").strip()
        err = res.stderr.decode("utf-8", errors="replace").strip()
        ok = res.returncode == 0 and "OK PID=" in out
        store.log_event("vps_positions", "restart_mt5", ok, (out or err)[:300])
        if ok:
            return f"🔄 MT5 redémarré sur Honor ({out}). Attends ~15 s puis vérifie `/status`."
        return f"⚠️ Redémarrage MT5 incertain : {out or err[:200]}"
    except (subprocess.SubprocessError, vps.VpsError) as e:
        store.log_event("vps_positions", "restart_mt5", False, str(e)[:300])
        return f"❌ Échec redémarrage MT5 : {e}"


def _cmd_help_text() -> str:
    st = state()
    accs = st.get("accounts") or []
    acc_lines = []
    if accs:
        for a in accs:
            num_s = f" #{a['login']}" if a.get("login") else ""
            stat_s = "en ligne" if a.get("online") else "hors ligne"
            acc_lines.append(f"• {a.get('label')}{num_s} ({a.get('account_type')}, {stat_s})")
    else:
        for n in load_nodes():
            acc_lines.append(f"• {n['label']} ({n['host']} · poll {n['poll_seconds']}s)")
    return (
        "🤖 Commandes @honorvpsbot :\n"
        "/status — État de tous les comptes, AutoTrading et équité\n"
        "/positions (ou « position ») — Positions ouvertes par compte\n"
        "/trades — Deals exécutés aujourd'hui par compte\n"
        "/ftmo — Marge perte jour/totale et objectif par compte\n"
        "/logs [N] — Dernières lignes MQL5\\Logs sur Honor\n"
        "/backtests — 5 derniers jobs/backtests MT5\n"
        "/ecosystem — État des services Horacle sur le Mac\n"
        "/vps — Santé CPU / RAM / Disque / Température de tous les VPS\n"
        "/temp (ou « temperature ») — Sonde thermique détaillée CPU & SSD Honor\n"
        "/mute [2h|off] — Pause des alertes non critiques\n"
        "/apply — 3 postes du jour et objectif candidatures\n"
        "/mobile — Liens de la page mobile (écran d'accueil iPhone)\n"
        "/restart_mt5 CONFIRM — Relancer terminal64.exe sur Honor\n"
        "/help — Cette aide\n\n"
        "📌 Comptes suivis :\n" + "\n".join(acc_lines)
    )


_BARE_ALIASES = {
    "position": "/positions", "positions": "/positions", "pos": "/positions",
    "status": "/status", "statut": "/status", "comptes": "/status",
    "trades": "/trades", "trade": "/trades", "today": "/trades",
    "ftmo": "/ftmo",
    "logs": "/logs", "log": "/logs",
    "backtest": "/backtests", "backtests": "/backtests", "jobs": "/backtests",
    "ecosystem": "/ecosystem", "services": "/ecosystem",
    "vps": "/vps",
    "temp": "/temp", "temperature": "/temp", "température": "/temp", "chauffe": "/temp", "sonde": "/temp",
    "apply": "/apply", "stage": "/apply", "stages": "/apply", "candidature": "/apply",
    "help": "/help", "aide": "/help",
    "mobile": "/mobile", "lien": "/mobile", "liens": "/mobile", "app": "/mobile",
}


def handle_telegram_command(text: str) -> str | None:
    parts = (text or "").strip().split(maxsplit=1)
    if not parts:
        return None
    raw_cmd = parts[0].split("@")[0].lower()
    cmd = _BARE_ALIASES.get(raw_cmd, raw_cmd)
    arg = parts[1] if len(parts) > 1 else ""
    if cmd in ("/positions", "/pos"):
        return _cmd_positions_text()
    if cmd in ("/status", "/start"):
        return _cmd_status_text()
    if cmd == "/vps":
        return _cmd_vps_text()
    if cmd in ("/temp", "/temperature", "/température", "/sonde"):
        return _cmd_temp_text()
    if cmd in ("/logs", "/ea"):
        return _cmd_logs_text(arg)
    if cmd in ("/trades", "/today"):
        return _cmd_trades_text()
    if cmd == "/ftmo":
        return _cmd_ftmo_text()
    if cmd in ("/backtests", "/jobs"):
        return _cmd_backtests_text()
    if cmd in ("/ecosystem", "/services"):
        return _cmd_ecosystem_text()
    if cmd == "/mute":
        return _cmd_mute_text(arg)
    if cmd == "/apply":
        from . import apply_reminder
        plan = apply_reminder.build_daily_plan(refresh=True)
        return apply_reminder.format_telegram_message(plan, kind="manual")
    if cmd == "/restart_mt5":
        return _cmd_restart_mt5_text(arg)
    if cmd in ("/mobile", "/lien", "/liens", "/app"):
        from . import sentinel
        return sentinel.links_text()
    if cmd in ("/help", "/aide"):
        return _cmd_help_text()
    return None


def poll_telegram_commands(long_poll_s: int = 20) -> int:
    """Lit les nouveaux messages Telegram pour le chat_id autorisé et répond aux commandes."""
    global _tg_offset
    cfg = load_telegram_config()
    if not (cfg["enabled"] and cfg["bot_token"] and cfg["chat_id"]):
        time.sleep(5)
        return 0
    params: dict[str, object] = {"timeout": long_poll_s, "allowed_updates": ["message"]}
    if _tg_offset is not None:
        params["offset"] = _tg_offset
    try:
        r = httpx.get(
            f"https://api.telegram.org/bot{cfg['bot_token']}/getUpdates",
            params=params,
            timeout=long_poll_s + 10,
        )
        r.raise_for_status()
        updates = r.json().get("result") or []
    except (httpx.HTTPError, ValueError) as e:
        log.debug("poll_telegram_commands : %s", e)
        # 409 : une veille VPS lit encore le bot (Mac qui se réveille) ; elle le rend en moins de 30 s
        time.sleep(3)
        return 0

    if not updates:
        return 0

    initial_sync = _tg_offset is None
    handled = 0
    now_ts = time.time()
    for upd in updates:
        uid = int(upd.get("update_id") or 0)
        _tg_offset = uid + 1
        msg = upd.get("message") or {}
        cid = str((msg.get("chat") or {}).get("id") or "")
        msg_ts = float(msg.get("date") or 0)
        if cid != cfg["chat_id"]:
            continue
        if initial_sync and msg_ts and (now_ts - msg_ts) > 120:
            continue
        reply = handle_telegram_command(msg.get("text") or "")
        if reply:
            send_telegram(reply, chat_id=cid)
            handled += 1
    return handled


# ── Notification de fin de job VPS (backtest / compile) ─────────────────────

def notify_job_finished(job: dict) -> dict | None:
    """Envoie un résumé Telegram lorsqu'un job VPS (backtest MT5, compile…) se termine."""
    tg_cfg = load_telegram_config()
    if not (tg_cfg["enabled"] and tg_cfg["notify_jobs"]) or _is_muted():
        return None
    kind = str(job.get("kind") or "")
    if kind not in {"mt5_backtest", "mt5_compile", "custom_python"}:
        return None
    status = job.get("status")
    title = job.get("title") or job.get("job_uid") or kind
    summary = job.get("summary") or {}

    if status != "completed":
        err = job.get("error") or "échec inconnu"
        return send_telegram(f"❌ VPS Job échoué : {title}\nErreur : {str(err)[:300]}")

    if kind == "mt5_compile":
        errs = summary.get("errors")
        warns = summary.get("warnings")
        ms = summary.get("elapsed_ms")
        icon = "✅" if summary.get("ok") else "❌"
        return send_telegram(f"{icon} Compile MQL5 : {title}\nErreurs : {errs} · Warnings : {warns} ({ms} ms)")

    if kind == "mt5_backtest":
        parts = [f"🏁 Backtest MT5 terminé : {title}"]
        if summary.get("net_profit") is not None:
            parts.append(f"• Net Profit : {float(summary['net_profit']):+,.2f} $".replace(",", " "))
        if summary.get("profit_factor") is not None:
            parts.append(f"• Profit Factor : {summary['profit_factor']}")
        if summary.get("max_drawdown_pct") is not None:
            parts.append(f"• Max DD : {summary['max_drawdown_pct']}%")
        if summary.get("total_trades") is not None:
            wr = f" (win {summary['win_rate_pct']}%)" if summary.get("win_rate_pct") is not None else ""
            parts.append(f"• Trades : {summary['total_trades']}{wr}")
        if summary.get("sharpe_ratio") is not None:
            parts.append(f"• Sharpe : {summary['sharpe_ratio']}")
        return send_telegram("\n".join(parts))

    return send_telegram(f"✅ Job VPS terminé : {title}")
