"""Allumer / éteindre / redémarrer. Seules les commandes déclarées dans `services.toml` sont exécutées."""

from __future__ import annotations

import asyncio
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

from . import store
from .health import UID, _run, app_pids, launchd_state, listening_pids
from .registry import DATA_DIR, Service

ACTIONS = ("start", "stop", "restart")
LOG_DIR = DATA_DIR / "logs"
PID_DIR = DATA_DIR / "pids"
TRANSITION_TIMEOUT = 60.0

# service_id -> (action, deadline) : l'UI affiche « démarrage… » / « arrêt… » jusqu'à l'état visé
pending: dict[str, tuple[str, float]] = {}


class ControlError(RuntimeError):
    pass


def overlay(state: dict) -> dict:
    """Superpose la transition en cours à l'état sondé ; l'efface quand l'état visé est atteint."""
    p = pending.get(state["id"])
    if not p:
        return state
    action, deadline = p
    target_up = action in ("start", "restart")
    reached = state["state"] in (("up", "idle") if target_up else ("down",))
    if reached and not (action == "restart" and time.monotonic() < deadline - TRANSITION_TIMEOUT + 2):
        pending.pop(state["id"], None)
        return state
    if time.monotonic() > deadline:
        pending.pop(state["id"], None)
        return {**state, "detail": f"{action} : délai dépassé. {state['detail']}".strip()}
    return {**state, "state": "starting" if target_up else "stopping"}


async def act(svc: Service, action: str) -> str:
    if action not in ACTIONS:
        raise ControlError(f"action inconnue : {action}")
    if not svc.enabled and action in ("start", "restart"):
        raise ControlError(f"{svc.name} est désactivé dans services.toml")
    pending[svc.id] = (action, time.monotonic() + TRANSITION_TIMEOUT)
    try:
        fn = {"launchd": _launchd, "process": _process, "app": _app}[svc.control]
        detail = await fn(svc, action)
    except Exception as e:  # journaliser puis remonter tel quel
        pending.pop(svc.id, None)
        store.log_event(svc.id, action, False, f"{type(e).__name__}: {e}")
        raise
    store.log_event(svc.id, action, True, detail)
    return detail


# ── launchd ────────────────────────────────────────────────────────────────

async def _launchd(svc: Service, action: str) -> str:
    target = f"gui/{UID}/{svc.label}"
    plist = Path.home() / "Library/LaunchAgents" / f"{svc.label}.plist"
    st = await launchd_state(svc.label)
    if action == "stop":
        if not st["loaded"]:
            return "déjà arrêté (non chargé)"
        code, out = await _run("launchctl", "bootout", target, timeout=20)
        if code not in (0, 3, 113):
            raise ControlError(f"launchctl bootout : {out.strip() or code}")
        return "bootout"
    if not st["loaded"]:
        if not plist.exists():
            raise ControlError(f"plist absent : {plist}")
        code, out = await _run("launchctl", "bootstrap", f"gui/{UID}", str(plist), timeout=20)
        if code != 0:
            raise ControlError(f"launchctl bootstrap : {out.strip() or code}")
        return "bootstrap"
    if svc.kind == "job" and action == "start":
        code, out = await _run("launchctl", "kickstart", target, timeout=20)
        return "kickstart (exécution immédiate)"
    args = ["launchctl", "kickstart"] + (["-k"] if action == "restart" or st["running"] else []) + [target]
    code, out = await _run(*args, timeout=20)
    if code != 0:
        raise ControlError(f"launchctl kickstart : {out.strip() or code}")
    return " ".join(args[1:-1]) or "kickstart"


# ── process ────────────────────────────────────────────────────────────────

async def _matches_service(pid: int, svc: Service, *, check_ancestors: bool) -> bool:
    code, cmd = await _run("ps", "-o", "command=", "-p", str(pid))
    if code != 0:
        return False
    if svc.match in cmd:
        return True
    if not check_ancestors:
        return False
    # Certains serveurs (ex. Next.js `next-server`) réécrivent `process.title` ; on vérifie le parent.
    cur = pid
    for _ in range(2):
        pcode, pout = await _run("ps", "-o", "ppid=", "-p", str(cur))
        if pcode != 0 or not pout.strip().isdigit():
            break
        ppid = int(pout.strip())
        if ppid <= 1:
            break
        acode, acmd = await _run("ps", "-o", "command=", "-p", str(ppid))
        if acode == 0 and svc.match in acmd:
            return True
        cur = ppid
    return False


async def _owned_pids(svc: Service) -> list[int]:
    """PID qui écoutent sur le port ET appartiennent bien au service (ligne de commande contient `match`)."""
    listening = set(await listening_pids(svc.port))
    out = []
    for pid in listening | _pidfile_pids(svc):
        if await _matches_service(pid, svc, check_ancestors=pid in listening):
            out.append(pid)
    return out


def _pidfile(svc: Service) -> Path:
    return PID_DIR / f"{svc.id}.pid"


def _pidfile_pids(svc: Service) -> set[int]:
    f = _pidfile(svc)
    try:
        return {int(f.read_text().strip())}
    except (OSError, ValueError):
        return set()


async def _process(svc: Service, action: str) -> str:
    notes = []
    if action in ("stop", "restart"):
        notes.append(await _kill(svc))
    if action in ("start", "restart"):
        if await listening_pids(svc.port):
            others = await _owned_pids(svc)
            if others:
                return "déjà démarré"
            raise ControlError(f"port {svc.port} occupé par un autre programme")
        notes.append(_spawn(svc))
    return " · ".join(notes)


def _resolve_exe(cwd: Path, cmd0: str) -> Path:
    """Résout `cmd[0]` comme `drift.service` : absolu, relatif à `cwd`, ou binaire sur `PATH`."""
    if os.path.isabs(cmd0):
        return Path(cmd0)
    if "/" in cmd0:
        return cwd / cmd0
    found = shutil.which(cmd0)
    if not found:
        raise ControlError(f"exécutable introuvable dans PATH : {cmd0}")
    return Path(found)


def _spawn(svc: Service) -> str:
    cwd = Path(svc.cwd).expanduser()
    exe = _resolve_exe(cwd, svc.cmd[0])
    if not exe.exists():
        raise ControlError(f"exécutable introuvable : {exe}")
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    PID_DIR.mkdir(parents=True, exist_ok=True)
    log = open(LOG_DIR / f"{svc.id}.log", "ab")
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    proc = subprocess.Popen([str(exe), *svc.cmd[1:]], cwd=cwd, stdout=log, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, start_new_session=True, env=env)
    _pidfile(svc).write_text(str(proc.pid))
    return f"lancé PID {proc.pid}"


async def _kill(svc: Service) -> str:
    pids = await _owned_pids(svc)
    if not pids:
        _pidfile(svc).unlink(missing_ok=True)
        return "déjà arrêté"
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    for _ in range(40):  # 8 s de grâce
        await asyncio.sleep(0.2)
        if not await _owned_pids(svc):
            break
    else:
        for pid in await _owned_pids(svc):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    _pidfile(svc).unlink(missing_ok=True)
    return f"arrêté PID {', '.join(map(str, pids))}"


# ── app macOS ──────────────────────────────────────────────────────────────

async def _app(svc: Service, action: str) -> str:
    notes = []
    if action in ("stop", "restart"):
        if await app_pids(svc.process):
            name = svc.app_name or Path(svc.app).stem
            await _run("osascript", "-e", f'quit app "{name}"', timeout=10)
            for _ in range(25):
                await asyncio.sleep(0.2)
                if not await app_pids(svc.process):
                    break
            notes.append("quittée")
        else:
            notes.append("déjà fermée")
    if action in ("start", "restart"):
        if not Path(svc.app).exists():
            raise ControlError(f"app introuvable : {svc.app}")
        code, out = await _run("open", svc.app, timeout=10)
        if code != 0:
            raise ControlError(f"open : {out.strip()}")
        notes.append("ouverte")
    return " · ".join(notes)


def tail_log(svc: Service, lines: int = 80) -> str:
    f = Path(os.path.expanduser(svc.log)) if svc.log else LOG_DIR / f"{svc.id}.log"
    if not f.exists():
        return ""
    with open(f, "rb") as fh:
        fh.seek(0, 2)
        size = fh.tell()
        fh.seek(max(0, size - 64_000))
        return "\n".join(fh.read().decode(errors="replace").splitlines()[-lines:])
