"""Écarts entre ce que l'orchestrateur attend et ce qui tourne : branches, code non relancé, chemins, bases suivies.

Lecture seule (git en lecture : status, for-each-ref, log, rev-list, worktree list). Rien n'est corrigé ici : chaque
écart est un message pour l'utilisateur ou l'agent, qui corrige dans la session du projet concerné.

Coût (docs/PROFIL_CPU.md) : à chaque passage, deux appels git par dépôt (`status --porcelain=v2 --branch` et
`for-each-ref`). Le reste (dernier commit, fichiers suivis, worktrees, branches non fusionnées, dernier commit de
code serveur) ne change que si l'empreinte du dépôt change : il est gardé en mémoire tant qu'elle est identique.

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


def _status(root: Path) -> tuple[str, str, list[str]] | None:
    """Un seul `git status` : (oid de HEAD, branche courante, fichiers modifiés ou non suivis)."""
    out = _git(root, "status", "--porcelain=v2", "--branch", "--untracked-files=normal", "-z")
    if out is None:
        return None
    oid, head, dirty = "", "", []
    items = out.split("\0")
    i = 0
    while i < len(items):
        e = items[i]
        i += 1
        if e.startswith("# branch.oid "):
            oid = e[13:]
        elif e.startswith("# branch.head "):
            head = e[14:]
        elif e[:2] in ("1 ", "u "):
            dirty.append(e.split(" ", 8 if e[0] == "1" else 10)[-1])
        elif e.startswith("2 "):
            dirty.append(e.split(" ", 9)[-1])
            i += 1  # chemin d'origine du renommage
        elif e.startswith("? "):
            dirty.append(e[2:])
    return oid, ("(détachée)" if head in ("", "(detached)") else head), dirty


def _dirty(root: Path) -> list[str]:
    st = _status(root)
    return st[2] if st else []


def _refs(root: Path) -> list[tuple[str, float, str, str]]:
    """Branches locales, plus récentes d'abord : (nom, date du dernier commit, amont, suivi de l'amont)."""
    out = _git(root, "for-each-ref", "--sort=-committerdate",
               "--format=%(refname:short)%1f%(committerdate:unix)%1f%(upstream:short)%1f%(upstream:track,nobracket)",
               "refs/heads") or ""
    refs = []
    for ln in out.splitlines():
        name, ts, up, track = (ln.split("\x1f") + ["", "", ""])[:4]
        refs.append((name, float(ts) if ts else 0.0, up, track))
    return refs


def _track(track: str) -> tuple[int, int] | None:
    """« ahead 1, behind 2 » → (1, 2) ; vide → (0, 0) ; « gone » → None (amont disparu)."""
    if track == "gone":
        return None
    ab = {"ahead": 0, "behind": 0}
    for part in filter(None, (x.strip() for x in track.split(","))):
        k, _, n = part.partition(" ")
        if k in ab and n.isdigit():
            ab[k] = int(n)
    return ab["ahead"], ab["behind"]


def _wt_stamp(root: Path) -> tuple:
    """Empreinte des worktrees : ajout, retrait ou changement de branche (HEAD de chacun)."""
    base = root / ".git" / "worktrees"
    try:
        return (base.stat().st_mtime,) + tuple(sorted((d.name, (d / "HEAD").stat().st_mtime)
                                                      for d in base.iterdir() if (d / "HEAD").exists()))
    except OSError:
        return ()


_SLOW: dict[str, tuple[tuple, dict]] = {}  # dépôt → (empreinte, résultats git lents)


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


def _server_commit_at(root: Path) -> float:
    head = _git(root, "log", "-1", "--format=%ct", "--", *(f"*{e}" for e in SERVER_EXT))
    return float(head) if head and head.strip() else 0.0


def code_changed_at(root: Path, dirty: list[str] | None = None, committed: float | None = None) -> float | None:
    """Dernière modification du code serveur (dernier commit qui en touche, ou fichier modifié non committé).

    Le front statique (html, css, js) est relu à chaque requête : il ne demande pas de relance. `dirty` et
    `committed` évitent de relancer git quand `project()` les a déjà lus.
    """
    t = _server_commit_at(root) if committed is None else committed
    for f in (_dirty(root) if dirty is None else dirty):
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
    st = _status(root)
    if st is None:
        out["issues"].append(_issue("warn", "git status a échoué"))
        out["level"] = "warn"
        return out
    oid, cur, dirty = st
    refs = _refs(root)
    exp = p.branch
    since = time.time() - RECENT_DAYS * 86400
    recent = tuple((n, ts) for n, ts, _, _ in refs[:25] if n != exp and ts >= since)
    key = (oid, tuple(r[:2] for r in refs), tuple(dirty), _wt_stamp(root))
    hit = _SLOW.get(str(root))
    if hit and hit[0] == key:
        slow = hit[1]
    else:
        head = (_git(root, "log", "-1", "--format=%h%x1f%ct%x1f%s") or "").strip().split("\x1f")
        unmerged = []
        if exp and any(r[0] == exp for r in refs):
            for name, ts in recent:
                n = (_git(root, "rev-list", "--count", f"{exp}..{name}") or "0").strip()
                if n.isdigit() and int(n):
                    unmerged.append({"branch": name, "commits": int(n), "at": ts})
        slow = {
            "head": {"hash": head[0], "at": float(head[1]), "subject": head[2]} if len(head) == 3 else None,
            "tracked": [f for f in (_git(root, "ls-files") or "").splitlines() if f.endswith(DB_EXT)],
            "worktrees": _worktrees(root),
            "unmerged": unmerged,
            "server_commit_at": _server_commit_at(root),
        }
        _SLOW[str(root)] = (key, slow)
    out.update(branch=cur, dirty=len(dirty), dirty_code=sum(Path(f).suffix in CODE_EXT for f in dirty),
               worktrees=slow["worktrees"], _dirty_files=dirty, _server_commit_at=slow["server_commit_at"])
    if slow["head"]:
        out["head"] = slow["head"]
    tracked = slow["tracked"]
    out["tracked_dbs"] = tracked
    I = out["issues"]
    if exp and cur != exp:
        I.append(_issue("bad", f"checkout principal sur « {cur} », attendu « {exp} » : les serveurs tournent ce code-là",
                        f"fusionner « {cur} » dans « {exp} » puis `git switch {exp}` (session du projet)"))
    exp_ref = next((r for r in refs if r[0] == exp), None) if exp else None
    if exp and exp_ref is None:
        I.append(_issue("bad", f"branche attendue « {exp} » absente du dépôt"))
    elif exp_ref and exp_ref[2]:
        ab = _track(exp_ref[3])
        if ab:
            out["ahead"], out["behind"] = ab
            if out["behind"]:
                I.append(_issue("warn", f"« {exp} » a {out['behind']} commit(s) de retard sur son amont", "git pull"))
    for f in tracked:
        I.append(_issue("bad", f"base suivie par git : {f} (un checkout peut l'écraser, cf. research.db)",
                        f"`git rm --cached {f}` + .gitignore (session du projet)"))
    if out["dirty_code"]:
        I.append(_issue("info", f"{out['dirty_code']} fichier(s) de code non committé(s) sur « {cur} »"))
    unmerged = slow["unmerged"]
    out["unmerged"] = unmerged
    if unmerged:
        I.append(_issue("info", "travail hors de « {} » : {}".format(
            exp, ", ".join(f"{u['branch']} (+{u['commits']})" for u in unmerged[:5]))))
    out["level"] = _worst(I)
    return out


_STARTED: dict[int, float] = {}  # pid → heure de lancement (elle ne change pas tant que le pid vit)


def _proc_started(pid: int) -> float | None:
    if pid in _STARTED:
        return _STARTED[pid]
    t = _ps_started(pid)
    if t:
        _STARTED[pid] = t
    return t


def _ps_started(pid: int) -> float | None:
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
    live = {int(st["pid"]) for st in states.values() if st and st.get("pid")}
    for pid in list(_STARTED):
        if pid not in live:
            del _STARTED[pid]
    for p in reg.projects.values():
        d = project(p)
        projects[p.id] = d
        dirty, committed = d.pop("_dirty_files", None), d.pop("_server_commit_at", None)
        changed = code_changed_at(p.root, dirty, committed) if "branch" in d else None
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
