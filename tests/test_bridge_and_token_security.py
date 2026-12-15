"""Security guards: no eval endpoint in the bridge, loopback bind, safe token compare."""
import pathlib

import pytest

import graph.rafiq as rafiq
import utils.api_token as api_token

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
BRIDGE = REPO_ROOT / "integrations" / "whatsapp" / "server.js"


def test_bridge_has_no_eval_endpoint():
    """The bridge drives a signed-in WhatsApp session; it must not expose eval."""
    src = BRIDGE.read_text(encoding="utf-8")
    assert "app.post('/eval'" not in src
    assert 'app.post("/eval"' not in src
    assert "eval(code)" not in src


def test_bridge_binds_to_loopback_by_default():
    src = BRIDGE.read_text(encoding="utf-8")
    assert "process.env.WHATSAPP_SERVICE_HOST || '127.0.0.1'" in src
    assert "app.listen(PORT, HOST" in src


class _Req:
    def __init__(self, path="/api/models", headers=None):
        self.url = type("U", (), {"path": path})()
        self.headers = headers or {}


def test_token_rejects_wrong_and_prefix_tokens(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "s3cret-token")
    assert api_token.token_ok(_Req(headers={"authorization": "Bearer s3cret-token"}))
    assert not api_token.token_ok(_Req(headers={"authorization": "Bearer s3cret"}))
    assert not api_token.token_ok(_Req(headers={"authorization": "Bearer s3cret-token-longer"}))
    assert not api_token.token_ok(_Req(headers={}))


def test_token_compare_handles_non_ascii_without_raising(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "tökén-ünicode")
    assert api_token.token_ok(_Req(headers={"x-api-token": "tökén-ünicode"}))
    assert not api_token.token_ok(_Req(headers={"x-api-token": "token-unicode"}))


def test_logs_command_never_uses_a_shell(monkeypatch, tmp_path):
    log = tmp_path / "rafiq.log"
    log.write_text("line\n", encoding="utf-8")
    monkeypatch.setattr(rafiq, "LOG_FILE", log)

    calls = []
    monkeypatch.setattr(rafiq.subprocess, "run", lambda *a, **k: calls.append((a, k)))

    rafiq.cmd_logs("5; rm -rf /tmp/should-not-run")
    assert calls == []  # non-numeric count is refused, nothing executed

    rafiq.cmd_logs(7)
    assert len(calls) == 1
    args = calls[0][0][0]
    assert args == ["tail", "-n", "7", str(log)]
    assert "shell" not in calls[0][1]
