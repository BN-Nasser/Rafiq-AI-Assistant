"""Offline tests for router capability gating (_validate_capabilities)."""
from agents.router_agent.core import _validate_capabilities
from agents.router_agent.tools.rules import RouteDecision


def _dec(block, confidence=0.9):
    return RouteDecision(block=block, intent_detail="", confidence=confidence, skip_llm=False, reason="")


def test_email_blocked_without_gmail():
    decision, reasoning = _validate_capabilities(_dec("email"), {"gmail": False}, "")
    assert decision.block == "chat"
    assert decision.confidence <= 0.5
    assert "Gmail" in reasoning


def test_email_allowed_with_gmail():
    decision, reasoning = _validate_capabilities(_dec("email"), {"gmail": True}, "")
    assert decision.block == "email"
    assert reasoning == ""


def test_github_blocked_without_token():
    decision, reasoning = _validate_capabilities(_dec("github"), {"github": False}, "")
    assert decision.block == "chat"
    assert "GitHub" in reasoning


def test_unrelated_block_untouched_without_caps():
    decision, reasoning = _validate_capabilities(_dec("chat"), {}, "")
    assert decision.block == "chat"
    assert reasoning == ""

    decision, reasoning = _validate_capabilities(_dec("deep_report"), {"gmail": False}, "")
    assert decision.block == "deep_report"
