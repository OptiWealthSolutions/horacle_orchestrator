"""Suivi de l'avancement Git & GitHub de l'écosystème Horacle (`OptiWealthSolutions`).

Combine :
- L'historique git local (`git log --branches --shortstat`, lecture seule sur tous les dépôts + l'orchestrateur)
- L'API GitHub via `gh` CLI (dépôts, pushs récents, PRs/issues) mise en cache 10 min dans `github_cache`.
Ne lève jamais si `gh` est absent ou hors ligne : l'avancement git local reste toujours disponible.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import changes, store
from .registry import ROOT, Registry

DEFAULT_OWNER = "OptiWealthSolutions"

REPO_TO_PROJECT: dict[str, str] = {
    "horacle_orchestrator": "orchestrator",
    "horacle-orchestrator": "orchestrator",
    "propfirm_research_lab": "proplab",
    "propfirm-research-lab": "proplab",
    "horacle-hub": "hub",
    "horacle_hub": "hub",
    "research-platform": "research",
    "research_platform": "research",
    "thanos": "thanos",
    "horacle_ecosystem": "os",
    "horacle-os": "os",
    "apply_tracker_h": "apply",
    "horacle_track_record": "track",
    "capitalis_terminal": "capitalis",
}

_STAT_FILES = re.compile(r"(\d+)\s+files?\s+changed")
_STAT_INS = re.compile(r"(\d+)\s+insertions?\(\+\)")
_STAT_DEL = re.compile(r"(\d+)\s+deletions?\(-\)")


def _map_repo_project(repo_name: str, reg: Registry | None = None) -> str:
    slug = (repo_name or "").rsplit("/", 1)[-1].strip().lower()
    if slug in REPO_TO_PROJECT:
        return REPO_TO_PROJECT[slug]
    if reg:
        for p in reg.projects.values():
            if p.repo and p.repo.rstrip("/").rsplit("/", 1)[-1].lower() == slug:
                return p.id
    return slug or "orchestrator"


def _parse_shortstat(line: str) -> tuple[int, int, int]:
    m_f = _STAT_FILES.search(line)
    m_i = _STAT_INS.search(line)
    m_d = _STAT_DEL.search(line)
    return (
        int(m_f.group(1)) if m_f else 0,
        int(m_i.group(1)) if m_i else 0,
        int(m_d.group(1)) if m_d else 0,
    )


_GIT_CACHE: dict[tuple[str, str, int], tuple[tuple, list[dict]]] = {}
_GIT_LOCK = threading.Lock()


def _repo_signature(root: Path) -> tuple:
    """Empreinte bon marché de l'état des branches : mtime des reflogs et des refs (aucun sous-processus).

    Un commit, une fusion, un fetch ou une nouvelle branche touche au moins un de ces fichiers.
    """
    git = root / ".git"
    sig: list[float] = []
    for rel in ("logs/HEAD", "packed-refs", "HEAD"):
        try:
            sig.append((git / rel).stat().st_mtime)
        except OSError:
            sig.append(0.0)
    for sub in ("logs/refs/heads", "refs/heads"):
        base = git / sub
        best = 0.0
        for dirpath, _dirs, files in os.walk(base):
            for f in files:
                try:
                    best = max(best, os.stat(os.path.join(dirpath, f)).st_mtime)
                except OSError:
                    continue
        sig.append(best)
    return tuple(sig)


def _git_commits(root: Path, project_id: str, days: int) -> list[dict]:
    if not (root / ".git").exists():
        return []
    # `--since=N.days` glisse avec l'horloge : la clé porte le jour, l'empreinte porte l'état du dépôt.
    key = (str(root), project_id, days)
    sig = (_repo_signature(root), datetime.now().strftime("%Y-%m-%d"))
    with _GIT_LOCK:
        hit = _GIT_CACHE.get(key)
    if hit and hit[0] == sig:
        return [dict(c) for c in hit[1]]
    out = _git_commits_uncached(root, project_id, days)
    with _GIT_LOCK:
        _GIT_CACHE[key] = (sig, out)
    return [dict(c) for c in out]


def _git_commits_uncached(root: Path, project_id: str, days: int) -> list[dict]:
    fmt = "%x1e%H%x1f%ct%x1f%an%x1f%S%x1f%P%x1f%s%x1f%(trailers:key=Co-Authored-By,valueonly,separator=%x2C)"
    try:
        r = subprocess.run(
            ["git", "-C", str(root), "log", "--branches", f"--since={days}.days", "--source", f"--format={fmt}", "--shortstat"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if r.returncode:
        return []
    out: list[dict] = []
    seen_hashes: set[str] = set()
    for rec in r.stdout.split("\x1e")[1:]:
        lines = [ln for ln in rec.splitlines() if ln.strip()]
        if not lines:
            continue
        f = lines[0].split("\x1f")
        if len(f) < 7:
            continue
        full_hash = f[0].strip()
        if full_hash in seen_hashes:
            continue
        seen_hashes.add(full_hash)
        ts = float(f[1])
        is_merge = len(f[4].split()) > 1
        files, ins, dels = (0, 0, 0)
        for ln in lines[1:]:
            if "changed" in ln:
                files, ins, dels = _parse_shortstat(ln)
                break
        out.append(
            {
                "project": project_id,
                "hash": full_hash[:10],
                "at": ts,
                "day": datetime.fromtimestamp(ts).strftime("%Y-%m-%d"),
                "author": f[2],
                "agent": changes.agent_of(f[2], f[6], f[5]),
                "branch": f[3].removeprefix("refs/heads/"),
                "merge": int(is_merge),
                "subject": f[5][:240],
                "files": files,
                "insertions": ins,
                "deletions": dels,
            }
        )
    return out


def local_git_activity(reg: Registry, days: int = 30) -> list[dict]:
    seen_roots: set[Path] = set()
    targets: list[tuple[str, Path]] = [("orchestrator", ROOT)]
    for p in reg.projects.values():
        targets.append((p.id, p.root))
    jobs: list[tuple[str, Path]] = []
    for pid, root in targets:
        try:
            rp = root.resolve()
        except OSError:
            continue
        if rp in seen_roots:
            continue
        seen_roots.add(rp)
        jobs.append((pid, rp))
    commits: list[dict] = []
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(jobs)))) as pool:
        for rows in pool.map(lambda j: _git_commits(j[1], j[0], days), jobs):
            commits.extend(rows)
    commits.sort(key=lambda c: c["at"], reverse=True)
    return commits


def _run_gh_json(args: list[str], timeout: float = 12.0) -> tuple[bool, object, str]:
    try:
        r = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        return False, None, "CLI gh introuvable"
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, None, str(e)
    if r.returncode != 0:
        err = (r.stderr or r.stdout or f"gh code {r.returncode}").strip().splitlines()[0][:180]
        return False, None, err
    try:
        return True, json.loads(r.stdout or "null"), ""
    except json.JSONDecodeError as e:
        return False, None, f"JSON gh invalide : {e}"


def remote_github_activity(owner: str = DEFAULT_OWNER, days: int = 30, refresh: bool = False) -> dict:
    cache_key = f"gh:{owner}:{days}"
    if not refresh:
        cached = store.get_github_cache(cache_key, max_age_s=600)
        if cached is not None:
            return cached

    since_day = (datetime.now(UTC) - timedelta(days=days)).strftime("%Y-%m-%d")
    ok_repos, repos_raw, err_repos = _run_gh_json(
        ["repo", "list", owner, "--limit", "30", "--json", "name,url,pushedAt,isPrivate,defaultBranchRef"]
    )
    if not ok_repos:
        return {"ok": False, "owner": owner, "error": err_repos, "repos": [], "events": [], "prs": []}

    ok_ev, events_raw, _ = _run_gh_json(["api", f"users/{owner}/events?per_page=100"])
    ok_pr, issues_raw, _ = _run_gh_json(
        ["api", f"search/issues?q=user:{owner}+updated:>={since_day}&per_page=50"]
    )

    repos = []
    for r in repos_raw if isinstance(repos_raw, list) else []:
        dbr = r.get("defaultBranchRef") or {}
        repos.append(
            {
                "name": r.get("name", ""),
                "url": r.get("url", ""),
                "pushed_at": r.get("pushedAt", ""),
                "is_private": bool(r.get("isPrivate")),
                "default_branch": dbr.get("name", "") if isinstance(dbr, dict) else "",
            }
        )

    events = []
    for ev in events_raw if (ok_ev and isinstance(events_raw, list)) else []:
        if ev.get("type") not in ("PushEvent", "PullRequestEvent", "IssuesEvent", "CreateEvent"):
            continue
        created = str(ev.get("created_at") or "")
        if created[:10] and created[:10] < since_day:
            continue
        payload = ev.get("payload") or {}
        events.append(
            {
                "type": ev.get("type"),
                "repo": (ev.get("repo") or {}).get("name", ""),
                "created_at": created,
                "day": created[:10],
                "size": int(payload.get("size") or 1) if ev.get("type") == "PushEvent" else 1,
            }
        )

    prs = []
    items = (issues_raw or {}).get("items", []) if (ok_pr and isinstance(issues_raw, dict)) else []
    for it in items:
        repo_url = str(it.get("repository_url") or "")
        repo_name = repo_url.rsplit("/", 1)[-1] if "/" in repo_url else ""
        pr_info = it.get("pull_request") or {}
        is_pr = "pull_request" in it
        merged = bool(pr_info.get("merged_at")) if isinstance(pr_info, dict) else False
        prs.append(
            {
                "is_pr": is_pr,
                "repo": repo_name,
                "number": it.get("number"),
                "title": str(it.get("title") or "")[:160],
                "state": "merged" if merged else str(it.get("state") or "open"),
                "url": str(it.get("html_url") or ""),
                "updated_at": str(it.get("updated_at") or ""),
                "day": str(it.get("updated_at") or "")[:10],
            }
        )

    res = {
        "ok": True,
        "owner": owner,
        "fetched_at": store.now_utc(),
        "repos": repos,
        "events": events,
        "prs": prs,
    }
    store.set_github_cache(cache_key, res)
    return res


def summary(reg: Registry, days: int = 30, refresh: bool = False, owner: str = DEFAULT_OWNER) -> dict:
    commits = local_git_activity(reg, days=days)
    remote = remote_github_activity(owner=owner, days=days, refresh=refresh)

    today = datetime.now().date()
    day_keys = [(today - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days - 1, -1, -1)]
    day_set = set(day_keys)

    by_project: dict[str, dict] = {}

    def _proj(pid: str) -> dict:
        return by_project.setdefault(
            pid,
            {
                "project": pid,
                "commits": 0,
                "files": 0,
                "insertions": 0,
                "deletions": 0,
                "prs_merged": 0,
                "prs_open": 0,
                "issues_closed": 0,
                "pushes": 0,
                "last_commit_at": 0.0,
                "last_push_at": "",
                "repo_url": "",
            },
        )

    daily_map: dict[str, dict] = {
        d: {"day": d, "commits": 0, "insertions": 0, "deletions": 0, "pushes": 0} for d in day_keys
    }

    for c in commits:
        pid = c["project"]
        p = _proj(pid)
        p["commits"] += 1
        p["files"] += c["files"]
        p["insertions"] += c["insertions"]
        p["deletions"] += c["deletions"]
        p["last_commit_at"] = max(p["last_commit_at"], c["at"])
        if c["day"] in daily_map:
            dm = daily_map[c["day"]]
            dm["commits"] += 1
            dm["insertions"] += c["insertions"]
            dm["deletions"] += c["deletions"]

    repos_out = []
    for r in remote.get("repos", []):
        pid = _map_repo_project(r["name"], reg)
        p = _proj(pid)
        if not p["repo_url"]:
            p["repo_url"] = r.get("url", "")
        p["last_push_at"] = max(p["last_push_at"], r.get("pushed_at", ""))
        repos_out.append({**r, "project": pid})

    for ev in remote.get("events", []):
        pid = _map_repo_project(ev.get("repo", ""), reg)
        if ev.get("type") == "PushEvent":
            _proj(pid)["pushes"] += 1
            if ev.get("day") in daily_map:
                daily_map[ev["day"]]["pushes"] += 1

    recent_prs = []
    for pr in remote.get("prs", []):
        pid = _map_repo_project(pr.get("repo", ""), reg)
        p = _proj(pid)
        if pr["is_pr"]:
            if pr["state"] == "merged":
                p["prs_merged"] += 1
            elif pr["state"] == "open":
                p["prs_open"] += 1
        elif pr["state"] == "closed":
            p["issues_closed"] += 1
        recent_prs.append({**pr, "project": pid})

    # Streak de jours consécutifs actifs (commits locaux ou pushs GitHub)
    active_days = {
        d for d, dm in daily_map.items() if (dm["commits"] > 0 or dm["pushes"] > 0) and d in day_set
    }
    streak = 0
    cursor = today if today.strftime("%Y-%m-%d") in active_days else (today - timedelta(days=1))
    while cursor.strftime("%Y-%m-%d") in active_days:
        streak += 1
        cursor -= timedelta(days=1)

    return {
        "ok": True,
        "owner": owner,
        "days": days,
        "remote_ok": bool(remote.get("ok")),
        "remote_error": remote.get("error", ""),
        "fetched_at": remote.get("fetched_at", ""),
        "total_commits": len(commits),
        "total_insertions": sum(c["insertions"] for c in commits),
        "total_deletions": sum(c["deletions"] for c in commits),
        "total_prs_merged": sum(p["prs_merged"] for p in by_project.values()),
        "total_prs_open": sum(p["prs_open"] for p in by_project.values()),
        "streak_days": streak,
        "by_project": by_project,
        "daily": [daily_map[d] for d in day_keys],
        "repos": sorted(repos_out, key=lambda x: x.get("pushed_at") or "", reverse=True),
        "recent_commits": commits[:30],
        "recent_prs": recent_prs[:20],
    }
