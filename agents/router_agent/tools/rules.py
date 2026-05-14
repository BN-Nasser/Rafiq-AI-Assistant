from dataclasses import dataclass
from typing import Optional


@dataclass
class RouteDecision:
    block: str
    intent_detail: str
    confidence: float
    skip_llm: bool
    reason: str


def apply_rules(inp, state: dict) -> Optional[RouteDecision]:
    if not inp.user_input.strip() or inp.word_count < 1:
        return RouteDecision("chat", "null", 1.0, True, "empty_input")

    if state.get("active_file_session") and state.get("file_session_step") != "done":
        return RouteDecision(
            "file_intelligence",
            state.get("file_session_step", "menu"),
            1.0, True, "session_continuation",
        )

    if inp.has_files and inp.word_count < 4:
        return RouteDecision("file_intelligence", "menu", 1.0, True, "file_no_text")

    return None
