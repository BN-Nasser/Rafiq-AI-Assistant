"""Credentials go to the env file the app actually loads, or the call fails loudly."""
import importlib

from fastapi import FastAPI
from fastapi.testclient import TestClient

import utils.env_store as env_store


def _client():
    app = FastAPI()
    integrations = importlib.import_module("config.routes.integrations")
    config_api = importlib.import_module("config.routes.config_api")
    app.include_router(integrations.router)
    app.include_router(config_api.router)
    return TestClient(app)


def test_env_path_is_the_one_the_app_loads():
    path = str(env_store.SERVICES_ENV_PATH)
    assert path.endswith("config/envs/services.env")
    assert "/config/routes/" not in path


def test_write_values_merges_and_keeps_other_lines(tmp_path, monkeypatch):
    target = tmp_path / "services.env"
    target.write_text("# keep this comment\nOTHER=1\nGITHUB_TOKEN=old\n", encoding="utf-8")
    monkeypatch.setattr(env_store, "SERVICES_ENV_PATH", target)

    written = env_store.write_values({"GITHUB_TOKEN": "new-token", "EXTRA": "x"})

    assert sorted(written) == ["EXTRA", "GITHUB_TOKEN"]
    text = target.read_text(encoding="utf-8")
    assert "# keep this comment" in text
    assert "OTHER=1" in text
    assert "GITHUB_TOKEN=new-token" in text
    assert "GITHUB_TOKEN=old" not in text
    assert env_store.read_values()["EXTRA"] == "x"


def test_write_values_rejects_multiline_and_bad_keys(tmp_path, monkeypatch):
    target = tmp_path / "services.env"
    monkeypatch.setattr(env_store, "SERVICES_ENV_PATH", target)

    for bad in ({"GITHUB_TOKEN": "abc\nevil=1"}, {"bad key": "x"}, {"1BAD": "x"}):
        try:
            env_store.write_values(bad)
        except ValueError:
            continue
        raise AssertionError(f"accepted unsafe input: {bad}")

    assert not target.exists()


def test_setup_rejects_unknown_service(tmp_path, monkeypatch):
    monkeypatch.setattr(env_store, "SERVICES_ENV_PATH", tmp_path / "services.env")

    res = _client().post("/api/integrations/setup", json={"service": "myspace", "credentials": {}})

    assert res.status_code == 400
    assert "notion" in res.json()["error"]
    assert not (tmp_path / "services.env").exists()


def test_setup_rejects_missing_credentials(tmp_path, monkeypatch):
    monkeypatch.setattr(env_store, "SERVICES_ENV_PATH", tmp_path / "services.env")

    res = _client().post("/api/integrations/setup", json={"service": "github", "credentials": {"token": "  "}})

    assert res.status_code == 400
    assert "token" in res.json()["error"]
    assert not (tmp_path / "services.env").exists()


def test_setup_writes_the_real_env_file(tmp_path, monkeypatch):
    target = tmp_path / "services.env"
    monkeypatch.setattr(env_store, "SERVICES_ENV_PATH", target)

    res = _client().post(
        "/api/integrations/setup",
        json={"service": "github", "credentials": {"token": "ghp_example"}},
    )

    assert res.status_code == 200
    assert res.json()["saved"] == ["GITHUB_TOKEN"]
    assert env_store.read_values()["GITHUB_TOKEN"] == "ghp_example"


def test_config_env_writes_the_real_env_file(tmp_path, monkeypatch):
    target = tmp_path / "services.env"
    monkeypatch.setattr(env_store, "SERVICES_ENV_PATH", target)

    res = _client().post("/api/config/env", json={"key": "TELEGRAM_ALLOWED_USERS", "value": "1"})

    assert res.status_code == 200
    assert env_store.read_values()["TELEGRAM_ALLOWED_USERS"] == "1"
