"""The MCP notion_list tool returned Notion's error body as if it were data.

list_databases called resp.json() and returned it whatever the status, so a
401 "API token is invalid" reached the model looking like a list of databases,
and the token was read once at import, so a key saved later never took effect.
"""
import asyncio

import pytest

import services.mcp.tools.notion as notion_module


class _Resp:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class _Client:
    """Stands in for httpx.AsyncClient and records the request."""

    def __init__(self, resp=None, raises=None, sink=None, **kwargs):
        self._resp = resp
        self._raises = raises
        self._sink = sink

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, headers=None, json=None):
        if self._sink is not None:
            self._sink.update({"url": url, "headers": headers or {}, "json": json})
        if self._raises:
            raise self._raises
        return self._resp


def _patch(monkeypatch, **kwargs):
    monkeypatch.setattr(notion_module.httpx, "AsyncClient", lambda **kw: _Client(**kwargs))


def test_a_missing_key_is_reported_without_calling_notion(monkeypatch):
    monkeypatch.delenv("NOTION_API_KEY", raising=False)

    def _boom(**kwargs):
        raise AssertionError("no request should be sent without a key")

    monkeypatch.setattr(notion_module.httpx, "AsyncClient", _boom)
    out = asyncio.run(notion_module.notion_tool.list_databases())
    assert "error" in out
    assert "Notion API key" in out["error"]


def test_an_unauthorised_response_is_an_error_not_a_result(monkeypatch):
    monkeypatch.setenv("NOTION_API_KEY", "secret-key")
    _patch(monkeypatch, resp=_Resp(401, {"object": "error", "status": 401,
                                         "code": "unauthorized",
                                         "message": "API token is invalid."}))
    out = asyncio.run(notion_module.notion_tool.list_databases())
    assert "error" in out
    assert "HTTP 401" in out["error"]
    assert "API token is invalid." in out["error"]


def test_a_good_response_is_returned_unchanged(monkeypatch):
    monkeypatch.setenv("NOTION_API_KEY", "secret-key")
    body = {"object": "list", "results": [{"id": "db1"}], "has_more": False}
    _patch(monkeypatch, resp=_Resp(200, body))
    out = asyncio.run(notion_module.notion_tool.list_databases())
    assert out == body


def test_an_unreachable_notion_is_reported(monkeypatch):
    monkeypatch.setenv("NOTION_API_KEY", "secret-key")
    _patch(monkeypatch, raises=OSError("name resolution failed"))
    out = asyncio.run(notion_module.notion_tool.list_databases())
    assert "error" in out
    assert "could not reach Notion" in out["error"]


def test_a_non_json_body_is_reported(monkeypatch):
    monkeypatch.setenv("NOTION_API_KEY", "secret-key")
    _patch(monkeypatch, resp=_Resp(200, ValueError("not json")))
    out = asyncio.run(notion_module.notion_tool.list_databases())
    assert "error" in out
    assert "not JSON" in out["error"]


def test_the_key_is_read_at_call_time(monkeypatch):
    """A key saved after the module was imported still works."""
    monkeypatch.delenv("NOTION_API_KEY", raising=False)
    tool = notion_module.notion_tool
    assert "error" in asyncio.run(tool.list_databases())

    monkeypatch.setenv("NOTION_API_KEY", "saved-later")
    sink = {}
    _patch(monkeypatch, resp=_Resp(200, {"results": []}), sink=sink)
    asyncio.run(tool.list_databases())
    assert sink["headers"]["Authorization"] == "Bearer saved-later"


def test_adding_a_page_reports_failure_too(monkeypatch):
    monkeypatch.setenv("NOTION_API_KEY", "secret-key")
    _patch(monkeypatch, resp=_Resp(400, {"object": "error", "code": "validation_error",
                                         "message": "properties is not valid"}))
    out = asyncio.run(notion_module.notion_tool.add_page("db1", {}))
    assert "error" in out
    assert "properties is not valid" in out["error"]
