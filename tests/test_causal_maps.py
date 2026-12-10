"""Cartes causales (Macro Research › Recherche macro) et routine matinale : format, propagation, API, MCP."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from orchestrator import causal_maps as cm
from orchestrator import main, morning, store


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "t.db"

    def connect(p=path):
        con = sqlite3.connect(p, timeout=5)
        con.row_factory = sqlite3.Row
        return con

    monkeypatch.setattr(store, "_connect", connect)
    monkeypatch.setattr(cm, "ASSETS", tmp_path / "assets")
    store.init(path)
    return path


OPS = [
    {"op": "add_node", "id": "us2y", "label": "Taux 2 ans US", "state": "up"},
    {"op": "add_node", "id": "carry", "label": "Carry USD/JPY", "near": "us2y"},
    {"op": "add_node", "id": "risk", "label": "Aversion au risque"},
    {"op": "add_node", "id": "usdjpy", "label": "USDJPY", "kind": "instrument", "near": "carry"},
    {"op": "add_node", "url": "RP-194b7a46", "title": "FX Daily: Fed dots"},
    {"op": "add_edge", "from": "us2y", "to": "carry", "sign": "+", "mechanism": "écart de taux", "proof": "valide",
     "refs": ["model:M3v4"]},
    {"op": "add_edge", "from": "Carry USD/JPY", "to": "usdjpy", "sign": "+", "mechanism": "portage", "proof": "documente"},
    {"op": "add_edge", "from": "us2y", "to": "risk", "sign": "+", "mechanism": "conditions financières"},
    {"op": "add_edge", "from": "risk", "to": "usdjpy", "sign": "-", "mechanism": "rapatriement JPY", "proof": "documente"},
]


def _doc():
    doc, _ = cm.apply_ops({"nodes": [], "edges": []}, OPS)
    return doc


def test_ops_place_nodes_and_keep_json_canvas():
    doc = _doc()
    ids = {n["id"] for n in doc["nodes"]}
    assert {"us2y", "carry", "risk", "usdjpy"} <= ids
    # JSON Canvas : positions entières, flèches vers des nœuds existants, sens sous `horacle`
    for n in doc["nodes"]:
        assert all(isinstance(n[k], int) for k in ("x", "y", "width", "height"))
    src = next(n for n in doc["nodes"] if n["type"] == "link")
    assert src["horacle"]["ref"] == "RP-194b7a46"
    e = next(e for e in doc["edges"] if e["fromNode"] == "risk")
    assert e["horacle"]["sign"] == "-" and e["label"].startswith("−")
    # une flèche signée sans preuve dite est une hypothèse
    assert next(e for e in doc["edges"] if e["toNode"] == "risk")["horacle"]["proof"] == "hypothese"
    # pas de chevauchement entre nœuds placés automatiquement
    boxes = [(n["x"], n["y"], n["width"], n["height"]) for n in doc["nodes"]]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]


def test_propagation_shows_conflict_instead_of_veto():
    r = cm.propagate(_doc(), {"us2y": 1})
    j = r["nodes"]["usdjpy"]
    assert j["direction"] == "ambigu" and j["up_paths"] == 1 and j["down_paths"] == 1
    # camp haussier : maillon le plus faible = documenté ; camp baissier : hypothèse (us2y→risk)
    assert j["strongest_up"] == "documente" and j["strongest_down"] == "hypothese"
    assert r["nodes"]["carry"]["direction"] == "up" and "usdjpy" in r["instruments"]
    # sans la jambe risque, la chaîne est nette
    doc, _ = cm.apply_ops(_doc(), [{"op": "remove", "id": "risk"}])
    assert cm.propagate(doc, {"us2y": -1})["nodes"]["usdjpy"]["direction"] == "down"


def test_text_rendering_and_loops():
    doc, _ = cm.apply_ops(_doc(), [{"op": "add_edge", "from": "usdjpy", "to": "risk", "sign": "+", "mechanism": "boucle"}])
    t = cm.to_text(doc, "USDJPY et taux US", {"version": 2, "updated_at": "2026-12-10T10:00:00Z", "thesis": "USDJPY"})
    assert "Taux 2 ans US —(+)→ Carry USD/JPY : écart de taux [validé · model:M3v4]" in t
    assert "Aversion au risque —(−)→ USDJPY" in t and "[RP-194b7a46]" in t and "Thèse liée : USDJPY" in t
    assert any(lp["type"] == "B" for lp in cm.feedback_loops(doc))  # risque → USDJPY (−) → risque (+)


@pytest.mark.parametrize("bad, msg", [
    ({"nodes": [{"id": "a"}, {"id": "a"}]}, "double"),
    ({"nodes": [{"id": "a"}], "edges": [{"fromNode": "a", "toNode": "z"}]}, "fromNode"),
    ({"nodes": [{"id": "a", "type": "link", "url": "javascript:alert(1)"}]}, "lien"),
    ({"nodes": [{"id": "a", "type": "file", "file": "/etc/passwd"}]}, "image"),
])
def test_normalize_rejects(bad, msg):
    with pytest.raises(cm.Invalid, match=msg):
        cm.normalize(bad)


def test_api_roundtrip_versions_conflict_and_assets(db):
    c = TestClient(main.app)
    m = c.post("/api/maps", json={"title": "USDJPY", "thesis": "USDJPY", "doc": {"nodes": [], "edges": []}}).json()["map"]
    r = c.post(f"/api/maps/{m['id']}/edit", json={"ops": OPS, "note": "test"}).json()
    assert r["ok"] and r["map"]["version"] == 2 and r["map"]["counts"]["causal"] == 4
    g = c.get(f"/api/maps/{m['id']}").json()
    assert "Taux 2 ans US" in g["text"]
    assert c.get(f"/api/maps/{m['id']}?format=text").text.startswith("Carte « USDJPY »")
    p = c.post(f"/api/maps/{m['id']}/propagate", json={"shocks": {"Taux 2 ans US": "up"}}).json()
    assert p["instruments"]["usdjpy"]["direction"] == "ambigu"
    # écriture sur une version périmée : conflit
    stale = c.put(f"/api/maps/{m['id']}", json={"doc": g["map"]["doc"], "version": 1})
    assert stale.status_code == 409
    ok = c.put(f"/api/maps/{m['id']}", json={"doc": g["map"]["doc"], "version": 2, "title": "USDJPY v3"}).json()
    assert ok["map"]["version"] == 3 and len(c.get(f"/api/maps/{m['id']}/versions").json()["versions"]) == 3
    assert c.get("/api/maps?thesis=usdjpy").json()["maps"][0]["id"] == m["id"]
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    f = c.post("/api/maps/assets?name=x.png", content=png).json()["file"]
    assert c.get(f).content == png
    assert c.post("/api/maps/assets?name=x.exe", content=b"MZ").status_code == 400
    assert c.delete(f"/api/maps/{m['id']}").json()["ok"] and c.get(f"/api/maps/{m['id']}").status_code == 404


def test_morning_routine(db, monkeypatch):
    monkeypatch.setattr(morning, "_fx_daily", lambda: {"ref": "RP-00000001", "title": "FX Daily: test", "source": "ING THINK",
                                                       "url": "https://think.ing.com/x", "published": "2026-12-10T07:45:00Z",
                                                       "zones": ["USD"]})
    arts = [{"ref": f"RP-0000000{i}", "title": f"Article {i}", "score": 100 - i, "grp": "g1" if i in (2, 3) else f"g{i}",
             "category": "commercial_bank" if i == 4 else "macro_news", "type": "opinion" if i == 4 else "market",
             "source_tier": 2, "url": f"https://x/{i}", "published": "2026-12-10T08:00:00Z", "zones": []} for i in range(2, 8)]
    monkeypatch.setattr(morning.research, "articles", lambda hours=24: {"ok": True, "articles": arts})
    c = TestClient(main.app)
    b = c.get("/api/morning").json()
    refs = [r["ref"] for r in b["reads"]]
    assert refs[0] == "RP-00000001" and len(refs) == 4
    assert "RP-00000003" not in refs  # même événement que RP-00000002
    assert not b["complete"]
    for r in b["reads"]:
        b = c.post("/api/morning/read", json={"ref": r["ref"], "opinion": "Lu, d'accord sur le dollar", "stance": "accord"}).json()
    assert b["complete"]
    b = c.post("/api/morning/ideas", json={"text": "La Fed ne remontera plus en 2027", "refs": ["RP-00000001"]}).json()
    assert not b["complete"] and b["progress"]["ideas"] == [0, 1]
    b = c.post(f"/api/morning/ideas/{b['ideas'][0]['id']}", json={"stance": "desaccord", "opinion": "dots trop hauts"}).json()
    assert b["complete"]
    assert c.post("/api/morning/read", json={"ref": "RP-00000001", "stance": "bof"}).status_code == 400
    # une fois tranchées, les lectures ne bougent plus
    assert morning.pick() == 0


def test_mcp_tools_registered():
    import asyncio

    from orchestrator import mcp_server
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert {"causal_map_list", "causal_map_get", "causal_map_create", "causal_map_edit", "causal_map_propagate",
            "morning_brief", "morning_idea_add", "today_actions", "alerts_inbox", "analysis_scorecard"} <= names
