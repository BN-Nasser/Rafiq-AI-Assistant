"""services.env holds every integration credential.

It was written in place, so an interrupted write could truncate it, and it was
written without validation through utils/config_manager, where a value with a
newline in it could add a second variable of its own.
"""
import os
import stat

import pytest

import utils.env_store as env_store
from utils.config_manager import update_env_variable


def _target(tmp_path, monkeypatch):
    path = tmp_path / "services.env"
    monkeypatch.setattr(env_store, "SERVICES_ENV_PATH", path)
    return path


def test_the_file_is_private_and_has_no_leftover_temp(tmp_path, monkeypatch):
    path = _target(tmp_path, monkeypatch)

    env_store.write_values({"TELEGRAM_BOT_TOKEN": "secret"})

    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert [p.name for p in tmp_path.iterdir()] == ["services.env"]


def test_a_failed_write_keeps_the_previous_file(tmp_path, monkeypatch):
    path = _target(tmp_path, monkeypatch)
    env_store.write_values({"TELEGRAM_BOT_TOKEN": "old"})
    before = path.read_text(encoding="utf-8")

    def _boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(env_store.os, "replace", _boom)

    with pytest.raises(OSError):
        env_store.write_values({"TELEGRAM_BOT_TOKEN": "new"})

    assert path.read_text(encoding="utf-8") == before
    assert [p.name for p in tmp_path.iterdir()] == ["services.env"]


def test_config_manager_writes_the_file_the_app_loads(tmp_path, monkeypatch):
    path = _target(tmp_path, monkeypatch)

    update_env_variable("NOTION_API_KEY", "abc123")

    assert env_store.read_values()["NOTION_API_KEY"] == "abc123"
    assert path.exists()


def test_a_newline_in_a_value_cannot_add_a_second_variable(tmp_path, monkeypatch):
    path = _target(tmp_path, monkeypatch)
    env_store.write_values({"SAFE": "1"})

    with pytest.raises(ValueError):
        update_env_variable("NOTION_API_KEY", "abc\nDANGEROUS=1")

    text = path.read_text(encoding="utf-8")
    assert "DANGEROUS" not in text
    assert env_store.read_values() == {"SAFE": "1"}


def test_an_invalid_key_is_refused(tmp_path, monkeypatch):
    path = _target(tmp_path, monkeypatch)
    env_store.write_values({"SAFE": "1"})

    with pytest.raises(ValueError):
        update_env_variable("bad key", "x")

    assert env_store.read_values() == {"SAFE": "1"}


def test_the_running_process_sees_the_value(tmp_path, monkeypatch):
    _target(tmp_path, monkeypatch)

    update_env_variable("GITHUB_TOKEN", "ghp_example")

    assert os.environ["GITHUB_TOKEN"] == "ghp_example"
