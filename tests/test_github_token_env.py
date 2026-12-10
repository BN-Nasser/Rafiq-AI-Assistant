import asyncio

import pytest

from agents.github_agent import mcp_client


def test_token_from_github_token_env(monkeypatch):
    monkeypatch.delenv("GITHUB_PAT", raising=False)
    monkeypatch.setenv("GITHUB_TOKEN", "tok_from_setup_ui")
    assert mcp_client._server_env()["GITHUB_PERSONAL_ACCESS_TOKEN"] == "tok_from_setup_ui"


def test_github_pat_wins_when_both_are_set(monkeypatch):
    monkeypatch.setenv("GITHUB_PAT", "pat_value")
    monkeypatch.setenv("GITHUB_TOKEN", "token_value")
    assert mcp_client._server_env()["GITHUB_PERSONAL_ACCESS_TOKEN"] == "pat_value"


def test_no_token_is_empty_not_missing(monkeypatch):
    monkeypatch.delenv("GITHUB_PAT", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    env = mcp_client._server_env()
    assert env["GITHUB_PERSONAL_ACCESS_TOKEN"] == ""
