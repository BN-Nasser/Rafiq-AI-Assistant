import asyncio

import pytest

from services.mcp.tools import github as gh


class _Resp:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}

    def json(self):
        return self._payload


def test_headers_read_token_at_call_time(monkeypatch):
    monkeypatch.delenv("GITHUB_PAT", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    tool = gh.GitHubMCPTool()
    assert tool._headers() == {}
    monkeypatch.setenv("GITHUB_TOKEN", "late_loaded_token")
    assert tool._headers()["Authorization"] == "token late_loaded_token"


def test_list_repos_reports_error_instead_of_raising(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setattr(gh.requests, "get", lambda *a, **k: _Resp(401, {"message": "Bad credentials"}))
    out = asyncio.run(gh.GitHubMCPTool().list_repos())
    assert "error" in out
    assert "401" in out["error"]


def test_get_file_reports_error_instead_of_raising(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setattr(gh.requests, "get", lambda *a, **k: _Resp(404, {"message": "Not Found"}))
    out = asyncio.run(gh.GitHubMCPTool().get_file("o", "r", "nope.txt"))
    assert "error" in out and "404" in out["error"]


def test_create_repo_reports_error_instead_of_raising(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setattr(gh.requests, "post", lambda *a, **k: _Resp(422, {"message": "name already exists"}))
    out = asyncio.run(gh.GitHubMCPTool().create_repo("x"))
    assert "error" in out and "already exists" in out["error"]
