"""Tests for settings persistence and graceful failure."""
import json

from game.app_settings import AppSettings


def test_settings_round_trip(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    settings = AppSettings()
    monkeypatch.setattr(settings, "_PATH", str(path))
    settings.sfx_volume = 0.42

    assert settings.save() is True

    loaded = AppSettings()
    monkeypatch.setattr(loaded, "_PATH", str(path))
    loaded.load()

    assert loaded.sfx_volume == 0.42


def test_missing_file_keeps_defaults(tmp_path, monkeypatch):
    settings = AppSettings()
    monkeypatch.setattr(settings, "_PATH", str(tmp_path / "absent.json"))

    settings.load()

    assert settings.sfx_volume == 0.70


def test_corrupt_file_keeps_defaults(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    path.write_text("{not valid json", encoding="utf-8")

    settings = AppSettings()
    monkeypatch.setattr(settings, "_PATH", str(path))
    settings.load()

    assert settings.sfx_volume == 0.70


def test_volume_is_clamped(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"sfx_volume": 9.5}), encoding="utf-8")

    settings = AppSettings()
    monkeypatch.setattr(settings, "_PATH", str(path))
    settings.load()

    assert settings.sfx_volume == 1.0


def test_save_failure_does_not_raise(tmp_path, monkeypatch):
    settings = AppSettings()
    monkeypatch.setattr(settings, "_PATH", str(tmp_path / "missing" / "settings.json"))

    assert settings.save() is False
