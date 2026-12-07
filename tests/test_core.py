"""Tests de l'orchestrateur : registre, base, garde-fous des actions. Aucun service réel n'est touché."""

from __future__ import annotations

import asyncio
import textwrap

import pytest

from orchestrator import control, registry, store


def _reg(tmp_path, body: str):
    p = tmp_path / "services.toml"
    p.write_text(textwrap.dedent(body), encoding="utf-8")
    return registry.load(p)


BASE = """
[[project]]
id = "p"
name = "P"
"""


def test_real_registry_is_valid():
    reg = registry.load()
    assert reg.port == 8700
    assert {"thanos", "proplab", "hub", "research", "os"} <= set(reg.projects)
    for s in reg.services.values():
        assert s.project in reg.projects
        if s.control == "process":
            assert s.match and s.port and s.cmd


@pytest.mark.parametrize("svc, msg", [
    ('id="a"\nproject="zz"\nname="A"\nkind="job"\ncontrol="launchd"\nlabel="x"', "projet inconnu"),
    ('id="a"\nproject="p"\nname="A"\nkind="server"\ncontrol="launchd"\nlabel="x"', "port"),
    ('id="a"\nproject="p"\nname="A"\nkind="server"\nport=1\ncontrol="process"\ncwd="/"\ncmd=["x"]', "match"),
    ('id="a"\nproject="p"\nname="A"\nkind="job"\ncontrol="shell"', "control"),
])
def test_registry_rejects_bad_services(tmp_path, svc, msg):
    with pytest.raises(registry.RegistryError, match=msg):
        _reg(tmp_path, BASE + "\n[[service]]\n" + svc)


def test_duplicate_service(tmp_path):
    s = '\n[[service]]\nid="a"\nproject="p"\nname="A"\nkind="job"\ncontrol="launchd"\nlabel="x"\n'
    with pytest.raises(registry.RegistryError, match="double"):
        _reg(tmp_path, BASE + s + s)


def test_store_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(store, "_connect", lambda path=tmp_path / "t.db": store.sqlite3.connect(path))
    con = store.sqlite3.connect(tmp_path / "t.db")
    con.executescript(store.SCHEMA)
    con.close()

    def connect(path=tmp_path / "t.db"):
        c = store.sqlite3.connect(path)
        c.row_factory = store.sqlite3.Row
        return c

    monkeypatch.setattr(store, "_connect", connect)
    store.log_event("svc", "start", True, "ok")
    assert store.events()[0]["action"] == "start"
    store.add_samples([("svc", "up", 10.0), ("svc2", "down", None)], retention_days=7)
    h = store.history(24, 48)
    assert h["svc"]["uptime"] == 1.0 and h["svc2"]["uptime"] == 0.0
    assert "down" in h["svc2"]["strip"]
    store.save_digest("2026-01-01", {"x": 1})
    assert store.load_digest("2026-01-01") == {"x": 1}


def test_unknown_action_is_refused():
    svc = registry.load().services["thanos-ui"]
    with pytest.raises(control.ControlError):
        asyncio.run(control.act(svc, "rm -rf"))


def test_disabled_service_cannot_start_and_probes_idle(tmp_path):
    reg = _reg(tmp_path, BASE + '\n[[service]]\nid="app1"\nproject="p"\nname="App"\nkind="app"\nrole="app"\ncontrol="app"\nenabled=false\napp="/Applications/NoSuch.app"\nprocess="NoSuchApp"\n')
    svc = reg.services["app1"]
    assert svc.enabled is False
    with pytest.raises(control.ControlError, match="désactivé"):
        asyncio.run(control.act(svc, "start"))
    from orchestrator import health
    res = asyncio.run(health.probe_all(reg))
    assert res["app1"]["state"] == "idle"
    assert res["app1"]["detail"] == "désactivé"


def test_owned_pids_require_match(monkeypatch):
    """Un PID qui écoute sur le port mais dont la commande ne contient pas `match` n'est jamais visé."""
    svc = registry.load().services["proplab-banc"]

    async def fake_listening(port):
        return [111, 222]

    async def fake_run(*args, timeout=4.0):
        pid = args[-1]
        return 0, {"111": "/x/.venv/bin/python tools/banc.py --port 8830", "222": "/usr/bin/python -m other"}[pid]

    monkeypatch.setattr(control, "listening_pids", fake_listening)
    monkeypatch.setattr(control, "_run", fake_run)
    monkeypatch.setattr(control, "_pidfile_pids", lambda s: set())
    assert asyncio.run(control._owned_pids(svc)) == [111]


def test_owned_pids_matches_parent_when_title_rewritten(monkeypatch):
    """Un worker qui réécrit `process.title` (ex. Next.js `next-server`) est reconnu via son parent."""
    svc = registry.load().services["capitalis-web"]

    async def fake_listening(port):
        return [333, 444]

    async def fake_run(*args, timeout=4.0):
        fmt, pid = args[2], args[-1]
        if fmt == "command=":
            return 0, {
                "333": "next-server (v14.2.35)",
                "330": "node /app/node_modules/.bin/next dev --port 3002",
                "444": "/usr/bin/python -m http.server 3002",
                "1": "/sbin/launchd",
            }[pid]
        if fmt == "ppid=":
            return 0, {"333": "330", "444": "1"}[pid]
        raise AssertionError(args)

    monkeypatch.setattr(control, "listening_pids", fake_listening)
    monkeypatch.setattr(control, "_run", fake_run)
    monkeypatch.setattr(control, "_pidfile_pids", lambda s: set())
    assert asyncio.run(control._owned_pids(svc)) == [333]


def test_resolve_exe_handles_relative_absolute_and_path(tmp_path, monkeypatch):
    from pathlib import Path

    assert control._resolve_exe(tmp_path, "/usr/bin/env") == Path("/usr/bin/env")
    assert control._resolve_exe(tmp_path, "node_modules/.bin/next") == tmp_path / "node_modules/.bin/next"
    monkeypatch.setattr(control.shutil, "which", lambda name: "/opt/homebrew/bin/npm" if name == "npm" else None)
    assert control._resolve_exe(tmp_path, "npm") == Path("/opt/homebrew/bin/npm")
    with pytest.raises(control.ControlError, match="PATH"):
        control._resolve_exe(tmp_path, "missing-bin")


def test_cross_origin_post_is_refused():
    from fastapi.testclient import TestClient

    from orchestrator.main import app

    c = TestClient(app)
    r = c.post("/api/services/thanos-ui/frobnicate", headers={"Origin": "http://127.0.0.1:3001"})
    assert r.status_code == 403
    r = c.post("/api/services/nope/start")
    assert r.status_code == 404


def test_md_sections_tables_bullets_paras():
    from orchestrator.bridges import md_sections

    s = md_sections("# T\n\nStatut : **a**\nsuite.\n\n## Tab\n\n| a | b |\n|---|---|\n| 1 | `2` |\n\n- x\n  y\n- z\n")
    assert s[0]["title"] == "T" and s[0]["paras"] == ["Statut : a suite."]
    assert s[1]["tables"] == [{"head": ["a", "b"], "rows": [["1", "2"]]}]
    assert s[1]["bullets"] == ["x y", "z"]


def test_roles_and_core():
    reg = registry.load()
    roles = {s.id: s.role for s in reg.services.values()}
    assert roles["apply-web"] == "dev" and roles["research-api"] == "api" and roles["proplab-banc"] == "ui"
    assert all((s.kind == "job") == (s.role == "job") for s in reg.services.values())
    # chaque projet a un cœur à allumer depuis sa tuile
    assert all(any(s.is_core for s in reg.by_project(p)) for p in reg.projects)


def test_bad_role_rejected(tmp_path):
    f = tmp_path / "s.toml"
    f.write_text('[[project]]\nid="p"\nname="P"\n[[service]]\nid="s"\nproject="p"\nname="S"\nkind="app"\n'
                 'control="app"\napp="/x.app"\nprocess="x"\nrole="banana"\n')
    with pytest.raises(registry.RegistryError):
        registry.load(f)


def test_backup_roundtrip_and_prune(tmp_path, monkeypatch):
    import gzip
    import sqlite3

    from orchestrator import backups

    src = tmp_path / "src.db"
    with sqlite3.connect(src) as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("CREATE TABLE t (x INTEGER)")
        c.executemany("INSERT INTO t VALUES (?)", [(i,) for i in range(100)])
    mtime = src.stat().st_mtime
    monkeypatch.setattr(backups, "BACKUPS", tmp_path / "bk")
    reg = registry.Registry(backup_days=2)
    reg.projects["p"] = registry.Project(id="p", name="P")
    reg.databases["d"] = registry.Database(id="d", project="p", name="D", path=str(src))
    reg.databases["missing"] = registry.Database(id="missing", project="p", name="M", path=str(tmp_path / "nope.db"))
    m = backups.run(reg, day="2026-01-01")
    res = {r["id"]: r for r in m["results"]}
    assert res["d"]["ok"] and res["d"]["check"] == "ok"
    assert not res["missing"]["ok"] and res["missing"]["error"] == "base introuvable"
    assert src.stat().st_mtime == mtime  # source jamais écrite
    out = tmp_path / "restored.db"
    out.write_bytes(gzip.decompress((tmp_path / "bk/2026-01-01/d.db.gz").read_bytes()))
    assert sqlite3.connect(out).execute("SELECT count(*) FROM t").fetchone()[0] == 100
    for day in ("2026-01-02", "2026-01-03"):
        backups.run(reg, day=day)
    (tmp_path / "bk/notes").mkdir()  # un dossier qui n'est pas une date n'est jamais supprimé
    backups.prune(2)
    assert sorted(p.name for p in (tmp_path / "bk").iterdir()) == ["2026-01-02", "2026-01-03", "notes"]
    st = backups.status(reg)
    assert st["databases"][0]["last"]["day"] == "2026-01-03"


def test_database_registry_validation(tmp_path):
    f = tmp_path / "s.toml"
    f.write_text('[[project]]\nid="p"\nname="P"\n[[database]]\nid="x"\nproject="ghost"\nname="X"\npath="/tmp/x.db"\n')
    with pytest.raises(registry.RegistryError):
        registry.load(f)


def test_agent_detection():
    from orchestrator.changes import agent_of
    assert agent_of("Laiho13", "Claude Opus 5.5 <noreply@anthropic.com>", "x") == "claude"
    assert agent_of("bot", "Gemini <gemini@google.com>", "x") == "gemini"
    assert agent_of("Léo", "", "x") == "humain"


def test_drift_flags_wrong_branch_and_tracked_db(tmp_path):
    import subprocess

    from orchestrator import drift
    from orchestrator.registry import Project

    def git(*a):
        subprocess.run(["git", "-C", str(tmp_path), *a], check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    (tmp_path / "app.db").write_bytes(b"x")
    (tmp_path / "a.py").write_text("x = 1\n")
    git("add", ".")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    git("switch", "-q", "-c", "feature/x")
    d = drift.project(Project(id="p", name="P", path=str(tmp_path), branch="main"))
    msgs = " ".join(i["msg"] for i in d["issues"] if i["level"] == "bad")
    assert d["branch"] == "feature/x" and "attendu « main »" in msgs and "app.db" in msgs


def test_agent_block_is_idempotent(tmp_path):
    import importlib.util

    spec = importlib.util.spec_from_file_location("agent_rules", registry.ROOT / "scripts/agent_rules.py")
    ar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ar)
    reg = registry.load()
    b = ar.block(reg, reg.projects["thanos"])
    doc = "# Titre\n\ntexte\n\n" + b.replace("develop", "ANCIEN") + "\n\nfin\n"
    new = ar.BLOCK_RE.sub(lambda _m: b, doc)
    assert new.count("HORACLE-ECOSYSTEM:START") == 1 and "ANCIEN" not in new and new.endswith("fin\n")
    assert ar.BLOCK_RE.sub(lambda _m: b, new) == new


def test_backup_verify_latest_and_corruption(tmp_path, monkeypatch):
    import sqlite3

    from orchestrator import backups

    src = tmp_path / "app.db"
    with sqlite3.connect(src) as c:
        c.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)")
        c.executemany("INSERT INTO items(name) VALUES (?)", [("a",), ("b",), ("c",)])

    reg = registry.load()
    reg.databases = {"app": registry.Database(id="app", project="p", name="App DB", path=str(src))}
    monkeypatch.setattr(backups, "BACKUPS", tmp_path / "bk")

    m = backups.run(reg, day="2026-12-07")
    assert m["results"][0]["ok"] is True
    assert backups.needs_verify() is True

    rep = backups.verify_latest(reg)
    assert rep["ok"] is True
    r0 = rep["results"][0]
    assert r0["sha_ok"] is True and r0["check"] == "ok" and r0["tables"] == 1 and r0["rows"] == 3
    assert backups.needs_verify() is False
    assert backups.status(reg)["last_verify"]["ok"] is True

    # Corruption du .db.gz -> échec détecté proprement sans lever d'exception
    (tmp_path / "bk" / "2026-12-07" / "app.db.gz").write_bytes(b"corrupted")
    bad = backups.verify_latest(reg)
    assert bad["ok"] is False and bad["results"][0]["ok"] is False
