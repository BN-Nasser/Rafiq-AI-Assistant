"""Rafiq core layer: approvals, tools, observability, retry, scheduler,
health. Pure, dependency-free building blocks shared by agents, API and
channels. See docs/ARCHITECTURE.md."""
from core.approvals import ApprovalPolicy, Decision, Risk, classify
from core.health import aggregate
from core.retry import CircuitBreaker, retry_call
from core.tools import ToolRegistry, ToolSpec

__all__ = [
    "ApprovalPolicy", "Decision", "Risk", "classify",
    "aggregate", "CircuitBreaker", "retry_call",
    "ToolRegistry", "ToolSpec",
]
