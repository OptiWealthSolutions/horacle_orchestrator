"""Sondes de santé : port TCP, réponse HTTP, état launchd, processus d'app. Tout en parallèle."""

from __future__ import annotations

import asyncio
import os
import re
import time

import httpx

from .registry import Registry, Service

UID = os.getuid()
TCP_TIMEOUT = 0.6
HTTP_TIMEOUT = 3.0


async def _run(*args: str, timeout: float = 4.0) -> tuple[int, str]:
    proc = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except TimeoutError:
        proc.kill()
        return 124, "timeout"
    return proc.returncode or 0, out.decode(errors="replace")


async def port_open(port: int, host: str = "127.0.0.1") -> bool:
    try:
        _, w = await asyncio.wait_for(asyncio.open_connection(host, port), TCP_TIMEOUT)
    except (TimeoutError, OSError):
        return False
    w.close()
    try:
        await w.wait_closed()
    except OSError:
        pass
    return True


async def launchd_state(label: str) -> dict:
    code, out = await _run("launchctl", "print", f"gui/{UID}/{label}")
    if code != 0:
        return {"loaded": False, "running": False, "pid": None}
    pid = re.search(r"^\s*pid = (\d+)", out, re.MULTILINE)
    state = re.search(r"^\s*state = (\w+)", out, re.MULTILINE)
    last_exit = re.search(r"last exit code = (.+)", out)
    return {
        "loaded": True,
        "running": bool(state and state.group(1) == "running"),
        "pid": int(pid.group(1)) if pid else None,
        "last_exit": last_exit.group(1).strip() if last_exit else None,
    }


async def listening_pids(port: int) -> list[int]:
    code, out = await _run("lsof", "-nP", f"-tiTCP:{port}", "-sTCP:LISTEN")
    return [int(x) for x in out.split() if x.isdigit()]


async def app_pids(process: str) -> list[int]:
    code, out = await _run("pgrep", "-x", process)
    return [int(x) for x in out.split() if x.isdigit()]


async def probe(svc: Service, client: httpx.AsyncClient) -> dict:
    t0 = time.perf_counter()
    res: dict = {"id": svc.id, "state": "down", "port_open": None, "http": None, "latency_ms": None,
                 "pid": None, "detail": ""}
    if svc.control == "launchd":
        ld = await launchd_state(svc.label)
        res["launchd"] = ld
        res["pid"] = ld["pid"]
    if svc.kind == "server":
        res["port_open"] = await port_open(svc.port)
        if res["port_open"]:
            try:
                r = await client.get(svc.health_url, timeout=HTTP_TIMEOUT)
                res["http"] = r.status_code
                res["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
                res["state"] = "up" if r.status_code < 500 else "degraded"
                if r.status_code >= 400:
                    res["detail"] = f"HTTP {r.status_code}"
            except httpx.HTTPError as e:
                res["state"] = "degraded"
                res["detail"] = f"port ouvert, HTTP muet ({type(e).__name__})"
            if res["pid"] is None:
                pids = await listening_pids(svc.port)
                res["pid"] = pids[0] if pids else None
        else:
            res["detail"] = f"port {svc.port} fermé"
            if svc.control == "launchd" and res["launchd"]["loaded"] and res["launchd"]["running"]:
                res["state"] = "degraded"
                res["detail"] = "launchd actif, port pas encore ouvert"
    elif svc.kind == "job":
        ld = res["launchd"]
        if not ld["loaded"]:
            res["state"], res["detail"] = "down", "désactivé (non chargé)"
        elif ld["running"]:
            res["state"], res["detail"] = "up", "en cours"
        else:
            res["state"], res["detail"] = "idle", "planifié"
    elif svc.kind == "app":
        pids = await app_pids(svc.process)
        res["pid"] = pids[0] if pids else None
        res["state"] = "up" if pids else "down"
        res["detail"] = "ouverte" if pids else "fermée"
    return res


async def probe_all(reg: Registry) -> dict[str, dict]:
    async with httpx.AsyncClient(follow_redirects=True) as client:
        results = await asyncio.gather(*(probe(s, client) for s in reg.services.values()))
    return {r["id"]: r for r in results}
