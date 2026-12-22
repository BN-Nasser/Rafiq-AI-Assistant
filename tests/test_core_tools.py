import pytest

from core.approvals import ApprovalPolicy, Decision, Risk
from core.tools import ToolRegistry, ToolSpec


def make_registry():
    registry = ToolRegistry(policy=ApprovalPolicy())
    registry.register(ToolSpec("search_notes", "Search notes", Risk.READ,
                               handler=lambda q: [q]))
    registry.register(ToolSpec("delete_note", "Delete a note",
                               Risk.DESTRUCTIVE, handler=lambda id: True))
    return registry


def test_schemas_expose_risk():
    schemas = {s["name"]: s for s in make_registry().schemas()}
    assert schemas["delete_note"]["risk"] == "destructive"
    assert schemas["search_notes"]["parameters"]["type"] == "object"


def test_allowed_tool_runs():
    assert make_registry().run("search_notes", q="x") == ["x"]


def test_destructive_tool_blocked_without_approval():
    registry = make_registry()
    assert registry.decision_for("delete_note") is Decision.ASK
    with pytest.raises(PermissionError):
        registry.run("delete_note", id=1)


def test_duplicate_registration_rejected():
    registry = make_registry()
    with pytest.raises(ValueError):
        registry.register(ToolSpec("search_notes", "dup"))
