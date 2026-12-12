import asyncio

import pytest

from agents.computer_use_agent.core import ComputerUseCore


def test_structured_failure_is_not_counted_as_success():
    assert ComputerUseCore._step_ok({"success": False}) is False
    assert ComputerUseCore._step_ok({"ok": False}) is False
    assert ComputerUseCore._step_ok({"error": "permission denied"}) is False
    assert ComputerUseCore._step_ok({"status": "failed"}) is False


def test_structured_success_is_counted():
    assert ComputerUseCore._step_ok({"success": True}) is True
    assert ComputerUseCore._step_ok({"ok": True, "attachment": "/tmp/a.png"}) is True
    assert ComputerUseCore._step_ok({"status": "success"}) is True


def test_string_results_use_failure_markers():
    assert ComputerUseCore._step_ok("Screenshot successfully saved to /tmp/a.png") is True
    assert ComputerUseCore._step_ok("Error: boom") is False
    assert ComputerUseCore._step_ok("Unknown action: teleport") is False
    assert ComputerUseCore._step_ok("") is False


def test_unknown_action_is_reported_as_an_error():
    core = ComputerUseCore.__new__(ComputerUseCore)
    out = asyncio.run(core.execute_tool("teleport", {}))
    assert isinstance(out, str)
    assert out.lower().startswith("error")
