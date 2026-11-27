"""Captures d'écran des interfaces, pour illustrer les tuiles du dashboard.

Chrome headless photographie l'URL `open` du service `ui` de chaque projet, s'il est en ligne. L'image reste
d'une capture à l'autre : une tuile éteinte montre la dernière vue connue. Pour une app macOS (Horacle OS),
on prend l'icône de l'app (une capture de fenêtre exigerait l'autorisation « Enregistrement de l'écran »).

Rien n'est envoyé hors de la machine : les URL sont celles du registre, toutes en 127.0.0.1.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .registry import DATA_DIR, Registry

SHOTS = DATA_DIR / "shots"
CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
)
MAX_AGE_S = 24 * 3600
WIDTH = 960  # largeur finale (sips), suffisante pour une tuile en 2x


def _chrome() -> str | None:
    return next((c for c in CHROME_CANDIDATES if Path(c).exists()), None)


def path(pid: str) -> Path:
    return SHOTS / f"{pid}.png"


def meta() -> dict[str, dict]:
    f = SHOTS / "meta.json"
    try:
        return json.loads(f.read_text())
    except (OSError, ValueError):
        return {}


def _save_meta(m: dict) -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    (SHOTS / "meta.json").write_text(json.dumps(m, indent=1))


def _shrink(png: Path) -> None:
    subprocess.run(["sips", "-Z", str(WIDTH), str(png)], capture_output=True, timeout=20)


def _capture_url(url: str, out: Path) -> str | None:
    chrome = _chrome()
    if not chrome:
        return "Chrome introuvable"
    if not url.startswith(("http://127.0.0.1", "http://localhost")):
        return "URL hors boucle locale"
    tmp = Path(tempfile.mkdtemp(prefix="ho-shot-"))
    try:
        raw = tmp / "shot.png"
        r = subprocess.run(
            [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
             "--no-default-browser-check", "--window-size=1440,900", "--virtual-time-budget=8000",
             f"--user-data-dir={tmp / 'profile'}", f"--screenshot={raw}", url],
            capture_output=True, timeout=45)
        if not raw.exists() or raw.stat().st_size < 2000:
            return f"capture vide (code {r.returncode})"
        _shrink(raw)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(raw), out)
        return None
    except subprocess.TimeoutExpired:
        return "Chrome n'a pas répondu (45 s)"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _capture_icon(app: str, out: Path) -> str | None:
    res = Path(app) / "Contents" / "Resources"
    icns = next(iter(sorted(res.glob("*.icns"))), None) if res.exists() else None
    if not icns:
        return "icône de l'app introuvable"
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["sips", "-s", "format", "png", "-Z", "512", str(icns), "--out", str(out)],
                       capture_output=True, timeout=20)
    return None if r.returncode == 0 and out.exists() else "conversion de l'icône échouée"


def targets(reg: Registry) -> dict[str, tuple[str, str]]:
    """projet -> (service, mode) ; mode = url | icon."""
    out: dict[str, tuple[str, str]] = {}
    for p in reg.projects:
        svcs = reg.by_project(p)
        ui = next((s for s in svcs if s.role == "ui" and s.open), None)
        if ui:
            out[p] = (ui.id, "url")
            continue
        app = next((s for s in svcs if s.role == "app" and s.app), None)
        if app:
            out[p] = (app.id, "icon")
    return out


def capture(reg: Registry, states: dict[str, dict], only: str | None = None, force: bool = False) -> dict:
    """Capture les interfaces en ligne. Sans `force`, ne refait que les images de plus de 24 h."""
    m = meta()
    done: dict[str, str] = {}
    for pid, (sid, mode) in targets(reg).items():
        if only and pid != only:
            continue
        svc = reg.services[sid]
        prev = m.get(pid, {})
        if not force and path(pid).exists() and time.time() - prev.get("ts", 0) < MAX_AGE_S:
            continue
        if mode == "url":
            if (states.get(sid) or {}).get("state") not in ("up", "degraded"):
                done[pid] = "hors ligne, image précédente conservée"
                continue
            err = _capture_url(svc.shot or svc.open, path(pid))
        else:
            err = _capture_icon(svc.app, path(pid))
        if err:
            done[pid] = err
            continue
        m[pid] = {"ts": time.time(), "service": sid, "mode": mode, "url": svc.open if mode == "url" else ""}
        done[pid] = "ok"
    _save_meta(m)
    return done


def listing(reg: Registry) -> dict[str, dict]:
    m = meta()
    return {pid: {**m.get(pid, {}), "src": f"/api/shots/{pid}.png?v={int(m.get(pid, {}).get('ts', 0))}"}
            for pid in targets(reg) if path(pid).exists()}
