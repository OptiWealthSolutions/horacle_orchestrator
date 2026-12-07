"""Portefeuille (plan du socle face au détenu) et veille temps réel (squawk, calendrier) : logique pure, sans réseau."""

import json

import pytest

from orchestrator.bridges import live, portfolio

PLAN = {
    "plan": {"date": "2026-11-02", "quadrant": "bust_inflation", "pocket": "defense", "tranche_dates": ["2026-11-02"]},
    "accounts": {"A": 1000.0},
    "lines": [
        {"block": "base", "role": "croissance_monde", "symbol": "NVDA", "targets": {"A": 100.0}, "price": 1, "currency": "USD",
         "max_price": None, "score": 7},
        {"block": "base", "role": "croissance_energie", "symbol": "EQNR", "targets": {"A": 100.0}, "price": 1, "currency": "USD",
         "max_price": None, "score": 9},
        {"block": "base", "role": "antifragile_or", "symbol": "4GLD", "targets": {"A": 300.0}, "price": None, "currency": None,
         "max_price": None, "score": None},
        {"block": "satellite", "role": "defense", "symbol": "EQNR", "targets": {"A": 50.0}, "price": 1, "currency": "USD",
         "max_price": None, "score": 9},
        {"block": "satellite", "role": "defense", "symbol": "EOG", "targets": {"A": 50.0}, "price": 1, "currency": "USD",
         "max_price": None, "score": 7},
    ],
}


def test_build_gaps_pockets_and_shared_symbol():
    holdings = {"accounts": {"A": {"positions": {"NVDA": {"invested_eur": 100.0, "source": "déclaré"},
                                                  "EQNR": {"market_value_eur": 120.0, "source": "relevé IBKR"},
                                                  "MSFT": {"invested_eur": 40.0, "source": "déclaré"}}}}}
    veille = {"items": [{"level": "ACTION", "subject": "Tranches", "text": "EOG : annuler les tranches restantes (R16).", "rule": "R19"}]}
    out = portfolio.build(PLAN, holdings, veille)
    acc = out["accounts"][0]
    by = {(x["role"], x["symbol"]): x for x in acc["lines"]}
    assert by[("croissance_monde", "NVDA")]["status"] == "en place"
    # EQNR détenu 120 : remplit d'abord la ligne de base (100), le reste (20) va au satellite
    assert by[("croissance_energie", "EQNR")]["held_eur"] == 100.0
    assert by[("defense", "EQNR")]["held_eur"] == 20.0 and by[("defense", "EQNR")]["status"] == "partiel"
    assert by[("defense", "EOG")]["status"] == "suspendu"  # veille : tranches annulées
    assert by[("antifragile_or", "4GLD")]["gap_eur"] == 300.0
    pk = {p["pocket"]: p for p in acc["pockets"]}
    assert pk["croissance"]["progress"] == 1.0 and pk["croissance"]["n_done"] == 2
    assert pk["antifragile"]["held_eur"] == 0 and pk["satellites"]["target_eur"] == 100.0
    assert acc["extra"] == [{"symbol": "MSFT", "held_eur": 40.0, "source": "déclaré"}]


def test_save_holdings_validates_and_merges(tmp_path):
    path = tmp_path / "h.json"
    with pytest.raises(ValueError):
        portfolio.save_holdings("A B", [], path=path)
    with pytest.raises(ValueError):
        portfolio.save_holdings("A", [{"symbol": "NVDA"}], path=path)  # ni montant ni valeur
    with pytest.raises(ValueError):
        portfolio.save_holdings("A", [{"symbol": "NVDA", "invested_eur": -1}], path=path)
    with pytest.raises(ValueError):
        portfolio.save_holdings("A", [{"symbol": "NVDA", "invested_eur": 1}], source="inventé", path=path)
    portfolio.save_holdings("A", [{"symbol": "nvda", "invested_eur": 100}], path=path)
    portfolio.save_holdings("A", [{"symbol": "AAPL", "invested_eur": 50}], path=path)
    d = json.loads(path.read_text())
    assert set(d["accounts"]["A"]["positions"]) == {"NVDA", "AAPL"}
    portfolio.save_holdings("A", [{"symbol": "MSFT", "market_value_eur": 10, "qty": 1}], source="relevé IBKR",
                            replace=True, path=path)
    d = json.loads(path.read_text())
    assert set(d["accounts"]["A"]["positions"]) == {"MSFT"} and d["accounts"]["A"]["source"] == "relevé IBKR"
    assert portfolio.clear_holding("A", "msft", path=path)["ok"]


def test_overview_reads_socle_files(tmp_path):
    month = tmp_path / "reports" / "2026-11"
    month.mkdir(parents=True)
    (month / "plan.json").write_text('{"date": "2026-11-02", "accounts": {"A": 1000}, "lines": [{"block": "base", '
                                     '"role": "cash_monetaire", "symbol": "XEON", "price": 1, "max_price": NaN}]}')
    (month / "ordres_par_compte.csv").write_text("block,role,symbol,A\nbase,cash_monetaire,XEON,420.5\n")
    (month / "veille_20261109.md").write_text("# Veille\nRelevé.\n\n## ACTION\n\n| Sujet | Constat | Règle |\n|---|---|---|\n| Tranches | X : annuler. | R16 |\n")
    out = portfolio.overview(root=tmp_path, holdings_path=tmp_path / "none.json")
    assert out["ok"] and out["accounts"][0]["lines"][0]["target_eur"] == 420.5
    assert out["accounts"][0]["lines"][0]["max_price"] is None  # NaN du plan → None (JSON valide)
    json.dumps(out, allow_nan=False)
    assert out["veille"]["date"] == "2026-11-09" and out["veille"]["items"][0]["level"] == "ACTION"
    assert portfolio.overview(root=tmp_path / "vide")["ok"] is False  # un pont ne lève jamais


def test_tag_alerts_and_released_data():
    t = live.tag("US NON-FARM PAYROLLS ACTUAL -6K (FORECAST 86K, PREVIOUS 144K) $MACRO")
    assert t["data"]["actual"] == -6 and t["data"]["forecast"] == 86 and t["data"]["surprise"] == -92
    assert live.tag("Fed's Powell: rate cut not off the table")["tags"] == ["banque centrale", "décision de taux"]
    assert live.tag("CENTCOM struck an Iranian drone in the Strait of Hormuz")["alert"]
    assert live.tag("Bitcoin slides below $50,000")["alert"] is False
    assert live.tag("RIG COUNT ACTUAL 607 (FORECAST -, PREVIOUS 607)")["data"]["surprise"] is None


def test_parse_telegram_preview():
    page = """<html><div class="tgme_widget_message_wrap js-widget_message_wrap"><div data-post="FinancialJuice/10">
      <div class="tgme_widget_message_text js-message_text" dir="auto">🔴 ECB&#39;s Lagarde: inflation <b>risks</b> remain| FJ</div>
      <time datetime="2026-12-04T18:03:36+00:00" class="time">18:03</time></div></div>
      <div class="tgme_widget_message_wrap"><div data-post="FinancialJuice/11"><div class="tgme_widget_message_text">ok</div></div></div>"""
    items = live.parse_telegram(page, "financialjuice")
    assert len(items) == 1  # message trop court écarté
    x = items[0]
    assert x["title"] == "ECB's Lagarde: inflation risks remain" and x["source"] == "FinancialJuice"
    assert x["url"] == "https://t.me/FinancialJuice/10" and x["alert"] and x["ts"] > 0


def test_calendar_row_surprise_and_release():
    r = live._cal_row({"id": "1", "date": "2026-12-04T13:30:00.000Z", "country": "US", "currency": "USD", "title": "NFP",
                       "importance": 1, "actual": -6, "forecast": 90, "previous": 144}, now=0)
    assert r["released"] and r["surprise"] == -96 and r["importance_label"] == "fort"
    r = live._cal_row({"date": "bad", "importance": -1, "actual": None, "forecast": 1}, now=0)
    assert r["ts"] is None and not r["released"] and r["surprise"] is None


def test_portfolio_api_validation(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from orchestrator import store
    from orchestrator.main import app

    monkeypatch.setattr(portfolio, "HOLDINGS_PATH", tmp_path / "h.json")
    monkeypatch.setattr(store, "log_event", lambda *a, **k: None)
    c = TestClient(app)
    assert c.post("/api/portfolio/holdings", json={"account": "A"}).status_code == 422
    assert c.post("/api/portfolio/holdings", json={"account": "A", "positions": [{"symbol": "X"}]}).status_code == 422
    r = c.post("/api/portfolio/holdings", json={"account": "A", "positions": [{"symbol": "X", "invested_eur": 5}]})
    assert r.status_code == 200 and r.json()["n"] == 1


def test_alert_rules_validation_and_reload(tmp_path, monkeypatch):
    import pytest

    from orchestrator.bridges import live

    monkeypatch.setattr(live, "RULES_PATH", tmp_path / "alert_rules.json")
    live._RULES_CACHE["rules"] = None
    assert live.tag("FED HOLDS RATES")["alert"]  # défaut
    with pytest.raises(ValueError):
        live.check_rules([{"label": "x", "pattern": "(unclosed"}])
    live.save_rules([{"label": "or", "pattern": r"\bGOLD\b", "on": True}], {"presse": False})
    assert live.tag("GOLD HITS RECORD")["tags"] == ["or"]
    assert not live.tag("FED HOLDS RATES")["alert"]  # remplacé
    assert live.load_rules()["sources"]["presse"] is False
    live.save_rules(reset=True)
    assert live.tag("FED HOLDS RATES")["alert"]


def test_alerts_from_feed_and_calendar():
    from orchestrator import alerts

    items = [{"id": "tg:1", "kind": "squawk", "title": "FED CUTS RATES", "alert": True, "tags": ["banque centrale"]},
             {"id": "hub:2", "kind": "news", "title": "TARIFF NEWS", "alert": True, "tags": ["commerce"]},
             {"id": "tg:3", "kind": "squawk", "title": "nothing", "alert": False}]
    assert [x["id"] for x in alerts.from_feed(items, {"squawk": True, "presse": False})] == ["tg:1"]
    now = 1_000_000.0
    ev = [{"id": "a", "ts": now - 600, "importance": 1, "released": True, "actual": 2.5, "forecast": 2.3, "previous": 2.1,
           "unit": "%", "scale": "", "ccy": "USD", "title": "CPI", "period": "Nov", "surprise": 0.2},
          {"id": "b", "ts": now - 600, "importance": 0, "released": True, "actual": 1, "ccy": "EUR", "title": "x"},
          {"id": "c", "ts": now - 5 * 3600, "importance": 1, "released": True, "actual": 1, "ccy": "EUR", "title": "y"}]
    out = alerts.from_calendar(ev, now, {"donnees": True})
    assert [x["id"] for x in out] == ["cal:a"] and "consensus 2.3%" in out[0]["title"]
    assert alerts.from_calendar(ev, now, {"donnees": False}) == []


def test_alert_store_status(tmp_path, monkeypatch):
    from orchestrator import store

    monkeypatch.setattr(store, "DB_PATH", tmp_path / "o.db")
    monkeypatch.setattr(store._connect, "__defaults__", (tmp_path / "o.db",))
    store.init(tmp_path / "o.db")
    rows = [{"id": "x1", "title": "A", "tags": ["t"]}, {"id": "x2", "title": "B"}]
    assert store.add_alerts(rows) == 2 and store.add_alerts(rows) == 0  # déjà vues
    store.set_alert_status(["x1"], "done")
    assert store.alert_counts() == {"new": 1, "read": 0, "done": 1}
    store.set_alert_status(None, "read", "new")
    assert [a["id"] for a in store.alerts("open")] == ["x2"]


def test_scorecard_evaluate():
    from orchestrator import scorecard

    base = {"id": 1, "kind": "these", "day": "2026-11-01", "direction": "long", "price": 100.0, "decision": "PRENDRE"}
    series = [("2026-11-05", 101.0), ("2026-11-11", 102.0), ("2026-11-20", 99.0)]
    r = scorecard.evaluate(base, series, "2026-11-30", atr_pct=1.0, horizon_days=10)
    assert r["horizon"] == "2026-11-11" and r["mark_day"] == "2026-11-11" and r["outcome"] == "juste" and r["move_pct"] == 2.0
    assert scorecard.evaluate({**base, "decision": "NE_PAS_PRENDRE"}, series, "2026-11-30", 1.0, 10)["outcome"] == "faux"
    short = scorecard.evaluate({**base, "direction": "short"}, series, "2026-11-30", 1.0, 10)
    assert short["outcome"] == "faux" and short["move_pct"] == -2.0
    flat = scorecard.evaluate(base, [("2026-11-12", 100.3)], "2026-11-30", 1.0, 10)
    assert flat["outcome"] == "neutre"  # 0,3 % < moitié de l'ATR
    assert scorecard.evaluate(base, series, "2026-11-05", 1.0, 10)["outcome"] == "en cours"
    lv = {**base, "levels": {"entry": 100, "stop": 98.5, "tp1": 101.5}, "horizon_date": "2026-11-25"}
    hit = scorecard.evaluate(lv, series, "2026-11-30", 1.0)
    assert hit["outcome"] == "juste" and hit["level_hit"] == {"level": "objectif", "day": "2026-11-11"}
    assert scorecard.evaluate({**base, "decision": "PAS_DE_THESE"}, series, "2026-11-30", 1.0) is None
    assert scorecard.evaluate({**base, "direction": None}, series, "2026-11-30", 1.0) is None


def test_today_pure_parts():
    from orchestrator import today

    assert today.ccys_of("US500.cash") == ["USD"] and today.ccys_of("GBPJPY") == ["GBP", "JPY"]
    now = 1_000_000.0
    ev = [{"ts": now + 3600, "importance": 0, "released": False, "ccy": "USD", "title": "ISM", "importance_label": "moyen"},
          {"ts": now + 3600, "importance": 1, "released": False, "ccy": "NZD", "title": "RBNZ", "importance_label": "fort"},
          {"ts": now + 50 * 3600, "importance": 1, "released": False, "ccy": "USD", "title": "loin"}]
    got = today.calendar_items(ev, {"USD": ["VPS US500.cash"]}, now)
    assert [x["title"] for x in got] == ["USD · ISM"] and "VPS US500.cash" in got[0]["detail"]
    assert [x["title"] for x in today.calendar_items(ev, {}, now)] == ["NZD · RBNZ"]  # sans exposition : fort seulement
    w = today.watch_items([{"text": "a", "due": "2026-12-03", "instrument": "EURUSD"}, {"text": "b", "due": "2026-12-09"}], "2026-12-04")
    assert len(w) == 1 and w[0]["detail"].startswith("échu le")


def test_today_dashboard_four_blocks(monkeypatch):
    from orchestrator import registry, today
    from orchestrator.bridges import activity as activity_bridge
    from orchestrator.bridges import live, portfolio

    reg = registry.load()
    monkeypatch.setattr(today.vps_positions, "state", lambda: {
        "ok": True,
        "checked_at": 1700000000.0,
        "nodes": [{"id": "honor", "label": "Honor", "host": "100.72.135.100", "ok": True, "checked_at": 1700000000.0}],
        "accounts": [{"node_id": "honor", "online": True, "positions": []}],
        "thermal": {"honor": {"cpu_temp_c": 52, "ssd_temp_c": 29}},
        "positions": [],
    })
    monkeypatch.setattr(today.vps_positions, "load_nodes", lambda: [{"id": "honor", "label": "Honor", "enabled": True, "expected_accounts": 1}])
    monkeypatch.setattr(today.track_live, "overview", lambda refresh=False: {
        "ok": True,
        "updated_at": 1700000000.0,
        "accounts": [{"login": 510350436, "label": "FTMO 100k #1", "category": "ftmo_100k", "account_type": "Réel",
                      "currency": "USD", "online": True, "open_positions": [], "ftmo_rules": {"status": "ok"},
                      "metrics": {"equity": 100500.0, "balance": 100500.0, "floating": 0.0, "net_profit": 500.0, "return_pct": 0.5}}],
        "global": {"accounts_count": 1, "online_count": 1, "open_positions_count": 0, "metrics": {"equity": 100500.0, "net_profit": 500.0, "floating": 0.0}},
    })
    monkeypatch.setattr(activity_bridge, "overview", lambda _r, period="today": {
        "ok": True,
        "kpis": {"total_s": 7200, "value_s": 5400, "waste_s": 1200, "neutral_s": 600, "value_ratio": 0.818, "deep_work_s": 3600, "commits": 3, "deliverables_count": 4, "streak_days": 2},
        "work_summary": [{"id": "edhec", "name": "EDHEC / Études", "total_s": 3600, "share": 0.5}],
        "daily_trend": [{"day": "2026-12-07", "value_s": 5400, "waste_s": 1200, "neutral_s": 600, "commits": 3}],
    })
    monkeypatch.setattr(live, "calendar", lambda *_a, **_k: {"ok": True, "events": []})
    monkeypatch.setattr(portfolio, "overview", lambda: {"ok": True, "plan": {"date": "2026-12-07"}, "accounts": []})

    out = today.build(reg=reg)
    assert out["ok"] is True
    db = out["dashboard"]
    assert set(db) == {"productivity", "vps", "trading", "todo"}
    assert db["productivity"]["daily"]["value_s"] == 5400
    assert db["productivity"]["weekly"]["streak_days"] == 2
    assert db["vps"]["online_nodes"] == 1 and db["vps"]["nodes"][0]["cpu_temp_c"] == 52
    assert db["trading"]["accounts"][0]["label"] == "FTMO 100k #1"
    assert db["todo"]["ok"] is True and "items" in db["todo"]
