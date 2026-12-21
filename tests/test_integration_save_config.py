"""Saving integration credentials is all or nothing, and says nothing secret.

The route wrote key by key, so a failure on a later key left the earlier ones
saved while the reply said only "error" - and the exception text went back to
the page from a credential file.
"""
import asyncio
import logging

import pytest

from api.routes import integration as integ_route
from utils import env_store


@pytest.fixture()
def env_file(tmp_path, monkeypatch):
    path = tmp_path / "services.env"
    path.write_text("EXISTING_KEY=keep-me\n", encoding="utf-8")
    monkeypatch.setattr(env_store, "env_path", lambda: path)
    monkeypatch.setenv("EXISTING_KEY", "keep-me")
    return path


def test_every_key_is_saved_in_one_go(env_file):
    result = asyncio.run(integ_route.api_integrations_save_config(
        integ_route.ConfigUpdate(platform="telegram", config={"TG_TOKEN": "abc", "TG_CHAT": "42"})
    ))

    assert result["status"] == "success"
    assert sorted(result["saved"]) == ["TG_CHAT", "TG_TOKEN"]
    text = env_file.read_text(encoding="utf-8")
    assert "TG_TOKEN=abc" in text and "TG_CHAT=42" in text
    assert "EXISTING_KEY=keep-me" in text


def test_a_bad_key_saves_nothing_and_says_nothing_secret(env_file, caplog):
    before = env_file.read_text(encoding="utf-8")

    with caplog.at_level(logging.DEBUG, logger="Rafiq.IntegrationsAPI"):
        result = asyncio.run(integ_route.api_integrations_save_config(
            integ_route.ConfigUpdate(
                platform="telegram",
                config={"GOOD_TOKEN": "secret-value-123", "bad key": "x"},
            )
        ))

    assert result["status"] == "error"
    assert result["message"] == "The configuration was not saved."
    assert "secret-value-123" not in result["message"]
    assert env_file.read_text(encoding="utf-8") == before, "no key may be written when one is invalid"

    for record in caplog.records:
        assert record.exc_info is None
        assert "secret-value-123" not in record.getMessage()
        assert "ValueError" in record.getMessage()


def test_a_write_failure_reports_an_error_without_the_text(env_file, monkeypatch, caplog):
    def refuse(*args, **kwargs):
        raise OSError("disk full for /home/someone/secret-value-123")

    monkeypatch.setattr(env_store, "write_values", refuse)
    before = env_file.read_text(encoding="utf-8")

    with caplog.at_level(logging.DEBUG, logger="Rafiq.IntegrationsAPI"):
        result = asyncio.run(integ_route.api_integrations_save_config(
            integ_route.ConfigUpdate(platform="telegram", config={"TG_TOKEN": "secret-value-123"})
        ))

    assert result["status"] == "error"
    assert "secret-value-123" not in str(result)
    assert env_file.read_text(encoding="utf-8") == before
    for record in caplog.records:
        assert "secret-value-123" not in record.getMessage()
        assert "OSError" in record.getMessage()
