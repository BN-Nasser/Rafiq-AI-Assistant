import logging
from agents.router_agent.tools import adapter, rules
from agents.router_agent import agent as llm_router
# Valid block names for routing validation
VALID_BLOCKS = {
    "chat", "daily_briefing", "topic_report", "deep_report",
    "file_intelligence", "email", "meeting", "computer_use",
    "code_execution", "github", "dynamic", "task_execution",
    "task_approve", "task_edit",
}
from utils.capabilities import get_system_capabilities

logger = logging.getLogger(__name__)

def run(state: dict) -> dict:
    # 0. Get System Capabilities
    caps = get_system_capabilities()
    state["capabilities"] = caps # Inject into state for entire pipeline visibility

    # 1. Normalize Input
    standard = adapter.normalize_input(state, state)
    text_l = standard.user_input.lower().strip()

    # 2) Hybrid routing:
    # - First pass: deterministic rules for obvious intents (fast + reliable)
    # - Second pass: LLM routing for ambiguous requests
    from agents.router_agent.tools.rules import RouteDecision
    rule_decision = rules.apply_rules(standard, state)
    if rule_decision:
        decision = RouteDecision(
            block=rule_decision.block,
            intent_detail=rule_decision.intent_detail,
            confidence=rule_decision.confidence,
            skip_llm=True,
            reason=rule_decision.reason,
        )
        source = "rules"
        reasoning = f"Deterministic rule matched: {rule_decision.reason}"
    else:
        llm_res = llm_router.route(standard.user_input, standard.has_files)
        decision = RouteDecision(
            block=llm_res.get("block", "chat"),
            intent_detail=llm_res.get("intent_detail", "null"),
            confidence=llm_res.get("confidence", 0.5),
            skip_llm=False,
            reason=llm_res.get("reason", "llm_decision"),
        )
        source = "llm"
        reasoning = llm_res.get("reasoning", llm_res.get("reason", "LLM analysis"))
    
    # 3. Deterministic Overrides (minimal, for correctness)
    # Force computer_use for explicit local-device requests.
    local_device_markers = [
        "on my device", "on my computer", "from my pc", "from my laptop",
        "على جهازي", "من جهازي", "من الكمبيوتر", "في الجهاز", "من اللابتوب"
    ]
    local_file_verbs = [
        "find", "search", "show", "open", "list", "get",
        "هات", "جيب", "ابحث", "دور", "افتح", "اعرض", "طلع"
    ]
    local_file_nouns = [
        "file", "files", "folder", "image", "photo", "photos", "picture", "partition", "disk",
        "ملف", "ملفات", "فولدر", "مجلد", "صورة", "صور", "بارتشن", "قرص", "هارد", "داتا"
    ]
    if any(m in text_l for m in local_device_markers) or (
        any(v in text_l for v in local_file_verbs) and any(n in text_l for n in local_file_nouns)
    ):
        decision.block = "computer_use"
        decision.intent_detail = "null"
        decision.confidence = 1.0
        decision.reason = "Explicit local device/file operation request"
        source = "override"

    # Follow-up attachment actions (e.g. "send it here", "ابعته هنا")
    # Keep flow in computer_use if we likely refer to a previously found local file.
    follow_up_send_markers = [
        "send it", "send it here", "send here", "send the first", "first one",
        "ابعته", "ابعتها", "ارسلها", "ارسلها هنا", "هنا", "الصورة الاولى", "الصوره الاولى", "نعم الاولى"
    ]
    mem_ctx = (state.get("memory_context") or "").lower()
    if any(m in text_l for m in follow_up_send_markers) and ("/media/" in mem_ctx or "/home/" in mem_ctx or ".png" in mem_ctx or ".jpg" in mem_ctx):
        decision.block = "computer_use"
        decision.intent_detail = "send_last_attachment"
        decision.confidence = 1.0
        decision.reason = "Follow-up action to send previously found local file"
        source = "override"

    # Session continuation: keep file-intel multi-step flows consistent.
    if state.get("active_file_session") and state.get("file_session_step") != "done":
        decision.block = "file_intelligence"
        decision.intent_detail = state.get("file_session_step", "menu")
        decision.confidence = 1.0
        decision.reason = "session_continuation"
        source = "override"
    
    # Task flow overrides (PART 7)
    approval_words = ["نعم", "yes", "✅", "موافق", "اوكي", "ok", "تمام", "ابدأ", "نفذ", "proceed", "confirm"]
    if state.get("pending_task_plan"):
        ui_lower = standard.user_input.lower().strip()
        if any(w in ui_lower for w in approval_words):
            decision.block = "task_approve"
            decision.confidence = 1.0
            decision.reason = "Pending task approval detected"
            source = "override"
        elif len(standard.user_input) > 20: # Heuristic for edit
            decision.block = "task_edit"
            decision.confidence = 1.0
            decision.reason = "Pending task edit detected"
            source = "override"

    # Support for CLI-style commands in chat (e.g. ./task list)
    if standard.user_input.strip().startswith(("./task", "task ")):
        decision.block = "task_execution"
        decision.confidence = 1.0
        decision.reason = "CLI-style task command detected in chat"
        source = "override"

    # If files are attached, we almost certainly want file_intelligence
    # unless the user explicitly asked for a web search/deep report.
    web_keywords = ["search", "research", "find", "news", "بحث", "استقصاء", "أخبار"]
    has_web_intent = any(k in standard.user_input.lower() for k in web_keywords)
    
    if standard.has_files and decision.block in ["deep_report", "chat", "code_execution"] and not has_web_intent:
        decision.block = "file_intelligence"
        text_for_file = standard.user_input.lower()
        decision.intent_detail = "eda" if "eda" in text_for_file else "menu"
        decision.confidence = 1.0
        decision.reason = "File present - forcing file intelligence block over " + decision.block
        source = "override"

    if decision.block not in VALID_BLOCKS:
        logger.warning(f"Invalid block detected: {decision.block}. Falling back to deep_report for web search.")
        decision.block = "deep_report"
        decision.reason = f"Invalid block '{decision.block}' - professional fallback to web search"
        reasoning = "Safety fallback - using web search for best coverage"
    
    # 4. Validation & Professional Fallback
    log_message = (
        f"✓ Router Decision | Block: {decision.block} | Intent: {decision.intent_detail} | "
        f"Confidence: {decision.confidence:.2f} | Source: {source}"
    )
    if reasoning:
        log_message += f" | Reasoning: {reasoning}"
    
    logger.info(log_message)
    
    # 5. Intent Overrides & Extractions
    intent = decision.block
    if decision.block == "daily_briefing":
        intent = "briefing"
    
    # Topic Report Detection & Extraction
    topic_report_keywords = ["تقرير عن", "اعمل تقرير عن", "ابحث وعمل تقرير عن", "عايز تقرير عن موضوع",
                             "report about", "topic report", "research report on"]
    # Exclusion phrases
    briefing_keywords = ["التقرير اليومي", "تقرير الصباح", "morning report"]
    
    is_briefing = any(k in standard.user_input.lower() for k in briefing_keywords)
    if any(k in standard.user_input.lower() for k in topic_report_keywords) and not is_briefing:
        decision.block = "topic_report"
        intent = "topic_report"
        decision.reason = "Topic report requested"

    # 6. Capability Validation
    if decision.block == "daily_briefing" and not (caps.get("notion") or caps.get("calendar")):
        decision.block = "chat"
        decision.reason = "Daily briefing requested but Notion/Calendar not connected. Redirecting to chat for onboarding."
        reasoning = "System integrations missing for briefing."
    
    if decision.block == "task_execution" and not caps.get("notion"):
        # We can still run tasks without notion, but notify? 
        # Actually, let's allow it as it uses local files too.
        pass

    # Step: Extraction for topic_report
    scout_topics = []
    scout_max_articles = 10
    
    if intent == "topic_report":
        try:
            llm = llm_router.get_model_router().get_llm_for_task("router")
            extract_prompt = f"""
            Extract from this user message:
            1. topics: list of research topics (Arabic or English)
            2. max_articles: number of articles requested (default 10)

            User message: {standard.user_input}

            Return JSON only:
            {{"topics": ["topic1", "topic2"], "max_articles": 10}}
            """
            raw_extract = llm.invoke(extract_prompt).content
            data = llm_router.parse_json_response(raw_extract)
            scout_topics = data.get("topics", [standard.user_input])
            scout_max_articles = data.get("max_articles", 10)
        except Exception as e:
            logger.warning(f"Topic extraction failed: {e}")
            scout_topics = [standard.user_input]
            scout_max_articles = 10

    # 7. Feature-level hinting (helps downstream agents pick the right sub-feature quickly)
    selected_feature = "default"
    if decision.block == "file_intelligence":
        selected_feature = decision.intent_detail if decision.intent_detail not in ("", "null") else "menu"
    elif decision.block == "computer_use":
        if any(k in text_l for k in ["partition", "بارتشن", "disk", "قرص", "image", "photo", "صورة"]):
            selected_feature = "shell_only"
        else:
            selected_feature = "planner"
    elif decision.block == "email":
        selected_feature = "inbox_ops"
    elif decision.block == "daily_briefing":
        selected_feature = "orchestrated_briefing"
    elif decision.block == "chat":
        selected_feature = "qa"

    # 8. Update state with routing decision
    return {
        "selected_block": decision.block,
        "selected_feature": selected_feature,
        "intent": intent,
        "intent_detail": decision.intent_detail,
        "channel": standard.channel,
        "sender_id": standard.sender_id,
        "route_confidence": decision.confidence,
        "route_source": source,
        "route_reasoning": reasoning,
        "scout_topics": scout_topics,
        "scout_max_articles": scout_max_articles,
        "current_step": "router",
        "active_agents": ["Router"]
    }
