"""Moteur d'attribution contextuelle & sujets de travail (« Sur quoi j'ai travaillé »).

Croise en lecture seule :
- Les sessions Antigravity (`conversation_summaries.db` + `brain/*/transcript.jsonl`, par salves de tours)
- Les sessions Claude Code (`~/.claude/projects/*/*.jsonl` + `claude-code-sessions/*.json`, par salves de tours)
- Les fenêtres de commits Git (`orchestrator/github_tracker.py`)
- Les domaines et mots-clés de titres visités dans Zen Browser (`places.sqlite`) et Brave Browser (`History`,
  copie temporaire RO) — sans JAMAIS stocker ni exposer d'URL brute ni de titre personnel
- Les documents récemment ouverts sur macOS via Spotlight (`kMDItemLastUsedDate`, noms de cours/projets sûrs).
"""

from __future__ import annotations

import bisect
import json
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from . import github_tracker

CLAUDE_PROJECTS_DIR = Path("~/.claude/projects").expanduser()
CLAUDE_DESKTOP_SESSIONS_DIR = Path("~/Library/Application Support/Claude/claude-code-sessions").expanduser()
ANTIGRAVITY_DB = Path("~/.gemini/antigravity/conversation_summaries.db").expanduser()
ANTIGRAVITY_BRAIN_DIR = Path("~/.gemini/antigravity/brain").expanduser()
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

DOC_BUNDLES = frozenset({
    "com.apple.Preview",
    "com.microsoft.Word",
    "com.microsoft.Excel",
    "com.microsoft.Powerpoint",
    "com.apple.iWork.Pages",
    "com.apple.iWork.Numbers",
    "com.apple.iWork.Keynote",
    "com.apple.finder",
})

MULTI_PROJECT_BUNDLES = BROWSER_BUNDLES | IDE_BUNDLES | DOC_BUNDLES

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
    "financialjuice.com", "ft.com",
)
_EDHEC_DOMAINS = (
    "edhec.edu", "blackboard", "instructure.com", "ankiweb.net", "scholar.google",
    "overleaf.com", "coursera.org", "khanacademy.org",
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
    "hackerrank.com",
)
_DEV_AI_DOMAINS = (
    "claude.ai", "chatgpt.com", "openai.com", "gemini.google.com", "aistudio.google.com",
    "github.com", "stackoverflow.com", "docs.python.org", "developer.apple.com", "pypi.org",
)
_UTILITY_DOMAINS = (
    "accounts.google.com", "login.microsoftonline.com", "drive.google.com", "docs.google.com",
    "outlook.cloud.microsoft", "search.brave.com", "www.google.com", "google.com",
    "duckduckgo.com", "deepl.com", "excalidraw.com", "notion.so",
)

# Mots-clés sûrs (évalués localement en mémoire uniquement, jamais stockés bruts)
_PROJECT_TEXT_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("edhec", "EDHEC / Études", (
        "edhec", "econometrics", "econometrie", "économétrie", "linear regression", "time series",
        "regression theory", "exercise sheet", "financial analysis", "financial valuation",
        "valuation", "gianfrate", "climate finance", "finance for climate", "principles of finance",
        "portfolio construction", "blackboard", "panopto", "wacc", "capm", "dcf", "modigliani",
        "heteroskedasticity", "autocorrelation", "garch", "cointegration", "panel data",
        "midterm", "partiel", "anki", "revision", "révision",
    )),
    ("orchestrator", "Orchestrator", ("horacle orchestrator", "horacle_orchestrator", "comptes live", "suivi brave")),
    ("proplab", "PropFirm Lab", ("propfirm", "proplab", "prop firm", "ftmo", "nq_algovibes")),
    ("thanos", "Thanos", ("thanos", "algovibes", "backtest", "vectorbt", "sharpe", "omega")),
    ("hub", "Horacle Hub", ("horacle hub", "horacle-hub", "edge finder", "elsm", "models-macro")),
    ("research", "Research Platform", ("research platform", "research-platform", "arxiv", "central bank", "fomc")),
    ("capitalis", "Capitalis", ("capitalis", "ibkr", "socle", "10-k", "annual report", "roic", "ebitda")),
    ("apply", "Apply Tracker", ("apply tracker", "apply_tracker", "candidature", "internship", "cover letter")),
    ("track", "Track Record", ("track record", "horacle_track_record")),
    ("trading", "Trading / Marchés", ("tradingview", "metatrader", "mql5", "forexfactory", "xauusd", "eurusd")),
    ("vps", "VPS / MT5", ("tailscale", "honor", "ovhcloud", "windows 11", "bureau à distance")),
)

_TITLE_PREFIX_MAP: dict[str, str] = {
    "orchestrator": "orchestrator",
    "propfirm": "proplab",
    "thanos": "thanos",
    "edhec": "edhec",
    "hub": "hub",
    "macro": "hub",
    "research": "research",
    "capitalis": "capitalis",
    "apply": "apply",
    "track": "track",
    "vps": "vps",
    "trading": "trading",
    "perso": "perso",
    "mac": "perso",
    "ui": "orchestrator",
    "horacle": "orchestrator",
}


def classify_text_project(text: str) -> tuple[str, str] | None:
    """Classe un texte (titre de page, sujet de conversation, nom de document) vers `(project, safe_label)`."""
    low = (text or "").strip().lower()
    if not low:
        return None
    for pid, safe_lbl, kws in _PROJECT_TEXT_RULES:
        if any(k in low for k in kws):
            return pid, safe_lbl
    return None


def _slug_to_project(slug: str) -> str:
    s = slug.lower()
    if "horacle-orchestrator" in s or "horacle_orchestrator" in s or "horacle%20orchestrator" in s:
        return "orchestrator"
    if "horacle-hub" in s or "horacle_hub" in s or "horacle%20hub" in s or "models-macro" in s:
        return "hub"
    if "propfirm" in s:
        return "proplab"
    if "research-platform" in s or "research_platform" in s or "research%20platform" in s:
        return "research"
    if "thanos" in s:
        return "thanos"
    if "horacle-ecosystem" in s or "horacle_ecosystem" in s:
        return "os"
    if "capitalis" in s:
        return "capitalis"
    if "apply" in s:
        return "apply"
    if "track-record" in s or "horacle-track" in s or "track%20record" in s:
        return "track"
    if "edhec" in s or "econometrics" in s or "valuation" in s:
        return "edhec"
    if "polymarket" in s or "halff" in s or "money-mission" in s:
        return "research"
    return "perso"


def _parse_iso_ts(val: str | None) -> float | None:
    if not val or not isinstance(val, str):
        return None
    s = val.strip()
    if not s:
        return None
    # SQLite datetime format 'YYYY-MM-DD HH:MM:SS.fff+00:00' -> ISO
    if len(s) >= 19 and s[10] == " ":
        s = s[:10] + "T" + s[11:]
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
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
    low = txt.lower()
    if low.startswith((
        "linked sessions now", "you are operating in a git worktree",
        "task :", "task (", "the note below", "read ",
    )) or "toolu_" in low or "/private/tmp/" in low:
        return ""
    return txt[:88] + ("…" if len(txt) > 88 else "")


def _cluster_timestamps(
    ts_list: list[float],
    gap_s: float = 600.0,
    pad_before: float = 180.0,
    pad_after: float = 180.0,
) -> list[tuple[float, float]]:
    """Regroupe des horodatages proches en salves d'activité serrées (évite les plages de 6 h vides)."""
    if not ts_list:
        return []
    ordered = sorted(ts_list)
    bursts: list[list[float]] = [[ordered[0], ordered[0]]]
    for t in ordered[1:]:
        if t - bursts[-1][1] <= gap_s:
            bursts[-1][1] = t
        else:
            bursts.append([t, t])
    return [(b[0] - pad_before, b[1] + pad_after) for b in bursts]


_CLAUDE_FILE_CACHE: dict[str, tuple[float, int, tuple[list[tuple[float, float]], str] | None]] = {}


def _claude_file_bursts(f: Path, mtime: float, size: int) -> tuple[list[tuple[float, float]], str] | None:
    """Extrait les salves actives (`[(début, fin), ...]`) et le 1er sujet d'une session Claude JSONL."""
    key = str(f)
    hit = _CLAUDE_FILE_CACHE.get(key)
    if hit and hit[0] == mtime and hit[1] == size:
        return hit[2]

    timestamps: list[float] = []
    topic = ""
    try:
        with f.open("r", encoding="utf-8", errors="ignore") as fh:
            for i, ln in enumerate(fh):
                if i > 12000:
                    break
                if not ln.strip():
                    continue
                if not topic or '"timestamp"' in ln:
                    try:
                        obj = json.loads(ln)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    ts = _parse_iso_ts(obj.get("timestamp"))
                    if ts is not None and obj.get("type") in ("user", "assistant"):
                        timestamps.append(ts)
                    if not topic and obj.get("type") == "user":
                        msg = obj.get("message")
                        content = msg.get("content") if isinstance(msg, dict) else msg
                        topic = _clean_prompt(content)
    except OSError:
        return None

    bursts = _cluster_timestamps(timestamps, gap_s=600.0, pad_before=180.0, pad_after=180.0)
    res = (bursts, topic) if bursts else None
    _CLAUDE_FILE_CACHE[key] = (mtime, size, res)
    return res


def claude_sessions(
    days: int = 30,
    root: Path | None = None,
    desktop_sessions_dir: Path | None = None,
) -> dict:
    """Lit les sessions Claude Code (`~/.claude/projects/*/*.jsonl` + `claude-code-sessions`) par salves actives."""
    root = root or CLAUDE_PROJECTS_DIR
    desktop_sessions_dir = desktop_sessions_dir or CLAUDE_DESKTOP_SESSIONS_DIR
    cutoff = time.time() - days * 86400
    intervals: list[tuple[float, float, str, str]] = []
    topics_by_project: dict[str, list[str]] = {}
    seen_topics: dict[str, set[str]] = {}

    if root.is_dir():
        try:
            proj_dirs = [d for d in root.iterdir() if d.is_dir()]
        except OSError:
            proj_dirs = []

        for pdir in proj_dirs:
            pid_dir = _slug_to_project(pdir.name)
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
                parsed = _claude_file_bursts(f, mtime, size)
                if parsed is None:
                    continue
                bursts, topic = parsed
                kw = classify_text_project(topic)
                pid = kw[0] if (kw and pid_dir in ("perso", "orchestrator") and kw[0] != pid_dir) else pid_dir
                label = f"Claude : {topic}" if topic else "Session Claude Code"
                for b_start, b_end in bursts:
                    if b_end >= cutoff:
                        intervals.append((b_start, b_end, pid, label))
                if topic:
                    st_ = seen_topics.setdefault(pid, set())
                    if topic not in st_ and len(st_) < 4:
                        st_.add(topic)
                        topics_by_project.setdefault(pid, []).append(f"Session Claude : {topic}")

    if desktop_sessions_dir.is_dir():
        try:
            json_files = sorted(
                desktop_sessions_dir.rglob("local_*.json"),
                key=lambda x: x.stat().st_mtime,
                reverse=True,
            )[:25]
        except OSError:
            json_files = []
        for jf in json_files:
            try:
                st = jf.stat()
                if st.st_mtime < cutoff:
                    continue
                obj = json.loads(jf.read_text(encoding="utf-8", errors="ignore"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(obj, dict):
                continue
            cwd = str(obj.get("cwd") or obj.get("originCwd") or "")
            title = str(obj.get("title") or "").strip()
            pid = _slug_to_project(cwd) if cwd else "perso"
            kw = classify_text_project(title)
            if kw and pid == "perso":
                pid = kw[0]
            ts_ms = obj.get("lastFocusedAt") or obj.get("lastActivityAt")
            if isinstance(ts_ms, (int, float)) and ts_ms > 1e11:
                ts = float(ts_ms) / 1000.0
                if ts >= cutoff:
                    lbl = f"Claude Code : {title[:60]}" if title else "Session Claude Code"
                    intervals.append((ts - 180.0, ts + 240.0, pid, lbl))

    intervals.sort(key=lambda x: x[0])
    return {"intervals": intervals, "topics_by_project": topics_by_project}


_AG_TRANSCRIPT_CACHE: dict[str, tuple[float, int, tuple[list[tuple[float, float]], str]]] = {}


def _antigravity_transcript_bursts(tfile: Path) -> tuple[list[tuple[float, float]], str]:
    try:
        st = tfile.stat()
    except OSError:
        return [], ""
    key = str(tfile)
    hit = _AG_TRANSCRIPT_CACHE.get(key)
    if hit and hit[0] == st.st_mtime and hit[1] == st.st_size:
        return hit[2]

    ts_list: list[float] = []
    first_req = ""
    try:
        with tfile.open("r", encoding="utf-8", errors="ignore") as fh:
            for i, ln in enumerate(fh):
                if i > 8000:
                    break
                if not ln.strip():
                    continue
                try:
                    obj = json.loads(ln)
                except json.JSONDecodeError:
                    continue
                if not isinstance(obj, dict):
                    continue
                if obj.get("type") in ("USER_INPUT", "PLANNER_RESPONSE"):
                    ts = _parse_iso_ts(obj.get("created_at"))
                    if ts is not None:
                        ts_list.append(ts)
                if not first_req and obj.get("type") == "USER_INPUT":
                    first_req = _clean_prompt(obj.get("content"))
    except OSError:
        pass
    bursts = _cluster_timestamps(ts_list, gap_s=480.0, pad_before=120.0, pad_after=240.0)
    res = (bursts, first_req)
    _AG_TRANSCRIPT_CACHE[key] = (st.st_mtime, st.st_size, res)
    return res


def antigravity_context(
    days: int = 30,
    db_path: Path | None = None,
    brain_dir: Path | None = None,
) -> dict:
    """Lit les sessions et salves de tours Antigravity en lecture seule."""
    db_path = db_path or ANTIGRAVITY_DB
    brain_dir = brain_dir or ANTIGRAVITY_BRAIN_DIR
    cutoff = time.time() - days * 86400
    intervals: list[tuple[float, float, str, str]] = []
    topics_by_project: dict[str, list[str]] = {}
    seen_topics: dict[str, set[str]] = {}

    rows: list[tuple] = []
    if db_path.is_file():
        rows = _copy_and_query_sqlite(
            db_path,
            """SELECT conversation_id, title, workspace_uris, last_modified_time, last_user_input_time
               FROM conversation_summaries
               ORDER BY last_modified_time DESC
               LIMIT 120""",
            sidecars=("-wal", "-shm"),
        )

    seen_cids: set[str] = set()
    for cid, title, ws_uris, mod_s, uin_s in rows:
        cid_s = str(cid or "")
        if not cid_s:
            continue
        seen_cids.add(cid_s)
        mod_ts = _parse_iso_ts(str(mod_s or ""))
        uin_ts = _parse_iso_ts(str(uin_s or ""))
        max_ts = max(t for t in (mod_ts, uin_ts) if t is not None) if (mod_ts or uin_ts) else 0.0
        if max_ts < cutoff:
            continue

        title_s = str(title or "").strip()
        ws_s = str(ws_uris or "")
        pid_ws = _slug_to_project(ws_s) if ws_s else "perso"
        bursts: list[tuple[float, float]] = []
        first_req = ""
        tfile = brain_dir / cid_s / ".system_generated" / "logs" / "transcript.jsonl"
        if tfile.is_file():
            bursts, first_req = _antigravity_transcript_bursts(tfile)

        m_pref = re.match(r"^\[([^\]]+)\]", title_s)
        pref_pid = _TITLE_PREFIX_MAP.get(m_pref.group(1).strip().lower()) if m_pref else None
        kw = classify_text_project(f"{title_s} {first_req}")
        if pref_pid:
            pid = pref_pid
        elif pid_ws in ("perso", ""):
            pid = kw[0] if kw else "perso"
        elif kw and kw[0] == "edhec":
            pid = "edhec"
        else:
            pid = pid_ws

        if not bursts:
            pts = [t for t in (uin_ts, mod_ts) if t is not None and t >= cutoff]
            bursts = _cluster_timestamps(pts, gap_s=480.0, pad_before=180.0, pad_after=240.0)

        label = f"Antigravity : {title_s[:64]}" if title_s else f"Antigravity ({pid})"
        for b_start, b_end in bursts:
            if b_end >= cutoff:
                intervals.append((b_start, b_end, pid, label))

        if title_s:
            st_ = seen_topics.setdefault(pid, set())
            if title_s not in st_ and len(st_) < 5:
                st_.add(title_s)
                topics_by_project.setdefault(pid, []).append(title_s)

    # Complète avec les transcripts récents absents de conversation_summaries.db (ex. tests)
    if brain_dir.is_dir():
        try:
            for tfile in brain_dir.glob("*/.system_generated/logs/transcript.jsonl"):
                cid_s = tfile.parts[-4]
                if cid_s in seen_cids or tfile.stat().st_mtime < cutoff:
                    continue
                bursts, first_req = _antigravity_transcript_bursts(tfile)
                kw = classify_text_project(first_req)
                if not kw or not bursts:
                    continue
                pid, safe_lbl = kw
                for b_start, b_end in bursts:
                    intervals.append((b_start, b_end, pid, f"Antigravity : {safe_lbl}"))
        except OSError:
            pass

    intervals.sort(key=lambda x: x[0])
    return {"intervals": intervals, "topics_by_project": topics_by_project}


_SPOTLIGHT_CACHE: tuple[float, dict] | None = None
SPOTLIGHT_ENABLED = True


def classify_doc_path(path_str: str) -> tuple[str, str] | None:
    """Classe un chemin de document local vers `(project, label_sûr)` (n'expose que pour les dossiers pro/études)."""
    p = Path(path_str)
    low = path_str.lower()
    if "/documents/edhec/" in low or "/edhec/" in low:
        parts = p.parts
        subj = next((parts[i + 1] for i, x in enumerate(parts) if x.lower() == "edhec" and i + 1 < len(parts)), "EDHEC")
        return "edhec", f"EDHEC · {subj} ({p.name[:42]})"
    kw = classify_text_project(path_str)
    if kw:
        return kw[0], f"{kw[1]} · {p.name[:42]}"
    return None


def spotlight_docs_context(days: int = 7) -> dict:
    """Lit les documents PDF/Office ouverts récemment via Spotlight (`mdfind`), mis en cache 120 s."""
    global _SPOTLIGHT_CACHE
    if not SPOTLIGHT_ENABLED:
        return {"docs": [], "topics_by_project": {}}
    now = time.time()
    if _SPOTLIGHT_CACHE and (now - _SPOTLIGHT_CACHE[0]) < 120.0:
        return _SPOTLIGHT_CACHE[1]

    docs: list[tuple[float, str, str]] = []
    topics_by_project: dict[str, list[str]] = {}
    seen: dict[str, set[str]] = {}
    exts = {".pdf", ".pptx", ".ppt", ".docx", ".doc", ".xlsx", ".pages", ".numbers", ".key", ".epub"}
    try:
        r = subprocess.run(
            ["mdfind", f"kMDItemLastUsedDate >= $time.today(-{max(1, min(days, 14))})"],
            capture_output=True,
            text=True,
            timeout=1.5,
        )
        if r.returncode == 0:
            for ln in (r.stdout or "").splitlines():
                p = Path(ln.strip())
                if p.suffix.lower() not in exts:
                    continue
                res = classify_doc_path(str(p))
                if not res:
                    continue
                pid, safe_lbl = res
                try:
                    mtime = p.stat().st_mtime
                except OSError:
                    mtime = now
                docs.append((mtime, pid, safe_lbl))
                st = seen.setdefault(pid, set())
                if safe_lbl not in st and len(st) < 5:
                    st.add(safe_lbl)
                    topics_by_project.setdefault(pid, []).append(safe_lbl)
    except (OSError, subprocess.TimeoutExpired):
        pass

    out = {"docs": docs, "topics_by_project": topics_by_project}
    _SPOTLIGHT_CACHE = (now, out)
    return out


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


def classify_url_safe(url: str, title: str = "") -> tuple[str, str, str]:
    """Classe une URL (et son titre en mémoire) sans JAMAIS stocker ni exposer d'URL brute ni de titre."""
    try:
        u = urlparse(url or "")
    except ValueError:
        return "waste", "WASTE", "Navigation distraction"

    scheme = (u.scheme or "").lower()
    if scheme == "file":
        kw = classify_text_project(f"{u.path} {title}")
        if kw:
            return kw[0], "VALUE", f"Document · {kw[1]}"
        return "dev_ai", "VALUE", "Document local"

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
        kw = classify_text_project(title)
        if kw:
            return kw[0], "VALUE", kw[1]
        return "dev_ai", "VALUE", "Docs / GitHub"

    if any(d in host for d in _EDHEC_DOMAINS):
        return "edhec", "VALUE", "EDHEC / Études"
    if any(d in host for d in _TRADING_DOMAINS):
        return "trading", "VALUE", "Trading / Marchés"
    if any(d in host for d in _RESEARCH_DOMAINS):
        return "research", "VALUE", "Recherche / Macro"
    if any(d in host for d in _CAPITALIS_DOMAINS):
        return "capitalis", "VALUE", "Analyse Actions"
    if any(d in host for d in _APPLY_DOMAINS):
        return "apply", "VALUE", "Candidatures / Stages"

    # Le titre de page (évalué localement sans fuite) permet de classer un cours YouTube, PDF Drive ou chat IA
    kw = classify_text_project(title)
    if kw:
        return kw[0], "VALUE", kw[1]

    if any(d in host for d in _DEV_AI_DOMAINS):
        return "dev_ai", "VALUE", "Docs / IA"
    if any(d in host for d in _UTILITY_DOMAINS):
        return "dev_ai", "VALUE", "Outils / Recherche"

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
    raw_rows: list[tuple],
    visits: list[tuple[float, str, str, str]],
    topics_by_project: dict[str, list[str]],
    seen_labels: dict[str, set[str]],
) -> None:
    for row in raw_rows:
        ts = row[0] if len(row) > 0 else None
        url = row[1] if len(row) > 1 else ""
        title = row[2] if len(row) > 2 else ""
        if not ts or ts <= 0 or not url:
            continue
        url_s = str(url)
        try:
            scheme = (urlparse(url_s).scheme or "").lower()
        except ValueError:
            scheme = ""
        if scheme in _IGNORED_URL_SCHEMES:
            continue
        pid, kind, safe_lbl = classify_url_safe(url_s, str(title or ""))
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
        """SELECT v.visit_date / 1000000.0 AS ts, p.url, COALESCE(p.title, '')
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
            """SELECT (v.visit_time / 1000000.0) - ? AS ts, u.url, COALESCE(u.title, '')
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
    """Assemble le contexte multi-sources (Git + Antigravity + Claude + Navigateurs + Docs Spotlight)."""
    zen = zen_context(days=days)
    brave = brave_context(days=days)
    return {
        "git": git_context(commits),
        "claude": claude_sessions(days=days),
        "antigravity": antigravity_context(days=days),
        "spotlight": spotlight_docs_context(days=min(days, 14)),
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


def _match_best_interval(
    start_ts: float,
    end_ts: float,
    intervals: list[tuple[float, float, str, str]],
) -> tuple[str, str] | None:
    mid = 0.5 * (start_ts + end_ts)
    best: tuple[float, str, str] | None = None
    for c_start, c_end, pid, label in intervals:
        if c_end >= start_ts and c_start <= end_ts:
            dist = abs(mid - 0.5 * (c_start + c_end))
            cand = (dist, pid, label)
            if best is None or cand < best:
                best = cand
    if best is None:
        return None
    return best[1], best[2]


def attribute_segment(
    bundle_id: str,
    window_title: str,
    start_ts: float,
    end_ts: float,
    ctx: dict,
) -> tuple[str, str, str] | None:
    """Attribue un segment d'app multi-projets (IDE, Claude, Navigateur, Docs) au vrai projet."""
    bid = (bundle_id or "").strip()
    if bid not in MULTI_PROJECT_BUNDLES:
        return None

    git_wins = (ctx.get("git") or {}).get("windows") or []
    cl_ints = (ctx.get("claude") or {}).get("intervals") or []
    ag_ints = (ctx.get("antigravity") or {}).get("intervals") or []
    sp_docs = (ctx.get("spotlight") or {}).get("docs") or []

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
            biz_counts: Counter[tuple[str, str, str]] = Counter()
            for _, pid, kind, lbl in visits[lo:hi]:
                counts[(pid, kind, lbl)] += 1
                if kind == "VALUE" and pid != "dev_ai":
                    biz_counts[(pid, kind, lbl)] += 1
            # Privilégie un projet métier réel (ex. EDHEC) face aux redirections auth/outils ou brèves distractions
            if biz_counts:
                (biz_pid, biz_kind, biz_lbl), biz_n = biz_counts.most_common(1)[0]
                waste_n = sum(n for (p, k, _), n in counts.items() if k == "WASTE")
                if biz_n * 2 >= waste_n:
                    return biz_pid, biz_kind, biz_lbl

            (dom_pid, dom_kind, dom_lbl), _ = counts.most_common(1)[0]
            if dom_pid == "dev_ai":
                a = _match_best_interval(start_ts, end_ts, ag_ints)
                if a:
                    return a[0], "VALUE", f"IA/Outils ({a[1]})"
                c = _match_best_interval(start_ts, end_ts, cl_ints)
                if c:
                    return c[0], "VALUE", f"IA/Outils ({c[1]})"
                g = _match_git_window(start_ts, end_ts, git_wins)
                if g:
                    return g[0], "VALUE", f"Docs/IA ({g[1]})"
                # Retourne None si aucune ancre immédiate : le lissage temporel tranchera selon la session voisine
                return None
            return dom_pid, dom_kind, dom_lbl

        # Lecture prolongée sans clic (PDF, Blackboard, doc) : maintient les lectures (25 min) ou apps locales (5 min)
        idx = bisect.bisect_right(vts, start_ts) - 1
        if idx >= 0:
            v_ts, pid, kind, lbl = visits[idx]
            age_s = start_ts - v_ts
            max_dwell = 300.0 if "(:" in lbl else 1500.0
            if age_s <= max_dwell and kind == "VALUE" and pid not in ("dev_ai", "waste"):
                return pid, kind, f"{lbl} (lecture)"
        return None

    if bid == "com.anthropic.claudefordesktop":
        c = _match_best_interval(start_ts, end_ts, cl_ints)
        if c:
            return c[0], "VALUE", c[1]
        # Pas de fallback Git aveugle : si l'utilisateur discute dans Claude Chat, le lissage contextuel tranchera
        return None

    if bid == "com.google.antigravity":
        a = _match_best_interval(start_ts, end_ts, ag_ints)
        if a:
            return a[0], "VALUE", a[1]
        g = _match_git_window(start_ts, end_ts, git_wins, prefer_agent="gemini")
        if g:
            return g[0], "VALUE", g[1]
        c = _match_best_interval(start_ts, end_ts, cl_ints)
        if c:
            return c[0], "VALUE", c[1]
        return None

    if bid in DOC_BUNDLES:
        if bid == "com.apple.finder":
            return None
        # Cherche un document Spotlight utilisé dans la même journée / fenêtre
        best_doc: tuple[float, str, str] | None = None
        for mtime, pid, lbl in sp_docs:
            dist = abs(start_ts - mtime)
            if dist <= 6 * 3600:
                cand = (dist, pid, lbl)
                if best_doc is None or cand < best_doc:
                    best_doc = cand
        if best_doc:
            return best_doc[1], "VALUE", best_doc[2]
        return None

    # Terminal / VSCode / Cursor / Windsurf
    g = _match_git_window(start_ts, end_ts, git_wins)
    if g:
        return g[0], "VALUE", g[1]
    c = _match_best_interval(start_ts, end_ts, cl_ints)
    if c:
        return c[0], "VALUE", c[1]
    a = _match_best_interval(start_ts, end_ts, ag_ints)
    if a:
        return a[0], "VALUE", a[1]
    return None
