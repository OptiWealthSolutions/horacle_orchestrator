"""Écarts entre ce que l'orchestrateur attend et ce qui tourne : branches, code non relancé, chemins, bases suivies.

Lecture seule (git en lecture : branch, status, log, rev-list, worktree list). Rien n'est corrigé ici : chaque écart
est un message pour l'utilisateur ou l'agent, qui corrige dans la session du projet concerné.

Niveaux : `bad` (casse ou risque de perte), `warn` (à faire bientôt), `info` (à savoir).
"""

from __future__ import annotations

import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

from .registry import Project, Registry, Service

CODE_EXT = {".py", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".css", ".html", ".swift", ".toml", ".sh", ".vue"}
SERVER_EXT = {".py", ".swift", ".toml", ".sh", ".go", ".rs"}  # code qu'un serveur charge au démarrage
DB_EXT = (".db", ".sqlite", ".sqlite3")
RECENT_DAYS = 14


def _git(root: Path, *args: str, timeout: float = 6.0) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def _issue(level: str, msg: str, fix: str = "") -> dict:
    return {"level": level, "msg": msg, "fix": fix}


def _dirty(root: Path) -> list[str]:
    out = _git(root, "status", "--porcelain", "--untracked-files=normal") or ""
    return [ln[3:].split(" -> ")[-1].strip('"') for ln in out.splitlines() if len(ln) > 3]


def _worktrees(root: Path) -> list[dict]:
    out = _git(root, "worktree", "list", "--porcelain") or ""
    wts, cur = [], {}
    for ln in out.splitlines() + [""]:
        if not ln:
            if cur:
                wts.append(cur)
            cur = {}
        elif ln.startswith("worktree "):
            cur = {"path": ln[9:], "branch": None}
        elif ln.startswith("branch "):
            cur["branch"] = ln[7:].removeprefix("refs/heads/")
        elif ln == "detached":
            cur["branch"] = "(détachée)"
    return wts


def code_changed_at(root: Path) -> float | None:
    """Dernière modification du code serveur (dernier commit qui en touche, ou fichier modifié non committé).

    Le front statique (html, css, js) est relu à chaque requête : il ne demande pas de relance.
    """
    head = _git(root, "log", "-1", "--format=%ct", "--", *(f"*{e}" for e in SERVER_EXT))
    t = float(head) if head and head.strip() else 0.0
    for f in _dirty(root):
        p = root / f
        if p.suffix in SERVER_EXT and p.is_file():
            try:
                t = max(t, p.stat().st_mtime)
            except OSError:
                pass
    return t or None


def project(p: Project) -> dict:
    root = p.root
    out: dict = {"id": p.id, "name": p.name, "path": str(root), "expected": p.branch, "flow": p.flow, "issues": []}
    if not root.exists():
        out["issues"].append(_issue("bad", f"dossier introuvable : {root}"))
        return out
    if not (root / ".git").exists():
        out["git"] = False
        return out
    out["git"] = True
    cur = (_git(root, "branch", "--show-current") or "").strip() or "(détachée)"
    dirty = _dirty(root)
    out.update(branch=cur, dirty=len(dirty), dirty_code=sum(Path(f).suffix in CODE_EXT for f in dirty),
               worktrees=_worktrees(root))
    head = (_git(root, "log", "-1", "--format=%h%x1f%ct%x1f%s") or "").strip().split("\x1f")
    if len(head) == 3:
        out["head"] = {"hash": head[0], "at": float(head[1]), "subject": head[2]}
    tracked = [f for f in (_git(root, "ls-files") or "").splitlines() if f.endswith(DB_EXT)]
    out["tracked_dbs"] = tracked
    exp = p.branch
    I = out["issues"]
    if exp and cur != exp:
        I.append(_issue("bad", f"checkout principal sur « {cur} », attendu « {exp} » : les serveurs tournent ce code-là",
                        f"fusionner « {cur} » dans « {exp} » puis `git switch {exp}` (session du projet)"))
    if exp and _git(root, "rev-parse", "--verify", "-q", f"refs/heads/{exp}") is None:
        I.append(_issue("bad", f"branche attendue « {exp} » absente du dépôt"))
    elif exp:
        ab = (_git(root, "rev-list", "--left-right", "--count", f"{exp}...{exp}@{{u}}") or "").split()
        if len(ab) == 2:
            out["ahead"], out["behind"] = int(ab[0]), int(ab[1])
            if out["behind"]:
                I.append(_issue("warn", f"« {exp} » a {out['behind']} commit(s) de retard sur son amont", "git pull"))
    for f in tracked:
        I.append(_issue("bad", f"base suivie par git : {f} (un checkout peut l'écraser, cf. research.db)",
                        f"`git rm --cached {f}` + .gitignore (session du projet)"))
    if out["dirty_code"]:
        I.append(_issue("info", f"{out['dirty_code']} fichier(s) de code non committé(s) sur « {cur} »"))
    # branches récentes qui ont du travail absent de la branche attendue
    unmerged = []
    if exp:
        since = time.time() - RECENT_DAYS * 86400
        refs = _git(root, "for-each-ref", "--sort=-committerdate", "--format=%(refname:short)%1f%(committerdate:unix)",
                    "refs/heads") or ""
        for ln in refs.splitlines()[:25]:
            name, _, ts = ln.partition("\x1f")
            if name == exp or not ts or float(ts) < since:
                continue
            n = (_git(root, "rev-list", "--count", f"{exp}..{name}") or "0").strip()
            if n.isdigit() and int(n):
                unmerged.append({"branch": name, "commits": int(n), "at": float(ts)})
    out["unmerged"] = unmerged
    if unmerged:
        I.append(_issue("info", "travail hors de « {} » : {}".format(
            exp, ", ".join(f"{u['branch']} (+{u['commits']})" for u in unmerged[:5]))))
    out["level"] = _worst(I)
    return out


def _proc_started(pid: int) -> float | None:
    try:
        r = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=3)
        s = r.stdout.strip()
        return datetime.strptime(s, "%a %b %d %H:%M:%S %Y").timestamp() if s else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


def service(svc: Service, root: Path, st: dict | None, changed: float | None) -> dict:
    I: list[dict] = []
    if svc.cwd and not Path(svc.cwd).expanduser().is_dir():
        I.append(_issue("bad", f"cwd introuvable : {svc.cwd}"))
    elif svc.cmd:
        exe = svc.cmd[0]
        ok = (Path(svc.cwd).expanduser() / exe).exists() if "/" in exe and not exe.startswith("/") else \
            Path(exe).exists() if exe.startswith("/") else shutil.which(exe) is not None
        if not ok:
            I.append(_issue("bad", f"commande introuvable : {exe}", "recréer l'environnement (uv sync, npm i…)"))
    if svc.control == "launchd" and svc.label and not (Path.home() / "Library/LaunchAgents" / f"{svc.label}.plist").exists():
        I.append(_issue("warn", f"plist launchd absent : {svc.label}"))
    if svc.control == "app" and svc.app and not Path(svc.app).exists():
        I.append(_issue("bad", f"app introuvable : {svc.app}"))
    started = None
    st = st or {}
    if st.get("pid") and st.get("state") in ("up", "degraded") and svc.kind == "server" and svc.role != "dev" and not svc.static:
        started = _proc_started(int(st["pid"]))
        if started and changed and changed > started + 5:
            I.append(_issue("warn", "code modifié après le lancement : à relancer pour servir la version actuelle",
                            f"Redémarrer « {svc.name} » dans l'orchestrateur"))
    return {"id": svc.id, "name": svc.name, "project": svc.project, "started": started, "issues": I, "level": _worst(I)}


def _worst(issues: list[dict]) -> str:
    lv = {i["level"] for i in issues}
    return "bad" if "bad" in lv else "warn" if "warn" in lv else "info" if lv else "ok"


def scan(reg: Registry, states: dict[str, dict]) -> dict:
    projects, services = {}, {}
    ports: dict[int, list[str]] = {}
    for s in reg.services.values():
        if s.port:
            ports.setdefault(s.port, []).append(s.id)
    for p in reg.projects.values():
        d = project(p)
        projects[p.id] = d
        changed = code_changed_at(p.root) if d.get("git") else None
        d["code_changed"] = changed
        for s in reg.by_project(p.id):
            services[s.id] = service(s, p.root, states.get(s.id), changed)
    for port, ids in ports.items():
        if len(ids) > 1:
            for sid in ids:
                services[sid]["issues"].append(_issue("bad", f"port {port} déclaré aussi par {', '.join(i for i in ids if i != sid)}"))
                services[sid]["level"] = "bad"
    for p in projects.values():
        sv = [services[s.id] for s in reg.by_project(p["id"])]
        p["services_level"] = _worst([i for x in sv for i in x["issues"]])
    n = {"bad": 0, "warn": 0}
    for x in list(projects.values()) + list(services.values()):
        for i in x["issues"]:
            if i["level"] in n:
                n[i["level"]] += 1
    return {"at": time.time(), "projects": projects, "services": services, "counts": n}
