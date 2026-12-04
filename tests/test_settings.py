"""Réglages : validation, application à chaud, retour au défaut, fichier corrompu."""

import json
from types import SimpleNamespace

import pytest

from orchestrator import freshness, settings


@pytest.fixture
def reg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(settings, "_DEFAULTS", {})
    monkeypatch.setattr(freshness, "EVERY_S", freshness.EVERY_S)  # restauré après le test
    r = SimpleNamespace(refresh_hours=(7, 12, 20), backup_hour=3, backup_days=7, sample_seconds=60, retention_days=7)
    assert settings.init(r) == []
    return r


def test_validate_bounds():
    assert settings.validate("sample_seconds", "30") == 30
    assert settings.validate("refresh_hours", "20, 7,12") == [7, 12, 20]
    for key, bad in [("sample_seconds", 5), ("sample_seconds", "x"), ("refresh_hours", "25"), ("refresh_hours", ""), ("inconnu", 1)]:
        with pytest.raises(settings.Invalid):
            settings.validate(key, bad)


def test_save_applies_live_and_resets(reg):
    out = settings.save({"sample_seconds": 30, "refresh_hours": "6,13", "freshness_every_s": 120})
    assert reg.sample_seconds == 30 and reg.refresh_hours == (6, 13) and freshness.EVERY_S == 120
    item = {x["key"]: x for x in out["items"]}
    assert item["sample_seconds"]["overridden"] and item["sample_seconds"]["default"] == 60
    saved = json.loads(settings.PATH.read_text())["values"]
    assert saved == {"sample_seconds": 30, "refresh_hours": [6, 13], "freshness_every_s": 120}
    settings.save({"sample_seconds": None, "refresh_hours": [7, 12, 20]})  # nul ou égal au défaut : retiré
    assert reg.sample_seconds == 60 and reg.refresh_hours == (7, 12, 20)
    assert json.loads(settings.PATH.read_text())["values"] == {"freshness_every_s": 120}


def test_save_is_all_or_nothing(reg):
    with pytest.raises(settings.Invalid):
        settings.save({"sample_seconds": 30, "retention_days": 999})
    assert reg.sample_seconds == 60 and not settings.PATH.exists()


def test_init_skips_bad_saved_values(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(settings, "_DEFAULTS", {})
    settings.PATH.write_text(json.dumps({"values": {"sample_seconds": 45, "backup_hour": 99}}))
    r = SimpleNamespace(refresh_hours=(7,), backup_hour=3, backup_days=7, sample_seconds=60, retention_days=7)
    errors = settings.init(r)
    assert r.sample_seconds == 45 and r.backup_hour == 3 and len(errors) == 1
