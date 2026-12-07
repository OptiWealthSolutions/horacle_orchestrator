"""Suivi continu d'activité Mac, absences hors-Mac, Temps d'écran (Mac + iPhone) et corrélation Temps × Résultats.

- Capteur Mac : lit l'app au premier plan + le titre de fenêtre (`System Events`, sans permission spéciale
  ou via Accessibilité si activé) et le temps d'inactivité (`ioreg HIDIdleTime`).
- Détection d'absence (`Idle Return`) : quand tu reviens après >= 10 min d'absence, crée un créneau
  à qualifier (pré-rempli par `calendar_events` de Horacle OS si un cours/évènement coïncide).
- Corrélation Temps × Résultats : croise le temps par projet avec les commits/PRs GitHub, runs Thanos,
  analyses macro, jobs VPS, tâches terminées et révisions Anki/EDHEC (tout en lecture seule).
"""

from __future__ import annotations

import json
import logging
import math
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import context_engine, github_tracker, screentime, store
from . import httpclient as httpx
from .registry import Registry

log = logging.getLogger("orchestrator.activity")

HORACLE_OS_DB = Path("~/Library/Application Support/Horacle OS/horacle.db").expanduser()
THANOS_ROOT = Path("/Users/leolombardini/Projets/Thanos")

IDLE_LIMIT_S = 300        # >= 5 min sans entrée clavier/souris -> inactif
GAP_MIN_S = 600           # >= 10 min entre deux échantillons actifs -> absence à qualifier
GAP_NOTIFY_S = 900        # notification discrète macOS si absence >= 15 min
GAP_MAX_S = 16 * 3600     # au-delà de 16 h (nuit/week-end) -> pas de popup d'absence
DEEP_WORK_MIN_S = 45 * 60 # >= 45 min continues sur un projet VALUE -> Deep Work
SCREENTIME_SYNC_EVERY_S = 900  # sync knowledgeC.db toutes les 15 min

LOCK_BUNDLES = frozenset({
    "com.apple.loginwindow",
    "com.apple.ScreenSaver.Engine",
    "com.apple.SecurityAgent",
})

PROJECTS: list[dict[str, str]] = [
    {"id": "thanos", "name": "Thanos", "kind": "VALUE"},
    {"id": "proplab", "name": "PropFirm Lab", "kind": "VALUE"},
    {"id": "hub", "name": "Horacle Hub", "kind": "VALUE"},
    {"id": "research", "name": "Research Platform", "kind": "VALUE"},
    {"id": "orchestrator", "name": "Orchestrator", "kind": "VALUE"},
    {"id": "os", "name": "Horacle OS", "kind": "VALUE"},
    {"id": "track", "name": "Track Record", "kind": "VALUE"},
    {"id": "capitalis", "name": "Capitalis", "kind": "VALUE"},
    {"id": "apply", "name": "Apply Tracker", "kind": "VALUE"},
    {"id": "vps", "name": "VPS / MT5", "kind": "VALUE"},
    {"id": "trading", "name": "Trading / Desk", "kind": "VALUE"},
    {"id": "edhec", "name": "EDHEC / Études", "kind": "VALUE"},
    {"id": "perso", "name": "Admin / Perso", "kind": "VALUE"},
    {"id": "waste", "name": "Waste / Distraction", "kind": "WASTE"},
    {"id": "neutral", "name": "Pause / Neutre", "kind": "NEUTRAL"},
    {"id": "unclassified", "name": "Non classé", "kind": "VALUE"},
]
PROJECT_MAP = {p["id"]: p for p in PROJECTS}

# (priority, match_type, bundle_id, pattern, project, kind)
DEFAULT_RULES: list[tuple[int, str, str, str, str, str]] = [
    # Projets détectés via titre de fenêtre / onglet navigateur / workspace IDE
    (10, "title_contains", "", "thanos", "thanos", "VALUE"),
    (10, "title_contains", "", "127.0.0.1:8050", "thanos", "VALUE"),
    (10, "title_contains", "", "localhost:8050", "thanos", "VALUE"),
    (12, "title_contains", "", "propfirm", "proplab", "VALUE"),
    (12, "title_contains", "", "proplab", "proplab", "VALUE"),
    (12, "title_contains", "", "127.0.0.1:8830", "proplab", "VALUE"),
    (12, "title_contains", "", "localhost:8830", "proplab", "VALUE"),
    (14, "title_contains", "", "horacle hub", "hub", "VALUE"),
    (14, "title_contains", "", "horacle-hub", "hub", "VALUE"),
    (14, "title_contains", "", "127.0.0.1:8000", "hub", "VALUE"),
    (14, "title_contains", "", "localhost:8000", "hub", "VALUE"),
    (16, "title_contains", "", "research platform", "research", "VALUE"),
    (16, "title_contains", "", "research-platform", "research", "VALUE"),
    (16, "title_contains", "", "127.0.0.1:3001", "research", "VALUE"),
    (16, "title_contains", "", "localhost:3001", "research", "VALUE"),
    (16, "title_contains", "", "arxiv", "research", "VALUE"),
    (18, "title_contains", "", "horacle orchestrator", "orchestrator", "VALUE"),
    (18, "title_contains", "", "horacle_orchestrator", "orchestrator", "VALUE"),
    (18, "title_contains", "", "127.0.0.1:8700", "orchestrator", "VALUE"),
    (18, "title_contains", "", "localhost:8700", "orchestrator", "VALUE"),
    (20, "title_contains", "", "horacle_ecosystem", "os", "VALUE"),
    (20, "title_contains", "", "horacle os", "os", "VALUE"),
    (22, "title_contains", "", "track record", "track", "VALUE"),
    (22, "title_contains", "", "horacle_track_record", "track", "VALUE"),
    (22, "title_contains", "", "127.0.0.1:8840", "track", "VALUE"),
    (22, "title_contains", "", "localhost:8840", "track", "VALUE"),
    (24, "title_contains", "", "capitalis", "capitalis", "VALUE"),
    (24, "title_contains", "", "127.0.0.1:8003", "capitalis", "VALUE"),
    (24, "title_contains", "", "127.0.0.1:3002", "capitalis", "VALUE"),
    (26, "title_contains", "", "apply tracker", "apply", "VALUE"),
    (26, "title_contains", "", "apply_tracker", "apply", "VALUE"),
    (26, "title_contains", "", "127.0.0.1:8002", "apply", "VALUE"),
    (26, "title_contains", "", "linkedin", "apply", "VALUE"),
    (26, "title_contains", "", "welcome to the jungle", "apply", "VALUE"),
    (28, "title_contains", "", "edhec", "edhec", "VALUE"),
    (28, "title_contains", "", "blackboard", "edhec", "VALUE"),
    (28, "title_contains", "", "principles of finance", "edhec", "VALUE"),
    (28, "title_contains", "", "portfolio construction", "edhec", "VALUE"),
    (28, "title_contains", "", "anki", "edhec", "VALUE"),
    (30, "title_contains", "", "tradingview", "trading", "VALUE"),
    (30, "title_contains", "", "metatrader", "trading", "VALUE"),
    (30, "title_contains", "", "ftmo", "trading", "VALUE"),
    (30, "title_contains", "", "forexfactory", "trading", "VALUE"),
    (30, "title_contains", "", "bloomberg", "trading", "VALUE"),
    (30, "title_contains", "", "reuters", "trading", "VALUE"),
    (32, "title_contains", "", "youtube", "waste", "WASTE"),
    (32, "title_contains", "", "instagram", "waste", "WASTE"),
    (32, "title_contains", "", "tiktok", "waste", "WASTE"),
    (32, "title_contains", "", "reddit", "waste", "WASTE"),
    (32, "title_contains", "", "netflix", "waste", "WASTE"),
    (32, "title_contains", "", "twitch", "waste", "WASTE"),
    (32, "title_contains", "", "twitter", "waste", "WASTE"),
    (32, "title_contains", "", "x.com", "waste", "WASTE"),
    # Bundle IDs natifs Mac & iPhone
    (50, "bundle_id", "com.microsoft.rdc.macos", "", "vps", "VALUE"),
    (50, "bundle_id", "io.horacle.ecosystem", "", "os", "VALUE"),
    (50, "bundle_id", "net.ankiweb.dtop", "", "edhec", "VALUE"),
    (50, "bundle_id", "com.ankiapp.AnkiApp", "", "edhec", "VALUE"),
    (50, "bundle_id", "com.ichi2.anki", "", "edhec", "VALUE"),
    (50, "bundle_id", "com.tradingview.tradingviewapp", "", "trading", "VALUE"),
    (50, "bundle_id", "net.metaquotes.MetaTrader5", "", "trading", "VALUE"),
    (55, "bundle_id", "com.burbn.instagram", "", "waste", "WASTE"),
    (55, "bundle_id", "com.zhiliaoapp.musically", "", "waste", "WASTE"),
    (55, "bundle_id", "com.google.ios.youtube", "", "waste", "WASTE"),
    (55, "bundle_id", "com.atebits.Tweetie2", "", "waste", "WASTE"),
    (55, "bundle_id", "com.reddit.Reddit", "", "waste", "WASTE"),
    (55, "bundle_id", "com.netflix.Netflix", "", "waste", "WASTE"),
    (55, "bundle_id", "com.toyopagroup.picaboo", "", "waste", "WASTE"),
    (55, "bundle_id", "tv.twitch", "", "waste", "WASTE"),
    (60, "bundle_id", "com.spotify.client", "", "neutral", "NEUTRAL"),
    (60, "bundle_id", "net.whatsapp.WhatsApp", "", "neutral", "NEUTRAL"),
    (60, "bundle_id", "com.apple.MobileSMS", "", "neutral", "NEUTRAL"),
    (60, "bundle_id", "com.apple.mobilephone", "", "neutral", "NEUTRAL"),
    (60, "bundle_id", "com.apple.finder", "", "perso", "NEUTRAL"),
    (70, "bundle_id", "com.apple.Notes", "", "edhec", "VALUE"),
    (70, "bundle_id", "com.apple.mobilenotes", "", "edhec", "VALUE"),
    (70, "bundle_id", "com.apple.Preview", "", "edhec", "VALUE"),
    (70, "bundle_id", "com.apple.iBooks", "", "edhec", "VALUE"),
    (70, "bundle_id", "com.amazon.Lassen", "", "edhec", "VALUE"),
    (75, "bundle_id", "com.anthropic.claude", "", "research", "VALUE"),
    (75, "bundle_id", "com.openai.chat", "", "research", "VALUE"),
]

_DEPRECATED_BUILTIN_BUNDLES = frozenset({
    "com.google.antigravity",
    "com.anthropic.claudefordesktop",
    "com.apple.Terminal",
})

_RULES_SEEDED = False
_LAST_ACTIVE_TS: float | None = None
_LAST_ST_SYNC_TS: float = 0.0
_LAST_ST_STATUS: dict | None = None
_ST_BG_SYNC = threading.Event()
_ST_FULL_BACKFILL_DONE = False
_OSASCRIPT_COOLDOWN_UNTIL: float = 0.0
_LAST_PROBE_META: dict = {"ok": False, "at": 0.0, "accessibility_ok": False, "app": "", "title": "", "error": ""}
ANKI_DESKTOP_ROOT = Path("~/Library/Application Support/Anki2").expanduser()


def project_meta(pid: str) -> dict[str, str]:
    return PROJECT_MAP.get(pid, {"id": pid, "name": pid, "kind": "VALUE"})


def ensure_default_rules(force: bool = False) -> None:
    global _RULES_SEEDED
    if _RULES_SEEDED and not force:
        return
    rules = store.activity_rules()
    for r in rules:
        if r.get("builtin") == 1 and r.get("match_type") == "bundle_id" and r.get("bundle_id") in _DEPRECATED_BUILTIN_BUNDLES:
            with store._LOCK, store._connect() as con:
                con.execute("DELETE FROM activity_rules WHERE id=? AND builtin=1", (r["id"],))
    existing = {(r["match_type"], r["bundle_id"], r["pattern"]) for r in store.activity_rules()}
    for prio, mtype, bid, pat, proj, kind in DEFAULT_RULES:
        if (mtype, bid, pat) not in existing:
            store.upsert_activity_rule(mtype, bid, pat, proj, kind=kind, priority=prio, builtin=1)
    _RULES_SEEDED = True


def _classify_detailed(
    bundle_id: str,
    app_name: str,
    window_title: str = "",
    rules: list[dict] | None = None,
) -> tuple[str, str, int | None, str]:
    """Retourne `(project, kind, rule_id, source_type)` pour préserver la priorité des règles utilisateur/titre."""
    if rules is None:
        ensure_default_rules()
        rules = store.activity_rules()
    bid = (bundle_id or "").strip()
    bid_l = bid.lower()
    app_l = (app_name or "").strip().lower()
    title_l = (window_title or "").strip().lower()

    for r in rules:
        mt = r["match_type"]
        rb = (r.get("bundle_id") or "").strip().lower()
        rp = (r.get("pattern") or "").strip().lower()
        matched = False
        if mt == "bundle_title":
            matched = bool(rb and bid_l == rb and rp and rp in title_l)
        elif mt == "title_contains":
            matched = bool(rp and (rp in title_l or rp in app_l))
        elif (mt == "bundle_id" and rb and bid_l == rb) or (mt == "app_name" and rp and rp in app_l):
            matched = True
        if matched:
            src_type = "user_rule" if not r.get("builtin") else ("title_rule" if mt in ("bundle_title", "title_contains") else "builtin_bundle")
            return r["project"], r["kind"], r["id"], src_type

    if bid in screentime.IOS_AND_MAC_BUNDLE_LABELS:
        _, proj, kind = screentime.IOS_AND_MAC_BUNDLE_LABELS[bid]
        return proj, kind, None, "default_label"
    return "unclassified", "VALUE", None, "none"


def classify_activity(
    bundle_id: str,
    app_name: str,
    window_title: str = "",
    rules: list[dict] | None = None,
) -> tuple[str, str, int | None]:
    """Retourne `(project, kind, rule_id)`. Les règles utilisateur priment toujours sur les règles intégrées."""
    proj, kind, rid, _ = _classify_detailed(bundle_id, app_name, window_title, rules=rules)
    return proj, kind, rid


def _idle_seconds() -> float:
    try:
        r = subprocess.run(["ioreg", "-c", "IOHIDSystem"], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return 0.0
    m = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', r.stdout or "")
    if not m:
        return 0.0
    return int(m.group(1)) / 1_000_000_000.0


def _probe_lsappinfo() -> tuple[bool, str, str, str]:
    """Lit l'app au premier plan via LaunchServices (`lsappinfo`) sans blocage AppleEvents/TCC."""
    try:
        front = subprocess.run(["lsappinfo", "front"], capture_output=True, text=True, timeout=2)
        asn = (front.stdout or "").strip()
        if front.returncode != 0 or not asn:
            return False, "", "", front.stderr.strip()
        info = subprocess.run(["lsappinfo", "info", "-only", "name,bundleid", asn], capture_output=True, text=True, timeout=2)
        out = info.stdout or ""
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, "", "", str(e)
    m_name = re.search(r'^"([^"]+)"', out)
    m_bid = re.search(r'bundleID="([^"]+)"', out)
    app_name = m_name.group(1).strip() if m_name else ""
    bundle_id = m_bid.group(1).strip() if m_bid else ""
    return bool(app_name or bundle_id), app_name, bundle_id, ""


def probe_mac_frontmost() -> dict:
    """Interroge macOS pour connaître l'app active, son bundle_id, le titre de fenêtre et l'inactivité."""
    global _OSASCRIPT_COOLDOWN_UNTIL
    idle_s = _idle_seconds()
    ok_ls, app_name, bundle_id, ls_err = _probe_lsappinfo()
    win_title = ""
    osa_err = ""

    now = time.time()
    if now >= _OSASCRIPT_COOLDOWN_UNTIL:
        script = (
            'tell application "System Events"\n'
            '  set frontApp to first application process whose frontmost is true\n'
            '  set appName to name of frontApp\n'
            '  set bid to ""\n'
            '  try\n'
            '    set bid to bundle identifier of frontApp\n'
            '  end try\n'
            '  set winTitle to ""\n'
            '  try\n'
            '    set winTitle to name of front window of frontApp\n'
            '  end try\n'
            '  return appName & "|" & bid & "|" & winTitle\n'
            "end tell"
        )
        try:
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=1.5)
            if r.returncode == 0:
                parts = (r.stdout or "").rstrip("\n").split("|", 2)
                while len(parts) < 3:
                    parts.append("")
                if parts[0].strip():
                    app_name = parts[0].strip()
                if parts[1].strip():
                    bundle_id = parts[1].strip()
                win_title = parts[2].strip()
            else:
                osa_err = (r.stderr or f"osascript {r.returncode}").strip().splitlines()[0][:180]
                _OSASCRIPT_COOLDOWN_UNTIL = now + 300
        except (OSError, subprocess.TimeoutExpired) as e:
            osa_err = str(e)
            _OSASCRIPT_COOLDOWN_UNTIL = now + 300

    if not ok_ls and not (app_name or bundle_id):
        return {"ok": False, "idle_s": idle_s, "error": ls_err or osa_err or "sonde Mac indisponible"}

    return {
        "ok": True,
        "idle_s": round(idle_s, 1),
        "app_name": app_name,
        "bundle_id": bundle_id,
        "window_title": win_title,
        "accessibility_ok": bool(win_title),
        "error": osa_err if not win_title else "",
    }


def _notify_macos(title: str, body: str) -> None:
    try:
        t = title.replace('"', '\\"')
        b = body.replace('"', '\\"')
        subprocess.Popen(
            ["osascript", "-e", f'display notification "{b}" with title "{t}"'],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass


def _horacle_os_read(day_from: str, day_to: str, db_path: Path | None = None) -> dict:
    """Lecture seule (`mode=ro`) de `horacle.db` : historique `app_usage`, tâches faites, Anki et agenda."""
    db_path = db_path or HORACLE_OS_DB
    if not db_path.exists():
        return {"ok": False, "error": f"base absente : {db_path}", "app_usage": [], "tasks": [], "anki_by_day": {}, "calendar": []}
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=3)
        con.row_factory = sqlite3.Row
    except (OSError, sqlite3.Error) as e:
        return {"ok": False, "error": str(e), "app_usage": [], "tasks": [], "anki_by_day": {}, "calendar": []}

    def _q(sql: str, *args) -> list[dict]:
        try:
            return [dict(r) for r in con.execute(sql, args).fetchall()]
        except sqlite3.OperationalError:
            return []

    with con:
        usage = _q(
            """SELECT day_key, slot, bundle_id, app_name, seconds FROM app_usage
               WHERE day_key BETWEEN ? AND ? ORDER BY day_key ASC, slot ASC""",
            day_from,
            day_to,
        )
        tasks = _q(
            """SELECT id, title, context, substr(completed_at, 1, 10) AS day
               FROM tasks WHERE status = 'DONE' AND substr(completed_at, 1, 10) BETWEEN ? AND ?""",
            day_from,
            day_to,
        )
        anki = _q(
            """SELECT day_key AS day, COUNT(*) AS n FROM anki_reviews
               WHERE day_key BETWEEN ? AND ? GROUP BY day_key""",
            day_from,
            day_to,
        )
        calendar = _q(
            """SELECT title, day_key, start_time, end_time, category
               FROM calendar_events WHERE day_key BETWEEN ? AND ? ORDER BY day_key ASC, start_time ASC""",
            day_from,
            day_to,
        )
    return {
        "ok": True,
        "app_usage": [u for u in usage if u["bundle_id"] not in LOCK_BUNDLES],
        "tasks": tasks,
        "anki_by_day": {a["day"]: int(a["n"]) for a in anki},
        "calendar": calendar,
    }


def _calendar_suggestion(start_ts: float, end_ts: float, db_path: Path | None = None) -> tuple[str, str]:
    day = datetime.fromtimestamp(start_ts).strftime("%Y-%m-%d")
    os_data = _horacle_os_read(day, day, db_path=db_path)
    s_hm = datetime.fromtimestamp(start_ts).strftime("%H:%M")
    e_hm = datetime.fromtimestamp(end_ts).strftime("%H:%M")
    for ev in os_data.get("calendar", []):
        st = str(ev.get("start_time") or "00:00")
        et = str(ev.get("end_time") or "23:59")
        if st <= e_hm and et >= s_hm:
            cat = str(ev.get("category") or "").lower()
            proj = "edhec" if ("edhec" in cat or not cat) else ("trading" if "trad" in cat else "perso")
            return proj, str(ev.get("title") or ev.get("category") or "Évènement agenda")
    return "", ""


def sample_once(reg: Registry | None = None, duration_s: int = 60, os_db_path: Path | None = None) -> dict:
    """Capture un échantillon Mac (60s), détecte les retours d'absence et synchronise Temps d'écran (15 min)."""
    global _LAST_ACTIVE_TS, _LAST_ST_SYNC_TS, _LAST_ST_STATUS, _LAST_PROBE_META
    ensure_default_rules()
    rules = store.activity_rules()
    now = time.time()

    probe = probe_mac_frontmost()
    _LAST_PROBE_META = {
        "ok": bool(probe.get("ok")),
        "at": now,
        "accessibility_ok": bool(probe.get("accessibility_ok")),
        "app": probe.get("app_name", ""),
        "title": probe.get("window_title", ""),
        "error": probe.get("error", ""),
    }

    if _LAST_ACTIVE_TS is None:
        _LAST_ACTIVE_TS = store.latest_activity_sample_ts("mac_live")

    if not probe.get("ok"):
        return {"ok": False, "active": False, "error": probe.get("error", "sonde Mac indisponible")}

    idle_s = float(probe.get("idle_s") or 0.0)
    bundle_id = probe.get("bundle_id", "")
    app_name = probe.get("app_name", "")
    window_title = probe.get("window_title", "")

    if idle_s >= IDLE_LIMIT_S or bundle_id in LOCK_BUNDLES or not (bundle_id or app_name):
        return {"ok": True, "active": False, "idle_s": idle_s, "bundle_id": bundle_id}

    gap_created = None
    if _LAST_ACTIVE_TS is not None:
        gap_s = now - _LAST_ACTIVE_TS
        if GAP_MIN_S <= gap_s <= GAP_MAX_S:
            gap_day = datetime.fromtimestamp(_LAST_ACTIVE_TS).strftime("%Y-%m-%d")
            sugg_proj, sugg_lbl = _calendar_suggestion(_LAST_ACTIVE_TS, now, db_path=os_db_path)
            gid = store.upsert_activity_gap(_LAST_ACTIVE_TS, now, gap_day, round(gap_s), sugg_proj, sugg_lbl)
            gap_created = {"id": gid, "duration_s": round(gap_s), "suggested_project": sugg_proj}
            if gap_s >= GAP_NOTIFY_S:
                mins = round(gap_s / 60)
                hint = f" · suggestion : {sugg_lbl}" if sugg_lbl else ""
                _notify_macos("Horacle · Retour d'absence", f"Absent {mins} min{hint}. À qualifier dans Perso.")

    project, kind, rule_id = classify_activity(bundle_id, app_name, window_title, rules=rules)
    day = datetime.fromtimestamp(now).strftime("%Y-%m-%d")
    store.add_activity_sample(
        ts=now,
        day=day,
        duration_s=duration_s,
        source="mac_live",
        device="Mac",
        bundle_id=bundle_id,
        app_name=app_name,
        window_title=window_title,
        project=project,
        kind=kind,
        rule_id=rule_id,
    )
    _LAST_ACTIVE_TS = now

    if now - _LAST_ST_SYNC_TS >= SCREENTIME_SYNC_EVERY_S:
        _LAST_ST_SYNC_TS = now
        _LAST_ST_STATUS = screentime.sync_to_store(
            days=14,
            classify_fn=lambda b, a, t: classify_activity(b, a, t, rules=rules),
        )
        store.prune_activity(90)

    return {
        "ok": True,
        "active": True,
        "project": project,
        "kind": kind,
        "app_name": app_name,
        "bundle_id": bundle_id,
        "gap_created": gap_created,
    }


def _map_task_project(ctx: str, title: str) -> str:
    s = f"{ctx} {title}".lower()
    if any(k in s for k in ("thanos", "backtest")):
        return "thanos"
    if any(k in s for k in ("prop", "ftmo", "mt5")):
        return "proplab"
    if any(k in s for k in ("edhec", "pof", "pc", "finance", "portfolio", "anki", "exam")):
        return "edhec"
    if any(k in s for k in ("trad", "macro", "desk")):
        return "trading"
    if any(k in s for k in ("apply", "stage", "cv", "candidature")):
        return "apply"
    if "hub" in s:
        return "hub"
    if "research" in s:
        return "research"
    if "horacle os" in s or "os" == ctx.strip().lower():
        return "os"
    return "perso"


def _anki_desktop_reviews(day_from: str, day_to: str, anki_root: Path | None = None) -> int:
    """Compte les révisions Anki Desktop (`revlog`) sur `[day_from, day_to]` en lecture seule."""
    root = anki_root or ANKI_DESKTOP_ROOT
    if not root.is_dir():
        return 0
    try:
        ms_from = int(datetime.strptime(day_from, "%Y-%m-%d").timestamp() * 1000)
        ms_to = int((datetime.strptime(day_to, "%Y-%m-%d") + timedelta(days=1)).timestamp() * 1000)
    except ValueError:
        return 0
    total = 0
    for col in root.glob("*/collection.anki2"):
        if not col.is_file():
            continue
        tmp_dir = None
        try:
            try:
                con = sqlite3.connect(f"file:{col}?mode=ro&immutable=1", uri=True, timeout=2)
            except sqlite3.Error:
                tmp_dir = Path(tempfile.mkdtemp(prefix="ho-anki-"))
                cp = tmp_dir / "collection.anki2"
                shutil.copy2(col, cp)
                con = sqlite3.connect(cp, timeout=2)
            with con:
                row = con.execute("SELECT COUNT(*) FROM revlog WHERE id >= ? AND id < ?", (ms_from, ms_to)).fetchone()
                total += int(row[0] or 0) if row else 0
            con.close()
        except (OSError, sqlite3.Error):
            continue
        finally:
            if tmp_dir is not None:
                shutil.rmtree(tmp_dir, ignore_errors=True)
    return total


def collect_outputs(
    reg: Registry,
    day_from: str,
    day_to: str,
    gh_data: dict,
    os_data: dict,
    thanos_root: Path | None = None,
    anki_root: Path | None = None,
) -> dict[str, list[dict]]:
    """Agrège les résultats concrets par projet sur `[day_from, day_to]` (lecture seule, aucun chiffre inventé)."""
    thanos_root = thanos_root or THANOS_ROOT
    out: dict[str, list[dict]] = {}

    def _add(pid: str, kind: str, label: str, count: int) -> None:
        if count <= 0:
            return
        out.setdefault(pid, []).append({"kind": kind, "label": label, "count": count})

    # 1. GitHub / Git (déjà filtré sur la fenêtre dans gh_data si period < 30j)
    for pid, pinfo in (gh_data.get("by_project") or {}).items():
        if pinfo.get("commits"):
            _add(pid, "git", f"{pinfo['commits']} commit{'s' if pinfo['commits'] > 1 else ''}", pinfo["commits"])
        if pinfo.get("prs_merged"):
            _add(pid, "pr", f"{pinfo['prs_merged']} PR fusionnée{'s' if pinfo['prs_merged'] > 1 else ''}", pinfo["prs_merged"])

    # 2. Thanos : runs du ledger + hypothèses mises à jour
    ledger = thanos_root / "runs/ledger.jsonl"
    runs_n = 0
    if ledger.exists():
        try:
            for line in ledger.read_text(encoding="utf-8", errors="ignore").splitlines():
                if not line.strip():
                    continue
                try:
                    d = json.loads(line)
                except json.JSONDecodeError:
                    continue
                at_day = str(d.get("at") or "")[:10]
                if day_from <= at_day <= day_to:
                    runs_n += 1
        except OSError:
            pass
    _add("thanos", "backtest", f"{runs_n} backtest{'s' if runs_n > 1 else ''} (ledger)", runs_n)

    hyp_dir = thanos_root / "knowledge/hypotheses"
    hyp_n = 0
    if hyp_dir.is_dir():
        for f in hyp_dir.glob("H*.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                u = str(d.get("updated") or d.get("created") or "")[:10]
                if day_from <= u <= day_to:
                    hyp_n += 1
            except (OSError, json.JSONDecodeError):
                continue
    _add("thanos", "hypothesis", f"{hyp_n} hypothèse{'s' if hyp_n > 1 else ''}", hyp_n)

    # 3. Orchestrator SQLite : analyses macro, thèses, trades, jobs VPS, Apprendre, PolyGlot, Perso
    n_learn = n_pg = 0
    perso_tasks: list[dict] = []
    try:
        with store._connect() as con:
            n_an = con.execute(
                "SELECT COUNT(*) FROM analyses WHERE day BETWEEN ? AND ?", (day_from, day_to)
            ).fetchone()[0]
            t_from = datetime.strptime(day_from, "%Y-%m-%d").timestamp()
            t_to = (datetime.strptime(day_to, "%Y-%m-%d") + timedelta(days=1)).timestamp()
            n_tr = con.execute(
                "SELECT COUNT(*) FROM trades WHERE opened_at >= ? AND opened_at < ?", (t_from, t_to)
            ).fetchone()[0]
            vps_rows = con.execute(
                "SELECT kind, COUNT(*) AS n FROM vps_jobs WHERE created_at >= ? AND created_at < ? AND status = 'completed' GROUP BY kind",
                (t_from, t_to),
            ).fetchall()
            for tbl, sql, dest in (
                ("learn_cards", "SELECT COUNT(*) FROM learn_cards WHERE substr(COALESCE(last_review, ''), 1, 10) BETWEEN ? AND ?", "learn"),
                ("polyglot_evaluations", "SELECT COUNT(*) FROM polyglot_evaluations WHERE day_key BETWEEN ? AND ?", "pg"),
            ):
                try:
                    val = int(con.execute(sql, (day_from, day_to)).fetchone()[0] or 0)
                    if dest == "learn":
                        n_learn = val
                    else:
                        n_pg = val
                except sqlite3.OperationalError:
                    pass
            try:
                perso_tasks = [
                    dict(r)
                    for r in con.execute(
                        "SELECT title, context FROM perso_tasks WHERE status = 'DONE' AND substr(COALESCE(completed_at, ''), 1, 10) BETWEEN ? AND ?",
                        (day_from, day_to),
                    ).fetchall()
                ]
            except sqlite3.OperationalError:
                perso_tasks = []
    except Exception:
        n_an, n_tr, vps_rows = 0, 0, []

    _add("hub", "analysis", f"{n_an} analyse{'s' if n_an > 1 else ''} macro", int(n_an))
    _add("trading", "trade", f"{n_tr} trade{'s' if n_tr > 1 else ''} desk", int(n_tr))
    vps_total = sum(int(r["n"]) for r in vps_rows)
    _add("vps", "vps_job", f"{vps_total} job{'s' if vps_total > 1 else ''} VPS/MT5", vps_total)
    _add("edhec", "learn_cards", f"{n_learn} carte{'s' if n_learn > 1 else ''} révisée{'s' if n_learn > 1 else ''} (Apprendre)", n_learn)
    _add("edhec", "polyglot", f"{n_pg} évaluation{'s' if n_pg > 1 else ''} PolyGlot", n_pg)

    # 4. Tâches terminées (Perso natif + Horacle OS historique, dédupliquées) & révisions Anki
    task_counts: dict[str, int] = {}
    seen_tasks: set[tuple[str, str]] = set()
    for t in list(perso_tasks) + list(os_data.get("tasks", [])):
        title_s = str(t.get("title") or "").strip()
        pid = _map_task_project(str(t.get("context") or ""), title_s)
        tkey = (pid, title_s.lower())
        if title_s and tkey in seen_tasks:
            continue
        if title_s:
            seen_tasks.add(tkey)
        task_counts[pid] = task_counts.get(pid, 0) + 1
    for pid, n in task_counts.items():
        _add(pid, "task", f"{n} tâche{'s' if n > 1 else ''} terminée{'s' if n > 1 else ''}", n)

    anki_n = sum((os_data.get("anki_by_day") or {}).values())
    _add("edhec", "anki", f"{anki_n} carte{'s' if anki_n > 1 else ''} Anki", anki_n)
    anki_desk_n = _anki_desktop_reviews(day_from, day_to, anki_root=anki_root)
    _add("edhec", "anki_desktop", f"{anki_desk_n} carte{'s' if anki_desk_n > 1 else ''} Anki Desktop", anki_desk_n)

    # 5. Apply Tracker (optionnel, rapide)
    try:
        r = httpx.get("http://127.0.0.1:8002/api/applications", timeout=1.2)
        if r.status_code == 200:
            apps = r.json()
            if isinstance(apps, list):
                n_app = sum(
                    1
                    for a in apps
                    if day_from <= str(a.get("applied_date") or a.get("updated_at") or "")[:10] <= day_to
                )
                _add("apply", "application", f"{n_app} candidature{'s' if n_app > 1 else ''}", n_app)
    except (httpx.HTTPError, ValueError) as exc:
        log.debug("Apply Tracker indisponible : %s", exc)

    return out


def _slot_of(ts: float) -> tuple[str, int]:
    dt = datetime.fromtimestamp(ts)
    return dt.strftime("%Y-%m-%d"), dt.hour * 2 + (1 if dt.minute >= 30 else 0)


def _period_bounds(period: str, day: str = "") -> tuple[str, str, int]:
    today = datetime.now().date()
    if day:
        try:
            d = datetime.strptime(day, "%Y-%m-%d").date()
            return d.isoformat(), d.isoformat(), 1
        except ValueError:
            pass
    if period == "7d":
        return (today - timedelta(days=6)).isoformat(), today.isoformat(), 7
    if period == "30d":
        return (today - timedelta(days=29)).isoformat(), today.isoformat(), 30
    return today.isoformat(), today.isoformat(), 1


def _screentime_status(rules: list[dict], force_sync: bool = False) -> dict:
    """Sync Temps d'écran rapide (2j au démarrage) + rattrapage 30j en tâche de fond."""
    global _LAST_ST_SYNC_TS, _LAST_ST_STATUS, _ST_FULL_BACKFILL_DONE
    def classify(b, a, t):
        return classify_activity(b, a, t, rules=rules)
    if force_sync:
        _LAST_ST_SYNC_TS = time.time()
        _LAST_ST_STATUS = screentime.sync_to_store(days=30, classify_fn=classify)
        _ST_FULL_BACKFILL_DONE = True
    elif _LAST_ST_STATUS is None or (time.time() - _LAST_ST_SYNC_TS) >= SCREENTIME_SYNC_EVERY_S:
        _LAST_ST_SYNC_TS = time.time()
        _LAST_ST_STATUS = screentime.sync_to_store(days=2, classify_fn=classify)
        if not _ST_FULL_BACKFILL_DONE and not _ST_BG_SYNC.is_set():
            _ST_BG_SYNC.set()

            def _backfill() -> None:
                global _LAST_ST_STATUS, _ST_FULL_BACKFILL_DONE
                try:
                    res = screentime.sync_to_store(days=30, classify_fn=classify)
                    if res.get("ok"):
                        _LAST_ST_STATUS = res
                    _ST_FULL_BACKFILL_DONE = True
                except Exception as exc:
                    log.debug("rattrapage Temps d'écran 30j : %s", exc)
                finally:
                    _ST_BG_SYNC.clear()

            threading.Thread(target=_backfill, name="screentime-backfill", daemon=True).start()
    return _LAST_ST_STATUS or {"ok": False, "permission_required": False}


def _merge_blocks(segments: list[dict]) -> list[dict]:
    """Fusionne les segments contigus du même projet (écart <= 180s) pour Deep Work & Timeline."""
    if not segments:
        return []
    ordered = sorted(segments, key=lambda x: x["start_ts"])
    merged: list[dict] = []
    for seg in ordered:
        if (
            merged
            and merged[-1]["project"] == seg["project"]
            and merged[-1]["device"] == seg["device"]
            and (seg["start_ts"] - merged[-1]["end_ts"]) <= 180
        ):
            cur = merged[-1]
            cur["end_ts"] = max(cur["end_ts"], seg["end_ts"])
            cur["duration_s"] += seg["duration_s"]
            if seg.get("window_title") and not cur.get("window_title"):
                cur["window_title"] = seg["window_title"]
        else:
            merged.append(dict(seg))
    return merged


def _deep_work_blocks(segments: list[dict]) -> list[dict]:
    """Fusionne les blocs VALUE par projet en tolérant les micro-coups d'œil <= 120s (onglet/Finder)."""
    ordered = sorted(segments, key=lambda x: x["start_ts"])
    # Passe 1 : regroupe les segments contigus identiques
    base = _merge_blocks(ordered)
    if len(base) < 2:
        return base
    # Passe 2 : absorbe un interlude <= 120s entre deux blocs du même projet VALUE sur le même appareil
    out: list[dict] = [dict(base[0])]
    i = 1
    while i < len(base):
        cur = base[i]
        prev = out[-1]
        if (
            i + 1 < len(base)
            and prev["kind"] == "VALUE"
            and prev["project"] not in ("unclassified", "waste", "neutral")
            and cur["duration_s"] <= 120
            and base[i + 1]["project"] == prev["project"]
            and base[i + 1]["device"] == prev["device"]
            and (base[i + 1]["start_ts"] - prev["end_ts"]) <= 240
        ):
            nxt = base[i + 1]
            prev["end_ts"] = max(prev["end_ts"], nxt["end_ts"])
            prev["duration_s"] += nxt["duration_s"]
            i += 2
            continue
        if (
            cur["project"] == prev["project"]
            and cur["device"] == prev["device"]
            and (cur["start_ts"] - prev["end_ts"]) <= 180
        ):
            prev["end_ts"] = max(prev["end_ts"], cur["end_ts"])
            prev["duration_s"] += cur["duration_s"]
        else:
            out.append(dict(cur))
        i += 1
    return out


def _smooth_ambiguous_events(events: list[dict], window_s: float = 1200.0, decay_s: float = 360.0) -> None:
    """Propage le contexte des évènements ancrés (±20 min, distance aux bornes) aux apps ambiguës.

    Évite qu'une session Claude Desktop / navigateur sans titre / Finder entre deux blocs EDHEC ne soit
    faussement classée `unclassified` ou `orchestrator`.
    """
    anchors = [
        e for e in events
        if e.get("anchored")
        and e.get("kind") == "VALUE"
        and e.get("project") not in ("", "unclassified", "waste", "neutral", "dev_ai")
    ]
    for ev in events:
        if ev.get("anchored"):
            continue
        s_ts = float(ev["start_ts"])
        e_ts = float(ev["end_ts"])
        day = ev["day"]
        scores: dict[str, float] = {}
        for anc in anchors:
            if anc["day"] != day:
                continue
            a_s = float(anc["start_ts"])
            a_e = float(anc["end_ts"])
            # Distance aux bords de l'intervalle ancré (0 si contigu)
            dt = max(0.0, s_ts - a_e, a_s - e_ts)
            if dt > window_s:
                continue
            w = min(float(anc["duration_s"]), 900.0) * math.exp(-dt / decay_s)
            pid = anc["project"]
            scores[pid] = scores.get(pid, 0.0) + w
        if scores:
            best_pid, best_score = max(scores.items(), key=lambda x: x[1])
            if best_score >= 45.0:
                ev["project"] = best_pid
                ev["kind"] = "VALUE"
                if not ev.get("work_label"):
                    pname = project_meta(best_pid)["name"]
                    app = ev.get("app_name") or "Session"
                    ev["work_label"] = f"{app} (contexte {pname})"
                    ev["inferred"] = True
                    if not ev.get("window_title"):
                        ev["window_title"] = ev["work_label"]
                continue
        if ev.get("bundle_id") == "com.anthropic.claudefordesktop":
            ev["project"] = "research"
            ev["kind"] = "VALUE"
            if not ev.get("work_label"):
                ev["work_label"] = "Claude (discussion libre)"
                ev["inferred"] = True
                if not ev.get("window_title"):
                    ev["window_title"] = ev["work_label"]
        elif ev.get("bundle_id") == "com.apple.finder":
            ev["project"] = "perso"
            ev["kind"] = "NEUTRAL"


def dashboard(
    reg: Registry,
    period: str = "today",
    day: str = "",
    refresh: bool = False,
    os_db_path: Path = HORACLE_OS_DB,
    sync_screentime: bool = True,
) -> dict:
    """Agrège temps Mac, iPhone/iPad, hors-Mac, règles, GitHub et livrables métier."""
    ensure_default_rules()
    rules = store.activity_rules()
    day_from, day_to, n_days = _period_bounds(period, day)
    trend_days = max(7, n_days)
    trend_from = (datetime.strptime(day_to, "%Y-%m-%d").date() - timedelta(days=trend_days - 1)).isoformat()

    st_status = _screentime_status(rules, force_sync=refresh) if sync_screentime else (_LAST_ST_STATUS or {"ok": False})

    # GitHub : toujours 30 j pour la heatmap, plus découpage exact sur la période sélectionnée
    gh_30 = github_tracker.summary(reg, days=30, refresh=refresh)
    commits_all = github_tracker.local_git_activity(reg, days=max(trend_days, 30))
    if n_days == 30 and not day:
        gh_period = gh_30
    else:
        commits_p = [c for c in commits_all if day_from <= c["day"] <= day_to]
        by_p: dict[str, dict] = {}
        for c in commits_p:
            p = by_p.setdefault(
                c["project"],
                {"project": c["project"], "commits": 0, "files": 0, "insertions": 0, "deletions": 0, "prs_merged": 0},
            )
            p["commits"] += 1
            p["files"] += c["files"]
            p["insertions"] += c["insertions"]
            p["deletions"] += c["deletions"]
        for pr in gh_30.get("recent_prs", []):
            if day_from <= pr.get("day", "") <= day_to and pr["is_pr"] and pr["state"] == "merged":
                by_p.setdefault(
                    pr["project"],
                    {"project": pr["project"], "commits": 0, "files": 0, "insertions": 0, "deletions": 0, "prs_merged": 0},
                )["prs_merged"] += 1
        gh_period = {"by_project": by_p}

    ctx = context_engine.build_context(commits_all, days=max(trend_days, 30))

    def _resolve_event(
        bundle_id: str,
        app_name: str,
        win_title: str,
        s_ts: float,
        e_ts: float,
        stored_proj: str = "",
        stored_kind: str = "",
        rule_id: int | None = None,
    ) -> tuple[str, str, str, bool]:
        proj, kind, matched_rid, msrc = _classify_detailed(bundle_id, app_name, win_title, rules=rules)
        work_lbl = ""
        if msrc in ("user_rule", "title_rule"):
            return proj, kind, work_lbl, True
        if bundle_id in context_engine.MULTI_PROJECT_BUNDLES:
            attr = context_engine.attribute_segment(bundle_id, win_title, s_ts, e_ts, ctx)
            if attr is not None:
                proj, kind, work_lbl = attr
                return proj, kind, work_lbl, True
            if bundle_id == "com.apple.finder":
                return "perso", "NEUTRAL", work_lbl, False
            if proj != "unclassified":
                return proj, kind, work_lbl, True
            # Ne réutilise stored_proj sur une app multi-projets que s'il vient d'une règle explicite
            if rule_id is not None and stored_proj and stored_proj != "unclassified":
                return stored_proj, stored_kind or project_meta(stored_proj)["kind"], work_lbl, True
            return "unclassified", "VALUE", work_lbl, False
        if proj == "unclassified" and stored_proj and stored_proj != "unclassified":
            proj, kind = stored_proj, stored_kind or project_meta(stored_proj)["kind"]
        anchored = proj != "unclassified"
        return proj, kind, work_lbl, anchored

    # Lecture des sources de temps sur [trend_from, day_to] (pour alimenter la tendance 7j/30j aussi)
    samples = store.activity_samples(trend_from, day_to)
    gaps_resolved = store.activity_gaps(trend_from, day_to, status="resolved")
    pending_gaps = store.pending_activity_gaps(days=7)
    st_rows = store.screentime_rows(trend_from, day_to)
    os_data = _horacle_os_read(trend_from, day_to, db_path=os_db_path)

    # Normalisation en événements unifiés sans double-comptage par créneau Mac (day, slot_30m)
    mac_live_slots: set[tuple[str, int]] = set()
    mac_st_slots: set[tuple[str, int]] = set()
    events: list[dict] = []

    for s in samples:
        src = s.get("source") or "mac_live"
        dur = int(s["duration_s"])
        ts = float(s["ts"])
        proj, kind, work_lbl, anchored = _resolve_event(
            s.get("bundle_id", ""),
            s.get("app_name", ""),
            s.get("window_title", ""),
            ts,
            ts + dur,
            s.get("project", ""),
            s.get("kind", ""),
            s.get("rule_id"),
        )
        if src == "mac_live":
            mac_live_slots.add(_slot_of(ts))
            dev = "Mac"
        else:
            dev = s.get("device") or "Hors-Mac"
        events.append(
            {
                "day": s["day"],
                "start_ts": ts,
                "end_ts": ts + dur,
                "duration_s": dur,
                "device": dev,
                "source": src,
                "bundle_id": s.get("bundle_id") or "",
                "app_name": s.get("app_name") or "",
                "window_title": s.get("window_title") or work_lbl,
                "work_label": work_lbl,
                "project": proj,
                "kind": kind,
                "anchored": anchored,
            }
        )

    for g in gaps_resolved:
        proj = g.get("project") or "perso"
        kind = g.get("kind") or project_meta(proj)["kind"]
        lbl = g.get("note") or g.get("suggested_label") or "Absence qualifiée"
        events.append(
            {
                "day": g["day"],
                "start_ts": float(g["start_ts"]),
                "end_ts": float(g["end_ts"]),
                "duration_s": int(g["duration_s"]),
                "device": "Hors-Mac",
                "source": "gap_resolved",
                "bundle_id": "offmac.gap",
                "app_name": lbl,
                "window_title": lbl,
                "work_label": lbl,
                "project": proj,
                "kind": kind,
                "anchored": True,
            }
        )

    for r in st_rows:
        dev = r.get("device") or "Mac"
        s_ts = float(r["start_ts"])
        e_ts = float(r["end_ts"])
        slot_key = _slot_of(s_ts)
        if dev == "Mac":
            if slot_key in mac_live_slots:
                continue
            mac_st_slots.add(slot_key)
        proj, kind, work_lbl, anchored = _resolve_event(
            r.get("bundle_id", ""),
            r.get("app_name", ""),
            "",
            s_ts,
            e_ts,
            r.get("project", ""),
            r.get("kind", ""),
        )
        events.append(
            {
                "day": r["day"],
                "start_ts": s_ts,
                "end_ts": e_ts,
                "duration_s": int(r["duration_s"]),
                "device": dev,
                "source": "screentime",
                "bundle_id": r.get("bundle_id") or "",
                "app_name": r.get("app_name") or r.get("bundle_id") or "",
                "window_title": work_lbl,
                "work_label": work_lbl,
                "project": proj,
                "kind": kind,
                "anchored": anchored,
            }
        )

    covered_mac = mac_live_slots | mac_st_slots
    for u in os_data.get("app_usage", []):
        dk = u["day_key"]
        sl = int(u["slot"])
        if (dk, sl) in covered_mac:
            continue
        dt_base = datetime.strptime(dk, "%Y-%m-%d") + timedelta(minutes=sl * 30)
        start_ts = dt_base.timestamp()
        dur = min(1800, int(u["seconds"] or 0))
        if dur <= 0:
            continue
        proj, kind, work_lbl, anchored = _resolve_event(
            u.get("bundle_id", ""),
            u.get("app_name", ""),
            "",
            start_ts,
            start_ts + dur,
        )
        events.append(
            {
                "day": dk,
                "start_ts": start_ts,
                "end_ts": start_ts + dur,
                "duration_s": dur,
                "device": "Mac",
                "source": "horacle_os_history",
                "bundle_id": u.get("bundle_id") or "",
                "app_name": u.get("app_name") or u.get("bundle_id") or "",
                "window_title": work_lbl,
                "work_label": work_lbl,
                "project": proj,
                "kind": kind,
                "anchored": anchored,
            }
        )

    overrides = store.activity_overrides(trend_from, day_to)
    for ov in overrides:
        o_day = ov["day"]
        o_s = float(ov["start_ts"]) - 1.0
        o_e = float(ov["end_ts"]) + 1.0
        for ev in events:
            if ev["day"] == o_day and ev["end_ts"] > o_s and ev["start_ts"] < o_e:
                ev["project"] = ov["project"]
                ev["kind"] = ov["kind"]
                ev["anchored"] = True

    _smooth_ambiguous_events(events)

    # Évènements de la période sélectionnée [day_from, day_to]
    period_events = [e for e in events if day_from <= e["day"] <= day_to]

    # Corrélation livrables sur [day_from, day_to]
    os_data_period = {
        "tasks": [t for t in os_data.get("tasks", []) if day_from <= str(t.get("day") or "") <= day_to],
        "anki_by_day": {d: n for d, n in (os_data.get("anki_by_day") or {}).items() if day_from <= d <= day_to},
    }
    outputs = collect_outputs(reg, day_from, day_to, gh_period, os_data_period)

    # Agrégation par projet & appareil
    proj_stats: dict[str, dict] = {}
    dev_stats: dict[str, dict] = {}
    app_totals: dict[tuple[str, str], dict] = {}
    unclassified_totals: dict[tuple[str, str], dict] = {}

    def _pstat(pid: str) -> dict:
        if pid not in proj_stats:
            meta = project_meta(pid)
            proj_stats[pid] = {
                "id": pid,
                "name": meta["name"],
                "kind": meta["kind"],
                "total_s": 0,
                "mac_s": 0,
                "ios_s": 0,
                "offmac_s": 0,
                "deep_work_s": 0,
                "deep_blocks": 0,
                "commits": 0,
                "files": 0,
                "insertions": 0,
                "deletions": 0,
                "prs": 0,
                "deliverables": [],
                "deliverables_count": 0,
            }
        return proj_stats[pid]

    total_s = mac_s = ios_s = offmac_s = value_s = waste_s = neutral_s = 0
    work_labels_by_proj: dict[str, list[str]] = {}
    for e in period_events:
        dur = e["duration_s"]
        pid = e["project"]
        kind = e["kind"]
        dev = e["device"]
        ps = _pstat(pid)
        ps["total_s"] += dur
        total_s += dur

        wl = (e.get("work_label") or "").strip()
        if wl and not e.get("inferred") and pid not in ("waste", "neutral", "unclassified"):
            lst = work_labels_by_proj.setdefault(pid, [])
            if wl not in lst and len(lst) < 6:
                lst.append(wl)

        if dev == "Mac":
            ps["mac_s"] += dur
            mac_s += dur
        elif dev in ("iPhone", "iPad", "iPhone / iPad", "Apple Watch"):
            ps["ios_s"] += dur
            ios_s += dur
        else:
            ps["offmac_s"] += dur
            offmac_s += dur

        if kind == "VALUE":
            value_s += dur
        elif kind == "WASTE":
            waste_s += dur
        else:
            neutral_s += dur

        ds = dev_stats.setdefault(dev, {"device": dev, "total_s": 0, "value_s": 0, "waste_s": 0, "neutral_s": 0})
        ds["total_s"] += dur
        if kind == "VALUE":
            ds["value_s"] += dur
        elif kind == "WASTE":
            ds["waste_s"] += dur
        else:
            ds["neutral_s"] += dur

        akey = (dev, e["bundle_id"] or e["app_name"])
        at = app_totals.setdefault(
            akey,
            {
                "device": dev,
                "bundle_id": e["bundle_id"],
                "app_name": e["app_name"] or e["bundle_id"],
                "project": pid,
                "kind": kind,
                "seconds": 0,
            },
        )
        at["seconds"] += dur

        if pid == "unclassified":
            uk = (e["bundle_id"], e["window_title"] or e["app_name"])
            ut = unclassified_totals.setdefault(
                uk,
                {
                    "bundle_id": e["bundle_id"],
                    "app_name": e["app_name"],
                    "sample_title": e["window_title"],
                    "seconds": 0,
                },
            )
            ut["seconds"] += dur

    # Deep Work & Context Switches (Mac + Hors-Mac)
    work_segments = [e for e in period_events if e["device"] in ("Mac", "Hors-Mac")]
    merged_blocks = _merge_blocks(work_segments)
    dw_blocks = _deep_work_blocks(work_segments)
    deep_work_s = 0
    for b in dw_blocks:
        if b["kind"] == "VALUE" and b["duration_s"] >= DEEP_WORK_MIN_S:
            deep_work_s += b["duration_s"]
            ps = _pstat(b["project"])
            ps["deep_work_s"] += b["duration_s"]
            ps["deep_blocks"] += 1

    # Changement de projet sur segments actifs Mac/Hors-Mac >= 2 min
    sig_blocks = [b for b in merged_blocks if b["duration_s"] >= 120 and b["project"] != "neutral"]
    switches = sum(1 for i in range(1, len(sig_blocks)) if sig_blocks[i]["project"] != sig_blocks[i - 1]["project"])
    active_hours = max(0.25, (mac_s + offmac_s) / 3600.0) if (mac_s + offmac_s) > 0 else 0.0
    switches_per_hour = round(switches / active_hours, 1) if active_hours > 0 else 0.0

    # Rattachement GitHub, Livrables & Sujets concrets par projet
    period_commits = [c for c in commits_all if day_from <= c["day"] <= day_to]
    git_ctx_period = context_engine.git_context(period_commits)["topics_by_project"]
    cl_topics = (ctx.get("claude") or {}).get("topics_by_project") or {}
    ag_topics = (ctx.get("antigravity") or {}).get("topics_by_project") or {}
    sp_topics = (ctx.get("spotlight") or {}).get("topics_by_project") or {}
    browser_topics = (ctx.get("browser") or ctx.get("zen") or {}).get("topics_by_project") or {}

    gh_by_p = gh_period.get("by_project") or {}
    for pid in set(proj_stats) | set(gh_by_p) | set(outputs):
        ps = _pstat(pid)
        gp = gh_by_p.get(pid, {})
        ps["commits"] = int(gp.get("commits") or 0)
        ps["files"] = int(gp.get("files") or 0)
        ps["insertions"] = int(gp.get("insertions") or 0)
        ps["deletions"] = int(gp.get("deletions") or 0)
        ps["prs"] = int(gp.get("prs_merged") or 0)
        dels = outputs.get(pid, [])
        ps["deliverables"] = dels
        ps["deliverables_count"] = sum(int(d["count"]) for d in dels)
        ps["share"] = round(ps["total_s"] / total_s, 4) if total_s else 0.0

        topics: list[str] = []
        seen_t: set[str] = set()
        for src_list in (
            work_labels_by_proj.get(pid, []),
            sp_topics.get(pid, []) if ps["total_s"] > 0 else [],
            ag_topics.get(pid, []) if ps["total_s"] > 0 else [],
            git_ctx_period.get(pid, []),
            cl_topics.get(pid, []) if ps["total_s"] > 0 else [],
            browser_topics.get(pid, []) if ps["total_s"] > 0 else [],
            [d["label"] for d in dels],
        ):
            for t in src_list:
                if t and t not in seen_t and len(topics) < 5:
                    seen_t.add(t)
                    topics.append(t)
        ps["topics"] = topics

        if ps["kind"] == "WASTE":
            ps["signal"] = "waste"
        elif ps["deliverables_count"] > 0 and ps["total_s"] >= 1800:
            ps["signal"] = "high_output"
        elif ps["total_s"] >= 2 * 3600 and ps["deliverables_count"] == 0 and ps["kind"] == "VALUE" and pid not in ("edhec", "perso"):
            ps["signal"] = "low_output"
        else:
            ps["signal"] = "ok"

    projects_list = sorted(
        [p for p in proj_stats.values() if p["total_s"] > 0 or p["deliverables_count"] > 0],
        key=lambda x: (x["total_s"], x["deliverables_count"]),
        reverse=True,
    )
    work_summary = [
        {
            "id": p["id"],
            "name": p["name"],
            "total_s": p["total_s"],
            "mac_s": p["mac_s"],
            "ios_s": p["ios_s"],
            "offmac_s": p["offmac_s"],
            "share": p["share"],
            "topics": p["topics"],
            "deliverables": p["deliverables"],
            "commits": p["commits"],
            "signal": p["signal"],
        }
        for p in projects_list
        if p["kind"] == "VALUE" and p["id"] not in ("unclassified", "waste", "neutral")
    ]

    # Timeline du jour cible (`day_to`)
    day_events = [e for e in events if e["day"] == day_to]
    day_blocks = _merge_blocks(day_events)
    timeline_blocks = [
        {
            "start_ts": b["start_ts"],
            "end_ts": b["end_ts"],
            "start_hm": datetime.fromtimestamp(b["start_ts"]).strftime("%H:%M"),
            "end_hm": datetime.fromtimestamp(b["end_ts"]).strftime("%H:%M"),
            "duration_s": b["duration_s"],
            "project": b["project"],
            "project_name": project_meta(b["project"])["name"],
            "kind": b["kind"],
            "device": b["device"],
            "app_name": b["app_name"],
            "window_title": b["window_title"],
        }
        for b in day_blocks
    ]
    hourly_buckets = [{"hour": h, "value_s": 0, "waste_s": 0, "neutral_s": 0, "top_project": ""} for h in range(24)]
    hour_proj: list[dict[str, int]] = [{} for _ in range(24)]
    for e in day_events:
        h = datetime.fromtimestamp(e["start_ts"]).hour
        if 0 <= h < 24:
            if e["kind"] == "VALUE":
                hourly_buckets[h]["value_s"] += e["duration_s"]
            elif e["kind"] == "WASTE":
                hourly_buckets[h]["waste_s"] += e["duration_s"]
            else:
                hourly_buckets[h]["neutral_s"] += e["duration_s"]
            hour_proj[h][e["project"]] = hour_proj[h].get(e["project"], 0) + e["duration_s"]
    for h in range(24):
        if hour_proj[h]:
            top_pid = max(hour_proj[h].items(), key=lambda x: x[1])[0]
            hourly_buckets[h]["top_project"] = project_meta(top_pid)["name"]

    # Tendance quotidienne sur `trend_days`
    end_dt = datetime.strptime(day_to, "%Y-%m-%d").date()
    trend_keys = [(end_dt - timedelta(days=i)).isoformat() for i in range(trend_days - 1, -1, -1)]
    gh_daily_map = {d["day"]: d for d in gh_30.get("daily", [])}
    trend_map = {
        dk: {
            "day": dk,
            "value_s": 0,
            "waste_s": 0,
            "neutral_s": 0,
            "mac_s": 0,
            "ios_s": 0,
            "commits": int((gh_daily_map.get(dk) or {}).get("commits") or 0),
        }
        for dk in trend_keys
    }
    for e in events:
        tm = trend_map.get(e["day"])
        if not tm:
            continue
        if e["kind"] == "VALUE":
            tm["value_s"] += e["duration_s"]
        elif e["kind"] == "WASTE":
            tm["waste_s"] += e["duration_s"]
        else:
            tm["neutral_s"] += e["duration_s"]
        if e["device"] == "Mac":
            tm["mac_s"] += e["duration_s"]
        elif e["device"] in ("iPhone", "iPad", "iPhone / iPad", "Apple Watch"):
            tm["ios_s"] += e["duration_s"]

    # Top apps par appareil
    devices_out = sorted(dev_stats.values(), key=lambda x: x["total_s"], reverse=True)
    for d in devices_out:
        apps = [a for a in app_totals.values() if a["device"] == d["device"]]
        apps.sort(key=lambda x: x["seconds"], reverse=True)
        d["top_apps"] = apps[:12]

    val_waste = value_s + waste_s
    total_commits = sum(p["commits"] for p in projects_list)
    total_prs = sum(p["prs"] for p in projects_list)
    total_deliverables = sum(p["deliverables_count"] for p in projects_list)

    return {
        "ok": True,
        "period": period,
        "day_from": day_from,
        "day_to": day_to,
        "days": n_days,
        "catalog": PROJECTS,
        "kpis": {
            "total_s": total_s,
            "mac_s": mac_s,
            "ios_s": ios_s,
            "offmac_s": offmac_s,
            "value_s": value_s,
            "waste_s": waste_s,
            "neutral_s": neutral_s,
            "value_ratio": round(value_s / val_waste, 3) if val_waste else None,
            "deep_work_s": deep_work_s,
            "deep_work_pct": round(deep_work_s / value_s, 3) if value_s else None,
            "switches_per_hour": switches_per_hour,
            "commits": total_commits,
            "prs": total_prs,
            "deliverables_count": total_deliverables,
            "streak_days": gh_30.get("streak_days", 0),
        },
        "projects": projects_list,
        "work_summary": work_summary,
        "timeline": {"day": day_to, "blocks": timeline_blocks[-40:], "hours": hourly_buckets},
        "daily_trend": [trend_map[k] for k in trend_keys],
        "devices": devices_out,
        "unclassified": sorted(unclassified_totals.values(), key=lambda x: x["seconds"], reverse=True)[:10],
        "pending_gaps": [
            {
                **g,
                "start_hm": datetime.fromtimestamp(g["start_ts"]).strftime("%H:%M"),
                "end_hm": datetime.fromtimestamp(g["end_ts"]).strftime("%H:%M"),
            }
            for g in pending_gaps
        ],
        "github": gh_30,
        "rules": rules,
        "sensors": {
            "mac_tracker": {
                "active": bool(_LAST_PROBE_META.get("ok")),
                "last_at": _LAST_PROBE_META.get("at") or 0.0,
                "accessibility_ok": bool(_LAST_PROBE_META.get("accessibility_ok")),
                "app": _LAST_PROBE_META.get("app", ""),
                "error": _LAST_PROBE_META.get("error", ""),
                "settings_url": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
            },
            "screentime": st_status,
            "github": {
                "ok": gh_30.get("remote_ok", False),
                "error": gh_30.get("remote_error", ""),
                "fetched_at": gh_30.get("fetched_at", ""),
            },
            "horacle_os_history": {
                "ok": os_data.get("ok", False),
                "rows": len(os_data.get("app_usage", [])),
            },
        },
    }
