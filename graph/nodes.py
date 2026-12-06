"""
graph/nodes.py — All pipeline node wrapper functions.
Each node lazily imports its agent, runs it, and returns updated state.
"""
import asyncio
import logging
import os
import re
from graph.state import GraphState

logger = logging.getLogger(__name__)


def _is_group_contact(state) -> bool:
    """True for a reply-ON group contact (not the owner). They get a clean context:
    no owner memory, skills, profile settings or shared chat buffer, and chat only."""
    return bool((state or {}).get("group_persona"))


# ── Utility: Arabic text normalization ────────────────────────────────────────

def _normalize_arabic(text: str) -> str:
    """Normalize common Arabic character variants for reliable matching."""
    text = re.sub(r'[إأآا]', 'ا', text)
    text = text.replace('ة', 'ه')
    text = text.replace('ى', 'ي')
    text = re.sub(r'[\u064B-\u065F\u0670]', '', text)  
    return text


# ── Phase 1: Startup & Memory Context Nodes ───────────────────────────────────

async def memory_recall_node(state: GraphState):
    if _is_group_contact(state):
        return {"memory_context": "", "memory_results": [], "current_action": "Clean context for a group contact."}
    state["current_step"] = "memory_recall"
    state["current_action"] = "Recalling context and checking memory..."
    from agents.memory_agent.agent import memory_recall_node as _run
    res = await _run(state)
    return {**res, "current_action": "Memory context loaded."}


async def skill_retrieval_node(state: GraphState):
    if _is_group_contact(state):
        return state
    from agents.skill_agent.skill_manager import skill_manager
    task = state.get("user_input", "")
    skills = skill_manager.find_relevant_skills(task)
    if skills:
        context = "\n\n## Relevant Skills from Past Tasks:\n"
        for s in skills:
            context += s["content"][:500] + "\n---\n"
        state["context"] = state.get("context", "") + context
    return state


# ── Phase 2: Intent Analysis & Routing Nodes ──────────────────────────────────

async def router_agent_node(state: GraphState):
    if _is_group_contact(state):
        # A group contact can only chat: no email, files, code, computer or other owner tools
        return {"selected_block": "chat", "intent": "chat", "intent_detail": "chat",
                "current_action": "Group contact: chat only."}
    state["current_step"] = "router"
    state["current_action"] = "Determining the optimal path..."

    # ── Fast-route for voice calls: skip the LLM router for simple conversation ──
    if state.get("is_voice_call"):
        text_lower = (state.get("user_input") or "").lower()
        complex_triggers = [
            "ابحث", "سيرش", "ايميل", "البريد", "برمج", "كود", "سكاوت",
            "scout", "search", "email", "code", "run", "execute",
            "computer", "الكمبيوتر", "موسيقى", "spotify", "github",
            "مهمة", "task", "report", "تقرير", "briefing",
        ]
        if not any(t in text_lower for t in complex_triggers):
            logger.info("[Router] Fast-routing voice call directly to Chat node (skipped LLM router).")
            return {
                "selected_block": "chat",
                "intent": "chat",
                "intent_detail": "chat",
                "current_action": "Fast-routed voice → Chat.",
            }

    from agents.router_agent.core import run as _run
    res = await asyncio.to_thread(_run, state)
    block = res.get("selected_block", "chat")
    action = f"Selected path: {block.replace('_', ' ').title()}"
    return {**res, "current_action": action}


async def needs_search_router_node(state: GraphState):
    """Decides if the user's query requires a real-time web search.
    Uses LLM judgment — no hardcoded keyword lists."""
    state["current_step"] = "needs_search_router"
    state["current_action"] = "Checking if real-time web search is required..."
    user_input = state.get("user_input", "")

    text_l = user_input.strip()

    # Fetch recent conversation context for follow-up questions (e.g. "what about yesterday?")
    history_ctx = ""
    try:
        from agents.memory_agent.agent import get_memory_manager
        manager = None if _is_group_contact(state) else get_memory_manager()
        if manager:
            buffer = manager.get_conversation_buffer()
            if buffer:
                # Get last 4 turns for context
                recent = buffer[-4:]
                history_ctx = "Recent Conversation Context:\n" + "\n".join(recent) + "\n\n"
    except Exception:
        pass

    # Let the LLM decide whether the query requires live information.
    from utils.llm import chat
    prompt = (
        f"You are a routing assistant. Does the user's latest message require searching the internet "
        f"for up-to-date facts, news, sports scores, or real-world events?\n\n"
        f"If the user is asking a follow-up question (e.g. 'what about yesterday?', 'are you sure?') "
        f"about a topic in the context that requires external facts, reply YES.\n\n"
        f"{history_ctx}"
        f"User message: \"{user_input}\"\n\n"
        f"Reply with ONLY one word: YES or NO."
    )
    res = await asyncio.to_thread(chat, prompt, system="Analyst", agent_name="SearchDecider")
    needs = "YES" in str(res or "").upper()
    state["needs_search"] = needs
    state["auto_searched"] = needs
    action = "Live search enabled" if needs else "Responding from knowledge base"
    return {**state, "current_action": action}


# ── Phase 3: Core Chat & Search Processing Nodes ──────────────────────────────

async def web_search_node(state: GraphState):
    state["current_step"] = "web_search"
    state["current_action"] = "Searching open sources..."
    from agents.tools.web_search import WebSearch
    
    query = state.get("scout_field") or state.get("user_input", "")
    from utils.tool_registry import registry_enabled, get_default_registry
    search_error = None
    if registry_enabled():
        # Optional path (RAFIQ_TOOL_REGISTRY=1): timed, traced, never raises.
        res = await get_default_registry().acall("web_search", query=query, max_results=5)
        raw_results = res.data if res.ok else []
        search_error = None if res.ok else res.error
    else:
        search_tool = WebSearch()
        raw_results = search_tool.search(query, max_results=5)
    
    context = ""
    if search_error:
        context = "Search failed. Answer without live results."
    elif raw_results:
        for i, res in enumerate(raw_results):
            context += f"{i+1}. {res.get('title', 'Untitled')}\\nURL: {res.get('url', '')}\\nContent: {res.get('content', '')}\\n\\n"
    else:
        context = "No results found."

    return {
        "search_results": raw_results,
        "search_context": context,
        "current_action": "Search failed." if search_error else "Search completed."
    }


async def chat_node(state: GraphState):
    state["current_step"] = "chat_block"
    state["current_action"] = "Formulating response..."
    from agents.memory_agent.tools.user_profile import UserProfile
    from services.mcp.server import mcp_server
    from utils.llm import chat_with_messages, log
    import datetime, re as _re, json

    user_input = state.get("user_input", "")
    memory_ctx = "" if _is_group_contact(state) else state.get("memory_context", "")
    intent = state.get("intent", "chat")
    intent_detail = state.get("intent_detail", "")
    
    import asyncio
    from utils.llm import chat
    from utils.diagnostics import RequestTracer, enforce_budget

    # ── Start diagnostics tracer ──
    tracer = RequestTracer(state.get("session_id", ""))
    tracer.start_step("chat_node", type="llm")

    # ── Enforce Context Budget ──
    memory_ctx = enforce_budget("memory", memory_ctx)
    
    # ── Derive greeting flag from Router decision ──
    is_greeting = intent_detail == "greeting" or intent == "greeting"

    # ── Search Decision (use Router's intent_detail — NO extra LLM call) ──
    search_res = state.get("search_results", [])
    if not search_res and intent_detail in ("web_search",) or state.get("auto_searched"):
        state["current_action"] = "Searching open sources..."
        from agents.tools.web_search import WebSearch
        if not hasattr(chat_node, "_web_search"):
            chat_node._web_search = WebSearch()
        search_res = await asyncio.to_thread(chat_node._web_search.search, user_input, max_results=5)
        state["search_results"] = search_res

    ctx = "\n".join(f"- {r.get('title')}: {r.get('content')}" for r in search_res) if search_res else ""
    current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # ── Load profile (singleton — loaded once, cached) ──
    if not hasattr(chat_node, "_profile_mgr"):
        chat_node._profile_mgr = UserProfile()
    profile_mgr = chat_node._profile_mgr
    profile = profile_mgr.load()
    nickname = profile.get("nickname") or ""
    nickname_asked = profile.get("nickname_asked", False)
    personality_id = profile.get("personality") or "friendly"

    # Group contact (reply-ON group): its own personality and name; never read or change the owner's profile settings
    group_persona = state.get("group_persona")
    if group_persona:
        nickname = ""
        nickname_asked = True
        personality_id = group_persona.get("personality") or personality_id

    # ── Pre-process: detect nickname/personality changes ──
    text_lower = user_input.lower().strip()
    profile_changed = False

    nickname_patterns = [
        r'(?:call me|nickname is|my nickname is|prefer to be called|اسمي|نادني|ناديني|لقبي|كلمني بـ|كلمني ب)\s+'
        r'([A-Za-z\u0600-\u06FF][A-Za-z\u0600-\u06FF\s]{0,20})',
    ]
    for pat in ([] if group_persona else nickname_patterns):
        m = _re.search(pat, user_input, _re.IGNORECASE | _re.UNICODE)
        if m:
            new_nick = m.group(1).strip().rstrip('?.!،')
            if new_nick and len(new_nick) > 1:
                nickname = new_nick
                profile["nickname"] = nickname
                profile["nickname_asked"] = True
                profile_changed = True
                break

    personality_map = {
        "احترافي": "professional", "رسمي": "professional", "professional": "professional",
        "ودود": "friendly", "friendly": "friendly", "ودي": "friendly",
        "عادي": "casual", "casual": "casual", "بسيط": "casual",
        "معلم": "mentor", "mentor": "mentor", "تعليمي": "mentor",
        "مختصر": "concise", "concise": "concise", "مباشر": "concise",
    }
    style_triggers = ["غير اسلوبك", "غير شخصيتك", "عايز اسلوب", "عايزك", "كلمني",
                      "change style", "change personality", "be more", "switch to"]
    if not group_persona and any(t in text_lower for t in style_triggers):
        for keyword, pid in personality_map.items():
            if keyword in text_lower:
                personality_id = pid
                profile["personality"] = pid
                profile_changed = True
                break

    if group_persona:
        pass
    elif _re.search(r'(?:صوت|تتكلمي|تتكلم|ردي|رد ب)\s*(?:بنت|انثي|أنثى|امرأة|بصوت انثوي|امراه|ست)', user_input, _re.IGNORECASE | _re.UNICODE):
        profile["preferred_voice"] = "edge_female"
        profile_changed = True
    elif _re.search(r'(?:صوت|تتكلم|رد ب)\s*(?:رجل|ذكر|ولد|بصوت ذكوري|راجل)', user_input, _re.IGNORECASE | _re.UNICODE):
        profile["preferred_voice"] = "edge_male"
        profile_changed = True

    if profile_changed:
        profile_mgr.save(profile)

    state["preferred_voice"] = profile.get("preferred_voice", "default")

    # ── PERSONALITIES & HELPER ──
    PERSONALITIES = {
        "professional": "Reply with a professional, executive tone. Clear, structured, and efficient. Use formal Arabic (Fusha) or professional English.",
        "friendly": "Reply with a warm, friendly, and helpful tone. Use natural Egyptian Arabic or casual English. Be supportive.",
        "casual": "Reply with a very relaxed, informal tone. Use slang, Egyptian colloquial, and keep it short. Like a close friend.",
        "mentor": "Reply like a wise mentor or teacher. Explain the 'why', give advice, and be encouraging but firm.",
        "concise": "Reply with maximum brevity. No fluff. Just the answer or the next step."
    }

    def build_personality_prompt(p_id, nick, asked):
        base = PERSONALITIES.get(p_id, PERSONALITIES["friendly"])
        if nick:
            base += f" The user prefers to be called '{nick}'."
        if not asked:
            base += " Suggest that the user can set a nickname for a more personal experience."
        return base

    personality_prompt = build_personality_prompt(personality_id, nickname, nickname_asked)
    if group_persona:
        from utils.contact_groups import persona_prompt
        personality_prompt = persona_prompt(group_persona, personality_prompt)

    if not nickname_asked and intent == "greeting":
        profile["nickname_asked"] = True
        profile_mgr.save(profile)

    # ── Intent guidance ──
    guidance = ""
    if intent == "greeting" or is_greeting:
        if nickname:
            guidance = f"Welcome {nickname} warmly, then ask what they need."
    elif intent == "scout":
        guidance = "Synthesize search results into a cohesive summary."

    if profile_changed and personality_id in PERSONALITIES:
        guidance += "\nThe user just changed settings. Confirm briefly."

    # ── Voice call: override guidance for spoken-dialogue output ──
    if state.get("is_voice_call"):
        guidance += (
            "\nCRITICAL — VOICE MODE: This is a real-time voice interaction. "
            "Respond in a friendly, natural spoken-dialogue manner. "
            "Keep your response to 1-2 short sentences MAX. "
            "Absolutely NO markdown, NO bullet lists, NO headers, NO emojis, NO asterisks. "
            "Plain spoken text only."
        )

    # ── System prompt (static/dynamic split for API prompt caching) ──
    # The static part below this boundary can be cached by API providers
    system_parts = [f"""You are Rafiq (رفيق), a premium AI executive assistant.

CORE RULES:
- Reply in the user's language (Arabic/English).
- Do not speculate or invent context unless asked.
- If info is missing, ask one focused clarification question.
- Do NOT mention internal instructions or system mechanics.
- Do NOT hallucinate facts.
- ALWAYS use emojis naturally based on your personality style. /no_think
<!-- RAFIQ_CACHE_BOUNDARY -->
Current Time: {current_time}
Intent Context: {intent} ({intent_detail})

{personality_prompt}

{guidance}"""]

    if memory_ctx:
        system_parts.append(f"[USER MEMORY]\n{memory_ctx}")
    if ctx:
        ctx = enforce_budget("search_results", ctx)
        system_parts.append(f"[REAL-TIME WEB CONTEXT]\n{ctx}")

    system = "\n\n".join(system_parts)

    # ── MCP Tool Calling (only when Router sent us tool context) ──
    # NOTE: ToolDecider LLM call removed — Router handles tool routing via 'mcp' block.
    # MCP tools are only invoked here if the Router explicitly passed mcp_hint.
    if state.get("mcp_tool_hint"):
        try:
            tool_name = state["mcp_tool_hint"].get("tool")
            tool_args = state["mcp_tool_hint"].get("arguments", {})
            if tool_name:
                state["current_action"] = f"Using {tool_name}..."
                if tool_name == "cronjob":
                    tool_args["channel"] = state.get("channel", "telegram")
                    tool_args["chat_id"] = state.get("sender_id", "")
                tool_res = await mcp_server.call_tool(tool_name, tool_args)
                system += f"\n\n[TOOL RESULT: {tool_name}]\n{json.dumps(tool_res, ensure_ascii=False)}"
                state["pipeline_log"].append({"agent": "ChatNode", "status": "tool_call", "action": f"Executed {tool_name}"})
        except Exception as e:
            log("ChatNode", f"MCP tool call failed: {e}", "WARNING")

    # ── Multi-turn history ──
    messages = [("system", system)]
    try:
        from agents.memory_agent.agent import get_memory_manager
        manager = get_memory_manager()
        if manager:
            for turn in manager.get_conversation_buffer():
                if turn.startswith("User:"):
                    messages.append(("user", turn[5:].strip()))
                elif turn.startswith("Rafiq:"):
                    messages.append(("assistant", turn[6:].strip()))
    except Exception:
        pass

    messages.append(("user", user_input))

    # Profile extract_and_update already handled above (nickname/personality detection)
    # No extra I/O needed — profile_changed triggers save() once above.

    # ── Voice call: cap token generation for speed ──
    llm_kwargs = {}
    if state.get("is_voice_call"):
        # Gemini uses max_output_tokens; OpenAI/others use max_tokens
        llm_kwargs["max_output_tokens"] = 120

    reply = await asyncio.to_thread(
        chat_with_messages, messages, agent_name="ChatBlock", stream_to_console=False, **llm_kwargs
    )
    state["chat_reply"] = reply

    # ── Diagnostics report ──
    tracer.end_step("chat_node")
    tracer.inject_into_state(state)

    return {**state, "current_action": "Response ready."}


# ── Phase 4: Specialized Feature Nodes / Integrations ─────────────────────────

async def briefing_node(state: GraphState):
    state["current_step"] = "briefing"
    state["current_action"] = "Compiling your personal daily briefing..."
    from agents.briefing_agent.agent import run as _run
    res = await _run(state)
    return {**res, "current_action": "Daily briefing ready."}


async def email_node(state: GraphState):
    state["current_step"] = "email"
    state["current_action"] = "Scanning inbox..."
    from agents.email_agent.agent import run as _run
    res = await _run(state)
    return {**res, "current_action": "Email processing complete."}


async def meeting_node(state: GraphState):
    state["current_step"] = "meeting"
    state["current_action"] = "Extracting meeting minutes..."
    from agents.meeting_agent.agent import run as _run
    res = await _run(state)
    export = res.get("meeting_export_paths", {})
    return {
        **res,
        "report_path_word": export.get("docx"),
        "report_path_pdf": export.get("pdf"),
        "current_action": "Meeting analysis complete.",
    }


async def file_node(state: GraphState):
    state["current_step"] = "file"
    state["current_action"] = "Analyzing file..."
    from agents.file_agent.agent import run as _run
    res = await _run(state)
    return {**res, "current_action": "File analysis complete."}


async def report_node(state: GraphState):
    import time
    from graph.agent_types.base import build_agent_event, RUNNING, DONE, ERROR, REPORT
    
    start_time = time.time()
    def emit(status, action, error=None):
        elapsed = time.time() - start_time
        event = build_agent_event(REPORT, status, action, elapsed, error)
        if not state.get("pipeline_log"): state["pipeline_log"] = []
        state["pipeline_log"].append(event)
        state["current_node"] = REPORT
        state["current_action"] = action

    try:
        emit(RUNNING, "Initializing Report formatting...")
        from agents.tools.report.report_tool import ReportTool

        if state.get("report_path_pdf") and state.get("report_data"):
            emit(RUNNING, "Consolidating existing report data...")
            emit(DONE, "Report prepared.")
            return {
                "current_step": "report",
                "active_agents": ["Report Agent"],
                "current_action": "Report prepared."
            }
            
        emit(RUNNING, "Finalizing report layout and formatting...")
        service = ReportTool()
        
        if not state.get("report_data") and not state.get("user_input"):
            emit(RUNNING, "Warning: Missing data for report.")
            emit(DONE, "Report prepared.")
            return {
                "chat_reply": "⚠️ I couldn't find enough information to generate a factual report. Please try a different topic.",
                "current_step": "report",
                "active_agents": ["Report Agent"],
                "current_action": "Report prepared."
            }
            
        result = {}
        if not state.get("report_data"):
            res = service.generate(state.get("user_input", ""))
            result = {
                "word": res.get("word", ""),
                "pdf": res.get("pdf", ""),
                "data": res.get("data", {}),
                "template": res.get("template", "")
            }
        else:
            result = {
                "word": state.get("report_path_word"),
                "pdf": state.get("report_path_pdf"),
                "data": state.get("report_data"),
                "template": state.get("report_template")
            }
        
        reply = "✅ **Report generated successfully!**\\n"
        if result.get("word"):
            reply += f"[⬇️ Download Word](/api/download/{state.get('session_id', 'latest')}/word)\\n"
        if result.get("pdf"):
            reply += f"[⬇️ Download PDF](/api/download/{state.get('session_id', 'latest')}/pdf)\\n"

        emit(DONE, "Report prepared.")
        return {
            "report_path_word": result.get("word", ""),
            "report_path_pdf": result.get("pdf", ""),
            "report_data": result.get("data", {}),
            "report_template": result.get("template", ""),
            "current_step": "report",
            "chat_reply": reply,
            "active_agents": ["Report Agent"],
            "current_action": "Report prepared."
        }
    except Exception as e:
        emit(ERROR, f"Error: {str(e)}", error=str(e))
        raise e


async def github_node(state: GraphState):
    from agents.github_agent.core import github_node as _run
    return await asyncio.to_thread(_run, state)


async def mcp_node(state: GraphState):
    from services.mcp.server import mcp_server
    from utils.llm import chat_with_messages, log
    import json
    
    state["current_step"] = "mcp"
    state["current_action"] = "Processing via MCP Gateway..."
    
    user_input = state.get("user_input", "")
    tools_list = await mcp_server.list_tools()
    
    # 1. Ask LLM to select a tool and arguments
    tools_desc = "\n".join([f"- {t['name']}: {t['description']}" for t in tools_list])
    system = (
        "You are the MCP Gateway for Rafiq. You have access to external tools via the Model Context Protocol.\n"
        "Your task is to select the correct tool based on the user's request and provide the arguments.\n\n"
        "IMPORTANT SAFETY RULE: You are STRICTLY FORBIDDEN from deleting repositories, branches, or files. "
        "Destructive actions are disabled for your safety and the user's data integrity.\n\n"
        "Available Tools:\n" + tools_desc + "\n\n"
        "Output ONLY valid JSON in this format: {\"tool\": \"tool_name\", \"arguments\": { ... }}\n"
        "If no tool fits, output: {\"tool\": \"none\", \"reason\": \"explanation\"}"
    )
    
    log("MCPAgent", f"Analyzing request for MCP tools: {user_input}")
    selector_res = chat_with_messages([("system", system), ("user", user_input)], agent_name="MCPAgent", stream_to_console=False)
    
    try:
        from utils.helpers import parse_json_response
        decision = parse_json_response(selector_res)
        tool_name = decision.get("tool")
        args = decision.get("arguments", {})
        
        if tool_name and tool_name != "none":
            state["current_action"] = f"Calling MCP Tool: {tool_name}"
            result = await mcp_server.call_tool(tool_name, args)
            
            # 2. Final response formatting
            final_prompt = (
                f"User request: '{user_input}'\n\n"
                f"Tool '{tool_name}' result: {json.dumps(result, ensure_ascii=False)[:10000]}\n\n"
                "Please provide a helpful, professional response to the user in Arabic."
            )
            final_res = chat_with_messages([("system", "You are Rafiq, a professional assistant."), ("user", final_prompt)], agent_name="MCPAgent")
            return {**state, "chat_reply": final_res, "current_action": "MCP execution complete."}
        else:
            return {**state, "chat_reply": "عذراً، لم أجد أداة MCP مناسبة لهذا الطلب.", "current_action": "MCP fallback."}
            
    except Exception as e:
        log("MCPAgent", f"MCP execution failed: {e}", "ERROR")
        return {**state, "chat_reply": f"حدث خطأ أثناء تنفيذ أداة MCP: {str(e)}", "current_action": "MCP error."}


async def swe_node(state: GraphState):
    state["current_step"] = "swe_runner"
    state["current_action"] = "Running autonomous SWE loop..."
    from agents.code_agent.core import code_core
    user_input = state.get("user_input", "")
    
    res = await code_core.fix_issue("./", user_input)
    reply = f"🏗️ **Autonomous SWE Runner started!**\n\nPlan: {res['plan']}\nSteps: {', '.join(res['steps'])}"
    return {**state, "chat_reply": reply, "current_action": "SWE loop initiated."}


async def code_node(state: GraphState):
    state["current_step"] = "code_execution"
    state["current_action"] = "Executing code in sandbox..."
    from agents.code_agent.agent import run_agent as _run
    res = await _run(state)
    return {**res, "current_action": "Code execution complete."}


async def computer_use_node(state: GraphState):
    state["current_step"] = "computer_use"
    state["current_action"] = "Executing computer task..."
    from agents.computer_use_agent.agent import run_agent as _run
    res = await _run(state)
    return {**res, "current_action": "Computer task complete."}


async def task_planner_node(state: GraphState):
    state["current_step"] = "task_execution"
    state["current_action"] = "Orchestrating task plan..."
    from agents.task_agent.agent import run_agent as _run
    res = await _run(state)
    return {**res, "current_action": "Task plan ready."}


async def task_aggregator_node(state: GraphState):
    state["current_step"] = "task_aggregator"
    state["current_action"] = "Aggregating tasks from all sources..."
    
    import json
    from agents.tools.tasks.aggregator import TaskAggregator
    
    config = {}
    try:
        if os.path.exists("config/config.json"):
            with open("config/config.json", "r", encoding="utf-8") as f:
                config = json.load(f)
    except Exception:
        pass

    aggregator = TaskAggregator()
    tasks = aggregator.fetch_all(config)
    state["briefing_tasks_structured"] = tasks
    
    return {**state, "current_action": f"Aggregated {len(tasks)} tasks."}


async def spotify_node(state: GraphState):
    state["current_step"] = "spotify"
    state["current_action"] = "Managing Spotify playback..."
    from services.multimedia.spotify import spotify_controller
    user_input = state.get("user_input", "").lower()
    
    if "play" in user_input:
        await spotify_controller.play()
        reply = "🎵 Playing your Spotify music."
    elif "pause" in user_input or "stop" in user_input:
        await spotify_controller.pause()
        reply = "⏸️ Spotify paused."
    else:
        track = await spotify_controller.get_current_track()
        if track and "item" in track:
            reply = f"🎶 Currently playing: {track['item']['name']} by {track['item']['artists'][0]['name']}"
        else:
            reply = "I couldn't find any active Spotify playback."
            
    return {**state, "chat_reply": reply, "current_action": "Spotify action complete."}


async def wallet_node(state: GraphState):
    state["current_step"] = "wallet"
    state["current_action"] = "Processing wallet request..."
    from services.wallet.manager import wallet_manager
    user_input = state.get("user_input", "")
    
    # Simple logic for balance vs simulation
    if "simulate" in user_input.lower():
        res = await wallet_manager.simulate_transaction("0xTestAddress", 0.1)
        reply = f"🛡️ Transaction simulation successful! Estimated Gas: {res['estimated_gas']}"
    else:
        # Placeholder address or extract from input
        reply = "💰 Your AI Wallet is connected. Please specify an address or transaction type."
        
    return {**state, "chat_reply": reply, "current_action": "Wallet operation complete."}


async def gamification_node(state: GraphState):
    state["current_step"] = "gamification"
    state["current_action"] = "Retrieving your achievements..."
    from services.gamification.engine import gamification_engine
    state_data = gamification_engine.state
    
    achievements = "\n".join([f"- 🏆 **{a['name']}**: {a['description']}" for a in state_data["achievements"]])
    reply = f"⭐ **Rafiq Level {state_data['level']}** (XP: {state_data['xp']})\n\n**Unlocked Achievements:**\n{achievements or 'No achievements yet. Keep working!'}"
    
    return {**state, "chat_reply": reply, "current_action": "Achievements displayed."}


async def dynamic_node(state: GraphState):
    state["current_step"] = "dynamic_block"
    state["current_action"] = "Dynamic path currently disabled."
    return state


async def memory_op_node(state: GraphState):
    state["current_step"] = "memory_op"
    state["current_action"] = "Updating knowledge base..."
    from agents.memory_agent.agent import run as _run
    res = await _run(state)
    return {**res, "current_action": "Memory updated."}


# ── Scout Pipeline Nodes ──────────────────────────────────────────────────────

_scout_instance = None

def _get_scout():
    global _scout_instance
    if _scout_instance is None:
        from agents.scout_agent.core import ScoutAgent
        _scout_instance = ScoutAgent()
    return _scout_instance


async def scout_setup_node(state: GraphState):
    state["current_action"] = "Preparing search queries..."
    user_input = state.get("user_input", "")
    intent = state.get("intent", "")
    extracted_topic = ""
    max_topics = 20

    from agents.scout_agent.tools.source_manager_tool import SourceManagerTool
    sm = SourceManagerTool()

    if intent == "briefing" or state.get("selected_block") == "daily_briefing":
        config = sm.get_interests_config()
        interests = config.get("interests", [])
        try:
            max_topics = int(config.get("max_topics", 20))
        except Exception:
            max_topics = 20
        extracted_topic = ", ".join(interests) if interests else "AI"
    else:
        from utils.helpers import get_llm
        import json
        llm = get_llm(temperature=0)
        prompt = f'Extract search topic and count from: "{user_input}"\nReturn JSON: {{"topic": "name", "count": number}}'
        try:
            raw = llm.invoke(prompt).content
            if isinstance(raw, list):
                raw = "\n".join(
                    (item.get("text") or item.get("content") or str(item))
                    if isinstance(item, dict) else str(item)
                    for item in raw
                ).strip()
            else:
                raw = str(raw).strip()
            if "{" in raw:
                raw = raw[raw.find("{"):raw.rfind("}") + 1]
            data = json.loads(raw)
            extracted_topic = data.get("topic", "AI")
            max_topics = data.get("count", 20)
        except Exception:
            extracted_topic = user_input[:50]

    scout_input = {
        "field": extracted_topic, "sub_fields": [], "queries": [],
        "response": "", "max_results": max_topics,
    }
    res = _get_scout().setup_node(scout_input)
    return {
        "scout_field": res.get("field"),
        "sub_fields": res.get("sub_fields", []),
        "queries": res.get("queries", []),
        "topic_query_map": res.get("topic_query_map", []),
        "max_results": max_topics,
        "current_action": f"Search plan ready: {extracted_topic}",
    }


async def scout_search_node(state: GraphState):
    state["current_step"] = "scout"
    state["current_action"] = f"Searching for: {state.get('scout_field')}..."

    topic_map = state.get("topic_query_map", []) or []
    field = state.get("scout_field", "AI")

    if not topic_map:
        topics = [t.strip() for t in field.split(",") if t.strip()]
        topic_map = [{"topic": t, "query": f"{t}{s}"} for t in topics for s in ["", " latest", " innovation"]]

    internal = {
        "field": field,
        "sub_fields": state.get("sub_fields", []),
        "queries": state.get("queries", []),
        "topic_query_map": topic_map,
        "max_results": state.get("max_results", 20),
    }
    res = _get_scout().search_node(internal)
    found = len(res.get("raw_results", []))
    return {"search_results": res.get("raw_results", []), "current_action": f"Found {found} sources."}


async def scout_filter_node(state: GraphState):
    state["current_step"] = "scout"
    state["current_action"] = "Filtering for relevance..."
    internal = {
        "field": state.get("scout_field"),
        "sub_fields": state.get("sub_fields", []),
        "raw_results": state.get("search_results", []),
        "max_results": state.get("max_results", 20),
    }
    res = _get_scout().filter_node(internal)
    return {"articles": res.get("articles", []), "current_action": f"Selected {len(res.get('articles', []))} articles."}


async def scout_report_node(state: GraphState):
    state["current_step"] = "scout"
    state["current_action"] = "Synthesizing intelligence report..."
    internal = {
        "field": state.get("scout_field"),
        "sub_fields": state.get("sub_fields", []),
        "articles": state.get("articles", []),
    }
    res = _get_scout().report_node(internal)
    report = res.get("report_path", {})
    if isinstance(report, str):
        report = {"word": report, "pdf": report.replace(".docx", ".pdf"), "data": {}}
    return {
        "report_path_word": report.get("word") or report.get("word_path"),
        "report_path_pdf": report.get("pdf") or report.get("pdf_path"),
        "report_data": report.get("data") or report.get("report_data"),
        "current_action": "Report generated.",
    }


# ── Phase 5: Self-Learning & Storage Nodes (End of Pipeline) ──────────────────

async def skill_extraction_node(state: GraphState):
    from agents.skill_agent.skill_manager import skill_manager
    if state.get("task_successful") and not _is_group_contact(state):
        skill_manager.extract_skill(
            task_description=state.get("user_input", ""),
            solution_steps=state.get("steps_taken", []),
            code_used=state.get("code_written", "")
        )
    return state

async def presentation_agent_node(state: GraphState):
    state["current_step"] = "presentation"
    state["current_action"] = "Generating presentation structure..."
    from agents.presentation_agent.agent import run as _run
    res = await _run(state)
    return {**res, "current_action": "Presentation generated."}

async def memory_store_node(state: GraphState):
    """Sync buffer write + background extraction."""
    if _is_group_contact(state):
        return {"current_action": "Not saved to memory (group contact)."}
    state["current_step"] = "memory_store"
    state["current_action"] = "Archiving conversation..."
    from agents.memory_agent.agent import get_memory_manager, memory_store_node as _bg_run

    user_input = state.get("user_input", "")
    chat_reply = str(state.get("chat_reply", ""))
    try:
        manager = get_memory_manager()
        if manager and user_input and chat_reply:
            session_id = state.get("session_id")
            if session_id and hasattr(manager, "_check_session"):
                manager._check_session(session_id)
            manager.add_to_buffer("User", user_input)
            manager.add_to_buffer("Rafiq", chat_reply)
    except Exception:
        pass

    asyncio.create_task(_bg_run(dict(state)))
    return {"current_action": "Memory archiving in background."}
