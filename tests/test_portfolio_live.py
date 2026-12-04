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


def test_ibkr_allocate_splits_by_plan_targets():
    from orchestrator.bridges import ibkr

    plan = {"accounts": {"A": 20000.0, "B": 10000.0, "R": 7500.0},
            "lines": [{"symbol": "NVDA", "targets": {"A": 224.0, "B": 112.0, "R": 84.0}},
                      {"symbol": "ASML.AS", "targets": {"A": 224.0, "B": 112.0, "R": 84.0}}]}
    snap = {"accounts": {"U1": {"positions": [
        {"symbol": "NVDA", "qty": 3, "avg_price": 200, "currency": "USD", "market_value_eur": 600.0},
        {"symbol": "ASML", "qty": 1, "avg_price": 700, "currency": "EUR", "market_value_eur": 300.0},
        {"symbol": "TSLA", "qty": 1, "avg_price": 300, "currency": "USD", "market_value_eur": 270.0},
        {"symbol": "OLD", "qty": 0, "avg_price": 1, "currency": "USD", "market_value_eur": 0.0}]}}}
    out = ibkr.allocate(snap, plan, {"*": ["A", "B"]})
    a = {x["symbol"]: x for x in out["A"]}
    b = {x["symbol"]: x for x in out["B"]}
    assert a["NVDA"]["market_value_eur"] == 400.0 and b["NVDA"]["market_value_eur"] == 200.0  # 2/3, 1/3
    assert "ASML.AS" in a  # symbole IBKR rapproché du plan
    assert a["TSLA"]["market_value_eur"] == 180.0  # hors plan : au prorata du capital
    assert "OLD" not in a and "R" not in out  # position soldée ignorée ; compte non relié intact
    assert ibkr.allocate(snap, plan, {"U9": ["A"]}) == {}  # compte IBKR non relié


def test_ibkr_snapshot_without_gateway(monkeypatch):
    from orchestrator.bridges import ibkr

    monkeypatch.setattr(ibkr, "listening", lambda: None)
    r = ibkr.snapshot()
    assert r["ok"] is False and "IB Gateway" in r["error"]
    assert ibkr.sync()["ok"] is False  # un pont ne lève jamais
