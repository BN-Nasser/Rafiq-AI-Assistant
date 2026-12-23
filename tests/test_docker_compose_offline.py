"""The compose setup must be runnable: a real Dockerfile and opt-in side services."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def test_dockerfile_exists_and_runs_the_server():
    df = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.11" in df
    assert "requirements/base.txt" in df
    assert "uvicorn" in df and "config.server:app" in df
    assert "EXPOSE 8000" in df


def test_compose_parses_and_api_is_self_contained():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    api = services["api"]
    assert api["build"] == "."
    assert "8000:8000" in api["ports"]
    # the default `docker compose up` must not need services that are off by default
    assert not api.get("depends_on")
    assert any("sqlite" in str(e) for e in api["environment"])


def test_optional_services_are_profiled():
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))["services"]
    for name in ("mysql", "redis", "chroma", "worker", "flower"):
        assert services[name].get("profiles"), f"{name} must be opt-in via a profile"


def test_env_defaults_exist():
    api = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))["services"]["api"]
    env = [str(e) for e in api["environment"]]
    assert all(":-" in e or "=" not in e for e in env)  # no unset-var traps
