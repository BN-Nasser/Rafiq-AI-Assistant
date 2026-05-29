"""
utils/diagnostics.py — Request Tracing & Diagnostics Engine
Inspired by OpenClaw's subsystem-logger pattern.
Provides unified performance tracking for every pipeline request.
"""

import time
import logging
from typing import Optional
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class StepRecord:
    name: str
    start: float
    end: float = 0.0
    type: str = ""        # "llm", "tool", "memory", "routing", "search"
    tokens_in: int = 0
    tokens_out: int = 0
    metadata: dict = field(default_factory=dict)

    @property
    def duration_ms(self) -> float:
        return (self.end - self.start) * 1000 if self.end else 0


class RequestTracer:
    """
    Tracks the performance of a single pipeline request.
    Drop-in: create at start, call step() at each phase, report() at end.

    Usage:
        tracer = RequestTracer("req-123")
        tracer.start_step("router", type="llm")
        # ... do work ...
        tracer.end_step("router")
        tracer.start_step("memory_recall", type="memory")
        tracer.end_step("memory_recall")
        report = tracer.report()
    """

    def __init__(self, request_id: str = ""):
        self.request_id = request_id or f"req-{int(time.time()*1000)}"
        self.start_time = time.time()
        self._steps: dict[str, StepRecord] = {}
        self._order: list[str] = []

    def start_step(self, name: str, type: str = "", **metadata):
        """Mark the start of a pipeline step."""
        record = StepRecord(name=name, start=time.time(), type=type, metadata=metadata)
        self._steps[name] = record
        if name not in self._order:
            self._order.append(name)

    def end_step(self, name: str, tokens_in: int = 0, tokens_out: int = 0, **extra_meta):
        """Mark the end of a pipeline step."""
        if name in self._steps:
            self._steps[name].end = time.time()
            self._steps[name].tokens_in = tokens_in
            self._steps[name].tokens_out = tokens_out
            self._steps[name].metadata.update(extra_meta)

    def report(self) -> dict:
        """Generate a performance report for this request."""
        total_ms = (time.time() - self.start_time) * 1000
        steps = []
        total_tokens = 0
        llm_calls = 0

        for name in self._order:
            record = self._steps[name]
            step_data = {
                "name": record.name,
                "type": record.type,
                "duration_ms": round(record.duration_ms, 1),
                "tokens_in": record.tokens_in,
                "tokens_out": record.tokens_out,
            }
            if record.metadata:
                step_data["metadata"] = record.metadata
            steps.append(step_data)
            total_tokens += record.tokens_in + record.tokens_out
            if record.type == "llm":
                llm_calls += 1

        report = {
            "request_id": self.request_id,
            "total_ms": round(total_ms, 1),
            "total_tokens": total_tokens,
            "llm_calls": llm_calls,
            "steps": steps,
        }

        # Log summary
        logger.info(
            f"[Diagnostics] {self.request_id}: {total_ms:.0f}ms total, "
            f"{llm_calls} LLM calls, {total_tokens} tokens, "
            f"{len(steps)} steps"
        )

        return report

    def inject_into_state(self, state: dict):
        """Inject the report into the pipeline state for downstream use."""
        state["_diagnostics"] = self.report()


# ── Context Budget ──────────────────────────────────────────────────────────

CONTEXT_BUDGET = {
    "system_prompt": 800,     # tokens — fixed part
    "memory": 600,            # tokens — max
    "skills": 300,            # tokens — max
    "search_results": 500,    # tokens — max
    "conversation": 1500,     # tokens — max
    "user_message": None,     # unlimited — never truncated
}

CHARS_PER_TOKEN = 4  # rough estimate


def enforce_budget(component: str, text: str) -> str:
    """
    Enforce a token budget on a context component.
    Truncates text if it exceeds the allocated budget.
    Returns the (possibly truncated) text.
    """
    budget = CONTEXT_BUDGET.get(component)
    if budget is None:
        return text  # No budget for this component

    max_chars = budget * CHARS_PER_TOKEN
    if len(text) <= max_chars:
        return text

    truncated = text[:max_chars]
    # Try to truncate at a word boundary
    last_space = truncated.rfind(" ")
    if last_space > max_chars * 0.8:
        truncated = truncated[:last_space]

    logger.debug(
        f"[Budget] '{component}' truncated: {len(text)} → {len(truncated)} chars "
        f"(budget: {budget} tokens)"
    )
    return truncated + f"\n[... truncated to {budget} token budget]"


def get_budget_report(components: dict[str, str]) -> dict:
    """
    Check all components against their budgets.
    Returns a dict of component -> {chars, est_tokens, budget, over}.
    """
    report = {}
    for name, text in components.items():
        budget = CONTEXT_BUDGET.get(name)
        est_tokens = len(text) // CHARS_PER_TOKEN if text else 0
        report[name] = {
            "chars": len(text) if text else 0,
            "est_tokens": est_tokens,
            "budget": budget,
            "over": est_tokens > budget if budget else False,
        }
    return report
