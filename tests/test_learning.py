"""Tests unitaires du module Hub Learning / PolyGlot (`orchestrator.learning`)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from orchestrator import learning, main, store


@pytest.fixture()
def pg_env(monkeypatch, tmp_path):
    db_path = tmp_path / "orch.db"
    orig_connect = store._connect
    monkeypatch.setattr(store, "DB_PATH", db_path)
    monkeypatch.setattr(store, "_connect", lambda path=db_path: orig_connect(db_path))
    monkeypatch.setattr(learning, "LEGACY_CONTENT_PATH", tmp_path / "missing_content.json")
    store.init(db_path)
    return db_path


def test_seed_daily_complete_srs_and_vocab(pg_env):
    ov = learning.overview()
    assert ov["ok"] is True
    assert ov["stats"]["total"] == len(learning.CURATED_NEW_TOPICS)
    assert len(ov["daily"]) == 3
    first = ov["daily"][0]
    assert first["source"] == "curated_new"
    assert first["current_step"] == "fr"

    # Étape 1 : FR -> EN
    r1 = learning.complete_step(first["id"], target_lang="en")
    assert r1["step_completed"] == "fr"
    assert r1["next_step"] == "en"

    # Étape 2 : Évaluation EN -> planification SRS J+7
    r2 = learning.complete_step(first["id"], oral_score=5, written_score=4)
    assert r2["step_completed"] == "en"
    assert r2["next_step"] == "scheduled"
    assert r2["next_review"]

    ov2 = learning.overview()
    assert ov2["streak"] == 1
    assert ov2["stats"]["evaluations"] == 1
    assert ov2["stats"]["scheduled"] == 1
    assert len(ov2["history"]) == 1

    # Vocabulaire CRUD
    v = learning.add_vocab("tail risk", "risque extrême", lang="en", article_id=first["id"])
    assert v["vocab"]["word"] == "tail risk"
    assert len(learning.overview()["vocab"]) == 1
    learning.delete_vocab(v["vocab"]["id"])
    assert len(learning.overview()["vocab"]) == 0


def test_draw_skip_custom_and_preview_validation(pg_env, monkeypatch):
    ov = learning.overview()
    ids_before = {a["id"] for a in ov["daily"]}

    drawn = learning.draw_new_daily()
    assert drawn["ok"] is True
    ids_after = {a["id"] for a in drawn["daily"]}
    assert ids_after != ids_before

    # Skip + enqueue
    one_id = drawn["daily"][0]["id"]
    assert learning.skip_article(one_id)["ok"] is True
    assert learning.enqueue_article(one_id)["ok"] is True

    # Ajout perso
    custom = learning.add_custom_topic("Effet Cantillon", domain="Macroéconomie", why_to_read="Injection monétaire asymétrique")
    assert custom["article"]["source"] == "custom"
    assert "fr.wikipedia.org/wiki/" in custom["article"]["url_fr"]

    # Validation stricte URL aperçu
    with pytest.raises(ValueError):
        learning.fetch_preview("https://evil.example.com/wiki/Test")

    class FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "title": "Dilemme de Triffin",
                "extract": "Le dilemme de Triffin décrit un conflit d'intérêts.",
                "description": "Concept économique",
                "thumbnail": {"source": "https://upload.wikimedia.org/thumb.jpg"},
                "content_urls": {"desktop": {"page": "https://fr.wikipedia.org/wiki/Dilemme_de_Triffin"}},
            }

    class FakeClient:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, **kw):
            return FakeResp()

    monkeypatch.setattr(learning.httpx, "Client", FakeClient)
    pv = learning.fetch_preview("https://fr.wikipedia.org/wiki/Dilemme_de_Triffin")
    assert pv["ok"] is True
    assert pv["lang"] == "fr"
    assert "Triffin" in pv["title"]


def test_discover_and_api_routes(pg_env, monkeypatch):
    class FakeClient:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, params=None, **kw):
            class R:
                def raise_for_status(self):
                    return None

                def json(self):
                    if params and params.get("list") == "search":
                        return {"query": {"search": [{"title": "Stagflation"}, {"title": "Politique monétaire"}]}}
                    return {
                        "query": {
                            "pages": {
                                "1": {
                                    "title": "Stagflation",
                                    "extract": "Combinaison d'une inflation élevée et d'une croissance faible.",
                                    "langlinks": [
                                        {"lang": "en", "url": "https://en.wikipedia.org/wiki/Stagflation"},
                                        {"lang": "es", "url": "https://es.wikipedia.org/wiki/Estanflaci%C3%B3n"},
                                    ],
                                }
                            }
                        }
                    }

            return R()

    monkeypatch.setattr(learning.httpx, "Client", FakeClient)
    disc = learning.discover_wikipedia_topics(theme="macro", count=2)
    assert disc["ok"] is True
    assert disc["added"][0]["title"] == "Stagflation"
    assert disc["added"][0]["source"] == "wikipedia"

    # Routes FastAPI
    client = TestClient(main.app)
    r = client.get("/api/learning/polyglot")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert any(a["title"] == "Stagflation" for a in body["daily"])
