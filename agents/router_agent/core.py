"""agents/router_agent/core.py - decides which block (agent) handles a message.

Order of decisions inside run():
    1. adapter.normalize_input   - raw state -> StandardInput (language detected).
    2. _decide                   - fast keyword rules first, LLM router if no rule matched.
    3. _apply_overrides          - hard rules for ongoing sessions (open file session,
                                   pending task plan, "task ..." commands, uploaded files).
    4. _validate_capabilities    - placeholder today: returns the decision unchanged.
    5. VALID_BLOCKS check        - an unknown block falls back to "deep_report".
Returns the state fields the graph needs: selected_block, selected_feature, intent,
route_confidence, route_source, scout topics, and so on.
"""
import logging
from agents.router_agent.tools import adapter, rules
from agents.router_agent import agent as llm_router
from agents.router_agent.tools.rules import RouteDecision
from utils.capabilities import get_system_capabilities

VALID_BLOCKS = {
    "chat", "daily_briefing", "topic_report", "deep_report",
    "file_intelligence", "email", "meeting", "computer_use",
    "code_execution", "github", "task_execution", "task_approve", "task_edit",
    "spotify", "wallet", "swe_runner", "mcp", "gamification", "presentation",
}

logger = logging.getLogger(__name__)


def run(state: dict) -> dict:
    """Route one request: return the router fields to merge into the graph state."""
    caps = get_system_capabilities()
    state["capabilities"] = caps

    standard = adapter.normalize_input(state, state)

    decision, source, reasoning = _decide(standard, state)
    decision, source = _apply_overrides(decision, standard, state, source)
    decision, reasoning = _validate_capabilities(decision, caps, reasoning)

    if decision.block not in VALID_BLOCKS:
        logger.warning("Invalid block %s — fallback to deep_report", decision.block)
        decision.block = "deep_report"
        source = "fallback"
        reasoning = "safety fallback"

    scout_topics, scout_max_articles = _extract_topics(decision, standard)
    selected_feature = _resolve_feature(decision, standard.user_input.lower())

    logger.info(
        "Router | block=%s feature=%s confidence=%.2f source=%s",
        decision.block, selected_feature, decision.confidence, source,
    )

    intent = "briefing" if decision.block == "daily_briefing" else decision.block

    return {
        "selected_block":    decision.block,
        "selected_feature":  selected_feature,
        "intent":            intent,
        "intent_detail":     decision.intent_detail,
        "channel":           standard.channel,
        "sender_id":         standard.sender_id,
        "route_confidence":  decision.confidence,
        "route_source":      source,
        "route_reasoning":   reasoning,
        "scout_topics":      scout_topics,
        "scout_max_articles": scout_max_articles,
        "current_step":      "router",
        "active_agents":     ["Router"],
    }


def _decide(standard, state) -> tuple[RouteDecision, str, str]:
    """Try keyword rules first; if none match, ask the LLM router. Returns (decision, source, reasoning)."""
    rule_result = rules.apply_rules(standard, state)
    if rule_result:
        return rule_result, "rules", f"rule:{rule_result.reason}"

    llm_res = llm_router.route(standard.user_input, standard.has_files)
    decision = RouteDecision(
        block=llm_res.get("block", "chat"),
        intent_detail=llm_res.get("intent_detail", "null"),
        confidence=llm_res.get("confidence", 0.5),
        skip_llm=False,
        reason=llm_res.get("reason", "llm"),
    )
    return decision, "llm", llm_res.get("reasoning", "llm analysis")


def _apply_overrides(decision, standard, state, source) -> tuple[RouteDecision, str]:
    """Force a block when the session context demands it (file session, task approval, task command, files)."""
    text_l = standard.user_input.lower()

    if state.get("active_file_session") and state.get("file_session_step") != "done":
        decision.block = "file_intelligence"
        decision.intent_detail = state.get("file_session_step", "menu")
        decision.confidence = 1.0
        return decision, "override"

    if state.get("pending_task_plan"):
        approval_signals = ["yes", "ok", "confirm", "proceed"]
        if any(w in text_l for w in approval_signals) or len(standard.user_input) <= 15:
            decision.block = "task_approve"
        else:
            decision.block = "task_edit"
        decision.confidence = 1.0
        return decision, "override"

    if standard.user_input.strip().startswith(("./task", "task ", "/task ")):
        decision.block = "task_execution"
        decision.confidence = 1.0
        return decision, "override"

    if standard.has_files and decision.block in ("chat", "deep_report", "code_execution"):
        web_signals = ["search", "research", "news", "find"]
        if not any(w in text_l for w in web_signals):
            decision.block = "file_intelligence"
            decision.intent_detail = "eda" if "eda" in text_l else "menu"
            decision.confidence = 1.0
            return decision, "override"

    return decision, source


# Blocks that need a configured integration to work at all.
_BLOCK_REQUIREMENTS = {
    "email": ("gmail", "Gmail is not connected"),
    "github": ("github", "GitHub is not connected"),
}


def _validate_capabilities(decision, caps, reasoning) -> tuple[RouteDecision, str]:
    """Reject blocks the machine cannot run: fall back to chat with an explanation."""
    req = _BLOCK_REQUIREMENTS.get(decision.block)
    if req:
        cap_key, reason = req
        if not caps.get(cap_key):
            logger.info("Router | block %s rejected: %s", decision.block, reason)
            decision.block = "chat"
            decision.confidence = min(decision.confidence, 0.5)
            reasoning = f"{reason}; falling back to chat"
    return decision, reasoning


def _extract_topics(decision, standard) -> tuple[list, int]:
    """For report blocks, ask the LLM for (topics, max_articles); otherwise ([], 10)."""
    if decision.block not in ("topic_report", "deep_report"):
        return [], 10
    try:
        llm = llm_router.get_model_router().get_llm_for_task("router")
        prompt = (
            f"Extract from this message:\n"
            f"1. topics: list of research topics\n"
            f"2. max_articles: number requested (default 10)\n\n"
            f"Message: {standard.user_input}\n\n"
            f'Return ONLY JSON: {{"topics": [...], "max_articles": 10}}'
        )
        raw = llm.invoke(prompt).content
        data = llm_router.parse_json_response(raw)
        return data.get("topics", [standard.user_input]), int(data.get("max_articles", 10))
    except Exception as e:
        logger.warning("Topic extraction failed: %s", e)
        return [standard.user_input], 10


def _resolve_feature(decision, text_l: str) -> str:
    """Pick the sub-feature name for the chosen block (for example "eda", "inbox_ops", "qa")."""
    if decision.block == "file_intelligence":
        return decision.intent_detail if decision.intent_detail not in ("", "null") else "menu"
    if decision.block == "computer_use":
        return "shell_only" if any(k in text_l for k in ["partition", "disk"]) else "planner"
    if decision.block == "email":
        return "inbox_ops"
    if decision.block == "daily_briefing":
        return "orchestrated_briefing"
    if decision.block == "chat":
        return "qa"
    return "default"
