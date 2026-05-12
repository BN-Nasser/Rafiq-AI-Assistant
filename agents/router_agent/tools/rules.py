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
    """
    Applies minimal deterministic rules to bypass the LLM only when absolutely necessary.
    Most routing decisions should fall through (return None) to let the LLM decide.
    """
    user_input = inp.user_input.lower()
    word_count = inp.word_count
    
    # RULE 0: Empty or Too Short (Fast-path to chat)
    if not user_input.strip() or word_count < 1:
        return RouteDecision(
            block="chat",
            intent_detail="menu",
            confidence=1.0,
            skip_llm=True,
            reason="empty_input"
        )
    
    # RULE 1: File Session Continuation
    # If the user is actively working inside a file session, keep them there.
    if state.get("active_file_session") and state.get("file_session_step") != "done":
        return RouteDecision(
            block="file_intelligence",
            intent_detail=state.get("file_session_step", "menu"),
            confidence=1.0,
            skip_llm=True,
            reason="session_continuation"
        )

    # RULE 2: Files Attached Fallback
    # If files are attached but input is very short/empty, force file intelligence menu.
    # Otherwise, let the LLM decide the specific file intent.
    if inp.has_files:
        if word_count < 4 or not user_input.strip():
            return RouteDecision(
                block="file_intelligence",
                intent_detail="menu",
                confidence=1.0,
                skip_llm=True,
                reason="file_menu_fallback"
            )

    # Everything else falls through to the LLM.
    # The LLM is responsible for understanding language (English, Arabic, etc.)
    # and inferring the correct block and intent.
    return None
