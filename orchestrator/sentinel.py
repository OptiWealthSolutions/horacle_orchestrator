"""Veille sur les VPS : le bot Telegram continue de répondre quand le Mac est fermé.

Le Mac reste le premier lecteur du bot. Sur chaque VPS Windows (Honor, OVHCloud), `scripts/vps_sentinel.py` tourne en
tâche planifiée et attend ; il prend la main quand le Mac ne bat plus depuis `stale_s` secondes (couvercle fermé, Mac
en veille), dans l'ordre Honor puis OVH, et la rend dès que le Mac revient. Liaison par Tailscale, jeton partagé.

Ce module, côté Mac :

- `heartbeat()` : battement du Mac vers chaque veille (toutes les 30 s depuis la boucle de l'orchestrateur) ;
- `deploy(node_id)` / `uninstall(node_id)` : copie de l'agent et de sa configuration par SSH, tâche planifiée
  `HoracleSentinel`, règle de pare-feu limitée au réseau Tailscale (100.64.0.0/10) ;
- `status()` : état de chaque veille (joignable, active ou en attente, battements reçus).

La configuration copiée sur le VPS contient le jeton du bot Telegram et l'identifiant du chat autorisé : la veille ne
répond qu'à ce chat, en lecture seule (positions, statut), et ne touche jamais MT5.
"""

from __future__ import annotations

import json
import secrets
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import store, vps, vps_positions

PATH = vps_positions.VPS_DATA_DIR / "sentinel.json"
ROOT = Path(__file__).resolve().parents[1]
AGENT = ROOT / "scripts" / "vps_sentinel.py"
MOBILE = ROOT / "scripts" / "vps_mobile.html"
PROBE = ROOT / "scripts" / "mt5_positions.py"
REMOTE_DIR = r"C:\HoracleVPS\sentinel"
REMOTE_PROBE = r"C:\HoracleVPS\scripts\mt5_positions.py"
TASK = "HoracleSentinel"
EVERY_S = 30
DEFAULTS = {"port": 8790, "stale_s": 90, "announce": True}
_last: dict = {"beat_at": None, "results": {}}


def load_cfg() -> dict:
    try:
        c = json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        c = {}
    c = {**DEFAULTS, **c}
    if not c.get("token") or not c.get("view_token"):
        c["token"] = c.get("token") or secrets.token_urlsafe(24)
        c["view_token"] = c.get("view_token") or secrets.token_urlsafe(18)  # lien de lecture de la page mobile
        PATH.parent.mkdir(parents=True, exist_ok=True)
        PATH.write_text(json.dumps(c, indent=1), encoding="utf-8")
        PATH.chmod(0o600)
    return c


def members() -> list[dict]:
    """VPS Windows actifs, dans l'ordre du registre : le premier passe avant le second (priorité 1, 2…)."""
    nodes = [n for n in vps_positions.load_nodes() if n.get("enabled") and n.get("os_type") == "windows" and n.get("host")]
    return [{**n, "priority": i} for i, n in enumerate(nodes, 1)]


def node_config(node: dict, nodes: list[dict], cfg: dict, tg: dict) -> dict:
    """Configuration écrite sur un VPS. Pure : testable sans réseau."""
    return {"node_id": node["id"], "label": node.get("label") or node["id"], "priority": node["priority"],
            "bind": node["host"], "listen_port": cfg["port"], "token": cfg["token"], "view_token": cfg.get("view_token"),
            "stale_s": cfg["stale_s"],
            "announce": cfg["announce"], "bot_token": tg["bot_token"], "chat_id": tg["chat_id"],
            "peers": [{"id": n["id"], "label": n.get("label") or n["id"], "host": n["host"], "port": cfg["port"],
                       "priority": n["priority"]} for n in nodes if n["id"] != node["id"]]}


def _url(node: dict, path: str, cfg: dict) -> str:
    return f"http://{node['host']}:{cfg['port']}{path}"


def _call(node: dict, path: str, cfg: dict, data: dict | None = None, timeout: float = 5.0) -> dict:
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(_url(node, path, cfg), data=body, method="POST" if body else "GET",
                                 headers={"Content-Type": "application/json", "X-Horacle-Token": cfg["token"]})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


BRIEF_EVERY_S = 120
_brief: dict = {"at": 0.0, "data": None}


def brief() -> dict:
    """Infos importantes pour la page mobile : Aujourd'hui, publications fortes des 24 h, alertes nouvelles.
    Repris tels quels des modules du Mac (rien de recalculé)."""
    from . import store, today
    from .bridges import live

    t = today.build()
    items = []
    for k in ("donnees", "publications", "suivi", "capitalis"):
        for x in (t["parts"].get(k) or {}).get("items") or []:
            items.append({"title": x["title"], "detail": x.get("detail"), "level": x.get("level"), "part": k, "ts": x.get("ts")})
    now = time.time()
    cal = live.calendar(0, 2)
    events = [{"ts": e["ts"], "ccy": e.get("ccy"), "title": e.get("title"), "importance": e.get("importance"),
               "forecast": e.get("forecast"), "unit": f"{e.get('scale') or ''}{e.get('unit') or ''}"}
              for e in (cal.get("events") or []) if e.get("importance") == 1 and not e.get("released")
              and e.get("ts") and 0 <= e["ts"] - now <= 86400] if cal.get("ok") else []
    alerts = [{"title": a["title"], "source": a.get("source"), "ts": a.get("ts")} for a in store.alerts("new", limit=6, days=2)]
    return {"generated_at": now, "today": items[:12], "events": events[:8], "alerts": alerts,
            "alerts_new": store.alert_counts(2).get("new", 0)}


def _brief_cached() -> dict | None:
    if time.time() - _brief["at"] > BRIEF_EVERY_S:
        try:
            _brief.update(at=time.time(), data=brief())
        except Exception:  # le battement part même sans infos
            _brief["at"] = time.time()
    return _brief["data"]


def heartbeat() -> dict:
    """Le Mac bat vers chaque veille (avec les infos importantes pour la page mobile). Ne lève jamais."""
    cfg = load_cfg()
    nodes = members()
    b = _brief_cached()

    def one(n):
        try:
            h = _call(n, "/heartbeat", cfg, {"from": "mac", "ts": time.time(), "brief": b}, timeout=6)
            return n["id"], {"ok": True, "leader": h.get("leader"), "at": time.time()}
        except Exception as e:
            return n["id"], {"ok": False, "error": f"{type(e).__name__}: {e}"[:160], "at": time.time()}

    with ThreadPoolExecutor(max(1, len(nodes))) as ex:
        res = dict(ex.map(one, nodes))
    _last.update(beat_at=time.time(), results=res)
    return {"ok": True, "results": res}


def status() -> dict:
    cfg = load_cfg()
    nodes = members()

    def one(n):
        try:
            h = _call(n, "/health", cfg, timeout=4)
            return {"id": n["id"], "label": n.get("label"), "host": n["host"], "priority": n["priority"], "reachable": True, **h}
        except urllib.error.HTTPError as e:
            return {"id": n["id"], "label": n.get("label"), "host": n["host"], "priority": n["priority"], "reachable": False,
                    "error": f"HTTP {e.code} (jeton ?)"}
        except Exception as e:
            return {"id": n["id"], "label": n.get("label"), "host": n["host"], "priority": n["priority"], "reachable": False,
                    "error": f"{type(e).__name__}: {e}"[:160]}

    with ThreadPoolExecutor(max(1, len(nodes))) as ex:
        rows = list(ex.map(one, nodes))
    for r in rows:
        r["mobile_url"] = mobile_url(r, cfg)
    return {"ok": True, "nodes": rows, "port": cfg["port"], "stale_s": cfg["stale_s"], "last_beat_at": _last["beat_at"],
            "beats": _last["results"], "every_s": EVERY_S}


def mobile_url(node: dict, cfg: dict | None = None) -> str:
    cfg = cfg or load_cfg()
    return f"http://{node['host']}:{cfg['port']}/m?k={cfg['view_token']}"


def send_links() -> dict:
    """Envoie les liens de la page mobile sur le chat Telegram autorisé (le tien)."""
    cfg = load_cfg()
    nodes = members()
    if not nodes:
        return {"ok": False, "error": "aucun VPS dans le registre"}
    r = vps_positions.send_telegram(links_text(nodes, cfg), force=True)
    store.log_event("sentinel", "send_links", bool(r.get("ok")), str(r.get("error") or f"{len(nodes)} lien(s)")[:200])
    return {"ok": bool(r.get("ok")), "sent": len(nodes), "error": r.get("error")}


def links_text(nodes: list[dict] | None = None, cfg: dict | None = None) -> str:
    """Même message que la commande /mobile de la veille : premier lien à installer, les suivants en secours."""
    cfg = cfg or load_cfg()
    nodes = members() if nodes is None else nodes
    if not nodes:
        return "Page mobile indisponible : aucun VPS dans le registre."
    lines = [f"{n.get('label') or n['id']}{' (secours)' if i else ''} : {mobile_url(n, cfg)}" for i, n in enumerate(nodes)]
    return ("Horacle mobile, lecture seule, via Tailscale :\n" + "\n".join(lines)
            + "\nSur iPhone : ouvrir le premier lien dans Safari, puis Partager › Sur l'écran d'accueil. "
              "Le second sert si le premier serveur ne répond pas.")


# ── déploiement par SSH ─────────────────────────────────────────────────────────────────────────────────
_PY = r"""
$py = @(
  "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
  "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
  "C:\Program Files\Python312\python.exe",
  "C:\Python312\python.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $py) { $cmd = Get-Command python -ErrorAction SilentlyContinue; if ($cmd -and $cmd.Source -notlike "*WindowsApps*") { $py = $cmd.Source } }
if (-not $py) { throw "Python introuvable sur le VPS" }
"""

_STOP = r"""
Stop-ScheduledTask -TaskName '__TASK__' -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName '__TASK__' -Confirm:$false -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*vps_sentinel.py*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
"""


def install_script(port: int) -> str:
    """PowerShell d'installation : tâche planifiée au démarrage (relance chaque minute en cas d'arrêt), pare-feu
    limité à Tailscale, démarrage immédiat. N'arrête que les processus de la veille elle-même."""
    return ("$ErrorActionPreference = 'Stop'\n" + _PY + _STOP.replace("__TASK__", TASK) + rf"""
$dir = '{REMOTE_DIR}'
$act = New-ScheduledTaskAction -Execute $py -Argument ('"' + $dir + '\vps_sentinel.py"') -WorkingDirectory $dir
$trg = New-ScheduledTaskTrigger -AtStartup
$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
  -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$prin = New-ScheduledTaskPrincipal -UserId $me -LogonType S4U -RunLevel Highest
Register-ScheduledTask -TaskName '{TASK}' -Action $act -Trigger $trg -Settings $set -Principal $prin | Out-Null
if (-not (Get-NetFirewallRule -DisplayName 'Horacle Sentinel' -ErrorAction SilentlyContinue)) {{
  New-NetFirewallRule -DisplayName 'Horacle Sentinel' -Direction Inbound -Protocol TCP -LocalPort {int(port)} -RemoteAddress 100.64.0.0/10 -Action Allow | Out-Null
}}
# Windows n'installe une racine (GoDaddy pour api.telegram.org) qu'à la première connexion SChannel : Python ne la voit pas avant
try {{ Invoke-WebRequest -UseBasicParsing -Uri 'https://api.telegram.org' -TimeoutSec 15 | Out-Null }} catch {{}}
Start-ScheduledTask -TaskName '{TASK}'
Write-Output ('ok ' + $py)
""")


def uninstall_script() -> str:
    return ("$ErrorActionPreference = 'Continue'\n" + _STOP.replace("__TASK__", TASK) + rf"""
Remove-NetFirewallRule -DisplayName 'Horacle Sentinel' -ErrorAction SilentlyContinue
Remove-Item -Force -ErrorAction SilentlyContinue '{REMOTE_DIR}\config.json'
Write-Output 'ok'
""")


def _node(node_id: str) -> dict:
    n = next((x for x in members() if x["id"] == node_id), None)
    if not n:
        raise ValueError(f"nœud {node_id} inconnu ou désactivé")
    return n


def _ssh(node: dict, ps: str, timeout: int = 60) -> subprocess.CompletedProcess:
    cfg = vps_positions._node_to_vps_cfg(node)
    return subprocess.run(vps.build_ssh_argv(cfg, vps_positions._ps_encoded(ps)), capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, check=False)


def _scp(node: dict, local: Path, remote: str) -> subprocess.CompletedProcess:
    cfg = vps_positions._node_to_vps_cfg(node)
    dst = f"{vps._target_spec(cfg)}:{vps._scp_remote_path(remote, True)}"
    return subprocess.run(vps.build_scp_argv(cfg, str(local), dst), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False)


def deploy(node_id: str) -> dict:
    try:
        node = _node(node_id)
        tg = vps_positions.load_telegram_config()
        if not (tg.get("bot_token") and tg.get("chat_id")):
            return {"ok": False, "error": "bot Telegram non configuré (Trading › VPS › Connexion)"}
        cfg = load_cfg()
        steps = []
        r = _ssh(node, f"New-Item -ItemType Directory -Force -Path '{REMOTE_DIR}','C:\\HoracleVPS\\scripts' | Out-Null; 'ok'")
        steps.append(("dossiers", r.returncode == 0, (r.stderr or r.stdout).strip()[-200:]))
        for local, remote in ((AGENT, rf"{REMOTE_DIR}\vps_sentinel.py"), (MOBILE, rf"{REMOTE_DIR}\mobile.html"),
                              (PROBE, REMOTE_PROBE)):
            r = _scp(node, local, remote)
            steps.append((local.name, r.returncode == 0, (r.stderr or "").strip()[-200:]))
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.json"
            p.write_text(json.dumps(node_config(node, members(), cfg, tg), ensure_ascii=False, indent=1), encoding="utf-8")
            p.chmod(0o600)
            r = _scp(node, p, rf"{REMOTE_DIR}\config.json")
            steps.append(("config.json", r.returncode == 0, (r.stderr or "").strip()[-200:]))
        if not all(ok for _, ok, _ in steps):
            return {"ok": False, "error": "copie incomplète", "steps": steps}
        r = _ssh(node, install_script(cfg["port"]), timeout=90)
        steps.append(("tâche planifiée", r.returncode == 0 and "ok" in r.stdout, (r.stderr or r.stdout).strip()[-300:]))
        if r.returncode != 0:
            return {"ok": False, "error": "installation refusée", "steps": steps}
        health = None
        for _ in range(10):  # la tâche démarre en quelques secondes
            time.sleep(2)
            try:
                health = _call(node, "/health", cfg, timeout=4)
                break
            except Exception as e:
                health = {"ok": False, "error": f"{type(e).__name__}: {e}"[:160]}
        return {"ok": bool(health and health.get("ok")), "node": node_id, "steps": steps, "health": health}
    except Exception as e:  # un pont ne lève jamais
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def uninstall(node_id: str) -> dict:
    try:
        r = _ssh(_node(node_id), uninstall_script())
        return {"ok": r.returncode == 0, "node": node_id, "detail": (r.stderr or r.stdout).strip()[-300:]}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
