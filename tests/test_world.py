"""World Monitor : fiche pays et chaleur tirées du Hub et de Comtrade, sans réseau."""
from datetime import UTC, datetime, timedelta

from orchestrator.bridges import world


def _fake_intel(path, **kw):
    now = datetime.now(UTC)
    iso = lambda h: (now + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
    if path == "macro":
        return {"ok": True, "events": [
            {"country": "US", "ccy": "USD", "t": iso(-20), "title": "CPI YoY", "impact": "fort", "actual": 3.7, "forecast": 3.7},
            {"country": "US", "ccy": "USD", "t": iso(-10), "title": "4-Week Bill Auction", "impact": "moyen", "actual": 4.1},
            {"country": "US", "ccy": "USD", "t": iso(30), "title": "PPI MoM", "impact": "fort", "actual": None, "forecast": -0.1},
            {"country": "JP", "ccy": "JPY", "t": iso(10), "title": "Tankan", "impact": "fort", "actual": None}],
            "economies": {"rows": [{"ccy": "USD", "level": 0.3, "chg5": -0.07}]}}
    if path == "news":
        return {"ok": True, "clusters": [{"title": "Fed", "zones": ["USD"], "n_media": 4}]}
    if path == "news/related":
        return {"ok": True, "results": [{"title": "a"}, {"title": "b"}, {"title": "c"}, {"title": "d"}]}
    if path == "trend":
        return {"ok": True, "rows": [{"symbol": "EURUSD", "global": -48, "verdict": "modéré baissier", "d5": 1}]}
    return {"ok": False, "error": path}


def test_country_sheet(monkeypatch):
    monkeypatch.setattr(world.hub, "intel", _fake_intel)
    monkeypatch.setattr(world, "_comtrade", lambda rep, flow, year: [{"p": 484, "v": 30.0}, {"p": 124, "v": 20.0}, {"p": 0, "v": 1}][:2])
    world.country.cache_clear() if hasattr(world.country, "cache_clear") else None
    d = world.country.__wrapped__(840) if hasattr(world.country, "__wrapped__") else world.country(840, refresh=True)
    assert d["ok"] and d["name"] == "États-Unis" and d["ccy"] == "USD"
    assert [e["title"] for e in d["macro"]] == ["CPI YoY"]          # adjudication retirée, futur exclu
    assert [e["title"] for e in d["upcoming"]] == ["PPI MoM"]
    assert len(d["news"]) == 3 and d["trend"]["symbol"] == "EURUSD"
    t = d["trade"]
    assert t["ok"] and t["exports"][0]["name"] == "Mexique" and t["exports"][0]["share"] == 60.0


def test_heat_ranks_countries(monkeypatch):
    monkeypatch.setattr(world.hub, "intel", _fake_intel)
    h = world.heat.__wrapped__() if hasattr(world.heat, "__wrapped__") else world.heat(refresh=True)
    assert h["ok"]
    us = next(r for r in h["rows"] if r["iso"] == 840)
    assert us["news"] == 4 and us["events"] == 2  # CPI (−20 h) et PPI (+30 h)
    assert [u["title"] for u in h["upcoming"]] == ["Tankan", "PPI MoM"]


class _Resp:
    def __init__(self, text, code=200):
        self.text, self.status_code = text, code


def test_live_reads_current_video_and_falls_back(monkeypatch):
    live_html = ('<link rel="canonical" href="https://www.youtube.com/watch?v=QB5BNdBFujE">'
                 '<meta name="title" content="Bloomberg Business News Live">"isLive":true "playableInEmbed":true')
    pages = {world.LIVE_CHANNELS[0][1]: _Resp("<html>channel page, no live</html>"),   # pas de direct : chaîne suivante
             world.LIVE_CHANNELS[1][1]: _Resp(live_html)}
    monkeypatch.setattr(world.httpx, "get", lambda url, **kw: pages.get(url, _Resp("", 404)))
    d = world.live(refresh=True)
    assert d["ok"] and d["video_id"] == "QB5BNdBFujE" and d["embed"].startswith("https://www.youtube.com/embed/QB5BNdBFujE")
    assert d["source"] == world.LIVE_CHANNELS[1][1]
    monkeypatch.setattr(world.httpx, "get", lambda url, **kw: _Resp("<html></html>"))
    d = world.live(refresh=True)
    assert not d["ok"] and d["fallback"] == world.LIVE_FALLBACK and len(d["tried"]) == len(world.LIVE_CHANNELS)


def test_pulse_tags_countries():
    from orchestrator.bridges import world as W
    assert W._tag("ECB Lagarde says euro area growth") == [276]
    assert W._tag("US CPI beats; Fed seen holding") == [840]
    assert W._tag("Le Japon relève ses taux") == [392]
    assert W._tag("Sales rise in usual pattern") == []


def test_reserves_are_keyed_by_iso_and_stay_silent_when_the_hub_is_down(monkeypatch):
    row = {"num": 682, "iso2": "SA", "name": "Arabie saoudite", "reserves": {"ex_gold": 447.1, "month": "2026-10"}}
    monkeypatch.setattr(world.hub, "intel", lambda p, *a, **k: {"ok": True, "rows": [row, {"num": None}]} if p == "liq/countries" else {"ok": False})
    d = world.reserves(refresh=True)
    assert d["ok"] and d["rows"] == {"682": row}
    monkeypatch.setattr(world.hub, "intel", lambda *a, **k: {"ok": False, "error": "Hub arrêté"})
    assert world.reserves(refresh=True)["ok"] is False


def test_reserves_path_is_allowed_by_the_hub_bridge():
    assert "liq/countries" in world.hub.INTEL_PATHS
