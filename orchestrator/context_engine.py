"""Moteur d'attribution contextuelle & sujets de travail (« Sur quoi j'ai travaillé »).

Croise en lecture seule :
- Les sessions Claude (`~/.claude/projects/*/*.jsonl`)
- Les fenêtres de commits Git (`orchestrator/github_tracker.py`)
- Les domaines visités dans Zen Browser (`places.sqlite`) et Brave Browser (`History`, copie
  temporaire RO) — sans JAMAIS stocker ni afficher d'URL brute ou de titre personnel.
"""

from __future__ import annotations

import bisect
import json
import re
import shutil
import sqlite3
import tempfile
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from . import github_tracker

CLAUDE_PROJECTS_DIR = Path("~/.claude/projects").expanduser()
ZEN_PROFILES_DIR = Path("~/Library/Application Support/zen/Profiles").expanduser()
BRAVE_PROFILES_DIR = Path("~/Library/Application Support/BraveSoftware/Brave-Browser").expanduser()
_CHROME_EPOCH_OFFSET = 11644473600.0  # 1601-01-01T00:00:00Z -> 1970-01-01T00:00:00Z (en secondes)
_IGNORED_URL_SCHEMES = frozenset({
    "about", "brave", "chrome", "chrome-extension", "moz-extension",
    "devtools", "edge", "data", "blob", "javascript",
})

BROWSER_BUNDLES = frozenset({
    "app.zen-browser.zen",
    "com.brave.Browser",
    "com.apple.Safari",
    "com.google.Chrome",
    "company.thebrowser.Browser",
})

IDE_BUNDLES = frozenset({
    "com.google.antigravity",
    "com.anthropic.claudefordesktop",
    "com.apple.Terminal",
    "com.googlecode.iterm2",
    "com.microsoft.VSCode",
    "com.todesktop.230313mzl4w4u92",
    "com.exafunction.windsurf",
})

MULTI_PROJECT_BUNDLES = BROWSER_BUNDLES | IDE_BUNDLES

_LOCAL_PORT_PROJECT: dict[int, tuple[str, str]] = {
    8050: ("thanos", "Thanos UI (:8050)"),
    8830: ("proplab", "PropFirm Lab (:8830)"),
    8000: ("hub", "Horacle Hub (:8000)"),
    8700: ("orchestrator", "Orchestrator (:8700)"),
    3001: ("research", "Research Platform (:3001)"),
    8001: ("research", "Research API (:8001)"),
    8003: ("capitalis", "Capitalis API (:8003)"),
    3002: ("capitalis", "Capitalis UI (:3002)"),
    8002: ("apply", "Apply Tracker (:8002)"),
    5173: ("apply", "Apply Tracker UI (:5173)"),
    8840: ("track", "Track Record (:8840)"),
}

_TRADING_DOMAINS = (
    "tradingview.com", "forexfactory.com", "ftmo.com", "mql5.com", "bloomberg.com",
    "reuters.com", "investing.com", "interactivebrokers", "myfxbook.com", "cftc.gov",
)
_EDHEC_DOMAINS = (
    "edhec.edu", "blackboard", "instructure.com", "ankiweb.net", "scholar.google",
    "wikipedia.org", "overleaf.com", "coursera.org", "khanacademy.org",
)
_RESEARCH_DOMAINS = (
    "arxiv.org", "bis.org", "ecb.europa.eu", "federalreserve.gov", "imf.org",
    "fred.stlouisfed.org", "ssrn.com", "nber.org", "bankofengland.co.uk", "boj.or.jp",
)
_CAPITALIS_DOMAINS = (
    "finance.yahoo.com", "sec.gov", "seekingalpha.com", "macrotrends.net", "finviz.com",
)
_APPLY_DOMAINS = (
    "linkedin.com", "welcometothejungle.com", "efinancialcareers", "indeed.com", "glassdoor.",
)
_DEV_AI_DOMAINS = (
    "claude.ai", "chatgpt.com", "openai.com", "gemini.google.com", "aistudio.google.com",
    "github.com", "stackoverflow.com", "docs.python.org", "developer.apple.com", "pypi.org",
)


def _slug_to_project(slug: str) -> str:
    s = slug.lower()
    if "horacle-orchestrator" in s or "horacle_orchestrator" in s:
        return "orchestrator"
    if "horacle-hub" in s or "horacle_hub" in s or "models-macro" in s:
        return "hub"
    if "propfirm" in s:
        return "proplab"
    if "research-platform" in s or "research_platform" in s:
        return "research"
    if "thanos" in s:
        return "thanos"
    if "horacle-ecosystem" in s or "horacle_ecosystem" in s:
        return "os"
    if "capitalis" in s:
        return "capitalis"
    if "apply" in s:
        return "apply"
    if "track-record" in s or "horacle-track" in s:
        return "track"
    if "edhec" in s or "econometrics" in s:
        return "edhec"
    if "polymarket" in s or "halff" in s or "money-mission" in s:
        return "research"
    return "perso"


def _parse_iso_ts(val: str | None) -> float | None:
    if not val or not isinstance(val, str):
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _clean_prompt(raw: object) -> str:
    if isinstance(raw, list):
        raw = " ".join(
            str(x.get("text") or "") for x in raw if isinstance(x, dict) and x.get("type") == "text"
        )
    if not isinstance(raw, str):
        return ""
    txt = re.sub(r"<[^>]+>", " ", raw)
    txt = re.sub(r"\s+", " ", txt).strip()
    if not txt or txt.startswith("{"):
        return ""
    return txt[:88] + ("…" if len(txt) > 88 else "")


_CLAUDE_FILE_CACHE: dict[str, tuple[float, int, tuple[float, float, str] | None]] = {}


def _claude_file_summary(f: Path, mtime: float, size: int) -> tuple[float, float, str] | None:
    """(début, fin, premier sujet) d'une session ; mis en cache tant que le fichier ne bouge pas.

    Ne lit que la tête (250 lignes : début et sujet) et la queue (64 Ko : dernier horodatage) :
    une session de plusieurs Mo ne coûte plus sa lecture entière à chaque affichage.
    """
    key = str(f)
    hit = _CLAUDE_FILE_CACHE.get(key)
    if hit and hit[0] == mtime and hit[1] == size:
        return hit[2]
    t_min: float | None = None
    t_max: float | None = None
    topic = ""

    def scan(lines: list[str]) -> None:
        nonlocal t_min, t_max, topic
        for ln in lines:
            if not ln.strip():
                continue
            try:
                obj = json.loads(ln)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            ts = _parse_iso_ts(obj.get("timestamp"))
            if ts is not None:
                t_min = ts if t_min is None else min(t_min, ts)
                t_max = ts if t_max is None else max(t_max, ts)
            if not topic and obj.get("type") == "user":
                msg = obj.get("message")
                content = msg.get("content") if isinstance(msg, dict) else msg
                topic = _clean_prompt(content)

    try:
        with f.open("r", encoding="utf-8", errors="ignore") as fh:
            head: list[str] = []
            for i, ln in enumerate(fh):
                if i >= 250:
                    break
                head.append(ln)
        scan(head)
        if size > 64 * 1024:
            with f.open("rb") as fb:
                fb.seek(max(0, size - 64 * 1024))
                tail = fb.read().decode("utf-8", errors="ignore").splitlines()[1:]  # 1re ligne tronquée
            scan(tail)
    except OSError:
        return None
    res = (t_min, t_max, topic) if t_min is not None and t_max is not None else None
    _CLAUDE_FILE_CACHE[key] = (mtime, size, res)
    return res


def claude_sessions(days: int = 30, root: Path | None = None) -> dict:
    """Lit les sessions `~/.claude/projects/*/*.jsonl` en lecture seule."""
    root = root or CLAUDE_PROJECTS_DIR
    if not root.is_dir():
        return {"intervals": [], "topics_by_project": {}}

    cutoff = time.time() - days * 86400
    intervals: list[tuple[float, float, str, str]] = []
    topics_by_project: dict[str, list[str]] = {}
    seen_topics: dict[str, set[str]] = {}

    try:
        proj_dirs = [d for d in root.iterdir() if d.is_dir()]
    except OSError:
        return {"intervals": [], "topics_by_project": {}}

    for pdir in proj_dirs:
        pid = _slug_to_project(pdir.name)
        stats: list[tuple[Path, float, int]] = []
        try:
            for f in pdir.glob("*.jsonl"):
                st = f.stat()
                stats.append((f, st.st_mtime, st.st_size))
        except OSError:
            continue
        stats.sort(key=lambda x: x[1], reverse=True)
        for f, mtime, size in stats[:30]:
            if mtime < cutoff:
                continue
            summ = _claude_file_summary(f, mtime, size)
            if summ is None:
                continue
            t_min, t_max, topic = summ
            label = f"Claude : {topic}" if topic else "Session Claude"
            intervals.append((t_min - 300, t_max + 300, pid, label))
            if topic:
                st_ = seen_topics.setdefault(pid, set())
                if topic not in st_ and len(st_) < 4:
                    st_.add(topic)
                    topics_by_project.setdefault(pid, []).append(f"Session Claude : {topic}")

    intervals.sort(key=lambda x: x[0])
    return {"intervals": intervals, "topics_by_project": topics_by_project}


def git_context(commits: list[dict]) -> dict:
    """Construit les fenêtres d'activité autour des commits Git et les sujets par projet."""
    windows: list[tuple[float, float, str, str, str]] = []
    topics_by_project: dict[str, list[str]] = {}
    seen: dict[str, set[str]] = {}

    for c in commits:
        ts = float(c.get("at") or 0.0)
        pid = str(c.get("project") or "")
        agent = str(c.get("agent") or "humain")
        subj = str(c.get("subject") or "").strip()
        branch = str(c.get("branch") or "").strip()
        if not pid or ts <= 0:
            continue
        label = f"{branch} · {subj[:60]}" if branch and branch not in ("main", "master") else subj[:70]
        windows.append((ts - 35 * 60, ts + 10 * 60, pid, agent, label))
        if label:
            st = seen.setdefault(pid, set())
            if label not in st and len(st) < 5:
                st.add(label)
                topics_by_project.setdefault(pid, []).append(label)

    windows.sort(key=lambda x: x[0])
    return {"windows": windows, "topics_by_project": topics_by_project}


def classify_url_safe(url: str) -> tuple[str, str, str]:
    """Classe une URL par host/port/repo GitHub uniquement — ne conserve JAMAIS l'URL brute."""
    try:
        u = urlparse(url or "")
    except ValueError:
        return "waste", "WASTE", "Navigation distraction"
    host = (u.hostname or "").lower()
    if not host:
        return "waste", "WASTE", "Navigation distraction"

    if host in ("127.0.0.1", "localhost"):
        port = u.port or 80
        if port in _LOCAL_PORT_PROJECT:
            pid, lbl = _LOCAL_PORT_PROJECT[port]
            return pid, "VALUE", lbl
        return "orchestrator", "VALUE", "Dev local"

    if host == "github.com" or host.endswith(".github.com"):
        parts = [p for p in (u.path or "").split("/") if p]
        if len(parts) >= 2 and parts[0].lower() == "optiwealthsolutions":
            pid = github_tracker._map_repo_project(parts[1])
            return pid, "VALUE", f"GitHub · {parts[1]}"
        return "dev_ai", "VALUE", "Docs / GitHub"

    if any(d in host for d in _TRADING_DOMAINS):
        return "trading", "VALUE", "Trading / Marchés"
    if any(d in host for d in _EDHEC_DOMAINS):
        return "edhec", "VALUE", "EDHEC / Études"
    if any(d in host for d in _RESEARCH_DOMAINS):
        return "research", "VALUE", "Recherche / Macro"
    if any(d in host for d in _CAPITALIS_DOMAINS):
        return "capitalis", "VALUE", "Analyse Actions"
    if any(d in host for d in _APPLY_DOMAINS):
        return "apply", "VALUE", "Candidatures / Stages"
    if any(d in host for d in _DEV_AI_DOMAINS):
        return "dev_ai", "VALUE", "Docs / IA"

    return "waste", "WASTE", "Navigation distraction"


def _copy_and_query_sqlite(
    src: Path,
    sql: str,
    params: tuple = (),
    sidecars: tuple[str, ...] = ("-wal", "-shm", "-journal"),
) -> list[tuple]:
    """Copie une base SQLite (et ses journaux) en répertoire temporaire puis l'interroge en `mode=ro`."""
    try:
        with tempfile.TemporaryDirectory() as td:
            dst = Path(td) / src.name
            shutil.copy2(src, dst)
            for ext in sidecars:
                side = Path(str(src) + ext)
                if side.is_file():
                    shutil.copy2(side, Path(str(dst) + ext))
            con = sqlite3.connect(f"file:{dst}?mode=ro", uri=True, timeout=3)
            rows = con.execute(sql, params).fetchall()
            con.close()
            return rows
    except (OSError, sqlite3.Error):
        return []


def _collect_browser_visits(
    raw_rows: list[tuple[float, str]],
    visits: list[tuple[float, str, str, str]],
    topics_by_project: dict[str, list[str]],
    seen_labels: dict[str, set[str]],
) -> None:
    for ts, url in raw_rows:
        if not ts or ts <= 0 or not url:
            continue
        url_s = str(url)
        try:
            scheme = (urlparse(url_s).scheme or "").lower()
        except ValueError:
            scheme = ""
        if scheme in _IGNORED_URL_SCHEMES:
            continue
        pid, kind, safe_lbl = classify_url_safe(url_s)
        visits.append((float(ts), pid, kind, safe_lbl))
        if pid not in ("waste", "dev_ai") and safe_lbl:
            st = seen_labels.setdefault(pid, set())
            if safe_lbl not in st and len(st) < 4:
                st.add(safe_lbl)
                topics_by_project.setdefault(pid, []).append(safe_lbl)


def _find_zen_places(profiles_dir: Path) -> Path | None:
    if not profiles_dir.is_dir():
        return None
    candidates: list[Path] = []
    try:
        for d in profiles_dir.iterdir():
            p = d / "places.sqlite"
            if d.is_dir() and p.is_file():
                candidates.append(p)
    except OSError:
        return None
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def _find_brave_histories(profiles_dir: Path) -> list[Path]:
    if not profiles_dir.is_dir():
        return []
    out: list[Path] = []
    try:
        for d in profiles_dir.iterdir():
            p = d / "History"
            if d.is_dir() and p.is_file():
                out.append(p)
    except OSError:
        return []
    return sorted(out, key=lambda p: p.stat().st_mtime, reverse=True)


def zen_context(days: int = 30, profiles_dir: Path | None = None) -> dict:
    """Lit les horodatages + domaines classifiés de Zen Browser sans jamais exposer les URLs privées."""
    profiles_dir = profiles_dir or ZEN_PROFILES_DIR
    src = _find_zen_places(profiles_dir)
    if not src:
        return {"visits": [], "visit_ts": [], "topics_by_project": {}}

    cutoff = time.time() - days * 86400
    rows = _copy_and_query_sqlite(
        src,
        """SELECT v.visit_date / 1000000.0 AS ts, p.url
           FROM moz_historyvisits v
           JOIN moz_places p ON p.id = v.place_id
           WHERE (v.visit_date / 1000000.0) >= ?
           ORDER BY ts ASC""",
        (cutoff,),
    )
    visits: list[tuple[float, str, str, str]] = []
    topics_by_project: dict[str, list[str]] = {}
    seen_labels: dict[str, set[str]] = {}
    _collect_browser_visits(rows, visits, topics_by_project, seen_labels)
    visits.sort(key=lambda v: v[0])

    return {
        "visits": visits,
        "visit_ts": [v[0] for v in visits],
        "topics_by_project": topics_by_project,
    }


def brave_context(days: int = 30, profiles_dir: Path | None = None) -> dict:
    """Lit les horodatages + domaines classifiés de Brave Browser sans jamais exposer les URLs privées."""
    profiles_dir = profiles_dir or BRAVE_PROFILES_DIR
    histories = _find_brave_histories(profiles_dir)
    if not histories:
        return {"visits": [], "visit_ts": [], "topics_by_project": {}}

    cutoff = time.time() - days * 86400
    cutoff_chrome = int((cutoff + _CHROME_EPOCH_OFFSET) * 1_000_000)
    visits: list[tuple[float, str, str, str]] = []
    topics_by_project: dict[str, list[str]] = {}
    seen_labels: dict[str, set[str]] = {}

    for src in histories:
        rows = _copy_and_query_sqlite(
            src,
            """SELECT (v.visit_time / 1000000.0) - ? AS ts, u.url
               FROM visits v
               JOIN urls u ON u.id = v.url
               WHERE v.visit_time >= ?
               ORDER BY v.visit_time ASC""",
            (_CHROME_EPOCH_OFFSET, cutoff_chrome),
        )
        _collect_browser_visits(rows, visits, topics_by_project, seen_labels)

    visits.sort(key=lambda v: v[0])
    return {
        "visits": visits,
        "visit_ts": [v[0] for v in visits],
        "topics_by_project": topics_by_project,
    }


def _merge_browser_contexts(*contexts: dict) -> dict:
    visits: list[tuple[float, str, str, str]] = []
    topics_by_project: dict[str, list[str]] = {}
    seen_labels: dict[str, set[str]] = {}
    for c in contexts:
        if not c:
            continue
        visits.extend(c.get("visits") or [])
        for pid, lbls in (c.get("topics_by_project") or {}).items():
            st = seen_labels.setdefault(pid, set())
            for lbl in lbls:
                if lbl not in st and len(st) < 4:
                    st.add(lbl)
                    topics_by_project.setdefault(pid, []).append(lbl)
    visits.sort(key=lambda v: v[0])
    return {
        "visits": visits,
        "visit_ts": [v[0] for v in visits],
        "topics_by_project": topics_by_project,
    }


def build_context(commits: list[dict], days: int = 30) -> dict:
    """Assemble le contexte multi-sources (Git + Claude + Navigateurs Zen/Brave) pour l'attribution."""
    zen = zen_context(days=days)
    brave = brave_context(days=days)
    return {
        "git": git_context(commits),
        "claude": claude_sessions(days=days),
        "zen": zen,
        "brave": brave,
        "browser": _merge_browser_contexts(zen, brave),
    }


def _match_git_window(
    start_ts: float,
    end_ts: float,
    windows: list[tuple[float, float, str, str, str]],
    prefer_agent: str = "",
) -> tuple[str, str] | None:
    mid = 0.5 * (start_ts + end_ts)
    best: tuple[int, float, str, str] | None = None
    for w_start, w_end, pid, agent, label in windows:
        if w_end < start_ts or w_start > end_ts:
            continue
        prio = 0 if (prefer_agent and agent == prefer_agent) else 1
        dist = abs(mid - 0.5 * (w_start + w_end))
        cand = (prio, dist, pid, label)
        if best is None or cand < best:
            best = cand
    if best is None:
        return None
    return best[2], best[3]


def _match_claude_interval(
    start_ts: float,
    end_ts: float,
    intervals: list[tuple[float, float, str, str]],
) -> tuple[str, str] | None:
    for c_start, c_end, pid, label in intervals:
        if c_end >= start_ts and c_start <= end_ts:
            return pid, label
    return None


def attribute_segment(
    bundle_id: str,
    window_title: str,
    start_ts: float,
    end_ts: float,
    ctx: dict,
) -> tuple[str, str, str] | None:
    """Attribue un segment d'app multi-projets (IDE, Claude, Navigateur) au vrai projet."""
    bid = (bundle_id or "").strip()
    if bid not in MULTI_PROJECT_BUNDLES:
        return None

    git_wins = (ctx.get("git") or {}).get("windows") or []
    cl_ints = (ctx.get("claude") or {}).get("intervals") or []

    if bid in BROWSER_BUNDLES:
        if bid == "com.brave.Browser" and "brave" in ctx:
            bctx = ctx.get("brave") or {}
        elif bid == "app.zen-browser.zen" and "zen" in ctx:
            bctx = ctx.get("zen") or {}
        else:
            bctx = ctx.get("browser") or ctx.get("zen") or ctx.get("brave") or {}
        visits = bctx.get("visits") or []
        vts = bctx.get("visit_ts") or []
        lo = bisect.bisect_left(vts, start_ts - 300)
        hi = bisect.bisect_right(vts, end_ts + 120)
        if lo < hi:
            counts: Counter[tuple[str, str, str]] = Counter()
            for _, pid, kind, lbl in visits[lo:hi]:
                counts[(pid, kind, lbl)] += 1
            # Privilégie un projet métier réel si co-présent avec du waste bref, sinon le dominant
            (dom_pid, dom_kind, dom_lbl), _ = counts.most_common(1)[0]
            if dom_pid == "dev_ai":
                g = _match_git_window(start_ts, end_ts, git_wins)
                if g:
                    return g[0], "VALUE", f"Docs/IA ({g[1]})"
                c = _match_claude_interval(start_ts, end_ts, cl_ints)
                if c:
                    return c[0], "VALUE", f"Docs/IA ({c[1]})"
                return "research", "VALUE", dom_lbl
            return dom_pid, dom_kind, dom_lbl
        return None

    if bid == "com.anthropic.claudefordesktop":
        c = _match_claude_interval(start_ts, end_ts, cl_ints)
        if c:
            return c[0], "VALUE", c[1]
        g = _match_git_window(start_ts, end_ts, git_wins, prefer_agent="claude")
        if g:
            return g[0], "VALUE", g[1]
        return None

    # Antigravity / Terminal / VSCode / Cursor / Windsurf
    prefer = "gemini" if bid == "com.google.antigravity" else ""
    g = _match_git_window(start_ts, end_ts, git_wins, prefer_agent=prefer)
    if g:
        return g[0], "VALUE", g[1]
    c = _match_claude_interval(start_ts, end_ts, cl_ints)
    if c:
        return c[0], "VALUE", c[1]
    return None
