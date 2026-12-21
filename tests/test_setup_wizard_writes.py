"""The first-run wizard writes its two files in one step, never in place."""
import json
import os

import pytest

import graph.setup as setup_wizard
from utils.atomic_json import write_json_atomic


def _refuse(src, dst):
    raise OSError("interrupted")


def _names(directory):
    return sorted(p.name for p in directory.iterdir())


def test_write_json_atomic_replaces_the_file_and_leaves_no_temp(tmp_path):
    target = tmp_path / "settings.json"
    target.write_text('{"old": true}')
    write_json_atomic(target, {"new": True})
    assert json.loads(target.read_text()) == {"new": True}
    assert _names(tmp_path) == ["settings.json"]


def test_write_json_atomic_can_keep_the_file_private(tmp_path):
    target = tmp_path / "private.json"
    write_json_atomic(target, {"a": 1}, private=True)
    assert oct(target.stat().st_mode & 0o777) == "0o600"


def test_save_config_writes_the_whole_config(tmp_path, monkeypatch):
    config = tmp_path / "config.json"
    monkeypatch.setattr(setup_wizard, "CONFIG_PATH", config)
    setup_wizard.save_config({"model_config": {"local_model": "gemma3"}})
    assert json.loads(config.read_text())["model_config"]["local_model"] == "gemma3"
    assert _names(tmp_path) == ["config.json"]


def test_interrupted_config_write_keeps_the_previous_config(tmp_path, monkeypatch):
    config = tmp_path / "config.json"
    config.write_text('{"model_config": {"local_model": "old"}}')
    before = config.read_bytes()
    monkeypatch.setattr(setup_wizard, "CONFIG_PATH", config)
    monkeypatch.setattr(os, "replace", _refuse)
    with pytest.raises(OSError):
        setup_wizard.save_config({"model_config": {"local_model": "new"}})
    assert config.read_bytes() == before
    assert _names(tmp_path) == ["config.json"]


def test_step_5_writes_the_setup_marker(tmp_path, monkeypatch, capsys):
    marker = tmp_path / "SETUP_COMPLETE.json"
    monkeypatch.setattr(setup_wizard, "SETUP_FILE", marker)
    setup_wizard.step_5()
    data = json.loads(marker.read_text())
    assert data["status"] == "complete"
    assert "Rafiq Setup Complete" in capsys.readouterr().out
    assert _names(tmp_path) == ["SETUP_COMPLETE.json"]


def test_interrupted_marker_write_leaves_the_previous_marker(
    tmp_path, monkeypatch, capsys
):
    marker = tmp_path / "SETUP_COMPLETE.json"
    marker.write_text('{"status": "complete", "date": "2026-01-01 00:00:00"}')
    before = marker.read_bytes()
    monkeypatch.setattr(setup_wizard, "SETUP_FILE", marker)
    monkeypatch.setattr(os, "replace", _refuse)
    with pytest.raises(OSError):
        setup_wizard.step_5()
    assert marker.read_bytes() == before
    assert "Setup Complete" not in capsys.readouterr().out
    assert _names(tmp_path) == ["SETUP_COMPLETE.json"]
