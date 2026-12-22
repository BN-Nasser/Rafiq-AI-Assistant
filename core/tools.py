"""Tool registry: every tool declares what it does, its risk, and its
input schema, so the agent (and the approval layer) can reason about
capabilities instead of guessing from function names."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from core.approvals import ApprovalPolicy, Decision, Risk


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    risk: Risk = Risk.WRITE
    parameters: dict[str, Any] = field(default_factory=dict)  # JSON-schema-ish
    handler: Callable[..., Any] | None = None

    def schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "risk": self.risk.value,
            "parameters": self.parameters or {"type": "object", "properties": {}},
        }


class ToolRegistry:
    def __init__(self, policy: ApprovalPolicy | None = None):
        self._tools: dict[str, ToolSpec] = {}
        self.policy = policy or ApprovalPolicy()

    def register(self, spec: ToolSpec) -> ToolSpec:
        if spec.name in self._tools:
            raise ValueError(f"duplicate tool: {spec.name}")
        self._tools[spec.name] = spec
        return spec

    def get(self, name: str) -> ToolSpec:
        return self._tools[name]

    def names(self) -> list[str]:
        return sorted(self._tools)

    def schemas(self) -> list[dict[str, Any]]:
        return [self._tools[n].schema() for n in self.names()]

    def decision_for(self, name: str) -> Decision:
        spec = self.get(name)
        return self.policy.decide(spec.name, declared=spec.risk)

    def run(self, name: str, *, approved: bool = False, **kwargs: Any) -> Any:
        """Run a tool only if policy allows; ASK/DENY raise PermissionError
        so callers surface an approval prompt instead of executing."""
        spec = self.get(name)
        decision = self.decision_for(name)
        if decision is not Decision.ALLOW and not approved:
            raise PermissionError(
                f"tool {name!r} needs approval (risk={spec.risk.value})")
        if spec.handler is None:
            raise RuntimeError(f"tool {name!r} has no handler")
        return spec.handler(**kwargs)
