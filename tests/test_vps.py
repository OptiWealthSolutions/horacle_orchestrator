"""Tests du pont SSH VPS Nord ↔ Mac : configuration, sécurité, générateur MT5 .ini, dry-run, parseurs et API.

Aucun appel réseau SSH réel ni écriture dans le dossier `data/` du dépôt.
"""

from __future__ import annotations

import json
import sqlite3
import stat

import pytest
from fastapi.testclient import TestClient

from orchestrator import store, vps
from orchestrator.bridges import vps as vps_bridge
from orchestrator.main import app


@pytest.fixture()
def vps_env(tmp_path, monkeypatch):
    """Isole totalement SQLite et `data/vps/` dans `tmp_path`."""
    db_path = tmp_path / "orch_test.db"

    def connect(path=db_path):
        c = sqlite3.connect(path)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(store, "DB_PATH", db_path)
    monkeypatch.setattr(store, "_connect", connect)
    store.init(db_path)

    vdir = tmp_path / "vps"
    monkeypatch.setattr(vps, "VPS_DIR", vdir)
    monkeypatch.setattr(vps, "CONFIG_PATH", vdir / "config.json")
    monkeypatch.setattr(vps, "RESULTS_DIR", vdir / "results")
    vps_bridge.invalidate()
    return tmp_path


def test_default_config_and_save_validation(vps_env):
    cfg = vps.load_config()
    assert cfg["enabled"] is False
    st = vps.config_status(cfg)
    assert st["connection_state"] == "unconfigured"

    saved = vps.save_config({
        "enabled": False,
        "ssh_alias": "vps-nord",
        "host": "203.0.113.10",
        "port": 2222,
        "user": "Administrator",
        "identity_file": "~/.ssh/id_ed25519_vps",
        "os_type": "windows",
        "strict_host_key": "yes",
    })
    assert saved["port"] == 2222
    assert saved["ssh_alias"] == "vps-nord"
    mode = stat.S_IMODE(vps.CONFIG_PATH.stat().st_mode)
    assert mode == 0o600
    assert vps.config_status(saved)["connection_state"] == "disabled"

    with pytest.raises(vps.VpsError):
        vps.save_config({"port": 70000})
    with pytest.raises(vps.VpsError):
        vps.save_config({"strict_host_key": "no"})
    with pytest.raises(vps.VpsError):
        vps.save_config({"host": "1.2.3.4; rm -rf /"})
    with pytest.raises(vps.VpsError):
        vps.save_config({"remote_work_dir": r"C:\Horacle & calc.exe"})


def test_ssh_and_scp_argv_hardening(vps_env):
    cfg = vps.save_config({
        "enabled": False,
        "host": "198.51.100.5",
        "port": 2222,
        "user": "trader",
        "identity_file": "~/.ssh/id_ed25519_test",
        "strict_host_key": "yes",
    })
    argv = vps.build_ssh_argv(cfg, "echo HORACLE_VPS_OK")
    joined = " ".join(argv)
    assert argv[0] == "ssh"
    assert "BatchMode=yes" in joined
    assert "PasswordAuthentication=no" in joined
    assert "IdentitiesOnly=yes" in joined
    assert "StrictHostKeyChecking=yes" in joined
    assert "-p 2222" in joined
    assert argv[-2:] == ["trader@198.51.100.5", "echo HORACLE_VPS_OK"]

    scp_argv = vps.build_scp_argv(cfg, "tester.ini", r"trader@198.51.100.5:C:\HoracleVPS\tester.ini")
    assert scp_argv[0] == "scp"
    assert "-P" in scp_argv and "2222" in scp_argv


def test_mt5_ini_generation_and_validation():
    ini = vps.build_mt5_ini({
        "expert": r"Horacle\TrendBreakout.ex5",
        "symbol": "EURUSD",
        "timeframe": "H1",
        "model": 4,
        "from_date": "2024-01-01",
        "to_date": "2025-12-31",
        "deposit": 100000,
        "currency": "USD",
        "leverage": 100,
        "optimization": 2,
        "forward_mode": 4,
        "forward_date": "2025-06-01",
        "inputs": "RiskPct=1.0\nAtrPeriod=14",
    }, remote_report="job123.xml")
    assert "[Tester]" in ini
    assert "Model=4" in ini
    assert "FromDate=2024.01.01" in ini
    assert "ToDate=2025.12.31" in ini
    assert "ForwardDate=2025.06.01" in ini
    assert "Optimization=2" in ini
    assert "[TesterInputs]" in ini
    assert "RiskPct=1.0" in ini
    assert "ShutdownTerminal=1" in ini

    with pytest.raises(vps.VpsError):
        vps.build_mt5_ini({"expert": r"..\evil.ex5", "symbol": "EURUSD"})
    with pytest.raises(vps.VpsError):
        vps.build_mt5_ini({"expert": "EA.ex5", "symbol": "EUR;USD"})
    with pytest.raises(vps.VpsError):
        vps.build_mt5_ini({"expert": "EA.ex5", "symbol": "EURUSD", "from_date": "2025-12-31", "to_date": "2024-01-01"})


def test_dry_run_jobs_and_disabled_ssh_refusals(vps_env):
    for kind, params in (
        ("mt5_backtest", {"expert": r"Horacle\EA.ex5", "symbol": "EURUSD", "timeframe": "H1"}),
        ("mt5_compile", {"source_mq5": r"Experts\Horacle\EA.mq5"}),
        ("python_offload", {"script_rel": "scripts/mc.py", "script_args": "--trials 10000"}),
        ("vps_health", {}),
    ):
        job = vps.create_job(kind, params, dry_run=True)
        assert job["status"] == "prepared"
        assert job["dry_run"] is True
        jdir = vps.RESULTS_DIR / job["job_uid"]
        assert (jdir / "meta.json").is_file()
        assert (jdir / "plan.txt").is_file()
        assert (jdir / "runner.log").is_file()
        if kind == "mt5_backtest":
            assert (jdir / "tester.ini").is_file()

    with pytest.raises(vps.VpsError, match="désactivé"):
        vps.test_connection()
    with pytest.raises(vps.VpsError, match="désactivé"):
        vps.probe_health()
    with pytest.raises(vps.VpsError, match="désactivé"):
        vps.create_job("mt5_backtest", {"expert": "EA.ex5", "symbol": "EURUSD"}, dry_run=False)


def test_import_parsers_xml_json_csv(vps_env):
    xml_report = """<?xml version="1.0" encoding="UTF-8"?>
    <Report>
      <TotalNetProfit>15420.50</TotalNetProfit>
      <GrossProfit>28900.00</GrossProfit>
      <GrossLoss>-13479.50</GrossLoss>
      <ProfitFactor>2.14</ProfitFactor>
      <SharpeRatio>1.87</SharpeRatio>
      <RecoveryFactor>3.42</RecoveryFactor>
      <Metric name="Balance Drawdown Relative" value="4.25%" />
      <TotalTrades>128</TotalTrades>
      <Deals>
        <Deal ticket="1001" symbol="EURUSD" type="buy" profit="245.50" />
        <Deal ticket="1002" symbol="EURUSD" type="sell" profit="-110.00" />
      </Deals>
    </Report>"""
    j_xml = vps.import_result("mt5_run.xml", xml_report, title="MT5 XML test", strategy_id="STRAT_1", symbol="EURUSD", timeframe="H1")
    assert j_xml["status"] == "completed"
    assert j_xml["summary"]["net_profit"] == 15420.5
    assert j_xml["summary"]["sharpe_ratio"] == 1.87
    assert j_xml["summary"]["profit_factor"] == 2.14
    assert j_xml["summary"]["max_drawdown_pct"] == 4.25
    assert j_xml["summary"]["total_trades"] == 128

    detail_xml = vps.get_job_detail(j_xml["job_uid"])
    assert detail_xml["trades_preview"]["total_rows"] == 2

    json_payload = json.dumps({
        "metrics": {"net_profit": 8200.0, "sharpe_ratio": 1.45, "profit_factor": 1.65},
        "trades": [{"id": 1, "profit": 500}, {"id": 2, "profit": -100}],
    })
    j_json = vps.import_result("thanos_mc.json", json_payload, title="JSON import")
    assert j_json["summary"]["total_trades"] == 2
    assert j_json["summary"]["net_profit"] == 8200.0

    csv_payload = "ticket,symbol,profit\n1,XAUUSD,300.0\n2,XAUUSD,-100.0\n3,XAUUSD,200.0\n"
    j_csv = vps.import_result("trades.csv", csv_payload, title="CSV import", symbol="XAUUSD")
    assert j_csv["summary"]["total_trades"] == 3
    assert j_csv["summary"]["net_profit"] == 400.0
    assert j_csv["summary"]["profit_factor"] == 5.0
    assert j_csv["summary"]["win_rate_pct"] == 66.67


def test_api_routes_download_tunnels_and_csrf(vps_env):
    client = TestClient(app)

    # CSRF bloqué sur POST cross-origin
    r_csrf = client.post("/api/vps/config", json={"enabled": False}, headers={"Origin": "http://127.0.0.1:3001"})
    assert r_csrf.status_code == 403
    r_csrf_job = client.post("/api/vps/jobs", json={"kind": "vps_health"}, headers={"Origin": "http://127.0.0.1:3001"})
    assert r_csrf_job.status_code == 403

    # Lecture initiale + aperçu
    r_ov = client.get("/api/vps")
    assert r_ov.status_code == 200
    body = r_ov.json()
    assert body["ok"] is True
    assert len(body["profiles"]) == 8

    r_prev = client.post("/api/vps/preview", json={
        "kind": "mt5_backtest",
        "params": {"expert": r"Horacle\TestEA.ex5", "symbol": "GBPUSD", "timeframe": "H4"},
    })
    assert r_prev.status_code == 200
    assert "Symbol=GBPUSD" in r_prev.json()["ini_content"]

    # Import via API puis téléchargement et garde anti-traversal
    r_imp = client.post("/api/vps/jobs/import", json={
        "filename": "res.json",
        "content": json.dumps({"metrics": {"net_profit": 1234.5, "total_trades": 10}}),
        "title": "API Import",
    })
    assert r_imp.status_code == 200
    uid = r_imp.json()["job"]["job_uid"]

    r_dl = client.get(f"/api/vps/jobs/{uid}/download/summary.json")
    assert r_dl.status_code == 200
    assert json.loads(r_dl.text)["net_profit"] == 1234.5

    r_trav = client.get(f"/api/vps/jobs/{uid}/download/..%2Fconfig.json")
    assert r_trav.status_code in (400, 404)

    # Tunnels CRUD + refus démarrage hors ligne
    r_tun = client.post("/api/vps/tunnels", json={"name": "MT5 API", "local_port": 18840, "remote_port": 8840})
    assert r_tun.status_code == 200
    tid = r_tun.json()["tunnel"]["id"]

    r_start = client.post(f"/api/vps/tunnels/{tid}/start")
    assert r_start.status_code == 400

    r_bad_tun = client.post("/api/vps/tunnels", json={"name": "Bad", "local_port": 80, "remote_port": 80})
    assert r_bad_tun.status_code == 400

    r_del = client.delete(f"/api/vps/tunnels/{tid}")
    assert r_del.status_code == 200 and r_del.json()["ok"] is True


def test_remote_explorer_upload_and_bootstrap_mocked(vps_env, monkeypatch):
    import base64
    from types import SimpleNamespace

    vps.save_config({"enabled": True, "host": "100.72.135.100", "user": "llomb", "os_type": "windows"})

    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        if argv[0] == "scp":
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        cmd = argv[-1]
        if "-EncodedCommand " in cmd:
            b64_cmd = cmd.split("-EncodedCommand ", 1)[1].strip()
            cmd = base64.b64decode(b64_cmd).decode("utf-16le")
        if "Test-Path -LiteralPath" in cmd and "PSIsContainer" in cmd:
            return SimpleNamespace(returncode=0, stdout=json.dumps({
                "ok": True,
                "path": r"C:\HoracleVPS",
                "entries": [
                    {"name": "jobs", "full_path": r"C:\HoracleVPS\jobs", "is_dir": True, "size": None, "mtime": "2026-12-01T20:00:00Z"},
                    {"name": "TestEA.ex5", "full_path": r"C:\HoracleVPS\TestEA.ex5", "is_dir": False, "size": 4096, "mtime": "2026-12-01T20:05:00Z"},
                ],
            }), stderr="")
        if "OpenRead" in cmd:
            b64 = base64.b64encode(b"hello vps\n").decode()
            return SimpleNamespace(returncode=0, stdout=json.dumps({
                "ok": True, "path": r"C:\HoracleVPS\note.txt", "name": "note.txt", "size": 10, "truncated": False, "b64": b64,
            }), stderr="")
        if "New-Item -ItemType Directory" in cmd and "staging" in cmd:
            return SimpleNamespace(returncode=0, stdout=json.dumps({
                "ok": True, "work_dir": r"C:\HoracleVPS", "terminal": r"C:\Program Files\MetaTrader 5\terminal64.exe",
                "metaeditor": "", "common_files": r"C:\Users\llomb\AppData\Roaming\MetaQuotes\Terminal\Common\Files",
            }), stderr="")
        if "New-Item -ItemType Directory" in cmd:
            return SimpleNamespace(returncode=0, stdout=json.dumps({"ok": True, "path": r"C:\HoracleVPS\uploads"}), stderr="")
        if "Get-Process" in cmd:
            return SimpleNamespace(returncode=0, stdout=json.dumps({
                "ok": True, "processes": [{"pid": 4321, "name": "terminal64", "mem_mb": 210.5, "cpu_s": 12.3, "title": "MetaTrader 5"}],
            }), stderr="")
        if "Remove-Item" in cmd:
            return SimpleNamespace(returncode=0, stdout=json.dumps({"ok": True, "deleted": r"C:\HoracleVPS\old.txt"}), stderr="")
        return SimpleNamespace(returncode=0, stdout=json.dumps({"ok": True}), stderr="")

    monkeypatch.setattr(vps.subprocess, "run", fake_run)
    monkeypatch.setattr(vps.shutil, "which", lambda name: f"/usr/bin/{name}")

    client = TestClient(app)

    r_fs = client.get("/api/vps/fs")
    assert r_fs.status_code == 200
    assert r_fs.json()["path"] == r"C:\HoracleVPS"
    assert len(r_fs.json()["entries"]) == 2

    r_prev = client.get("/api/vps/fs/preview", params={"path": r"C:\HoracleVPS\note.txt"})
    assert r_prev.status_code == 200 and r_prev.json()["content"] == "hello vps\n"

    b64_payload = base64.b64encode(b"input Risk = 1.0;\n").decode()
    r_up = client.post("/api/vps/fs/upload", json={
        "remote_dir": r"C:\HoracleVPS\uploads",
        "filename": "MyEA.mq5",
        "content_b64": b64_payload,
    })
    assert r_up.status_code == 200
    assert r_up.json()["remote_path"] == r"C:\HoracleVPS\uploads\MyEA.mq5"
    assert any(c[0] == "scp" for c in calls)

    # Upload depuis un fichier local du Mac
    local_src = vps_env / "local_strat.set"
    local_src.write_text("Lot=0.1\n", encoding="utf-8")
    r_up_local = client.post("/api/vps/fs/upload", json={
        "remote_dir": r"C:\HoracleVPS\uploads",
        "local_path": str(local_src),
    })
    assert r_up_local.status_code == 200
    assert r_up_local.json()["filename"] == "local_strat.set"

    r_boot = client.post("/api/vps/bootstrap")
    assert r_boot.status_code == 200 and r_boot.json()["ok"] is True

    r_proc = client.get("/api/vps/processes")
    assert r_proc.status_code == 200 and r_proc.json()["processes"][0]["name"] == "terminal64"

    # Protection contre la suppression de chemins système ou traversal
    r_prot = client.delete("/api/vps/fs", params={"path": r"C:\Windows"})
    assert r_prot.status_code == 400
    r_del = client.delete("/api/vps/fs", params={"path": r"C:\HoracleVPS\old.txt"})
    assert r_del.status_code == 200 and r_del.json()["ok"] is True
    r_csrf = client.post("/api/vps/fs/upload", json={"remote_dir": r"C:\HoracleVPS", "local_path": str(local_src)},
                         headers={"Origin": "http://127.0.0.1:3001"})
    assert r_csrf.status_code == 403

    # Upload d'un dossier complet + fichier binaire (.ex5)
    bundle = vps_env / "ea_bundle"
    bundle.mkdir()
    (bundle / "Test.ex5").write_bytes(b"\x00\x01\x02EX5BIN")
    r_dir = client.post("/api/vps/fs/upload", json={"remote_dir": r"C:\HoracleVPS\staging", "local_path": str(bundle)})
    assert r_dir.status_code == 200 and r_dir.json()["files_count"] == 1
    assert any("-r" in c for c in calls if c[0] == "scp")

    bin_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\n\x00\x00").decode()
    r_bin = client.post("/api/vps/fs/upload", json={"remote_dir": r"C:\HoracleVPS\uploads", "filename": "snap.png", "content_b64": bin_b64})
    assert r_bin.status_code == 200 and r_bin.json()["filename"] == "snap.png"
    assert vps._scp_remote_path(r"C:\HoracleVPS\a.txt", True) == "/C:/HoracleVPS/a.txt"


def test_parse_french_mt5_html_report(vps_env):
    html_rep = """<!DOCTYPE html><html><body><table>
      <tr><td>Profit Total Net:</td><td>-41.59</td><td>Solde Drawdown Relatif:</td><td>0.10% (100.09)</td></tr>
      <tr><td>Profit brut:</td><td>58.50</td><td>Facteur de profit:</td><td>0.58</td></tr>
      <tr><td>Ratio de Sharpe:</td><td>-0.10</td><td>Nb trades:</td><td>4</td></tr>
      <tr><td>Positions gagnantes (% du total):</td><td>2 (50.00%)</td></tr>
      <tr><th>Heure</th><th>Opération</th><th>Symbole</th><th>Type</th><th>Direction</th><th>Volume</th><th>Prix</th><th>Ordre</th><th>Commission</th><th>Echange</th><th>Profit</th><th>Solde</th></tr>
      <tr><td>2025.10.02 03:04:40</td><td>3</td><td>EURUSD</td><td>buy</td><td>out</td><td>0.1</td><td>1.17350</td><td>3</td><td>0.00</td><td>-0.30</td><td>-4.30</td><td>99 995.40</td></tr>
      <tr><td>2025.10.14 04:24:40</td><td>7</td><td>EURUSD</td><td>buy</td><td>out</td><td>0.1</td><td>1.15712</td><td>7</td><td>0.00</td><td>-0.10</td><td>31.70</td><td>99 931.51</td></tr>
    </table></body></html>"""
    j = vps.import_result("rep.htm", html_rep, title="MT5 FR HTML")
    assert j["summary"]["net_profit"] == -41.59
    assert j["summary"]["profit_factor"] == 0.58
    assert j["summary"]["sharpe_ratio"] == -0.1
    assert j["summary"]["max_drawdown_pct"] == 0.1
    assert j["summary"]["total_trades"] == 4
    assert j["summary"]["win_rate_pct"] == 50.0
    det = vps.get_job_detail(j["job_uid"])
    assert det["trades_preview"]["total_rows"] == 2
