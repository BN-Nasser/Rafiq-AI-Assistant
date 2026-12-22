"""Phase 1 wiring: core policy/health/scheduler in actual runtime paths."""
import asyncio

from core.health import aggregate, normalize_state
from core.scheduler import proactive_enabled
from services.mcp.server import MCPServer


def _server():
    srv = MCPServer.__new__(MCPServer)
    srv.tools = {}
    calls = []
    srv.register_tool("list_things", "List things", lambda: calls.append("list") or "ok")
    srv.register_tool("cronjob", "Manage cron jobs",
                      lambda action="list": calls.append(action) or "done")
    srv.register_tool("github_create_issue", "Create issue",
                      lambda: calls.append("issue") or "created")
    return srv, calls


def test_normal_tool_passes():
    srv, calls = _server()
    assert asyncio.run(srv.call_tool("list_things", {})) == "ok"
    assert calls == ["list"]


def test_external_tool_allowed_by_standing_grant():
    srv, calls = _server()
    assert asyncio.run(srv.call_tool("github_create_issue", {})) == "created"


def test_destructive_action_blocked_without_approval():
    srv, calls = _server()
    result = asyncio.run(srv.call_tool("cronjob", {"action": "remove"}))
    assert result["needs_approval"] is True
    assert result["risk"] == "destructive"
    assert calls == []  # handler never ran


def test_destructive_action_runs_with_approval():
    srv, calls = _server()
    result = asyncio.run(srv.call_tool("cronjob", {"action": "remove"}, approved=True))
    assert result == "done"
    assert calls == ["remove"]


def test_list_tools_declares_risk():
    srv, _ = _server()
    risks = {t["name"]: t["risk"] for t in asyncio.run(srv.list_tools())}
    assert risks["github_create_issue"] == "external"
    assert risks["list_things"] == "read"


def test_health_normalize_and_aggregate_honest():
    assert normalize_state("ready (3 tools)") == "ready"
    assert normalize_state("not_running") == "unknown"
    assert normalize_state("bridge_http_500") == "degraded"
    agg = aggregate({"llm": "ready", "whatsapp": "not_running", "mcp": "ready (2 tools)"})
    assert agg["status"] == "unknown"  # never upgrades to healthy
    assert aggregate({"a": "ready", "b": "error"})["status"] == "error"


def test_proactive_opt_in_only():
    assert proactive_enabled({}) is False
    assert proactive_enabled({"RAFIQ_PROACTIVE": "0"}) is False
    assert proactive_enabled({"RAFIQ_PROACTIVE": "1"}) is True
