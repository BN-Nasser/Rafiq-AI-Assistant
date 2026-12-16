"""Silent failures must be visible: a failed tree read is not an empty repo.

services/mcp/tools/github.py get_tree() returned [] for any failed request, so a
model calling it was told the repository had no files. token_juice.squeeze()
falls back to a plain truncation when the summariser fails, which is a real loss
of detail that nothing recorded.

No network here: the HTTP calls are stubbed, and anthropic is not installed, so
the compressor is imported against a stand-in.
"""
import asyncio
import sys
import types

import pytest


def _install_anthropic_stub():
    if "anthropic" in sys.modules:
        return
    mod = types.ModuleType("anthropic")

    class Anthropic:
        def __init__(self, *args, **kwargs):
            self.messages = types.SimpleNamespace(create=lambda **k: None)

    mod.Anthropic = Anthropic
    sys.modules["anthropic"] = mod


_install_anthropic_stub()

import services.mcp.tools.github as github_module  # noqa: E402
import services.memory.token_juice as token_juice_module  # noqa: E402


class _Resp:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {"message": "nope"}

    def json(self):
        return self._payload


def _stub_get(monkeypatch, responses):
    """responses: a list consumed in call order."""
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        return responses[min(len(calls) - 1, len(responses) - 1)]

    monkeypatch.setattr(github_module.requests, "get", fake_get)
    return calls


REF_OK = _Resp(200, {"object": {"sha": "abc123"}})


def test_a_failed_tree_read_is_an_error_not_an_empty_repo(monkeypatch):
    _stub_get(monkeypatch, [REF_OK, _Resp(500)])

    out = asyncio.run(github_module.GitHubMCPTool().get_tree("owner", "repo"))

    assert not isinstance(out, list)
    assert "error" in out
    assert "HTTP 500" in out["error"]


def test_a_missing_branch_is_still_reported(monkeypatch):
    _stub_get(monkeypatch, [_Resp(404), _Resp(404)])

    out = asyncio.run(github_module.GitHubMCPTool().get_tree("owner", "repo"))

    assert out == {"error": "Branch not found"}


def test_a_real_tree_is_returned(monkeypatch):
    tree = [{"path": "README.md", "type": "blob"}]
    _stub_get(monkeypatch, [REF_OK, _Resp(200, {"tree": tree})])

    out = asyncio.run(github_module.GitHubMCPTool().get_tree("owner", "repo"))

    assert out == tree


def test_an_unexpected_tree_payload_is_an_error(monkeypatch):
    _stub_get(monkeypatch, [REF_OK, _Resp(200, {"not_tree": 1})])

    out = asyncio.run(github_module.GitHubMCPTool().get_tree("owner", "repo"))

    assert "error" in out


def test_compression_failure_is_logged(caplog, monkeypatch):
    juice = token_juice_module.TokenJuice(max_tokens=5)

    class _Failing:
        def create(self, **kwargs):
            raise RuntimeError("provider down")

    juice.client = types.SimpleNamespace(messages=_Failing())
    long_text = "word " * 200

    with caplog.at_level("WARNING", logger="Rafiq.TokenJuice"):
        out = juice.squeeze(long_text, context="test")

    assert out == long_text[: 5 * 4]  # behaviour unchanged
    assert any("Compression failed" in r.getMessage() for r in caplog.records)
    assert any("RuntimeError" in r.getMessage() for r in caplog.records)


def test_compression_failure_does_not_log_the_text(caplog):
    juice = token_juice_module.TokenJuice(max_tokens=5)
    private = "the user's private words " * 50

    class _Failing:
        def create(self, **kwargs):
            raise RuntimeError(private)

    juice.client = types.SimpleNamespace(messages=_Failing())

    with caplog.at_level("WARNING", logger="Rafiq.TokenJuice"):
        juice.squeeze(private, context="test")

    joined = "\n".join(r.getMessage() for r in caplog.records)
    assert "private words" not in joined


def test_short_text_is_returned_untouched(monkeypatch):
    juice = token_juice_module.TokenJuice(max_tokens=4000)
    assert juice.squeeze("short text", context="test") == "short text"
