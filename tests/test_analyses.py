"""Mémoire des analyses (doctrine §11) : validation, solde du tableau final, fil, points de suivi, API."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from orchestrator import analyses, main, store


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "t.db"

    def connect(p=path):
        con = sqlite3.connect(p, timeout=5)
        con.row_factory = sqlite3.Row
        return con

    monkeypatch.setattr(store, "_connect", connect)
    store.init(path)
    # pas de réseau : cours et score du Hub simulés
    prices = {"USDCAD": 1.40}
    monkeypatch.setattr(analyses, "_price", lambda i: {"ok": True, "price": prices.get(i), "asof": "2026-11-30"}
                        if prices.get(i) else {})
    monkeypatch.setattr(analyses.desk, "_trend", lambda: ({"scoreboard": [{"symbol": "USDCAD", "score": 6}]}, {}))
    return prices


ROWS = [
    {"reason": "BoC coupera plus que pricé", "side": "POUR", "weight": 3, "priced": "partiel"},
    {"reason": "Carry porteur, risk-on", "side": "POUR", "weight": 2, "priced": "non"},
    {"reason": "Pétrole +6 % sur 5 j", "side": "CONTRE", "weight": 1, "priced": "non"},
    {"reason": "Déjà joué", "side": "POUR", "weight": 3, "priced": "oui"},
]


def test_balance_follows_doctrine():
    b = analyses.balance(analyses.pros_cons(ROWS))
    assert b == {"pro": 3.5, "con": 1.0, "balance": 2.5, "veto": False}
    v = analyses.balance(analyses.pros_cons([*ROWS, {"reason": "Foule 74 % longue", "side": "CONTRE", "weight": "veto"}]))
    assert v["veto"] and v["balance"] == 2.5


@pytest.mark.parametrize("bad, msg", [
    ({"kind": "these", "decision": "PRENDRE"}, "instrument"),
    ({"kind": "these", "instrument": "USDCAD", "decision": "acheter"}, "decision"),
    ({"kind": "these", "instrument": "USDCAD", "decision": "PRENDRE"}, "direction"),
    ({"kind": "these", "instrument": "USD CAD!", "decision": "ATTENDRE"}, "instrument"),
    ({"kind": "these", "instrument": "USDCAD", "decision": "ATTENDRE", "pros_cons": [{"reason": "x", "side": "POUR",
                                                                                      "weight": 5}]}, "poids"),
    ({"kind": "these", "instrument": "USDCAD", "decision": "ATTENDRE", "watch": [{"text": "x", "due": "16/12"}]},
     "échéance"),
    ({"kind": "these", "instrument": "USDCAD", "decision": "ATTENDRE", "grade": 140}, "grade"),
])
def test_validation_rejects(bad, msg):
    with pytest.raises(analyses.Invalid, match=msg):
        analyses.validate(bad)


def test_save_chain_memory_and_watch(db):
    first = analyses.save({"kind": "these", "instrument": "usd/cad", "direction": "long", "decision": "Prendre",
                           "pros_cons": ROWS, "grade": 65, "verdict": "Long USD/CAD : la BoC coupera plus que pricé",
                           "watch": [{"text": "CPI services > 3,5 % : invalide", "due": "2026-12-16",
                                      "kind": "falsification"}, "BoC du 10/12"]})
    assert first["ok"] and first["parent_id"] is None and first["balance"] == 2.5 and first["price"] == 1.40
    assert not any("solde" in w or "note" in w for w in first["warnings"])  # v0.6 : ni solde ni note
    one = store.analysis(first["id"])
    assert one["ef_score"] == 6 and len(one["watch"]) == 2 and one["instrument"] == "USDCAD"

    db["USDCAD"] = 1.414  # +1 % : une analyse longue avait raison
    mem = analyses.memory("USDCAD")
    assert mem["analyses"][0]["move_pct"] == 1.0 and len(mem["open_watch"]) == 2 and mem["last_full"]["body_md"] is None
    wid = mem["open_watch"][0]["id"]

    second = analyses.save({"kind": "revue", "instrument": "USDCAD", "decision": "ATTENDRE",
                            "resolve": [{"id": wid, "status": "en attente", "resolution": "publication le 16/12"},
                                        {"id": mem["open_watch"][1]["id"], "status": "confirmé"}]})
    assert second["parent_id"] == first["id"] and second["resolved"] == 2
    left = store.watch_items("USDCAD")
    assert [w["status"] for w in left] == ["pending"]  # « en attente » reste ouvert, « confirmé » se ferme
    assert store.analysis(second["id"])["reviewed"][0]["resolved_in"] == second["id"]

    with pytest.raises(analyses.Invalid, match="inconnu"):
        analyses.save({"kind": "revue", "instrument": "USDCAD", "decision": "ATTENDRE", "resolve": [{"id": 999,
                                                                                                    "status": "caduc"}]})


def test_neighbours_share_a_currency(db):
    for i in ("USDCAD", "EURCAD", "AUDNZD"):
        analyses.save({"kind": "these", "instrument": i, "decision": "PAS_DE_THESE"})
    assert analyses.neighbours("USDCAD") == ["EURCAD"]
    assert [x["instrument"] for x in analyses.memory("USDCAD")["neighbours"]] == ["EURCAD"]


def test_api_roundtrip(db):
    c = TestClient(main.app)
    r = c.post("/api/analyses", json={"kind": "these", "instrument": "USDCAD", "direction": "short",
                                      "decision": "NE PAS PRENDRE", "pros_cons": ROWS, "body_md": "## Verdict\n\nRien."})
    assert r.status_code == 200 and r.json()["ok"]
    aid = r.json()["id"]
    assert c.post("/api/analyses", json={"kind": "these", "decision": "ATTENDRE"}).status_code == 400
    assert c.post("/api/analyses", json={"kind": "daily", "decision": "PAS_DE_THESE"},
                  headers={"origin": "http://evil.test"}).status_code == 403
    got = c.get(f"/api/analyses/{aid}").json()
    assert got["analysis"]["decision"] == "NE_PAS_PRENDRE" and got["analysis"]["body_md"].startswith("## Verdict")
    assert c.get("/api/analyses?instrument=USDCAD").json()["analyses"][0]["id"] == aid
    assert c.get("/api/analyses/memory?instrument=USDCAD").json()["analyses"][0]["id"] == aid
    assert c.get("/api/analyses/9999").status_code == 404


def test_levels_and_desk_theses(db):
    from orchestrator.bridges import desk
    with pytest.raises(analyses.Invalid, match="stop"):
        analyses.levels({"entry": 1.40, "stop": 1.41, "tp1": 1.42}, "long")
    with pytest.raises(analyses.Invalid, match="tp1"):
        analyses.levels({"entry": 1.40, "stop": 1.41, "tp1": 1.42}, "short")
    lv = analyses.levels({"entry": 1.40, "stop": 1.39, "tp1": 1.415, "tp2": 1.43, "basis": "2,5 ATR"}, "long")
    assert lv["r1"] == 1.5
    analyses.save({"kind": "these", "instrument": "USDCAD", "direction": "long", "decision": "PRENDRE", "grade": 80,
                   "pros_cons": ROWS, "levels": lv, "horizon_date": "2099-01-01",
                   "watch": [{"text": "CPI > 3,5 %", "kind": "falsification"}]})
    analyses.save({"kind": "these", "instrument": "EURCAD", "decision": "PAS_DE_THESE"})
    th = desk.analysis_theses()
    assert [t["ticker"] for t in th] == ["USDCAD"] and th[0]["target_price"] == 1.415 and th[0]["inval_potential"]
    # doctrine de trading v0.6 (T-28) : la décision PRENDRE de Léo suffit, sans note ni solde
    cl = desk.add_analysis_case({"items": [], "ok": True}, th[0])
    assert cl["ok"] and cl["items"][0]["key"] == "analyse" and "solde" not in cl["items"][0]["why"]
    assert desk.add_analysis_case({"items": [], "ok": True}, {**th[0], "grade": 65})["ok"]
    assert not desk.add_analysis_case({"items": [], "ok": True}, {**th[0], "decision": "ATTENDRE"})["ok"]


def test_weekly_needs_no_instrument_and_feeds_macro(db):
    w = analyses.save({"kind": "weekly", "decision": "PAS_DE_THESE", "body_md": "## Semaine\nRien.", "verdict": "Calme."})
    assert w["ok"]
    with pytest.raises(analyses.Invalid):
        analyses.save({"kind": "these", "decision": "PAS_DE_THESE"})
    m = analyses.macro("weekly")
    assert m["note"]["id"] == w["id"] and m["late_days"] == 0 and m["history"][0]["verdict"] == "Calme."
    assert analyses.memory(None)["last_weekly"]["id"] == w["id"]
    with pytest.raises(analyses.Invalid):
        analyses.macro("these")
    with pytest.raises(analyses.Invalid):
        analyses.macro("daily", w["id"])  # un weekly n'est pas un daily


def test_position_of_the_day_follows_new_analyses(db):
    analyses.save({"kind": "daily", "decision": "PAS_DE_THESE", "watch": [{"text": "NFP", "due": "2099-12-04"}]})
    assert analyses.macro("daily")["position"]["theses"] == []
    analyses.save({"kind": "these", "instrument": "USDCAD", "direction": "long", "decision": "NE_PAS_PRENDRE"})
    analyses.save({"kind": "these", "instrument": "USDCAD", "direction": "long", "decision": "ATTENDRE",
                   "watch": [{"text": "BoC", "due": "2000-01-01", "kind": "catalyseur"}]})
    p = analyses.macro("daily")["position"]
    assert [(t["instrument"], t["decision"]) for t in p["theses"]] == [("USDCAD", "ATTENDRE")]  # la dernière seulement
    assert len(p["active"]) == 1 and len(p["watch"]) == 2 and [w["text"] for w in p["due"]] == ["BoC"]


def test_macro_route(db):
    c = TestClient(main.app)
    assert c.get("/api/macro/daily").json()["note"] is None
    assert c.get("/api/macro/nope").status_code == 400


BCE = {"kind": "these_macro", "subject": "BCE mars 2027", "decision": "OUVERTE", "horizon_date": "2027-03-11",
       "summary": "Ouverture : le pricing de mars dépasse ce que le cœur de l'inflation justifie.",
       "verdict": "La BCE ne montera pas en mars : le marché price trop de hausse.",
       "macro": {"question": "La BCE relèvera-t-elle son taux de dépôt le 11 mars 2027 ?", "domain": "banques centrales",
                 "form": "convergence", "zones": ["EUR"], "invalidation": "HICP cœur ≥ 2,8 % le 2027-01-07",
                 "measure": {"name": "probabilité de hausse en mars", "source": "Hub Polymarket", "unit": "%",
                             "entry": 54.7, "target": 40, "stop": 65}, "risk": "moyen",
                 "trigger": "Repricing : probabilité de hausse +12 points en une semaine (2026-12-04)",
                 "priced": "Pricé : hausse à 54,7 %. Nous : 40 %.",
                 "base_rate": {"p": 0.58, "n": 41, "p0": 0.39, "lo": 0.43, "hi": 0.72},
                 "expressions": [{"instrument": "EUR/GBP", "direction": "short"}]},
       "pros_cons": [{"reason": "Cœur à 2,4 %", "side": "POUR", "weight": 2, "date": "2026-12-02"},
                     {"reason": "Salaires négociés fermes", "side": "CONTRE", "weight": 1}],
       "watch": [{"text": "HICP cœur ≥ 2,8 %", "due": "2027-01-07", "kind": "falsification"}]}


def test_macro_thesis_lifecycle(db):
    with pytest.raises(analyses.Invalid, match="instrument"):
        analyses.save({**BCE, "instrument": "EURUSD"})
    with pytest.raises(analyses.Invalid, match="invalidation"):
        analyses.save({**BCE, "macro": {**BCE["macro"], "invalidation": None}})
    with pytest.raises(analyses.Invalid, match="convergence"):
        analyses.save({**BCE, "macro": {**BCE["macro"], "measure": None}})
    with pytest.raises(analyses.Invalid, match="confidence_basis"):
        analyses.save({**BCE, "macro": {**BCE["macro"], "confidence": 60}})
    r = analyses.save(BCE)
    assert r["ok"] and r["subject"] == "BCE-MARS-2027" and r["macro"]["status"] == "ouverte" and not r["warnings"]
    assert r["macro"]["expressions"][0]["instrument"] == "EURGBP" and r["macro"]["progress"] == 0
    # revue : seulement ce qui change ; le registre des preuves s'accumule, la mesure est relevée
    wid = analyses.macro_thesis("BCE-MARS-2027")["watch_open"][0]["id"]
    r2 = analyses.save({"kind": "these_macro", "subject": "bce-mars-2027", "summary": "Le pricing recule à 47 %.",
                        "macro": {"measure": {"now": 47.4, "asof": "2026-12-05"}},
                        "pros_cons": [{"reason": "Schnabel prudente", "side": "POUR", "weight": 1}],
                        "resolve": [{"id": wid, "status": "en attente", "resolution": "HICP pas encore publié"}]})
    assert r2["parent_id"] == r["id"] and r2["macro"]["progress"] == 49.7 and r2["macro"]["question"].startswith("La BCE")
    full = analyses.macro_thesis("BCE-MARS-2027")
    assert len(full["log"]) == 2 and len(full["thesis"]["pros_cons"]) == 3 and full["thesis"]["horizon_date"] == "2027-03-11"
    assert full["watch"][0]["subject"] == "BCE-MARS-2027"
    # une analyse par ticker peut l'exprimer ; elle apparaît dans la fiche
    analyses.save({"kind": "these", "instrument": "USDCAD", "decision": "ATTENDRE", "subject": "BCE-MARS-2027"})
    assert analyses.macro_thesis("BCE-MARS-2027")["linked"][0]["instrument"] == "USDCAD"
    p = analyses.macro("daily")["position"]
    assert [t["subject"] for t in p["macro_theses"]] == ["BCE-MARS-2027"] and p["macro_theses"][0]["linked_count"] == 1
    assert analyses.memory(None, subj="BCE-MARS-2027")["thesis"]["id"] == r2["id"]
    # clôture : issue et note obligatoires, puis la fiche est figée
    with pytest.raises(analyses.Invalid, match="outcome"):
        analyses.save({"kind": "these_macro", "subject": "BCE-MARS-2027", "decision": "CLOSE", "summary": "Fin."})
    analyses.save({"kind": "these_macro", "subject": "BCE-MARS-2027", "decision": "CLOSE", "summary": "Fin.",
                   "macro": {"outcome": "gagnée", "closure": "Le pricing est tombé à 38 % après le HICP.",
                             "measure": {"now": 38}}})
    assert analyses.macro_theses("close")[0]["macro"]["outcome"] == "gagnée"
    with pytest.raises(analyses.Invalid, match="figée"):
        analyses.save({"kind": "these_macro", "subject": "BCE-MARS-2027", "summary": "Encore ?"})


def test_macro_thesis_routes(db):
    c = TestClient(main.app)
    assert c.post("/api/analyses", json=BCE).status_code == 200
    reg = c.get("/api/theses_macro?status=open").json()
    assert reg["counts"]["ouverte"] == 1 and reg["theses"][0]["pro_count"] == 1 and reg["theses"][0]["con_count"] == 1
    assert c.get("/api/theses_macro/BCE-MARS-2027").json()["thesis"]["macro"]["domain"] == "banques centrales"
    assert c.get("/api/theses_macro/NOPE-XYZ").status_code == 404
    assert c.get("/api/theses_macro?status=bizarre").status_code == 400
    assert c.get("/api/analyses/memory?subject=BCE-MARS-2027").json()["subject"] == "BCE-MARS-2027"


def test_expression_classes():
    ex = analyses._expressions([{"class": "eur/xxx", "direction": "short"}, {"instrument": "XXX/JPY", "direction": "long"},
                                {"instrument": "EURGBP"}])
    assert ex[0] == {"class": "EUR/XXX", "instrument": None, "direction": "short", "note": None}
    assert ex[1]["class"] == "XXX/JPY" and ex[2]["instrument"] == "EURGBP"
    with pytest.raises(analyses.Invalid, match="direction"):
        analyses._expressions([{"class": "EUR/XXX"}])
    with pytest.raises(analyses.Invalid, match="hors"):
        analyses._expressions([{"class": "SEK/XXX", "direction": "long"}])
    uni = {"EURGBP", "EURUSD", "GBPUSD", "XAUUSD", "NAS100", "USDJPY", "EURJPY"}
    assert analyses.expand(ex[0], uni) == [("EURGBP", "short"), ("EURJPY", "short"), ("EURUSD", "short")]
    assert analyses.expand(ex[1], uni) == [("EURJPY", "long"), ("USDJPY", "long")]
    # l'euro coté en second : vendre l'euro, c'est acheter la paire
    assert analyses.expand({"class": "EUR/XXX", "direction": "short"}, {"GBPEUR"}) == [("GBPEUR", "long")]


def test_theses_board(db, monkeypatch):
    sb = [{"symbol": "EURGBP", "score": -3}, {"symbol": "EURUSD", "score": 0}, {"symbol": "EURCAD", "score": 5},
          {"symbol": "USDCAD", "score": 6}]
    monkeypatch.setattr(analyses.desk, "_trend", lambda: ({"scoreboard": sb}, {"computed_at": "2026-12-02T06:08"}))
    monkeypatch.setattr(analyses.desk, "retail", lambda: {"ok": True, "asof": "2026-12-02T06:00", "source": "FXSSI",
                                                          "long_pct": {"EURGBP": 71.4, "EURUSD": 75.7, "EURCAD": 20.0}})
    monkeypatch.setattr(analyses.hub, "theses", lambda: {"ok": True, "theses": [], "kpis": {}})
    analyses.save({**BCE, "macro": {**BCE["macro"], "expressions": [{"class": "EUR/XXX", "direction": "short"}]}})
    analyses.save({"kind": "these", "instrument": "USDCAD", "decision": "NE_PAS_PRENDRE", "direction": "long"})
    b = analyses.board()
    rows = {r["instrument"]: r for r in b["rows"]}
    assert set(rows) == {"EURGBP", "EURUSD", "EURCAD", "USDCAD"}
    g = rows["EURGBP"]
    assert g["direction"] == "short" and g["stage"] == "A_ANALYSER" and g["classes"] == ["EUR/XXX"]
    assert g["reads"] == {"macro": True, "trend": True, "retail": True} and g["crowd_in_dir"] == 28.6
    # EURCAD : la macro dit vendre, l'Edge Finder dit acheter, la foule (20 % longue = 80 % dans notre sens) bloque
    c = rows["EURCAD"]
    assert c["reads"] == {"macro": True, "trend": False, "retail": False} and c["crowd_block"]
    assert [r["instrument"] for r in b["rows"]] == ["EURGBP", "EURUSD", "EURCAD", "USDCAD"]
    assert rows["USDCAD"]["stage"] == "ECARTEE" and b["counts"]["A_ANALYSER"] == 3
    # une analyse PRENDRE passe devant tout ce qui n'est pas analysé
    analyses.save({"kind": "these", "instrument": "EURCAD", "decision": "PRENDRE", "direction": "short",
                   "subject": "BCE-MARS-2027"})
    assert analyses.board()["rows"][0]["instrument"] == "EURCAD"
    assert TestClient(main.app).get("/api/theses/board").json()["rows"][0]["stage"] == "PRENDRE"


def test_one_daily_per_day_one_weekly_per_week(db):
    # doctrine de trading T-22 : une nouvelle version remplace la précédente ; ses points de suivi passent à la nouvelle
    first = analyses.save({"kind": "daily", "decision": "PAS_DE_THESE", "verdict": "v1",
                           "watch": [{"text": "CPI US", "kind": "catalyseur"}]})
    second = analyses.save({"kind": "daily", "decision": "PAS_DE_THESE", "verdict": "v2"})
    dailies = store.analyses(kind="daily")
    assert [d["id"] for d in dailies] == [second["id"]] and dailies[0]["verdict"] == "v2"
    assert store.analysis(first["id"]) is None and len(store.analysis(second["id"])["watch"]) == 1
    analyses.save({"kind": "weekly", "decision": "PAS_DE_THESE", "verdict": "s1"})
    analyses.save({"kind": "weekly", "decision": "PAS_DE_THESE", "verdict": "s2"})
    assert [w["verdict"] for w in store.analyses(kind="weekly")] == ["s2"]
    assert store.period_bounds("weekly", "2026-12-10") == ("2026-12-07", "2026-12-13")
    assert store.period_bounds("these", "2026-12-10") is None


def test_hub_components_bridge(db, monkeypatch):
    c = TestClient(main.app)
    seen = []
    monkeypatch.setattr(main.hub, "context", lambda s, q, refresh=False: seen.append((s, q)) or {"ok": True, "symbol": s, "q": q})
    r = c.post("/api/analyses", json={"kind": "daily", "decision": "PAS_DE_THESE", "summary": "s",
                                      "hub": [{"type": "chart", "symbol": "eur/usd"}, {"type": "news", "q": "BCE hausse"}]})
    assert r.status_code == 200, r.text
    aid = r.json()["id"]
    assert c.get(f"/api/analyses/{aid}").json()["analysis"]["hub"][0]["symbol"] == "EURUSD"
    got = c.get(f"/api/analyses/{aid}/hub").json()
    assert got["ok"] and seen == [("EURUSD", None), (None, "BCE hausse")] and len(got["contexts"]) == 2
    bad = c.post("/api/analyses", json={"kind": "daily", "decision": "PAS_DE_THESE", "hub": [{"type": "x", "symbol": "A"}]})
    assert bad.status_code == 400


def test_method_gaps_warn_without_blocking(db):
    """docs/macroanalysis.md §4 et §8 : une fiche incomplète s'enregistre, avec ce qui manque."""
    bare = {k: v for k, v in BCE["macro"].items() if k not in ("trigger", "priced", "base_rate")}
    r = analyses.save({**BCE, "macro": {**bare, "form": "maintien", "measure": None}})
    assert r["ok"] and len(r["warnings"]) == 1
    assert all(w in r["warnings"][0] for w in ("déclencheur", "pricé", "taux de base", "niveaux", "invalidation"))
    frail = analyses.method_gaps({**BCE["macro"], "base_rate": {"p": 0.6, "n": 12, "p0": 0.4}}, n_open=3)
    assert "fragile" in frail[0] and "trois au plus" in frail[1]
    with pytest.raises(analyses.Invalid, match="entre 0 et 1"):
        analyses.base_rate({"p": 58})
