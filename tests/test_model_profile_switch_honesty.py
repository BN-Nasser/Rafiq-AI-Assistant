"""A model switch that could not be saved was reported as done.

load_model_profile set the in-memory profile first, then wrote config.json in
place inside a try that only printed a warning. A failed write left the app
answering "success" for a switch that would revert at the next start, and an
interrupted write could truncate the file the app reads at startup.
"""
import json

import pytest

import config.config as config_module
from config.routes.config_api import load_model as load_model_endpoint


def _profile(name="test-profile", local=False):
    return {
        "api_key": "" if local else "sk-example",
        "base_url": "http://localhost:11434/v1" if local else "https://api.openai.com/v1",
        "model_name": "qwen2.5" if local else "gpt-4o-mini",
        "client_type": "local" if local else "api",
    }


def _setup(tmp_path, monkeypatch, profile=None, existing=None):
    target = tmp_path / "config.json"
    if existing is not None:
        target.write_text(json.dumps(existing), encoding="utf-8")
    monkeypatch.setattr(config_module, "CONFIG_JSON", target)
    monkeypatch.setattr(config_module, "get_available_models", lambda: ["test-profile"])
    monkeypatch.setattr(config_module, "_read_profile_env", lambda name: profile or _profile())
    monkeypatch.setattr(config_module, "_inject_profile_env", lambda name: None)
    monkeypatch.setattr(config_module, "ACTIVE_PROFILE", "old-profile")
    return target


def test_a_switch_is_written_to_config_json(tmp_path, monkeypatch):
    target = _setup(tmp_path, monkeypatch, existing={"model_config": {"mode": "local_only", "task_routing": {"chat": "local"}}})

    config_module.load_model_profile("test-profile")

    saved = json.loads(target.read_text(encoding="utf-8"))
    assert saved["model_config"]["mode"] == "api_only"
    assert saved["model_config"]["api_model"] == "gpt-4o-mini"
    assert saved["model_config"]["task_routing"]["chat"] == "api"
    assert config_module.ACTIVE_PROFILE == "test-profile"
    # no temp file left behind
    assert [p.name for p in tmp_path.iterdir()] == ["config.json"]


def test_a_switch_without_a_config_file_creates_one(tmp_path, monkeypatch):
    target = _setup(tmp_path, monkeypatch, profile=_profile(local=True))

    config_module.load_model_profile("test-profile")

    saved = json.loads(target.read_text(encoding="utf-8"))
    assert saved["model_config"]["mode"] == "local_only"
    assert saved["model_config"]["local_model"] == "qwen2.5"


def test_a_failed_save_does_not_switch_the_profile(tmp_path, monkeypatch):
    target = _setup(tmp_path, monkeypatch, existing={"model_config": {"mode": "local_only"}})
    before = target.read_text(encoding="utf-8")

    def _boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(config_module.os, "replace", _boom)

    with pytest.raises(RuntimeError) as err:
        config_module.load_model_profile("test-profile")

    assert "could not save config.json" in str(err.value).lower()
    # memory and the file agree: nothing switched
    assert config_module.ACTIVE_PROFILE == "old-profile"
    assert target.read_text(encoding="utf-8") == before


def test_the_endpoint_reports_a_failed_save(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, existing={"model_config": {"mode": "local_only"}})
    monkeypatch.setattr(config_module.os, "replace",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))

    class _Req:
        async def json(self):
            return {"model": "test-profile"}

    import asyncio
    out = asyncio.run(load_model_endpoint(_Req()))

    assert out.status_code == 400
    assert b"config.json" in out.body


def test_an_unknown_profile_is_still_refused(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)

    with pytest.raises(ValueError):
        config_module.load_model_profile("nope")
