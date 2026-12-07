"""Tests du suivi d'activité Mac/iPhone, Temps d'écran, GitHub et corrélation Temps × Résultats."""

from __future__ import annotations

import json
import sqlite3
import struct
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from orchestrator import activity, context_engine, github_tracker, main, registry, screentime, store
from orchestrator.bridges import activity as activity_bridge


@pytest.fixture
def env(tmp_path, monkeypatch):
    db_path = tmp_path / "orch.db"

    def connect(p=db_path):
        con = sqlite3.connect(p, timeout=5)
        con.row_factory = sqlite3.Row
        return con

    monkeypatch.setattr(store, "_connect", connect)
    store.init(db_path)

    # Réinitialise l'état module-level d'activity & du cache pont
    monkeypatch.setattr(activity, "_RULES_SEEDED", False)
    monkeypatch.setattr(activity, "_LAST_ACTIVE_TS", None)
    monkeypatch.setattr(activity, "_LAST_ST_SYNC_TS", 0.0)
    monkeypatch.setattr(activity, "_LAST_ST_STATUS", None)
    activity_bridge.invalidate()
    return tmp_path


def _make_os_db(path: Path, today: str) -> Path:
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE app_usage (day_key TEXT, slot INTEGER, bundle_id TEXT, app_name TEXT, seconds INTEGER);
        CREATE TABLE tasks (id INTEGER PRIMARY KEY, title TEXT, context TEXT, status TEXT, completed_at TEXT);
        CREATE TABLE anki_reviews (id INTEGER PRIMARY KEY, day_key TEXT);
        CREATE TABLE calendar_events (id INTEGER PRIMARY KEY, title TEXT, day_key TEXT, start_time TEXT, end_time TEXT, category TEXT);
    """)
    con.execute(
        "INSERT INTO calendar_events(title, day_key, start_time, end_time, category) VALUES (?,?,?,?,?)",
        ("Corporate Finance", today, "09:00", "11:00", "EDHEC"),
    )
    con.execute(
        "INSERT INTO tasks(title, context, status, completed_at) VALUES (?,?,?,?)",
        ("Valider stratégie H12", "Thanos", "DONE", f"{today}T10:15:00Z"),
    )
    con.execute("INSERT INTO anki_reviews(day_key) VALUES (?)", (today,))
    con.execute("INSERT INTO anki_reviews(day_key) VALUES (?)", (today,))
    con.commit()
    con.close()
    return path


def test_classify_activity_precedence(env):
    activity.ensure_default_rules()
    p, k, _ = activity.classify_activity("com.google.antigravity", "Antigravity", "Thanos — strategy.py")
    assert p == "thanos" and k == "VALUE"

    p2, k2, _ = activity.classify_activity("app.zen-browser.zen", "Zen", "YouTube - Shorts")
    assert p2 == "waste" and k2 == "WASTE"

    # Règle utilisateur prioritaire sur les règles intégrées (ex. chaîne YouTube finance -> edhec)
    store.upsert_activity_rule("bundle_title", "app.zen-browser.zen", "youtube", "edhec", kind="VALUE", priority=10, builtin=0)
    p3, k3, _ = activity.classify_activity("app.zen-browser.zen", "Zen", "YouTube - Corporate Finance")
    assert p3 == "edhec" and k3 == "VALUE"

    # Bundle iOS connu
    p4, k4, _ = activity.classify_activity("com.burbn.instagram", "Instagram", "")
    assert p4 == "waste" and k4 == "WASTE"


def test_sample_once_idle_and_gap_with_calendar(env, monkeypatch):
    now = time.time()
    today = datetime.fromtimestamp(now).strftime("%Y-%m-%d")
    os_db = _make_os_db(env / "horacle.db", today)
    # Met à jour l'évènement agenda pour qu'il couvre l'heure courante
    con = sqlite3.connect(os_db)
    con.execute("UPDATE calendar_events SET start_time='00:00', end_time='23:59'")
    con.commit()
    con.close()

    # 1. Idle >= 300s -> ignoré
    monkeypatch.setattr(activity, "probe_mac_frontmost", lambda: {
        "ok": True, "idle_s": 420.0, "app_name": "Zen", "bundle_id": "app.zen-browser.zen", "window_title": "Thanos", "accessibility_ok": True
    })
    r_idle = activity.sample_once(os_db_path=os_db)
    assert r_idle["active"] is False
    assert store.activity_samples(today, today) == []

    # 2. Actif après 30 min d'absence -> crée un gap suggérant "Corporate Finance" (EDHEC)
    prev_ts = now - 1800
    monkeypatch.setattr(activity, "_LAST_ACTIVE_TS", prev_ts)
    monkeypatch.setattr(activity, "_LAST_ST_SYNC_TS", time.time())  # évite le vrai knowledgeC.db
    monkeypatch.setattr(activity, "_notify_macos", lambda *_a: None)
    monkeypatch.setattr(activity, "probe_mac_frontmost", lambda: {
        "ok": True, "idle_s": 5.0, "app_name": "Antigravity", "bundle_id": "com.google.antigravity",
        "window_title": "Horacle Orchestrator — main.py", "accessibility_ok": True,
    })
    r_act = activity.sample_once(os_db_path=os_db)
    assert r_act["active"] is True
    assert r_act["project"] == "orchestrator"
    assert r_act["gap_created"] is not None
    assert r_act["gap_created"]["suggested_project"] == "edhec"

    gaps = store.pending_activity_gaps(days=2)
    assert len(gaps) == 1
    assert gaps[0]["suggested_label"] == "Corporate Finance"


def test_screentime_reader_synthetic_and_permission(env, tmp_path):
    # Base absente -> ok=False sans crash
    missing = screentime.read_knowledge_db(tmp_path / "missing.db")
    assert missing["ok"] is False

    # Base synthétique CoreDuet avec Mac (ZDEVICEID NULL) et iPhone (iPhone16,2)
    kdb = tmp_path / "knowledgeC.db"
    con = sqlite3.connect(kdb)
    con.executescript("""
        CREATE TABLE ZSYNCPEER (ZDEVICEID TEXT, ZMODEL TEXT);
        CREATE TABLE ZSOURCE (Z_PK INTEGER PRIMARY KEY, ZDEVICEID TEXT);
        CREATE TABLE ZOBJECT (ZSTREAMNAME TEXT, ZSTARTDATE REAL, ZENDDATE REAL, ZVALUESTRING TEXT, ZSOURCE INTEGER);
    """)
    now_apple = time.time() - screentime.APPLE_EPOCH_OFFSET
    con.execute("INSERT INTO ZSYNCPEER VALUES ('dev-iphone', 'iPhone16,2')")
    con.execute("INSERT INTO ZSOURCE VALUES (1, NULL)")
    con.execute("INSERT INTO ZSOURCE VALUES (2, 'dev-iphone')")
    con.execute("INSERT INTO ZOBJECT VALUES ('/app/usage', ?, ?, 'com.google.antigravity', 1)", (now_apple - 1800, now_apple - 600))
    con.execute("INSERT INTO ZOBJECT VALUES ('/app/usage', ?, ?, 'com.burbn.instagram', 2)", (now_apple - 900, now_apple - 300))
    con.execute("INSERT INTO ZOBJECT VALUES ('/app/usage', ?, ?, 'com.apple.loginwindow', 1)", (now_apple - 200, now_apple - 100))
    con.commit()
    con.close()

    res = screentime.sync_to_store(days=7, db_path=kdb, biome_dir=tmp_path / "no_biome")
    assert res["ok"] is True
    assert set(res["devices"]) == {"Mac", "iPhone"}
    assert res["row_count"] == 2  # loginwindow filtré

    today = datetime.now().strftime("%Y-%m-%d")
    rows = store.screentime_rows((datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d"), today)
    assert {r["device"] for r in rows} == {"Mac", "iPhone"}
    ig = next(r for r in rows if r["bundle_id"] == "com.burbn.instagram")
    assert ig["project"] == "waste" and ig["kind"] == "WASTE"

    # Erreur TCC simulée
    bad = screentime._permission_error_payload(kdb, "Operation not permitted")
    assert bad["permission_required"] is True and bad["grant_binary"]


def test_github_tracker_mocked_and_offline(env, monkeypatch):
    reg = registry.load()
    today = datetime.now().strftime("%Y-%m-%d")
    monkeypatch.setattr(github_tracker, "local_git_activity", lambda _r, days=30: [
        {"project": "orchestrator", "hash": "abc123", "at": time.time(), "day": today,
         "author": "Leo", "agent": "gemini", "branch": "main", "merge": 0, "subject": "feat: tracker",
         "files": 4, "insertions": 200, "deletions": 10},
    ])

    def fake_gh(args, timeout=12.0):
        if args[0] == "repo":
            return True, [{"name": "horacle_orchestrator", "url": "https://github.com/OptiWealthSolutions/horacle_orchestrator",
                           "pushedAt": f"{today}T07:00:00Z", "isPrivate": False, "defaultBranchRef": {"name": "main"}}], ""
        if "events" in args[1]:
            return True, [{"type": "PushEvent", "repo": {"name": "OptiWealthSolutions/horacle_orchestrator"},
                           "created_at": f"{today}T07:00:00Z", "payload": {"size": 1}}], ""
        return True, {"items": [{"repository_url": "https://api.github.com/repos/OptiWealthSolutions/Thanos",
                                 "number": 7, "title": "Fix DSR", "state": "closed",
                                 "pull_request": {"merged_at": f"{today}T06:00:00Z"},
                                 "html_url": "https://github.com/OptiWealthSolutions/Thanos/pull/7",
                                 "updated_at": f"{today}T06:00:00Z"}]}, ""

    monkeypatch.setattr(github_tracker, "_run_gh_json", fake_gh)
    s = github_tracker.summary(reg, days=7, refresh=True)
    assert s["remote_ok"] is True
    assert s["total_commits"] == 1
    assert s["streak_days"] >= 1
    assert s["by_project"]["thanos"]["prs_merged"] == 1

    # Fallback offline
    monkeypatch.setattr(github_tracker, "_run_gh_json", lambda *_a, **_k: (False, None, "offline"))
    s_off = github_tracker.summary(reg, days=7, refresh=True)
    assert s_off["ok"] is True and s_off["remote_ok"] is False and s_off["total_commits"] == 1


def test_dashboard_dedup_deep_work_and_outputs(env, monkeypatch):
    reg = registry.load()
    base_dt = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    today = base_dt.strftime("%Y-%m-%d")
    os_db = _make_os_db(env / "horacle.db", today)

    # Historique Horacle OS sur slot 18 (09:00-09:30) ET slot 20 (10:00-10:30)
    con = sqlite3.connect(os_db)
    con.execute("INSERT INTO app_usage VALUES (?, 18, 'com.google.antigravity', 'Antigravity', 1500)", (today,))
    con.execute("INSERT INTO app_usage VALUES (?, 20, 'io.horacle.ecosystem', 'Horacle OS', 1200)", (today,))
    con.commit()
    con.close()

    # Capteur live Mac sur 09:00 -> 09:50 (50 min Thanos -> Deep Work!) : doit éviter le double-comptage du slot 18
    for i in range(50):
        store.add_activity_sample(
            ts=base_dt.timestamp() + i * 60,
            day=today,
            duration_s=60,
            source="mac_live",
            device="Mac",
            bundle_id="com.google.antigravity",
            app_name="Antigravity",
            window_title="Thanos — backtest",
            project="thanos",
            kind="VALUE",
        )

    # iPhone Screen Time : 10 min Instagram (Waste)
    store.upsert_screentime_rows([{
        "device": "iPhone",
        "bundle_id": "com.burbn.instagram",
        "start_ts": base_dt.timestamp() + 4000,
        "end_ts": base_dt.timestamp() + 4600,
        "day": today,
        "duration_s": 600,
        "app_name": "Instagram",
        "project": "waste",
        "kind": "WASTE",
    }])

    # Ledger Thanos factice (1 run aujourd'hui)
    thanos_dir = env / "thanos"
    (thanos_dir / "runs").mkdir(parents=True)
    (thanos_dir / "runs/ledger.jsonl").write_text(
        json.dumps({"run_id": "r1", "at": f"{today}T09:40:00Z", "strategy": "S1"}) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(activity, "THANOS_ROOT", thanos_dir)
    monkeypatch.setattr(context_engine, "ZEN_PROFILES_DIR", env / "no_zen")
    monkeypatch.setattr(context_engine, "BRAVE_PROFILES_DIR", env / "no_brave")
    monkeypatch.setattr(context_engine, "CLAUDE_PROJECTS_DIR", env / "no_claude")
    fake_commits = [
        {"project": "thanos", "hash": "111", "at": time.time(), "day": today, "author": "L", "agent": "humain",
         "branch": "develop", "merge": 0, "subject": "run", "files": 2, "insertions": 50, "deletions": 5},
    ]
    monkeypatch.setattr(github_tracker, "local_git_activity", lambda _r, days=30: fake_commits)
    monkeypatch.setattr(github_tracker, "summary", lambda _r, days=30, refresh=False: {
        "ok": True, "owner": "OptiWealthSolutions", "remote_ok": True, "remote_error": "",
        "fetched_at": "", "total_commits": 1, "total_insertions": 50, "total_deletions": 5,
        "total_prs_merged": 0, "total_prs_open": 0, "streak_days": 1,
        "by_project": {"thanos": {"project": "thanos", "commits": 1, "files": 2, "insertions": 50, "deletions": 5, "prs_merged": 0}},
        "daily": [{"day": today, "commits": 1, "insertions": 50, "deletions": 5, "pushes": 1}],
        "repos": [], "recent_commits": fake_commits,
        "recent_prs": [],
    })

    d = activity.dashboard(reg, period="today", day=today, os_db_path=os_db, sync_screentime=False)
    assert d["ok"] is True
    # Mac: 50 min (3000s) live sur slot 18/19 + 20 min (1200s) fallback horacle_os sur slot 20 = 4200s (slot 18 NON doublé!)
    assert d["kpis"]["mac_s"] == 4200
    assert d["kpis"]["ios_s"] == 600
    assert d["kpis"]["deep_work_s"] == 3000

    thanos_row = next(p for p in d["projects"] if p["id"] == "thanos")
    assert thanos_row["total_s"] == 3000
    assert thanos_row["commits"] == 1
    assert thanos_row["signal"] == "high_output"
    assert any(x["kind"] == "backtest" for x in thanos_row["deliverables"])


def test_api_activity_endpoints_and_csrf(env, monkeypatch):
    monkeypatch.setattr(activity, "_LAST_ST_STATUS", {"ok": True, "permission_required": False, "devices": ["Mac", "iPhone"]})
    monkeypatch.setattr(activity, "_LAST_ST_SYNC_TS", time.time())
    monkeypatch.setattr(github_tracker, "summary", lambda _r, days=30, refresh=False: {
        "ok": True, "owner": "OptiWealthSolutions", "remote_ok": False, "remote_error": "offline",
        "fetched_at": "", "total_commits": 0, "total_insertions": 0, "total_deletions": 0,
        "total_prs_merged": 0, "total_prs_open": 0, "streak_days": 0,
        "by_project": {}, "daily": [], "repos": [], "recent_commits": [], "recent_prs": [],
    })
    client = TestClient(main.app)

    r = client.get("/api/activity?period=7d")
    assert r.status_code == 200 and r.json()["ok"] is True

    # Saisie manuelle hors-Mac
    today = datetime.now().strftime("%Y-%m-%d")
    rm = client.post("/api/activity/manual", json={"day": today, "start_time": "14:00", "duration_min": 90, "project": "edhec", "note": "Cours Finance"})
    assert rm.status_code == 200 and rm.json()["ok"] is True

    # Création + suppression d'une règle
    rr = client.post("/api/activity/rules", json={"match_type": "title_contains", "pattern": "blackboard", "project": "edhec"})
    assert rr.status_code == 200 and rr.json()["ok"] is True
    rid = rr.json()["rule"]["id"]
    assert client.delete(f"/api/activity/rules/{rid}").status_code == 200

    # Résolution d'un gap
    gid = store.upsert_activity_gap(1000.0, 2000.0, today, 1000, "edhec", "Cours")
    rg = client.post(f"/api/activity/gaps/{gid}/resolve", json={"project": "edhec", "kind": "VALUE", "note": "OK"})
    assert rg.status_code == 200 and rg.json()["gap"]["status"] == "resolved"

    # Rejet open-settings hors allowlist et CSRF
    assert client.post("/api/activity/open-settings", json={"pane": "evil"}).status_code == 400
    assert client.post("/api/activity/rules", headers={"Origin": "http://evil.example"}, json={}).status_code == 403


def _encode_varint(v: int) -> bytes:
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def _make_segb_v2(records: list[tuple[float, str, int]]) -> bytes:
    """Construit un segment binaire SEGB v2 valide pour tester le parseur Biome iPhone."""
    payloads = bytearray()
    trailers = bytearray()
    for ts_apple, bid, starting in records:
        pb = (
            b"\x18" + _encode_varint(starting)  # field 3 (varint): starting
            + b"\x21" + struct.pack("<d", ts_apple)  # field 4 (double): absoluteTimestamp
            + b"\x32" + _encode_varint(len(bid)) + bid.encode("utf-8")  # field 6 (bytes): bundleID
        )
        while len(payloads) % 4 != 0:
            payloads.append(0)
        payloads.extend(b"\x00" * 8)  # 8-byte SEGB v2 record header
        payloads.extend(pb)
        end_off = len(payloads)
        trailers.extend(struct.pack("<IId", end_off, 1, ts_apple))
    # Trailer stocké de la fin vers l'avant (dernier enregistrement tout en bas, lu à reculons)
    rev_trailers = bytearray()
    for i in range(len(records) - 1, -1, -1):
        rev_trailers.extend(trailers[i * 16 : (i + 1) * 16])
    header = struct.pack("<4sId16x", b"SEGB", len(records), records[0][0])
    return header + bytes(payloads) + bytes(rev_trailers)


def test_biome_iphone_parser_and_watch_filter(env, tmp_path):
    bdir = tmp_path / "biome_remote"
    peer = bdir / "PEER-IPHONE-1"
    peer.mkdir(parents=True)
    now_apple = time.time() - screentime.APPLE_EPOCH_OFFSET - 3600
    blob = _make_segb_v2([
        (now_apple, "com.apple.carousel.clock", 1),
        (now_apple + 500, "com.apple.carousel.clock", 0),
        (now_apple + 600, "com.burbn.instagram", 1),
        (now_apple + 1200, "com.burbn.instagram", 0),
        (now_apple + 1300, "com.linkedin.LinkedIn", 1),
        (now_apple + 1900, "com.linkedin.LinkedIn", 0),
    ])
    (peer / "817764326846657").write_bytes(blob)

    res = screentime.read_biome_remote(biome_dir=bdir, days=7)
    assert res["ok"] is True
    assert res["devices"] == ["iPhone"]
    assert res["row_count"] == 2  # carousel.clock filtré
    bids = {r["bundle_id"]: r for r in res["rows"]}
    assert bids["com.burbn.instagram"]["duration_s"] == 600
    assert bids["com.burbn.instagram"]["project"] == "waste"
    assert bids["com.linkedin.LinkedIn"]["project"] == "apply"


def test_context_engine_attribution_and_privacy(env, tmp_path, monkeypatch):
    reg = registry.load()
    now = time.time()
    today = datetime.fromtimestamp(now).strftime("%Y-%m-%d")

    # 1. Zen Browser places.sqlite avec localhost:8050 (Thanos) + URL perso sensible (ne doit JAMAIS fuiter)
    zen_prof = tmp_path / "zen_prof" / "abc.Default"
    zen_prof.mkdir(parents=True)
    zdb = zen_prof / "places.sqlite"
    con = sqlite3.connect(zdb)
    con.executescript("""
        CREATE TABLE moz_places (id INTEGER PRIMARY KEY, url TEXT, title TEXT);
        CREATE TABLE moz_historyvisits (id INTEGER PRIMARY KEY, place_id INTEGER, visit_date INTEGER);
    """)
    con.execute("INSERT INTO moz_places VALUES (1, 'http://127.0.0.1:8050/runs', 'Thanos UI')")
    con.execute("INSERT INTO moz_places VALUES (2, 'https://secret-personal-site.example/private-page', 'Secret Page')")
    con.execute("INSERT INTO moz_historyvisits VALUES (1, 1, ?)", (int((now - 1800) * 1_000_000),))
    con.execute("INSERT INTO moz_historyvisits VALUES (2, 2, ?)", (int((now - 600) * 1_000_000),))
    con.commit()
    con.close()

    # 2. Session Claude sur Horacle Hub
    cdir = tmp_path / "claude_proj" / "-Users-x-Projets-Horacle-Hub"
    cdir.mkdir(parents=True)
    iso1 = datetime.fromtimestamp(now - 3600).isoformat()
    iso2 = datetime.fromtimestamp(now - 3000).isoformat()
    (cdir / "sess.jsonl").write_text(
        json.dumps({"type": "user", "timestamp": iso1, "message": {"content": "Fix ELSM currency score"}}) + "\n"
        + json.dumps({"type": "assistant", "timestamp": iso2, "message": {"content": "ok"}}) + "\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(context_engine, "ZEN_PROFILES_DIR", tmp_path / "zen_prof")
    monkeypatch.setattr(context_engine, "BRAVE_PROFILES_DIR", tmp_path / "no_brave")
    monkeypatch.setattr(context_engine, "CLAUDE_PROJECTS_DIR", tmp_path / "claude_proj")
    monkeypatch.setattr(context_engine, "CLAUDE_DESKTOP_SESSIONS_DIR", tmp_path / "no_cd")
    monkeypatch.setattr(context_engine, "ANTIGRAVITY_DB", tmp_path / "no_ag.db")
    monkeypatch.setattr(context_engine, "ANTIGRAVITY_BRAIN_DIR", tmp_path / "no_ag_brain")
    monkeypatch.setattr(context_engine, "SPOTLIGHT_ENABLED", False)

    commits = [
        {"project": "proplab", "at": now - 4500, "day": today, "agent": "gemini", "branch": "live-ftmo", "subject": "Add MQL5 parity test", "files": 2, "insertions": 40, "deletions": 5},
    ]
    ctx = context_engine.build_context(commits, days=7)

    # Zen -> Thanos (:8050)
    r_zen = context_engine.attribute_segment("app.zen-browser.zen", "", now - 1850, now - 1750, ctx)
    assert r_zen is not None and r_zen[0] == "thanos"

    # Zen -> URL perso non pro classée waste ANONYME (aucune fuite d'URL/titre)
    r_priv = context_engine.attribute_segment("app.zen-browser.zen", "", now - 650, now - 550, ctx)
    assert r_priv is not None and r_priv[0] == "waste" and r_priv[1] == "WASTE"
    assert "secret-personal-site" not in r_priv[2] and "Secret Page" not in r_priv[2]

    # Claude Desktop -> Horacle Hub via session JSONL
    r_cl = context_engine.attribute_segment("com.anthropic.claudefordesktop", "", now - 3300, now - 3200, ctx)
    assert r_cl is not None and r_cl[0] == "hub" and "ELSM" in r_cl[2]

    # Antigravity -> PropLab via commit window Gemini
    r_ag = context_engine.attribute_segment("com.google.antigravity", "", now - 4600, now - 4400, ctx)
    assert r_ag is not None and r_ag[0] == "proplab" and "MQL5" in r_ag[2]

    # Dashboard complet avec work_summary & topics sans fuite
    store.add_activity_sample(now - 1800, today, 1800, "mac_live", "Mac", "app.zen-browser.zen", "zen", "", "unclassified", "VALUE")
    monkeypatch.setattr(github_tracker, "local_git_activity", lambda _r, days=30: commits)
    monkeypatch.setattr(github_tracker, "summary", lambda _r, days=30, refresh=False: {
        "ok": True, "owner": "OptiWealthSolutions", "remote_ok": False, "remote_error": "", "fetched_at": "",
        "total_commits": 1, "total_insertions": 40, "total_deletions": 5, "total_prs_merged": 0, "total_prs_open": 0,
        "streak_days": 1, "by_project": {}, "daily": [], "repos": [], "recent_commits": commits, "recent_prs": [],
    })
    d = activity.dashboard(reg, period="today", day=today, os_db_path=tmp_path / "no_os.db", sync_screentime=False)
    assert any(p["id"] == "thanos" and p["total_s"] == 1800 for p in d["work_summary"])
    assert "secret-personal-site" not in json.dumps(d)


def test_brave_context_attribution_and_screentime_label(env, tmp_path, monkeypatch):
    reg = registry.load()
    now = time.time()
    today = datetime.fromtimestamp(now).strftime("%Y-%m-%d")

    assert screentime._readable_bundle("com.brave.Browser") == "Brave"
    assert "com.brave.Browser" in context_engine.BROWSER_BUNDLES

    def _chrome_us(ts_unix: float) -> int:
        return int((ts_unix + context_engine._CHROME_EPOCH_OFFSET) * 1_000_000)

    brave_def = tmp_path / "brave_prof" / "Default"
    brave_def.mkdir(parents=True)
    bdb = brave_def / "History"
    con = sqlite3.connect(bdb)
    con.executescript("""
        CREATE TABLE urls (id INTEGER PRIMARY KEY, url TEXT, title TEXT);
        CREATE TABLE visits (id INTEGER PRIMARY KEY, url INTEGER, visit_time INTEGER);
    """)
    con.execute("INSERT INTO urls VALUES (1, 'https://learning.edhec.edu/ultra/course', 'EDHEC Course')")
    con.execute("INSERT INTO urls VALUES (2, 'brave://newtab/', 'New Tab')")
    con.execute("INSERT INTO urls VALUES (3, 'https://private-distraction.example/feed', 'Secret Feed')")
    con.execute("INSERT INTO visits VALUES (1, 1, ?)", (_chrome_us(now - 1800),))
    con.execute("INSERT INTO visits VALUES (2, 2, ?)", (_chrome_us(now - 1790),))
    con.execute("INSERT INTO visits VALUES (3, 2, ?)", (_chrome_us(now - 1780),))
    con.execute("INSERT INTO visits VALUES (4, 3, ?)", (_chrome_us(now - 600),))
    con.commit()
    con.close()

    monkeypatch.setattr(context_engine, "ZEN_PROFILES_DIR", tmp_path / "no_zen")
    monkeypatch.setattr(context_engine, "BRAVE_PROFILES_DIR", tmp_path / "brave_prof")
    monkeypatch.setattr(context_engine, "CLAUDE_PROJECTS_DIR", tmp_path / "no_claude")
    monkeypatch.setattr(github_tracker, "local_git_activity", lambda _r, days=30: [])
    monkeypatch.setattr(github_tracker, "summary", lambda _r, days=30, refresh=False: {
        "ok": True, "owner": "OptiWealthSolutions", "remote_ok": False, "remote_error": "", "fetched_at": "",
        "total_commits": 0, "total_insertions": 0, "total_deletions": 0, "total_prs_merged": 0, "total_prs_open": 0,
        "streak_days": 0, "by_project": {}, "daily": [], "repos": [], "recent_commits": [], "recent_prs": [],
    })

    ctx = context_engine.build_context([], days=7)
    # brave://newtab/ ignoré => la visite EDHEC gagne 1-0 au lieu d'être noyée par 2 onglets vides
    r_edhec = context_engine.attribute_segment("com.brave.Browser", "", now - 1850, now - 1750, ctx)
    assert r_edhec is not None and r_edhec[0] == "edhec" and r_edhec[1] == "VALUE"

    # URL perso non pro classée waste sans fuite de domaine/titre
    r_priv = context_engine.attribute_segment("com.brave.Browser", "", now - 650, now - 550, ctx)
    assert r_priv is not None and r_priv[0] == "waste" and r_priv[1] == "WASTE"
    assert "private-distraction" not in r_priv[2] and "Secret Feed" not in r_priv[2]

    # Échantillon live + ligne Temps d'écran Brave reclassés dans le dashboard
    store.add_activity_sample(now - 1800, today, 1800, "mac_live", "Mac", "com.brave.Browser", "Brave Browser", "", "unclassified", "VALUE")
    d = activity.dashboard(reg, period="today", day=today, os_db_path=tmp_path / "no_os.db", sync_screentime=False)
    edhec_row = next((p for p in d["work_summary"] if p["id"] == "edhec"), None)
    assert edhec_row is not None and edhec_row["total_s"] == 1800
    assert "EDHEC / Études" in edhec_row["topics"]
    assert "private-distraction" not in json.dumps(d)


def test_antigravity_turns_browser_dwell_and_temporal_smoothing(env, tmp_path, monkeypatch):
    reg = registry.load()
    base_dt = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    today = base_dt.strftime("%Y-%m-%d")
    t0 = base_dt.timestamp()

    # 1. Antigravity DB + transcript avec salves distinctes : EDHEC vs Orchestrator (avec FTMO dans le titre)
    ag_db = tmp_path / "conversation_summaries.db"
    con = sqlite3.connect(ag_db)
    con.execute("""
        CREATE TABLE conversation_summaries (
            conversation_id TEXT PRIMARY KEY,
            title TEXT,
            workspace_uris TEXT,
            last_modified_time TEXT,
            last_user_input_time TEXT
        )
    """)
    con.execute(
        "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?)",
        (
            "conv-edhec",
            "Financial Analysis And Valuation Revision",
            '["file:///Users/x/Documents/EDHEC"]',
            datetime.fromtimestamp(t0 + 4800).isoformat(),
            datetime.fromtimestamp(t0 + 4700).isoformat(),
        ),
    )
    con.execute(
        "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?)",
        (
            "conv-orch",
            "[Orchestrator] Comptes live FTMO & suivi Brave",
            '["file:///Users/x/Projets/Horacle%20Orchestrator"]',
            datetime.fromtimestamp(t0 + 6000).isoformat(),
            datetime.fromtimestamp(t0 + 5900).isoformat(),
        ),
    )
    con.commit()
    con.close()

    # 2. Brave avec 1 vidéo YouTube EDHEC (classée edhec par titre sans fuite) + lecture silencieuse 15 min
    def _chrome_us(ts_unix: float) -> int:
        return int((ts_unix + context_engine._CHROME_EPOCH_OFFSET) * 1_000_000)

    brave_def = tmp_path / "brave_prof" / "Default"
    brave_def.mkdir(parents=True)
    bdb = brave_def / "History"
    bcon = sqlite3.connect(bdb)
    bcon.executescript("""
        CREATE TABLE urls (id INTEGER PRIMARY KEY, url TEXT, title TEXT);
        CREATE TABLE visits (id INTEGER PRIMARY KEY, url INTEGER, visit_time INTEGER);
    """)
    bcon.execute("INSERT INTO urls VALUES (1, 'https://www.youtube.com/watch?v=edu1', 'Linear Regression Econometrics Lecture 2')")
    bcon.execute("INSERT INTO visits VALUES (1, 1, ?)", (_chrome_us(t0 + 2700),))
    bcon.commit()
    bcon.close()

    monkeypatch.setattr(context_engine, "ANTIGRAVITY_DB", ag_db)
    monkeypatch.setattr(context_engine, "ANTIGRAVITY_BRAIN_DIR", tmp_path / "no_ag_brain")
    monkeypatch.setattr(context_engine, "ZEN_PROFILES_DIR", tmp_path / "no_zen")
    monkeypatch.setattr(context_engine, "BRAVE_PROFILES_DIR", tmp_path / "brave_prof")
    monkeypatch.setattr(context_engine, "CLAUDE_PROJECTS_DIR", tmp_path / "no_claude")
    monkeypatch.setattr(context_engine, "CLAUDE_DESKTOP_SESSIONS_DIR", tmp_path / "no_claude_desk")
    monkeypatch.setattr(context_engine, "SPOTLIGHT_ENABLED", False)
    monkeypatch.setattr(github_tracker, "local_git_activity", lambda _r, days=30: [])
    monkeypatch.setattr(github_tracker, "summary", lambda _r, days=30, refresh=False: {
        "ok": True, "owner": "OptiWealthSolutions", "remote_ok": False, "remote_error": "", "fetched_at": "",
        "total_commits": 0, "total_insertions": 0, "total_deletions": 0, "total_prs_merged": 0, "total_prs_open": 0,
        "streak_days": 0, "by_project": {}, "daily": [], "repos": [], "recent_commits": [], "recent_prs": [],
    })

    # Simulation d'une vraie session : Preview (20m EDHEC) -> Claude Desktop (25m sans titre, historiquement stocké 'orchestrator' sans rule_id) -> Brave lecture silencieuse (10m)
    for i in range(20):
        store.add_activity_sample(t0 + i * 60, today, 60, "mac_live", "Mac", "com.apple.Preview", "Preview", "", "edhec", "VALUE")
    for i in range(20, 45):
        store.add_activity_sample(t0 + i * 60, today, 60, "mac_live", "Mac", "com.anthropic.claudefordesktop", "Claude", "", "orchestrator", "VALUE")
    for i in range(45, 55):
        store.add_activity_sample(t0 + i * 60, today, 60, "mac_live", "Mac", "com.brave.Browser", "Brave Browser", "", "unclassified", "VALUE")
    # 5 min Antigravity sur EDHEC + 5 min Antigravity sur Orchestrator (FTMO)
    for i in range(78, 83):
        store.add_activity_sample(t0 + i * 60, today, 60, "mac_live", "Mac", "com.google.antigravity", "Antigravity", "", "unclassified", "VALUE")
    for i in range(98, 103):
        store.add_activity_sample(t0 + i * 60, today, 60, "mac_live", "Mac", "com.google.antigravity", "Antigravity", "", "unclassified", "VALUE")

    d = activity.dashboard(reg, period="today", day=today, os_db_path=tmp_path / "no_os.db", sync_screentime=False)
    by_p = {p["id"]: p for p in d["projects"]}

    # Claude Desktop entre Preview et Brave lecture doit être lissé en EDHEC (55m continu -> Deep Work >= 45m !)
    # + les 5m Antigravity EDHEC = 60m = 3600s
    assert by_p["edhec"]["total_s"] == 3600
    assert by_p["edhec"]["deep_work_s"] >= 2700
    assert by_p["orchestrator"]["total_s"] == 300  # seulement les 5m sur [Orchestrator] Comptes live FTMO
    assert "proplab" not in by_p
    assert "Linear Regression Econometrics Lecture 2" not in json.dumps(d)


def test_block_reclassify_and_native_deliverables(env, monkeypatch, tmp_path):
    from orchestrator import learn_hub, perso

    reg = registry.load()
    today = datetime.now().strftime("%Y-%m-%d")
    base_dt = datetime.strptime(f"{today} 11:00", "%Y-%m-%d %H:%M")
    t0 = base_dt.timestamp()

    # 1. Échantillons Brave multi-projets par défaut
    for i in range(15):
        store.add_activity_sample(t0 + i * 60, today, 60, "mac_live", "Mac", "com.brave.Browser", "Brave Browser", "", "unclassified", "VALUE")

    # 2. Livrables natifs orchestrator.db (learn_cards + polyglot_evaluations + perso_tasks)
    learn_hub._con().close()
    perso._con().close()
    with store._connect() as con:
        con.execute("INSERT INTO learn_topics(title, domain, status, created_at, updated_at) VALUES ('Finance', 'edhec', 'EN_COURS', ?, ?)", (today, today))
        tid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        con.execute("INSERT INTO learn_cards(topic_id, front, back, due, reps, last_review, created_at) VALUES (?, 'CAPM?', 'Beta', ?, 1, ?, ?)", (tid, today, f"{today}T10:00:00Z", today))
        con.execute("INSERT INTO polyglot_evaluations(article_id, lang, oral_score, written_score, day_key, created_at) VALUES (1, 'en', 8, 8, ?, ?)", (today, f"{today}T10:05:00Z"))
        con.execute("INSERT INTO perso_tasks(title, quadrant, context, status, created_at, updated_at, completed_at) VALUES ('Revoir cours EDHEC', 'Q1', 'EDHEC', 'DONE', ?, ?, ?)", (today, today, f"{today}T10:10:00Z"))

    # 3. API block-reclassify doit surcharger même un bundle multi-projets
    monkeypatch.setattr(activity, "_LAST_ST_STATUS", {"ok": True, "permission_required": False, "devices": ["Mac"]})
    monkeypatch.setattr(activity, "_LAST_ST_SYNC_TS", time.time())
    monkeypatch.setattr(context_engine, "ANTIGRAVITY_DB", tmp_path / "no_ag.db")
    monkeypatch.setattr(context_engine, "ANTIGRAVITY_BRAIN_DIR", tmp_path / "no_ag_brain")
    monkeypatch.setattr(context_engine, "ZEN_PROFILES_DIR", tmp_path / "no_zen")
    monkeypatch.setattr(context_engine, "BRAVE_PROFILES_DIR", tmp_path / "no_brave")
    monkeypatch.setattr(context_engine, "CLAUDE_PROJECTS_DIR", tmp_path / "no_claude")
    monkeypatch.setattr(context_engine, "CLAUDE_DESKTOP_SESSIONS_DIR", tmp_path / "no_cd")
    monkeypatch.setattr(context_engine, "SPOTLIGHT_ENABLED", False)
    monkeypatch.setattr(activity, "ANKI_DESKTOP_ROOT", tmp_path / "no_anki")
    monkeypatch.setattr(github_tracker, "local_git_activity", lambda _r, days=30: [])
    monkeypatch.setattr(github_tracker, "summary", lambda _r, days=30, refresh=False: {
        "ok": True, "owner": "OptiWealthSolutions", "remote_ok": False, "remote_error": "", "fetched_at": "",
        "total_commits": 0, "total_insertions": 0, "total_deletions": 0, "total_prs_merged": 0, "total_prs_open": 0,
        "streak_days": 0, "by_project": {}, "daily": [], "repos": [], "recent_commits": [], "recent_prs": [],
    })

    client = TestClient(main.app)
    res = client.post(
        "/api/activity/block-reclassify",
        json={"day": today, "start_ts": t0, "end_ts": t0 + 15 * 60, "project": "edhec"},
    )
    assert res.status_code == 200 and res.json()["ok"] is True

    d = activity.dashboard(reg, period="today", day=today, os_db_path=tmp_path / "no_os.db", sync_screentime=False)
    by_p = {p["id"]: p for p in d["projects"]}
    assert by_p["edhec"]["total_s"] == 900
    kinds = {dl["kind"] for dl in by_p["edhec"]["deliverables"]}
    assert {"learn_cards", "polyglot", "task"}.issubset(kinds)


def test_screentime_fast_incremental_sync(monkeypatch):
    calls: list[int] = []
    monkeypatch.setattr(activity, "_LAST_ST_STATUS", None)
    monkeypatch.setattr(activity, "_LAST_ST_SYNC_TS", 0.0)
    monkeypatch.setattr(activity, "_ST_FULL_BACKFILL_DONE", True)  # évite le thread async en test

    def fake_sync(days=30, classify_fn=None):
        calls.append(days)
        return {"ok": True, "days": days, "permission_required": False}

    monkeypatch.setattr(screentime, "sync_to_store", fake_sync)
    st = activity._screentime_status([], force_sync=False)
    assert st["ok"] is True
    assert calls == [2]

