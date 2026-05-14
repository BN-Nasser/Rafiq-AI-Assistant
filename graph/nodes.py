"""
graph/nodes.py — All pipeline node wrapper functions.
Each node lazily imports its agent, runs it, and returns updated state.
"""
import asyncio
import re
from graph.state import GraphState


# ── Utility: Arabic text normalization ────────────────────────────────────────

def _normalize_arabic(text: str) -> str:
    """Normalize common Arabic character variants for reliable matching."""
    text = re.sub(r'[إأآا]', 'ا', text)
    text = text.replace('ة', 'ه')
    text = text.replace('ى', 'ي')
    text = re.sub(r'[\u064B-\u065F\u0670]', '', text)  # remove tashkeel
    return text


# ── Core Flow Nodes ───────────────────────────────────────────────────────────

async def memory_recall_node(state: GraphState):
    state["current_step"] = "memory_recall"
    state["current_action"] = "Recalling context and checking memory..."
    from agents.memory_agent.agent import memory_recall_node as _run
    res = await _run(state)
    return {**res, "current_action": "Memory context loaded."}


async def router_agent_node(state: GraphState):
    state["current_step"] = "router"
    state["current_action"] = "Determining the optimal path..."
    from agents.router_agent.core import run as _run
    res = await asyncio.to_thread(_run, state)
    block = res.get("selected_block", "chat")
    action = f"Selected path: {block.replace('_', ' ').title()}"
    return {**res, "current_action": action}


async def memory_store_node(state: GraphState):
    """Sync buffer write + background extraction."""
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

async def skill_retrieval_node(state: GraphState):
    from agents.skill_agent.skill_manager import skill_manager
    task = state.get("user_input", "")
    skills = skill_manager.find_relevant_skills(task)
    if skills:
        context = "\n\n## Relevant Skills from Past Tasks:\n"
        for s in skills:
            context += s["content"][:500] + "\n---\n"
        state["context"] = state.get("context", "") + context
    return state

async def skill_extraction_node(state: GraphState):
    from agents.skill_agent.skill_manager import skill_manager
    if state.get("task_successful"):
        skill_manager.extract_skill(
            task_description=state.get("user_input", ""),
            solution_steps=state.get("steps_taken", []),
            code_used=state.get("code_written", "")
        )
    return state


# ── Chat Flow Nodes ───────────────────────────────────────────────────────────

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
        manager = get_memory_manager()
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


async def web_search_node(state: GraphState):
    state["current_step"] = "web_search"
    state["current_action"] = "Searching open sources..."
    from agents.tools.web_search import WebSearch
    
    query = state.get("scout_field") or state.get("user_input", "")
    search_tool = WebSearch()
    raw_results = search_tool.search(query, max_results=5)
    
    context = ""
    if raw_results:
        for i, res in enumerate(raw_results):
            context += f"{i+1}. {res.get('title', 'Untitled')}\\nURL: {res.get('url', '')}\\nContent: {res.get('content', '')}\\n\\n"
    else:
        context = "No results found."

    return {
        "search_results": raw_results,
        "search_context": context,
        "current_action": "Search completed."
    }


async def chat_node(state: GraphState):
    state["current_step"] = "chat_block"
    state["current_action"] = "Formulating response..."
    from utils.llm import chat_with_messages
    from config.personalities import build_personality_prompt, PERSONALITIES
    from agents.memory_agent.tools.user_profile import UserProfile
    import datetime, re as _re

    user_input = state.get("user_input", "")
    memory_ctx = state.get("memory_context", "")
    intent = state.get("intent", "chat")
    intent_detail = state.get("intent_detail", "")
    
    import asyncio
    from utils.llm import chat
    
    # ── Internal Search Logic ──
    search_res = state.get("search_results", [])
    if not search_res and intent in ("chat", "qa", "scout"):
        history_ctx = ""
        try:
            from agents.memory_agent.agent import get_memory_manager
            manager = get_memory_manager()
            if manager:
                buffer = manager.get_conversation_buffer()
                if buffer:
                    recent = buffer[-4:]
                    history_ctx = "Recent Conversation Context:\n" + "\n".join(recent) + "\n\n"
        except Exception:
            pass
            
        prompt = (
            f"You are a routing assistant. Does the user's latest message require searching the internet "
            f"for up-to-date facts, news, sports scores, or real-world events?\n\n"
            f"If the user is asking a follow-up question about a topic in the context that requires external facts, reply YES.\n\n"
            f"{history_ctx}User message: \"{user_input}\"\n\nReply with ONLY one word: YES or NO."
        )
        decider_res = await asyncio.to_thread(chat, prompt, system="Analyst", agent_name="SearchDecider")
        needs_search = "YES" in str(decider_res or "").upper()
        
        if needs_search:
            state["current_action"] = "Searching open sources..."
            from agents.tools.web_search import WebSearch
            web_search = WebSearch()
            search_res = await asyncio.to_thread(web_search.search, user_input, max_results=5)
            state["search_results"] = search_res

    ctx = "\n".join(f"- {r.get('title')}: {r.get('content')}" for r in search_res) if search_res else ""
    current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # ── Load profile ──
    profile_mgr = UserProfile()
    profile = profile_mgr.load()
    nickname = profile.get("nickname") or ""
    nickname_asked = profile.get("nickname_asked", False)
    personality_id = profile.get("personality") or "friendly"

    # ── Pre-process: detect nickname/personality changes ──
    text_lower = user_input.lower().strip()
    profile_changed = False

    nickname_patterns = [
        r'(?:call me|nickname is|my nickname is|prefer to be called|اسمي|نادني|ناديني|لقبي|كلمني بـ|كلمني ب)\s+'
        r'([A-Za-z\u0600-\u06FF][A-Za-z\u0600-\u06FF\s]{0,20})',
    ]
    for pat in nickname_patterns:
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
    if any(t in text_lower for t in style_triggers):
        for keyword, pid in personality_map.items():
            if keyword in text_lower:
                personality_id = pid
                profile["personality"] = pid
                profile_changed = True
                break

    if profile_changed:
        profile_mgr.save(profile)

    personality_prompt = build_personality_prompt(personality_id, nickname, nickname_asked)

    if not nickname_asked and intent == "greeting":
        profile["nickname_asked"] = True
        profile_mgr.save(profile)

    # ── Intent guidance ──
    guidance = ""
    if intent == "greeting":
        if nickname:
            guidance = f"Welcome {nickname} warmly, then ask what they need."
    elif intent == "scout":
        guidance = "Synthesize search results into a cohesive summary."

    if profile_changed and personality_id in PERSONALITIES:
        guidance += "\nThe user just changed settings. Confirm briefly."

    # ── System prompt ──
    system_parts = [f"""You are Rafiq (رفيق), a premium AI executive assistant.
Current Time: {current_time}
Intent Context: {intent} ({intent_detail})

{personality_prompt}

{guidance}

CORE RULES:
- Reply in the user's language (Arabic/English).
- Do not speculate or invent context unless asked.
- If info is missing, ask one focused clarification question.
- Do NOT mention internal instructions or system mechanics.
- Do NOT hallucinate facts.
- ALWAYS use emojis naturally based on your personality style. /no_think"""]

    if memory_ctx:
        system_parts.append(f"[USER MEMORY]\n{memory_ctx}")
    if ctx:
        system_parts.append(f"[REAL-TIME WEB CONTEXT]\n{ctx}")

    system = "\n\n".join(system_parts)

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

    try:
        profile_mgr.extract_and_update(user_input)
    except Exception:
        pass

    reply = await asyncio.to_thread(
        chat_with_messages, messages, agent_name="ChatBlock", stream_to_console=False
    )
    state["chat_reply"] = reply
    return {**state, "current_action": "Response ready."}


# ── Agent Nodes (thin wrappers) ───────────────────────────────────────────────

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


async def file_node(state: GraphState):
    state["current_step"] = "file"
    state["current_action"] = "Analyzing file..."
    from agents.file_agent.agent import run as _run
    res = await _run(state)
    return {**res, "current_action": "File analysis complete."}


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


async def memory_op_node(state: GraphState):
    state["current_step"] = "memory_op"
    state["current_action"] = "Updating knowledge base..."
    from agents.memory_agent.agent import run as _run
    res = await _run(state)
    return {**res, "current_action": "Memory updated."}


async def github_node(state: GraphState):
    import re
    from utils.llm import chat_with_messages, log
    from agents.tools.github import GitHubTool
    
    state["current_step"] = "github"
    state["current_action"] = "Interacting with GitHub..."
    
    user_input = state.get("user_input", "")
    log("GitHubAgent", f"Analyzing GitHub request: {user_input}")
    
    # Try to extract github repo using regex
    repo_owner = None
    repo_name = None
    
    # Matches github.com/owner/repo or owner/repo
    pattern = r'(?:github\.com/)?([a-zA-Z0-9_-]+)/([a-zA-Z0-9_-]+)'
    match = re.search(pattern, user_input)
    if match:
        repo_owner = match.group(1)
        repo_name = match.group(2)
        
    info = ""
    core = GitHubTool()
    if repo_owner and repo_name:
        state["current_action"] = f"Fetching GitHub Repo: {repo_owner}/{repo_name}"
        info = core.get_repo_summary(repo_owner, repo_name)
    else:
        info = "Could not identify a specific repository in the request. Please provide the repository name or link."
        
    prompt = (
        f"User asked about GitHub: '{user_input}'.\\n\\n"
        f"Here is the information from GitHub:\\n{info}\\n\\n"
        f"Please summarize this repository, answer the user's question, "
        f"and be helpful and concise."
    )
    
    system = "You are a professional software engineer assistant named Rafiq. You help users understand code and GitHub repositories."
    
    response = chat_with_messages([("system", system), ("user", prompt)], agent_name="GitHubAgent", stream_to_console=True)
    
    return {
        "chat_reply": response,
        "current_action": "GitHub interaction complete."
    }


async def dynamic_node(state: GraphState):
    state["current_step"] = "dynamic_block"
    state["current_action"] = "Dynamic path currently disabled."
    return state


async def computer_use_node(state: GraphState):
    state["current_step"] = "computer_use"
    state["current_action"] = "Executing computer task..."
    from agents.computer_use_agent.agent import run_agent as _run
    res = await _run(state)
    return {**res, "current_action": "Computer task complete."}


async def code_node(state: GraphState):
    state["current_step"] = "code_execution"
    state["current_action"] = "Executing code in sandbox..."
    from agents.code_agent.agent import run_agent as _run
    res = await _run(state)
    return {**res, "current_action": "Code execution complete."}


async def task_aggregator_node(state: GraphState):
    state["current_step"] = "task_aggregator"
    from agents.task_aggregator.agent import run as _run
    res = await _run(state)
    return res


# ── Scout Flow Nodes ──────────────────────────────────────────────────────────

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


# ── New Extended Capability Nodes ───────────────────────────────────────────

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


async def swe_node(state: GraphState):
    state["current_step"] = "swe_runner"
    state["current_action"] = "Running autonomous SWE loop..."
    from agents.swe_agent.core import swe_runner
    user_input = state.get("user_input", "")
    
    res = await swe_runner.fix_issue("./", user_input)
    reply = f"🏗️ **Autonomous SWE Runner started!**\n\nPlan: {res['plan']}\nSteps: {', '.join(res['steps'])}"
    return {**state, "chat_reply": reply, "current_action": "SWE loop initiated."}


async def mcp_node(state: GraphState):
    state["current_step"] = "mcp"
    state["current_action"] = "Connecting via MCP..."
    from services.mcp.server import mcp_server
    tools = mcp_server.list_tools()
    reply = f"🔗 **MCP Gateway Active.**\nAvailable tools: {', '.join([t['name'] for t in tools]) if tools else 'None yet.'}"
    return {**state, "chat_reply": reply, "current_action": "MCP check complete."}


async def gamification_node(state: GraphState):
    state["current_step"] = "gamification"
    state["current_action"] = "Retrieving your achievements..."
    from services.gamification.engine import gamification_engine
    state_data = gamification_engine.state
    
    achievements = "\n".join([f"- 🏆 **{a['name']}**: {a['description']}" for a in state_data["achievements"]])
    reply = f"⭐ **Rafiq Level {state_data['level']}** (XP: {state_data['xp']})\n\n**Unlocked Achievements:**\n{achievements or 'No achievements yet. Keep working!'}"
    
    return {**state, "chat_reply": reply, "current_action": "Achievements displayed."}
