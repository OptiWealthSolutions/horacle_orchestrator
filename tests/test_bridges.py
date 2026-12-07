"""Tests des ponts Hub (`data_tiers`, `refresh_tier`) et Research (`articles_csv`) sur serveur simulé.

Règle vérifiée : un pont ne lève jamais d'exception et renvoie `{"ok": False, "error": ...}` en cas d'échec.
"""

from __future__ import annotations

import json
import socket
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from orchestrator.bridges import hub, research


class _SimServer:
    """Serveur HTTP local ThreadingHTTPServer configurable par route pour simuler Hub et Research."""

    def __init__(self) -> None:
        self.routes: dict[tuple[str, str], Callable[[BaseHTTPRequestHandler, dict], None]] = {}
        self.requests: list[tuple[str, str, dict[str, list[str]]]] = []
        self.unblock = threading.Event()
        parent = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args) -> None:
                return

            def _handle(self, method: str) -> None:
                parsed = urlparse(self.path)
                query = parse_qs(parsed.query, keep_blank_values=True)
                parent.requests.append((method, parsed.path, query))
                fn = parent.routes.get((method, parsed.path))
                if fn is None:
                    body = b'{"detail": "not found"}'
                    self.send_response(404)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                fn(self, query)

            def do_GET(self) -> None:
                self._handle("GET")

            def do_POST(self) -> None:
                self._handle("POST")

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._httpd.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self.unblock.set()
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=2)


def _send_json(h: BaseHTTPRequestHandler, payload: object, status: int = 200) -> None:
    body = json.dumps(payload).encode("utf-8")
    h.send_response(status)
    h.send_header("Content-Type", "application/json")
    h.send_header("Content-Length", str(len(body)))
    h.end_headers()
    h.wfile.write(body)


def _send_text(h: BaseHTTPRequestHandler, text: str, content_type: str = "text/plain; charset=utf-8",
               status: int = 200) -> None:
    body = text.encode("utf-8")
    h.send_response(status)
    h.send_header("Content-Type", content_type)
    h.send_header("Content-Length", str(len(body)))
    h.end_headers()
    h.wfile.write(body)


def _closed_port_url() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    return f"http://127.0.0.1:{port}"


@pytest.fixture
def sim(monkeypatch):
    srv = _SimServer()
    monkeypatch.setattr(hub, "BASE", srv.base_url)
    monkeypatch.setattr(hub, "TIMEOUT", 1.0)
    monkeypatch.setattr(research, "BASE", srv.base_url)
    monkeypatch.setattr(research, "CATALOG_TIMEOUT", 1.0)
    try:
        yield srv
    finally:
        srv.close()


# ── hub.data_tiers ──────────────────────────────────────────────────────────────────────────────

def test_hub_data_tiers_merges_schedule_and_status(sim):
    sim.routes[("GET", "/api/admin/data/schedule")] = lambda h, q: _send_json(h, {
        "tiers": [
            {"id": "daily_bars", "label": "Cours quotidiens", "last_run": "2026-12-01T06:00:00Z",
             "next_run": "2026-12-02T06:00:00Z"},
            {"id": "catalog", "label": "Catalogue", "last_run": "2026-11-25T06:00:00Z", "next_run": None},
            {"id": "untracked", "label": "Sans statut"},
        ]
    })
    sim.routes[("GET", "/api/status")] = lambda h, q: _send_json(h, {
        "sources": [
            {"id": "data:daily_bars", "cadence": "quotidien", "age_hours": 1.5, "status": "ok",
             "stale": False, "refreshable": True},
            {"id": "data:catalog", "cadence": "hebdomadaire", "age_hours": 144.0, "status": "échec",
             "stale": 1, "refreshable": False},
            {"id": "model:edge_finder", "cadence": "quotidien", "age_hours": 0.5, "status": "ok"},
        ]
    })

    res = hub.data_tiers()
    assert res["ok"] is True
    assert len(res["tiers"]) == 3
    t0, t1, t2 = res["tiers"]
    assert t0 == {
        "id": "daily_bars", "label": "Cours quotidiens",
        "last_run": "2026-12-01T06:00:00Z", "next_run": "2026-12-02T06:00:00Z",
        "cadence": "quotidien", "age_hours": 1.5, "status": "ok", "stale": False, "refreshable": True,
    }
    assert t1["stale"] is True and t1["refreshable"] is False and t1["status"] == "échec"
    assert t2 == {
        "id": "untracked", "label": "Sans statut", "last_run": None, "next_run": None,
        "cadence": None, "age_hours": None, "status": None, "stale": False, "refreshable": True,
    }


@pytest.mark.parametrize("sched_status, status_code", [(500, 200), (200, 503)])
def test_hub_data_tiers_http_errors_never_raise(sim, sched_status, status_code):
    sim.routes[("GET", "/api/admin/data/schedule")] = lambda h, q: _send_json(
        h, {"tiers": []} if sched_status == 200 else {"error": "down"}, status=sched_status)
    sim.routes[("GET", "/api/status")] = lambda h, q: _send_json(
        h, {"sources": []} if status_code == 200 else {"error": "unavailable"}, status=status_code)

    res = hub.data_tiers()
    assert res["ok"] is False and res["error"]


def test_hub_data_tiers_invalid_json_never_raises(sim):
    sim.routes[("GET", "/api/admin/data/schedule")] = lambda h, q: _send_text(h, "not json{{{", "application/json")
    res = hub.data_tiers()
    assert res["ok"] is False and res["error"]


@pytest.mark.parametrize("bad_payload", [
    ["not", "a", "dict"],
    {"tiers": [{"label": "missing id"}]},
])
def test_hub_data_tiers_unexpected_payload_never_raises(sim, bad_payload):
    sim.routes[("GET", "/api/admin/data/schedule")] = lambda h, q: _send_json(h, bad_payload)
    sim.routes[("GET", "/api/status")] = lambda h, q: _send_json(h, {"sources": []})
    res = hub.data_tiers()
    assert res["ok"] is False and res["error"]


def test_hub_data_tiers_timeout_and_connection_refused_never_raise(sim, monkeypatch):
    def slow(h: BaseHTTPRequestHandler, q: dict) -> None:
        sim.unblock.wait(timeout=2.0)
        _send_json(h, {"tiers": []})

    sim.routes[("GET", "/api/admin/data/schedule")] = slow
    monkeypatch.setattr(hub, "TIMEOUT", 0.1)
    res_to = hub.data_tiers()
    assert res_to["ok"] is False and "Timeout" in res_to["error"]

    monkeypatch.setattr(hub, "BASE", _closed_port_url())
    res_conn = hub.data_tiers()
    assert res_conn["ok"] is False and res_conn["error"]


# ── hub.refresh_tier ────────────────────────────────────────────────────────────────────────────

def test_hub_refresh_tier_success(sim):
    sim.routes[("POST", "/api/admin/data/refresh/daily_bars")] = lambda h, q: _send_json(
        h, {"status": "started"}, status=202)
    res = hub.refresh_tier("daily_bars")
    assert res == {"ok": True, "tier": "daily_bars"}
    assert ("POST", "/api/admin/data/refresh/daily_bars", {}) in sim.requests


@pytest.mark.parametrize("code", [404, 500])
def test_hub_refresh_tier_http_errors_never_raise(sim, code):
    sim.routes[("POST", "/api/admin/data/refresh/bad")] = lambda h, q: _send_json(h, {"error": "nope"}, status=code)
    res = hub.refresh_tier("bad")
    assert res["ok"] is False and str(code) in res["error"]


def test_hub_refresh_tier_timeout_disconnect_and_refused_never_raise(sim, monkeypatch):
    def slow(h: BaseHTTPRequestHandler, q: dict) -> None:
        sim.unblock.wait(timeout=2.0)
        _send_json(h, {"ok": True})

    def drop(h: BaseHTTPRequestHandler, q: dict) -> None:
        h.connection.close()

    sim.routes[("POST", "/api/admin/data/refresh/slow")] = slow
    sim.routes[("POST", "/api/admin/data/refresh/drop")] = drop
    monkeypatch.setattr(hub, "TIMEOUT", 0.1)

    res_to = hub.refresh_tier("slow")
    assert res_to["ok"] is False and "Timeout" in res_to["error"]

    res_drop = hub.refresh_tier("drop")
    assert res_drop["ok"] is False and res_drop["error"]

    monkeypatch.setattr(hub, "BASE", _closed_port_url())
    res_conn = hub.refresh_tier("daily_bars")
    assert res_conn["ok"] is False and res_conn["error"]


# ── research.articles_csv ───────────────────────────────────────────────────────────────────────

def test_research_articles_csv_default_params_and_rows(sim):
    csv_body = "rank,ref,score,title\n1,R1,0.92,Fed Minutes\n2,R2,0.88,ECB Note\n"
    sim.routes[("GET", "/mcp/articles_catalog")] = lambda h, q: _send_text(h, csv_body, "text/csv; charset=utf-8")

    res = research.articles_csv()
    assert res == {"ok": True, "csv": csv_body, "rows": 2}
    _, path, query = sim.requests[-1]
    assert path == "/mcp/articles_catalog"
    assert query == {"hours": ["24"], "collapse": ["false"], "format": ["csv"]}


def test_research_articles_csv_custom_params_and_clamping(sim):
    header_only = "rank,ref,score,title\n"
    sim.routes[("GET", "/mcp/articles_catalog")] = lambda h, q: _send_text(h, header_only, "text/csv")

    res = research.articles_csv(hours=9999, min_score=7.5, types="macro,cb", zone="US", collapse=True)
    assert res == {"ok": True, "csv": header_only, "rows": 0}
    _, _, query = sim.requests[-1]
    assert query == {
        "hours": ["336"],
        "collapse": ["true"],
        "min_score": ["7.5"],
        "types": ["macro,cb"],
        "zone": ["US"],
        "format": ["csv"],
    }

    res_low = research.articles_csv(hours=0)
    assert res_low["ok"] is True
    assert sim.requests[-1][2]["hours"] == ["1"]


def test_research_articles_csv_empty_body_rows_zero(sim):
    sim.routes[("GET", "/mcp/articles_catalog")] = lambda h, q: _send_text(h, "", "text/csv")
    res = research.articles_csv()
    assert res == {"ok": True, "csv": "", "rows": 0}


@pytest.mark.parametrize("code", [404, 500])
def test_research_articles_csv_http_errors_never_raise(sim, code):
    sim.routes[("GET", "/mcp/articles_catalog")] = lambda h, q: _send_text(h, "err", status=code)
    res = research.articles_csv()
    assert res["ok"] is False and str(code) in res["error"]


def test_research_articles_csv_timeout_disconnect_and_refused_never_raise(sim, monkeypatch):
    def slow(h: BaseHTTPRequestHandler, q: dict) -> None:
        sim.unblock.wait(timeout=2.0)
        _send_text(h, "rank,ref\n")

    def drop(h: BaseHTTPRequestHandler, q: dict) -> None:
        h.connection.close()

    sim.routes[("GET", "/mcp/articles_catalog")] = slow
    monkeypatch.setattr(research, "CATALOG_TIMEOUT", 0.1)
    res_to = research.articles_csv()
    assert res_to["ok"] is False and "Timeout" in res_to["error"]

    sim.routes[("GET", "/mcp/articles_catalog")] = drop
    res_drop = research.articles_csv()
    assert res_drop["ok"] is False and res_drop["error"]

    monkeypatch.setattr(research, "BASE", _closed_port_url())
    res_conn = research.articles_csv()
    assert res_conn["ok"] is False and res_conn["error"]


def test_unified_macro_merges_hub_consensus_and_research_facts(monkeypatch):
    from orchestrator.bridges import desk

    monkeypatch.setattr(desk, "consensus", lambda refresh=False: {
        "ok": True,
        "asof": "2026-12-07",
        "regime": {"label": "Calme", "prob_calme": 0.85},
        "zones": [
            {
                "zone": "USD",
                "agreement": "bullish",
                "n": 2,
                "dirs": [1, 1],
                "signals": [{"model": "elsm", "direction": 1, "score": 0.42}, {"model": "monetary_zones", "direction": 1, "expected_return_21j": 110}],
            }
        ],
    })
    monkeypatch.setattr(research, "macro_board", lambda days=14, refresh=False: {
        "ok": True,
        "window_days": days,
        "facts_in_window": 2,
        "rows": [
            {"zone": "USD", "indicator": "other_minor", "unit": "%", "last_actual": {"value": 1.0, "period": "Q4"}},
            {"zone": "USD", "indicator": "cpi_yoy", "unit": "%", "last_actual": {"value": 2.7, "period": "Nov", "url": "https://example.org/cpi"}, "surprise": 0.1},
        ],
    })

    res = desk.unified_macro(days=14)
    assert res["ok"] is True and res["hub_ok"] is True and res["research_ok"] is True
    usd = next(z for z in res["zones"] if z["zone"] == "USD")
    assert usd["agreement"] == "bullish"
    assert len(usd["signals"]) == 2
    assert usd["facts"][0]["indicator"] == "cpi_yoy"

    # Dégradation gracieuse si Research est hors ligne
    monkeypatch.setattr(research, "macro_board", lambda days=14, refresh=False: {"ok": False, "error": "ConnectError"})
    deg = desk.unified_macro(days=14, refresh=True)
    assert deg["ok"] is True and deg["hub_ok"] is True and deg["research_ok"] is False
    assert deg["research_error"] == "ConnectError"

